"""Phase 3 — PV hosting-capacity sweep."""

from __future__ import annotations

from dss_grid.hosting_capacity import HCSample, binding_criterion, hosting_capacity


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




