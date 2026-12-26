import re
import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel

from ingest import clone_repo, read_files
from chunker import chunk_repo
from embedder import embed_chunks
from rag import answer

app = FastAPI(title="CodeCompass API")

# In memory for now. We replace this with PostgreSQL later.
REPOS = {}

# Only allow real GitHub repo links
GITHUB_URL = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+?(\.git)?/?$")


class RepoIn(BaseModel):
    url: str


class ChatIn(BaseModel):
    question: str


def index_repo(repo_id: str):
    """Runs in the background: clone, chunk, embed."""
    repo = REPOS[repo_id]
    try:
        repo["status"] = "INDEXING"
        path = clone_repo(repo["url"], f"data/repos/{repo_id}")
        chunks = chunk_repo(read_files(path))
        repo["chunks"] = chunks
        repo["embeddings"] = embed_chunks(chunks)
        repo["status"] = "READY"
    except Exception as e:
        repo["status"] = "FAILED"
        repo["error"] = str(e)[:300]


def get_repo_or_404(repo_id: str) -> dict:
    repo = REPOS.get(repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    return repo


@app.post("/repos", status_code=202)
def add_repo(body: RepoIn, background: BackgroundTasks):
    url = body.url.strip()
    if not GITHUB_URL.match(url):
        raise HTTPException(status_code=400, detail="Only https://github.com/<owner>/<repo> links are allowed")
    repo_id = uuid.uuid4().hex[:8]
    REPOS[repo_id] = {"url": url, "status": "PENDING", "chunks": [], "embeddings": None, "error": None}
    background.add_task(index_repo, repo_id)
    return {"id": repo_id, "status": "PENDING"}


@app.get("/repos/{repo_id}")
def repo_status(repo_id: str):
    repo = get_repo_or_404(repo_id)
    return {
        "id": repo_id,
        "url": repo["url"],
        "status": repo["status"],
        "chunk_count": len(repo["chunks"]),
        "error": repo["error"],
    }


@app.post("/repos/{repo_id}/chat")
def chat(repo_id: str, body: ChatIn):
    repo = get_repo_or_404(repo_id)
    if repo["status"] != "READY":
        raise HTTPException(status_code=409, detail=f"Repo is not ready (status: {repo['status']})")
    text, sources = answer(body.question, repo["chunks"], repo["embeddings"])
    return {"answer": text, "sources": sources}