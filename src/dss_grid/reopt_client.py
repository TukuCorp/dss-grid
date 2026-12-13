"""REopt v3 client with deterministic request hashing and offline fixture replay."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

API_URL = "https://developer.nrel.gov/api/reopt/v3/job/"


class FixtureMissingError(RuntimeError):
    """Raised when offline replay has no matching cached response."""


def _default_seed_dir() -> Path:
    """The repo's committed REopt fixtures, packaged-first.

    Returns ``src/dss_grid/data/reopt/`` (shipped inside the wheel hatchling
    builds, so ``dss-grid tea --scenario all`` replays offline from an
    installed wheel) when it exists, and the source-checkout path
    ``<repo>/tests/fixtures/reopt`` otherwise.
    """
    packaged = Path(__file__).resolve().parent / "data" / "reopt"
    if packaged.is_dir():
        return packaged
    return Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "reopt"


def request_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


class REoptClient:
    def __init__(
        self,
        cache_dir: Path,
        *,
        api_key: str | None = None,
        transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        poll_seconds: float = 2.0,
        max_wait_seconds: float = 600.0,
        seed_dir: Path | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.api_key = api_key or os.getenv("NREL_API_KEY")
        self.transport = transport
        self.poll_seconds = poll_seconds
        self.max_wait_seconds = max_wait_seconds
        self.cache_hits = 0
        # Read-only source of committed offline responses (the packaged
        # ``src/dss_grid/data/reopt/`` via :func:`_default_seed_dir`),
        # consulted after a cache miss and before raising FixtureMissingError.
        # Seeded by ``seed_fixture_cache`` so a clean checkout replays the
        # canonical scenario payloads without ever touching the network.
        self.seed_dir = Path(seed_dir) if seed_dir is not None else _default_seed_dir()

    def solve(self, payload: dict[str, Any]) -> dict[str, Any]:
        key = request_hash(payload)
        cache = self.cache_dir / f"{key}.json"
        if cache.exists():
            self.cache_hits += 1
            return json.loads(cache.read_text(encoding="utf-8"))
        if self.transport is not None:
            response = self.transport(payload)
        elif not self.api_key:
            seed = self.seed_dir / f"{key}.json"
            if seed.exists():
                self.cache_hits += 1
                return json.loads(seed.read_text(encoding="utf-8"))
            raise FixtureMissingError(
                f"No REopt fixture for request {key}; expected {cache}. "
                "Fixture-replay mode never makes network calls."
            )
        else:
            response = self._live_solve(payload)
        cache.write_text(json.dumps(response, indent=2, sort_keys=True), encoding="utf-8")
        return response

    def solve_many(self, payloads: list[dict[str, Any]], workers: int = 4) -> list[dict[str, Any]]:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(self.solve, payloads))

    def _live_solve(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            import httpx
        except ImportError as exc:
            raise RuntimeError("Install dss-grid[tea] for live REopt access") from exc
        with httpx.Client(timeout=60) as client:
            posted = client.post(API_URL, params={"api_key": self.api_key}, json=payload)
            posted.raise_for_status()
            run_uuid = posted.json()["run_uuid"]
            start = time.monotonic()
            while True:
                result = client.get(
                    f"{API_URL}{run_uuid}/results/", params={"api_key": self.api_key}
                )
                result.raise_for_status()
                body = result.json()
                status = str(body.get("status", "")).lower()
                if status in {"optimal", "error", "timed-out", "timed_out"}:
                    if status != "optimal":
                        raise RuntimeError(
                            f"REopt run {run_uuid} ended with status {status}: {body}"
                        )
                    return body
                if time.monotonic() - start > self.max_wait_seconds:
                    raise TimeoutError(
                        f"REopt run {run_uuid} exceeded {self.max_wait_seconds}s"
                    )
                time.sleep(self.poll_seconds)
