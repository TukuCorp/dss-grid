"""Golden end-to-end regression on the bundled synthetic feeder.

Pins the numeric outputs of the full snapshot + hosting-capacity pipeline on
``tests/fixtures/mini/Master.dss`` so that refactors (e.g. the reporting-package
split) that must not change behaviour are caught immediately.

Literals were captured on 2026-07-09 with opendssdirect.py on Windows/Python 3.12.
Scalars that carry solver noise are rounded (losses to 2 dp, p.u. voltages to
3 dp); integer counts and the converged flag are pinned exactly. If a future
OpenDSS wheel legitimately shifts a rounded value, update the literal here and
note the platform.

HC literals updated 2026-07-17: protection criterion fixed (the stub used to
flag every energized bus as a fault-current violation whenever interrupting
ratings were unknown, which pinned this fixture's hosting capacity at 0%
regardless of physics). With no ratings supplied, protection now defaults OFF
(0 violations everywhere) and the mini feeder is violation-free through the
whole swept ladder.

HC literals updated 2026-08-26 (v2.0.0, corrected conservative aggregation):
hosting_capacity_sg stays at the top of the ladder (100%). hosting_capacity_of
moves from 50% to **0.0** under the corrected S1 rule — on `min_load`
(load_mult=0.3) reverse flow already occurs at 50%, so that scenario's clean
prefix ends at 0 and the overall ICA-OF number is its value (the binding
scenario decides). The old 50% was the *peak* scenario's value surfaced by the
shipped max-across-scenarios bug; per-scenario: peak OF HC = 50, min_load = 0.
"""

from __future__ import annotations

from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"

pytest.importorskip("opendssdirect")

# Scenario list identical to the one the ``hca`` CLI command uses.
_SCENARIOS = [
    {"name": "peak", "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
]


def test_golden_snapshot_scalars() -> None:
    from dss_grid.solver import analyze_snapshot

    a = analyze_snapshot(MINI)
    r = a.result
    assert r.converged is True
    assert round(r.pct_losses, 2) == 0.70
    assert len(a.undervoltages) == 0
    assert len(a.overvoltages) == 0
    assert len(a.transformer_overloads) == 0
    assert len(a.line_overloads) == 0


def test_golden_hosting_capacity_sweep() -> None:
    from dss_grid.hosting_capacity import (
        hosting_capacity_of,
        hosting_capacity_sg,
        sweep,
    )

    samples = sweep(MINI, [0.0, 50.0, 100.0], scenarios=_SCENARIOS)
    # Two scenarios x three penetration levels.
    assert len(samples) == 6

    # Violation-free across the whole ladder now that protection defaults OFF
    # (no interrupting ratings supplied) instead of flagging every bus.
    assert hosting_capacity_sg(samples) == 100.0
    # Corrected conservative aggregation (v2.0.0): min_load reverse-flows at
    # 50%, so its clean prefix ends at 0 and it binds the overall ICA-OF value.
    assert hosting_capacity_of(samples) == 0.0

    peak = [s for s in samples if s.scenario == "peak"]
    assert [s.penetration_pct for s in peak] == [0.0, 50.0, 100.0]
    # Captured per-level minimum p.u. voltages for the peak scenario.
    assert [round(s.min_pu_voltage, 3) for s in peak] == [0.983, 0.987, 0.990]
    # Adding PV at the load bus is monotonically non-decreasing on min voltage.
    assert peak[-1].min_pu_voltage >= peak[0].min_pu_voltage
