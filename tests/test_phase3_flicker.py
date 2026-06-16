"""Phase 3 — Voltage-fluctuation / flicker criterion."""

from __future__ import annotations

from dss_grid.checks import check_voltage_fluctuation


def test_no_flicker() -> None:
    der_on = {"bus_a": 0.98, "bus_b": 1.01, "bus_c": 1.02}
    der_off = {"bus_a": 0.97, "bus_b": 1.00, "bus_c": 1.01}
    result = check_voltage_fluctuation(der_on, der_off, max_step=0.03)
    assert result == {}


def test_flicker_detected() -> None:
    der_on = {"bus_a": 0.98, "bus_b": 1.05}
    der_off = {"bus_a": 0.95, "bus_b": 1.01}
    result = check_voltage_fluctuation(der_on, der_off, max_step=0.03)
    assert "bus_b" in result  # 0.04 > 0.03


def test_flicker_threshold_exact() -> None:
    der_on = {"bus_a": 1.03}
    der_off = {"bus_a": 1.00}
    result = check_voltage_fluctuation(der_on, der_off, max_step=0.03)
    assert result == {}  # exactly 0.03, not greater than


def test_buses_in_one_only() -> None:
    der_on = {"bus_a": 1.02, "bus_b": 1.05}
    der_off = {"bus_a": 1.00}
    result = check_voltage_fluctuation(der_on, der_off, max_step=0.03)
    assert "bus_a" not in result  # 0.02 <= 0.03
    assert "bus_b" in result  # assumed 1.0 off -> 0.05 > 0.03


def test_custom_threshold() -> None:
    der_on = {"bus_a": 1.02}
    der_off = {"bus_a": 1.00}
    result = check_voltage_fluctuation(der_on, der_off, max_step=0.01)
    assert "bus_a" in result  # 0.02 > 0.01


def test_voltage_bounds_config_has_step() -> None:
    from dss_grid.config import VoltageBounds

    vb = VoltageBounds()
    assert vb.voltage_step_pct == 0.03
    vb2 = VoltageBounds(voltage_step_pct=0.05)
    assert vb2.voltage_step_pct == 0.05
