"""The single choke point every output-producing command writes provenance through.

Before this module existed, every CLI command and ``studies.py`` function
called ``write_run_meta`` and (inconsistently — only 4 of ~15 commands)
``write_manifest`` directly, so most run directories never got a
``manifest.json`` at all. Every command with an ``--output-dir`` now calls
:func:`write_run_provenance` instead of calling either writer directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any


def write_run_provenance(
    run_dir: Path,
    *,
    command: str,
    master_file: Path,
    config: dict[str, Any] | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    voltage: dict[str, Any] | None = None,
    loading: dict[str, Any] | None = None,
    voltage_step_pct: float = 0.03,
    extra: dict[str, Any] | None = None,
    extra_inputs: Sequence[Path] | None = None,
) -> tuple[Path, Path]:
    """Write both ``manifest.json`` and ``run_meta.json`` for one run.

    ``config`` becomes ``manifest.json``'s resolved-config block (read back
    by :func:`dss_grid.reporting.study._criterion_status_strings` and by
    ``runs diff``'s config-change detection). ``scenarios``/``voltage``/
    ``loading``/``voltage_step_pct``/``extra`` are forwarded to
    :func:`dss_grid.reporting.meta.write_run_meta` unchanged — that file's
    consumers (``reporting/study.py``, ``tea.read_run_inputs``) are
    unaffected by this consolidation. ``extra_inputs`` are folded into the
    manifest's hashed input-file set (see
    :func:`dss_grid.results.collect_input_files`). Returns
    ``(manifest_path, run_meta_path)``.
    """
    from dss_grid.reporting.meta import write_run_meta
    from dss_grid.results import write_manifest

    manifest_path = write_manifest(
        run_dir,
        command=command,
        master_file=master_file,
        config=config,
        extra_inputs=extra_inputs,
    )
    run_meta_path = write_run_meta(
        run_dir,
        master_file,
        scenarios=scenarios,
        voltage=voltage,
        loading=loading,
        voltage_step_pct=voltage_step_pct,
        extra=extra,
    )
    return manifest_path, run_meta_path
