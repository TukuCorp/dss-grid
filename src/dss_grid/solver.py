"""OpenDSS solve wrapper (snapshot + timeseries) with optional pandapower cross-check.

The OpenDSS engine (``opendssdirect.py``) is a process-global singleton, so these
functions operate on one active circuit at a time. Multi-feeder parallelism must
therefore use *processes*, not threads (see :mod:`dss_grid.discover` /
``solve_all``). In-process exclusivity is enforced by
:class:`dss_grid.engine.DssSession` — the single explicit owner of engine
access; callers that need a multi-step engine operation sequence
(``hosting_capacity.sweep``, the private-wire builder, the MCP child) hold a
session, and every engine entry in ``src/dss_grid/`` goes through it (enforced
by ``tests/test_engine_ownership.py``). ``opendssdirect`` is imported lazily so
that importing this module (and running the smoke tests) does not require the
engine to be installed.

Layering (v2.4.0): this module provides low-level engine primitives (solve,
QSTS, fault study, bus voltages); criteria evaluation on a solved circuit lives
in :mod:`dss_grid.evaluation`, which composes these primitives with the checks.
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
    transformer_overloads: dict[str, dict[str, Any]]
    line_overloads: dict[str, dict[str, Any]]
    blown_fuses: list[str]
    # Sorted ascending list of (avg per-unit voltage, bus name) for energized buses.
    bus_voltages: list[tuple[float, str]] = field(default_factory=list)
    deenergized_buses: list[str] = field(default_factory=list)
    # Bus electrical distance from the source (km), keyed by bus name.
    bus_distances: dict[str, float] = field(default_factory=dict)


@dataclass
class TimeseriesResult:
    """One QSTS time-step result."""

    step: int
    hour: float
    converged: bool
    min_pu_voltage: float
    max_pu_voltage: float
    total_power_kw: float
    losses_kw: float
    pct_losses: float
    n_overvoltages: int
    n_undervoltages: int
    n_xfmr_overloads: int
    n_line_overloads: int
    reverse_flow: bool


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
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _solve_snapshot(session.raw(), master_file, load_mult)
    return _solve_snapshot(dss, master_file, load_mult)


def _solve_snapshot(dss: Any, master_file: Path, load_mult: float) -> SolveResult:
    _command(dss, "Clear")
    _command(dss, f'Redirect "{Path(master_file)}"')
    # Always set LoadMult: the option survives Clear/Redirect (v2.2.0 fix).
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
    if dss is None:
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _analyze_snapshot(
                session.raw(),
                master_file,
                upper_pu,
                lower_pu,
                transformer_max_pu,
                line_max_pu,
                load_mult,
            )
    return _analyze_snapshot(
        dss, master_file, upper_pu, lower_pu, transformer_max_pu, line_max_pu, load_mult
    )


def _analyze_snapshot(
    dss: Any,
    master_file: Path,
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
    load_mult: float,
) -> SnapshotAnalysis:
    from dss_grid import checks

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
            executor.submit(_analyze_one, (Path(f.master_file), analyze_kwargs)): f for f in feeders
        }
        for future in as_completed(futures):
            feeder = futures[future]
            results[feeder] = future.result()
            if on_done is not None:
                on_done(feeder)
    return results


def _collect_fault_currents(dss: Any) -> dict[str, float]:
    """Read per-bus fault current (kA) off the already-solved circuit."""
    fault_currents: dict[str, float] = {}
    for name in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(name)
        isc = dss.Bus.Isc()
        if isc:
            mags = [abs(complex(isc[i], isc[i + 1])) for i in range(0, len(isc), 2)]
            max_isc = max(mags)
            if max_isc > 0:
                fault_currents[name] = max_isc / 1000.0  # A -> kA
    return fault_currents


def fault_study(master_file: Path, dss: Any | None = None) -> dict[str, float]:
    """Run a fresh fault study and return ``{bus_name: Isc_kA}`` for each bus.

    Clears and re-``Redirect``s the master file, sets ``Mode=Faultstudy``,
    solves, collects per-bus fault currents via ``dss.Bus.Isc()``, then
    restores snapshot mode. Returns the dict of buses with non-zero fault
    current magnitude.
    """
    if dss is None:
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _fault_study(session.raw(), master_file)
    return _fault_study(dss, master_file)


def _fault_study(dss: Any, master_file: Path) -> dict[str, float]:
    _command(dss, "Clear")
    _command(dss, f'Redirect "{Path(master_file)}"')
    _command(dss, "Set Mode=Faultstudy")
    _command(dss, "Solve")
    fault_currents = _collect_fault_currents(dss)
    _command(dss, "Set Mode=SnapShot")
    return fault_currents


def fault_study_in_place(dss: Any) -> dict[str, float]:
    """Run a fault study on the already-loaded circuit, without re-``Redirect``.

    Unlike :func:`fault_study`, this does not ``Clear``/``Redirect`` the
    master file first, so it reflects whatever PV/DER scaling is currently
    applied to ``dss`` (e.g. mid-sweep). Sets ``Mode=Faultstudy``, solves,
    collects per-bus fault currents, then restores snapshot mode in a
    ``finally`` block so a failure never leaves the circuit stuck in
    fault-study mode.
    """
    try:
        _command(dss, "Set Mode=Faultstudy")
        _command(dss, "Solve")
        return _collect_fault_currents(dss)
    finally:
        _command(dss, "Set Mode=SnapShot")


def solve_timeseries(
    master_file: Path,
    n_steps: int = 24,
    *,
    penetration_pct: float = 100.0,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    dss: Any | None = None,
    load_shape: list[float] | None = None,
    pv_shape: list[float] | None = None,
) -> list[TimeseriesResult]:
    """Run a deterministic 24-step QSTS and return per-step criteria.

    When ``load_shape``/``pv_shape`` are not supplied, falls back to synthetic
    24-step illustrative shapes (clearly labeled in outputs). When supplied,
    each must have length ``n_steps``. The feeder is rebuilt, PV is
    synthesized proportionally to load kVA at the requested
    ``penetration_pct``, and OpenDSS ``Mode=Daily`` is stepped.
    """
    if dss is None:
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _solve_timeseries(
                session.raw(),
                master_file,
                n_steps=n_steps,
                penetration_pct=penetration_pct,
                upper_pu=upper_pu,
                lower_pu=lower_pu,
                transformer_max_pu=transformer_max_pu,
                line_max_pu=line_max_pu,
                load_shape=load_shape,
                pv_shape=pv_shape,
            )
    return _solve_timeseries(
        dss,
        master_file,
        n_steps=n_steps,
        penetration_pct=penetration_pct,
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=transformer_max_pu,
        line_max_pu=line_max_pu,
        load_shape=load_shape,
        pv_shape=pv_shape,
    )


def _solve_timeseries(
    dss: Any,
    master_file: Path,
    *,
    n_steps: int,
    penetration_pct: float,
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
    load_shape: list[float] | None,
    pv_shape: list[float] | None,
) -> list[TimeseriesResult]:
    from dss_grid.hosting_capacity import (
        _existing_pv_names,
        _scale_existing_pv,
        _synthesize_pv,
    )

    master_file = Path(master_file)

    if load_shape is not None:
        if len(load_shape) != n_steps:
            raise ValueError(f"load_shape must have length {n_steps}, got {len(load_shape)}")
    else:
        load_shape = _synthetic_load_shape(n_steps)

    if pv_shape is not None:
        if len(pv_shape) != n_steps:
            raise ValueError(f"pv_shape must have length {n_steps}, got {len(pv_shape)}")
    else:
        pv_shape = _synthetic_pv_shape(n_steps)

    _command(dss, "Clear")
    _command(dss, f'Redirect "{master_file}"')

    _define_loadshape(dss, "ls_profile", load_shape)
    _define_loadshape(dss, "pv_profile", pv_shape)

    _assign_load_daily(dss, "ls_profile")

    if not _existing_pv_names(dss):
        _synthesize_pv(dss, penetration_pct / 100.0)
    else:
        _scale_existing_pv(dss, penetration_pct / 100.0)

    _assign_pv_daily(dss, "pv_profile")

    _command(dss, "Set Mode=Daily")
    _command(dss, "Set number=1")
    _command(dss, "Set stepsize=1h")

    results: list[TimeseriesResult] = []
    for step in range(n_steps):
        _command(dss, "Solve")
        converged = bool(dss.Solution.Converged())
        counts = _evaluate_qsts_step(
            dss,
            upper_pu=upper_pu,
            lower_pu=lower_pu,
            transformer_max_pu=transformer_max_pu,
            line_max_pu=line_max_pu,
        )
        bus_v, _, _ = bus_pu_voltages(dss)
        min_v = bus_v[0][0] if bus_v else 0.0
        max_v = bus_v[-1][0] if bus_v else 0.0
        losses_kw = dss.Circuit.Losses()[0] / 1000.0
        total_power_kw = dss.Circuit.TotalPower()[0] * -1
        pct_losses = 100.0 * losses_kw / total_power_kw if total_power_kw != 0 else 0.0
        if total_power_kw < 0:
            pct_losses = -pct_losses
        results.append(
            TimeseriesResult(
                step=step,
                hour=step + 0.5,
                converged=converged,
                min_pu_voltage=min_v,
                max_pu_voltage=max_v,
                total_power_kw=total_power_kw,
                losses_kw=losses_kw,
                pct_losses=pct_losses,
                n_overvoltages=counts["overvoltage"],
                n_undervoltages=counts["undervoltage"],
                n_xfmr_overloads=counts["xfmr_overload"],
                n_line_overloads=counts["line_overload"],
                reverse_flow=bool(counts["reverse_flow"]),
            )
        )
    return results


def _evaluate_qsts_step(
    dss: Any,
    *,
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
) -> dict[str, int]:
    """Evaluate every key in :data:`criteria.QSTS_CRITERIA` for one QSTS step.

    The per-step evaluation derives its criteria set from the single registry
    (``criteria.QSTS_CRITERIA``) rather than an inline four-check sequence, so
    it cannot drift into a fifth independent criteria implementation. Each
    underlying probe runs at most once per step regardless of how many keys
    consume it — ``check_voltage_violations`` serves both ``overvoltage`` and
    ``undervoltage`` (formerly called twice per step, v2.3.0). Returns
    ``{key: violation_count}`` for each QSTS criterion.
    """
    from dss_grid import checks, criteria

    counts: dict[str, int] = {}
    voltage_probe: tuple[dict[str, float], dict[str, float]] | None = None
    xfmr_probe: dict[str, dict[str, Any]] | None = None
    line_probe: dict[str, dict[str, Any]] | None = None
    for key in criteria.QSTS_CRITERIA:
        if key == "overvoltage":
            if voltage_probe is None:
                voltage_probe = checks.check_voltage_violations(dss, upper_pu, lower_pu)
            counts[key] = len(voltage_probe[1])
        elif key == "undervoltage":
            if voltage_probe is None:
                voltage_probe = checks.check_voltage_violations(dss, upper_pu, lower_pu)
            counts[key] = len(voltage_probe[0])
        elif key == "xfmr_overload":
            if xfmr_probe is None:
                xfmr_probe = checks.check_transformer_overloads(dss, transformer_max_pu)[0]
            counts[key] = len(xfmr_probe)
        elif key == "line_overload":
            if line_probe is None:
                line_probe = checks.check_line_overloads(dss, line_max_pu)[0]
            counts[key] = len(line_probe)
        elif key == "reverse_flow":
            counts[key] = 1 if checks.check_reverse_power_flow(dss) else 0
        else:  # pragma: no cover - QSTS_CRITERIA is a closed set
            raise AssertionError(f"unhandled QSTS criterion {key!r}")
    return counts


def _synthetic_load_shape(n_steps: int) -> list[float]:
    """Return a deterministic diurnal load multiplier shape."""
    base = [
        0.30,
        0.30,
        0.30,
        0.30,
        0.35,
        0.40,
        0.50,
        0.60,
        0.70,
        0.75,
        0.80,
        0.85,
        0.90,
        0.85,
        0.80,
        0.75,
        0.70,
        0.65,
        0.60,
        0.55,
        0.50,
        0.45,
        0.40,
        0.35,
    ]
    if n_steps == 24:
        return base
    return [base[int(i * 24 / n_steps) % 24] for i in range(n_steps)]


def _synthetic_pv_shape(n_steps: int) -> list[float]:
    """Return a deterministic diurnal PV irradiance shape."""
    base = [
        0.00,
        0.00,
        0.00,
        0.00,
        0.00,
        0.05,
        0.15,
        0.30,
        0.50,
        0.70,
        0.85,
        0.95,
        1.00,
        0.95,
        0.85,
        0.70,
        0.50,
        0.30,
        0.15,
        0.05,
        0.00,
        0.00,
        0.00,
        0.00,
    ]
    if n_steps == 24:
        return base
    return [base[int(i * 24 / n_steps) % 24] for i in range(n_steps)]


def synthetic_load_shape(n_steps: int) -> list[float]:
    """Public wrapper for the deterministic diurnal load multiplier shape."""
    return _synthetic_load_shape(n_steps)


def synthetic_pv_shape(n_steps: int) -> list[float]:
    """Public wrapper for the deterministic diurnal PV irradiance shape."""
    return _synthetic_pv_shape(n_steps)


def _define_loadshape(dss: Any, name: str, values: list[float]) -> None:
    mult = " ".join(f"{v:g}" for v in values)
    _command(dss, f"New LoadShape.{name} npts={len(values)} interval=1 mult=({mult})")


def _assign_load_daily(dss: Any, shape_name: str) -> None:
    dss.Circuit.SetActiveClass("Load")
    flag = dss.ActiveClass.First()
    while flag > 0:
        name = dss.CktElement.Name().split(".", 1)[-1]
        _command(dss, f"Edit Load.{name} daily={shape_name}")
        flag = dss.ActiveClass.Next()


def _assign_pv_daily(dss: Any, shape_name: str) -> None:
    from dss_grid.hosting_capacity import _existing_pv_names

    for name in _existing_pv_names(dss):
        _command(dss, f"Edit PVSystem.{name} daily={shape_name}")


def solve_pandapower(master_file: Path):
    """Convert the circuit, run pandapower NR power flow, return a cross-check.

    Thin alias for :func:`dss_grid.crosscheck.solve_pandapower` (returns a
    ``CrossCheckResult``).
    """
    from dss_grid.crosscheck import solve_pandapower as _impl

    return _impl(master_file)
