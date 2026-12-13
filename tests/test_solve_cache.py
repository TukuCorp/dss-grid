"""Content-addressed disk cache for OpenDSS solve summaries."""

from __future__ import annotations

from dss_grid.solve_cache import SolveCache


def test_solve_cache_round_trip(tmp_path) -> None:
    cache = SolveCache(tmp_path)
    key = cache.key(["deadbeef"], {"p": 50.0})
    assert cache.get(key) is None
    cache.put(key, {"min_pu": 0.98})
    assert cache.get(key) == {"min_pu": 0.98}
    # A fresh instance over the same directory also sees it (persisted to disk).
    reopened = SolveCache(tmp_path)
    assert reopened.get(key) == {"min_pu": 0.98}


def test_solve_cache_key_stable(tmp_path) -> None:
    cache = SolveCache(tmp_path, disabled=True)
    k1 = cache.key(["h1"], {"a": 1, "b": 2})
    k2 = cache.key(["h1"], {"b": 2, "a": 1})
    k3 = cache.key(["h2"], {"a": 1, "b": 2})
    assert k1 == k2
    assert k1 != k3


def test_solve_cache_disabled_no_op(tmp_path) -> None:
    cache = SolveCache(tmp_path, disabled=True)
    key = cache.key(["h1"], {"a": 1})
    cache.put(key, {"min_pu": 0.98})
    assert cache.get(key) is None
    assert list(tmp_path.iterdir()) == []
