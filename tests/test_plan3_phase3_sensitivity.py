"""Plan 3, Phase 3 — Sensitivity analysis section."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dss_grid.reporter import write_study_report


@pytest.mark.skip(reason="requires opendssdirect and the mini fixture")
def test_sensitivity_sweep_returns_rows() -> None:
    from dss_grid.hosting_capacity import sensitivity_sweep

    rows = sensitivity_sweep(Path("tests/fixtures/mini/Master.dss"))
    params = {r["parameter"] for r in rows}
    assert "base" in params
    assert "lower_pu" in params
    assert "upper_pu" in params
    assert "voltage_step_pct" in params
    assert "transformer_max_pu" in params
    assert "line_max_pu" in params


@pytest.mark.skip(reason="requires opendssdirect and the mini fixture")
def test_sensitivity_sweep_base_has_hc() -> None:
    from dss_grid.hosting_capacity import sensitivity_sweep

    rows = sensitivity_sweep(Path("tests/fixtures/mini/Master.dss"))
    base = next(r for r in rows if r["parameter"] == "base")
    assert isinstance(base["hc_sg_peak"], float)
    assert isinstance(base["hc_sg_min"], float)


def test_study_report_with_sensitivity_csv(tmp_path: Path) -> None:
    meta = {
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
    (tmp_path / "run_meta.json").write_text(json.dumps(meta))
    (tmp_path / "sensitivity.csv").write_text(
        "parameter,label,delta,value,hc_sg_peak,hc_of_peak,hc_sg_min,hc_of_min,"
        "binding_criterion\n"
        "base,base,0,base,100.0,100.0,150.0,150.0,none\n"
        "upper_pu,voltage upper bound,0.01,1.06,120.0,120.0,170.0,170.0,none\n"
        "lower_pu,voltage lower bound,-0.01,0.94,90.0,90.0,140.0,140.0,none\n"
    )
    content = write_study_report(tmp_path).read_text()
    assert "Sensitivity Analysis" in content
    assert "base" in content
    assert "voltage upper bound" in content
    assert "120.0" in content
