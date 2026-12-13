"""Fail if a tracked file holds a term from the git-ignored client list, or is ignored."""
import re
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> list[str]:
    out = subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8")
    return out.stdout.splitlines()


terms = Path("tests/private/client_terms.txt").read_text(encoding="utf-8").split("\n")
pattern = re.compile("|".join(t for t in terms if t), re.IGNORECASE)
hits = [f for f in git("ls-files") if pattern.search(f)]
for name in git("ls-files"):
    path = Path(name)
    if path.is_file() and pattern.search(path.read_bytes().decode("utf-8", "ignore")):
        hits.append(name)
hits += git("ls-files", "-ci", "--exclude-standard")
print(f"tracked={len(git('ls-files'))} hits={len(hits)}")
sys.exit("\n".join(hits) if hits else 0)
