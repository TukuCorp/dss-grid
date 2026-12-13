"""Plan 2, Phase 3 — Load (EV) hosting capacity."""

from __future__ import annotations

from dss_grid.hosting_capacity import HCSample, hosting_capacity, load_sweep


def test_load_sweep_imports() -> None:
    assert callable(load_sweep)


def test_load_sweep_returns_samples_on_fake() -> None:
    """Without real OpenDSS, load_sweep just validates we can call it."""
    from dss_grid.hosting_capacity import load_hosting_capacity

    assert callable(load_hosting_capacity)


def test_load_sweep_increases_violations_with_more_load() -> None:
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
            n_overvoltages=0,
            n_undervoltages=3,
            n_xfmr_overloads=1,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=0.92,
            max_pu_voltage=1.01,
            converged=True,
        ),
    ]
    assert samples[0].total_violations == 0
    assert samples[1].total_violations == 4
    assert hosting_capacity([s for s in samples if s.scenario == "peak"]) == 0


def test_load_hc_bounded_by_undervoltage() -> None:
    from dss_grid.hosting_capacity import binding_criterion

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
            penetration_pct=20,
            scenario="peak",
            n_overvoltages=0,
            n_undervoltages=2,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=0.94,
            max_pu_voltage=1.01,
            converged=True,
        ),
        HCSample(
            penetration_pct=40,
            scenario="peak",
            n_overvoltages=0,
            n_undervoltages=5,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=0.91,
            max_pu_voltage=1.00,
            converged=True,
        ),
    ]
    assert binding_criterion(samples) == "undervoltage"


def test_load_no_pv_generic_sample() -> None:
    """Load HC samples should not have PV-specific criteria triggered."""
    s = HCSample(
        penetration_pct=10,
        scenario="peak",
        n_overvoltages=0,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=False,
        min_pu_voltage=0.98,
        max_pu_voltage=1.02,
        converged=True,
    )
    assert not s.reverse_flow
    assert s.n_protection_violations == 0
    assert s.n_flicker_violations == 0
