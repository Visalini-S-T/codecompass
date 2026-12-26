from ingest import clone_repo, read_files
from chunker import chunk_repo
from embedder import embed_chunks, search
from benchmark import TESTS, K_VALUES, norm

# (name, chunk_lines, overlap, skip_noise_files)
CONFIGS = [
    ("baseline 40/10",        40, 10, False),
    ("20 lines / 5 overlap",  20,  5, False),
    ("30 lines / 5 overlap",  30,  5, False),
    ("40/10 no noise files",  40, 10, True),
    ("20/5 no noise files",   20,  5, True),
]

NOISE_PREFIXES = ("CHANGES.md", ".github")


def evaluate(chunks, embeddings):
    hits = {k: 0 for k in K_VALUES}
    for question, expected in TESTS:
        results = search(question, chunks, embeddings, top_k=max(K_VALUES))
        found = [norm(c["file_path"]) for c, _ in results]
        for k in K_VALUES:
            if any(f in expected for f in found[:k]):
                hits[k] += 1
    return hits


if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    all_files = read_files(repo_path)
    total = len(TESTS)
    rows = []

    for name, size, overlap, skip_noise in CONFIGS:
        files = [
            f for f in all_files
            if not (skip_noise and norm(f["path"]).startswith(NOISE_PREFIXES))
        ]
        chunks = chunk_repo(files, size, overlap)
        print(f"\nRunning: {name} ({len(chunks)} chunks)")
        embeddings = embed_chunks(chunks)
        rows.append((name, len(chunks), evaluate(chunks, embeddings)))

    print("\n" + "=" * 78)
    print(f"{'Config':<24}{'Chunks':>8}   " + "   ".join(f"Top-{k}" for k in K_VALUES))
    print("-" * 78)
    for name, n, hits in rows:
        pct = "   ".join(f"{hits[k] / total:>5.0%}" for k in K_VALUES)
        print(f"{name:<24}{n:>8}   {pct}")