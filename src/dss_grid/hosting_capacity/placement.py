"""PV/BESS/load placement primitives for hosting-capacity studies.

Re-exports the OpenDSS-issuing placement helpers from
:mod:`dss_grid.pv_placement` (their engine-layer home since v3.1.0), hosts the
storage/load placement helpers that still live in this package, and discovers
placement-candidate buses. Pure move from ``hosting_capacity.py`` — no
behaviour change."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dss_grid.pv_placement import (
    _existing_pv_names,
    _issue_inverter_control_commands,
    _load_buses,
    _scale_existing_pv,
    _synthesize_pv,
    bus_element_kv,
    bus_phase_nodes,
    place_pv_at_bus,
    resolve_bus_nodes,
)

__all__ = [
    "_existing_pv_names",
    "_existing_storage_names",
    "_issue_inverter_control_commands",
    "_load_buses",
    "_restore_pv_irradiance",
    "_scale_existing_pv",
    "_synthesize_load",
    "_synthesize_pv",
    "candidate_buses",
    "place_bess_at_bus",
    "place_pv_at_bus",
]


def _existing_storage_names(dss: Any) -> list[str]:
    """Return names of all Storage elements in the active circuit."""
    try:
        names = dss.Storages.AllNames()
    except Exception:
        return []
    if not names or names == ["NONE"]:
        return []
    return list(names)


def place_bess_at_bus(
    dss: Any,
    bus: str,
    kw: float,
    kwh: float,
    *,
    kv: float | None = None,
    phases: int | None = None,
    state: float = 0.5,
    dispatch: str = "charging",
    suffix: str = "",
    charge_eff: float = 90.0,
    discharge_eff: float = 90.0,
) -> None:
    """Add a single Storage element (BESS) at ``bus``.

    ``kw`` is the rated real-power capability (kW), ``kwh`` is the energy
    capacity, and ``state`` (0-100) is the initial state-of-charge percentage.
    ``kv`` and ``phases`` default to the active circuit's bus rating (converted
    to line-to-line for 2-/3-phase buses and line-to-neutral for 1-phase buses)
    so OpenDSS does not fall back to its 12.47 kV 3-phase defaults.
    ``dispatch`` is the snapshot dispatch posture: ``"charging"`` (default —
    rated power absorption, what an export-limiting battery does during a PV
    peak), ``"idling"`` (no ``State=`` token), or ``"discharging"``. Note the
    existing ``state`` parameter is *state of charge*, not dispatch state — do
    not overload it. Uses ``suffix`` to make the Storage name unique when
    placing multiple units.
    """
    from dss_grid.private_wire import _dispatch_state_token, _validate_bess_dispatch
    from dss_grid.solver import _command

    _validate_bess_dispatch(dispatch)
    if kw <= 0 or kwh <= 0:
        return

    bus_base, *node_tokens = bus.split(".")
    explicit_nodes = [n for n in node_tokens if n and n != "0"]
    if (kv is None or phases is None) and hasattr(dss, "Circuit") and hasattr(dss, "Bus"):
        bus_idx = dss.Circuit.SetActiveBus(bus_base)
        if bus_idx != -1:
            if phases is None:
                live_nodes = bus_phase_nodes(dss, bus_base)
                phases = (
                    len(explicit_nodes)
                    if explicit_nodes
                    else (len(live_nodes) or dss.Bus.NumNodes() or 3)
                )
            if kv is None:
                raw_kv = abs(dss.Bus.kVBase())
                if raw_kv > 0:
                    kv = bus_element_kv(raw_kv, phases)

    name = f"bess_bus_{bus}{suffix}".replace(".", "_").replace(" ", "_")
    bus1 = resolve_bus_nodes(dss, bus, phases=phases)
    phases_token = f" phases={phases}" if phases is not None else ""
    kv_token = f" kV={kv:g}" if kv is not None else ""
    state_token = _dispatch_state_token(dispatch)
    state_suffix = f" {state_token}" if state_token else ""
    _command(
        dss,
        f"New Storage.{name} bus1={bus1}{phases_token}{kv_token} "
        f"kWrated={kw:g} kWhrated={kwh:g} "
        f"%stored={state:g} %EffCharge={charge_eff:g} %EffDischarge={discharge_eff:g}"
        f"{state_suffix}",
    )


def _restore_pv_irradiance(dss: Any, authored: dict[str, float]) -> None:
    """Restore per-PVSystem irradiance after :func:`evaluate_sample`'s flicker block.

    The flicker comparison zeroes every PVSystem's irradiance and leaves it
    there; the per-level circuit reload used to restore it implicitly. The
    in-place sweep calls this after every evaluation so the next level solves
    the same circuit a reload would have built. ``authored`` maps pre-existing
    PVSystem names to their post-load irradiance; synthesized trial elements
    (absent from ``authored``) are restored to ``1.0``, the value they are
    created with.
    """
    from dss_grid.solver import _command

    for name in _existing_pv_names(dss):
        _command(dss, f"Edit PVSystem.{name} irradiance={authored.get(name, 1.0)}")


def candidate_buses(master_file: Path) -> list[tuple[str, float, int]]:
    """Return ``[(bus_name, kv, phases), ...]`` for load-bearing and 3-phase primary buses.

    Uses an OpenDSS solve to discover the bus list, then filters to:
    1. Buses that have a load element attached
    2. Three-phase primary nodes (kv >= 10)
    """
    from dss_grid.engine import DssSession
    from dss_grid.solver import _command

    with DssSession() as session:
        dss = session.raw()
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        _command(dss, "Solve")

        load_buses: set[str] = set()
        dss.Circuit.SetActiveClass("Load")
        f = dss.ActiveClass.First()
        while f > 0:
            bus1 = dss.Properties.Value("bus1").split(".")[0]
            load_buses.add(bus1)
            f = dss.ActiveClass.Next()

        candidates: list[tuple[str, float, int]] = []
        for name in dss.Circuit.AllBusNames():
            dss.Circuit.SetActiveBus(name)
            live_nodes = bus_phase_nodes(dss, name)
            phases = len(live_nodes) if live_nodes else dss.Bus.NumNodes()
            kv = bus_element_kv(dss.Bus.kVBase(), phases)
            in_loads = name in load_buses
            # Nominal line-to-line kV >= 10 identifies 3-phase MV primary buses.
            is_primary = phases >= 3 and kv >= 10.0
            if in_loads or is_primary:
                candidates.append((name, kv, phases))
    return sorted(set(candidates))


def _synthesize_load(dss: Any, factor: float) -> None:
    """Add incremental load at each load bus, sized ``factor`` * existing kVA."""
    from dss_grid.solver import _command

    if factor <= 0:
        return
    for name, bus1, kv, phases, kva in _load_buses(dss):
        add_kva = factor * kva
        if add_kva <= 0:
            continue
        load_name = f"ev_load_{name}"
        resolved_bus = resolve_bus_nodes(dss, bus1, phases=phases)
        _command(
            dss,
            f"New Load.{load_name} bus1={resolved_bus} phases={phases} "
            f"kV={kv} kVA={add_kva} pf=0.95",
        )
