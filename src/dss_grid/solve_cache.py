"""Content-addressed disk cache for OpenDSS solve summaries.

Used by :func:`dss_grid.hosting_capacity.stochastic_hosting_capacity` to skip
re-solving identical (model, penetration, bus-subset, bounds) combinations
across Monte-Carlo trials. Pure JSON on disk — no OpenDSS import, so this
module stays importable without the engine installed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

# Bump whenever the *semantics* of what a cached entry means change (e.g. a
# violation-check formula changes) so stale pre-change verdicts can never be
# served to a post-change caller. Not tied to ``dss_grid.__version__`` —
# most releases don't change check semantics, and keying on the package
# version would discard the entire cache (defeating its purpose for
# Monte-Carlo workloads) on every routine patch release.
# v3.3.0 (PHASE-04): the in-place trial protocol shares one circuit across
# trials and levels, so a cached verdict/sample converges to
# tolerance-slop-different continuous values than a pre-change entry stored
# under an identical key — bump to keep stale entries from being served.
CACHE_SCHEMA: str = "4"


class SolveCache:
    """One JSON file per cache key under ``cache_dir``.

    When ``disabled`` is True, :meth:`get` always returns ``None`` and
    :meth:`put` is a no-op — ``cache_dir`` is never created or written to.
    """

    def __init__(self, cache_dir: Path, *, disabled: bool = False) -> None:
        self.cache_dir = Path(cache_dir)
        self.disabled = disabled
        self.hits = 0
        if not self.disabled:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def key(self, input_hashes: list[str], params: dict[str, Any]) -> str:
        """Return a stable hex digest for ``(CACHE_SCHEMA, input_hashes, params)``.

        Order-independent in both arguments: ``input_hashes`` is sorted and
        ``params`` is serialized with ``sort_keys=True``. The schema version is
        folded into the digested payload, so a bump to :data:`CACHE_SCHEMA`
        invalidates every previously-cached entry.
        """
        payload = (
            f"{CACHE_SCHEMA}|"
            + ",".join(sorted(input_hashes))
            + "|"
            + json.dumps(params, sort_keys=True, default=str)
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        """Return the cached value for ``key``, or ``None`` on a miss."""
        if self.disabled:
            return None
        path = self._path(key)
        if not path.exists():
            return None
        self.hits += 1
        return dict(json.loads(path.read_text(encoding="utf-8")))

    def put(self, key: str, value: dict[str, Any]) -> None:
        """Persist ``value`` under ``key`` as JSON."""
        if self.disabled:
            return
        self._path(key).write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
