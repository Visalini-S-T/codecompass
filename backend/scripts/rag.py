import os
import numpy as np

from ingest import clone_repo, read_files
from chunker import chunk_repo
from embedder import embed_chunks, search, CACHE_FILE
from llm import ask_llm

PROMPT = """You are a senior engineer helping a new developer understand a codebase.
Answer ONLY using the code snippets below.
Cite the file path and line numbers for every claim, like (src/app.py, lines 10-40).

Important rules:
- If a snippet is only an example or placeholder (for instance a made-up helper such as open_db), do not present it as a feature of the library. Say it is only an example.
- If the snippets do not show that the library supports what was asked, say clearly that the library does not appear to provide it, and mention what the snippets do show.
- If the answer is not in the snippets, say you could not find it.

{context}

Question: {question}
"""


def build_context(results) -> str:
    parts = []
    for chunk, score in results:
        parts.append(
            f"--- {chunk['file_path']} (lines {chunk['start_line']}-{chunk['end_line']}) ---\n"
            f"{chunk['content']}"
        )
    return "\n\n".join(parts)


def answer(question: str, chunks, embeddings, top_k: int = 6):
    """Return (answer_text, sources) where sources come from the retriever."""
    results = search(question, chunks, embeddings, top_k=top_k)
    prompt = PROMPT.format(context=build_context(results), question=question)
    text = ask_llm(prompt)
    sources = [
        {
            "file_path": chunk["file_path"],
            "start_line": chunk["start_line"],
            "end_line": chunk["end_line"],
            "content": chunk["content"],
            "score": round(score, 3),
        }
        for chunk, score in results
    ]
    return text, sources


if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    chunks = chunk_repo(read_files(repo_path))

    if os.path.exists(CACHE_FILE) and len(np.load(CACHE_FILE)) == len(chunks):
        embeddings = np.load(CACHE_FILE)
    else:
        embeddings = embed_chunks(chunks)
        np.save(CACHE_FILE, embeddings)

    print("CodeCompass ready. Ask about the codebase (type 'exit' to quit).\n")
    while True:
        q = input("You: ").strip()
        if q.lower() in ("exit", "quit", ""):
            break
        text, sources = answer(q, chunks, embeddings)
        print("\nCodeCompass:", text)
        print("\nSources retrieved:")
        for s in sources:
            print(f"  - {s['file_path']} (lines {s['start_line']}-{s['end_line']})  score {s['score']}")
        print()