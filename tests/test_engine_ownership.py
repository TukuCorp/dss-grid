"""PHASE-05 engine-ownership enforcement (v1.25.0).

``DssSession`` is the only door into the OpenDSS engine; every engine entry in
``src/dss_grid/`` must go through it. This test prevents new direct
``_load_dss()`` calls from being added outside ``engine.py`` — the assertion is
that the *call* count in every scanned file is 0 (a ``FunctionDef`` named
``_load_dss`` is not a ``Call``, so ``solver.py``'s definition site passes
unmodified). Since v2.4.0 the session exposes engine primitives only
(load/place_pv/solve/trial/raw); criteria evaluation lives in
``dss_grid.evaluation``, which the ownership scan treats like any other
non-engine module.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "dss_grid"
ENGINE_MODULE = SRC / "engine.py"


def _load_dss_call_sites(source: str) -> list[int]:
    """Return the 1-based line numbers of every ``_load_dss(...)`` call in ``source``."""
    tree = ast.parse(source)
    sites: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "_load_dss":
                sites.append(node.lineno)
    return sorted(sites)


def test_load_dss_call_site_detection() -> None:
    assert _load_dss_call_sites("x = _load_dss()") == [1]
    assert _load_dss_call_sites("def _load_dss():\n    return 1\n") == []
    assert _load_dss_call_sites("a = f()\n_load_dss()\n") == [2]


def test_no_direct_engine_entry_outside_engine_module() -> None:
    offenders: dict[str, list[int]] = {}
    for path in SRC.rglob("*.py"):
        if path.resolve() == ENGINE_MODULE.resolve():
            continue
        sites = _load_dss_call_sites(path.read_text(encoding="utf-8"))
        if sites:
            offenders[str(path.relative_to(SRC.parent))] = sites
    assert not offenders, (
        "direct _load_dss() calls found outside engine.py — every engine entry "
        "must go through DssSession (PHASE-05 v1.25.0): "
        + "; ".join(f"{k}: lines {v}" for k, v in offenders.items())
    )


def test_locational_cache_reduces_solves(tmp_path, monkeypatch) -> None:
    """PHASE-05 measured: the locational cache cuts solves 32 -> 1 on branched/end_b.

    ``exact_hosting_capacity`` (the per-bus locational search) evaluates many
    ``(bus, kva)`` combinations; content-addressing the verdicts in a shared
    ``SolveCache`` means a second run re-solves only the uncached no-PV base
    case (1 solve) instead of every coarse-scan/bisection evaluation (32).
    Both ``solver._command`` and ``engine._command`` resolve to the same
    function object but are bound in different module namespaces, so both are
    wrapped.
    """
    pytest.importorskip("opendssdirect")

    import dss_grid.engine as engine_mod
    import dss_grid.solver as solver_mod
    from dss_grid.hosting_capacity import exact_hosting_capacity
    from dss_grid.solve_cache import SolveCache

    mf = SRC.parent.parent / "tests" / "fixtures" / "branched" / "Master.dss"
    cache_dir = tmp_path / "locache"

    def _run() -> tuple[int, float]:
        count = {"n": 0}
        original_solver = solver_mod._command

        def _counting(dss, cmd: str) -> str:
            if cmd.strip().lower() == "solve":
                count["n"] += 1
            return original_solver(dss, cmd)

        monkeypatch.setattr(solver_mod, "_command", _counting)
        monkeypatch.setattr(engine_mod, "_command", _counting)
        hc = exact_hosting_capacity(mf, "end_b", 22.0, 3, cache=SolveCache(cache_dir))
        return count["n"], hc

    solves1, hc1 = _run()
    solves2, hc2 = _run()
    assert hc1 == hc2, "cache must not change the result"
    assert solves2 < solves1, (
        f"second locational run issued {solves2} solves, not fewer than first {solves1}"
    )


def test_locational_hosting_capacity_reuses_cache(tmp_path) -> None:
    """The whole locational map is cache-reusable across runs with identical results."""
    pytest.importorskip("opendssdirect")

    from dss_grid.hosting_capacity import locational_hosting_capacity
    from dss_grid.solve_cache import SolveCache

    mf = SRC.parent.parent / "tests" / "fixtures" / "branched" / "Master.dss"
    cache = SolveCache(tmp_path / "locache2")

    first = locational_hosting_capacity(mf, max_workers=2, cache=cache)
    second = locational_hosting_capacity(mf, max_workers=2, cache=cache)
    assert [(r.bus, r.hc_kva, r.binding_criterion) for r in first] == [
        (r.bus, r.hc_kva, r.binding_criterion) for r in second
    ]
    assert len(list((tmp_path / "locache2").glob("*.json"))) > 0
