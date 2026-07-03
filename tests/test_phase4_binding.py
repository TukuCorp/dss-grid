"""Phase 4 — Binding-criterion HC and unified surface."""

from __future__ import annotations

from dss_grid.hosting_capacity import (
    HCSample,
    binding_criterion,
    hosting_capacity_of,
    hosting_capacity_sg,
)


def _s(pct, over=0, under=0, xfmr=0, line=0, rev=False, prot=0, flicker=0, converged=True):
    return HCSample(
        penetration_pct=pct,
        scenario="peak",
        n_overvoltages=over,
        n_undervoltages=under,
        n_xfmr_overloads=xfmr,
        n_line_overloads=line,
        reverse_flow=rev,
        min_pu_voltage=0.98,
        max_pu_voltage=1.02,
        converged=converged,
        n_protection_violations=prot,
        n_flicker_violations=flicker,
    )


def test_binding_criterion_overvoltage() -> None:
    samples = [
        _s(0),
        _s(50),
        _s(100, over=2),
        _s(150, over=5),
    ]
    assert binding_criterion(samples) == "overvoltage"


def test_binding_criterion_reverse_flow() -> None:
    samples = [
        _s(0),
        _s(50),
        _s(100, rev=True),
    ]
    assert binding_criterion(samples) == "reverse_flow"


def test_binding_criterion_first_violation() -> None:
    samples = [
        _s(0, under=0),
        _s(50, xfmr=1),
        _s(100, over=2, xfmr=3),
    ]
    # Xfmr overload appears first at 50%
    assert binding_criterion(samples) == "xfmr_overload"


def test_binding_criterion_multiple_same_step() -> None:
    # When two criteria first violate at the same penetration step, the tie
    # is broken deterministically by criteria_flags' fixed iteration order
    # (hosting_capacity.py's dict literal: overvoltage before line_overload),
    # not by insertion order of violations or any other incidental factor.
    samples = [
        _s(0),
        _s(50, over=1, line=2),
    ]
    assert binding_criterion(samples) == "overvoltage"


def test_binding_criterion_no_violations() -> None:
    samples = [_s(0), _s(50), _s(100)]
    assert binding_criterion(samples) == "none"


def test_binding_criterion_nonconverged_ignored() -> None:
    samples = [
        _s(0, converged=False),
        _s(50, over=1, converged=True),
    ]
    assert binding_criterion(samples) == "overvoltage"


def test_sg_vs_of_hc() -> None:
    samples = [
        _s(0),
        _s(50),
        _s(100, rev=True),
        _s(150, over=3),
    ]
    assert hosting_capacity_sg(samples) == 100
    assert hosting_capacity_of(samples) == 50
