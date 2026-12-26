from ingest import clone_repo, read_files

CHUNK_LINES = 30   # default lines per chunk
OVERLAP = 5        # default lines shared between neighboring chunks


def chunk_file(path: str, content: str, chunk_lines: int = CHUNK_LINES, overlap: int = OVERLAP) -> list[dict]:
    """Split one file into overlapping chunks with line numbers."""
    lines = content.splitlines()
    chunks = []
    step = chunk_lines - overlap
    for start in range(0, len(lines), step):
        end = min(start + chunk_lines, len(lines))
        text = "\n".join(lines[start:end])
        if text.strip():  # skip empty chunks
            chunks.append({
                "file_path": path,
                "start_line": start + 1,  # humans count from 1
                "end_line": end,
                "content": text,
            })
        if end == len(lines):
            break
    return chunks


def chunk_repo(files: list[dict], chunk_lines: int = CHUNK_LINES, overlap: int = OVERLAP) -> list[dict]:
    """Chunk every file in the repo."""
    all_chunks = []
    for f in files:
        all_chunks.extend(chunk_file(f["path"], f["content"], chunk_lines, overlap))
    return all_chunks


if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    files = read_files(repo_path)
    chunks = chunk_repo(files)

    print(f"Files: {len(files)}")
    print(f"Chunks: {len(chunks)}")
    print(f"Average chunk size: {sum(len(c['content']) for c in chunks) // len(chunks)} characters\n")

    sample = chunks[50]
    print(f"--- Sample chunk: {sample['file_path']} (lines {sample['start_line']}-{sample['end_line']}) ---")
    print(sample["content"])