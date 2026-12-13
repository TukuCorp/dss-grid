"""Walk a directory tree and index OpenDSS feeders.

Discovers every ``Master.dss`` and classifies each as a *leaf feeder* (a
directory whose master is accompanied by load-bearing definitions) versus a
*station rollup* (a master that only stitches child feeders together). This
matches the partner's layout, where ``Station/Master.dss`` is a station
rollup and ``FeederA/Master.dss`` / ``FeederB/Master.dss`` are the leaf feeders, and it
generalises to NREL SMART-DS trees.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# A leaf feeder directory contains its own loads (or, for switch-only feeders
# like some switch-only feeders, a reactor definition) alongside its Master.dss.
_LEAF_MARKERS = {"loads.dss", "reactor.dss"}


@dataclass(frozen=True)
class FeederRef:
    station: str
    feeder: str
    master_file: Path


def _sibling_names_lower(directory: Path) -> set[str]:
    return {p.name.lower() for p in directory.iterdir() if p.is_file()}


def find_feeders(root: Path) -> list[FeederRef]:
    """Return every leaf feeder found under ``root``.

    A leaf is a directory containing ``Master.dss`` plus ``Loads.dss`` (or
    ``Reactor.dss``). The station label is the leaf directory's parent name and
    the feeder label is the leaf directory's own name. Results are sorted by
    (station, feeder) for stable, reproducible ordering.
    """
    root = Path(root)
    refs: list[FeederRef] = []
    for master in root.rglob("*.dss"):
        if master.name.lower() != "master.dss":
            continue
        directory = master.parent
        names = _sibling_names_lower(directory)
        if names & _LEAF_MARKERS:
            refs.append(
                FeederRef(
                    station=directory.parent.name,
                    feeder=directory.name,
                    master_file=master,
                )
            )
    return sorted(refs, key=lambda r: (r.station, r.feeder))
