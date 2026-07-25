"""PHASE-03 (2026-07-25 plan) — ``tea.simple_payback`` mirrored the fractional year."""

from __future__ import annotations

import pytest


def test_simple_payback_mid_year_two() -> None:
    from dss_grid.tea import simple_payback

    assert simple_payback([-100.0, 60.0, 60.0]) == pytest.approx(1.6666666666666667, abs=1e-4)


def test_simple_payback_late_in_year_two() -> None:
    from dss_grid.tea import simple_payback

    assert simple_payback([-100.0, 10.0, 100.0]) == pytest.approx(1.9, abs=1e-9)


def test_simple_payback_within_year_one() -> None:
    from dss_grid.tea import simple_payback

    assert simple_payback([-100.0, 150.0]) == pytest.approx(0.6666666666666666, abs=1e-9)


def test_simple_payback_never_recovers() -> None:
    from dss_grid.tea import simple_payback

    assert simple_payback([-100.0, 10.0, 10.0]) is None


def test_simple_payback_empty() -> None:
    from dss_grid.tea import simple_payback

    assert simple_payback([]) is None


def test_simple_payback_nothing_to_recover() -> None:
    from dss_grid.tea import simple_payback

    assert simple_payback([50.0, 10.0]) == 0.0


def test_simple_payback_exact_year_boundary() -> None:
    """Verified against the formula: y*=1, |C[0]|=100, c[1]=100 -> (1-1)+100/100 = 1.0."""
    from dss_grid.tea import simple_payback

    assert simple_payback([-100.0, 100.0]) == pytest.approx(1.0, abs=1e-9)


def test_simple_payback_monotonic_in_early_cashflow() -> None:
    from itertools import pairwise

    from dss_grid.tea import simple_payback

    ks = [0.0, 25.0, 50.0, 75.0]
    paybacks = [simple_payback([-100.0, k, 100.0]) for k in ks]
    for earlier, later in pairwise(paybacks):
        assert later <= earlier


def test_check_fault_current_violations_removed() -> None:
    import dss_grid.checks as checks_module

    assert not hasattr(checks_module, "check_fault_current_violations")
