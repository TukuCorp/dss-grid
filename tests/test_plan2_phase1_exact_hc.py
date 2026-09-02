"""Plan 2, Phase 1 — Single-bus placement + exact binary-search HC."""

from __future__ import annotations

import pytest

from dss_grid.hosting_capacity import (
    binding_criterion,
    hosting_capacity_sg,
    place_pv_at_bus,
)


def test_place_pv_at_bus_imports() -> None:
    assert callable(place_pv_at_bus)


def test_exact_hosting_capacity_imports() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    assert callable(exact_hosting_capacity)


def test_binding_criterion_empty() -> None:
    assert binding_criterion([]) == "none"


def test_binding_criterion_overvoltage() -> None:
    from dss_grid.hosting_capacity import HCSample

    samples = [
        HCSample(
            penetration_pct=0,
            scenario="peak",
            n_overvoltages=0,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=0.98,
            max_pu_voltage=1.02,
            converged=True,
        ),
        HCSample(
            penetration_pct=50,
            scenario="peak",
            n_overvoltages=2,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=1.00,
            max_pu_voltage=1.04,
            converged=True,
        ),
    ]
    assert binding_criterion(samples) == "overvoltage"


def test_exact_hc_on_mini_feeder() -> None:
    pytest.importorskip("opendssdirect")
    from pathlib import Path

    from dss_grid.hosting_capacity import exact_hosting_capacity

    # No engine handle to hand in any more (v3.1.0): the function opens its own
    # session, and the engine lock is re-entrant.
    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    hc = exact_hosting_capacity(mini, "lv", kv=0.4, phases=3, hi=500.0, tol_kva=1.0)
    assert 0 < hc <= 500


def test_sg_not_including_reverse_flow() -> None:
    from dss_grid.hosting_capacity import HCSample

    sg = hosting_capacity_sg(
        [
            HCSample(
                penetration_pct=0,
                scenario="peak",
                n_overvoltages=0,
                n_undervoltages=0,
                n_xfmr_overloads=0,
                n_line_overloads=0,
                reverse_flow=False,
                min_pu_voltage=0.98,
                max_pu_voltage=1.02,
                converged=True,
            ),
            HCSample(
                penetration_pct=100,
                scenario="peak",
                n_overvoltages=0,
                n_undervoltages=0,
                n_xfmr_overloads=0,
                n_line_overloads=0,
                reverse_flow=True,
                min_pu_voltage=0.99,
                max_pu_voltage=1.04,
                converged=True,
            ),
        ]
    )
    assert sg == 100
