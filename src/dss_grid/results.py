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
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"


def sha256_file(path: Path) -> str:
    """Return the full 64-hex SHA-256 digest of ``path``'s bytes."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def collect_input_files(master_file: Path) -> list[Path]:
    """Return ``master_file`` plus every sibling ``*.dss`` file, sorted.

    OpenDSS models are multi-file (``Redirect``-ed Lines.dss, Loads.dss, ...)
    conventionally living beside ``Master.dss``. This does not parse
    ``Redirect`` statements — it simply hashes every ``.dss`` file in the same
    directory as the master file.
    """
    master_file = Path(master_file)
    files: list[Path] = []
    if master_file.exists():
        files.append(master_file)
    parent = master_file.parent
    if parent.exists():
        for sibling in sorted(parent.glob("*.dss")):
            if sibling != master_file and sibling not in files:
                files.append(sibling)
    return files


def git_commit(cwd: Path | None = None) -> str:
    """Return the current HEAD commit hex, or ``"unknown"`` on any failure."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd is not None else None,
            timeout=10,
        )
        if proc.returncode == 0:
            commit = proc.stdout.strip()
            if commit:
                return commit
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def write_manifest(
    run_dir: Path,
    *,
    command: str,
    master_file: Path,
    config: dict[str, Any] | None = None,
) -> Path:
    """Write ``run_dir/manifest.json``: version, commit, input hashes, config.

    Returns the path written.
    """
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    try:
        import dss_grid

        dss_grid_version = dss_grid.__version__
    except Exception:
        dss_grid_version = "unknown"

    input_files = [
        {"path": str(p), "sha256": sha256_file(p)} for p in collect_input_files(master_file)
    ]

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "dss_grid_version": dss_grid_version,
        "git_commit": git_commit(),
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
