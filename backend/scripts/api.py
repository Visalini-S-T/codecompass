import re
import uuid

import numpy as np
from fastapi.middleware.cors import CORSMiddleware
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from auth import create_token, get_current_user, hash_password, verify_password
from db import Chunk, Repository, SessionLocal, User, init_db
from ingest import clone_repo, read_files
from chunker import chunk_repo
from embedder import embed_chunks
from rag import answer

app = FastAPI(title="CodeCompass API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

GITHUB_URL = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+?(\.git)?/?$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Loaded repos kept in memory so we don't re-read the database on every question
CACHE = {}


class RepoIn(BaseModel):
    url: str


class ChatIn(BaseModel):
    question: str


class Credentials(BaseModel):
    email: str
    password: str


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
def signup(body: Credentials):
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
def login(body: Credentials):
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
        except Exception as e:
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


@app.post("/repos/{repo_id}/chat")
def chat(repo_id: str, body: ChatIn, user: User = Depends(get_current_user)):
    with SessionLocal() as db:
        repo = get_own_repo(db, repo_id, user)
        if repo.status != "READY":
            raise HTTPException(status_code=409, detail=f"Repo is not ready (status: {repo.status})")
    chunks, embeddings = load_repo_data(repo_id)
    text, sources = answer(body.question, chunks, embeddings)
    return {"answer": text, "sources": sources}