import ast

from ingest import clone_repo, read_files
from chunker import chunk_file

MAX_LINES = 60   # functions longer than this get split into windows


def _window(path, lines, start, end, symbol, size, overlap):
    """Line-window chunks for lines[start:end] (0-based, end exclusive)."""
    chunks = []
    step = size - overlap
    pos = start
    while pos < end:
        stop = min(pos + size, end)
        text = "\n".join(lines[pos:stop])
        if text.strip():
            chunks.append({
                "file_path": path,
                "start_line": pos + 1,
                "end_line": stop,
                "content": text,
                "symbol": symbol,
            })
        if stop == end:
            break
        pos += step
    return chunks


def _node_start(node):
    """0-based start line, including decorators."""
    starts = [node.lineno] + [d.lineno for d in node.decorator_list]
    return min(starts) - 1


def chunk_python(path, content, max_lines=MAX_LINES):
    """Split a Python file into one chunk per function / method / class."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return chunk_file(path, content, 30, 5)

    lines = content.splitlines()
    func_types = (ast.FunctionDef, ast.AsyncFunctionDef)
    ranges = []  # (start0, end_exclusive, symbol)

    for node in tree.body:
        if isinstance(node, func_types):
            ranges.append((_node_start(node), node.end_lineno, node.name))
        elif isinstance(node, ast.ClassDef):
            methods = [n for n in node.body if isinstance(n, func_types)]
            if methods and (node.end_lineno - _node_start(node)) > max_lines:
                first = min(_node_start(m) for m in methods)
                ranges.append((_node_start(node), first, node.name))  # class header
                for m in methods:
                    ranges.append((_node_start(m), m.end_lineno, f"{node.name}.{m.name}"))
            else:
                ranges.append((_node_start(node), node.end_lineno, node.name))

    ranges.sort()
    chunks = []
    cursor = 0
    for start, end, symbol in ranges:
        if start > cursor:  # imports, constants, class attributes between definitions
            chunks.extend(_window(path, lines, cursor, start, "", 30, 5))
        if end - start > max_lines:
            chunks.extend(_window(path, lines, start, end, symbol, max_lines, 10))
        else:
            text = "\n".join(lines[start:end])
            if text.strip():
                chunks.append({
                    "file_path": path,
                    "start_line": start + 1,
                    "end_line": end,
                    "content": text,
                    "symbol": symbol,
                })
        cursor = max(cursor, end)
    if cursor < len(lines):
        chunks.extend(_window(path, lines, cursor, len(lines), "", 30, 5))
    return chunks


def chunk_repo_ast(files, line_size=30, overlap=5, max_lines=MAX_LINES):
    """Python files by function/class, everything else by line windows."""
    all_chunks = []
    for f in files:
        if f["path"].endswith(".py"):
            all_chunks.extend(chunk_python(f["path"], f["content"], max_lines))
        else:
            all_chunks.extend(chunk_file(f["path"], f["content"], line_size, overlap))
    return all_chunks


if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    files = read_files(repo_path)
    chunks = chunk_repo_ast(files)
    print(f"Chunks: {len(chunks)}")
    sample = next(c for c in chunks if c.get("symbol") and c["file_path"].endswith("termui.py"))
    print(f"\n--- {sample['file_path']}  symbol={sample['symbol']}  lines {sample['start_line']}-{sample['end_line']} ---")
    print(sample["content"][:600])