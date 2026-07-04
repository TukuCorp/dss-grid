"""Phase 1 — Operating-envelope scenarios + reverse-flow (ICA-OF)."""

from __future__ import annotations

from dss_grid.config import Scenario, ScenarioConfig


def test_scenario_config_defaults() -> None:
    sc = ScenarioConfig()
    assert len(sc.scenarios) == 2
    assert sc.scenarios[0].name == "peak"
    assert sc.scenarios[0].load_mult == 1.0
    assert sc.scenarios[1].name == "min_load"
    assert sc.scenarios[1].load_mult == 0.3


def test_scenario_custom() -> None:
    sc = Scenario(
        name="custom",
        load_mult=0.5,
    )
    assert sc.name == "custom"
    assert sc.load_mult == 0.5


class _FakeDSS:
    class Circuit:
        @staticmethod
        def TotalPower():
            return (500.0, 0.0)

    Solution = None
    Circuit = Circuit()


def test_check_reverse_power_flow_exporting() -> None:
    from dss_grid.checks import check_reverse_power_flow

    result = check_reverse_power_flow(_FakeDSS())
    assert "feeder_head" in result
    assert result["feeder_head"] == 500.0  # raw TotalPower > 0 == net export


class _FakeDSSImporting:
    class Circuit:
        @staticmethod
        def TotalPower():
            return (-500.0, 0.0)

    Solution = None
    Circuit = Circuit()


def test_check_reverse_power_flow_importing() -> None:
    from dss_grid.checks import check_reverse_power_flow

    result = check_reverse_power_flow(_FakeDSSImporting())
    assert result == {}


def test_hca_sample_with_scenario() -> None:
    from dss_grid.hosting_capacity import HCSample

    s = HCSample(
        penetration_pct=50,
        scenario="min_load",
        n_overvoltages=0,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=False,
        min_pu_voltage=0.98,
        max_pu_voltage=1.02,
        converged=True,
    )
    assert s.scenario == "min_load"
    assert not s.reverse_flow
    assert s.total_violations == 0


def test_hca_sample_total_violations_includes_new_criteria() -> None:
    from dss_grid.hosting_capacity import HCSample

    s = HCSample(
        penetration_pct=100,
        scenario="peak",
        n_overvoltages=1,
        n_undervoltages=2,
        n_xfmr_overloads=3,
        n_line_overloads=4,
        reverse_flow=False,
        min_pu_voltage=0.95,
        max_pu_voltage=1.05,
        converged=True,
        n_protection_violations=5,
        n_flicker_violations=6,
    )
    assert s.total_violations == 21


def test_hosting_capacity_sg_vs_of() -> None:
    from dss_grid.hosting_capacity import HCSample, hosting_capacity_of, hosting_capacity_sg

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
        HCSample(
            penetration_pct=150,
            scenario="peak",
            n_overvoltages=5,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=True,
            min_pu_voltage=1.01,
            max_pu_voltage=1.06,
            converged=True,
        ),
    ]
    # SG ignores reverse flow -> 150 violates at overvoltage, so 100 is clean SG
    assert hosting_capacity_sg(samples) == 100
    # OF includes reverse flow -> 100 has reverse flow, so 50 is clean OF
    assert hosting_capacity_of(samples) == 50


class _FakeDSSNoReverse:
    class Circuit:
        @staticmethod
        def TotalPower():
            return (-1000.0, 0.0)

    Solution = None
    Circuit = Circuit()


def test_reverse_power_flow_no_false_positive() -> None:
    from dss_grid.checks import check_reverse_power_flow

    result = check_reverse_power_flow(_FakeDSSNoReverse())
    assert result == {}
