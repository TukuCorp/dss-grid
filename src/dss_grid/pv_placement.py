"""OpenDSS PV/DER placement primitives — the engine layer, not the criteria layer.

These five functions issue OpenDSS commands and read the circuit back. They
know nothing about hosting-capacity criteria, thresholds, or samples, so they
belong below :mod:`dss_grid.engine` rather than inside
:mod:`dss_grid.hosting_capacity`.

They used to live in ``hosting_capacity.py``, which meant
``DssSession.place_pv`` imported four private names from the criteria layer —
breaking the layering ``engine.py``'s own module docstring asserts. Moving
them here makes that docstring true, and
``tests/test_session_ownership_shape.py`` now enforces it.

``hosting_capacity`` re-exports every name here, so existing imports of
``hosting_capacity._existing_pv_names`` (tests, ``evaluation.py``) keep
working.
"""

from __future__ import annotations

import math
from typing import Any

# Imported as a module, not as a name: ``solver._command`` is a real seam --
# the smart-inverter tests patch it to capture the OpenDSS command stream --
# and a ``from ... import _command`` here would early-bind past the patch.
from dss_grid import solver


def bus_element_kv(kv_base_ln: float, phases: int) -> float:
    """Convert OpenDSS ``Bus.kVBase()`` (line-to-neutral) to an element ``kV=`` rating.

    OpenDSS ``Bus.kVBase()`` always reports the line-to-neutral base voltage,
    whereas ``kV=`` on a 2- or 3-phase ``PVSystem``, ``Storage``, or ``Load``
    is line-to-line; only 1-phase elements take line-to-neutral.
    """
    kv_ln = abs(kv_base_ln)
    return kv_ln * math.sqrt(3.0) if phases >= 2 else kv_ln


def bus_phase_nodes(dss: Any, bus: str) -> list[int]:
    """Return the active circuit's non-zero node numbers for ``bus``.

    Reads ``dss.Bus.Nodes()`` before an element is attached and ignores node 0
    (neutral/ground). Returns ``[]`` if ``dss`` has no bus interface, ``bus``
    is not yet in the active circuit, or the bus list has not been built yet.
    """
    if not (hasattr(dss, "Circuit") and hasattr(dss, "Bus")):
        return []
    bus_base = bus.split(".", 1)[0]
    if dss.Circuit.SetActiveBus(bus_base) == -1 or not hasattr(dss.Bus, "Nodes"):
        return []
    raw_nodes = dss.Bus.Nodes()
    if not isinstance(raw_nodes, (list, tuple)):
        return []
    return [
        int(n)
        for n in raw_nodes
        if isinstance(n, int) and not isinstance(n, bool) and n != 0
    ]


def resolve_bus_nodes(dss: Any, bus: str, phases: int | None = None) -> str:
    """Resolve a bare bus name to explicit phase nodes from the active circuit.

    Preserves any node suffix the caller already supplied (for example, a Load
    ``bus1`` such as ``"645.2.3"``). For a bare bus name, reads its non-zero
    nodes via :func:`bus_phase_nodes` and appends them (at most ``phases`` when
    given). Returns ``bus`` unchanged when no phase nodes can be read.
    """
    bus_base, *node_tokens = bus.split(".")
    if any(node_tokens):
        return bus
    nodes = bus_phase_nodes(dss, bus_base)
    if not nodes:
        return bus
    if phases is not None and phases > 0:
        nodes = nodes[:phases]
    return f"{bus_base}." + ".".join(str(n) for n in nodes)


def _existing_pv_names(dss: Any) -> list[str]:
    names = dss.PVsystems.AllNames()
    # opendssdirect returns ['NONE'] when the circuit has no PVSystems.
    if not names or names == ["NONE"]:
        return []
    return names


def _scale_existing_pv(dss: Any, factor: float) -> None:
    """Scale every PVSystem's Pmpp and rated kVA by ``factor`` (p/100)."""

    for name in _existing_pv_names(dss):
        dss.PVsystems.Name(name)
        base_pmpp = dss.PVsystems.Pmpp()
        base_kva = dss.PVsystems.kVARated()
        new_pmpp = base_pmpp * factor
        # Keep rated kVA from collapsing to zero (OpenDSS rejects kVA=0).
        new_kva = base_kva * factor if factor > 0 else base_kva
        solver._command(dss, f"Edit PVSystem.{name} Pmpp={new_pmpp} kVA={new_kva}")


def _load_buses(dss: Any) -> list[tuple[str, str, str, int, float]]:
    """Return list of ``(load_name, bus1, kv, phases, kva)`` for all loads."""
    loads: list[tuple[str, str, str, int, float]] = []
    dss.Circuit.SetActiveClass("Load")
    flag = dss.ActiveClass.First()
    while flag > 0:
        name = dss.CktElement.Name().split(".", 1)[-1]
        bus1 = dss.Properties.Value("bus1")
        kv = dss.Properties.Value("kV")
        phases = dss.CktElement.NumPhases()
        kva = float(dss.Properties.Value("kVA"))
        loads.append((name, bus1, kv, phases, kva))
        flag = dss.ActiveClass.Next()
    return loads


def _synthesize_pv(dss: Any, factor: float) -> None:
    """Add one PVSystem per load bus, sized ``factor`` * load kVA."""
    if factor <= 0:
        return
    for name, bus1, kv, phases, kva in _load_buses(dss):
        size = factor * kva
        if size <= 0:
            continue
        place_pv_at_bus(dss, bus1, size, float(kv), phases, suffix=f"_{name}")


def _issue_inverter_control_commands(
    dss: Any,
    mode: str,
    *,
    deltaq_factor: float = 0.1,
    var_change_tolerance: float = 0.005,
    voltage_change_tolerance: float = 0.0005,
    max_control_iter: int = 500,
) -> None:
    """Issue IEEE 1547-2018 volt-var/volt-watt ``InvControl`` commands (Spec §5).

    Applies to all PVSystems on the circuit (no ``DERList`` given). Raises
    ``ValueError`` for any ``mode`` other than ``"volt-var"``/``"volt-watt"``.

    The damping parameters close ASM-004 (2026-08-26 plan): OpenDSS's default
    ``deltaQ_factor=0.7`` applies 70% of the computed reactive-power correction
    per control iteration, which limit-cycles the InvControl once it starts
    absorbing Q on X-dominated feeders — raising ``MaxControlIter`` alone never
    fixed it (measured exhaustively in the v1.23 tuning campaign, which varied
    the circuit but never the controller). The damped defaults below converged
    every previously-raising case:

    - ``deltaq_factor`` — fraction of the computed Q correction applied per
      iteration (OpenDSS default 0.7; **0.1** damps the control loop).
    - ``var_change_tolerance`` — convergence tolerance on the per-iteration Q
      change, as a fraction of VARMAX (**0.005**).
    - ``voltage_change_tolerance`` — convergence tolerance on the per-iteration
      terminal-voltage change, in per-unit (**0.0005**).
    - ``max_control_iter`` — control-loop iteration cap (**500**, up from 100).

    ``RefReactivePower=VARMAX`` pins the volt-var curve's Y-axis to the
    inverter's maximum reactive capability rather than available watts, so the
    curve means the same thing at every irradiance.
    """

    if mode == "volt-var":
        solver._command(
            dss,
            "New XYCurve.dssgrid_vv1547b npts=4 Xarray=(0.92,0.98,1.02,1.08) "
            "Yarray=(0.44,0,0,-0.44)",
        )
        solver._command(
            dss,
            "New InvControl.dssgrid_vv mode=VOLTVAR voltage_curvex_ref=rated "
            f"vvc_curve1=dssgrid_vv1547b deltaQ_factor={deltaq_factor} "
            f"VarChangeTolerance={var_change_tolerance} "
            f"VoltageChangeTolerance={voltage_change_tolerance} "
            "RefReactivePower=VARMAX eventlog=no",
        )
        solver._command(dss, f"Set MaxControlIter={max_control_iter}")
    elif mode == "volt-watt":
        solver._command(
            dss, "New XYCurve.dssgrid_vw1547 npts=2 Xarray=(1.06,1.10) Yarray=(1.0,0.0)"
        )
        solver._command(
            dss,
            "New InvControl.dssgrid_vw mode=VOLTWATT voltage_curvex_ref=rated "
            f"voltwatt_curve=dssgrid_vw1547 deltaQ_factor={deltaq_factor} "
            f"VarChangeTolerance={var_change_tolerance} "
            f"VoltageChangeTolerance={voltage_change_tolerance} eventlog=no",
        )
        solver._command(dss, f"Set MaxControlIter={max_control_iter}")
    else:
        raise ValueError(
            f"unknown inverter_control: {mode!r} (expected 'volt-var' or 'volt-watt')"
        )


def place_pv_at_bus(
    dss: Any, bus: str, kva: float, kv: float, phases: int, suffix: str = ""
) -> None:
    """Add a single PVSystem at ``bus`` with the given rating.

    Uses ``suffix`` to make the PVSystem name unique when placing multiple units.
    """
    if kva <= 0:
        return
    pv_name = f"pv_bus_{bus}{suffix}".replace(".", "_").replace(" ", "_")
    bus1 = resolve_bus_nodes(dss, bus, phases=phases)
    solver._command(
        dss,
        f"New PVSystem.{pv_name} bus1={bus1} phases={phases} kV={kv} "
        f"kVA={kva} Pmpp={kva} pf=1.0 irradiance=1 Model=1 "
        f"%Cutin=0.1 %Cutout=0.1",
    )
