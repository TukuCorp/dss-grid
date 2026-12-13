"""Protection as a real, PV-aware, ratings-aware binding criterion.

Covers the PHASE-01 work of the 2026-07-17 execution plan: ``sweep()`` now
runs an in-place (PV-scaling-preserving) fault study and applies
``check_protection_impact`` instead of the old stub that flagged every bus
whenever ratings were unknown.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.criteria import Screen
from dss_grid.protection import check_protection_impact

pytest.importorskip("opendssdirect")

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_check_protection_impact_rating_exceed() -> None:
    assert check_protection_impact({"a": 1.0}, {"a": 5.0}, {"a": 4.0}) == 1
    assert check_protection_impact({"a": 1.0}, {"a": 5.0}, {"a": 6.0}) == 0


def test_check_protection_impact_margin() -> None:
    # Growth condition fails outright (2.5 does not exceed base 2.0 grown by
    # 50%, i.e. 3.0) so margin erosion cannot fire regardless of proximity to
    # the rating.
    assert check_protection_impact({"a": 2.0}, {"a": 2.5}, {"a": 4.0}, margin_pct=50.0) == 0
    # Outright exceedance (3.1 > rating 3.0) flags independent of margin_pct.
    assert check_protection_impact({"a": 2.0}, {"a": 3.1}, {"a": 3.0}, margin_pct=0.0) == 1
    # Both the growth-from-baseline and proximity-to-rating conditions are
    # satisfied even though the outright rating is not exceeded (3.5 <= 4.0):
    # base 2.0 grown by 50% is 3.0 (3.5 > 3.0, growth condition met) and the
    # rating shrunk by 50% is 2.0 (3.5 > 2.0, proximity condition met) — this
    # is "eroded coordination margin", the case margin_pct exists to catch.
    assert check_protection_impact({"a": 2.0}, {"a": 3.5}, {"a": 4.0}, margin_pct=50.0) == 1


def test_check_protection_impact_empty_ratings() -> None:
    assert check_protection_impact({"a": 1.0}, {"a": 100.0}, {}) == 0
    assert check_protection_impact({"a": 1.0}, {"a": 100.0}, None) == 0


def test_sweep_no_ratings_protection_zero() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(MINI, [0.0, 100.0])
    assert all(s.n_protection_violations == 0 for s in samples)


def test_sweep_tiny_rating_flags_at_penetration() -> None:
    from dss_grid.hosting_capacity import sweep
    from dss_grid.solver import fault_study

    fault_currents = fault_study(MINI)
    some_bus = next(iter(fault_currents))
    samples = sweep(
        MINI,
        [0.0, 100.0],
        screen=Screen.defaults().merged(interrupting_ratings={some_bus: 0.001}),
    )
    at_max = next(s for s in samples if s.penetration_pct == 100.0)
    assert at_max.n_protection_violations >= 1


def test_fault_study_in_place_matches_fresh() -> None:
    from dss_grid.solver import _command, _load_dss, fault_study, fault_study_in_place

    dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, f'Redirect "{MINI}"')
    _command(dss, "Solve")
    in_place = fault_study_in_place(dss)
    fresh = fault_study(MINI)
    assert set(in_place) == set(fresh)


def test_protection_report_rows_shape() -> None:
    from dss_grid.hosting_capacity import protection_report
    from dss_grid.solver import fault_study

    fault_currents = fault_study(MINI)
    some_bus = next(iter(fault_currents))
    rows = protection_report(
        MINI,
        [0.0, 100.0],
        screen=Screen.defaults().merged(interrupting_ratings={some_bus: 0.001}),
    )
    assert rows
    row = next(r for r in rows if r["Bus"] == some_bus)
    assert set(row) == {
        "Bus",
        "Baseline Isc (kA)",
        "Max-penetration Isc (kA)",
        "Delta (kA)",
        "Rating (kA)",
        "Flagged",
    }
    assert row["Flagged"] is True
    assert row["Rating (kA)"] == 0.001


def test_protection_report_empty_penetrations() -> None:
    from dss_grid.hosting_capacity import protection_report

    assert protection_report(MINI, []) == []


def test_protection_cli_writes_csv(tmp_path) -> None:
    from typer.testing import CliRunner

    from dss_grid.cli import app

    runner = CliRunner()
    output_dir = tmp_path / "protection"
    result = runner.invoke(
        app,
        ["protection", str(MINI), "--output-dir", str(output_dir)],
    )
    assert result.exit_code == 0, result.output
    csv_path = output_dir / "protection.csv"
    assert csv_path.exists()
    header = csv_path.read_text(encoding="utf-8").splitlines()[0]
    assert header == "Bus,Baseline Isc (kA),Max-penetration Isc (kA),Delta (kA),Rating (kA),Flagged"
    assert (output_dir / "manifest.json").exists()
