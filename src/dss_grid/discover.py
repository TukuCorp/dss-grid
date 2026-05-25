"""Walk a directory tree and index OpenDSS feeders.

Discovers every ``Master.dss`` and infers a (station, feeder) hierarchy from
parent/child relationships among masters (matches the partner's layout where
``TuyHaStation3T/Master.dss`` redirects into ``475/Master.dss`` and
``477/Master.dss``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FeederRef:
    station: str
    feeder: str
    master_file: Path


def find_feeders(root: Path) -> list[FeederRef]:
    """Return every leaf feeder found under ``root``.

    A "leaf" is a directory containing both ``Master.dss`` and ``Loads.dss``
    (or ``Reactor.dss``, for switch-only feeders like the partner's 477).
    """
    raise NotImplementedError("Phase 2 — see plans/2026-05-25_dss-grid-replication.md")
