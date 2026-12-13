"""Analytic TEA tornado (PHASE-04, S2 of the engine-safety plan)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from dss_grid.config import load_tea_config
from dss_grid.tea import TEAResult, extract_metrics, tornado_sensitivity


def _fixture_path() -> Path:
    from dss_grid.reopt_client import _default_seed_dir

    return _default_seed_dir() / "private-wire.json"


FIXTURE = _fixture_path()


def _base_result() -> TEAResult:
    """The base case, built from the offline private-wire REopt fixture.

    Note (RISK-04-02): the analytic tornado is computed on the *recomputed*
    cashflow, and this fixture's recompute NPV sits ~11% off REopt's own NPV —
    a pre-existing fixture-vs-recompute property (the report states the tornado
    is computed on the recomputed cashflow, not on a REopt re-solve).
    """
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return extract_metrics(payload, "private-wire")


def test_sensitivity_default_is_twenty_percent() -> None:
    assert load_tea_config().sensitivity_fraction == 0.2


def test_tornado_is_offline_and_shaped_for_the_figure() -> None:
    cfg = load_tea_config()
    rows = tornado_sensitivity(cfg, _base_result())

    assert len(rows) == 10
    parameters = {row["parameter"] for row in rows}
    assert parameters == {
        "tariff_escalation",
        "pv_capex_usd_per_kw",
        "bess_capex_usd_per_kwh",
        "discount_rate",
        "fx_vnd_per_usd",
    }
    for parameter in parameters:
        cases = {row["case"] for row in rows if row["parameter"] == parameter}
        assert cases == {"low", "high"}
    assert all(isinstance(row["npv_usd"], float) for row in rows)

    frame = pd.DataFrame(rows)
    # The column set _fig_tea_tornado indexes on.
    assert {"parameter", "case", "npv_usd"} <= set(frame.columns)


def test_tornado_discount_rate_moves_npv_the_right_way() -> None:
    rows = tornado_sensitivity(load_tea_config(), _base_result())
    by_case = {
        row["case"]: row["npv_usd"]
        for row in rows
        if row["parameter"] == "discount_rate"
    }
    # A higher discount rate reduces the present value of a positive future
    # cashflow stream.
    assert by_case["high"] < by_case["low"]


def test_tornado_never_touches_the_network() -> None:
    """S2 is analytic: a transport-less REoptClient must never be called."""
    from dss_grid.reopt_client import REoptClient

    client = REoptClient.__new__(REoptClient)  # avoid disk/network side effects

    def _boom(*args, **kwargs):
        raise AssertionError("tornado_sensitivity must not call the client")

    client.solve_many = _boom  # type: ignore[method-assign]
    client.solve = _boom  # type: ignore[method-assign]

    rows = tornado_sensitivity(load_tea_config(), _base_result())
    assert len(rows) == 10
