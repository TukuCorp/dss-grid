"""Contract tests for the shared golden-comparison helper (plan S1 / PHASE-01).

Each case is one of the 2026-08-16 shipping-integrity plan's PHASE-01 test
specs — including the exact cross-platform drift observed in CI run
``31059532857`` (``min_pu_voltage`` 1 ulp, ``losses_kw`` ~5.1e-11 relative),
which must compare equal, and the discrete-field / length / unclassified-key
cases, which must fail loudly. The helper is engine-free, so no
``importorskip`` guard is needed.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests._golden import assert_hcsamples_match


def _sample(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "penetration_pct": 0.0,
        "scenario": "peak",
        "n_overvoltages": 0,
        "n_undervoltages": 0,
        "n_xfmr_overloads": 0,
        "n_line_overloads": 0,
        "reverse_flow": False,
        "min_pu_voltage": 0.9832488660500962,
        "max_pu_voltage": 0.9999999152514372,
        "converged": True,
        "n_protection_violations": 0,
        "n_flicker_violations": 0,
        "n_losses_violations": 0,
        "losses_kw": 2.1054196389592543,
        "pv_kw": 0.0,
    }
    base.update(overrides)
    return base


def test_one_ulp_min_pu_voltage_drift_matches() -> None:
    # The exact Linux-vs-Windows drift observed in CI run 31059532857. Returning
    # without raising is the pass condition.
    assert_hcsamples_match([_sample()], [_sample(min_pu_voltage=0.9832488660500963)])


def test_losses_drift_just_inside_tolerance_matches() -> None:
    # Relative difference ~5.1e-11, inside rel=1e-9.
    assert_hcsamples_match([_sample()], [_sample(losses_kw=2.105419638851803)])


def test_near_zero_losses_drift_matches_via_abs_floor() -> None:
    # The exact Linux-vs-Windows drift observed on golden sample[9] (CI run
    # 32068914078): absolute difference 3.6e-11 on a 0.0205 kW value, i.e.
    # 1.74e-9 relative — outside rel=1e-9, inside the abs=1e-9 floor. A pure
    # relative rule is the wrong ruler for a near-zero continuous value.
    assert_hcsamples_match(
        [_sample(losses_kw=0.02047753598459485, pv_kw=25.0, penetration_pct=25.0)],
        [_sample(losses_kw=0.02047753594902633, pv_kw=25.0, penetration_pct=25.0)],
    )


def test_losses_drift_outside_tolerance_raises() -> None:
    with pytest.raises(AssertionError, match="losses_kw"):
        assert_hcsamples_match([_sample(losses_kw=2.105)], [_sample(losses_kw=2.106)])


def test_discrete_field_never_gets_a_tolerance() -> None:
    with pytest.raises(AssertionError, match="n_overvoltages"):
        assert_hcsamples_match(
            [_sample(n_overvoltages=1)], [_sample(n_overvoltages=0)]
        )


def test_length_mismatch_names_both_lengths() -> None:
    with pytest.raises(AssertionError, match=r"1 sample\(s\).*2"):
        assert_hcsamples_match([_sample()], [_sample(), _sample(penetration_pct=25.0)])


def test_unclassified_field_is_an_error_not_a_pass() -> None:
    with pytest.raises(AssertionError, match="brand_new_field"):
        assert_hcsamples_match(
            [_sample(brand_new_field=1)],
            [_sample(brand_new_field=1)],
        )
