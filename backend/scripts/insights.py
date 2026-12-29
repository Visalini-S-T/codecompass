from collections import Counter

from db import Chunk
from llm import ask_llm_json

CONFIG_NAMES = {
    "package.json", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt",
    "pom.xml", "build.gradle", "go.mod", "cargo.toml", "dockerfile",
    "docker-compose.yml", "docker-compose.yaml", "makefile",
}
ENTRY_NAMES = {
    "main.py", "app.py", "manage.py", "cli.py", "__main__.py", "__init__.py",
    "index.js", "index.ts", "server.js", "server.ts", "main.go", "main.java",
}

PROMPT = """You are a senior engineer writing an onboarding briefing for a developer who just joined this project.
Use ONLY the material below. Do not invent files, commands, or features.
If something is not covered by the material, leave it out or use an empty list.

Return a single JSON object with exactly these keys:
{{
  "purpose": "2-3 plain sentences: what the project is and who uses it",
  "tech_stack": ["language, framework, or tool"],
  "how_to_run": ["short step"],
  "key_concepts": [{{"name": "...", "description": "one sentence"}}],
  "reading_order": [{{"path": "...", "why": "one sentence"}}]
}}

Rules:
- tech_stack: at most 8 items.
- how_to_run: only steps that appear in the material, such as install and run commands. Use an empty list if there are none.
- key_concepts: 3 to 5 items.
- reading_order: 5 to 8 files a newcomer should read first, in order. Each "path" must be copied exactly from the file list below.

PROJECT: {name}

FILE LIST:
{tree}

{sections}
"""


def norm(path: str) -> str:
    return path.replace("\\", "/")


def file_text(db, repo_id: str, path: str, max_chars: int) -> str:
    """Rebuild a file from its stored chunks, dropping the overlapping lines."""
    rows = (
        db.query(Chunk)
        .filter(Chunk.repo_id == repo_id, Chunk.file_path == path)
        .order_by(Chunk.start_line)
        .all()
    )
    lines, last_end, size = [], 0, 0
    for r in rows:
        chunk_lines = r.content.split("\n")
        skip = max(0, last_end - r.start_line + 1)
        for line in chunk_lines[skip:]:
            lines.append(line)
            size += len(line) + 1
        last_end = max(last_end, r.end_line)
        if size > max_chars:
            break
    return "\n".join(lines)[:max_chars]


def tree_text(paths: list[str], limit: int = 250) -> str:
    if len(paths) <= limit:
        return "\n".join(paths)
    # Big repo: summarize by folder instead of listing every file
    folders = Counter(p.rsplit("/", 1)[0] if "/" in p else "." for p in paths)
    lines = [f"{folder}/  ({n} files)" for folder, n in sorted(folders.items())]
    return "\n".join(lines[:limit])


def clean(data: dict, valid_paths: set) -> dict:
    """Force the model's answer into the exact shape the frontend expects."""
    def s(x, n):
        return str(x).strip()[:n] if x is not None else ""

    def as_list(x):
        return x if isinstance(x, list) else []

    out = {
        "purpose": s(data.get("purpose"), 1200),
        "tech_stack": [s(i, 80) for i in as_list(data.get("tech_stack"))][:10],
        "how_to_run": [s(i, 300) for i in as_list(data.get("how_to_run"))][:10],
        "key_concepts": [],
        "reading_order": [],
    }
    for c in as_list(data.get("key_concepts"))[:6]:
        if isinstance(c, dict):
            out["key_concepts"].append(
                {"name": s(c.get("name"), 80), "description": s(c.get("description"), 400)}
            )
    for r in as_list(data.get("reading_order"))[:10]:
        if isinstance(r, dict):
            path = s(r.get("path"), 300).replace("\\", "/").removeprefix("./")
            if path in valid_paths:   # drop files the model made up
                out["reading_order"].append({"path": path, "why": s(r.get("why"), 300)})
    return out


def generate_insights(db, repo_id: str, repo_name: str) -> dict:
    originals = [
        p for (p,) in db.query(Chunk.file_path).filter(Chunk.repo_id == repo_id).distinct().all()
    ]
    if not originals:
        raise ValueError("No indexed files for this repo")

    by_norm = {norm(p): p for p in originals}
    paths = sorted(by_norm)

    readme = next((p for p in paths if "/" not in p and p.lower().startswith("readme")), None)
    configs = [p for p in paths if "/" not in p and p.lower() in CONFIG_NAMES][:3]
    entries = sorted(
        (p for p in paths if p.rsplit("/", 1)[-1] in ENTRY_NAMES),
        key=lambda p: (p.count("/"), p),
    )[:3]

    sections = []
    if readme:
        sections.append(f"README ({readme}):\n{file_text(db, repo_id, by_norm[readme], 6000)}")
    for p in configs:
        sections.append(f"CONFIG FILE ({p}):\n{file_text(db, repo_id, by_norm[p], 2000)}")
    for p in entries:
        sections.append(f"ENTRY FILE ({p}), first lines:\n{file_text(db, repo_id, by_norm[p], 2500)}")

    prompt = PROMPT.format(
        name=repo_name,
        tree=tree_text(paths),
        sections="\n\n".join(sections),
    )
    data = ask_llm_json(prompt)
    if not isinstance(data, dict):
        raise ValueError("The model did not return a JSON object")

    result = clean(data, set(paths))
    result["files_indexed"] = len(paths)
    return result
    