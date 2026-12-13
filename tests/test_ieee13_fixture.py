"""IEEE 13 Node Test Feeder fixture (v3.5.0): externally-sourced validation.

The model in ``tests/fixtures/ieee13/`` is vendored byte-identical from
``dss-extensions/electricdss-tst`` (BSD-3-Clause; see ``LICENSE-NOTICE.md``) —
the first feeder in this repository it did not author. Its value here is
unbalanced topology, real voltage-control equipment, external provenance, and
scale. It is a solver-validation case, not a realistic planning envelope:
``study.yaml`` widens the default ANSI-A bounds so the measured base case is
clean (see ``tests/fixtures/README.md`` for the loadings that motivate each
bound).

Snapshot facts below were measured with controls enabled (the upstream
default) on the locked ``opendssdirect`` version; continuous values carry
±0.001 tolerances, discrete facts assert exactly (RISK-06-02/RISK-005). Every
engine-touching test is ``slow``. Sweeps pass no cache (analysis values, not
memoization, are under test).
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
IEEE13 = _FIXTURES / "ieee13" / "Master.dss"
_LADDER = [0.0, 25.0, 50.0, 100.0, 150.0, 200.0]


def _study_screen():
    from dss_grid.criteria import Screen

    return Screen(upper_pu=1.06, lower_pu=0.90, transformer_max_pu=1.25, line_max_pu=1.55)

@contextmanager
def _solved_session():
    from dss_grid.engine import DssSession

    with DssSession() as session:
        session.load(IEEE13)
        session.solve()
        yield session


@pytest.mark.slow
def test_snapshot_facts() -> None:
    """Converges; 16 buses / 15 loads; regulator without capacitor; unbalanced."""
    from dss_grid import checks
    from dss_grid.hosting_capacity import _load_buses

    with _solved_session() as session:
        dss = session.raw()
        assert dss.Solution.Converged() is True
        assert len(dss.Circuit.AllBusNames()) == 16
        assert len(_load_buses(dss)) == 15
        assert checks.controls_present(dss) == {"regulator": True, "capacitor": False}
        single_phase = 0
        dss.Loads.First()
        for _ in range(dss.Loads.Count()):
            dss.Circuit.SetActiveElement("Load." + dss.Loads.Name())
            if dss.CktElement.NumPhases() == 1:
                single_phase += 1
            dss.Loads.Next()
        assert dss.Loads.Count() == 15
        assert single_phase >= 1


@pytest.mark.slow
def test_base_case_default_bounds() -> None:
    """At default ANSI-A bounds the published base-case violations appear."""
    from dss_grid import checks

    with _solved_session() as session:
        dss = session.raw()
        under, over = checks.check_voltage_violations(dss)
        assert under == {}
        assert set(over) == {"rg60"}
        assert over["rg60"] == pytest.approx(1.0560, abs=0.001)
        overloaded, _ = checks.check_transformer_overloads(dss, 1.0)
        assert set(overloaded) == {"Transformer.xfm1"}
        assert overloaded["Transformer.xfm1"]["Loading (p.u.)"] == pytest.approx(
            1.1801, abs=0.001
        )
        lines, _ = checks.check_line_overloads(dss, 1.0)
        assert set(lines) == {"Line.650632", "Line.632670", "Line.670671"}
        assert lines["Line.650632"]["Loading (p.u.)"] == pytest.approx(1.4794, abs=0.001)
        assert lines["Line.632670"]["Loading (p.u.)"] == pytest.approx(1.2047, abs=0.001)
        assert lines["Line.670671"]["Loading (p.u.)"] == pytest.approx(1.1844, abs=0.001)


@pytest.mark.slow
def test_study_bounds_base_case_clean() -> None:
    """Under ``study.yaml`` bounds every pen-0 sample is violation-free."""
    from dss_grid.hosting_capacity import sweep

    samples = sweep(IEEE13, list(_LADDER), screen=_study_screen())
    assert len(samples) == 12
    base = [s for s in samples if s.penetration_pct == 0.0]
    assert {s.scenario for s in base} == {"peak", "min_load"}
    assert all(s.total_violations == 0 for s in base)


@pytest.mark.slow
def test_hosting_capacity_binds_on_flicker() -> None:
    from dss_grid.hosting_capacity import (
        binding_criterion_sg,
        hosting_capacity_of,
        hosting_capacity_sg,
        sweep,
    )

    started = time.perf_counter()
    samples = sweep(IEEE13, list(_LADDER), screen=_study_screen())
    elapsed = time.perf_counter() - started
    assert hosting_capacity_sg(samples) == 25.0
    assert hosting_capacity_of(samples) == 25.0
    assert binding_criterion_sg(samples) == "flicker"
    assert elapsed < 5.0


@pytest.mark.slow
def test_candidate_buses() -> None:
    from dss_grid.hosting_capacity import candidate_buses

    assert len(candidate_buses(IEEE13)) == 10


@pytest.mark.slow
def test_locational_shape() -> None:
    """10 per-bus results spanning constrained laterals to primary-ceiling buses."""
    from dss_grid.hosting_capacity import locational_hosting_capacity

    started = time.perf_counter()
    results = locational_hosting_capacity(
        IEEE13, hi=2000.0, tol_kva=25.0, screen=_study_screen(), max_workers=1
    )
    elapsed = time.perf_counter() - started
    assert len(results) == 10
    by_bus = {r.bus: r for r in results}
    # Every candidate bus has positive HC once non-phase-A buses (611, 645, 646)
    # connect to their real phase nodes instead of creating a 0 p.u. phantom node 1.
    assert all(r.hc_kva > 0.0 for r in results)
    assert any(r.hc_kva < 2000.0 for r in results)
    assert any(r.hc_kva == 2000.0 for r in results)
    assert by_bus["611"].binding_criterion == "overvoltage"
    assert by_bus["645"].binding_criterion == "overvoltage"
    assert by_bus["646"].binding_criterion == "overvoltage"
    assert by_bus["634"].binding_criterion == "xfmr_overload"
    assert elapsed < 30.0
