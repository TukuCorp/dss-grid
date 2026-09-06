"""PHASE-05 (2026-07-25 plan) — locational HC stops recomputing an invariant.

Covers ``_evaluate_base_case``/``_evaluate_base_case_full``, the equivalence
guard (identical HC before/after the hoisting), the redundant-solve-count
reduction, and the new ``"baseline_infeasible"`` binding-criterion value.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def _mini_load_bus() -> tuple[str, float, int]:
    from dss_grid.hosting_capacity import _load_buses
    from dss_grid.solver import _command, _load_dss

    dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, f'Redirect "{MINI}"')
    _command(dss, "Solve")
    loads = _load_buses(dss)
    _name, bus1, kv, phases, _kva = loads[0]
    return bus1, float(kv), phases


def test_evaluate_base_case_clean_on_mini_feeder() -> None:
    from dss_grid.hosting_capacity import _evaluate_base_case
    from dss_grid.solver import _load_dss

    dss = _load_dss()
    assert _evaluate_base_case(dss, MINI) == "none"


def test_evaluate_base_case_full_returns_verdict_and_voltages() -> None:
    from dss_grid.hosting_capacity import _evaluate_base_case_full
    from dss_grid.solver import _load_dss

    dss = _load_dss()
    verdict, der_on_by_scenario = _evaluate_base_case_full(dss, MINI)

    assert verdict == "none"
    assert len(der_on_by_scenario) == 1
    assert der_on_by_scenario[0]  # non-empty per-bus voltage snapshot


@pytest.mark.slow
def test_exact_hosting_capacity_equivalence_guard() -> None:
    """The hoisted implementation must return the identical HC value.

    Measured (and hardcoded here as the expected value) against the
    pre-PHASE-05 implementation at commit abc5a12 (v1.15.0): for the mini
    feeder's first load bus, hi=100.0, tol_kva=50.0 -> HC == 100.0.
    """
    from dss_grid.hosting_capacity import exact_hosting_capacity

    bus, kv, phases = _mini_load_bus()
    hc = exact_hosting_capacity(MINI, bus, kv, phases, hi=100.0, tol_kva=50.0)

    assert hc == 100.0


@pytest.mark.slow
def test_exact_hosting_capacity_redundant_solve_count_reduced() -> None:
    """Proves the hoist actually removes redundant Solve commands.

    Measured against the pre-PHASE-05 implementation at commit abc5a12
    (v1.15.0) for these exact parameters: 18 Solve commands. The
    post-PHASE-05 implementation must issue strictly fewer.
    """
    import dss_grid.engine as engine_module
    import dss_grid.solver as solver_module
    from dss_grid.hosting_capacity import exact_hosting_capacity

    bus, kv, phases = _mini_load_bus()

    count = {"n": 0}
    orig_solver_command = solver_module._command
    orig_engine_command = engine_module._command

    def counting_command(dss_, cmd):
        if cmd.strip().lower() == "solve":
            count["n"] += 1
        return orig_engine_command(dss_, cmd)

    # The v2.3.0 in-place trial path routes solves through DssSession (which
    # binds ``_command`` from the engine module) as well as through this
    # module's lazy imports — patch both so every Solve is counted.
    solver_module._command = counting_command
    engine_module._command = counting_command
    try:
        hc = exact_hosting_capacity(MINI, bus, kv, phases, hi=100.0, tol_kva=50.0)
    finally:
        solver_module._command = orig_solver_command
        engine_module._command = orig_engine_command

    OLD_SOLVE_COUNT = 18
    assert hc == 100.0
    # Measured 13 under v2.2.0; the in-place trial protocol removed the
    # per-trial reload solves without changing any verdict.
    assert count["n"] < OLD_SOLVE_COUNT


def test_exact_hosting_capacity_infeasible_baseline_short_circuits() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    bus, kv, phases = _mini_load_bus()
    hc = exact_hosting_capacity(
        MINI, bus, kv, phases, lo=0.0, hi=500.0, base_verdict="undervoltage"
    )

    assert hc == 0.0


def test_evaluate_bus_pv_detail_infeasible_baseline_reports_baseline_infeasible() -> None:
    from dss_grid.hosting_capacity import _evaluate_bus_pv_detail
    from dss_grid.solver import _load_dss

    dss = _load_dss()
    bus, kv, phases = _mini_load_bus()
    verdict = _evaluate_bus_pv_detail(
        dss, MINI, bus, 100.0, kv, phases, base_verdict="undervoltage"
    )

    assert verdict == "baseline_infeasible"


def test_coarse_scan_accepts_optional_live_dss_handle() -> None:
    """PHASE-04 (v3.3.0): ``_coarse_scan`` reuses the caller's live handle.

    Replaces ``test_coarse_scan_no_longer_accepts_dss_argument`` (v3.1.0 session
    cleanup): the in-place protocol threads the live ``dss`` handle from
    ``_exact_hosting_capacity`` into ``_coarse_scan`` so one locational search
    parses the circuit once. The handle stays keyword-only, defaults to
    ``None`` (open a session), and reusing it returns identical verdicts.
    """
    from dss_grid.engine import DssSession
    from dss_grid.hosting_capacity import _coarse_scan

    sig = inspect.signature(_coarse_scan)
    assert "dss" in sig.parameters
    param = sig.parameters["dss"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default is None

    bus, kv, phases = _mini_load_bus()
    with DssSession() as session:
        dss = session.raw()
        reused = _coarse_scan(MINI, bus, kv, phases, 100.0, dss=dss)
    fresh = _coarse_scan(MINI, bus, kv, phases, 100.0)
    assert reused == fresh


@pytest.mark.slow
def test_locational_hosting_capacity_no_baseline_infeasible_on_clean_feeder() -> None:
    """The mini feeder's base case is clean, so no bus should ever report
    "baseline_infeasible", and every binding value must be from the
    documented vocabulary.
    """
    from dss_grid.hosting_capacity import candidate_buses, locational_hosting_capacity

    buses = candidate_buses(MINI)[:3]  # keep this test fast
    results = locational_hosting_capacity(MINI, buses=buses, hi=200.0, tol_kva=50.0)

    valid = {
        "none",
        "no_convergence",
        "overvoltage",
        "undervoltage",
        "xfmr_overload",
        "line_overload",
        "reverse_flow",
        "flicker",
        "baseline_infeasible",
    }
    for r in results:
        assert r.binding_criterion in valid
        assert r.binding_criterion != "baseline_infeasible"
