"""OpenDSS solve wrapper (snapshot + timeseries) with optional pandapower cross-check."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class SolveResult:
    converged: bool
    total_power_kw: float
    losses_kw: float
    pct_losses: float


def solve_snapshot(master_file: Path) -> SolveResult:
    """Redirect ``master_file`` and run a single-time-step Solve."""
    raise NotImplementedError("Phase 1 — port from ref/.../ip_feeder.py:111-125")


def solve_timeseries(master_file: Path, n_steps: int) -> list[SolveResult]:
    """Iterate the OpenDSS solution ``n_steps`` times."""
    raise NotImplementedError("Phase 6+ — see plans/")


def solve_pandapower(master_file: Path) -> SolveResult:
    """Convert via ditto, run pandapower NR power flow, return matching result."""
    raise NotImplementedError("Phase 6 — pandapower cross-check")
