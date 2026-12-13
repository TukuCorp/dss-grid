from dss_grid.config import load_tea_config
from dss_grid.tea import build_8760_profiles, build_far_scenario, wire_capex_usd


def test_far_scenario_has_bay_adder() -> None:
    cfg = load_tea_config()
    profiles = build_8760_profiles([1] * 24, [0] * 24)
    payload = build_far_scenario(cfg, profiles, {"remote_pv_kw": 500}, distance_km=10)
    assert payload["Meta"]["scenario"] == "far"
    assert payload["Meta"]["fixed_capital_adder_usd"] == wire_capex_usd(10, cfg, far=True)
