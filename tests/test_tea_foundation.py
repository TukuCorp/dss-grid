import json

import pytest

from dss_grid.config import load_tea_config
from dss_grid.reopt_client import FixtureMissingError, REoptClient, request_hash
from dss_grid.tea import build_8760_profiles


def test_config_and_profiles() -> None:
    cfg = load_tea_config({"discount_rate": 0.08})
    assert cfg.discount_rate == 0.08
    load, pv = build_8760_profiles([1.0] * 24, [0.0] * 6 + [1.0] * 12 + [0.0] * 6)
    assert len(load) == len(pv) == 8760
    assert sum(load) == pytest.approx(24 * 365)
    assert sum(pv) == pytest.approx(12 * 365)
    assert min(load + pv) >= 0


def test_client_cache_hash_and_offline(tmp_path) -> None:
    calls = 0

    def fake(payload):
        nonlocal calls
        calls += 1
        return {"status": "optimal", "echo": payload}

    payload = {"b": 2, "a": 1}
    assert request_hash(payload) == request_hash({"a": 1, "b": 2})
    client = REoptClient(tmp_path, transport=fake)
    assert client.solve(payload) == client.solve(payload)
    assert calls == 1
    assert json.loads(next(tmp_path.glob("*.json")).read_text())["status"] == "optimal"
    with pytest.raises(FixtureMissingError, match="No REopt fixture"):
        REoptClient(tmp_path).solve({"missing": True})
