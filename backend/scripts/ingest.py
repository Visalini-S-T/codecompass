import os
from git import Repo

SKIP_DIRS = {".git", "node_modules", "venv", "__pycache__", "dist", "build", "target"}
ALLOWED_EXT = {".py", ".js", ".ts", ".java", ".go", ".md", ".json", ".yml", ".yaml", ".html", ".css"}
MAX_FILE_SIZE = 200 * 1024  # 200 KB


def clone_repo(url: str, dest: str = "data/repos/test_repo") -> str:
    """Download only the latest version of a repo."""
    if not os.path.exists(dest):
        Repo.clone_from(url, dest, depth=1)
    return dest


def read_files(repo_path: str) -> list[dict]:
    """Return [{path, content}] for useful code files."""
    files = []
    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in filenames:
            full_path = os.path.join(root, name)
            ext = os.path.splitext(name)[1].lower()
            if ext not in ALLOWED_EXT:
                continue
            if os.path.getsize(full_path) > MAX_FILE_SIZE:
                continue
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except (UnicodeDecodeError, OSError):
                continue
            files.append({"path": os.path.relpath(full_path, repo_path), "content": content})
    return files


if __name__ == "__main__":
    path = clone_repo("https://github.com/pallets/click")
    files = read_files(path)
    print(f"Found {len(files)} files\n")
    for f in files[:10]:
        print(f["path"], "-", len(f["content"]), "characters")