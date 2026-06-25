"""Plan 4, Phase 3 - Back-feed constraint + BESS sizing."""

from __future__ import annotations

from typing import Any

import pytest

from dss_grid.checks import check_backfeed


class _FakeCircuit:
    def __init__(self, total_kw: float) -> None:
        self._total_kw = total_kw

    def TotalPower(self) -> list[float]:
        return [-self._total_kw, 0.0]


class _FakeDssExporting:
    def __init__(self) -> None:
        self.Circuit = _FakeCircuit(150.0)  # net 150 kW export


class _FakeDssImporting:
    def __init__(self) -> None:
        self.Circuit = _FakeCircuit(-50.0)  # net 50 kW import


def test_check_backfeed_flags_export_when_not_allowed() -> None:
    dss: Any = _FakeDssExporting()
    result = check_backfeed(dss, allow_export=False)
    assert "feeder_head" in result
    assert result["feeder_head"] == 150.0


def test_check_backfeed_allows_export_when_allowed() -> None:
    dss: Any = _FakeDssExporting()
    result = check_backfeed(dss, allow_export=True)
    assert result == {}


def test_check_backfeed_clean_when_importing() -> None:
    dss: Any = _FakeDssImporting()
    result = check_backfeed(dss, allow_export=False)
    assert result == {}


def test_check_backfeed_clean_when_allow_export() -> None:
    dss: Any = _FakeDssImporting()
    result = check_backfeed(dss, allow_export=True)
    assert result == {}


def test_bess_sizing_result_dataclass() -> None:
    from dss_grid.private_wire import BESSizingResult

    r = BESSizingResult(
        bess_kw=500.0, bess_kwh=1000.0,
        criteria_ok=True, backfeed_ok=True, binding="none",
    )
    assert r.bess_kw == 500.0
    assert r.bess_kwh == 1000.0


@pytest.mark.skip(reason="requires opendssdirect and the mini fixture")
def test_size_bess_for_constraints_mini_fixture() -> None:
    from pathlib import Path

    from dss_grid.private_wire import size_bess_for_constraints

    result = size_bess_for_constraints(
        Path("tests/fixtures/mini/Master.dss"),
        point_of_connection="src",
        line_length_km=10.0,
        remote_pv_kw=2000.0,
        lo_kw=0.0,
        hi_kw=2000.0,
        tol_kw=100.0,
    )
    assert result.bess_kw >= 0
    assert result.bess_kwh == result.bess_kw * 2.0
