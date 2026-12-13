"""PHASE-05 engine-session tests (v1.21.0).

``DssSession`` is the single explicit owner of the process-global OpenDSS
singleton (see ``solver.py``'s module docstring) — exclusivity is enforced by
the type system instead of a docstring. These tests pin the exclusivity and
lifecycle contracts, the golden sweep equality across the port, and the
generalized solve cache.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
GOLDEN = (
    Path(__file__).resolve().parent / "fixtures" / "golden" / "sweep_mini_pre_session.json"
)

_LADDER = [0.0, 25.0, 50.0, 100.0, 150.0, 200.0, 400.0, 800.0]
_SCENARIOS = [
    {"name": "peak", "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
]


def test_sweep_results_unchanged_after_session_port() -> None:
    """Golden comparison: the DssSession port must not move any value.

    Discrete fields compare exactly; continuous solver outputs compare with
    ``rel=1e-9`` plus a ``1e-9`` absolute floor (the S1 field-kind split —
    ~20x the largest relative drift observed in CI on O(1) values, with the
    floor covering near-zero continuous values whose absolute float noise a
    pure relative rule would amplify), enforced by the shared helper in
    ``tests/_golden.py``.
    """
    from dataclasses import asdict

    from dss_grid.hosting_capacity import sweep
    from tests._golden import assert_hcsamples_match

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    samples = [asdict(s) for s in sweep(MINI, _LADDER, scenarios=_SCENARIOS)]
    assert_hcsamples_match(samples, golden)


def test_session_is_exclusive() -> None:
    from dss_grid.engine import DssSession

    order: list[str] = []
    enter_second = threading.Event()
    release_first = threading.Event()

    def first() -> None:
        with DssSession():
            order.append("first-enter")
            enter_second.set()
            assert release_first.wait(timeout=10)
            order.append("first-exit")

    def second() -> None:
        assert enter_second.wait(timeout=10)
        with DssSession():
            order.append("second-enter")
        order.append("second-exit")

    t1 = threading.Thread(target=first)
    t2 = threading.Thread(target=second)
    t1.start()
    t2.start()
    # Give the second thread time to (incorrectly) enter if the lock leaked.
    import time

    time.sleep(0.4)
    release_first.set()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert not t1.is_alive() and not t2.is_alive()
    # The second thread entered only after the first exited.
    assert order.index("second-enter") > order.index("first-exit")


def test_session_releases_on_exception() -> None:
    from dss_grid.engine import DssSession

    class _Sentinel(Exception):
        pass

    with pytest.raises(_Sentinel):
        with DssSession():
            raise _Sentinel("boom")

    # A subsequent session acquires without blocking.
    with DssSession():
        pass


def test_solve_cache_hit_on_repeated_sweep(tmp_path: Path) -> None:
    from dss_grid.hosting_capacity import sweep
    from dss_grid.solve_cache import SolveCache

    cache = SolveCache(tmp_path / "cache")
    first = sweep(MINI, [0.0, 50.0, 100.0], scenarios=_SCENARIOS, cache=cache)
    hits_before = cache.hits
    second = sweep(MINI, [0.0, 50.0, 100.0], scenarios=_SCENARIOS, cache=cache)
    assert cache.hits > hits_before
    from dataclasses import asdict

    assert [asdict(s) for s in first] == [asdict(s) for s in second]


def test_cache_schema_bump_invalidates_old_entries(tmp_path: Path, monkeypatch) -> None:
    import dss_grid.solve_cache as sc_mod

    cache = sc_mod.SolveCache(tmp_path)
    params = {"penetration_pct": 50.0, "upper_pu": 1.05}

    monkeypatch.setattr(sc_mod, "CACHE_SCHEMA", "2")
    old_key = cache.key([], params)
    cache.put(old_key, {"violation_free": True})

    monkeypatch.setattr(sc_mod, "CACHE_SCHEMA", "3")
    new_key = cache.key([], params)
    assert new_key != old_key
    # An entry written under schema "2" is not readable under schema "3".
    assert cache.get(old_key) is not None
    assert cache.get(new_key) is None
