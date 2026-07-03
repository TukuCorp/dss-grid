"""Plan 3, Phase 4 — Time-series / QSTS path."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.reporter import write_html_report, write_study_report, write_timeseries_csv


def test_solve_timeseries_returns_steps() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.solver import solve_timeseries

    results = solve_timeseries(Path("tests/fixtures/mini/Master.dss"), n_steps=24)
    assert len(results) == 24
    for r in results:
        assert r.step >= 0
        assert 0.0 <= r.hour < 25.0


def test_solve_timeseries_violations_non_negative() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.solver import solve_timeseries

    results = solve_timeseries(Path("tests/fixtures/mini/Master.dss"), n_steps=24)
    for r in results:
        assert r.n_overvoltages >= 0
        assert r.n_undervoltages >= 0
        assert r.n_xfmr_overloads >= 0
        assert r.n_line_overloads >= 0


def test_write_timeseries_csv(tmp_path: Path) -> None:
    class FakeResult:
        step = 0
        hour = 0.5
        converged = True
        min_pu_voltage = 0.98
        max_pu_voltage = 1.02
        total_power_kw = 100.0
        losses_kw = 5.0
        pct_losses = 5.0
        n_overvoltages = 0
        n_undervoltages = 0
        n_xfmr_overloads = 0
        n_line_overloads = 0
        reverse_flow = False

    path = write_timeseries_csv(tmp_path, [FakeResult()])
    assert path.exists()
    assert path.name == "timeseries.csv"
    content = path.read_text()
    assert "Step" in content
    assert "Hour" in content


def test_study_report_with_timeseries_csv(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    (tmp_path / "timeseries.csv").write_text(
        "Step,Hour,Converged,Min p.u. voltage,Max p.u. voltage,Total power (kW),"
        "Losses (kW),Losses (%),Overvoltages,Undervoltages,Transformer overloads,"
        "Line overloads,Reverse flow\n"
        "0,0.5,True,0.98,1.02,100.0,5.0,5.0,0,0,0,0,False\n"
        "1,1.5,True,0.97,1.03,110.0,6.0,5.5,1,0,0,0,False\n"
    )
    content = write_study_report(tmp_path).read_text()
    assert "Time-Series Analysis (QSTS)" in content
    assert "0.98" in content


def test_html_report_with_timeseries_csv(tmp_path: Path) -> None:
    (tmp_path / "timeseries.csv").write_text(
        "Step,Hour,Converged,Min p.u. voltage,Max p.u. voltage,Total power (kW),"
        "Losses (kW),Losses (%),Overvoltages,Undervoltages,Transformer overloads,"
        "Line overloads,Reverse flow\n"
        "0,0.5,True,0.98,1.02,100.0,5.0,5.0,0,0,0,0,False\n"
        "1,1.5,True,0.97,1.03,110.0,6.0,5.5,1,0,0,0,False\n"
    )
    html_path = write_html_report(tmp_path)
    assert html_path.exists()
    content = html_path.read_text()
    assert "QSTS" in content
