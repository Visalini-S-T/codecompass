import os
import numpy as np
from sentence_transformers import SentenceTransformer

from ingest import clone_repo, read_files
from chunker import chunk_repo

MODEL_NAME = "all-MiniLM-L6-v2"   # small, free, runs on your laptop
CACHE_FILE = "data/embeddings.npy"

model = SentenceTransformer(MODEL_NAME)


def embed_chunks(chunks: list[dict]) -> np.ndarray:
    """Turn every chunk into a vector. Adding the file path helps search."""
    texts = [f"File: {c['file_path']}\n{c['content']}" for c in chunks]
    return model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        normalize_embeddings=True,  # makes similarity a simple dot product
    )


def search(query: str, chunks: list[dict], embeddings: np.ndarray, top_k: int = 5):
    """Return the top_k chunks most similar to the query."""
    q = model.encode([query], normalize_embeddings=True)[0]
    scores = embeddings @ q                      # similarity with every chunk
    best = np.argsort(scores)[::-1][:top_k]      # highest scores first
    return [(chunks[i], float(scores[i])) for i in best]


if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    chunks = chunk_repo(read_files(repo_path))

    # Embed once, then reuse from disk
    if os.path.exists(CACHE_FILE):
        embeddings = np.load(CACHE_FILE)
        if len(embeddings) != len(chunks):
            embeddings = embed_chunks(chunks)
            np.save(CACHE_FILE, embeddings)
    else:
        embeddings = embed_chunks(chunks)
        np.save(CACHE_FILE, embeddings)

    print(f"\nEmbeddings shape: {embeddings.shape}\n")

    questions = [
        "How does click show a progress bar?",
        "How does shell completion work?",
        "Where are command line options defined?",
    ]
    for q in questions:
        print("=" * 70)
        print("Q:", q)
        for chunk, score in search(q, chunks, embeddings):
            print(f"  {score:.3f}  {chunk['file_path']}  (lines {chunk['start_line']}-{chunk['end_line']})")