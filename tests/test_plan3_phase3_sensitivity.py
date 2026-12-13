"""Plan 3, Phase 3 — Sensitivity analysis section."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.reporter import write_study_report


def test_sensitivity_sweep_returns_rows() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.hosting_capacity import sensitivity_sweep

    rows = sensitivity_sweep(Path("tests/fixtures/mini/Master.dss"))
    params = {r["parameter"] for r in rows}
    assert "base" in params
    assert "lower_pu" in params
    assert "upper_pu" in params
    assert "voltage_step_pct" in params
    assert "transformer_max_pu" in params
    assert "line_max_pu" in params


def test_sensitivity_sweep_base_has_hc() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.hosting_capacity import sensitivity_sweep

    rows = sensitivity_sweep(Path("tests/fixtures/mini/Master.dss"))
    base = next(r for r in rows if r["parameter"] == "base")
    assert isinstance(base["hc_sg_peak"], float)
    assert isinstance(base["hc_sg_min"], float)


def test_study_report_with_sensitivity_csv(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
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
