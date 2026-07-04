from dss_grid.config import load_tea_config
from dss_grid.tea import (
    build_8760_profiles,
    build_private_wire_scenario,
    interpolate_breakeven,
    wire_capex_usd,
)


def test_wire_builder_and_bess_floor() -> None:
    cfg = load_tea_config()
    profiles = build_8760_profiles([1] * 24, [0] * 24)
    payload = build_private_wire_scenario(
        cfg,
        profiles,
        {"remote_pv_kw": 1000, "remote_bess_kw": 200, "remote_bess_kwh": 400},
        distance_km=5,
    )
    assert payload["ElectricStorage"]["min_kw"] == 200
    assert payload["Meta"]["fixed_capital_adder_usd"] == wire_capex_usd(5, cfg)


def test_breakeven_interpolation_edges() -> None:
    assert interpolate_breakeven([(0, 10), (10, -10)]) == 5
    assert interpolate_breakeven([(0, 10), (10, 1)]) is None
    assert interpolate_breakeven([(0, -1), (10, -10)]) is None
