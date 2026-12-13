"""Shared test fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


def _default_run_meta() -> dict[str, Any]:
    return {
        "master_file": "test.dss",
        "master_file_sha256_16": "abc",
        "scenarios": [{"name": "peak", "load_mult": 1.0}],
        "voltage_bounds": {"upper_pu": 1.05, "lower_pu": 0.95},
        "loading_bounds": {"transformer_max_pu": 1.0, "line_max_pu": 1.0},
        "voltage_step_pct": 0.03,
        "dss_grid_version": "0.1.0",
        "opendssdirect_version": "0.5",
        "timestamp": "2026-06-17T12:00:00",
    }


class FakeTextCommand:
    """Fake ``dss.Text`` recording every OpenDSS command string issued to it."""

    def __init__(self) -> None:
        self.commands: list[str] = []

    def Command(self, cmd: str) -> None:
        self.commands.append(cmd)


@pytest.fixture
def write_run_meta_json(tmp_path: Path):
    """Write a ``run_meta.json`` with sane defaults, overridable per-test."""

    def _write(**overrides: Any) -> Path:
        meta = {**_default_run_meta(), **overrides}
        path = tmp_path / "run_meta.json"
        path.write_text(json.dumps(meta))
        return path

    return _write
