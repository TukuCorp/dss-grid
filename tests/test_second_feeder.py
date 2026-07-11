"""PHASE-02 tests: the second (4.16 kV, 60 Hz) example feeder proves
StudyConfig.private_wire.voltage_bases_kv threads through the unified study
driver on a non-UDICO voltage base, and the REopt client's live poll loop is
bounded by a timeout.

See plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md PHASE-02.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FEEDER_4160 = Path("examples/feeder-4160/Master.dss")
STUDY_4160 = Path("examples/study-4160.yaml")

pytest.importorskip("opendssdirect")


def test_run_study_on_4160_feeder(tmp_path: Path) -> None:
    from dss_grid.config import load_study_config
    from dss_grid.studies import run_study

    cfg = load_study_config(STUDY_4160)
    cfg.output_dir = tmp_path
    cfg.private_wire.output_dir = tmp_path / "private-wire"

    report = run_study(cfg)
    assert report.exists()
    assert report.name == "STUDY_REPORT.md"

    root_meta = json.loads((tmp_path / "run_meta.json").read_text(encoding="utf-8"))
    assert "hc_sg_pct" in root_meta
    assert "hc_of_pct" in root_meta
    assert isinstance(root_meta["hc_sg_pct"], (int, float))
    assert isinstance(root_meta["hc_of_pct"], (int, float))

    pw_meta = json.loads(
        (tmp_path / "private-wire" / "run_meta.json").read_text(encoding="utf-8")
    )
    assert pw_meta["voltage_bases_kv"] == [4.16, 0.48]


def test_reopt_poll_timeout(tmp_path: Path) -> None:
    httpx = pytest.importorskip("httpx")

    from dss_grid.reopt_client import REoptClient

    class _FakeResponse:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def post(self, *args, **kwargs):
            return _FakeResponse({"run_uuid": "u1"})

        def get(self, *args, **kwargs):
            return _FakeResponse({"status": "running"})

    client = REoptClient(tmp_path, api_key="fake", poll_seconds=0.01, max_wait_seconds=0.05)

    original_client = httpx.Client
    httpx.Client = _FakeHttpxClient  # type: ignore[misc]
    try:
        with pytest.raises(TimeoutError):
            client.solve({"x": 1})
    finally:
        httpx.Client = original_client  # type: ignore[misc]
