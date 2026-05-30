"""Phase 6 — pandapower cross-check."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.crosscheck import CrossCheckResult, _strip_nodes

REF_ROOT = (
    Path(__file__).resolve().parents[1]
    / "ref"
    / "UDICO Hosting Capacity Analysis"
    / "opendss"
    / "22kVPowerNetwork"
    / "TuyHaStation3T"
)


def test_strip_nodes() -> None:
    assert _strip_nodes("BusName.1.2.3") == "busname"
    assert _strip_nodes("plain") == "plain"


def test_crosscheck_result_exceedances() -> None:
    r = CrossCheckResult(
        converged=True,
        comparison={
            "a": (1.00, 1.00, 0.001),
            "b": (0.95, 0.94, 0.010),
        },
        max_abs_diff=0.010,
    )
    assert set(r.exceedances(0.005)) == {"b"}
    assert r.exceedances(0.02) == {}


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
@pytest.mark.parametrize("feeder", ["475", "477"])
def test_pandapower_agrees_within_half_percent(feeder: str) -> None:
    pytest.importorskip("pandapower")
    from dss_grid.crosscheck import solve_pandapower

    result = solve_pandapower(REF_ROOT / feeder / "Master.dss")
    assert result.converged
    # Independent NR power flow must reproduce OpenDSS bus voltages to <0.5%,
    # despite the documented positive-sequence / transformer-%R approximations.
    assert result.max_abs_diff < 0.005, result.exceedances(0.005)
