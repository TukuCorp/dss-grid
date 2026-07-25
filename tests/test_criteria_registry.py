"""PHASE-02 (2026-07-25 plan) — the single criteria registry (``dss_grid.criteria``).

Covers the registry's pure helpers, the regression this phase exists to
prevent (losses not binding ICA-SG / ``binding_criterion`` unable to name
it), and the CSV column drift guard.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_criteria_declaration_order() -> None:
    from dss_grid.criteria import CRITERIA

    assert len(CRITERIA) == 8
    assert [c.key for c in CRITERIA] == [
        "overvoltage",
        "undervoltage",
        "xfmr_overload",
        "line_overload",
        "reverse_flow",
        "protection",
        "flicker",
        "losses",
    ]


def test_sg_criteria_excludes_reverse_flow() -> None:
    from dss_grid.criteria import sg_criteria

    keys = [c.key for c in sg_criteria()]
    assert len(keys) == 7
    assert "reverse_flow" not in keys


def test_criteria_importable_without_opendssdirect() -> None:
    """``dss_grid.criteria`` must not require the OpenDSS engine to import."""
    script = (
        "import sys; sys.modules['opendssdirect'] = None; "
        "import dss_grid.criteria; print('ok')"
    )
    import subprocess

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_count_from_hcsample_overvoltage() -> None:
    from dss_grid.criteria import count_from, criterion_by_key
    from dss_grid.hosting_capacity import HCSample

    s = HCSample(
        penetration_pct=0.0,
        scenario="peak",
        n_overvoltages=3,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=True,
        min_pu_voltage=1.0,
        max_pu_voltage=1.0,
        converged=True,
    )
    assert count_from(s, criterion_by_key("overvoltage")) == 3


def test_count_from_hcsample_reverse_flow_boolean_coerced() -> None:
    from dss_grid.criteria import count_from, criterion_by_key
    from dss_grid.hosting_capacity import HCSample

    s = HCSample(
        penetration_pct=0.0,
        scenario="peak",
        n_overvoltages=0,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=True,
        min_pu_voltage=1.0,
        max_pu_voltage=1.0,
        converged=True,
    )
    assert count_from(s, criterion_by_key("reverse_flow")) == 1


def test_count_from_csv_column_path() -> None:
    from dss_grid.criteria import count_from, criterion_by_key

    assert count_from({"Losses violations": 2}, criterion_by_key("losses")) == 2


def test_count_from_json_envelope_path() -> None:
    from dss_grid.criteria import count_from, criterion_by_key

    assert count_from({"n_losses_violations": 2}, criterion_by_key("losses")) == 2


def test_count_from_missing_key_is_zero() -> None:
    from dss_grid.criteria import count_from, criterion_by_key

    assert count_from({}, criterion_by_key("losses")) == 0


def test_count_from_nan_is_zero() -> None:
    from dss_grid.criteria import count_from, criterion_by_key

    assert count_from({"Losses violations": float("nan")}, criterion_by_key("losses")) == 0


def test_binding_criterion_from_counts_empty() -> None:
    from dss_grid.criteria import binding_criterion_from_counts

    assert binding_criterion_from_counts([]) == "none"


def test_binding_criterion_from_counts_no_violations() -> None:
    from dss_grid.criteria import binding_criterion_from_counts

    entries = [(0.0, {"overvoltage": 0}), (100.0, {"overvoltage": 0})]
    assert binding_criterion_from_counts(entries) == "none"


def test_binding_criterion_from_counts_lower_penetration_wins() -> None:
    from dss_grid.criteria import binding_criterion_from_counts

    entries = [(50.0, {"losses": 1}), (100.0, {"overvoltage": 1})]
    assert binding_criterion_from_counts(entries) == "losses"


def test_binding_criterion_from_counts_tie_broken_by_declaration_order() -> None:
    from dss_grid.criteria import binding_criterion_from_counts

    entries = [(50.0, {"overvoltage": 1, "flicker": 1})]
    assert binding_criterion_from_counts(entries) == "overvoltage"


def test_binding_criterion_from_counts_reverse_flow_before_flicker() -> None:
    from dss_grid.criteria import binding_criterion_from_counts

    entries = [(50.0, {"flicker": 1, "reverse_flow": 1})]
    assert binding_criterion_from_counts(entries) == "reverse_flow"


def test_losses_now_binds_ica_sg_and_names_the_binding_criterion() -> None:
    """The regression this phase exists to prevent.

    Before this phase: ``hosting_capacity_sg`` == 100.0 and
    ``binding_criterion`` == "none" for this exact input.
    """
    from dss_grid.hosting_capacity import HCSample, binding_criterion, hosting_capacity_sg

    s0 = HCSample(0.0, "peak", 0, 0, 0, 0, False, 1.0, 1.0, True)
    s1 = HCSample(
        100.0, "peak", 0, 0, 0, 0, False, 1.0, 1.0, True, n_losses_violations=1
    )
    assert hosting_capacity_sg([s0, s1]) == 0.0
    assert binding_criterion([s0, s1]) == "losses"


def test_runs_registry_hc_from_result_samples_reflects_losses() -> None:
    from dss_grid.runs_registry import _hc_from_result_samples

    samples = [
        {
            "penetration_pct": 100.0,
            "converged": True,
            "n_losses_violations": 1,
            "reverse_flow": False,
        }
    ]
    assert _hc_from_result_samples(samples) == (0.0, 0.0)


@pytest.mark.slow
def test_sweep_order_independent() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.hosting_capacity import sweep

    ascending = sweep(MINI, [0.0, 50.0, 100.0])
    shuffled = sweep(MINI, [100.0, 0.0, 50.0])

    ascending_signature = [(s.penetration_pct, s.total_violations) for s in ascending]
    shuffled_signature = [(s.penetration_pct, s.total_violations) for s in shuffled]
    assert ascending_signature == shuffled_signature


def test_hca_csv_columns_cover_every_criterion(tmp_path: Path) -> None:
    pytest.importorskip("pandas")
    import pandas as pd

    from dss_grid.criteria import CRITERIA
    from dss_grid.hosting_capacity import HCSample
    from dss_grid.reporting.csv import write_hca_csv

    sample = HCSample(
        penetration_pct=0.0,
        scenario="peak",
        n_overvoltages=0,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=False,
        min_pu_voltage=1.0,
        max_pu_voltage=1.0,
        converged=True,
    )
    path = write_hca_csv(tmp_path, [sample])
    columns = list(pd.read_csv(path).columns)

    for c in CRITERIA:
        assert c.csv_column in columns

    assert columns == [
        "PV penetration (%)",
        "PV (kW)",
        "Scenario",
        "Overvoltages",
        "Undervoltages",
        "Transformer overloads",
        "Line overloads",
        "Reverse flow",
        "Protection violations",
        "Flicker violations",
        "Total violations",
        "Min p.u. voltage",
        "Max p.u. voltage",
        "Converged",
        "Losses violations",
    ]
