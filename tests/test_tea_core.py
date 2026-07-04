from dss_grid.config import load_tea_config
from dss_grid.tea import (
    build_8760_profiles,
    build_baseline_scenario,
    build_rooftop_scenario,
    extract_metrics,
    recompute_cashflow,
    validate_recompute,
)


def test_scenario_assembly_and_metrics() -> None:
    cfg = load_tea_config()
    profiles = build_8760_profiles([100] * 24, [0] * 6 + [1] * 12 + [0] * 6)
    baseline = build_baseline_scenario(cfg, profiles)
    rooftop = build_rooftop_scenario(cfg, profiles, 750)
    assert baseline["PV"]["max_kw"] == 0
    assert rooftop["PV"]["max_kw"] == 750
    assert rooftop["PV"]["can_net_meter"] is False
    fixture = {"outputs": {"Financial": {"npv": 5}, "PV": {"size_kw": 2}}}
    assert extract_metrics(fixture, "x").npv_usd == 5


def test_cashflow_tax_schedule_and_guard() -> None:
    cfg = load_tea_config({"analysis_years": 6, "cit_holiday_years": 4})
    rows = recompute_cashflow(cfg, capital_cost_usd=100, year1_bill_savings_usd=30)
    assert rows[0]["net_cashflow_usd"] == -100
    assert rows[4]["tax_usd"] == 0
    assert rows[5]["tax_usd"] > 0
    assert validate_recompute(100, 103) == 0.03
