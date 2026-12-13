"""Penetration sweeps: system-wide (PV, load) and hourly.

Pure move from ``hosting_capacity.py`` (v3.4.0) — no behaviour change."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dss_grid import criteria
from dss_grid.criteria import Screen

from .aggregate import (
    hosting_capacity_of,
    hosting_capacity_of_by_scenario,
    hosting_capacity_sg,
    hosting_capacity_sg_by_scenario,
)
from .placement import (
    _existing_pv_names,
    _issue_inverter_control_commands,
    _load_buses,
    _restore_pv_irradiance,
    _synthesize_load,
)

__all__ = [
    "HCSample",
    "HourlyHCResult",
    "_load_hosting_capacity",
    "_load_sweep",
    "hosting_capacity_hourly",
    "load_hosting_capacity",
    "load_sweep",
    "sweep",
]


@dataclass
class HCSample:
    penetration_pct: float
    scenario: str
    n_overvoltages: int
    n_undervoltages: int
    n_xfmr_overloads: int
    n_line_overloads: int
    reverse_flow: bool
    min_pu_voltage: float
    max_pu_voltage: float
    converged: bool
    n_protection_violations: int = 0
    n_flicker_violations: int = 0
    n_losses_violations: int = 0
    losses_kw: float = 0.0
    pv_kw: float = 0.0

    @property
    def total_violations(self) -> int:
        """Sum of every criterion in the ICA-SG envelope (see :mod:`dss_grid.criteria`).

        A non-converged sample always counts at least one violation so it never
        appears clean to callers checking ``total_violations == 0``.
        """
        count = criteria.total_sg_violations(self)
        return count if self.converged else max(count, 1)


def sweep(
    master_file: Path,
    penetrations_pct: list[float],
    synthesize_pv_if_missing: bool = True,
    screen: Screen | None = None,
    scenarios: list | None = None,
    control_mode: str = "default",
    inverter_control: str = "none",
    cache: Any | None = None,
    deltaq_factor: float = 0.1,
    var_change_tolerance: float = 0.005,
    voltage_change_tolerance: float = 0.0005,
    max_control_iter: int = 500,
) -> list[HCSample]:
    """Run a PV penetration sweep and return one :class:`HCSample` per level per scenario.

    The engine is owned by a :class:`dss_grid.engine.DssSession` for the whole
    sweep (``opendssdirect`` is a process-global singleton — see
    :mod:`dss_grid.solver`), so exclusivity is enforced by the session rather
    than by a docstring. ``dss`` is accepted for backward compatibility and
    ignored: the session resolves the same process-global module itself.

    When ``scenarios`` is provided (list of dicts with ``name`` and ``load_mult``),
    the sweep runs each scenario for each penetration level. Otherwise only peak
    (load_mult=1.0) is used, preserving backward compatibility.

    ``control_mode`` may be ``"default"`` (controls active) or ``"off"``
    (``Set ControlMode=OFF``) for regulator/LTC/cap-bank comparison studies.

    ``interrupting_ratings`` (bus -> kA) enables the protection criterion; when
    ``None`` or empty, ``n_protection_violations`` is always 0 (criterion off).
    ``protection_margin_pct`` optionally also flags buses whose fault current
    has eroded coordination margin against a rising baseline (see
    :func:`dss_grid.protection.check_protection_impact`).

    ``inverter_control`` may be ``"none"`` (default), ``"volt-var"``, or
    ``"volt-watt"`` — issues IEEE 1547-2018 ``InvControl`` commands on every
    PVSystem immediately after PV placement (see
    :func:`_issue_inverter_control_commands`); any other value raises
    ``ValueError``. The four damping keyword parameters
    (``deltaq_factor``/``var_change_tolerance``/``voltage_change_tolerance``/
    ``max_control_iter``) forward to that command set for per-feeder overrides.

    ``losses_max_increase_pct`` (percent; default ``None`` disables the
    criterion) flags a sample's losses as a violation when they exceed the
    scenario's minimum-penetration baseline losses by more than this
    percentage.

    ``cache`` (a :class:`dss_grid.solve_cache.SolveCache`, optional) memoizes
    each level's full ``HCSample`` plus the faults baseline, keyed on the model
    input hashes and every criterion-affecting parameter — a repeated sweep
    over the same model with the same cache issues strictly fewer OpenDSS
    ``Solve`` commands.

    ``penetrations_pct`` is swept in ascending order regardless of the order
    it is supplied in, so the protection and losses baselines (captured at
    the lowest level) are never accidentally skipped by a descending or
    shuffled caller-supplied ladder. The returned samples are therefore
    always in ascending-penetration order within each scenario.
    """
    from dataclasses import asdict

    from dss_grid.engine import DssSession
    from dss_grid.evaluation import SweepBaseline, evaluate_sample
    from dss_grid.solver import _command

    if inverter_control not in ("none", "volt-var", "volt-watt"):
        raise ValueError(
            f"unknown inverter_control: {inverter_control!r} "
            "(expected 'volt-var' or 'volt-watt')"
        )

    master_file = Path(master_file)
    if screen is None:
        screen = Screen.defaults()
    if scenarios is None:
        scenarios = criteria.default_scenarios()
    penetrations_pct = sorted(penetrations_pct)
    samples: list[HCSample] = []

    input_hashes: list[str] = []
    if cache is not None:
        from dss_grid.results import collect_input_files, sha256_file

        input_hashes = [sha256_file(f) for f in collect_input_files(master_file)]

    with DssSession() as session:
        dss = session.raw()
        for sc in scenarios:
            load_mult = float(sc.get("load_mult", 1.0))
            pv_mult = float(sc.get("pv_mult", 1.0))
            scenario_name = str(sc["name"])
            baseline = SweepBaseline()
            # One circuit parse per scenario (was: one per level). Each level
            # re-sizes the same in-place elements — trial PVSystems for
            # synthesized feeders, authored-size rescale for feeders with
            # existing PV — so no reload is needed between levels.
            session.load(master_file, control_mode=control_mode)
            dss = session.raw()
            pre_existing = _existing_pv_names(dss)
            authored_pmpp: dict[str, float] = {}
            authored_kva: dict[str, float] = {}
            authored_irradiance: dict[str, float] = {}
            for _pv in pre_existing:
                dss.PVsystems.Name(_pv)
                authored_pmpp[_pv] = float(dss.PVsystems.Pmpp())
                authored_kva[_pv] = float(dss.PVsystems.kVARated())
                authored_irradiance[_pv] = float(dss.PVsystems.Irradiance())
            synth_loads = _load_buses(dss) if not pre_existing and synthesize_pv_if_missing else []
            synth_sites = [
                (name, bus1, float(kv), phases) for name, bus1, kv, phases, _ in synth_loads
            ]
            # Issue InvControl only once target PVSystems exist: creating it
            # before synthesized trial PVSystems leaves its per-DER state
            # uninitialised until Solve discovers them dynamically. When PV
            # already exists (or no positive synthesized level will run), issue
            # immediately after load.
            inv_issued = False
            has_positive_pv = any(p / 100.0 * pv_mult > 0 for p in penetrations_pct)
            if inverter_control != "none" and (
                pre_existing or not synth_loads or not has_positive_pv
            ):
                _issue_inverter_control_commands(
                    dss,
                    inverter_control,
                    deltaq_factor=deltaq_factor,
                    var_change_tolerance=var_change_tolerance,
                    voltage_change_tolerance=voltage_change_tolerance,
                    max_control_iter=max_control_iter,
                )
                inv_issued = True
            with session.trials(sites=synth_sites) as mtrial:
                for p in penetrations_pct:
                    factor = p / 100.0 * pv_mult
                    params = {
                        "scenario": scenario_name,
                        "load_mult": load_mult,
                        "pv_mult": pv_mult,
                        "penetration_pct": p,
                        **screen.as_cache_params(),
                        "control_mode": control_mode,
                        "inverter_control": inverter_control,
                        "synthesize_pv_if_missing": synthesize_pv_if_missing,
                    }
                    cache_key = cache.key(input_hashes, params) if cache is not None else None
                    cached = cache.get(cache_key) if cache is not None and cache_key else None
                    if cached is not None:
                        sample = HCSample(**cached["sample"])
                        baseline.losses_kw = cached["sample"]["losses_kw"]
                        baseline.faults = cached["faults"]
                        samples.append(sample)
                        continue
                    if pre_existing:
                        # Same arithmetic as _scale_existing_pv, but anchored
                        # to the authored sizes (not the current ones) so
                        # repeated levels do not compound the factor.
                        for _pv in pre_existing:
                            new_pmpp = authored_pmpp[_pv] * factor
                            new_kva = authored_kva[_pv] * factor
                            if factor <= 0:
                                new_kva = authored_kva[_pv]
                            _command(
                                dss, f"Edit PVSystem.{_pv} Pmpp={new_pmpp} kVA={new_kva}"
                            )
                    else:
                        for _name, _bus1, _kv, _ph, _kva in synth_loads:
                            mtrial.set_kva(_name, factor * _kva)
                        if inverter_control != "none" and not inv_issued and factor > 0:
                            _issue_inverter_control_commands(
                                dss,
                                inverter_control,
                                deltaq_factor=deltaq_factor,
                                var_change_tolerance=var_change_tolerance,
                                voltage_change_tolerance=voltage_change_tolerance,
                                max_control_iter=max_control_iter,
                            )
                            inv_issued = True
                    session.solve(load_mult=load_mult)
                    sample = evaluate_sample(
                        session,
                        screen=screen,
                        penetration_pct=p,
                        scenario=scenario_name,
                        baseline=baseline,
                    )
                    # evaluate_sample's flicker block zeroes every PVSystem's
                    # irradiance and leaves it there (the per-level reload used
                    # to restore it); put the authored values back so the next
                    # level solves the same circuit the reload would have built.
                    _restore_pv_irradiance(dss, authored_irradiance)
                    if cache is not None and cache_key:
                        cache.put(cache_key, {"sample": asdict(sample), "faults": baseline.faults})
                    samples.append(sample)
    return samples


@dataclass
class HourlyHCResult:
    samples: list[HCSample]
    n_steps: int
    by_hour_sg: dict[str, float]
    by_hour_of: dict[str, float]
    hc_sg_pct: float
    hc_of_pct: float
    binding_hour: str
    scenarios: list[dict[str, Any]]


def hosting_capacity_hourly(
    master_file: Path,
    penetrations_pct: list[float] | None = None,
    *,
    n_steps: int = 24,
    load_shape: Sequence[float] | None = None,
    pv_shape: Sequence[float] | None = None,
    screen: Screen | None = None,
    cache: Any | None = None,
) -> HourlyHCResult:
    from dss_grid.profiles import hourly_scenarios

    if penetrations_pct is None:
        penetrations_pct = criteria.default_penetrations_pct()
    scenarios = hourly_scenarios(n_steps=n_steps, load_shape=load_shape, pv_shape=pv_shape)
    samples = sweep(
        master_file,
        penetrations_pct,
        scenarios=scenarios,
        screen=screen,
        cache=cache,
    )
    by_sg = hosting_capacity_sg_by_scenario(samples)
    by_of = hosting_capacity_of_by_scenario(samples)
    overall_sg = hosting_capacity_sg(samples)
    overall_of = hosting_capacity_of(samples)
    # binding hour: lowest HC, ties by lowest index
    binding = min(by_sg, key=lambda k: (by_sg[k], k)) if by_sg else "n/a"
    return HourlyHCResult(
        samples=samples,
        n_steps=n_steps,
        by_hour_sg=by_sg,
        by_hour_of=by_of,
        hc_sg_pct=overall_sg,
        hc_of_pct=overall_of,
        binding_hour=binding,
        scenarios=scenarios,
    )


def load_sweep(
    master_file: Path,
    load_factors: list[float],
    screen: Screen | None = None,
) -> list[HCSample]:
    """Run a load (EV) hosting-capacity sweep and return one :class:`HCSample` per level.

    Sweeps load multipliers (e.g. ``[0.0, 0.1, 0.2, ...]``) added on top of
    existing load at every load bus. Binding criteria are undervoltage and
    thermal overload. Uses peak scenario only.

    The engine lock is re-entrant, so opening a session here is free even
    when the caller already holds one (v3.1.0: this replaced a ``dss=None``
    parameter that made session ownership a per-function decision).
    """
    from dss_grid.engine import DssSession

    with DssSession() as session:
        return _load_sweep(session.raw(), master_file, load_factors, screen)


def _load_sweep(
    dss: Any,
    master_file: Path,
    load_factors: list[float],
    screen: Screen | None = None,
) -> list[HCSample]:
    from dss_grid import checks
    from dss_grid.solver import _command, bus_pu_voltages

    master_file = Path(master_file)
    if screen is None:
        screen = Screen.defaults()
    samples: list[HCSample] = []
    scenarios = [{"name": "peak", "load_mult": 1.0}]

    for sc in scenarios:
        for lf in load_factors:
            _command(dss, "Clear")
            _command(dss, f'Redirect "{master_file}"')
            # Always set LoadMult (survives Clear/Redirect; see
            # _evaluate_base_case_full).
            _command(dss, f"Set LoadMult={sc.get('load_mult', 1.0)}")
            if lf > 0:
                _synthesize_load(dss, lf)
            _command(dss, "Solve")

            converged = bool(dss.Solution.Converged())
            under, over = checks.check_voltage_violations(
                dss, screen.upper_pu, screen.lower_pu
            )
            xfmr, _ = checks.check_transformer_overloads(dss, screen.transformer_max_pu)
            line, _ = checks.check_line_overloads(dss, screen.line_max_pu)
            bus_v, _, _ = bus_pu_voltages(dss)
            min_v = bus_v[0][0] if bus_v else 0.0
            max_v = bus_v[-1][0] if bus_v else 0.0
            losses_kw = dss.Circuit.Losses()[0] / 1000.0
            samples.append(
                HCSample(
                    penetration_pct=lf * 100,
                    scenario=str(sc["name"]),
                    n_overvoltages=len(over),
                    n_undervoltages=len(under),
                    n_xfmr_overloads=len(xfmr),
                    n_line_overloads=len(line),
                    reverse_flow=False,
                    min_pu_voltage=min_v,
                    max_pu_voltage=max_v,
                    converged=converged,
                    losses_kw=losses_kw,
                )
            )
    return samples


def load_hosting_capacity(
    master_file: Path,
    hi_factor: float = 1.0,
    tol: float = 0.01,
) -> float:
    """Return the maximum load multiplier with no violations (load HC).

    Uses binary search on the load factor (0 to ``hi_factor``).
    Buses are identified as load buses.

    The engine lock is re-entrant, so opening a session here is free even
    when the caller already holds one (v3.1.0: this replaced a ``dss=None``
    parameter that made session ownership a per-function decision).
    """
    from dss_grid.engine import DssSession

    with DssSession() as session:
        return _load_hosting_capacity(session.raw(), master_file, hi_factor, tol)


def _load_hosting_capacity(
    dss: Any,
    master_file: Path,
    hi_factor: float,
    tol: float,
) -> float:
    def _ok(lf: float) -> bool:
        return all(
            s.total_violations == 0 and s.converged
            for s in _load_sweep(dss, master_file, [lf], None)
        )

    if _ok(hi_factor):
        return hi_factor
    if not _ok(0.0):
        return 0.0

    lo, hi = 0.0, hi_factor
    while hi - lo > tol:
        mid = (lo + hi) / 2.0
        if _ok(mid):
            lo = mid
        else:
            hi = mid
    return lo
