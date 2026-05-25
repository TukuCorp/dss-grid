"""PV hosting-capacity sweep — NEW relative to the partner code.

For each penetration level, scales (or synthesizes) PVSystem injections,
re-solves, and counts violations. The hosting capacity is the highest
penetration at which all checks pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class HCSample:
    penetration_pct: float
    n_overvoltages: int
    n_undervoltages: int
    n_xfmr_overloads: int
    n_line_overloads: int
    min_pu_voltage: float
    max_pu_voltage: float
    converged: bool


def sweep(
    master_file: Path,
    penetrations_pct: list[float],
    synthesize_pv_if_missing: bool = True,
) -> list[HCSample]:
    """Run a PV penetration sweep and return one sample per level."""
    raise NotImplementedError("Phase 3 — see plans/2026-05-25_dss-grid-replication.md")


def hosting_capacity(samples: list[HCSample]) -> float:
    """Return the highest penetration_pct with no violations, else 0.0."""
    raise NotImplementedError("Phase 3")
