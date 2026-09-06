"""PHASE-04 (v3.3.0) — every multi-solve path runs on the in-place trial protocol.

A ``Redirect``-per-``Solve`` ceiling is asserted for each entry point: the
circuit is parsed once per scenario (sweep), once per run (stochastic,
QSTS), or once per locational job — never once per trial or level.

Why ``max_workers=1`` / in-process calls (RISK-04-03): the ceilings count
commands by wrapping ``_command`` with a monkeypatch proxy, but a
``ProcessPoolExecutor`` worker is a separate interpreter and the monkeypatch
does not reach it. Every count-based assertion therefore calls the in-process
entry point (``_locational_hc_one``, not ``locational_hosting_capacity``) or
passes ``max_workers=1``. Do not "fix" these into parallel calls — the
counter would go blind and the ceilings vacuous.

The proxy patches three namespaces because ``_command`` is early-bound in
two of them: ``dss_grid.solver`` (definition site; also covers the lazy
``from dss_grid.solver import _command`` inside function bodies and the
``solver._command`` attribute access in ``pv_placement``), plus
``dss_grid.engine`` and ``dss_grid.evaluation`` (module-top imports).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINI = _FIXTURES / "mini" / "Master.dss"
BRANCHED = _FIXTURES / "branched" / "Master.dss"

_LADDER_4 = [0, 25, 50, 100]
_LADDER_6 = [0, 25, 50, 100, 150, 200]
_PEAK_ONLY = [{"name": "peak", "load_mult": 1.0}]

# Location-sensitive synthetic feeder (written to tmp_path by the
# determinism test): far1 hangs off a high-R spur with a voltage cliff at
# concentrated PV, far2/near are stiff, thermals are generous so voltage
# binds first. Base case is clean with margin (far1 0.9565 vs 0.95 bound);
# far1-concentrated at 50% reaches 1.0632 vs the 1.05 bound while the spread
# subset stays at 1.000 — so different trial subsets get different HC and
# different seeds observe different trial lists. The bundled feeders cannot
# serve this test: their verdicts are total-export-driven and identical for
# every subset (all-25 on mini/branched, all-0 elsewhere), and the default
# envelope's min_load reverse-flow saturates this feeder too — hence the
# peak-only scenario set.
_LOCATION_FEEDER = """Clear
Set DefaultBaseFrequency=50
New Circuit.synthloc basekv=22 pu=1.0 phases=3 bus1=src R1=0.0001 X1=0.0001 R0=0.0001 X0=0.0001
New Line.trunk bus1=src bus2=mid phases=3 R1=0.05 X1=0.10 C1=3.0 length=1 units=km normamps=2000
New Line.spur1 bus1=mid bus2=far1 phases=3 R1=40.0 X1=0.50 C1=1.0 length=10 units=km normamps=2000
New Line.spur2 bus1=mid bus2=far2 phases=3 R1=0.10 X1=0.10 C1=1.0 length=1 units=km normamps=2000
New Load.near phases=3 bus1=mid conn=wye kv=22 kw=100 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2
New Load.far1 phases=3 bus1=far1 conn=wye kv=22 kw=50 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2
New Load.far2 phases=3 bus1=far2 conn=wye kv=22 kw=100 pf=0.95 model=1 vminpu=0.8 vmaxpu=1.2
Set Voltagebases=[22]
Calcvoltagebases
"""


def _count_commands(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Wrap ``_command`` in solver/engine/evaluation with a counting proxy."""
    import dss_grid.engine as engine_module
    import dss_grid.evaluation as evaluation_module
    from dss_grid import solver as solver_module

    counts = {"redirect": 0, "solve": 0}
    real = solver_module._command

    def _proxy(dss, cmd):  # type: ignore[no-untyped-def]
        head = cmd.strip().split(" ", 1)[0].lower()
        if head == "redirect":
            counts["redirect"] += 1
        elif head == "solve":
            counts["solve"] += 1
        return real(dss, cmd)

    monkeypatch.setattr(solver_module, "_command", _proxy)
    monkeypatch.setattr(engine_module, "_command", _proxy)
    monkeypatch.setattr(evaluation_module, "_command", _proxy)
    return counts


@pytest.mark.slow
def test_stochastic_mini_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stochastic mini (10 trials x 4 levels x 2 scenarios) parses once."""
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    counts = _count_commands(monkeypatch)
    result = stochastic_hosting_capacity(MINI, _LADDER_4, n_trials=10, seed=0)
    # Baseline pre-refactor: 41 Redirect (one Clear+Redirect per trial solve
    # on the single-scenario path; 81 with the two-scenario default).
    assert counts["redirect"] <= 3
    # One solve per (trial, scenario, level); the refactor must add none.
    assert counts["solve"] == 10 * 2 * 4
    assert result.trial_hc_pct == [25] * 10


def test_locational_one_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """One locational job on branched/end_b costs one circuit parse."""
    from dss_grid.hosting_capacity import LocationalJob, _locational_hc_one

    counts = _count_commands(monkeypatch)
    result = _locational_hc_one(
        LocationalJob(
            master_file=str(BRANCHED),
            bus="end_b",
            kv=22.0,
            phases=3,
            hi=10000.0,
            tol_kva=1.0,
            feeder="branched",
            cache_dir=None,
        )
    )
    # Baseline pre-refactor: 3 Redirect (2 base-case scenarios + distance).
    assert counts["redirect"] <= 1
    assert result.bus == "end_b"
    assert result.binding_criterion == "overvoltage"


def test_sweep_mini_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sweep parses once per scenario, never once per level."""
    from dss_grid.hosting_capacity import hosting_capacity_of, hosting_capacity_sg, sweep

    counts = _count_commands(monkeypatch)
    samples = sweep(MINI, _LADDER_6)
    # Baseline pre-refactor: 12 Redirect (6 levels x 2 scenarios).
    assert counts["redirect"] <= 2
    assert hosting_capacity_sg(samples) == 150.0
    assert hosting_capacity_of(samples) == 25.0


def test_exact_mini_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exact search reuses the base-case parse (measured 1 Redirect)."""
    from dss_grid.hosting_capacity import _load_buses, exact_hosting_capacity
    from dss_grid.solver import _command, _load_dss

    dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, f'Redirect "{MINI}"')
    _name, bus, kv, phases, _kva = _load_buses(dss)[0]

    counts = _count_commands(monkeypatch)
    hc = exact_hosting_capacity(MINI, bus, float(kv), phases, hi=6000.0, tol_kva=10.0)
    assert counts["redirect"] <= 2
    assert hc > 0.0


@pytest.mark.slow
def test_controls_mini_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Controls comparison stays on the in-place protocol (measured 3)."""
    from dss_grid.hosting_capacity import controls_comparison

    counts = _count_commands(monkeypatch)
    controls_comparison(MINI)
    assert counts["redirect"] <= 4


@pytest.mark.slow
def test_smart_inverter_mini_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Smart-inverter comparison stays on the in-place protocol (measured 4)."""
    from dss_grid.hosting_capacity import smart_inverter_comparison

    counts = _count_commands(monkeypatch)
    smart_inverter_comparison(MINI)
    assert counts["redirect"] <= 5


def test_qsts_mini_redirect_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """QSTS parses once for the whole horizon (measured 1 Redirect)."""
    from dss_grid.solver import solve_timeseries

    counts = _count_commands(monkeypatch)
    results = solve_timeseries(MINI, n_steps=4)
    assert counts["redirect"] <= 2
    assert len(results) == 4


def test_multitrial_handle_new_then_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two sites: first set News, resize Edits, zero disables (RISK-04-02)."""
    from dss_grid import solver
    from dss_grid.engine import DssSession

    issued: list[str] = []
    real_command = solver._command

    def _record(dss, cmd):  # type: ignore[no-untyped-def]
        issued.append(cmd)
        return real_command(dss, cmd)

    monkeypatch.setattr(solver, "_command", _record)
    # engine._command is early-bound: patch it too or the record misses.
    import dss_grid.engine as engine_module

    monkeypatch.setattr(engine_module, "_command", _record)

    with DssSession() as session:
        session.load(MINI)
        with session.trials(
            sites=[("a", "lv", 0.24, 3), ("b", "lv", 0.24, 3)]
        ) as mtrial:
            mtrial.set_kva("a", 100.0)
            assert sum(c.startswith("New PVSystem.dssgrid_mtrial_a ") for c in issued) == 1
            mtrial.set_kva("a", 200.0)
            assert sum(c.startswith("New PVSystem.dssgrid_mtrial_a ") for c in issued) == 1
            assert any(
                c.startswith("Edit PVSystem.dssgrid_mtrial_a ") and "kVA=200.0" in c
                for c in issued
            )
            mtrial.set_kva("a", 0.0)
            assert any(
                c == "Edit PVSystem.dssgrid_mtrial_a enabled=no" for c in issued
            )
            # Multi-trial elements never take the single-trial or legacy names.
            assert not any("pv_bus_" in c for c in issued)
            assert not any("PVSystem.dssgrid_trial" in c for c in issued)


def test_multitrial_handle_unknown_site() -> None:
    """An undeclared site is a KeyError, never a stray OpenDSS element."""
    from dss_grid.engine import DssSession

    with DssSession() as session:
        session.load(MINI)
        with session.trials(sites=[("a", "lv", 0.24, 3)]) as mtrial:
            with pytest.raises(KeyError):
                mtrial.set_kva("nope", 100.0)
            with pytest.raises(KeyError):
                mtrial.disable("nope")


def test_multitrial_handle_disabled_on_exit() -> None:
    """Exiting the context leaves every site disabled; names are registered."""
    from dss_grid.engine import DssSession

    with DssSession() as session:
        dss = session.raw()
        session.load(MINI)
        with session.trials(
            sites=[("a", "lv", 0.24, 3), ("b", "lv", 0.24, 3)]
        ) as mtrial:
            mtrial.set_kva("a", 100.0)
            mtrial.set_kva("b", 200.0)
            assert mtrial.solve()
            names = [str(n) for n in dss.PVsystems.AllNames()]
            assert "dssgrid_mtrial_a" in names
            assert "dssgrid_mtrial_b" in names
        for trial in ("dssgrid_mtrial_a", "dssgrid_mtrial_b"):
            dss.Circuit.SetActiveElement(f"PVSystem.{trial}")
            assert dss.CktElement.Enabled() is False


def test_multitrial_all_disabled_matches_fresh_circuit() -> None:
    """RISK-04-01: a circuit with all trial elements disabled is the base case."""
    from dss_grid.engine import DssSession

    with DssSession() as session:
        dss = session.raw()
        session.load(MINI)
        session.solve()
        base_power = dss.Circuit.TotalPower()[0]

        session.load(MINI)
        with session.trials(
            sites=[("a", "lv", 0.24, 3), ("b", "lv", 0.24, 3)]
        ) as mtrial:
            mtrial.set_kva("a", 500.0)
            mtrial.set_kva("b", 500.0)
            assert mtrial.solve()
            mtrial.disable_all()
            assert mtrial.solve()
            disabled_power = dss.Circuit.TotalPower()[0]
        # Same tolerance class as the single-trial zero-kVA guard: a
        # warm-started re-solve carries convergence-tolerance drift.
        assert disabled_power == pytest.approx(base_power, rel=1e-4)


def test_stochastic_empty_subset_is_base_case(monkeypatch: pytest.MonkeyPatch) -> None:
    """A trial with no buses places no PV: every level is the base case."""
    from dss_grid import solver
    from dss_grid.criteria import Screen
    from dss_grid.engine import DssSession
    from dss_grid.hosting_capacity import _stochastic_trial_violation_free

    issued: list[str] = []
    real_command = solver._command

    def _record(dss, cmd):  # type: ignore[no-untyped-def]
        issued.append(cmd)
        return real_command(dss, cmd)

    monkeypatch.setattr(solver, "_command", _record)
    import dss_grid.engine as engine_module

    monkeypatch.setattr(engine_module, "_command", _record)

    with DssSession() as session:
        dss = session.raw()
        session.load(MINI)
        with session.trials(sites=[]) as mtrial:
            for p in (0.0, 25.0, 100.0):
                assert (
                    _stochastic_trial_violation_free(
                        dss, mtrial, [], p, 1000.0, Screen.defaults()
                    )
                    is True
                )
        assert not any(c.startswith("New PVSystem") for c in issued)


def test_stochastic_determinism_same_seed_identical(tmp_path: Path) -> None:
    """Same seed twice in one process: byte-identical trial lists."""
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    master = tmp_path / "Master.dss"
    master.write_text(_LOCATION_FEEDER, encoding="utf-8")
    ladder = [0, 50, 100, 150, 200]
    first = stochastic_hosting_capacity(
        master, ladder, n_trials=10, seed=0, scenarios=_PEAK_ONLY
    )
    second = stochastic_hosting_capacity(
        master, ladder, n_trials=10, seed=0, scenarios=_PEAK_ONLY
    )
    assert first.trial_hc_pct == second.trial_hc_pct


def test_stochastic_determinism_seed_one_differs(tmp_path: Path) -> None:
    """A different seed draws a different trial stream on at least one feeder."""
    from dss_grid.hosting_capacity import stochastic_hosting_capacity

    master = tmp_path / "Master.dss"
    master.write_text(_LOCATION_FEEDER, encoding="utf-8")
    ladder = [0, 50, 100, 150, 200]
    base = stochastic_hosting_capacity(
        master, ladder, n_trials=10, seed=0, scenarios=_PEAK_ONLY
    )
    other = stochastic_hosting_capacity(
        master, ladder, n_trials=10, seed=1, scenarios=_PEAK_ONLY
    )
    assert base.trial_hc_pct != other.trial_hc_pct
