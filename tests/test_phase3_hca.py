"""Phase 3 — PV hosting-capacity sweep."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.hosting_capacity import HCSample, binding_criterion, hosting_capacity

REF_ROOT = (
    Path(__file__).resolve().parents[1]
    / "ref"
    / "UDICO Hosting Capacity Analysis"
    / "opendss"
    / "22kVPowerNetwork"
    / "TuyHaStation3T"
)


def _sample(
    pct, over=0, under=0, xfmr=0, line=0, converged=True, scenario="peak", reverse_flow=False
):
    return HCSample(
        penetration_pct=pct,
        scenario=scenario,
        n_overvoltages=over,
        n_undervoltages=under,
        n_xfmr_overloads=xfmr,
        n_line_overloads=line,
        reverse_flow=reverse_flow,
        min_pu_voltage=0.95,
        max_pu_voltage=1.02,
        converged=converged,
    )


def test_total_violations() -> None:
    assert _sample(50, over=1, under=2, xfmr=3, line=4).total_violations == 10
    assert _sample(0).total_violations == 0


def test_hosting_capacity_picks_highest_clean_level() -> None:
    samples = [
        _sample(0),
        _sample(50),
        _sample(100, over=2),  # violates
        _sample(75),  # clean but lower than 100; 100 violates so HC must be 75
    ]
    assert hosting_capacity(samples) == 75


def test_hosting_capacity_zero_when_base_violates() -> None:
    samples = [_sample(0, xfmr=1), _sample(50, over=3)]
    assert hosting_capacity(samples) == 0.0


def test_hosting_capacity_ignores_nonconverged() -> None:
    samples = [_sample(0), _sample(200, converged=False)]
    # 200 is "clean" but didn't converge, so it must not count.
    assert hosting_capacity(samples) == 0.0


def test_binding_criterion_compares_by_penetration_not_sample_order() -> None:
    # Sample order is scenario-major (all "peak" samples, then all "min_load"
    # samples) as produced by sweep(). "min_load" violates at 0% penetration
    # (earliest possible) but sits at a later list index than the "peak"
    # overvoltage at 100%. The true binding criterion is undervoltage, since
    # 0% < 100%, even though undervoltage's first-violation index (3) is
    # higher than overvoltage's (2).
    samples = [
        _sample(0, scenario="peak"),
        _sample(50, scenario="peak"),
        _sample(100, over=2, scenario="peak"),
        _sample(0, under=5, scenario="min_load"),
        _sample(50, scenario="min_load"),
        _sample(100, scenario="min_load"),
    ]
    assert binding_criterion(samples) == "undervoltage"


def test_binding_criterion_none_when_no_violations() -> None:
    samples = [_sample(0), _sample(50), _sample(100)]
    assert binding_criterion(samples) == "none"


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
def test_sweep_existing_pv_matches_phase1_at_baseline() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = {
        s.penetration_pct: s
        for s in sweep(
            REF_ROOT / "475" / "Master.dss",
            [50, 100],
            scenarios=[{"name": "peak", "load_mult": 1.0}],
        )
    }
    base = samples[100]  # authored PV == 100% reference == Phase 1 snapshot
    assert base.n_undervoltages == 31
    assert base.n_xfmr_overloads == 15
    assert base.n_line_overloads == 4
    assert base.min_pu_voltage == pytest.approx(0.8198, abs=1e-3)
    # More PV relieves the undervoltage-dominated feeder: min voltage rises.
    assert samples[100].min_pu_voltage > samples[50].min_pu_voltage


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
def test_sweep_synthesizes_pv_and_reaches_capacity() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(
        REF_ROOT / "477" / "Master.dss",
        [0, 100, 400],
        scenarios=[{"name": "peak", "load_mult": 1.0}],
    )
    by_pct = {s.penetration_pct: s for s in samples}
    # Synthesizing PV at the load bus offloads the DAIDAT transformer at 100%...
    assert by_pct[0].n_xfmr_overloads == 1
    # Protection now defaults OFF with no interrupting ratings supplied (2026-07-17:
    # the old stub used to flag "rating unknown" for every energized bus regardless
    # of PV; see tests/test_golden_mini_feeder.py for the same fix on the mini
    # feeder). Thermal/voltage criteria are clean at 100% PV.
    assert by_pct[100].n_xfmr_overloads == 0
    assert by_pct[100].n_overvoltages == 0
    assert by_pct[100].n_undervoltages == 0
    assert by_pct[100].n_protection_violations == 0
    # ...but heavy over-build pushes voltage up past the 1.05 limit eventually.
    assert by_pct[400].max_pu_voltage > by_pct[100].max_pu_voltage
    # Corrected conservative aggregation (v2.0.0): the 477 feeder already
    # overloads its transformer at 0% PV (see by_pct[0] above), so the lowest
    # evaluated level is not clean and the overall HC is 0.0 — PV cannot be
    # credited on a feeder that violates before any PV is added. (The shipped
    # max-across-levels formula reported 100.)
    assert hosting_capacity(samples) == 0.0
