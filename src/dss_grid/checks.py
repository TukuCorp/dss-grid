"""Violation checks: voltage, transformer loading, line loading, blown fuses.

Pure-function ports of the partner's ``ip_feeder.py`` /
``run_opendss_analysys.py`` violation logic. Each function takes the
``opendssdirect`` module (or any object exposing the same surface) as a
dependency-injection point so unit tests can substitute a fake. The numerical
behaviour is intentionally identical to the partner code so that outputs match
to within solver tolerance.
"""

from __future__ import annotations

import math
from typing import Any


def check_voltage_violations(
    dss: Any, upper_pu: float = 1.05, lower_pu: float = 0.95
) -> tuple[dict[str, float], dict[str, float]]:
    """Return ``(undervoltages, overvoltages)`` dicts keyed by bus name.

    Port of ``ip_feeder.py:8-24``. For each bus, the per-unit voltage magnitude
    of every node is inspected; the bus is flagged if its max node voltage
    exceeds ``upper_pu`` (overvoltage) or its min node voltage drops below
    ``lower_pu`` (undervoltage).
    """
    undervoltages: dict[str, float] = {}
    overvoltages: dict[str, float] = {}
    for bus in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(bus)
        vmag_ang = dss.Bus.puVmagAngle()
        if not vmag_ang:
            continue
        magnitudes = vmag_ang[::2]
        maxv = max(magnitudes)
        minv = min(magnitudes)
        if maxv > upper_pu:
            overvoltages[bus] = maxv
        if minv < lower_pu:
            undervoltages[bus] = minv
    return undervoltages, overvoltages


def check_transformer_overloads(
    dss: Any, max_pu: float = 1.0
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return ``(overloaded_xfmrs, unloaded_xfmrs)``.

    Port of ``ip_feeder.py:26-74``. The per-phase ampacity limit is derived from
    the transformer's high-side kV and kVA rating; loading is the ratio of peak
    measured phase current to that limit.
    """
    overloaded: dict[str, dict[str, Any]] = {}
    unloaded: dict[str, dict[str, Any]] = {}
    dss.Circuit.SetActiveClass("Transformer")
    flag = dss.ActiveClass.First()
    while flag > 0:
        name = dss.CktElement.Name()
        kvs_raw = dss.Properties.Value("kVs")
        if "[" not in kvs_raw:
            # Malformed kVs string — rating can't be derived.
            flag = dss.ActiveClass.Next()
            continue
        kvs_parts = kvs_raw.split("[")[1].split(",")
        if len(kvs_parts) < 2:
            # Malformed/single-winding kVs string — rating can't be derived.
            flag = dss.ActiveClass.Next()
            continue
        hs_kv = float(kvs_parts[0])
        kva = float(dss.Properties.Value("kVA"))
        n_phases = dss.CktElement.NumPhases()
        if hs_kv <= 0 or kva <= 0:
            # Malformed/edge-case rating — can't compute a current limit.
            flag = dss.ActiveClass.Next()
            continue
        if n_phases > 1:
            limit_per_phase = kva / (hs_kv * math.sqrt(3))
        else:
            limit_per_phase = kva / hs_kv
        buses_raw = dss.Properties.Value("buses")
        primary_bus = buses_raw.split("[")[1].split(",")[0] if "[" in buses_raw else buses_raw
        currents = dss.CktElement.CurrentsMagAng()[: 2 * n_phases]
        magnitudes = currents[::2]
        if not magnitudes:
            # No measured phases — can't compute a loading ratio.
            flag = dss.ActiveClass.Next()
            continue
        loading = max(magnitudes) / limit_per_phase
        if loading > max_pu:
            overloaded[name] = {
                "Bus": primary_bus,
                "Loading (p.u.)": loading,
                "kVA": kva,
                "number_of_phases": n_phases,
            }
        elif loading == 0:
            unloaded[name] = {
                "Bus": primary_bus,
                "kVA": kva,
                "number_of_phases": n_phases,
            }
        flag = dss.ActiveClass.Next()
    return overloaded, unloaded


def check_line_overloads(
    dss: Any, max_pu: float = 1.0
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return ``(overloaded_lines, unloaded_lines)``.

    Port of ``ip_feeder.py:76-107``. Loading is peak measured phase current over
    the line's ``NormalAmps`` rating.
    """
    overloaded: dict[str, dict[str, Any]] = {}
    unloaded: dict[str, dict[str, Any]] = {}
    dss.Circuit.SetActiveClass("Line")
    flag = dss.ActiveClass.First()
    while flag > 0:
        name = dss.CktElement.Name()
        bus1 = dss.Properties.Value("bus1")
        bus2 = dss.Properties.Value("bus2")
        limit_per_phase = dss.CktElement.NormalAmps()
        if limit_per_phase <= 0:
            # Unset/edge-case ampacity — can't compute a loading ratio.
            flag = dss.ActiveClass.Next()
            continue
        # A line's Currents() vector holds [re, im] per node at both terminals;
        # one quarter of its length is the phase count at a single terminal.
        phase = int(0.25 * len(dss.CktElement.Currents()))
        currents = dss.CktElement.CurrentsMagAng()[: 2 * phase]
        magnitudes = currents[::2]
        if not magnitudes:
            # No measured phases — can't compute a loading ratio.
            flag = dss.ActiveClass.Next()
            continue
        loading = max(magnitudes) / float(limit_per_phase)
        if loading > max_pu:
            overloaded[name] = {"Bus1": bus1, "Bus2": bus2, "Loading (p.u.)": loading}
        elif loading == 0:
            unloaded[name] = {"Bus1": bus1, "Bus2": bus2}
        flag = dss.ActiveClass.Next()
    return overloaded, unloaded


def check_voltage_fluctuation(
    der_on_pu: dict[str, float],
    der_off_pu: dict[str, float],
    max_step: float = 0.03,
) -> dict[str, float]:
    """Return ``{bus: delta_pu}`` for buses where DER switching exceeds ``max_step``.

    Takes two per-bus p.u. voltage dicts (DER on / DER off) and returns the
    buses whose absolute voltage step exceeds the configurable threshold.
    """
    violations: dict[str, float] = {}
    all_buses = set(der_on_pu) | set(der_off_pu)
    for bus in all_buses:
        von = der_on_pu.get(bus, 1.0)
        voff = der_off_pu.get(bus, 1.0)
        delta = abs(von - voff)
        if delta > max_step + 1e-9:
            violations[bus] = delta
    return violations


def check_reverse_power_flow(dss: Any) -> dict[str, float]:
    """Return ``{element_name: net_kW}`` for elements with net reverse power flow.

    Reads signed real power at the feeder head (circuit ``TotalPower``).
    OpenDSS's ``TotalPower()[0]`` is negative when the source is delivering
    power into a load-dominated circuit (normal case) and positive when the
    circuit is net-generating and exporting power back through the source
    (reverse flow). This matches the partner's loss-percentage sign
    correction in ``run_opendss_analysys.py:606`` (``if total_power < 0`` —
    after the partner's own ``* -1`` — ``negate``), which only triggers in the
    net-export case, i.e. when the raw, un-negated value is positive.

    Returns ``{"feeder_head": total_power_kw}`` when the circuit is exporting,
    otherwise an empty dict.
    """
    total_power_kw = dss.Circuit.TotalPower()[0]
    if total_power_kw > 0:
        return {"feeder_head": total_power_kw}
    return {}


def check_fault_current_violations(
    fault_currents: dict[str, float],
    ratings: dict[str, float] | None = None,
    *,
    flag_unknown: bool = False,
) -> dict[str, float]:
    """Return ``{bus: fault_current_kA}`` for buses exceeding interrupting ratings.

    When ``ratings`` is None (ratings unknown) and ``flag_unknown`` is False
    (the default), the criterion is inactive and this returns ``{}`` — with no
    known ratings there is nothing to bind against. Passing
    ``flag_unknown=True`` restores the legacy behavior of flagging every bus
    with non-zero fault current with the note value -1.0 ("rating unknown").
    When ``ratings`` is provided, only buses whose fault current exceeds their
    interrupting rating are returned; buses absent from ``ratings`` are
    flagged with -1.0 only when ``flag_unknown`` is True.
    """
    violations: dict[str, float] = {}
    if ratings is None:
        if not flag_unknown:
            return violations
        for bus, isc_ka in fault_currents.items():
            if isc_ka > 0:
                violations[bus] = -1.0
        return violations
    for bus, isc_ka in fault_currents.items():
        if bus in ratings and isc_ka > ratings[bus]:
            violations[bus] = isc_ka
        elif bus not in ratings and isc_ka > 0:
            violations[bus] = -1.0
    return violations


def check_blown_fuses(dss: Any) -> list[str]:
    """Return list of blown fuse names.

    Port of ``run_opendss_analysys.py:27-37``, guarded against circuits that
    contain no fuses (the partner loop assumed at least one).
    """
    blown: list[str] = []
    if dss.Fuses.Count() == 0:
        return blown
    dss.Fuses.First()
    while True:
        if dss.Fuses.IsBlown():
            blown.append(dss.Fuses.Name())
        if not dss.Fuses.Next() > 0:
            break
    return blown


def controls_present(dss: Any) -> dict[str, bool]:
    """Detect voltage-control devices: regulators/LTCs and capacitor controls."""
    present: dict[str, bool] = {}
    try:
        present["regulator"] = dss.RegControls.Count() > 0
    except Exception:
        present["regulator"] = False
    try:
        present["capacitor"] = dss.CapControls.Count() > 0
    except Exception:
        present["capacitor"] = False
    return present


def check_storage_summary(dss: Any) -> list[dict[str, float | str]]:
    """Return one row per Storage element with name, state, and SOC.

    Storage injection is already reflected in ``Circuit.TotalPower``; this
    helper exists so the report can name the batteries present in the model.
    """
    rows: list[dict[str, float | str]] = []
    try:
        count = dss.Storages.Count()
    except Exception:
        return rows
    if count == 0:
        return rows
    dss.Storages.First()
    while True:
        name = dss.Storages.Name()
        try:
            state = float(dss.Storages.State())
        except Exception:
            state = 0.0
        try:
            soc = float(dss.Storages.puSOC())
        except Exception:
            soc = 0.0
        rows.append({"name": name, "state": state, "puSOC": soc})
        if not dss.Storages.Next() > 0:
            break
    return rows


def check_backfeed(dss: Any, allow_export: bool = False) -> dict[str, float]:
    """Return ``{element_name: net_kW}`` for elements with net export to the grid.

    When ``allow_export`` is True, returns an empty dict (export is permitted).
    Otherwise reuses :func:`check_reverse_power_flow` and returns the export
    reading at the feeder head when the circuit is net-generating.
    """
    if allow_export:
        return {}
    return check_reverse_power_flow(dss)
