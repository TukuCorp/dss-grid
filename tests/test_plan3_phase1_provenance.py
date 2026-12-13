"""Plan 3, Phase 1 — Run provenance & assumptions capture."""

from __future__ import annotations

import json
from pathlib import Path

from dss_grid.reporter import write_run_meta


def test_write_run_meta_creates_file(tmp_path: Path) -> None:
    master = tmp_path / "Master.dss"
    master.write_text("Clear\nNew Circuit.test\n")
    path = write_run_meta(tmp_path, master)
    assert path.exists()
    assert path.name == "run_meta.json"


def test_run_meta_contains_required_keys(tmp_path: Path) -> None:
    master = tmp_path / "Master.dss"
    master.write_text("Clear\n")
    path = write_run_meta(tmp_path, master)
    meta = json.loads(path.read_text())
    for key in (
        "master_file",
        "master_file_sha256_16",
        "scenarios",
        "voltage_bounds",
        "loading_bounds",
        "voltage_step_pct",
        "dss_grid_version",
        "timestamp",
    ):
        assert key in meta, f"missing key: {key}"


def test_run_meta_records_scenarios(tmp_path: Path) -> None:
    master = tmp_path / "Master.dss"
    master.write_text("Clear\n")
    scenarios = [
        {"name": "peak", "load_mult": 1.0},
        {"name": "min_load", "load_mult": 0.3},
    ]
    path = write_run_meta(tmp_path, master, scenarios=scenarios)
    meta = json.loads(path.read_text())
    assert len(meta["scenarios"]) == 2
    assert meta["scenarios"][1]["name"] == "min_load"


def test_run_meta_hashes_master_file(tmp_path: Path) -> None:
    master = tmp_path / "Master.dss"
    master.write_text("Clear\nNew Circuit.test\nSolve\n")
    path = write_run_meta(tmp_path, master)
    meta = json.loads(path.read_text())
    assert len(meta["master_file_sha256_16"]) == 16


def test_run_meta_extra_fields(tmp_path: Path) -> None:
    master = tmp_path / "Master.dss"
    master.write_text("Clear\n")
    path = write_run_meta(
        tmp_path,
        master,
        extra={"command": "hca", "penetrations": [0, 50, 100]},
    )
    meta = json.loads(path.read_text())
    assert meta["command"] == "hca"
    assert meta["penetrations"] == [0, 50, 100]


def test_run_meta_missing_file(tmp_path: Path) -> None:
    path = write_run_meta(tmp_path, tmp_path / "nonexistent.dss")
    meta = json.loads(path.read_text())
    assert meta["master_file_sha256_16"] == ""
