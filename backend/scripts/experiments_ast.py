from ingest import clone_repo, read_files
from chunker import chunk_repo
from chunker_ast import chunk_repo_ast
from embedder import embed_chunks
from experiments import evaluate
from benchmark import TESTS, K_VALUES

if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    files = read_files(repo_path)
    total = len(TESTS)

    configs = [
        ("line-based 30/5",     lambda: chunk_repo(files, 30, 5)),
        ("AST .py, max 60",     lambda: chunk_repo_ast(files, max_lines=60)),
        ("AST .py, max 40",     lambda: chunk_repo_ast(files, max_lines=40)),
    ]

    rows = []
    for name, build in configs:
        chunks = build()
        print(f"\nRunning: {name} ({len(chunks)} chunks)")
        embeddings = embed_chunks(chunks)
        rows.append((name, len(chunks), evaluate(chunks, embeddings)))

    print("\n" + "=" * 70)
    print(f"{'Config':<22}{'Chunks':>8}   " + "   ".join(f"Top-{k}" for k in K_VALUES))
    print("-" * 70)
    for name, n, hits in rows:
        pct = "   ".join(f"{hits[k] / total:>5.0%}" for k in K_VALUES)
        print(f"{name:<22}{n:>8}   {pct}")