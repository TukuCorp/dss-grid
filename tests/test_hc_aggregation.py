"""PHASE-01 of the 2026-08-26 plan: the single S1 hosting-capacity aggregation.

The shipped ``max(clean)`` formula reported the *most permissive* scenario's
capacity; the corrected rule walks each scenario's levels ascending and stops
at the first non-clean level, then takes the minimum across scenarios (the
binding scenario decides). These tests pin every S1 rule with hand-built
``HCSample`` lists (no engine), plus one engine-backed regression per fixture
whose value legitimately moved.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid import criteria
from dss_grid.hosting_capacity import (
    HCSample,
    binding_criterion_of,
    binding_criterion_sg,
    controls_comparison,
    hosting_capacity,
    hosting_capacity_of_by_scenario,
    hosting_capacity_sg,
    hosting_capacity_sg_by_scenario,
    sweep,
)

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINI = _FIXTURES / "mini" / "Master.dss"
REGULATED = _FIXTURES / "regulated" / "Master.dss"

_SCENARIOS = [
    {"name": "peak", "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
]


def _sample(
    scenario: str, penetration_pct: float, violations: int, reverse_flow: bool = False
) -> HCSample:
    """Build an HCSample from ``(scenario, pct, sg-violations, reverse_flow)``."""
    return HCSample(
        penetration_pct=penetration_pct,
        scenario=scenario,
        n_overvoltages=violations,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=reverse_flow,
        min_pu_voltage=1.0,
        max_pu_voltage=1.0,
        converged=True,
    )


def test_by_scenario_walk_stops_at_first_dirty_level() -> None:
    entries = [
        ("peak", 0.0, True, 0),
        ("peak", 50.0, True, 0),
        ("peak", 100.0, True, 1),
        ("min_load", 0.0, True, 0),
        ("min_load", 50.0, True, 1),
    ]
    assert criteria.hosting_capacity_by_scenario(entries) == {"peak": 50.0, "min_load": 0.0}


def test_overall_is_minimum_across_scenarios() -> None:
    entries = [
        ("peak", 0.0, True, 0),
        ("peak", 50.0, True, 0),
        ("peak", 100.0, True, 1),
        ("min_load", 0.0, True, 0),
        ("min_load", 50.0, True, 1),
    ]
    assert criteria.hosting_capacity_overall(entries) == 0.0


def test_empty_inputs() -> None:
    assert criteria.hosting_capacity_overall([]) == 0.0
    assert criteria.hosting_capacity_by_scenario([]) == {}


def test_non_monotonic_recovery_is_not_promoted() -> None:
    entries = [
        ("peak", 0.0, True, 0),
        ("peak", 50.0, True, 1),
        ("peak", 100.0, True, 0),
    ]
    assert criteria.hosting_capacity_by_scenario(entries) == {"peak": 0.0}


def test_ladder_not_starting_at_zero_is_not_extrapolated() -> None:
    entries = [("peak", 25.0, True, 0), ("peak", 50.0, True, 0)]
    assert criteria.hosting_capacity_by_scenario(entries) == {"peak": 50.0}


def test_non_convergence_counts_as_a_stop() -> None:
    entries = [
        ("peak", 0.0, True, 0),
        ("peak", 50.0, False, 0),
        ("peak", 100.0, True, 0),
    ]
    assert criteria.hosting_capacity_by_scenario(entries) == {"peak": 0.0}


def test_duplicate_levels_are_conjunctive() -> None:
    entries = [
        ("peak", 0.0, True, 0),
        ("peak", 50.0, True, 0),
        ("peak", 50.0, True, 1),
    ]
    assert criteria.hosting_capacity_by_scenario(entries) == {"peak": 0.0}


def test_unsorted_input_gives_the_same_result() -> None:
    ascending = [
        ("peak", 0.0, True, 0),
        ("peak", 25.0, True, 0),
        ("peak", 50.0, True, 1),
    ]
    descending = list(reversed(ascending))
    assert criteria.hosting_capacity_by_scenario(ascending) == (
        criteria.hosting_capacity_by_scenario(descending)
    )


def test_violation_count_helpers() -> None:
    s = _sample("peak", 100.0, 2, reverse_flow=True)
    assert criteria.sg_violation_count(s) == 2
    assert criteria.of_violation_count(s) == 3
    only_reverse = _sample("peak", 100.0, 0, reverse_flow=True)
    assert criteria.of_violation_count(only_reverse) == 1


def test_binding_criteria_split_by_envelope() -> None:
    samples = [_sample("peak", 50.0, 0), _sample("peak", 100.0, 0, reverse_flow=True)]
    assert binding_criterion_sg(samples) == "none"
    assert binding_criterion_of(samples) == "reverse_flow"


def test_engine_backed_mini_regression() -> None:
    samples = sweep(MINI, [0.0, 25.0, 50.0, 100.0, 150.0, 200.0], scenarios=_SCENARIOS)
    assert hosting_capacity_sg(samples) == 150.0
    assert hosting_capacity_sg_by_scenario(samples) == {"peak": 200.0, "min_load": 150.0}
    # The overall number equals the binding scenario's value.
    assert hosting_capacity(samples) == min(hosting_capacity_sg_by_scenario(samples).values())


@pytest.mark.slow
def test_engine_backed_regulated_controls_delta() -> None:
    result = controls_comparison(REGULATED)
    assert result["hc_with_controls_sg"] == 50.0
    assert result["hc_without_controls_sg"] == 25.0
    assert result["delta_sg"] == 25.0


@pytest.mark.slow
def test_engine_backed_regulated_per_scenario_breakdown() -> None:
    on = sweep(REGULATED, [0.0, 25.0, 50.0, 100.0, 150.0, 200.0], scenarios=_SCENARIOS)
    off = sweep(
        REGULATED, [0.0, 25.0, 50.0, 100.0, 150.0, 200.0], scenarios=_SCENARIOS,
        control_mode="off",
    )
    assert hosting_capacity_sg(on) == 50.0
    assert hosting_capacity_sg(off) == 25.0
    assert hosting_capacity_of_by_scenario(off)["min_load"] <= hosting_capacity_sg_by_scenario(off)[
        "min_load"
    ]
