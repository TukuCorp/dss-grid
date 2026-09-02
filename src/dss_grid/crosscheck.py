"""Independent power-flow cross-check via pandapower.

Builds a balanced positive-sequence pandapower network from the active OpenDSS
circuit (read through ``opendssdirect``), runs a Newton-Raphson power flow, and
diffs the per-bus voltage magnitudes against OpenDSS. The purpose is to catch
model-entry and engine-quirk bugs, not to be a general OpenDSS importer.

Scope / known modelling differences (documented, not bugs):
- positive-sequence balanced equivalent (OpenDSS here is balanced 3-phase wye);
- Reactor elements are treated as closed bus-bus switches (the partner uses them
  as switches in feeder 477);
- only Vsource / Line / Transformer / Load / PVSystem elements are converted.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class CrossCheckResult:
    converged: bool
    # bus name -> (opendss_pu, pandapower_pu, abs_diff)
    comparison: dict[str, tuple[float, float, float]]
    max_abs_diff: float
    # element class name -> count of instances present in OpenDSS but absent
    # from the pandapower model (honest boundary on the "<0.5% agreement"
    # claim: it covers exactly what was compared).
    skipped_elements: dict[str, int] = field(default_factory=dict)

    def exceedances(self, tol: float = 0.005) -> dict[str, tuple[float, float, float]]:
        return {b: v for b, v in self.comparison.items() if v[2] > tol}


def _count_skipped_elements(dss: Any) -> dict[str, int]:
    """Count OpenDSS element classes the pandapower importer does not convert."""
    skipped: dict[str, int] = {}

    def _count(label: str, getter) -> None:
        try:
            count = int(getter())
        except Exception:
            count = 0
        if count > 0:
            skipped[label] = count

    _count("Capacitor", lambda: dss.Capacitors.Count())
    _count("RegControl", lambda: dss.RegControls.Count())
    _count("Storage", lambda: dss.Storages.Count())

    multi_winding = 0
    n = dss.Transformers.First()
    while n > 0:
        try:
            n_windings = int(float(dss.Properties.Value("windings")))
        except (TypeError, ValueError):
            n_windings = 2
        if n_windings > 2:
            multi_winding += 1
        n = dss.Transformers.Next()
    if multi_winding:
        skipped["Transformer(multi-winding)"] = multi_winding
    return skipped


def _strip_nodes(bus: str) -> str:
    """'busname.1.2.3' -> 'busname' (lowercased to match OpenDSS bus keys)."""
    return bus.split(".", 1)[0].lower()


def _vsource_bus(dss: Any) -> str:
    """Return the (stripped) bus the circuit's Vsource is actually connected to."""
    name = dss.Vsources.AllNames()[0]
    dss.Circuit.SetActiveElement(f"Vsource.{name}")
    return _strip_nodes(dss.Properties.Value("bus1"))


def _build_net(dss: Any):
    import pandapower as pp

    net = pp.create_empty_network()
    bus_idx: dict[str, int] = {}
    for name in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(name)
        vn_kv = dss.Bus.kVBase() * math.sqrt(3)  # kVBase is line-to-neutral
        bus_idx[name.lower()] = pp.create_bus(net, vn_kv=vn_kv, name=name)

    # Slack: read the Vsource's actual bus, not assumed to be AllBusNames()[0].
    source_bus = _vsource_bus(dss)
    pp.create_ext_grid(net, bus=bus_idx[source_bus], vm_pu=dss.Vsources.PU())

    # Lines
    n = dss.Lines.First()
    while n > 0:
        b1 = _strip_nodes(dss.Lines.Bus1())
        b2 = _strip_nodes(dss.Lines.Bus2())
        length = dss.Lines.Length() or 1.0
        pp.create_line_from_parameters(
            net,
            from_bus=bus_idx[b1],
            to_bus=bus_idx[b2],
            length_km=1.0,
            r_ohm_per_km=dss.Lines.R1() * length,
            x_ohm_per_km=dss.Lines.X1() * length,
            c_nf_per_km=dss.Lines.C1() * length,
            max_i_ka=max(dss.CktElement.NormalAmps() / 1000.0, 0.001),
        )
        n = dss.Lines.Next()

    # Transformers (2-winding)
    n = dss.Transformers.First()
    while n > 0:
        name = dss.Transformers.Name()
        dss.Circuit.SetActiveElement(f"Transformer.{name}")
        raw_buses = dss.Properties.Value("buses").strip("[]").split(",")
        raw_kvs = dss.Properties.Value("kVs").strip("[]").split(",")
        buses = [b.strip() for b in raw_buses if b.strip()]
        kvs = [k.strip() for k in raw_kvs if k.strip()]
        hv, lv = _strip_nodes(buses[0]), _strip_nodes(buses[1])
        sn_mva = dss.Transformers.kVA() / 1000.0
        xhl = dss.Transformers.Xhl()
        vkr = 2.0 * dss.Transformers.R()  # both windings' %R
        vk = math.sqrt(vkr**2 + xhl**2)
        pp.create_transformer_from_parameters(
            net,
            hv_bus=bus_idx[hv],
            lv_bus=bus_idx[lv],
            sn_mva=sn_mva,
            vn_hv_kv=float(kvs[0]),
            vn_lv_kv=float(kvs[1]),
            vk_percent=vk,
            vkr_percent=vkr,
            pfe_kw=0.0,
            i0_percent=0.0,
        )
        n = dss.Transformers.Next()

    # Loads
    n = dss.Loads.First()
    while n > 0:
        bus = _strip_nodes(dss.Properties.Value("bus1"))
        pp.create_load(
            net, bus=bus_idx[bus], p_mw=dss.Loads.kW() / 1000.0, q_mvar=dss.Loads.kvar() / 1000.0
        )
        n = dss.Loads.Next()

    # PV systems -> static generators (pf=1 in this model => q=0)
    pv_names = dss.PVsystems.AllNames()
    if pv_names and pv_names != ["NONE"]:
        n = dss.PVsystems.First()
        while n > 0:
            name = dss.PVsystems.Name()
            dss.Circuit.SetActiveElement(f"PVSystem.{name}")
            bus = _strip_nodes(dss.Properties.Value("bus1"))
            pp.create_sgen(net, bus=bus_idx[bus], p_mw=dss.PVsystems.Pmpp() / 1000.0, q_mvar=0.0)
            n = dss.PVsystems.Next()

    # Reactors -> closed bus-bus switches (partner uses them as switches)
    reactors = dss.Reactors.AllNames()
    if reactors and reactors != ["NONE"]:
        n = dss.Reactors.First()
        while n > 0:
            name = dss.Reactors.Name()
            dss.Circuit.SetActiveElement(f"Reactor.{name}")
            b1 = _strip_nodes(dss.Properties.Value("bus1"))
            b2v = dss.Properties.Value("bus2")
            b2 = _strip_nodes(b2v) if b2v else ""
            if b2 and b2 in bus_idx and b1 in bus_idx:
                pp.create_switch(net, bus=bus_idx[b1], element=bus_idx[b2], et="b", closed=True)
            n = dss.Reactors.Next()

    return net, bus_idx


def solve_pandapower(master_file: Path) -> CrossCheckResult:
    """Solve ``master_file`` in OpenDSS, mirror it in pandapower, and compare.

    Returns a :class:`CrossCheckResult` with per-bus OpenDSS-vs-pandapower p.u.
    voltages and the maximum absolute difference.
    """
    import pandapower as pp

    from dss_grid.engine import DssSession
    from dss_grid.solver import _solve_snapshot, bus_pu_voltages

    with DssSession() as session:
        dss = session.raw()
        _solve_snapshot(dss, master_file, 1.0)
        odss_v = {name: pu for pu, name in bus_pu_voltages(dss)[0]}

        net, bus_idx = _build_net(dss)
        skipped = _count_skipped_elements(dss)
        try:
            pp.runpp(net, calculate_voltage_angles=True, init="flat")
            converged = bool(net["converged"])
        except pp.LoadflowNotConverged:
            converged = False

        comparison: dict[str, tuple[float, float, float]] = {}
        if converged:
            vm = net.res_bus["vm_pu"]
            for name, idx in bus_idx.items():
                if name in odss_v and idx in vm.index:
                    o = odss_v[name]
                    p = float(vm.at[idx])
                    comparison[name] = (o, p, abs(o - p))
        max_diff = max((v[2] for v in comparison.values()), default=float("inf"))
    return CrossCheckResult(
        converged=converged,
        comparison=comparison,
        max_abs_diff=max_diff,
        skipped_elements=skipped,
    )
