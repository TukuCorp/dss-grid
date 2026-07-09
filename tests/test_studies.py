"""Tests for library-level study orchestration functions."""

from __future__ import annotations

from pathlib import Path

import pytest


def test_run_private_wire_study_returns_dict(tmp_path: Path) -> None:
    """run_private_wire_study returns a dict with baseline and augmented kW."""
    from dss_grid.studies import run_private_wire_study

    mini = Path("tests/fixtures/mini/Master.dss")
    if not mini.exists():
        pytest.skip("mini feeder fixture not present")

    result = run_private_wire_study(
        mini,
        poc="src",
        distance_km=5.0,
        remote_pv_kw=100.0,
        output_dir=tmp_path,
    )
    assert isinstance(result, dict)
    assert "baseline_kw" in result
    assert "augmented_kw" in result
    assert "csv_path" in result
    assert Path(result["csv_path"]).exists()


def test_run_private_wire_study_invalid_scenario() -> None:
    """run_private_wire_study raises ValueError for invalid scenario."""
    from dss_grid.studies import run_private_wire_study

    with pytest.raises(ValueError, match="--scenario must be near or far"):
        run_private_wire_study(
            Path("dummy.dss"),
            poc="src",
            scenario="invalid",
        )


def test_run_tea_study_invalid_scenario() -> None:
    """run_tea_study raises ValueError for invalid scenario."""
    from dss_grid.studies import run_tea_study

    with pytest.raises(ValueError, match="expected baseline, rooftop, private-wire, far, or all"):
        run_tea_study(Path("dummy.dss"), scenario="invalid")
