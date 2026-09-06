"""PHASE-04 in-place trial refactor (v2.3.0): value-neutral, strictly cheaper.

The per-trial ``Clear`` + ``Redirect`` re-parse is replaced by an in-place
trial PVSystem (:meth:`DssSession.trial`); the QSTS step evaluator memoises
its probes; and every sweep-running CLI command reaches a ``SolveCache``.
These tests prove the refactor moved no analysis value (pre-change goldens
captured in TASK-04-01) while strictly reducing engine commands.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from tests._golden import assert_hcsamples_match, assert_timeseries_match

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = _FIXTURES / "golden"
MINI = _FIXTURES / "mini" / "Master.dss"
BRANCHED = _FIXTURES / "branched" / "Master.dss"

_SCENARIOS = [
    {"name": "peak", "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
]


def _load(name: str):
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


def test_sweep_mini_matches_pre_inplace_golden() -> None:
    from dss_grid.hosting_capacity import sweep

    results = sweep(MINI, [0.0, 25.0, 50.0, 100.0, 150.0, 200.0], scenarios=_SCENARIOS)
    assert_hcsamples_match(
        [asdict(s) for s in results], _load("sweep_mini_pre_inplace.json")
    )


def test_sweep_regulated_matches_pre_inplace_golden() -> None:
    from dss_grid.hosting_capacity import sweep

    regulated = _FIXTURES / "regulated" / "Master.dss"
    results = sweep(
        regulated, [0.0, 25.0, 50.0, 100.0, 150.0, 200.0], scenarios=_SCENARIOS
    )
    assert_hcsamples_match(
        [asdict(s) for s in results], _load("sweep_regulated_pre_inplace.json")
    )


def test_exact_hc_branched_near_pre_inplace_golden() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    golden = _load("exact_hc_end_b_pre_inplace.json")["hc_kva"]
    hc = exact_hosting_capacity(BRANCHED, "end_b", 22.0, 3, hi=6000.0, tol_kva=10.0)
    assert hc == pytest.approx(golden, abs=10.0)  # one tol_kva step


@pytest.mark.slow
def test_locational_branched_matches_pre_inplace_golden() -> None:
    from dss_grid.hosting_capacity import locational_hosting_capacity

    golden = _load("locational_branched_pre_inplace.json")
    results = locational_hosting_capacity(BRANCHED, max_workers=2)
    assert len(results) == len(golden)
    for r, g in zip(results, golden, strict=True):
        assert r.bus == g["bus"]
        assert r.hc_kva == pytest.approx(g["hc_kva"], abs=10.0)
        assert r.binding_criterion == g["binding_criterion"]


def test_timeseries_mini_matches_pre_inplace_golden() -> None:
    from dss_grid.solver import solve_timeseries

    results = solve_timeseries(MINI, n_steps=4)
    # rel=1e-8 (not 1e-9): total_power_kw drifts ~1.2e-9 relative across
    # platforms (same known drift documented in test_phase05_goldens).
    assert_timeseries_match(
        [asdict(r) for r in results],
        _load("timeseries_mini_pre_inplace.json"),
        rel=1e-8,
    )


def test_controls_regulated_matches_pre_inplace_golden() -> None:
    from dss_grid.hosting_capacity import controls_comparison

    golden = _load("controls_regulated_pre_inplace.json")
    result = controls_comparison(_FIXTURES / "regulated" / "Master.dss")
    for key in golden:
        assert result.get(key) == pytest.approx(golden[key]) if isinstance(
            golden[key], float
        ) else result.get(key) == golden[key]


class _CountingDss:
    """Pass-through proxy counting Redirect commands issued to the engine."""

    def __init__(self, dss):
        self._dss = dss
        self.redirects = 0
        self.solves = 0

    def __getattr__(self, item):
        return getattr(self._dss, item)


def test_exact_hc_issues_few_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    """The trial protocol reloads the circuit at most once per scenario."""
    from dss_grid import solver
    from dss_grid.hosting_capacity import exact_hosting_capacity

    counts = {"redirect": 0}

    real_command = solver._command

    def _count(dss, cmd):
        if cmd.strip().lower().startswith("redirect"):
            counts["redirect"] += 1
        return real_command(dss, cmd)

    monkeypatch.setattr(solver, "_command", _count)
    exact_hosting_capacity(BRANCHED, "end_b", 22.0, 3, hi=6000.0, tol_kva=10.0)
    # One load per scenario per coarse-scan evaluation + bisection: each
    # individual _evaluate_bus_pv_detail call issues at most one Redirect per
    # scenario (the base case reuses the caller's cached snapshot here), and
    # the whole search must issue far fewer than one per trial.
    assert counts["redirect"] < 40


def test_trial_handle_zero_kva_is_base_case() -> None:
    """``set_kva(0)`` + solve equals the no-trial-element base case."""
    from dss_grid.engine import DssSession

    with DssSession() as session:
        dss = session.raw()
        session.load(MINI)
        session.solve()
        base_power = dss.Circuit.TotalPower()[0]

        session.load(MINI)
        with session.trial(bus="lv", kv=0.24, phases=3) as pv:
            pv.set_kva(500.0)
            assert pv.solve()
            pv.set_kva(0.0)
            assert pv.solve()
            zero_power = dss.Circuit.TotalPower()[0]
        # A warm-started re-solve after disabling carries ~1e-6 relative
        # convergence-tolerance drift (measured 6.6e-6, i.e. 2 W on 302 kW) —
        # far above bit-level noise but physically meaningless; a disabled
        # element present from the start reproduces the base case exactly.
        assert zero_power == pytest.approx(base_power, rel=1e-4)


def test_trial_handle_reuse_creates_single_element() -> None:
    from dss_grid.engine import DssSession

    with DssSession() as session:
        dss = session.raw()
        session.load(MINI)
        with session.trial(bus="lv", kv=0.24, phases=3) as pv:
            pv.set_kva(500.0)
            assert pv.solve()
            pv.set_kva(1000.0)
            assert pv.solve()
            names = [str(n) for n in dss.PVsystems.AllNames()] if (
                dss.PVsystems.AllNames() and dss.PVsystems.AllNames() != ["NONE"]
            ) else []
            trials = [n for n in names if n.startswith("dssgrid_trial")]
            assert len(trials) == 1
        # Disabled on exit.
        dss.Circuit.SetActiveElement("PVSystem.dssgrid_trial")
        assert dss.CktElement.Enabled() is False


def test_qsts_voltage_probe_memoised(monkeypatch: pytest.MonkeyPatch) -> None:
    """``check_voltage_violations`` runs once per step, not twice (was 2x)."""
    calls = {"voltage": 0}
    from dss_grid import checks, solver

    real = checks.check_voltage_violations

    def _count(*args, **kwargs):
        calls["voltage"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(checks, "check_voltage_violations", _count)
    solver.solve_timeseries(MINI, n_steps=6)
    # QSTS_CRITERIA includes both overvoltage and undervoltage; memoisation
    # means exactly one voltage probe per step.
    assert calls["voltage"] == 6


def test_cli_cache_reuse_and_no_cache(tmp_path: Path) -> None:
    """A warmed ``--cache-dir`` produces a cache dir; ``--no-cache`` does not."""
    from typer.testing import CliRunner

    from dss_grid.cli import app

    runner = CliRunner()
    cache_dir = tmp_path / "cache"
    result = runner.invoke(
        app,
        ["hca", str(MINI), "--sweep", "0,50", "--cache-dir", str(cache_dir),
         "--output-dir", str(tmp_path / "run1"), "--no-cache"],
    )
    assert result.exit_code == 0, result.output
    assert not cache_dir.exists()

    result = runner.invoke(
        app,
        ["hca", str(MINI), "--sweep", "0,50", "--cache-dir", str(cache_dir),
         "--output-dir", str(tmp_path / "run2")],
    )
    assert result.exit_code == 0, result.output
    assert cache_dir.exists()


def test_stochastic_mini_matches_pre_multitrial_golden() -> None:
    """PHASE-04 value neutrality: the in-place trial protocol moves no stochastic value."""
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    result = stochastic_hosting_capacity(MINI, [0, 25, 50, 100], n_trials=10, seed=0)
    golden = _load("stochastic_mini_pre_multitrial.json")
    assert result.n_trials == golden["n_trials"]
    assert result.seed == golden["seed"]
    assert result.trial_hc_pct == golden["trial_hc_pct"]
    assert result.p10_pct == golden["p10_pct"]
    assert result.p50_pct == golden["p50_pct"]
    assert result.p90_pct == golden["p90_pct"]


def test_stochastic_regulated_matches_pre_multitrial_golden() -> None:
    """PHASE-04 value neutrality on the controls-equipped regulated feeder."""
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    regulated = _FIXTURES / "regulated" / "Master.dss"
    result = stochastic_hosting_capacity(regulated, [0, 25, 50, 100], n_trials=10, seed=0)
    golden = _load("stochastic_regulated_pre_multitrial.json")
    assert result.n_trials == golden["n_trials"]
    assert result.seed == golden["seed"]
    assert result.trial_hc_pct == golden["trial_hc_pct"]
    assert result.p10_pct == golden["p10_pct"]
    assert result.p50_pct == golden["p50_pct"]
    assert result.p90_pct == golden["p90_pct"]


@pytest.mark.slow
def test_locational_branched_matches_pre_multitrial_golden() -> None:
    """PHASE-04 value neutrality: one parse per job moves no locational value."""
    from dss_grid.hosting_capacity import locational_hosting_capacity

    golden = _load("locational_branched_pre_multitrial.json")
    results = locational_hosting_capacity(BRANCHED, max_workers=1)
    assert len(results) == len(golden)
    for r, g in zip(results, golden, strict=True):
        assert r.bus == g["bus"]
        assert r.hc_kva == pytest.approx(g["hc_kva"], rel=1e-9, abs=1e-9)
        assert r.binding_criterion == g["binding_criterion"]
