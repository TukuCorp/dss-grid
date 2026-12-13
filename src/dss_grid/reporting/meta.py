"""Run provenance writer (``run_meta.json``).

Split out of the former monolithic ``dss_grid.reporter`` module; behaviour is
unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_run_meta(
    run_dir: Path,
    master_file: Path,
    scenarios: list[dict[str, Any]] | None = None,
    voltage: dict | None = None,
    loading: dict | None = None,
    voltage_step_pct: float = 0.03,
    extra: dict | None = None,
) -> Path:
    """Write ``run_meta.json`` capturing provenance + thresholds for a run.

    Records: master file path + hash, scenarios, criteria thresholds,
    dss-grid + opendssdirect versions, timestamp.
    """
    import hashlib
    import json
    import time

    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    master_file = Path(master_file)
    file_hash = ""
    # `master_file` may be a discovery root (directory), not a single model
    # file, for multi-feeder commands like `batch`/`hca-map` — skip hashing
    # rather than let `open()` raise (PermissionError on Windows,
    # IsADirectoryError on POSIX).
    if master_file.is_file():
        with open(master_file, "rb") as f:
            file_hash = hashlib.sha256(f.read()).hexdigest()[:16]

    try:
        import dss_grid

        dss_grid_version = dss_grid.__version__
    except Exception:
        dss_grid_version = "unknown"

    opendssdirect_version = "not-installed"
    try:
        import opendssdirect

        opendssdirect_version = getattr(opendssdirect, "__version__", "unknown")
    except Exception:
        pass

    meta = {
        "master_file": str(master_file),
        "master_file_sha256_16": file_hash,
        "scenarios": scenarios or [{"name": "peak", "load_mult": 1.0}],
        "voltage_bounds": voltage or {"upper_pu": 1.05, "lower_pu": 0.95},
        "loading_bounds": loading or {"transformer_max_pu": 1.0, "line_max_pu": 1.0},
        "voltage_step_pct": voltage_step_pct,
        "dss_grid_version": dss_grid_version,
        "opendssdirect_version": opendssdirect_version,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if extra:
        meta.update(extra)

    path = run_dir / "run_meta.json"
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return path
