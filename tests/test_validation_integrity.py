"""PHASE-01 (2026-07-25 plan) — validation cannot PASS having compared zero buses."""

from __future__ import annotations

from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def _base_metrics(**overrides: float | int):
    from dss_grid.validation import ValidationMetrics

    values: dict = {
        "n_buses": 1,
        "voltage_rmse_pu": 0.0,
        "voltage_max_abs_err_pu": 0.0,
        "violation_jaccard": 1.0,
        "xfmr_loading_max_abs_err_pu": 0.0,
        "line_loading_max_abs_err_pu": 0.0,
        "summary_loss_rel_err": 0.0,
        "n_shared_loading_elements": 0,
    }
    values.update(overrides)
    return ValidationMetrics(**values)


def test_zero_shared_buses_fails_even_with_perfect_metrics() -> None:
    metrics = _base_metrics(n_buses=0)
    assert metrics.passes() is False


def test_one_shared_bus_with_perfect_metrics_passes() -> None:
    metrics = _base_metrics(n_buses=1)
    assert metrics.passes() is True


def test_failure_reasons_zero_buses() -> None:
    from dss_grid.validation import failure_reasons

    metrics = _base_metrics(n_buses=0)
    reasons = failure_reasons(metrics)
    assert len(reasons) == 1
    assert reasons[0].startswith("0 buses in common")


def test_failure_reasons_empty_when_passing() -> None:
    from dss_grid.validation import failure_reasons

    metrics = _base_metrics(n_buses=1)
    assert failure_reasons(metrics) == []


def test_failure_reasons_names_the_failing_metric() -> None:
    from dss_grid.validation import failure_reasons

    metrics = _base_metrics(n_buses=5, voltage_rmse_pu=0.5)
    reasons = failure_reasons(metrics)
    assert len(reasons) == 1
    assert "voltage_rmse_pu" in reasons[0]


def test_validate_fails_on_renamed_buses(tmp_path: Path) -> None:
    """The realistic failure: partner export uses different bus/element names.

    Reproduces the vacuous-PASS defect this phase closes: before this phase,
    comparing a computed snapshot against a partner directory with every
    Bus/Name value suffixed ``_XX`` (i.e. sharing no keys at all) returned
    ``passed=True`` because every empty-intersection metric degrades to its
    perfect-agreement value.
    """
    pytest.importorskip("opendssdirect")
    pytest.importorskip("pandas")
    import pandas as pd

    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot
    from dss_grid.validation import validate

    analysis = analyze_snapshot(MINI)
    computed_dir = tmp_path / "computed"
    write_snapshot_csvs(computed_dir, analysis)

    partner_dir = tmp_path / "partner"
    partner_dir.mkdir(parents=True, exist_ok=True)
    for f in computed_dir.glob("*.csv"):
        df = pd.read_csv(f)
        for col in ("Bus", "Name"):
            if col in df.columns:
                df[col] = df[col].astype(str) + "_XX"
        df.to_csv(partner_dir / f.name, index=False)

    result = validate(MINI, partner_dir, tmp_path / "out")

    assert result["passed"] is False
    assert result["metrics"]["n_buses"] == 0

    md_text = (tmp_path / "out" / "VALIDATION.md").read_text(encoding="utf-8")
    assert "**Overall: FAIL**" in md_text
    assert "0 buses in common" in md_text


def test_validate_fails_on_empty_partner_dir(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")

    from dss_grid.validation import validate

    empty_partner = tmp_path / "empty"
    empty_partner.mkdir(parents=True, exist_ok=True)

    result = validate(MINI, empty_partner, tmp_path / "out")

    assert result["passed"] is False
    assert result["metrics"]["n_buses"] == 0
