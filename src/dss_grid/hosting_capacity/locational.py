"""Per-bus hosting capacity: base case, exact search, locational map.

Pure move from ``hosting_capacity.py`` — no behaviour change."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dss_grid import criteria
from dss_grid.criteria import Screen

from .placement import _existing_pv_names, candidate_buses

__all__ = [
    "LocationalHCResult",
    "LocationalJob",
    "_coarse_scan",
    "_evaluate_base_case",
    "_evaluate_base_case_full",
    "_evaluate_bus_pv",
    "_evaluate_bus_pv_cached",
    "_evaluate_bus_pv_detail",
    "_exact_hosting_capacity",
    "_locational_hc_one",
    "exact_hosting_capacity",
    "locational_hosting_capacity",
]


def _evaluate_base_case_full(
    dss: Any,
    master_file: Path,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
) -> tuple[str, list[dict[str, float]]]:
    """Evaluate the no-PV base case once; return ``(verdict, per_scenario_der_on_v)``.

    ``verdict`` is the first criterion violated (one of ``"no_convergence"``,
    ``"overvoltage"``, ``"undervoltage"``, ``"xfmr_overload"``,
    ``"line_overload"``, ``"reverse_flow"``, or ``"none"``), evaluated
    scenario by scenario, stopping at the first violation — exactly
    mirroring the per-call short-circuit ``_evaluate_bus_pv_detail`` used to
    perform inline before this function existed.

    ``per_scenario_der_on_v`` is the bus-voltage snapshot each evaluated
    scenario's base-case solve produced (one dict per entry in ``scenarios``,
    in order; fewer entries when a violation stopped evaluation early). This
    is the same "DER on" snapshot :func:`_evaluate_bus_pv_detail`'s flicker
    check compares against — callers that already know the base case is
    violation-free must pass these snapshots back into
    :func:`_evaluate_bus_pv_detail` (via ``base_der_on_v``) rather than
    discard them, or the flicker check would silently start comparing
    against a fallback of 1.0 p.u. for every bus instead of the feeder's
    actual pre-PV operating voltage.
    """
    from dss_grid import checks
    from dss_grid.solver import _command, bus_pu_voltages

    if scenarios is None:
        scenarios = [{"name": "peak", "load_mult": 1.0}]
    if screen is None:
        screen = Screen.defaults()

    # One circuit parse per call (was: one per scenario). The load multiplier
    # is only a ``Set`` option, so each scenario re-solves the same loaded
    # circuit at its own multiplier — and ``LoadMult`` is set unconditionally
    # because the option survives across solves (v2.2.0 fix — see
    # DssSession.solve).
    _command(dss, "Clear")
    _command(dss, f'Redirect "{master_file}"')
    der_on_by_scenario: list[dict[str, float]] = []
    for sc in scenarios:
        _command(dss, f"Set LoadMult={sc.get('load_mult', 1.0)}")
        _command(dss, "Solve")
        under, over = checks.check_voltage_violations(dss, screen.upper_pu, screen.lower_pu)
        xfmr, _ = checks.check_transformer_overloads(dss, screen.transformer_max_pu)
        line, _ = checks.check_line_overloads(dss, screen.line_max_pu)
        rev_flow = checks.check_reverse_power_flow(dss)
        bus_v, _, _ = bus_pu_voltages(dss)
        der_on_by_scenario.append({name: v for v, name in bus_v})

        if not bool(dss.Solution.Converged()):
            return "no_convergence", der_on_by_scenario
        if over:
            return "overvoltage", der_on_by_scenario
        if under:
            return "undervoltage", der_on_by_scenario
        if xfmr:
            return "xfmr_overload", der_on_by_scenario
        if line:
            return "line_overload", der_on_by_scenario
        if rev_flow:
            return "reverse_flow", der_on_by_scenario
    return "none", der_on_by_scenario


def _evaluate_base_case(
    dss: Any,
    master_file: Path,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
) -> str:
    """Return the first criterion violated by the feeder with no PV placed.

    Thin wrapper over :func:`_evaluate_base_case_full` for callers that only
    need the verdict (e.g. tests). Callers that go on to evaluate candidate
    PV placements at this same base case should call
    :func:`_evaluate_base_case_full` directly and thread both return values
    through, so the flicker check's voltage baseline is preserved exactly.
    """
    verdict, _ = _evaluate_base_case_full(dss, master_file, scenarios, screen)
    return verdict


def _evaluate_bus_pv_detail(
    dss: Any,
    master_file: Path,
    bus: str,
    kva: float,
    kv: float,
    phases: int,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
    *,
    base_verdict: str | None = None,
    base_der_on_v: list[dict[str, float]] | None = None,
) -> str:
    """Return the first criterion that violates when placing ``kva`` PV at ``bus``.

    Returns ``"none"`` if no scenario violates any criterion.

    ``base_verdict``/``base_der_on_v`` let a caller that has already
    evaluated the (bus/kva-independent) no-PV base case for this
    ``(feeder, scenario set)`` — via :func:`_evaluate_base_case_full` — pass
    the result in, so this call skips repeating that solve:

    - ``base_verdict=None`` (the default): behaves exactly as before this
      parameter existed — evaluates the base case fresh, per scenario, here.
    - ``base_verdict`` supplied and not ``"none"``: the base case is already
      known infeasible; returns ``"baseline_infeasible"`` immediately
      without solving anything.
    - ``base_verdict="none"`` with ``base_der_on_v`` supplied: skips the
      base-case solve and reuses the cached per-scenario voltage snapshot
      for the flicker comparison below.

    The circuit is loaded at most once per scenario per call (S4 protocol,
    v2.3.0): the trial PVSystem is placed via :meth:`DssSession.trial`'s
    in-place handle — created once, then re-enabled/re-sized/disabled by
    ``Edit`` — instead of a per-trial ``Clear`` + ``Redirect`` re-parse
    (measured 8.1x slower per trial on a 944-bus SMART-DS feeder). The
    flicker DER-off comparison disables the trial element and re-solves; no
    reload, and no ``irradiance=0`` edit to undo. Early-return order is
    preserved exactly: base case ``no_convergence, overvoltage,
    undervoltage, xfmr_overload, line_overload, reverse_flow``; PV case
    ``no_convergence, overvoltage, undervoltage, xfmr_overload,
    line_overload, flicker``.
    """
    from dss_grid import checks
    from dss_grid.engine import DssSession
    from dss_grid.solver import _command, bus_pu_voltages

    if scenarios is None:
        scenarios = [{"name": "peak", "load_mult": 1.0}]
    if screen is None:
        screen = Screen.defaults()

    if base_verdict is not None and base_verdict != "none":
        return "baseline_infeasible"

    with DssSession() as session:
        dss = session.raw()
        with session.trial(bus=bus, kv=kv, phases=phases) as trial:
            for idx, sc in enumerate(scenarios):
                load_mult = sc.get("load_mult", 1.0)
                use_cached = (
                    base_verdict == "none"
                    and base_der_on_v is not None
                    and idx < len(base_der_on_v)
                )
                if use_cached:
                    der_on_v = base_der_on_v[idx]  # type: ignore[index]
                else:
                    # Load the circuit once per scenario (the only Redirect).
                    session.load(master_file)
                    session.solve(load_mult=load_mult)
                    under, over = checks.check_voltage_violations(
                        dss, screen.upper_pu, screen.lower_pu
                    )
                    xfmr, _ = checks.check_transformer_overloads(
                        dss, screen.transformer_max_pu
                    )
                    line, _ = checks.check_line_overloads(dss, screen.line_max_pu)
                    rev_flow = checks.check_reverse_power_flow(dss)
                    bus_v, _, _ = bus_pu_voltages(dss)
                    der_on_v = {name: v for v, name in bus_v}

                    if not bool(dss.Solution.Converged()):
                        return "no_convergence"
                    if over:
                        return "overvoltage"
                    if under:
                        return "undervoltage"
                    if xfmr:
                        return "xfmr_overload"
                    if line:
                        return "line_overload"
                    if rev_flow:
                        return "reverse_flow"

                # PV-on solve: place/resize the trial element in place.
                trial.set_kva(kva)
                if not trial.solve(load_mult=load_mult):
                    return "no_convergence"
                under2, over2 = checks.check_voltage_violations(
                    dss, screen.upper_pu, screen.lower_pu
                )
                xfmr2, _ = checks.check_transformer_overloads(
                    dss, screen.transformer_max_pu
                )
                line2, _ = checks.check_line_overloads(dss, screen.line_max_pu)
                if over2:
                    return "overvoltage"
                if under2:
                    return "undervoltage"
                if xfmr2:
                    return "xfmr_overload"
                if line2:
                    return "line_overload"

                # Flicker DER-off re-solve: disable the trial element (no
                # reload) and zero any pre-existing PVSystems' irradiance,
                # restoring it afterwards — the circuit is NOT reloaded between
                # trials any more, so every transient edit must be undone.
                pre_pv = [n for n in _existing_pv_names(dss) if n != trial.name]
                saved_irradiance: dict[str, float] = {}
                for n in pre_pv:
                    dss.PVsystems.Name(n)
                    saved_irradiance[n] = float(dss.PVsystems.Irradiance())
                    _command(dss, f"Edit PVSystem.{n} irradiance=0")
                trial.disable()
                if not trial.solve(load_mult=load_mult):
                    return "no_convergence"
                der_off_bus_v, _, _ = bus_pu_voltages(dss)
                der_off_v: dict[str, float] = {name: v for v, name in der_off_bus_v}
                for n, irr in saved_irradiance.items():
                    _command(dss, f"Edit PVSystem.{n} irradiance={irr}")
                flicker = checks.check_voltage_fluctuation(
                    der_on_v, der_off_v, max_step=screen.voltage_step_pct
                )
                if flicker:
                    return "flicker"

    return "none"


def _evaluate_bus_pv(
    dss: Any,
    master_file: Path,
    bus: str,
    kva: float,
    kv: float,
    phases: int,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
    *,
    base_verdict: str | None = None,
    base_der_on_v: list[dict[str, float]] | None = None,
) -> bool:
    """Return True if placing ``kva`` PV at ``bus`` causes no violations across all scenarios."""
    return (
        _evaluate_bus_pv_detail(
            dss,
            master_file,
            bus,
            kva,
            kv,
            phases,
            scenarios,
            screen,
            base_verdict=base_verdict,
            base_der_on_v=base_der_on_v,
        )
        == "none"
    )


def _evaluate_bus_pv_cached(
    dss: Any,
    master_file: Path,
    bus: str,
    kva: float,
    kv: float,
    phases: int,
    *,
    cache: Any | None,
    input_hashes: list[str] | None,
    scenarios: list[dict[str, Any]] | None,
    screen: Screen | None,
    base_verdict: str | None,
    base_der_on_v: list[dict[str, float]] | None,
) -> bool:
    """Memoize :func:`_evaluate_bus_pv`'s verdict in a :class:`SolveCache`.

    The locational path evaluates many ``(bus, kva)`` combinations; content-
    addressing the verdict lets a second run (or a second call sharing the
    cache) skip re-solving identical combinations. The key covers the model
    input hashes, the bus, the placed PV size, and every criterion-affecting
    bound — the same granularity ``stochastic_hosting_capacity`` uses.
    """
    if screen is None:
        screen = Screen.defaults()
    key = None
    if cache is not None and input_hashes:
        key = cache.key(
            input_hashes,
            {
                "bus": bus,
                "kv": kv,
                "phases": phases,
                "kva": kva,
                # Spelled out rather than ``screen.as_cache_params()``: the
                # locational path evaluates LOCATIONAL_CRITERIA only, so the
                # protection/losses thresholds are not key material here, and
                # keeping the block byte-identical keeps existing caches valid.
                "upper_pu": screen.upper_pu,
                "lower_pu": screen.lower_pu,
                "transformer_max_pu": screen.transformer_max_pu,
                "line_max_pu": screen.line_max_pu,
                "voltage_step_pct": screen.voltage_step_pct,
                "base_verdict": base_verdict,
            },
        )
        got = cache.get(key)
        if got is not None:
            return bool(got["ok"])
    ok = _evaluate_bus_pv(
        dss,
        master_file,
        bus,
        kva,
        kv,
        phases,
        scenarios=scenarios,
        screen=screen,
        base_verdict=base_verdict,
        base_der_on_v=base_der_on_v,
    )
    if cache is not None and input_hashes and key is not None:
        cache.put(key, {"ok": ok})
    return ok


def _coarse_scan(
    master_file: Path,
    bus: str,
    kv: float,
    phases: int,
    hi: float,
    scenarios: list[dict[str, Any]] | None = None,
    n_steps: int = 5,
    *,
    dss: Any | None = None,
    base_verdict: str | None = None,
    base_der_on_v: list[dict[str, float]] | None = None,
    cache: Any | None = None,
    input_hashes: list[str] | None = None,
    screen: Screen | None = None,
) -> list[bool]:
    """Run a coarse linear scan from 0 to hi to detect non-monotonic violation onset."""
    from dss_grid.engine import DssSession

    if screen is None:
        screen = Screen.defaults()
    if dss is None:
        # No live handle: open a session and reuse the in-place path below so
        # there is exactly one evaluation body.
        with DssSession() as session:
            return _coarse_scan(
                master_file,
                bus,
                kv,
                phases,
                hi,
                scenarios,
                n_steps,
                dss=session.raw(),
                base_verdict=base_verdict,
                base_der_on_v=base_der_on_v,
                cache=cache,
                input_hashes=input_hashes,
                screen=screen,
            )
    results: list[bool] = []
    for i in range(n_steps + 1):
        kva = hi * i / n_steps
        results.append(
            _evaluate_bus_pv_cached(
                dss,
                master_file,
                bus,
                kva,
                kv,
                phases,
                cache=cache,
                input_hashes=input_hashes,
                scenarios=scenarios,
                screen=screen,
                base_verdict=base_verdict,
                base_der_on_v=base_der_on_v,
            )
        )
    return results


def exact_hosting_capacity(
    master_file: Path,
    bus: str,
    kv: float,
    phases: int,
    *,
    lo: float = 0.0,
    hi: float = 10000.0,
    tol_kva: float = 1.0,
    scenarios: list[dict[str, Any]] | None = None,
    base_verdict: str | None = None,
    base_der_on_v: list[dict[str, float]] | None = None,
    cache: Any | None = None,
    screen: Screen | None = None,
) -> float:
    """Return the maximum DER kVA at ``bus`` with zero violations via binary search.

    Uses bisection on DER size, assuming monotonic violation onset. A coarse
    pre-scan guards against non-monotonic cases — if violations appear then
    clear then reappear, falls back to a fine linear scan and records a caveat.

    The no-PV base case (which depends on neither ``bus`` nor the swept
    ``kva`` — see :func:`_evaluate_base_case_full`) is evaluated once here,
    not on every one of the ~20 internal coarse-scan/bisection evaluations
    this function performs. Pass ``base_verdict``/``base_der_on_v`` when the
    caller already evaluated it (e.g. :func:`_locational_hc_one`, which
    shares one base-case evaluation across the entire per-bus search);
    otherwise it is computed once, here. When the base case is infeasible,
    returns ``lo`` immediately without running the coarse scan or bisection.

    ``scenarios`` (list of ``{"name", "load_mult"}`` dicts) defaults to peak
    only; pass the sweep's scenario set for parity with ``dss-grid hca``.
    ``upper_pu``/``lower_pu``/``transformer_max_pu``/``line_max_pu``/
    ``voltage_step_pct`` parameterise the criteria bounds that were previously
    hardcoded at ANSI Range A inside this search — every bound reaches
    :func:`_evaluate_bus_pv_cached` (v2.2.0).

    ``cache`` (a :class:`dss_grid.solve_cache.SolveCache`, optional) memoizes
    each per-``(bus, kva)`` violation verdict (see
    :func:`_evaluate_bus_pv_cached`) so a repeated search issues fewer solves.

    ``opendssdirect`` is a process-global singleton (see
    :mod:`dss_grid.solver`'s module docstring): ``dss`` and every internal
    session return the *same* module object, not independent engines.
    Isolation across buses in :func:`locational_hosting_capacity`
    comes solely from its ``ProcessPoolExecutor``, one process per worker.
    """
    input_hashes: list[str] | None = None
    if cache is not None:
        from dss_grid.results import collect_input_files, sha256_file

        input_hashes = [sha256_file(f) for f in collect_input_files(master_file)]

    bounds = {
        "screen": screen,
    }

    def _run(target_dss: Any) -> float:
        return _exact_hosting_capacity(
            target_dss,
            master_file,
            bus,
            kv,
            phases,
            lo=lo,
            hi=hi,
            tol_kva=tol_kva,
            scenarios=scenarios,
            base_verdict=base_verdict,
            base_der_on_v=base_der_on_v,
            cache=cache,
            input_hashes=input_hashes,
            **bounds,
        )

    from dss_grid.engine import DssSession

    with DssSession() as session:
        return _run(session.raw())


def _exact_hosting_capacity(
    dss: Any,
    master_file: Path,
    bus: str,
    kv: float,
    phases: int,
    *,
    lo: float,
    hi: float,
    tol_kva: float,
    scenarios: list[dict[str, Any]] | None,
    base_verdict: str | None,
    base_der_on_v: list[dict[str, float]] | None,
    cache: Any | None = None,
    input_hashes: list[str] | None = None,
    screen: Screen | None = None,
) -> float:
    if base_verdict is None:
        base_verdict, base_der_on_v = _evaluate_base_case_full(dss, master_file, scenarios)
    if base_verdict != "none":
        return lo
    coarse = _coarse_scan(
        master_file,
        bus,
        kv,
        phases,
        hi,
        scenarios=scenarios,
        base_verdict=base_verdict,
        base_der_on_v=base_der_on_v,
        cache=cache,
        input_hashes=input_hashes,
        screen=screen,
        dss=dss,
    )

    transitions = sum(1 for i in range(1, len(coarse)) if coarse[i] != coarse[i - 1])
    if transitions == 0:
        return hi if all(coarse) else lo
    if transitions > 1:
        # Non-monotonic onset (violation, then clean, then violation again).
        # Bounded search instead of the former 200-step linear scan: find the
        # HIGHEST coarse-grid index whose prefix is all-clean (the conservative
        # boundary), then bisect between that index and the next, capped at
        # ceil(log2(hi / tol_kva)) evaluations.
        last_clean_idx = 0
        for i, ok in enumerate(coarse):
            if ok:
                last_clean_idx = i
            else:
                break
        step = hi / 5.0
        left = lo + last_clean_idx * step
        right = min(hi, left + step)
        if last_clean_idx == len(coarse) - 1:
            # Every coarse point clean but a transition was counted (cannot
            # happen with a closed prefix scan) — fall back to the full range.
            left, right = lo, hi
        max_evals = max(1, math.ceil(math.log2(max(hi / tol_kva, 2.0))))
        evals = 0
        while right - left > tol_kva and evals < max_evals:
            mid = (left + right) / 2.0
            evals += 1
            ok = _evaluate_bus_pv_cached(
                dss,
                master_file,
                bus,
                mid,
                kv,
                phases,
                cache=cache,
                input_hashes=input_hashes,
                scenarios=scenarios,
                screen=screen,
                base_verdict=base_verdict,
                base_der_on_v=base_der_on_v,
            )
            if ok:
                left = mid
            else:
                right = mid
        return left

    left, right = lo, hi
    while right - left > tol_kva:
        mid = (left + right) / 2.0
        ok = _evaluate_bus_pv_cached(
            dss,
            master_file,
            bus,
            mid,
            kv,
            phases,
            cache=cache,
            input_hashes=input_hashes,
            scenarios=scenarios,
            screen=screen,
            base_verdict=base_verdict,
            base_der_on_v=base_der_on_v,
        )
        if ok:
            left = mid
        else:
            right = mid
    return left


@dataclass
class LocationalHCResult:
    bus: str
    hc_kva: float
    kv: float
    phases: int
    distance_km: float
    binding_criterion: str
    feeder: str = ""


@dataclass(frozen=True)
class LocationalJob:
    """One bus's locational hosting-capacity search parameters.

    Frozen and composed only of picklable primitives (``str``/``float``/``int``
    tuples — no ``Path``, no session, no open cache handle) so it crosses the
    :class:`concurrent.futures.ProcessPoolExecutor` boundary cleanly under the
    Windows ``spawn`` start method. Scenarios are carried as ``(name,
    load_mult)`` pairs to keep the dataclass hashable.
    """

    master_file: str
    bus: str
    kv: float
    phases: int
    hi: float
    tol_kva: float
    feeder: str
    cache_dir: str | None
    scenarios: tuple[tuple[str, float], ...] = (("peak", 1.0), ("min_load", 0.3))
    screen: Screen = field(default_factory=Screen.defaults)


def _locational_hc_one(job: LocationalJob) -> LocationalHCResult:
    """Worker for :func:`locational_hosting_capacity` (pickle-able for spawn).

    Evaluates the no-PV base case exactly once per bus (it does not depend
    on ``bus``/``kva``, but this worker itself runs once per bus in its own
    process) and threads the result into :func:`exact_hosting_capacity` so
    the whole ~20-evaluation search for this bus shares one base-case solve
    instead of repeating it on every step. When the base case is already
    infeasible, reports ``"baseline_infeasible"`` directly rather than the
    base case's own violation name — the earlier behavior (falling through
    to whatever criterion the base case itself violated) misleadingly read
    as "PV causes undervoltage here" on a feeder that was already
    undervoltage with no PV present at all.

    The criteria bounds, scenario set, and cache directory all travel inside
    the job so every worker evaluates against the caller's configuration
    (v2.2.0 parity with the sweep path).
    """
    master_file = Path(job.master_file)
    scenarios = [{"name": name, "load_mult": mult} for name, mult in job.scenarios]
    from dss_grid.engine import DssSession
    from dss_grid.solve_cache import SolveCache

    cache = SolveCache(Path(job.cache_dir)) if job.cache_dir else None

    # Construct the session inside the worker process (Windows spawn): do not
    # pass a DssSession across the process boundary (RISK-05-02).
    with DssSession() as session:
        dss = session.raw()
        base_verdict, base_der_on_v = _evaluate_base_case_full(
            dss, master_file, scenarios, job.screen
        )

        if base_verdict != "none":
            hc = 0.0
            binding = "baseline_infeasible"
        else:
            hc = exact_hosting_capacity(
                master_file,
                job.bus,
                job.kv,
                job.phases,
                hi=job.hi,
                tol_kva=job.tol_kva,
                scenarios=scenarios,
                base_verdict=base_verdict,
                base_der_on_v=base_der_on_v,
                cache=cache,
                screen=job.screen,
            )
            if hc >= job.hi:
                # No violation found anywhere up to the search ceiling.
                binding = "none"
            else:
                binding = _evaluate_bus_pv_detail(
                    dss,
                    master_file,
                    job.bus,
                    hc + job.tol_kva,
                    job.kv,
                    job.phases,
                    scenarios=scenarios,
                    screen=job.screen,
                    base_verdict=base_verdict,
                    base_der_on_v=base_der_on_v,
                )
        # The circuit is still loaded from the base-case evaluation above —
        # this job parses it exactly once. Distance is pure topology, so no
        # reload or re-solve is needed to query it.
        dss.Circuit.SetActiveBus(job.bus.split(".", 1)[0])
        dist = dss.Bus.Distance()
    return LocationalHCResult(
        bus=job.bus,
        hc_kva=hc,
        kv=job.kv,
        phases=job.phases,
        distance_km=dist,
        binding_criterion=binding,
        feeder=job.feeder,
    )


def locational_hosting_capacity(
    master_file: Path,
    buses: list[tuple[str, float, int]] | None = None,
    *,
    hi: float = 10000.0,
    tol_kva: float = 1.0,
    max_workers: int | None = None,
    feeder_label: str = "",
    cache: Any | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
) -> list[LocationalHCResult]:
    """Compute centralized HC at every candidate bus in parallel.

    Returns a list of :class:`LocationalHCResult` sorted by bus name.
    When ``buses`` is None, auto-discovers candidates via :func:`candidate_buses`.

    ``scenarios=None`` resolves to peak(1.0) + min_load(0.3) — the same
    operating-envelope set ``dss-grid hca`` sweeps (ASM-007 of the 2026-08-26
    plan), so per-bus numbers reflect the *binding* scenario. Pass a single
    peak-only list for the legacy peak-only behavior. The criteria bounds
    default to ANSI Range A and forward into every worker job (v2.2.0).

    ``cache`` (a :class:`dss_grid.solve_cache.SolveCache`, optional) is shared
    across the worker processes (each worker constructs its own handle on the
    same cache directory) so repeated runs skip re-solving identical
    ``(bus, kva)`` combinations.
    """
    from concurrent.futures import ProcessPoolExecutor, as_completed

    if buses is None:
        buses = candidate_buses(master_file)

    if scenarios is None:
        resolved_scenarios = criteria.default_scenarios()
    else:
        resolved_scenarios = scenarios

    scenario_pairs = tuple(
        (str(sc["name"]), float(sc.get("load_mult", 1.0))) for sc in resolved_scenarios
    )
    cache_dir = str(cache.cache_dir) if cache is not None and not cache.disabled else None
    jobs = [
        LocationalJob(
            master_file=str(master_file),
            bus=bus,
            kv=kv,
            phases=phases,
            hi=hi,
            tol_kva=tol_kva,
            feeder=feeder_label,
            cache_dir=cache_dir,
            scenarios=scenario_pairs,
            screen=screen or Screen.defaults(),
        )
        for bus, kv, phases in buses
    ]

    results: list[LocationalHCResult] = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_locational_hc_one, job): job for job in jobs}
        for future in as_completed(futures):
            results.append(future.result())
    return sorted(results, key=lambda r: r.bus)
