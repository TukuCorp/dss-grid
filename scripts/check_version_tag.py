#!/usr/bin/env python
"""Fail when pyproject.toml's version does not match the newest v* tag.

Run locally (``python scripts/check_version_tag.py``) and in CI (the
``version-tag`` job in ``.github/workflows/ci.yml``). Standard library only,
so it runs before any ``pip install``.

Exit codes:
  0 — ``v{[project].version}`` equals the newest ``v*`` tag reachable from
      HEAD, or ``DSS_GRID_ALLOW_UNTAGGED=1`` is set (the in-development
      escape hatch for commits pushed between a version bump and its tag).
  1 — mismatch (both values are named on stderr), or no ``v*`` tag is
      reachable from HEAD at all.
  2 — pyproject.toml is missing or has no ``[project].version``.
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tomllib

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def read_pyproject_version(pyproject_path: pathlib.Path) -> str:
    """Return the ``[project].version`` string (e.g. ``"1.22.0"``).

    Raises ``SystemExit(2)`` with a stderr message when the file or the key
    is missing.
    """
    try:
        text = pyproject_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"error: {pyproject_path} not found", file=sys.stderr)
        raise SystemExit(2)
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        print(f"error: {pyproject_path} is not valid TOML: {exc}", file=sys.stderr)
        raise SystemExit(2)
    version = data.get("project", {}).get("version")
    if not version:
        print(f"error: no [project].version in {pyproject_path}", file=sys.stderr)
        raise SystemExit(2)
    return str(version)


def newest_reachable_tag() -> str | None:
    """Return the newest ``v*`` tag reachable from HEAD, or ``None``.

    Returns ``None`` when ``git describe`` finds no matching tag (an empty
    tag namespace) or when git cannot run (e.g. a broken/shallow clone) —
    callers report it as "no v* tag reachable" rather than a traceback.
    """
    try:
        proc = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0", "--match", "v*"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def main() -> int:
    if os.environ.get("DSS_GRID_ALLOW_UNTAGGED") == "1":
        return 0
    version = read_pyproject_version(_REPO_ROOT / "pyproject.toml")
    tag = newest_reachable_tag()
    if tag is None:
        print(
            "error: no v* tag reachable from HEAD (git describe found none; "
            "a shallow clone also causes this — fetch with full history)",
            file=sys.stderr,
        )
        return 1
    if f"v{version}" != tag:
        print(
            f"error: pyproject.toml version {version} does not match the newest "
            f"reachable tag {tag}; push the tag v{version} (one tag per push) or "
            "set DSS_GRID_ALLOW_UNTAGGED=1 for an in-development commit",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
