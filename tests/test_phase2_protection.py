"""Phase 2 — Protection / fault-current criterion."""

from __future__ import annotations

from dss_grid.checks import check_fault_current_violations


def test_no_ratings_flags_unknown() -> None:
    fault_currents = {"bus_a": 5.0, "bus_b": 0.0, "bus_c": 12.5}
    result = check_fault_current_violations(fault_currents, ratings=None, flag_unknown=True)
    assert "bus_a" in result
    assert "bus_b" not in result
    assert "bus_c" in result
    assert result["bus_a"] == -1.0
    assert result["bus_c"] == -1.0


def test_with_ratings_flags_exceedances() -> None:
    fault_currents = {"bus_a": 5.0, "bus_b": 10.0, "bus_c": 20.0}
    ratings = {"bus_a": 10.0, "bus_b": 8.0, "bus_c": 25.0}
    result = check_fault_current_violations(fault_currents, ratings=ratings)
    assert "bus_a" not in result  # 5 <= 10
    assert "bus_b" in result  # 10 > 8
    assert "bus_c" not in result  # 20 <= 25
    assert result["bus_b"] == 10.0


def test_unknown_bus_without_rating() -> None:
    fault_currents = {"bus_a": 5.0, "unknown_bus": 3.0}
    ratings = {"bus_a": 10.0}
    result = check_fault_current_violations(fault_currents, ratings=ratings)
    assert "bus_a" not in result
    assert "unknown_bus" in result
    assert result["unknown_bus"] == -1.0


def test_empty_fault_currents() -> None:
    result = check_fault_current_violations({})
    assert result == {}
    result = check_fault_current_violations({}, ratings={"bus": 10.0})
    assert result == {}


def test_fault_study_imports() -> None:
    from dss_grid.solver import fault_study

    assert callable(fault_study)


def test_hca_sample_protection_field() -> None:
    from dss_grid.hosting_capacity import HCSample

    s = HCSample(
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
        n_protection_violations=3,
    )
    assert s.n_protection_violations == 3
    assert s.total_violations == 3
