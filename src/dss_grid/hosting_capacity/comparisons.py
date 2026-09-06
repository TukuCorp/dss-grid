"""Comparative studies: Monte-Carlo stochastic HC, controls, smart-inverter,
and sensitivity sweeps.

Pure move from ``hosting_capacity.py`` (v3.4.0) — no behaviour change."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dss_grid import criteria
from dss_grid.criteria import STOCHASTIC_CRITERIA, Screen

from .aggregate import (
    _percentiles_10_50_90,
    binding_criterion,
    hosting_capacity_of,
    hosting_capacity_sg,
)
from .placement import _load_buses
from .sweep import HCSample, sweep

__all__ = [
    "StochasticHCResult",
    "_stochastic_trial_violation_free",
    "controls_comparison",
    "sensitivity_sweep",
    "smart_inverter_comparison",
    "stochastic_hosting_capacity",
]


@dataclass
class StochasticHCResult:
    """Monte-Carlo PV-siting HC distribution (see :func:`stochastic_hosting_capacity`)."""

    penetrations_pct: list[float]
    n_trials: int
    seed: int
    p10_pct: float
    p50_pct: float
    p90_pct: float
    trial_hc_pct: list[float]
    criteria_evaluated: list[str] = field(
        default_factory=lambda: list(STOCHASTIC_CRITERIA)
    )
    scenarios: list[dict[str, Any]] = field(default_factory=list)


def _stochastic_trial_violation_free(
    dss: Any,
    mtrial: Any,
    subset: list[tuple[str, str, str, int, float]],
    penetration_pct: float,
    total_kva: float,
    screen: Screen,
    *,
    scenario: str = "peak",
    load_mult: float = 1.0,
) -> bool:
    """Size the trial subset's reusable PVSystems, solve, and report cleanliness.

    The trial elements live on the caller's already-loaded circuit (owned by a
    :meth:`DssSession.trials` context in :func:`stochastic_hosting_capacity`):
    every call first disables all sites and then sizes exactly ``subset`` at
    ``penetration_pct% * total_kva`` split evenly, so no state leaks between
    trials, levels, or scenarios and the circuit is never re-parsed.

    PV is always synthesized fresh (any pre-existing PVSystem in the model is
    left at its authored size, unscaled) — the Monte-Carlo siting model is
    about *where* new PV lands, not about scaling existing DER.

    The verdict derives from :func:`dss_grid.criteria.total_sg_violations`
    over an :class:`HCSample` (the single criteria registry) plus the
    reverse-flow check, so the stochastic path can no longer drift into a
    fifth independent criteria implementation. Exactly the criteria in
    :data:`STOCHASTIC_CRITERIA` are evaluated; protection, flicker, and
    losses are excluded because each requires an extra solve or a
    per-scenario baseline that multiplies per-trial cost — see that constant's
    docstring. Any criterion not evaluated is left at its zero default, so
    ``total_sg_violations`` counts only the five evaluated ones.
    """
    from dss_grid import checks

    mtrial.disable_all()
    target_kva = (penetration_pct / 100.0) * total_kva
    per_bus_kva = target_kva / len(subset) if subset else 0.0
    if per_bus_kva > 0:
        for name, _bus1, _kv, _phases, _kva in subset:
            mtrial.set_kva(name, per_bus_kva)
    if not mtrial.solve(load_mult=load_mult):
        return False
    under, over = checks.check_voltage_violations(dss, screen.upper_pu, screen.lower_pu)
    xfmr, _ = checks.check_transformer_overloads(dss, screen.transformer_max_pu)
    line, _ = checks.check_line_overloads(dss, screen.line_max_pu)
    rev_flow = bool(checks.check_reverse_power_flow(dss))
    sample = HCSample(
        penetration_pct=penetration_pct,
        scenario=scenario,
        n_overvoltages=len(over),
        n_undervoltages=len(under),
        n_xfmr_overloads=len(xfmr),
        n_line_overloads=len(line),
        reverse_flow=rev_flow,
        min_pu_voltage=0.0,
        max_pu_voltage=0.0,
        converged=True,
    )
    return criteria.total_sg_violations(sample) == 0 and not sample.reverse_flow


def stochastic_hosting_capacity(
    master_file: Path,
    penetrations_pct: list[float],
    *,
    n_trials: int = 50,
    seed: int = 0,
    cache: Any | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
) -> StochasticHCResult:
    """Monte-Carlo PV-siting hosting-capacity distribution (P10/P50/P90).

    For each of ``n_trials`` trials: draw a subset size uniformly from
    ``1..len(load_buses)``, draw a uniform-random subset of that size from
    the feeder's load buses, and for every level on ``penetrations_pct``
    place synthesized PV totaling ``level% * total load kVA`` split evenly
    across the trial's bus subset, then solve and check voltage + thermal
    (transformer/line) violations only. A trial's HC is the largest
    violation-free level on the ladder (``0.0`` if none are violation-free).
    Uses ``random.Random(seed)`` — never the global RNG or numpy's default —
    so repeated calls with the same ``seed`` are byte-identical.

    ``cache`` (a :class:`dss_grid.solve_cache.SolveCache`, optional) skips
    re-solving an identical ``(model inputs, penetration level, bus subset,
    bounds)`` combination seen in an earlier trial or run.
    """
    import random as _random

    from dss_grid.engine import DssSession
    from dss_grid.solver import _command

    master_file = Path(master_file)
    ladder = sorted(penetrations_pct)
    if screen is None:
        screen = Screen.defaults()
    rng = _random.Random(seed)
    if scenarios is None:
        scenarios = criteria.default_scenarios()
    resolved_scenarios = [(str(sc["name"]), float(sc.get("load_mult", 1.0))) for sc in scenarios]
    input_hashes: list[str] = []
    if cache is not None:
        from dss_grid.results import collect_input_files, sha256_file

        input_hashes = [sha256_file(f) for f in collect_input_files(master_file)]

    with DssSession() as session:
        dss = session.raw()
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        loads = _load_buses(dss)
        total_kva = sum(kva for _, _, _, _, kva in loads)
        # One reusable trial PVSystem per load bus for the whole run (the
        # only circuit parse); each trial enables exactly its drawn subset.
        sites = [(name, bus1, float(kv), phases) for name, bus1, kv, phases, _ in loads]
        with session.trials(sites=sites) as mtrial:
            trial_hc_pct: list[float] = []
            for _ in range(n_trials):
                # Draw order is exactly as before this refactor (k, then
                # subset, before any solve) so the seed stream is unchanged.
                k = rng.randint(1, len(loads)) if loads else 0
                subset = rng.sample(loads, k) if k else []
                subset_names = sorted(name for name, *_ in subset)

                entries: list[tuple[str, float, bool, int]] = []
                for sc_name, load_mult in resolved_scenarios:
                    for p in ladder:
                        params = {
                            "penetration_pct": p,
                            "subset": subset_names,
                            "scenario": sc_name,
                            "load_mult": load_mult,
                            "upper_pu": screen.upper_pu,
                            "lower_pu": screen.lower_pu,
                            "transformer_max_pu": screen.transformer_max_pu,
                            "line_max_pu": screen.line_max_pu,
                        }
                        cache_key = cache.key(input_hashes, params) if cache is not None else None
                        cached = cache.get(cache_key) if cache is not None and cache_key else None
                        if cached is not None:
                            violation_free = bool(cached["violation_free"])
                        else:
                            violation_free = _stochastic_trial_violation_free(
                                dss,
                                mtrial,
                                subset,
                                p,
                                total_kva,
                                screen,
                                scenario=sc_name,
                                load_mult=load_mult,
                            )
                            if cache is not None and cache_key:
                                cache.put(cache_key, {"violation_free": violation_free})
                        # violation_free means converged and no STOCHASTIC_CRITERIA violations
                        entries.append((sc_name, p, violation_free, 0 if violation_free else 1))
                hc = criteria.hosting_capacity_overall(entries)
                trial_hc_pct.append(hc)

    p10, p50, p90 = _percentiles_10_50_90(trial_hc_pct)
    return StochasticHCResult(
        penetrations_pct=ladder,
        n_trials=n_trials,
        seed=seed,
        p10_pct=p10,
        p50_pct=p50,
        p90_pct=p90,
        trial_hc_pct=trial_hc_pct,
        scenarios=[{"name": n, "load_mult": lm} for n, lm in resolved_scenarios],
    )


def controls_comparison(
    master_file: Path,
    penetrations_pct: list[float] | None = None,
    *,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
    cache: Any | None = None,
) -> dict[str, Any]:
    """Compare hosting capacity with voltage controls active vs disabled.

    Returns a dict with ICA-SG/ICA-OF HC for the default (controls on) and
    ``ControlMode=OFF`` (controls disabled) cases, plus the detected control
    device presence.

    ``scenarios`` defaults to peak(1.0) + min_load(0.3);
    ``interrupting_ratings``/``protection_margin_pct``/
    ``losses_max_increase_pct`` forward into both sweeps so a study config's
    criterion thresholds reach the comparison (v2.2.0).

    The second (controls-off) sweep is **short-circuited** when the feeder has
    no voltage-control devices: the circuit is loaded once, ``controls_present``
    is consulted, and on a feeder with neither a regulator/LTC nor a capacitor
    control the ``without_controls`` metrics are set equal to the
    ``with_controls`` ones, both deltas to ``0.0``, and
    ``"controls_detected": False``. On every feeder except
    ``tests/fixtures/regulated/`` this halves the solve count.
    """
    from dss_grid.checks import controls_present
    from dss_grid.engine import DssSession

    if penetrations_pct is None:
        penetrations_pct = criteria.default_penetrations_pct()
    if scenarios is None:
        scenarios = criteria.default_scenarios()

    def _sweep(control_mode: str) -> list[HCSample]:
        return sweep(
            master_file,
            penetrations_pct or [],
            scenarios=scenarios,
            control_mode=control_mode,
            screen=screen,
            cache=cache,
        )

    with DssSession() as session:
        session.load(master_file)
        ctrl = controls_present(session.raw())

    detected = bool(ctrl.get("regulator", False)) or bool(ctrl.get("capacitor", False))

    with_controls = _sweep("default")
    hc_with_sg = hosting_capacity_sg(with_controls)
    hc_with_of = hosting_capacity_of(with_controls)

    if detected:
        without_controls = _sweep("off")
        hc_without_sg = hosting_capacity_sg(without_controls)
        hc_without_of = hosting_capacity_of(without_controls)
    else:
        hc_without_sg = hc_with_sg
        hc_without_of = hc_with_of

    return {
        "hc_with_controls_sg": hc_with_sg,
        "hc_without_controls_sg": hc_without_sg,
        "hc_with_controls_of": hc_with_of,
        "hc_without_controls_of": hc_without_of,
        "delta_sg": hc_with_sg - hc_without_sg,
        "delta_of": hc_with_of - hc_without_of,
        "regulator_present": ctrl.get("regulator", False),
        "capacitor_present": ctrl.get("capacitor", False),
        "controls_detected": detected,
    }


def smart_inverter_comparison(
    master_file: Path,
    penetrations_pct: list[float] | None = None,
    mode: str = "volt-var",
    *,
    scenarios: list[dict[str, Any]] | None = None,
    screen: Screen | None = None,
    cache: Any | None = None,
    deltaq_factor: float = 0.1,
    var_change_tolerance: float = 0.005,
    voltage_change_tolerance: float = 0.0005,
    max_control_iter: int = 500,
) -> dict[str, Any]:
    """Compare hosting capacity with plain PV vs IEEE 1547-2018 smart-inverter PV.

    Mirrors :func:`controls_comparison`: runs two sweeps over the same
    penetration ladder and scenarios — one with ``inverter_control="none"``
    (plain PV) and one with ``inverter_control=mode`` (``"volt-var"`` or
    ``"volt-watt"``) — and reports the ICA-SG/ICA-OF hosting-capacity delta.

    ``penetrations_pct=None`` resolves to
    ``[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]`` (DEC-004 of the
    2026-08-26 plan): the shipped 3-point ladders were too coarse to resolve
    the volt-var uplift once the damped controller converged. The four
    damping keyword parameters forward to the InvControl command set.
    """
    if penetrations_pct is None:
        # Deliberately wider ladder so volt-var uplift is resolvable (DEC-004 v2.1.0)
        penetrations_pct = [0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]
    if scenarios is None:
        scenarios = criteria.default_scenarios()
    plain = sweep(
        master_file,
        penetrations_pct,
        scenarios=scenarios,
        inverter_control="none",
        screen=screen,
        cache=cache,
    )
    smart = sweep(
        master_file,
        penetrations_pct,
        scenarios=scenarios,
        inverter_control=mode,
        screen=screen,
        cache=cache,
        deltaq_factor=deltaq_factor,
        var_change_tolerance=var_change_tolerance,
        voltage_change_tolerance=voltage_change_tolerance,
        max_control_iter=max_control_iter,
    )

    hc_plain_sg = hosting_capacity_sg(plain)
    hc_smart_sg = hosting_capacity_sg(smart)
    hc_plain_of = hosting_capacity_of(plain)
    hc_smart_of = hosting_capacity_of(smart)

    return {
        "hc_plain_sg": hc_plain_sg,
        "hc_smart_sg": hc_smart_sg,
        "hc_plain_of": hc_plain_of,
        "hc_smart_of": hc_smart_of,
        "delta_sg": hc_smart_sg - hc_plain_sg,
        "delta_of": hc_smart_of - hc_plain_of,
        "mode": mode,
    }


def sensitivity_sweep(
    master_file: Path,
    base_screen: Screen | None = None,
    penetrations_pct: list[float] | None = None,
    *,
    scenarios: list[dict[str, Any]] | None = None,
    cache: Any | None = None,
) -> list[dict[str, Any]]:
    """Run a coarse HC sweep while varying key thresholds/assumptions.

    Returns one row per parameter variation with the resulting ICA-SG and ICA-OF
    hosting capacities. Base case is run first so the delta is easy to compute.
    ``scenarios`` defaults to peak(1.0) + min_load(0.3).

    Each variation is a :class:`Screen` perturbed off ``base_screen`` by one
    threshold (v3.1.0). This used to be a dict of keyword arguments splatted
    into ``sweep``, which meant a typo in a threshold name silently swept the
    base case again; ``Screen.merged`` raises ``TypeError`` instead.
    """
    if base_screen is None:
        base_screen = Screen.defaults()
    if penetrations_pct is None:
        # Deliberately narrower ladder for speed (sensitivity is coarse)
        penetrations_pct = [0.0, 50.0, 100.0, 150.0, 200.0]

    if scenarios is None:
        scenarios = criteria.default_scenarios()

    variations: list[tuple[str, str, float]] = [
        ("base", "base", 0.0),
        ("lower_pu", "voltage lower bound", -0.01),
        ("lower_pu", "voltage lower bound", +0.01),
        ("upper_pu", "voltage upper bound", -0.01),
        ("upper_pu", "voltage upper bound", +0.01),
        ("voltage_step_pct", "flicker threshold", -0.01),
        ("voltage_step_pct", "flicker threshold", +0.01),
        ("transformer_max_pu", "transformer loading limit", -0.05),
        ("transformer_max_pu", "transformer loading limit", +0.05),
        ("line_max_pu", "line loading limit", -0.05),
        ("line_max_pu", "line loading limit", +0.05),
    ]

    results: list[dict[str, Any]] = []
    for param, label, delta in variations:
        if param == "base":
            screen = base_screen
            value: Any = "base"
        else:
            value = getattr(base_screen, param) + delta
            screen = base_screen.merged(**{param: value})
        samples = sweep(
            master_file,
            penetrations_pct,
            scenarios=scenarios,
            cache=cache,
            screen=screen,
        )
        results.append(
            {
                "parameter": param,
                "label": label,
                "delta": delta,
                "value": value,
                "hc_sg_peak": hosting_capacity_sg([s for s in samples if s.scenario == "peak"]),
                "hc_of_peak": hosting_capacity_of([s for s in samples if s.scenario == "peak"]),
                "hc_sg_min": hosting_capacity_sg([s for s in samples if s.scenario == "min_load"]),
                "hc_of_min": hosting_capacity_of([s for s in samples if s.scenario == "min_load"]),
                "binding_criterion": binding_criterion(samples),
            }
        )
    return results
