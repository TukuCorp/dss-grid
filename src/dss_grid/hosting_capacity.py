"""PV hosting-capacity sweep — NEW relative to the partner code.

For each penetration level the circuit is rebuilt from scratch, the PVSystem
injections are scaled (or synthesized at every load bus when the feeder has no
PV of its own), the snapshot is re-solved, and all four violation checks run.
The hosting capacity is the highest penetration at which every check passes.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dss_grid import criteria
from dss_grid.criteria import STOCHASTIC_CRITERIA  # re-export for backward compat

# STOCHASTIC_CRITERIA now lives in ``criteria.py`` (the single criteria
# registry) and is re-exported above so
# ``from dss_grid.hosting_capacity import STOCHASTIC_CRITERIA`` keeps
# resolving to the same object. See its docstring there.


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
        """Sum of every criterion in the ICA-SG envelope (see :mod:`dss_grid.criteria`)."""
        return criteria.total_sg_violations(self)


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


def place_pv_at_bus(
    dss: Any, bus: str, kva: float, kv: float, phases: int, suffix: str = ""
) -> None:
    """Add a single PVSystem at ``bus`` with the given rating.

    Uses ``suffix`` to make the PVSystem name unique when placing multiple units.
    """
    from dss_grid.solver import _command

    if kva <= 0:
        return
    pv_name = f"pv_bus_{bus}{suffix}".replace(".", "_").replace(" ", "_")
    _command(
        dss,
        f"New PVSystem.{pv_name} bus1={bus} phases={phases} kV={kv} "
        f"kVA={kva} Pmpp={kva} pf=1.0 irradiance=1 Model=1 "
        f"%Cutin=0.1 %Cutout=0.1",
    )


def _synthesize_pv(dss: Any, factor: float) -> None:
    """Add one PVSystem per load bus, sized ``factor`` * load kVA."""
    if factor <= 0:
        return
    for name, bus1, kv, phases, kva in _load_buses(dss):
        size = factor * kva
        if size <= 0:
            continue
        place_pv_at_bus(dss, bus1, size, float(kv), phases, suffix=f"_{name}")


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
    state: float = 0.5,
    dispatch: str = "charging",
    suffix: str = "",
    charge_eff: float = 90.0,
    discharge_eff: float = 90.0,
) -> None:
    """Add a single Storage element (BESS) at ``bus``.

    ``kw`` is the rated real-power capability (kW), ``kwh`` is the energy
    capacity, and ``state`` (0-100) is the initial state-of-charge percentage.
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
    name = f"bess_bus_{bus}{suffix}".replace(".", "_").replace(" ", "_")
    state_token = _dispatch_state_token(dispatch)
    state_suffix = f" {state_token}" if state_token else ""
    _command(
        dss,
        f"New Storage.{name} bus1={bus} kWrated={kw:g} kWhrated={kwh:g} "
        f"%stored={state:g} %EffCharge={charge_eff:g} %EffDischarge={discharge_eff:g}"
        f"{state_suffix}",
    )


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
    from dss_grid.solver import _command

    if mode == "volt-var":
        _command(
            dss,
            "New XYCurve.dssgrid_vv1547b npts=4 Xarray=(0.92,0.98,1.02,1.08) "
            "Yarray=(0.44,0,0,-0.44)",
        )
        _command(
            dss,
            "New InvControl.dssgrid_vv mode=VOLTVAR voltage_curvex_ref=rated "
            f"vvc_curve1=dssgrid_vv1547b deltaQ_factor={deltaq_factor} "
            f"VarChangeTolerance={var_change_tolerance} "
            f"VoltageChangeTolerance={voltage_change_tolerance} "
            "RefReactivePower=VARMAX eventlog=no",
        )
        _command(dss, f"Set MaxControlIter={max_control_iter}")
    elif mode == "volt-watt":
        _command(
            dss, "New XYCurve.dssgrid_vw1547 npts=2 Xarray=(1.06,1.10) Yarray=(1.0,0.0)"
        )
        _command(
            dss,
            "New InvControl.dssgrid_vw mode=VOLTWATT voltage_curvex_ref=rated "
            f"voltwatt_curve=dssgrid_vw1547 deltaQ_factor={deltaq_factor} "
            f"VarChangeTolerance={var_change_tolerance} "
            f"VoltageChangeTolerance={voltage_change_tolerance} eventlog=no",
        )
        _command(dss, f"Set MaxControlIter={max_control_iter}")
    else:
        raise ValueError(
            f"unknown inverter_control: {mode!r} (expected 'volt-var' or 'volt-watt')"
        )


def sweep(
    master_file: Path,
    penetrations_pct: list[float],
    synthesize_pv_if_missing: bool = True,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    dss: Any | None = None,  # noqa: ARG001 - kept for backward compatibility; DssSession owns the engine
    scenarios: list | None = None,
    voltage_step_pct: float = 0.03,
    control_mode: str = "default",
    interrupting_ratings: dict[str, float] | None = None,
    protection_margin_pct: float | None = None,
    inverter_control: str = "none",
    losses_max_increase_pct: float | None = None,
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

    master_file = Path(master_file)
    if scenarios is None:
        scenarios = criteria.default_scenarios()
    penetrations_pct = sorted(penetrations_pct)
    samples: list[HCSample] = []

    input_hashes: list[str] = []
    if cache is not None:
        from dss_grid.results import collect_input_files, sha256_file

        input_hashes = [sha256_file(f) for f in collect_input_files(master_file)]

    with DssSession() as session:
        for sc in scenarios:
            load_mult = float(sc.get("load_mult", 1.0))
            pv_mult = float(sc.get("pv_mult", 1.0))
            scenario_name = str(sc["name"])
            baseline = SweepBaseline()
            for p in penetrations_pct:
                factor = p / 100.0 * pv_mult
                params = {
                    "scenario": scenario_name,
                    "load_mult": load_mult,
                    "upper_pu": upper_pu,
                    "lower_pu": lower_pu,
                    "transformer_max_pu": transformer_max_pu,
                    "line_max_pu": line_max_pu,
                    "voltage_step_pct": voltage_step_pct,
                    "control_mode": control_mode,
                    "inverter_control": inverter_control,
                    "synthesize_pv_if_missing": synthesize_pv_if_missing,
                    "interrupting_ratings": interrupting_ratings or {},
                    "protection_margin_pct": protection_margin_pct,
                    "losses_max_increase_pct": losses_max_increase_pct,
                }
                cache_key = cache.key(input_hashes, params) if cache is not None else None
                cached = cache.get(cache_key) if cache is not None and cache_key else None
                if cached is not None:
                    sample = HCSample(**cached["sample"])
                    baseline.losses_kw = cached["sample"]["losses_kw"]
                    baseline.faults = cached["faults"]
                    samples.append(sample)
                    continue
                session.load(master_file, control_mode=control_mode)
                session.place_pv(
                    factor,
                    synthesize_if_missing=synthesize_pv_if_missing,
                    inverter_control=inverter_control,
                    deltaq_factor=deltaq_factor,
                    var_change_tolerance=var_change_tolerance,
                    voltage_change_tolerance=voltage_change_tolerance,
                    max_control_iter=max_control_iter,
                )
                session.solve(load_mult=load_mult)
                sample = evaluate_sample(
                    session,
                    upper_pu=upper_pu,
                    lower_pu=lower_pu,
                    transformer_max_pu=transformer_max_pu,
                    line_max_pu=line_max_pu,
                    voltage_step_pct=voltage_step_pct,
                    penetration_pct=p,
                    scenario=scenario_name,
                    interrupting_ratings=interrupting_ratings,
                    protection_margin_pct=protection_margin_pct,
                    losses_max_increase_pct=losses_max_increase_pct,
                    baseline=baseline,
                )
                if cache is not None and cache_key:
                    cache.put(cache_key, {"sample": asdict(sample), "faults": baseline.faults})
                samples.append(sample)
    return samples


def protection_report(
    master_file: Path,
    penetrations_pct: list[float],
    interrupting_ratings: dict[str, float] | None = None,
    protection_margin_pct: float | None = None,
) -> list[dict[str, Any]]:
    """Build per-bus protection-impact rows at baseline vs max-penetration PV.

    Runs an in-place fault study at ``min(penetrations_pct)`` (the baseline,
    least PV) and at ``max(penetrations_pct)`` (the most PV-scaled state), and
    returns one row per bus that appears in the max-penetration fault study:
    ``Bus``, ``Baseline Isc (kA)``, ``Max-penetration Isc (kA)``,
    ``Delta (kA)``, ``Rating (kA)`` (empty string when unrated), and
    ``Flagged`` (bool), using the same binding rule as
    :func:`dss_grid.protection.check_protection_impact`. Returns ``[]`` when
    ``penetrations_pct`` is empty.
    """
    from dss_grid.engine import DssSession
    from dss_grid.solver import _command, fault_study_in_place

    if not penetrations_pct:
        return []
    ratings = interrupting_ratings or {}
    master_file = Path(master_file)

    with DssSession() as session:
        dss = session.raw()

        def _solve_at(pct: float) -> dict[str, float]:
            factor = pct / 100.0
            _command(dss, "Clear")
            _command(dss, f'Redirect "{master_file}"')
            if _existing_pv_names(dss):
                _scale_existing_pv(dss, factor)
            else:
                _synthesize_pv(dss, factor)
            _command(dss, "Solve")
            return fault_study_in_place(dss)

        faults_base = _solve_at(min(penetrations_pct))
        faults_max = _solve_at(max(penetrations_pct))

    rows: list[dict[str, Any]] = []
    for bus in sorted(faults_max):
        isc_max = faults_max[bus]
        isc_base = faults_base.get(bus, 0.0)
        rating = ratings.get(bus)
        if rating is None:
            flagged = False
        else:
            exceeds = isc_max > rating
            margin_eroded = (
                protection_margin_pct is not None
                and isc_base > 0
                and isc_max > isc_base * (1 + protection_margin_pct / 100)
                and isc_max > rating * (1 - protection_margin_pct / 100)
            )
            flagged = exceeds or margin_eroded
        rows.append(
            {
                "Bus": bus,
                "Baseline Isc (kA)": isc_base,
                "Max-penetration Isc (kA)": isc_max,
                "Delta (kA)": isc_max - isc_base,
                "Rating (kA)": rating if rating is not None else "",
                "Flagged": flagged,
            }
        )
    return rows


def _evaluate_base_case_full(
    dss: Any,
    master_file: Path,
    scenarios: list[dict[str, Any]] | None = None,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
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

    der_on_by_scenario: list[dict[str, float]] = []
    for sc in scenarios:
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        # Always set LoadMult: the option survives Clear/Redirect, so a
        # previous scenario's non-1.0 multiplier would otherwise leak into
        # this scenario's solve (v2.2.0 fix — see DssSession.solve).
        _command(dss, f"Set LoadMult={sc.get('load_mult', 1.0)}")
        _command(dss, "Solve")
        under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
        xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
        line, _ = checks.check_line_overloads(dss, line_max_pu)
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
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
) -> str:
    """Return the first criterion violated by the feeder with no PV placed.

    Thin wrapper over :func:`_evaluate_base_case_full` for callers that only
    need the verdict (e.g. tests). Callers that go on to evaluate candidate
    PV placements at this same base case should call
    :func:`_evaluate_base_case_full` directly and thread both return values
    through, so the flicker check's voltage baseline is preserved exactly.
    """
    verdict, _ = _evaluate_base_case_full(
        dss, master_file, scenarios, upper_pu, lower_pu, transformer_max_pu, line_max_pu
    )
    return verdict


def _evaluate_bus_pv_detail(
    dss: Any,
    master_file: Path,
    bus: str,
    kva: float,
    kv: float,
    phases: int,
    scenarios: list[dict[str, Any]] | None = None,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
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
                    under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
                    xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
                    line, _ = checks.check_line_overloads(dss, line_max_pu)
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
                under2, over2 = checks.check_voltage_violations(dss, upper_pu, lower_pu)
                xfmr2, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
                line2, _ = checks.check_line_overloads(dss, line_max_pu)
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
                    der_on_v, der_off_v, max_step=voltage_step_pct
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
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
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
            upper_pu,
            lower_pu,
            transformer_max_pu,
            line_max_pu,
            voltage_step_pct,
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
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
    voltage_step_pct: float,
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
    key = None
    if cache is not None and input_hashes:
        key = cache.key(
            input_hashes,
            {
                "bus": bus,
                "kv": kv,
                "phases": phases,
                "kva": kva,
                "upper_pu": upper_pu,
                "lower_pu": lower_pu,
                "transformer_max_pu": transformer_max_pu,
                "line_max_pu": line_max_pu,
                "voltage_step_pct": voltage_step_pct,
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
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=transformer_max_pu,
        line_max_pu=line_max_pu,
        voltage_step_pct=voltage_step_pct,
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
    base_verdict: str | None = None,
    base_der_on_v: list[dict[str, float]] | None = None,
    cache: Any | None = None,
    input_hashes: list[str] | None = None,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
) -> list[bool]:
    """Run a coarse linear scan from 0 to hi to detect non-monotonic violation onset."""
    from dss_grid.engine import DssSession

    results: list[bool] = []
    with DssSession() as session:
        dss = session.raw()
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
                    upper_pu=upper_pu,
                    lower_pu=lower_pu,
                    transformer_max_pu=transformer_max_pu,
                    line_max_pu=line_max_pu,
                    voltage_step_pct=voltage_step_pct,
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
    dss: Any | None = None,
    base_verdict: str | None = None,
    base_der_on_v: list[dict[str, float]] | None = None,
    cache: Any | None = None,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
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
        "upper_pu": upper_pu,
        "lower_pu": lower_pu,
        "transformer_max_pu": transformer_max_pu,
        "line_max_pu": line_max_pu,
        "voltage_step_pct": voltage_step_pct,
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

    if dss is None:
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _run(session.raw())
    return _run(dss)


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
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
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
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=transformer_max_pu,
        line_max_pu=line_max_pu,
        voltage_step_pct=voltage_step_pct,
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
                upper_pu=upper_pu,
                lower_pu=lower_pu,
                transformer_max_pu=transformer_max_pu,
                line_max_pu=line_max_pu,
                voltage_step_pct=voltage_step_pct,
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
            upper_pu=upper_pu,
            lower_pu=lower_pu,
            transformer_max_pu=transformer_max_pu,
            line_max_pu=line_max_pu,
            voltage_step_pct=voltage_step_pct,
            base_verdict=base_verdict,
            base_der_on_v=base_der_on_v,
        )
        if ok:
            left = mid
        else:
            right = mid
    return left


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
            kv = abs(dss.Bus.kVBase())
            phases = dss.Bus.NumNodes()
            in_loads = name in load_buses
            is_primary = phases >= 3 and kv >= 10.0
            if in_loads or is_primary:
                candidates.append((name, kv, phases))
    return sorted(set(candidates))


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
    upper_pu: float = 1.05
    lower_pu: float = 0.95
    transformer_max_pu: float = 1.0
    line_max_pu: float = 1.0
    voltage_step_pct: float = 0.03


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
    from dss_grid.solver import _command

    cache = SolveCache(Path(job.cache_dir)) if job.cache_dir else None

    # Construct the session inside the worker process (Windows spawn): do not
    # pass a DssSession across the process boundary (RISK-05-02).
    with DssSession() as session:
        dss = session.raw()
        base_verdict, base_der_on_v = _evaluate_base_case_full(
            dss, master_file, scenarios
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
                dss=dss,
                scenarios=scenarios,
                base_verdict=base_verdict,
                base_der_on_v=base_der_on_v,
                cache=cache,
                upper_pu=job.upper_pu,
                lower_pu=job.lower_pu,
                transformer_max_pu=job.transformer_max_pu,
                line_max_pu=job.line_max_pu,
                voltage_step_pct=job.voltage_step_pct,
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
                    upper_pu=job.upper_pu,
                    lower_pu=job.lower_pu,
                    transformer_max_pu=job.transformer_max_pu,
                    line_max_pu=job.line_max_pu,
                    voltage_step_pct=job.voltage_step_pct,
                    base_verdict=base_verdict,
                    base_der_on_v=base_der_on_v,
                )
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        _command(dss, "Solve")
        dss.Circuit.SetActiveBus(job.bus)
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
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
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
            upper_pu=upper_pu,
            lower_pu=lower_pu,
            transformer_max_pu=transformer_max_pu,
            line_max_pu=line_max_pu,
            voltage_step_pct=voltage_step_pct,
        )
        for bus, kv, phases in buses
    ]

    results: list[LocationalHCResult] = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_locational_hc_one, job): job for job in jobs}
        for future in as_completed(futures):
            results.append(future.result())
    return sorted(results, key=lambda r: r.bus)


def _sg_entries(samples: list[HCSample]) -> list[tuple[str, float, bool, int]]:
    """Build the S1 entry list ``(scenario, pct, converged, v_sg)`` for ICA-SG."""
    return [
        (s.scenario, s.penetration_pct, s.converged, criteria.sg_violation_count(s))
        for s in samples
    ]


def _of_entries(samples: list[HCSample]) -> list[tuple[str, float, bool, int]]:
    """Build the S1 entry list ``(scenario, pct, converged, v_of)`` for ICA-OF."""
    return [
        (s.scenario, s.penetration_pct, s.converged, criteria.of_violation_count(s))
        for s in samples
    ]


def hosting_capacity(samples: list[HCSample]) -> float:
    """Return the conservative overall ICA-SG hosting capacity (percent).

    Per scenario, the largest evaluated penetration such that that level and
    every lower evaluated level is converged and violation-free; overall,
    the minimum across scenarios (the binding scenario decides). Returns
    ``0.0`` when no level is clean. See :func:`criteria.hosting_capacity_overall`.
    """
    return criteria.hosting_capacity_overall(_sg_entries(samples))


def hosting_capacity_sg(samples: list[HCSample]) -> float:
    """ICA-SG: HC ignoring reverse-flow violations (every other criterion counts).

    Every criterion in :func:`dss_grid.criteria.sg_criteria` binds this
    envelope, including losses — see :mod:`dss_grid.criteria` for the single
    definition every other consumer shares. Aggregated conservatively:
    minimum across scenarios of each scenario's monotone clean-prefix walk.
    """
    return criteria.hosting_capacity_overall(_sg_entries(samples))


def hosting_capacity_of(samples: list[HCSample]) -> float:
    """ICA-OF: HC including reverse-flow as a binding criterion."""
    return criteria.hosting_capacity_overall(_of_entries(samples))


def hosting_capacity_sg_by_scenario(samples: list[HCSample]) -> dict[str, float]:
    """Per-scenario ICA-SG hosting capacity in percent."""
    return criteria.hosting_capacity_by_scenario(_sg_entries(samples))


def hosting_capacity_of_by_scenario(samples: list[HCSample]) -> dict[str, float]:
    """Per-scenario ICA-OF hosting capacity in percent."""
    return criteria.hosting_capacity_by_scenario(_of_entries(samples))


def hosting_capacity_kw(samples: list[HCSample]) -> float:
    """PV nameplate in kW placed at the overall ICA-SG level in the binding scenario."""
    if not samples:
        return 0.0
    hc_pct = hosting_capacity_sg(samples)
    binding = binding_scenario(samples)
    candidates = [s.pv_kw for s in samples if s.scenario == binding and s.penetration_pct == hc_pct]
    return max(candidates) if candidates else 0.0


def binding_scenario(samples: list[HCSample]) -> str:
    """Scenario whose per-scenario ICA-SG equals the overall value; ties broken by sorted name."""
    if not samples:
        return "n/a"
    per = hosting_capacity_sg_by_scenario(samples)
    if not per:
        return "n/a"
    overall = min(per.values())
    tied = [k for k, v in per.items() if v == overall]
    return sorted(tied)[0]


def _percentiles_10_50_90(values: list[float]) -> tuple[float, float, float]:

    import statistics

    if len(values) < 2:
        v = values[0] if values else 0.0
        return v, v, v
    cuts = statistics.quantiles(values, n=10, method="inclusive")
    return cuts[0], cuts[4], cuts[8]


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
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    voltage_step_pct: float = 0.03,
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
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=transformer_max_pu,
        line_max_pu=line_max_pu,
        voltage_step_pct=voltage_step_pct,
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


def _stochastic_trial_violation_free(
    dss: Any,
    master_file: Path,
    subset: list[tuple[str, str, str, int, float]],
    penetration_pct: float,
    total_kva: float,
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
    *,
    scenario: str = "peak",
    load_mult: float = 1.0,
) -> bool:
    """Rebuild the circuit, site synthesized PV across ``subset``, solve, and
    report whether the result is free of the stochastic criteria set.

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
    from dss_grid.engine import DssSession
    from dss_grid.solver import _command

    with DssSession() as session:
        dss = session.raw()
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        target_kva = (penetration_pct / 100.0) * total_kva
        per_bus_kva = target_kva / len(subset) if subset else 0.0
        if per_bus_kva > 0:
            for name, bus1, kv, phases, _ in subset:
                place_pv_at_bus(dss, bus1, per_bus_kva, float(kv), phases, suffix=f"_{name}")
        _command(dss, f"Set LoadMult={load_mult}")
        _command(dss, "Solve")
        if not dss.Solution.Converged():
            return False
        under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
        xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
        line, _ = checks.check_line_overloads(dss, line_max_pu)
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
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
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
    rng = _random.Random(seed)
    if scenarios is None:
        scenarios = criteria.default_scenarios()
    resolved_scenarios = [(str(sc["name"]), float(sc.get("load_mult", 1.0))) for sc in scenarios]

    with DssSession() as session:
        dss = session.raw()
        _command(dss, "Clear")
        _command(dss, f'Redirect "{master_file}"')
        loads = _load_buses(dss)
    total_kva = sum(kva for _, _, _, _, kva in loads)

    input_hashes: list[str] = []
    if cache is not None:
        from dss_grid.results import collect_input_files, sha256_file

        input_hashes = [sha256_file(f) for f in collect_input_files(master_file)]

    trial_hc_pct: list[float] = []
    for _ in range(n_trials):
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
                    "upper_pu": upper_pu,
                    "lower_pu": lower_pu,
                    "transformer_max_pu": transformer_max_pu,
                    "line_max_pu": line_max_pu,
                }
                cache_key = cache.key(input_hashes, params) if cache is not None else None
                cached = cache.get(cache_key) if cache is not None and cache_key else None
                if cached is not None:
                    violation_free = bool(cached["violation_free"])
                else:
                    violation_free = _stochastic_trial_violation_free(
                        None,
                        master_file,
                        subset,
                        p,
                        total_kva,
                        upper_pu,
                        lower_pu,
                        transformer_max_pu,
                        line_max_pu,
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
        _command(
            dss,
            f"New Load.{load_name} bus1={bus1} phases={phases} kV={kv} kVA={add_kva} pf=0.95",
        )


def load_sweep(
    master_file: Path,
    load_factors: list[float],
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
    dss: Any | None = None,
) -> list[HCSample]:
    """Run a load (EV) hosting-capacity sweep and return one :class:`HCSample` per level.

    Sweeps load multipliers (e.g. ``[0.0, 0.1, 0.2, ...]``) added on top of
    existing load at every load bus. Binding criteria are undervoltage and
    thermal overload. Uses peak scenario only.
    """
    if dss is None:
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _load_sweep(
                session.raw(),
                master_file,
                load_factors,
                upper_pu,
                lower_pu,
                transformer_max_pu,
                line_max_pu,
            )
    return _load_sweep(
        dss, master_file, load_factors, upper_pu, lower_pu, transformer_max_pu, line_max_pu
    )


def _load_sweep(
    dss: Any,
    master_file: Path,
    load_factors: list[float],
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
) -> list[HCSample]:
    from dss_grid import checks
    from dss_grid.solver import _command, bus_pu_voltages

    master_file = Path(master_file)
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
            under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
            xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
            line, _ = checks.check_line_overloads(dss, line_max_pu)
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
    dss: Any | None = None,
) -> float:
    """Return the maximum load multiplier with no violations (load HC).

    Uses binary search on the load factor (0 to ``hi_factor``).
    Buses are identified as load buses.
    """
    if dss is None:
        from dss_grid.engine import DssSession

        with DssSession() as session:
            return _load_hosting_capacity(session.raw(), master_file, hi_factor, tol)
    return _load_hosting_capacity(dss, master_file, hi_factor, tol)


def _load_hosting_capacity(
    dss: Any,
    master_file: Path,
    hi_factor: float,
    tol: float,
) -> float:
    def _ok(lf: float) -> bool:
        return all(
            s.total_violations == 0 and s.converged
            for s in load_sweep(master_file, [lf], dss=dss)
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


def binding_criterion_sg(samples: list[HCSample]) -> str:
    """Return the criterion that first binds the ICA-SG envelope.

    Restricted to the seven ``in_sg_envelope=True`` criteria — a sample list
    whose only violation is reverse flow therefore reports ``"none"`` here.
    """
    keys = tuple(c.key for c in criteria.sg_criteria())
    entries = [
        (s.penetration_pct, {c.key: criteria.count_from(s, c) for c in criteria.CRITERIA})
        for s in samples
        if s.converged
    ]
    return criteria.binding_criterion_from_counts(entries, keys=keys)


def binding_criterion_of(samples: list[HCSample]) -> str:
    """Return the criterion that first binds the ICA-OF envelope (all eight)."""
    entries = [
        (s.penetration_pct, {c.key: criteria.count_from(s, c) for c in criteria.CRITERIA})
        for s in samples
        if s.converged
    ]
    return criteria.binding_criterion_from_counts(
        entries, keys=tuple(c.key for c in criteria.CRITERIA)
    )


def binding_criterion(samples: list[HCSample]) -> str:
    """Return the name of the criterion that first binds the HC across scenarios.

    Alias for :func:`binding_criterion_of` — the full eight-criterion
    (ICA-OF) envelope. Use :func:`binding_criterion_sg` when the ICA-SG
    envelope is what is being reported. Evaluates each criterion
    independently (via :mod:`dss_grid.criteria`) and returns the one that
    first produces a violation as penetration increases, across all
    scenarios. Ties at the same minimum penetration are broken by
    declaration order in :data:`dss_grid.criteria.CRITERIA`. If no violations
    occur across all penetrations, returns 'none'.
    """
    return binding_criterion_of(samples)


def controls_comparison(
    master_file: Path,
    penetrations_pct: list[float] | None = None,
    *,
    scenarios: list[dict[str, Any]] | None = None,
    interrupting_ratings: dict[str, float] | None = None,
    protection_margin_pct: float | None = None,
    losses_max_increase_pct: float | None = None,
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
            interrupting_ratings=interrupting_ratings,
            protection_margin_pct=protection_margin_pct,
            losses_max_increase_pct=losses_max_increase_pct,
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
    interrupting_ratings: dict[str, float] | None = None,
    protection_margin_pct: float | None = None,
    losses_max_increase_pct: float | None = None,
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
        interrupting_ratings=interrupting_ratings,
        protection_margin_pct=protection_margin_pct,
        losses_max_increase_pct=losses_max_increase_pct,
        cache=cache,
    )
    smart = sweep(
        master_file,
        penetrations_pct,
        scenarios=scenarios,
        inverter_control=mode,
        interrupting_ratings=interrupting_ratings,
        protection_margin_pct=protection_margin_pct,
        losses_max_increase_pct=losses_max_increase_pct,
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
    base_params: dict | None = None,
    penetrations_pct: list[float] | None = None,
    *,
    scenarios: list[dict[str, Any]] | None = None,
    cache: Any | None = None,
) -> list[dict[str, Any]]:
    """Run a coarse HC sweep while varying key thresholds/assumptions.

    Returns one row per parameter variation with the resulting ICA-SG and ICA-OF
    hosting capacities. Base case is run first so the delta is easy to compute.
    ``scenarios`` defaults to peak(1.0) + min_load(0.3).
    """
    if base_params is None:
        base_params = {
            "upper_pu": 1.05,
            "lower_pu": 0.95,
            "transformer_max_pu": 1.0,
            "line_max_pu": 1.0,
            "voltage_step_pct": 0.03,
        }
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
        params = dict(base_params)
        if param != "base":
            params[param] = params[param] + delta
        samples = sweep(
            master_file,
            penetrations_pct,
            scenarios=scenarios,
            cache=cache,
            **params,
        )
        results.append(
            {
                "parameter": param,
                "label": label,
                "delta": delta,
                "value": params.get(param) if param != "base" else "base",
                "hc_sg_peak": hosting_capacity_sg([s for s in samples if s.scenario == "peak"]),
                "hc_of_peak": hosting_capacity_of([s for s in samples if s.scenario == "peak"]),
                "hc_sg_min": hosting_capacity_sg([s for s in samples if s.scenario == "min_load"]),
                "hc_of_min": hosting_capacity_of([s for s in samples if s.scenario == "min_load"]),
                "binding_criterion": binding_criterion(samples),
            }
        )
    return results
