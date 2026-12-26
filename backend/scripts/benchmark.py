import os
import numpy as np

from ingest import clone_repo, read_files
from chunker import chunk_repo
from embedder import embed_chunks, search, CACHE_FILE

# (question, [files that would be a correct answer])
TESTS = [
    ("How does click show a progress bar?",
     ["src/click/termui.py", "src/click/_termui_impl.py", "docs/utils.md"]),
    ("How does shell completion work?",
     ["src/click/shell_completion.py", "docs/shell-completion.md"]),
    ("How do I prompt the user for input?",
     ["src/click/termui.py", "docs/prompts.md"]),
    ("How do I ask the user for yes/no confirmation?",
     ["src/click/termui.py", "docs/prompts.md"]),
    ("How are custom parameter types like Choice implemented?",
     ["src/click/types.py", "docs/parameter-types.md"]),
    ("How do I test a command line application?",
     ["src/click/testing.py", "docs/testing.md"]),
    ("How does click print colored text?",
     ["src/click/termui.py", "docs/utils.md"]),
    ("How do I create a command group with subcommands?",
     ["src/click/core.py", "docs/commands.md", "docs/commands-and-groups.md"]),
    ("What exceptions does click raise for usage errors?",
     ["src/click/exceptions.py"]),
    ("How is help text formatted?",
     ["src/click/formatting.py", "src/click/core.py"]),
    ("How do I get the current context?",
     ["src/click/globals.py", "src/click/core.py"]),
    ("How does click parse command line arguments?",
     ["src/click/core.py", "docs/arguments.md"]),
    ("How do I open a pager or an editor?",
     ["src/click/_termui_impl.py", "src/click/termui.py"]),
    ("How do I read a file passed as an option?",
     ["src/click/types.py", "docs/parameter-types.md", "docs/handling-files.md"]),
    ("How do environment variables work with options?",
     ["docs/options.md", "src/click/core.py"]),
    ("How does the echo function work?",
     ["src/click/utils.py", "docs/utils.md"]),
    ("How does the @click.option decorator work?",
     ["src/click/decorators.py", "docs/options.md"]),
    ("How do I make a password prompt that hides the input?",
     ["src/click/termui.py", "docs/prompts.md"]),
    ("How does click handle unicode and colors on Windows?",
     ["src/click/_winconsole.py", "src/click/_compat.py"]),
    ("How is help text wrapped and indented?",
     ["src/click/_textwrap.py", "src/click/formatting.py"]),
    ("How do I run a command in a test and capture its output?",
     ["src/click/testing.py", "docs/testing.md"]),
    ("What happens when the user presses Ctrl+C?",
     ["src/click/exceptions.py", "src/click/core.py"]),
    ("How do I make an option required or give it a default value?",
     ["src/click/core.py", "docs/options.md"]),
    ("How does click detect whether output goes to a terminal?",
     ["src/click/_compat.py", "src/click/utils.py", "src/click/termui.py"]),
    ("How do I read a single keypress without waiting for Enter?",
     ["src/click/termui.py", "src/click/_termui_impl.py"]),
    ("How do I raise a custom error for a bad parameter value?",
     ["src/click/exceptions.py", "docs/parameter-types.md"]),
    ("How do I find the right folder for config files?",
     ["src/click/utils.py", "docs/utils.md"]),
    ("How does click open files lazily?",
     ["src/click/utils.py", "src/click/types.py", "docs/handling-files.md"]),
    ("How do I clear the terminal screen?",
     ["src/click/termui.py", "docs/utils.md"]),
    ("How do I share state between commands using the context object?",
     ["src/click/core.py", "src/click/globals.py"]),
]

K_VALUES = [1, 3, 6]


def norm(path: str) -> str:
    return path.replace("\\", "/")


def run_benchmark(chunks, embeddings):
    hits = {k: 0 for k in K_VALUES}
    for question, expected in TESTS:
        results = search(question, chunks, embeddings, top_k=max(K_VALUES))
        found_files = [norm(c["file_path"]) for c, _ in results]
        status = []
        for k in K_VALUES:
            hit = any(f in expected for f in found_files[:k])
            hits[k] += hit
            status.append("Y" if hit else "-")
        print(f"[{' '.join(status)}] {question}")
        if not any(f in expected for f in found_files[:max(K_VALUES)]):
            print(f"      got: {found_files[:3]}")
    total = len(TESTS)
    print("\n=== Retrieval hit rate ===")
    for k in K_VALUES:
        print(f"Top-{k}: {hits[k]}/{total} = {hits[k] / total:.0%}")


if __name__ == "__main__":
    repo_path = clone_repo("https://github.com/pallets/click")
    chunks = chunk_repo(read_files(repo_path))
    if os.path.exists(CACHE_FILE) and len(np.load(CACHE_FILE)) == len(chunks):
        embeddings = np.load(CACHE_FILE)
    else:
        embeddings = embed_chunks(chunks)
        np.save(CACHE_FILE, embeddings)
    run_benchmark(chunks, embeddings)