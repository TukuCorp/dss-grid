"""PHASE-03 feature-efficacy matrix (v1.23.0).

Every feature that reports a *delta between two criteria evaluations* must have
a bundled fixture on which that delta is provably nonzero — otherwise the
feature's "measurement" is structurally a constant zero (the pre-PHASE-03 state:
every committed feeder was the same three-bus radial chain, so controls
comparison and smart-inverter uplift could never move). This matrix asserts each
delta-producing feature moves on its designated fixture.

The one exception is documented and deliberate (ASM-004 of the 2026-08-16
shipping-integrity plan): the X-dominated `reactive` fixture's volt-var
smart-inverter uplift is marked ``xfail(strict=True)`` because every tuning
attempt made the OpenDSS InvControl either fail to converge once it absorbed
reactive power, or (when absorption was too gentle to oscillate) produce no
measurable delta. See tests/fixtures/README.md. ``strict=True`` means the case
fails loudly the day a stable volt-var operating point is found here.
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
            master_file, penetrations_pct=[0.0, 100.0, 200.0], mode="volt-var"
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
        min_abs_delta=1.0,
    ),
    FeatureCase("locational_spread", BRANCHED, _locational_spread, min_abs_delta=100.0),
    FeatureCase("sensitivity", WEAK, _sensitivity_spread, min_abs_delta=1.0),
)

# The volt-var uplift on the X-dominated reactive feeder is the ASM-004 measured
# gap (see the module docstring and tests/fixtures/README.md).
_REACTIVE_XFAIL = pytest.mark.xfail(
    strict=True,
    reason="OpenDSS volt-var InvControl fails to converge once it absorbs "
    "reactive power on the X-dominated reactive feeder; no tuning produced a "
    "stable nonzero delta (ASM-004) — see tests/fixtures/README.md",
)


@pytest.mark.slow
@pytest.mark.parametrize(
    "case",
    [
        pytest.param(c, marks=_REACTIVE_XFAIL if c.name == "smart_inverter" else ())
        for c in FEATURE_EFFICACY_CASES
    ],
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
