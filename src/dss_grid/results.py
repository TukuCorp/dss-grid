"""Typed result envelopes + per-run provenance manifest.

Persisted *beside* the existing CSV outputs (never replacing them): a
``manifest.json`` capturing input file hashes, resolved config, and tool
version/commit, plus one ``<kind>.json`` result envelope per logical result.
This is the machine-truth layer; the CSVs remain the human/figure interface.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

# 1.1 (2026-07-25, PHASE-04 of the criteria-integrity plan): manifests gained
# `git_dirty` and `collect_input_files` gained Redirect/Compile resolution,
# sidecar inclusion, and `extra_inputs` — the recorded input-file set for a
# manifest written under 1.0 is not directly comparable to one written under
# 1.1 (see `runs_registry.diff_runs`).
SCHEMA_VERSION = "1.1"


def sha256_file(path: Path) -> str:
    """Return the full 64-hex SHA-256 digest of ``path``'s bytes."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _resolve_redirect_ref(raw: str, base_dir: Path) -> Path:
    """Resolve one ``Redirect``/``Compile`` argument to a path.

    Strips a trailing OpenDSS ``!`` inline comment and surrounding double
    quotes, then resolves relative to ``base_dir`` (the containing file's
    directory).
    """
    text = raw.strip()
    bang = text.find("!")
    if bang != -1:
        text = text[:bang].strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    return base_dir / text


def collect_input_files(
    master_file: Path, extra_inputs: Sequence[Path] | None = None
) -> list[Path]:
    """Return every file a run depends on, master file first.

    Includes: ``master_file``; every ``.dss`` file it (transitively)
    ``Redirect``s or ``Compile``s into, resolved relative to each
    referencing file's own directory; every sibling ``*.dss`` file in the
    master file's directory; the ``interrupting_ratings.yaml`` sidecar when
    present beside the master file; and every existing path in
    ``extra_inputs``. Missing referenced files are silently skipped — an
    OpenDSS model may reference optional files. A visited-set plus a hard
    recursion depth limit of 10 guard against ``Redirect`` cycles. The
    result is de-duplicated (by resolved path) and sorted by resolved path
    string, with ``master_file`` first when present.
    """
    master_file = Path(master_file)
    found: list[Path] = []
    seen: set[Path] = set()
    walked: set[Path] = set()

    def _add(path: Path) -> None:
        # Directories are never hashable inputs — a multi-feeder command
        # (e.g. `batch`/`hca-map`) may pass a discovery root as `master_file`
        # for provenance purposes; skip it rather than let `sha256_file`
        # crash trying to open a directory (raises PermissionError on
        # Windows, IsADirectoryError on POSIX).
        if not path.exists() or path.is_dir():
            return
        try:
            key = path.resolve()
        except OSError:
            return
        if key in seen:
            return
        seen.add(key)
        found.append(path)

    def _walk_redirects(path: Path, depth: int) -> None:
        if depth > 10 or not path.exists():
            return
        try:
            key = path.resolve()
        except OSError:
            return
        if key in walked:
            return
        walked.add(key)
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            token, _, rest = stripped.partition(" ")
            if token.lower() in ("redirect", "compile") and rest.strip():
                ref = _resolve_redirect_ref(rest, path.parent)
                _add(ref)
                _walk_redirects(ref, depth + 1)

    if master_file.exists():
        _add(master_file)
        _walk_redirects(master_file, 0)

    parent = master_file.parent
    if parent.exists():
        for sibling in sorted(parent.glob("*.dss")):
            _add(sibling)

    _add(parent / "interrupting_ratings.yaml")

    for extra in extra_inputs or []:
        _add(Path(extra))

    if master_file in found:
        others = sorted((p for p in found if p != master_file), key=lambda p: str(p.resolve()))
        return [master_file, *others]
    return sorted(found, key=lambda p: str(p.resolve()))


def _package_tree() -> Path:
    """The installed dss-grid package's own directory.

    ``git_commit``/``git_dirty`` resolve against this tree (not the process
    CWD) so an installed user's manifest records the dss-grid checkout's HEAD
    instead of whatever unrelated repository the command happened to run in.
    """
    return Path(__file__).resolve().parent


def git_commit(cwd: Path | None = None) -> str:
    """Return the current HEAD commit hex, or ``"unknown"`` on any failure.

    ``cwd=None`` resolves to the installed package's directory, not the
    process CWD — the dss-grid manifest should describe the dss-grid code
    that produced it.
    """
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd is not None else str(_package_tree()),
            timeout=10,
        )
        if proc.returncode == 0:
            commit = proc.stdout.strip()
            if commit:
                return commit
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def git_dirty(cwd: Path | None = None) -> bool:
    """Return ``True`` when the working tree has uncommitted changes.

    Runs ``git status --porcelain``; ``True`` when its output is non-empty,
    ``False`` on any failure (matching :func:`git_commit`'s "unknown on
    failure" posture — a manifest should never crash a run because git is
    unavailable). Resolves against the installed package tree like
    :func:`git_commit`.
    """
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd is not None else str(_package_tree()),
            timeout=10,
        )
        if proc.returncode == 0:
            return bool(proc.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def git_repo(cwd: Path | None = None) -> str | None:
    """Return the git working-tree root containing the package tree, or ``None``.

    Lets a reader interpret ``manifest.git_commit`` — the tree it came from —
    instead of guessing. ``None`` for an installed wheel outside a git checkout.
    """
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd is not None else str(_package_tree()),
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def write_manifest(
    run_dir: Path,
    *,
    command: str,
    master_file: Path,
    config: dict[str, Any] | None = None,
    extra_inputs: Sequence[Path] | None = None,
) -> Path:
    """Write ``run_dir/manifest.json``: version, commit, dirty flag, input hashes, config.

    ``extra_inputs`` (e.g. a study YAML path) are folded into the hashed
    input-file set via :func:`collect_input_files`. Returns the path written.
    """
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    try:
        import dss_grid

        dss_grid_version = dss_grid.__version__
    except Exception:
        dss_grid_version = "unknown"

    input_files = [
        {"path": str(p), "sha256": sha256_file(p)}
        for p in collect_input_files(master_file, extra_inputs=extra_inputs)
    ]

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "dss_grid_version": dss_grid_version,
        "git_commit": git_commit(),
        "git_dirty": git_dirty(),
        "git_repo": git_repo(),
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "command": command,
        "input_files": input_files,
        "config": config or {},
        "output_dir": str(run_dir),
    }

    path = run_dir / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    return path


def dump_result_json(run_dir: Path, kind: str, result: Any) -> Path:
    """Write ``run_dir/<kind>.json`` — a typed, versioned result envelope.

    ``result`` must be JSON-serializable (dict, list, or a value accepted by
    ``json.dumps(..., default=str)``); dataclasses should be passed through
    ``dataclasses.asdict`` and pydantic models through ``model_dump(mode="json")``
    by the caller before reaching this function.
    """
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    try:
        import dss_grid

        dss_grid_version = dss_grid.__version__
    except Exception:
        dss_grid_version = "unknown"

    envelope = {
        "schema_version": SCHEMA_VERSION,
        "dss_grid_version": dss_grid_version,
        "kind": kind,
        "result": result,
    }

    path = run_dir / f"{kind}.json"
    path.write_text(json.dumps(envelope, indent=2, default=str), encoding="utf-8")
    return path
