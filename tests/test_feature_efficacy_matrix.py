"""PHASE-03 feature-efficacy matrix (v1.23.0).

Every feature that reports a *delta between two criteria evaluations* must have
a bundled fixture on which that delta is provably nonzero — otherwise the
feature's "measurement" is structurally a constant zero (the pre-PHASE-03 state:
every committed feeder was the same three-bus radial chain, so controls
comparison and smart-inverter uplift could never move). This matrix asserts each
delta-producing feature moves on its designated fixture.

ASM-004 resolution (2026-08-26 plan, PHASE-02): the volt-var smart-inverter
uplift on the re-tuned `reactive` fixture is now a measured +50.0 pp (plain
ICA-SG 100.0 vs volt-var 150.0). The earlier ``xfail(strict=True)`` was a
controller-tuning artifact — OpenDSS's default ``deltaQ_factor=0.7`` limit-cycles
the InvControl once it absorbs Q; damping it to 0.1 converges every case. See
the fixture header and tests/fixtures/README.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINI = _FIXTURES / "mini" / "Master.dss"
WEAK = _FIXTURES / "weak" / "Master.dss"
REGULATED = _FIXTURES / "regulated" / "Master.dss"
BRANCHED = _FIXTURES / "branched" / "Master.dss"
REACTIVE = _FIXTURES / "reactive" / "Master.dss"


@dataclass(frozen=True)
class FeatureCase:
    """One delta-producing feature and the fixture on which it must move."""

    name: str
    fixture: Path
    run: Callable[[Path], float]
    min_abs_delta: float


def _controls_delta(master_file: Path) -> float:
    from dss_grid.hosting_capacity import controls_comparison

    return abs(controls_comparison(master_file)["delta_sg"])


def _smart_inverter_delta(master_file: Path) -> float:
    from dss_grid.hosting_capacity import smart_inverter_comparison

    return abs(
        smart_inverter_comparison(
            master_file,
            penetrations_pct=[0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0],
            mode="volt-var",
        )["delta_sg"]
    )


def _locational_spread(master_file: Path) -> float:
    from dss_grid.hosting_capacity import locational_hosting_capacity

    results = locational_hosting_capacity(master_file, max_workers=2)
    if len(results) < 2:
        return 0.0
    values = [r.hc_kva for r in results]
    return max(values) - min(values)


def _sensitivity_spread(master_file: Path) -> float:
    from dss_grid.hosting_capacity import sensitivity_sweep

    rows = sensitivity_sweep(master_file)
    base = next((r for r in rows if r["parameter"] == "base"), None)
    if base is None:
        return 0.0
    return max(abs(r["hc_sg_peak"] - base["hc_sg_peak"]) for r in rows)


FEATURE_EFFICACY_CASES: tuple[FeatureCase, ...] = (
    FeatureCase("controls", REGULATED, _controls_delta, min_abs_delta=1.0),
    FeatureCase(
        "smart_inverter",
        REACTIVE,
        _smart_inverter_delta,
        min_abs_delta=25.0,
    ),
    FeatureCase("locational_spread", BRANCHED, _locational_spread, min_abs_delta=100.0),
    FeatureCase("sensitivity", WEAK, _sensitivity_spread, min_abs_delta=1.0),
)


@pytest.mark.slow
@pytest.mark.parametrize(
    "case",
    FEATURE_EFFICACY_CASES,
    ids=[c.name for c in FEATURE_EFFICACY_CASES],
)
def test_every_feature_moves_its_own_number(case: FeatureCase) -> None:
    assert case.run(case.fixture) >= case.min_abs_delta, (
        f"feature {case.name!r} reported no delta >= {case.min_abs_delta} on "
        f"its designated fixture {case.fixture} — the feature is structurally "
        "zero and not falsifiable; tune the fixture per tests/fixtures/README.md"
    )


def test_locational_spread_is_strictly_nonuniform() -> None:
    """The branched fixture's far lateral must host strictly less than the near one."""
    from dss_grid.hosting_capacity import locational_hosting_capacity

    results = locational_hosting_capacity(BRANCHED, max_workers=2)
    by_bus = {r.bus: r.hc_kva for r in results}
    assert "end_a" in by_bus and "end_b" in by_bus
    assert len(set(by_bus.values())) >= 2, "per-bus HC is uniform on branched"
    assert by_bus["end_b"] < by_bus["end_a"], (
        f"far lateral end_b ({by_bus['end_b']:g}) must host less than near "
        f"lateral end_a ({by_bus['end_a']:g})"
    )
