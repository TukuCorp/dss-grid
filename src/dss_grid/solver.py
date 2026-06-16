"""OpenDSS solve wrapper (snapshot + timeseries) with optional pandapower cross-check.

The OpenDSS engine (``opendssdirect.py``) is a process-global singleton, so these
functions operate on one active circuit at a time. Multi-feeder parallelism must
therefore use *processes*, not threads (see :mod:`dss_grid.discover` /
``solve_all``). ``opendssdirect`` is imported lazily so that importing this module
(and running the smoke tests) does not require the engine to be installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class SolveResult:
    converged: bool
    total_power_kw: float
    losses_kw: float
    pct_losses: float


@dataclass
class SnapshotAnalysis:
    """Everything needed to write the partner-compatible snapshot CSVs."""

    master_file: Path
    result: SolveResult
    undervoltages: dict[str, float]
    overvoltages: dict[str, float]
    transformer_overloads: dict[str, dict]
    line_overloads: dict[str, dict]
    blown_fuses: list[str]
    # Sorted ascending list of (avg per-unit voltage, bus name) for energized buses.
    bus_voltages: list[tuple[float, str]] = field(default_factory=list)
    deenergized_buses: list[str] = field(default_factory=list)
    # Bus electrical distance from the source (km), keyed by bus name.
    bus_distances: dict[str, float] = field(default_factory=dict)


def _load_dss() -> Any:
    import opendssdirect as dss

    return dss


def _command(dss: Any, cmd: str) -> str:
    """Run a raw OpenDSS command across opendssdirect.py API variants."""
    text = getattr(dss, "Text", None)
    if text is not None and hasattr(text, "Command"):
        text.Command(cmd)
        return text.Result() if hasattr(text, "Result") else ""
    return dss.run_command(cmd)


def solve_snapshot(
    master_file: Path, dss: Any | None = None, load_mult: float = 1.0
) -> SolveResult:
    """Redirect ``master_file`` and run a single snapshot Solve.

    Port of ``ip_feeder.py:111-125``. Loss percentage follows the partner's sign
    convention (TotalPower is negated; a net-generating circuit flips the sign).
    When ``load_mult`` != 1.0, the ``LoadMult`` is set before solving so that
    the operating point reflects a different loading scenario (e.g. min-load).
    """
    if dss is None:
        dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, f'Redirect "{Path(master_file)}"')
    if load_mult != 1.0:
        _command(dss, f"Set LoadMult={load_mult}")
    _command(dss, "Solve")

    converged = bool(dss.Solution.Converged())
    losses_kw = dss.Circuit.Losses()[0] / 1000.0
    total_power_kw = dss.Circuit.TotalPower()[0] * -1
    if total_power_kw == 0:
        pct_losses = 0.0
    else:
        pct_losses = 100 * losses_kw / total_power_kw
    if total_power_kw < 0:
        pct_losses = -pct_losses
    return SolveResult(converged, total_power_kw, losses_kw, pct_losses)


def bus_pu_voltages(
    dss: Any,
) -> tuple[list[tuple[float, str]], list[str], dict[str, float]]:
    """Per-bus average per-unit voltage, de-energized buses, and distances.

    Port of ``ip_feeder.py:192-230``. For each bus the magnitude of every node's
    complex per-unit voltage is averaged over the energized nodes. A bus whose
    average is zero is treated as de-energized (open switch or blown fuse).
    Returns ``(energized_sorted, deenergized, distances)`` where ``distances``
    maps each energized bus to its electrical distance from the source.
    """
    energized: list[tuple[float, str]] = []
    deenergized: list[str] = []
    distances: dict[str, float] = {}
    for name in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(name)
        pus = dss.Bus.PuVoltage()
        total = 0.0
        count = 0
        for i in range(len(pus) // 2):
            mag = abs(complex(pus[2 * i], pus[2 * i + 1]))
            if mag > 0:
                total += mag
                count += 1
        avg = 0.0 if count == 0 else total / count
        if avg > 0:
            energized.append((avg, name))
            distances[name] = dss.Bus.Distance()
        else:
            deenergized.append(name)
    energized.sort()
    return energized, deenergized, distances


def analyze_snapshot(
    master_file: Path,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    dss: Any | None = None,
    load_mult: float = 1.0,
) -> SnapshotAnalysis:
    """Solve a feeder snapshot and run every violation check.

    Orchestrates :func:`solve_snapshot`, the four checks in
    :mod:`dss_grid.checks`, and the bus-voltage table — the analysis half of the
    partner's ``ip_feeder.py`` driver, restructured as a reusable function.
    """
    from dss_grid import checks

    if dss is None:
        dss = _load_dss()
    result = solve_snapshot(master_file, dss=dss, load_mult=load_mult)
    undervoltages, overvoltages = checks.check_voltage_violations(dss, upper_pu, lower_pu)
    transformer_overloads, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
    line_overloads, _ = checks.check_line_overloads(dss, line_max_pu)
    blown_fuses = checks.check_blown_fuses(dss)
    bus_voltages, deenergized, distances = bus_pu_voltages(dss)
    return SnapshotAnalysis(
        master_file=Path(master_file),
        result=result,
        undervoltages=undervoltages,
        overvoltages=overvoltages,
        transformer_overloads=transformer_overloads,
        line_overloads=line_overloads,
        blown_fuses=blown_fuses,
        bus_voltages=bus_voltages,
        deenergized_buses=deenergized,
        bus_distances=distances,
    )


def _analyze_one(args: tuple[Path, dict]) -> SnapshotAnalysis:
    """Top-level worker for :func:`solve_all` (must be importable for spawn).

    Each pool process owns its own OpenDSS singleton, which is why feeders are
    farmed out to *processes* rather than threads.
    """
    master_file, kwargs = args
    return analyze_snapshot(master_file, **kwargs)


def solve_all(
    feeders: list,
    max_workers: int | None = None,
    on_done=None,
    **analyze_kwargs,
) -> dict:
    """Analyze many feeders in parallel, one OpenDSS process each.

    ``feeders`` is a list of objects exposing a ``master_file`` attribute (e.g.
    :class:`dss_grid.discover.FeederRef`). Returns ``{feeder: SnapshotAnalysis}``.
    ``on_done(feeder)`` is invoked as each result lands (for progress bars).
    """
    from concurrent.futures import ProcessPoolExecutor, as_completed

    results: dict = {}
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_analyze_one, (Path(f.master_file), analyze_kwargs)): f
            for f in feeders
        }
        for future in as_completed(futures):
            feeder = futures[future]
            results[feeder] = future.result()
            if on_done is not None:
                on_done(feeder)
    return results


def fault_study(master_file: Path, dss: Any | None = None) -> dict[str, float]:
    """Run a fault study and return ``{bus_name: Isc_kA}`` for each bus.

    Sets ``Mode=Faultstudy``, solves, collects per-bus fault currents via
    ``dss.Bus.Isc()``, then restores snapshot mode. Returns the dict of
    buses with non-zero fault current magnitude.
    """
    if dss is None:
        dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, f'Redirect "{Path(master_file)}"')
    _command(dss, "Set Mode=Faultstudy")
    _command(dss, "Solve")
    fault_currents: dict[str, float] = {}
    for name in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(name)
        isc = dss.Bus.Isc()
        if isc:
            mags = [abs(complex(isc[i], isc[i + 1])) for i in range(0, len(isc), 2)]
            max_isc = max(mags)
            if max_isc > 0:
                fault_currents[name] = max_isc / 1000.0  # A -> kA
    _command(dss, "Set Mode=SnapShot")
    return fault_currents


def solve_timeseries(master_file: Path, n_steps: int) -> list[SolveResult]:
    """Iterate the OpenDSS solution ``n_steps`` times."""
    raise NotImplementedError("Out of scope for v1 — see plans/ §8 (SMART-DS timeseries)")


def solve_pandapower(master_file: Path):
    """Convert the circuit, run pandapower NR power flow, return a cross-check.

    Thin alias for :func:`dss_grid.crosscheck.solve_pandapower` (returns a
    ``CrossCheckResult``).
    """
    from dss_grid.crosscheck import solve_pandapower as _impl

    return _impl(master_file)
