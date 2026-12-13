"""Regression tests for DER voltage-base conversion and private-wire impedance.

OpenDSS ``Bus.kVBase()`` always reports line-to-neutral base voltage, whereas
``kV=`` on a 2- or 3-phase ``PVSystem`` / ``Storage`` / ``Load`` is
line-to-line; only 1-phase elements take line-to-neutral. Passing line-to-neutral
kV to a 3-phase DER causes OpenDSS to deliver ~2.5x the requested power.

Every test here runs a real OpenDSS solve (no mocks) and checks delivered/terminal
power and solved line resistance directly.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
BRANCHED = _FIXTURES / "branched" / "Master.dss"
MINI = _FIXTURES / "mini" / "Master.dss"
IEEE13 = _FIXTURES / "ieee13" / "Master.dss"


def _terminal_kw(dss, element: str) -> float:
    """Return total active power (kW) flowing *into* ``element`` across all terminals.

    Positive means absorbing (charging BESS / load); negative means injecting (PV).
    """
    dss.Circuit.SetActiveElement(element)
    powers = dss.CktElement.Powers()
    return float(sum(powers[0::2]))


def test_pv_three_phase_bus_from_candidate_buses_delivers_requested_kw() -> None:
    """PV placed at 3-phase buses using ``candidate_buses`` kV delivers requested kW."""
    from dss_grid.engine import DssSession
    from dss_grid.hosting_capacity import candidate_buses, place_pv_at_bus

    by_bus = {b: (kv, ph) for b, kv, ph in candidate_buses(BRANCHED)}

    for bus, requested_kw in (("mid", 1000.0), ("lv_a", 200.0)):
        kv, phases = by_bus[bus]
        assert phases == 3
        with DssSession() as session:
            dss = session.raw()
            session.load(BRANCHED)
            session.solve()
            place_pv_at_bus(dss, bus, requested_kw, kv, phases)
            res = session.solve()
            assert res.converged
            delivered_kw = -_terminal_kw(dss, f"PVSystem.pv_bus_{bus}")
            assert delivered_kw == pytest.approx(requested_kw, rel=0.02), (
                f"bus {bus} (kv={kv}, phases={phases}): delivered {delivered_kw:.1f} kW "
                f"for {requested_kw:.1f} kW request"
            )


def test_private_wire_pv_delivers_requested_kw() -> None:
    """Near and far private-wire PV both deliver within 2% of requested kW."""
    from dss_grid.engine import DssSession
    from dss_grid.private_wire import build_private_wire
    from dss_grid.solver import _command

    requested_kw = 1000.0
    for scenario in ("near", "far"):
        with DssSession() as session:
            dss = session.raw()
            session.load(BRANCHED, voltage_bases_kv=[22.0, 0.4])
            pw = build_private_wire(
                dss,
                point_of_connection="mid",
                line_length_km=5.0,
                remote_pv_kw=requested_kw,
                scenario=scenario,
            )
            _command(dss, "Calcvoltagebases")
            res = session.solve()
            assert res.converged
            delivered_kw = -_terminal_kw(dss, f"PVSystem.{pw.pv_name}")
            assert delivered_kw == pytest.approx(requested_kw, rel=0.02), (
                f"private-wire {scenario}: delivered {delivered_kw:.1f} kW "
                f"for {requested_kw:.1f} kW request"
            )


def test_private_wire_bess_charging_terminal_kw() -> None:
    """Private-wire charging BESS draws within 15% of rated kW at its terminal."""
    from dss_grid.engine import DssSession
    from dss_grid.private_wire import build_private_wire
    from dss_grid.solver import _command

    requested_bess_kw = 500.0
    for scenario in ("near", "far"):
        with DssSession() as session:
            dss = session.raw()
            session.load(BRANCHED, voltage_bases_kv=[22.0, 0.4])
            pw = build_private_wire(
                dss,
                point_of_connection="mid",
                line_length_km=5.0,
                remote_pv_kw=1000.0,
                remote_bess_kw=requested_bess_kw,
                remote_bess_kwh=requested_bess_kw * 2.0,
                bess_dispatch="charging",
                scenario=scenario,
            )
            _command(dss, "Calcvoltagebases")
            res = session.solve()
            assert res.converged
            terminal_kw = _terminal_kw(dss, f"Storage.{pw.bess_name}")
            assert terminal_kw == pytest.approx(requested_bess_kw, rel=0.15), (
                f"private-wire {scenario} BESS: terminal {terminal_kw:.1f} kW "
                f"for {requested_bess_kw:.1f} kW charging request"
            )


def test_place_bess_at_bus_delivers_requested_kw() -> None:
    """``place_bess_at_bus`` sets bus kV/phases so MV and LV batteries absorb rated kW."""
    from dss_grid.engine import DssSession
    from dss_grid.hosting_capacity import place_bess_at_bus

    for master, bus, requested_kw in (
        (BRANCHED, "mid", 300.0),
        (MINI, "lv", 300.0),
    ):
        with DssSession() as session:
            dss = session.raw()
            session.load(master)
            session.solve()
            place_bess_at_bus(dss, bus, kw=requested_kw, kwh=requested_kw * 2.0, state=50.0)
            res = session.solve()
            assert res.converged
            terminal_kw = _terminal_kw(dss, f"Storage.bess_bus_{bus}")
            assert terminal_kw == pytest.approx(requested_kw, rel=0.15), (
                f"{master.parent.name}/{bus}: terminal {terminal_kw:.1f} kW "
                f"for {requested_kw:.1f} kW charging request"
            )


def test_single_phase_bus_delivers_requested_kw() -> None:
    """A 1-phase bus keeps line-to-neutral kV and delivers requested PV and BESS kW."""
    from dss_grid.engine import DssSession
    from dss_grid.hosting_capacity import candidate_buses, place_bess_at_bus, place_pv_at_bus

    by_bus = {b: (kv, ph) for b, kv, ph in candidate_buses(IEEE13)}
    kv, phases = by_bus["652"]
    assert phases == 1
    assert kv == pytest.approx(4.16 / (3.0**0.5), rel=0.01)

    with DssSession() as session:
        dss = session.raw()
        session.load(IEEE13)
        session.solve()
        place_pv_at_bus(dss, "652", 100.0, kv, phases)
        res = session.solve()
        assert res.converged
        delivered_kw = -_terminal_kw(dss, "PVSystem.pv_bus_652")
        assert delivered_kw == pytest.approx(100.0, rel=0.02)

    with DssSession() as session:
        dss = session.raw()
        session.load(IEEE13)
        session.solve()
        place_bess_at_bus(dss, "652", kw=100.0, kwh=200.0, state=50.0)
        res = session.solve()
        assert res.converged
        terminal_kw = _terminal_kw(dss, "Storage.bess_bus_652")
        assert terminal_kw == pytest.approx(100.0, rel=0.15)


def test_private_wire_series_resistance_matches_length() -> None:
    """Solved private-wire line has total series resistance 0.10 ohm/km * length."""
    from dss_grid.engine import DssSession
    from dss_grid.private_wire import DEFAULT_LINE_R1_PER_KM, build_private_wire
    from dss_grid.solver import _command

    length_km = 10.0
    expected_total_r = DEFAULT_LINE_R1_PER_KM * length_km

    with DssSession() as session:
        dss = session.raw()
        session.load(BRANCHED, voltage_bases_kv=[22.0, 0.4])
        pw = build_private_wire(
            dss,
            point_of_connection="mid",
            line_length_km=length_km,
            remote_pv_kw=1000.0,
        )
        _command(dss, "Calcvoltagebases")
        res = session.solve()
        assert res.converged

        dss.Lines.Name(pw.line_name)
        assert dss.Lines.R1() == pytest.approx(DEFAULT_LINE_R1_PER_KM, rel=1e-6)
        assert dss.Lines.Length() == pytest.approx(length_km, rel=1e-6)
        assert dss.Lines.R1() * dss.Lines.Length() == pytest.approx(expected_total_r, rel=1e-6)

        # Cross-check against solved I^2 R losses on the balanced 3-phase line.
        dss.Circuit.SetActiveElement(f"Line.{pw.line_name}")
        loss_watts = dss.CktElement.Losses()[0]
        mags = dss.CktElement.CurrentsMagAng()[0:6:2]  # terminal 1 phase currents (A)
        sum_i2 = sum(i * i for i in mags)
        effective_r = loss_watts / sum_i2
        assert effective_r == pytest.approx(expected_total_r, rel=0.02)
