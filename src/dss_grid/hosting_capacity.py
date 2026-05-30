"""PV hosting-capacity sweep — NEW relative to the partner code.

For each penetration level the circuit is rebuilt from scratch, the PVSystem
injections are scaled (or synthesized at every load bus when the feeder has no
PV of its own), the snapshot is re-solved, and all four violation checks run.
The hosting capacity is the highest penetration at which every check passes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class HCSample:
    penetration_pct: float
    n_overvoltages: int
    n_undervoltages: int
    n_xfmr_overloads: int
    n_line_overloads: int
    min_pu_voltage: float
    max_pu_voltage: float
    converged: bool

    @property
    def total_violations(self) -> int:
        return (
            self.n_overvoltages
            + self.n_undervoltages
            + self.n_xfmr_overloads
            + self.n_line_overloads
        )


def _existing_pv_names(dss: Any) -> list[str]:
    names = dss.PVsystems.AllNames()
    # opendssdirect returns ['NONE'] when the circuit has no PVSystems.
    if not names or names == ["NONE"]:
        return []
    return names


def _scale_existing_pv(dss: Any, factor: float) -> None:
    """Scale every PVSystem's Pmpp and rated kVA by ``factor`` (p/100)."""
    from dss_grid.solver import _command

    for name in _existing_pv_names(dss):
        dss.PVsystems.Name(name)
        base_pmpp = dss.PVsystems.Pmpp()
        base_kva = dss.PVsystems.kVARated()
        new_pmpp = base_pmpp * factor
        # Keep rated kVA from collapsing to zero (OpenDSS rejects kVA=0).
        new_kva = base_kva * factor if factor > 0 else base_kva
        _command(dss, f"Edit PVSystem.{name} Pmpp={new_pmpp} kVA={new_kva}")


def _synthesize_pv(dss: Any, factor: float) -> None:
    """Add one PVSystem per load bus, sized ``factor`` * load kVA."""
    from dss_grid.solver import _command

    if factor <= 0:
        return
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

    for name, bus1, kv, phases, kva in loads:
        size = factor * kva
        if size <= 0:
            continue
        _command(
            dss,
            f"New PVSystem.pv_syn_{name} bus1={bus1} phases={phases} kV={kv} "
            f"kVA={size} Pmpp={size} pf=1.0 irradiance=1 Model=1 "
            f"%Cutin=0.1 %Cutout=0.1",
        )


def sweep(
    master_file: Path,
    penetrations_pct: list[float],
    synthesize_pv_if_missing: bool = True,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    dss: Any | None = None,
) -> list[HCSample]:
    """Run a PV penetration sweep and return one :class:`HCSample` per level."""
    from dss_grid import checks
    from dss_grid.solver import _command, _load_dss, bus_pu_voltages

    if dss is None:
        dss = _load_dss()
    master_file = Path(master_file)
    samples: list[HCSample] = []

    for p in penetrations_pct:
        factor = p / 100.0
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        if _existing_pv_names(dss):
            _scale_existing_pv(dss, factor)
        elif synthesize_pv_if_missing:
            _synthesize_pv(dss, factor)
        _command(dss, "Solve")

        converged = bool(dss.Solution.Converged())
        under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
        xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
        line, _ = checks.check_line_overloads(dss, line_max_pu)
        bus_v, _, _ = bus_pu_voltages(dss)
        min_v = bus_v[0][0] if bus_v else 0.0
        max_v = bus_v[-1][0] if bus_v else 0.0
        samples.append(
            HCSample(
                penetration_pct=p,
                n_overvoltages=len(over),
                n_undervoltages=len(under),
                n_xfmr_overloads=len(xfmr),
                n_line_overloads=len(line),
                min_pu_voltage=min_v,
                max_pu_voltage=max_v,
                converged=converged,
            )
        )
    return samples


def hosting_capacity(samples: list[HCSample]) -> float:
    """Return the highest penetration_pct with no violations, else 0.0."""
    clean = [s.penetration_pct for s in samples if s.converged and s.total_violations == 0]
    return max(clean) if clean else 0.0
