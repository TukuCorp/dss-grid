"""Plan 3, Phase 5 — Regulator / LTC / cap-bank interaction."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.reporter import write_controls_comparison_csv, write_study_report


def test_controls_present_detects_mini_has_no_controls() -> None:
    pytest.importorskip("opendssdirect")
    import opendssdirect as dss

    from dss_grid.checks import controls_present
    from dss_grid.solver import _command

    _command(dss, "Clear")
    _command(dss, 'Redirect "tests/fixtures/mini/Master.dss"')
    _command(dss, "Solve")
    ctrl = controls_present(dss)
    assert ctrl["regulator"] is False
    assert ctrl["capacitor"] is False


def test_controls_comparison_returns_keys() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.hosting_capacity import controls_comparison

    result = controls_comparison(Path("tests/fixtures/mini/Master.dss"))
    for key in (
        "hc_with_controls_sg",
        "hc_without_controls_sg",
        "hc_with_controls_of",
        "hc_without_controls_of",
        "delta_sg",
        "delta_of",
        "regulator_present",
        "capacitor_present",
    ):
        assert key in result


def test_controls_comparison_no_controls_delta_zero() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.hosting_capacity import controls_comparison

    result = controls_comparison(Path("tests/fixtures/mini/Master.dss"))
    assert result["regulator_present"] is False
    assert result["capacitor_present"] is False


def test_write_controls_comparison_csv(tmp_path: Path) -> None:
    result = {
        "hc_with_controls_sg": 100.0,
        "hc_without_controls_sg": 95.0,
        "hc_with_controls_of": 90.0,
        "hc_without_controls_of": 85.0,
        "delta_sg": 5.0,
        "delta_of": 5.0,
        "regulator_present": True,
        "capacitor_present": False,
    }
    path = write_controls_comparison_csv(tmp_path, result)
    assert path.exists()
    assert path.name == "controls_comparison.csv"
    content = path.read_text()
    assert "HC with controls (ICA-SG %)" in content
    assert "Regulator present" in content


def test_study_report_with_controls_csv(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    (tmp_path / "controls_comparison.csv").write_text(
        "Metric,Value\n"
        "HC with controls (ICA-SG %),100.0\n"
        "HC without controls (ICA-SG %),95.0\n"
        "HC with controls (ICA-OF %),90.0\n"
        "HC without controls (ICA-OF %),85.0\n"
        "Delta ICA-SG (pp),5.0\n"
        "Delta ICA-OF (pp),5.0\n"
        "Regulator present,True\n"
        "Capacitor control present,False\n"
    )
    content = write_study_report(tmp_path).read_text()
    assert "Voltage-Control Comparison" in content
    assert "Regulator / LTC present" in content
    assert "100.0" in content
    assert "Capacitor control present" in content
