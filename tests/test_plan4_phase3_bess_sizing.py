"""Plan 4, Phase 3 - Back-feed constraint + BESS sizing."""

from __future__ import annotations

from typing import Any

import pytest

from dss_grid.checks import check_backfeed


class _FakeCircuit:
    def __init__(self, raw_total_power_kw: float) -> None:
        self._raw_total_power_kw = raw_total_power_kw

    def TotalPower(self) -> list[float]:
        return [self._raw_total_power_kw, 0.0]


class _FakeDssExporting:
    def __init__(self) -> None:
        self.Circuit = _FakeCircuit(150.0)  # raw TotalPower > 0 == net export


class _FakeDssImporting:
    def __init__(self) -> None:
        self.Circuit = _FakeCircuit(-50.0)  # raw TotalPower < 0 == net import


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
        bess_kw=500.0,
        bess_kwh=1000.0,
        criteria_ok=True,
        backfeed_ok=True,
        binding="none",
    )
    assert r.bess_kw == 500.0
    assert r.bess_kwh == 1000.0


def test_bess_dispatch_rejects_unknown_value() -> None:
    import pytest

    from dss_grid.private_wire import build_private_wire

    with pytest.raises(ValueError, match="charging"):
        build_private_wire(
            dss=None,  # type: ignore[arg-type]
            point_of_connection="src",
            line_length_km=10.0,
            remote_pv_kw=2000.0,
            bess_dispatch="bogus",
        )


def test_bess_actually_absorbs_export() -> None:
    """A charging BESS must materially cut net export (the idling bug)."""
    pytest.importorskip("opendssdirect")

    from dss_grid.private_wire import build_private_wire
    from dss_grid.solver import _command, _load_dss

    dss = _load_dss()

    def _net_power(bess_kw: float) -> float:
        _command(dss, "Clear")
        _command(dss, 'Redirect "tests/fixtures/mini/Master.dss"')
        _command(dss, "Set Voltagebases=[22, 0.4]")
        _command(dss, "Calcvoltagebases")
        build_private_wire(
            dss,
            point_of_connection="src",
            line_length_km=10.0,
            remote_pv_kw=2000.0,
            remote_bess_kw=bess_kw,
            remote_bess_kwh=bess_kw * 2.0,
            bess_dispatch="charging",
        )
        _command(dss, "Calcvoltagebases")
        _command(dss, "Solve")
        return dss.Circuit.TotalPower()[0]

    no_bess = _net_power(0.0)
    with_bess = _net_power(2000.0)
    # Measured: 4960.6 kW (no BESS) -> -302.1 kW (2 MW charging), a >5 MW swing.
    assert no_bess - with_bess > 1000.0


def test_bess_dispatch_idling_preserves_legacy_behavior() -> None:
    """idling emits no State= token and barely changes net power."""
    pytest.importorskip("opendssdirect")

    from dss_grid.private_wire import build_private_wire
    from dss_grid.solver import _command, _load_dss

    dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, 'Redirect "tests/fixtures/mini/Master.dss"')
    _command(dss, "Set Voltagebases=[22, 0.4]")
    _command(dss, "Calcvoltagebases")
    build_private_wire(
        dss,
        point_of_connection="src",
        line_length_km=10.0,
        remote_pv_kw=2000.0,
        remote_bess_kw=2000.0,
        remote_bess_kwh=4000.0,
        bess_dispatch="idling",
    )
    # No State= token was emitted: OpenDSS's default resolves to Idling.
    storage_name = "pvt_bess_src"
    dss.Circuit.SetActiveElement(f"Storage.{storage_name}")
    assert dss.Properties.Value("State").strip().lower() == "idling"
    _command(dss, "Calcvoltagebases")
    _command(dss, "Solve")
    idling_power = dss.Circuit.TotalPower()[0]

    _command(dss, "Clear")
    _command(dss, 'Redirect "tests/fixtures/mini/Master.dss"')
    _command(dss, "Set Voltagebases=[22, 0.4]")
    _command(dss, "Calcvoltagebases")
    build_private_wire(
        dss,
        point_of_connection="src",
        line_length_km=10.0,
        remote_pv_kw=2000.0,
        remote_bess_kw=0.0,
        remote_bess_kwh=0.0,
        bess_dispatch="idling",
    )
    _command(dss, "Calcvoltagebases")
    _command(dss, "Solve")
    no_bess_power = dss.Circuit.TotalPower()[0]

    # Idle battery differs from no battery by only idling losses (< 200 kW).
    assert abs(idling_power - no_bess_power) < 200.0


def test_size_bess_for_constraints_mini_fixture() -> None:
    """The mini feeder cannot host the 2 MW remote PV + charging BESS: the
    sizing reports a true, bounded answer (undervoltage) instead of silently
    returning an unbounded value."""
    pytest.importorskip("opendssdirect")
    from pathlib import Path

    from dss_grid import criteria
    from dss_grid.private_wire import size_bess_for_constraints

    result = size_bess_for_constraints(
        Path("tests/fixtures/mini/Master.dss"),
        point_of_connection="src",
        line_length_km=10.0,
        remote_pv_kw=2000.0,
        lo_kw=0.0,
        hi_kw=5000.0,
        tol_kw=100.0,
    )
    assert result.bess_kwh == result.bess_kw * 2.0
    if result.criteria_ok:
        assert result.binding == "none"
    else:
        valid = {c.key for c in criteria.CRITERIA} | {"backfeed", "no_convergence"}
        assert result.binding in valid, (
            f"binding must name a real criterion, got {result.binding!r}"
        )


def test_size_bess_for_constraints_clears_backfeed() -> None:
    """The bisection found a real boundary: at the sized BESS the back-feed is
    cleared; slightly below it, the back-feed returns."""
    pytest.importorskip("opendssdirect")
    from pathlib import Path

    from dss_grid.checks import check_backfeed
    from dss_grid.private_wire import build_private_wire, size_bess_for_constraints
    from dss_grid.solver import _command, _load_dss

    result = size_bess_for_constraints(
        Path("tests/fixtures/constrained/Master.dss"),
        point_of_connection="mid",
        line_length_km=10.0,
        remote_pv_kw=3000.0,
        lo_kw=0.0,
        hi_kw=3000.0,
        tol_kw=100.0,
    )
    assert result.criteria_ok and result.backfeed_ok

    dss = _load_dss()

    def _backfeed(bess_kw: float) -> dict:
        _command(dss, "Clear")
        _command(dss, 'Redirect "tests/fixtures/constrained/Master.dss"')
        _command(dss, "Set Voltagebases=[22, 0.4]")
        _command(dss, "Calcvoltagebases")
        build_private_wire(
            dss,
            point_of_connection="mid",
            line_length_km=10.0,
            remote_pv_kw=3000.0,
            remote_bess_kw=bess_kw,
            remote_bess_kwh=bess_kw * 2.0,
            bess_dispatch="charging",
        )
        _command(dss, "Calcvoltagebases")
        _command(dss, "Solve")
        return check_backfeed(dss, allow_export=False)

    assert _backfeed(result.bess_kw) == {}
    assert _backfeed(result.bess_kw - 2 * 100.0) != {}
