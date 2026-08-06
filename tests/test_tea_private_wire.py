from dss_grid.config import load_tea_config
from dss_grid.tea import (
    breakeven_distance_sweep,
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


def test_breakeven_matches_closed_form() -> None:
    """S3: d_breakeven = (V0 - termination - bay) / wire_usd_per_km, reported
    only when it falls inside the swept distance range."""
    from dss_grid.config import TEAConfig

    cfg = TEAConfig(
        wire_usd_per_km=100_000.0,
        wire_termination_usd=75_000.0,
        sweep_distances_km=[1.0, 2.0, 5.0, 10.0, 15.0, 20.0],
    )
    profiles = build_8760_profiles([1] * 24, [0] * 24)

    class _FakeClient:
        api_key = None
        cache_hits = 0

        def __init__(self, npv: float) -> None:
            self.npv = npv

        def solve_many(self, payloads, workers: int = 4) -> list[dict]:
            return [
                {
                    "outputs": {
                        "Financial": {"npv": self.npv},
                        "PV": {"lcoe_per_kwh": 0.08},
                    }
                }
                for _ in payloads
            ]

    rows = breakeven_distance_sweep(
        cfg, profiles, {}, _FakeClient(1_075_000.0), far=False
    )
    assert len(rows) == len(cfg.sweep_distances_km)
    assert all(row["breakeven_km"] == 10.0 for row in rows)

    # V0 below termination: the crossing is negative -> outside the range.
    rows_low = breakeven_distance_sweep(cfg, profiles, {}, _FakeClient(50_000.0), far=False)
    assert all(row["breakeven_km"] is None for row in rows_low)

    # far=True adds the substation bay cost to the capex and the breakeven.
    cfg_far = TEAConfig(
        wire_usd_per_km=100_000.0,
        wire_termination_usd=75_000.0,
        substation_bay_usd=500_000.0,
        sweep_distances_km=[1.0, 5.0, 10.0, 15.0],
    )
    rows_far = breakeven_distance_sweep(
        cfg_far, profiles, {}, _FakeClient(1_075_000.0), far=True
    )
    # (1_075_000 - 75_000 - 500_000) / 100_000 = 5.0 -> inside [1, 15].
    assert all(row["breakeven_km"] == 5.0 for row in rows_far)
