import datetime
import json
import logging
import re
import time
import uuid

import numpy as np
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from auth import create_token, get_current_user, hash_password, verify_password
from db import Chunk, Insight, Message, Repository, SessionLocal, User, init_db, now
from ingest import clone_repo, read_files
from chunker import chunk_repo
from embedder import embed_chunks
from rag import answer
from insights import generate_insights
from llm import LLMError
from ratelimit import limiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("codecompass")

app = FastAPI(title="CodeCompass API")


# This middleware must be added BEFORE the CORS middleware below. That way it sits
# inside CORS, so even a crash returns a JSON error the browser is allowed to read.
@app.middleware("http")
async def guard(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Something went wrong on the server. Please try again."},
        )
    if request.method != "OPTIONS":
        ms = (time.perf_counter() - start) * 1000
        log.info("%s %s -> %s (%.0f ms)", request.method, request.url.path, response.status_code, ms)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

GITHUB_URL = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+?(\.git)?/?$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

HISTORY_LIMIT = 100        # most recent messages returned per repo

# Limits. Change these numbers to tune them.
CHAT_PER_MINUTE = 10
CHAT_PER_DAY = 100
INSIGHTS_PER_10_MIN = 3
LOGIN_PER_MINUTE = 10      # per IP address
SIGNUP_PER_10_MIN = 5      # per IP address

# Loaded repos kept in memory so we don't re-read the database on every question
CACHE = {}


class RepoIn(BaseModel):
    url: str


class ChatIn(BaseModel):
    question: str


class Credentials(BaseModel):
    email: str
    password: str


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def llm_http_error(e: LLMError) -> HTTPException:
    log.warning("LLM failed (%s): %s", e.kind, e)
    if e.kind == "quota":
        return HTTPException(
            status_code=429,
            detail="The AI service's free quota is used up for now. Please try again in a few minutes.",
        )
    return HTTPException(status_code=502, detail="The AI service is not responding. Please try again.")


@app.on_event("startup")
def startup():
    init_db()
    # A job that was running when the server stopped can never finish
    with SessionLocal() as db:
        stuck = db.query(Repository).filter(Repository.status.in_(["PENDING", "INDEXING"])).all()
        for repo in stuck:
            repo.status = "FAILED"
            repo.error = "Server restarted during indexing. Add the repo again."
        db.commit()


# ---------- Auth ----------

@app.post("/auth/signup", status_code=201)
def signup(body: Credentials, request: Request):
    limiter.check(("signup", client_ip(request)), SIGNUP_PER_10_MIN, 600, "Too many sign-up attempts.")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    if len(body.password) < 8 or len(body.password.encode()) > 72:
        raise HTTPException(status_code=400, detail="Password must be 8 to 72 characters")
    try:
        with SessionLocal() as db:
            user = User(email=email, password_hash=hash_password(body.password))
            db.add(user)
            db.commit()
            user_id = user.id
    except IntegrityError:
        raise HTTPException(status_code=409, detail="That email is already registered")
    return {"access_token": create_token(user_id), "token_type": "bearer"}


@app.post("/auth/login")
def login(body: Credentials, request: Request):
    limiter.check(("login", client_ip(request)), LOGIN_PER_MINUTE, 60, "Too many login attempts.")
    email = body.email.strip().lower()
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).first()
    # Same message for "no such user" and "wrong password" so attackers learn nothing
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {"access_token": create_token(user.id), "token_type": "bearer"}


@app.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email}


# ---------- Indexing ----------

def index_repo(repo_id: str):
    """Background job: clone, chunk, embed, save to the database."""
    with SessionLocal() as db:
        repo = db.get(Repository, repo_id)
        try:
            repo.status = "INDEXING"
            db.commit()

            path = clone_repo(repo.url, f"data/repos/{repo_id}")
            chunks = chunk_repo(read_files(path))
            embeddings = embed_chunks(chunks).astype(np.float32)

            db.query(Chunk).filter(Chunk.repo_id == repo_id).delete()
            db.add_all([
                Chunk(
                    repo_id=repo_id,
                    file_path=c["file_path"],
                    start_line=c["start_line"],
                    end_line=c["end_line"],
                    content=c["content"],
                    embedding=embeddings[i].tobytes(),
                )
                for i, c in enumerate(chunks)
            ])
            repo.chunk_count = len(chunks)
            repo.status = "READY"
            db.commit()
            log.info("Indexed repo %s: %d chunks", repo_id, len(chunks))
        except Exception as e:
            log.exception("Indexing failed for repo %s", repo_id)
            db.rollback()
            repo = db.get(Repository, repo_id)
            repo.status = "FAILED"
            repo.error = str(e)[:300]
            db.commit()


def load_repo_data(repo_id: str):
    """Return (chunks, embeddings) for a repo, using the in-memory cache."""
    if repo_id in CACHE:
        return CACHE[repo_id]
    with SessionLocal() as db:
        rows = db.query(Chunk).filter(Chunk.repo_id == repo_id).order_by(Chunk.id).all()
    chunks = [
        {"file_path": r.file_path, "start_line": r.start_line, "end_line": r.end_line, "content": r.content}
        for r in rows
    ]
    embeddings = np.vstack([np.frombuffer(r.embedding, dtype=np.float32) for r in rows])
    CACHE[repo_id] = (chunks, embeddings)
    return CACHE[repo_id]


def repo_to_dict(repo: Repository) -> dict:
    return {
        "id": repo.id,
        "url": repo.url,
        "status": repo.status,
        "chunk_count": repo.chunk_count,
        "error": repo.error,
        "created_at": repo.created_at,
    }


def get_own_repo(db, repo_id: str, user: User) -> Repository:
    """Fetch a repo only if it belongs to this user. Otherwise answer 404."""
    repo = db.get(Repository, repo_id)
    if repo is None or repo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Repo not found")
    return repo


def questions_last_24h(db, user_id: int) -> int:
    since = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(hours=24)
    return (
        db.query(Message)
        .filter(Message.user_id == user_id, Message.role == "user", Message.created_at >= since)
        .count()
    )


# ---------- Repos (all require login) ----------

@app.post("/repos", status_code=202)
def add_repo(body: RepoIn, background: BackgroundTasks, user: User = Depends(get_current_user)):
    url = body.url.strip()
    if not GITHUB_URL.match(url):
        raise HTTPException(status_code=400, detail="Only https://github.com/<owner>/<repo> links are allowed")
    repo_id = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        db.add(Repository(id=repo_id, user_id=user.id, url=url, status="PENDING"))
        db.commit()
    background.add_task(index_repo, repo_id)
    return {"id": repo_id, "status": "PENDING"}


@app.get("/repos")
def list_repos(user: User = Depends(get_current_user)):
    with SessionLocal() as db:
        repos = (
            db.query(Repository)
            .filter(Repository.user_id == user.id)
            .order_by(Repository.created_at.desc())
            .all()
        )
        return [repo_to_dict(r) for r in repos]


@app.get("/repos/{repo_id}")
def repo_status(repo_id: str, user: User = Depends(get_current_user)):
    with SessionLocal() as db:
        return repo_to_dict(get_own_repo(db, repo_id, user))


# ---------- Chat and history ----------

@app.post("/repos/{repo_id}/chat")
def chat(repo_id: str, body: ChatIn, user: User = Depends(get_current_user)):
    limiter.check(("chat", user.id), CHAT_PER_MINUTE, 60, "You're asking too fast.")

    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    if len(question) > 1000:
        raise HTTPException(status_code=400, detail="Question is too long (max 1000 characters)")

    with SessionLocal() as db:
        repo = get_own_repo(db, repo_id, user)
        if repo.status != "READY":
            raise HTTPException(status_code=409, detail=f"Repo is not ready (status: {repo.status})")
        if questions_last_24h(db, user.id) >= CHAT_PER_DAY:
            raise HTTPException(
                status_code=429,
                detail=f"Daily limit of {CHAT_PER_DAY} questions reached. Please come back tomorrow.",
            )

    chunks, embeddings = load_repo_data(repo_id)
    try:
        text, sources = answer(question, chunks, embeddings)
    except LLMError as e:
        raise llm_http_error(e)

    with SessionLocal() as db:
        db.add(Message(repo_id=repo_id, user_id=user.id, role="user", content=question))
        db.add(Message(
            repo_id=repo_id, user_id=user.id, role="bot",
            content=text, sources_json=json.dumps(sources),
        ))
        db.commit()
    return {"answer": text, "sources": sources}


@app.get("/repos/{repo_id}/messages")
def get_messages(repo_id: str, user: User = Depends(get_current_user)):
    with SessionLocal() as db:
        get_own_repo(db, repo_id, user)
        rows = (
            db.query(Message)
            .filter(Message.repo_id == repo_id, Message.user_id == user.id)
            .order_by(Message.id.desc())
            .limit(HISTORY_LIMIT)
            .all()
        )
    rows.reverse()   # oldest first
    return [
        {
            "role": r.role,
            "text": r.content,
            "sources": json.loads(r.sources_json) if r.sources_json else [],
        }
        for r in rows
    ]


@app.delete("/repos/{repo_id}/messages")
def clear_messages(repo_id: str, user: User = Depends(get_current_user)):
    with SessionLocal() as db:
        get_own_repo(db, repo_id, user)
        deleted = (
            db.query(Message)
            .filter(Message.repo_id == repo_id, Message.user_id == user.id)
            .delete()
        )
        db.commit()
    return {"deleted": deleted}


# ---------- Overview and onboarding guide ----------

@app.get("/repos/{repo_id}/insights")
def get_insights(repo_id: str, user: User = Depends(get_current_user)):
    with SessionLocal() as db:
        get_own_repo(db, repo_id, user)
        row = db.get(Insight, repo_id)
    if row is None:
        return {"insights": None, "created_at": None}
    return {"insights": json.loads(row.content_json), "created_at": row.created_at}


@app.post("/repos/{repo_id}/insights")
def create_insights(repo_id: str, user: User = Depends(get_current_user)):
    limiter.check(("insights", user.id), INSIGHTS_PER_10_MIN, 600, "Overview generation is limited.")
    with SessionLocal() as db:
        repo = get_own_repo(db, repo_id, user)
        if repo.status != "READY":
            raise HTTPException(status_code=409, detail=f"Repo is not ready (status: {repo.status})")
        repo_name = repo.url.replace("https://github.com/", "")
        try:
            data = generate_insights(db, repo_id, repo_name)
        except LLMError as e:
            raise llm_http_error(e)
        except Exception:
            log.exception("Overview generation failed for repo %s", repo_id)
            raise HTTPException(status_code=502, detail="Could not build the overview. Please try again.")
        row = db.get(Insight, repo_id)
        if row is None:
            row = Insight(repo_id=repo_id, content_json=json.dumps(data))
            db.add(row)
        else:
            row.content_json = json.dumps(data)
            row.created_at = now()
        db.commit()
        created_at = row.created_at
    return {"insights": data, "created_at": created_at}