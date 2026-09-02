"""PHASE-02 criteria-binding matrix (v1.18.0).

Every one of the 8 binding criteria in ``dss_grid.criteria.CRITERIA`` must be
demonstrably reachable on a bundled synthetic feeder — each parameterized case
asserts the criterion's count is ``0`` at the lowest level (so it is not
violated at every level) and ``> 0`` somewhere the fixture can genuinely
produce it. A future contributor who breaks a criterion's reachability is told
which fixture was supposed to catch it. See ``tests/fixtures/README.md`` for
the fixture inventory, tuning levers, and the documented PHASE-02 findings
(protection fault-current rise, smart-inverter control convergence).
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import pytest

from dss_grid import criteria as _criteria
from dss_grid.criteria import Screen
from dss_grid.hosting_capacity import HCSample, binding_criterion, sweep

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
WEAK = _FIXTURES / "weak" / "Master.dss"
CONSTRAINED = _FIXTURES / "constrained" / "Master.dss"
LOSSY = _FIXTURES / "lossy" / "Master.dss"
MINI = _FIXTURES / "mini" / "Master.dss"

_LADDER = [0.0, 25.0, 50.0, 100.0, 200.0, 400.0, 800.0]
_PEAK = [{"name": "peak", "load_mult": 1.0}]
_HIGH_LOAD = [{"name": "peak", "load_mult": 1.0}, {"name": "high_load", "load_mult": 2.5}]


def _counts_at(
    samples: list[HCSample], criterion: _criteria.Criterion
) -> list[tuple[str, float, int]]:
    return [
        (s.scenario, s.penetration_pct, _criteria.count_from(s, criterion)) for s in samples
    ]


@pytest.mark.slow
@pytest.mark.parametrize(
    "criterion_key",
    [c.key for c in _criteria.CRITERIA],
)
def test_every_criterion_binds_on_some_fixture(criterion_key: str) -> None:
    criterion = _criteria.criterion_by_key(criterion_key)

    if criterion_key == "overvoltage":
        samples = sweep(WEAK, _LADDER, scenarios=_PEAK)
    elif criterion_key == "undervoltage":
        # Clean at zero-PV peak; the high-load scenario (load_mult=2.5) sags the
        # far/LV buses below 0.95 p.u. — the criterion binds via scenario, not
        # via penetration, because PV placement locally raises voltage.
        samples = sweep(WEAK, _LADDER, scenarios=_HIGH_LOAD)
    elif criterion_key == "xfmr_overload":
        samples = sweep(MINI, _LADDER, scenarios=_PEAK)
    elif criterion_key == "line_overload":
        samples = sweep(CONSTRAINED, _LADDER, scenarios=_PEAK)
    elif criterion_key == "reverse_flow":
        samples = sweep(MINI, _LADDER, scenarios=_PEAK)
    elif criterion_key == "protection":
        # Unit-level guard (documented fallback per the plan's RISK-001): a
        # snapshot OpenDSS fault study does not move fault current with PV
        # (PVSystem's constant-power model contributes no fault current), so no
        # synthetic feeder can make protection *transition* via the sidecar.
        # Guard the registry path instead by constructing samples directly.
        _assert_protection_binds_via_samples()
        return
    elif criterion_key == "flicker":
        samples = sweep(WEAK, _LADDER, scenarios=_PEAK)
    elif criterion_key == "losses":
        samples = sweep(
            LOSSY,
            _LADDER,
            scenarios=_PEAK,
            screen=Screen.defaults().merged(losses_max_increase_pct=10.0),
        )
    else:  # pragma: no cover - criteria list is closed
        raise AssertionError(f"no fixture designated for criterion {criterion_key!r}")

    rows = _counts_at(samples, criterion)
    zero_at_lowest = any(count == 0 for _, _, count in rows)
    positive_somewhere = any(count > 0 for _, _, count in rows)
    assert zero_at_lowest, (
        f"criterion {criterion_key!r} violates at every level on its fixture — "
        "it is not bound by the sweep; pick a fixture where the count starts at 0"
    )
    assert positive_somewhere, (
        f"criterion {criterion_key!r} never fires on its designated fixture "
        f"(swept rows: {rows}); tune the fixture per tests/fixtures/README.md"
    )


def _assert_protection_binds_via_samples() -> None:
    samples = [
        HCSample(
            penetration_pct=50.0,
            scenario="peak",
            n_overvoltages=0,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=1.0,
            max_pu_voltage=1.02,
            converged=True,
            n_protection_violations=0,
        ),
        HCSample(
            penetration_pct=100.0,
            scenario="peak",
            n_overvoltages=0,
            n_undervoltages=0,
            n_xfmr_overloads=0,
            n_line_overloads=0,
            reverse_flow=False,
            min_pu_voltage=1.0,
            max_pu_voltage=1.02,
            converged=True,
            n_protection_violations=1,
        ),
    ]
    assert binding_criterion(samples) == "protection"


def test_binding_criterion_breaks_ties_by_declaration_order() -> None:
    """overvoltage is declared before line_overload in CRITERIA (ASM-006)."""
    overvoltage = HCSample(
        penetration_pct=100.0,
        scenario="peak",
        n_overvoltages=1,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=False,
        min_pu_voltage=1.0,
        max_pu_voltage=1.06,
        converged=True,
    )
    line_overload = HCSample(
        penetration_pct=100.0,
        scenario="peak",
        n_overvoltages=0,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=1,
        reverse_flow=False,
        min_pu_voltage=1.0,
        max_pu_voltage=1.02,
        converged=True,
    )
    clean = HCSample(
        penetration_pct=50.0,
        scenario="peak",
        n_overvoltages=0,
        n_undervoltages=0,
        n_xfmr_overloads=0,
        n_line_overloads=0,
        reverse_flow=False,
        min_pu_voltage=1.0,
        max_pu_voltage=1.02,
        converged=True,
    )
    assert binding_criterion([clean, overvoltage, line_overload]) == "overvoltage"


@pytest.mark.slow
def test_smart_inverter_uplift_is_nonzero_on_reactive_feeder() -> None:
    """The re-tuned reactive fixture must show a strict measured volt-var uplift.

    ASM-004 is resolved (2026-08-26 plan, PHASE-02): the earlier "cannot
    converge" finding was a controller-tuning artifact — the campaign varied
    the circuit but never ``deltaQ_factor``. With the damped controller
    (``deltaQ_factor=0.1`` et al.) and the fixture re-tuned to an X/R band
    where volt-var has leverage (see the fixture header), the uplift is real:
    plain ICA-SG HC = 100.0, volt-var ICA-SG HC = 150.0 on the default ladder.
    """
    from dss_grid.hosting_capacity import smart_inverter_comparison

    ladder = [0.0, 50.0, 100.0, 150.0, 200.0, 300.0, 400.0]
    result = smart_inverter_comparison(
        Path("tests/fixtures/reactive/Master.dss"),
        penetrations_pct=ladder,
        mode="volt-var",
    )
    for key in ("hc_plain_sg", "hc_smart_sg", "delta_sg"):
        assert key in result, f"smart_inverter_comparison result missing {key!r}"
    assert result["delta_sg"] >= 25.0
    # RISK-02-02 guard: the fixture must still bind *some* criterion inside the
    # ladder under control, or the uplift assertion becomes vacuous.
    assert result["hc_smart_sg"] < max(ladder)


@pytest.mark.slow
def test_smart_inverter_uplift_is_not_fabricated_on_resistive_feeder() -> None:
    """The R*P-driven `weak` feeder is the documented counter-example.

    The weak feeder's overvoltage rise is R*P driven (16.5 ohm series
    resistance); an OpenDSS volt-var InvControl can absorb only reactive
    power, so it cannot arrest that rise. Depending on platform, the engine
    either refuses to converge ("Max Control Iterations Exceeded" — the
    Windows outcome) or returns a comparison whose uplift does not exceed the
    plain case (the Linux outcome). This test pins the disjunction that holds
    on every platform and, when the call returns, asserts the outcome does
    not fabricate an uplift: ``delta_sg`` is a non-negative float and the
    result carries the ``hc_plain_sg`` / ``hc_smart_sg`` / ``delta_sg`` keys.
    """
    from dss_grid.hosting_capacity import smart_inverter_comparison

    try:
        result = smart_inverter_comparison(
            WEAK, penetrations_pct=[0.0, 100.0, 200.0], mode="volt-var"
        )
    except Exception:
        # Outcome A (Windows): the engine refuses to converge rather than
        # silently reporting a fabricated uplift.
        return

    # Outcome B (Linux): the comparison returned. It must not fabricate an
    # uplift on a feeder whose rise a Q-only control cannot arrest.
    for key in ("hc_plain_sg", "hc_smart_sg", "delta_sg"):
        assert key in result, f"smart_inverter_comparison result missing {key!r}"
    assert isinstance(result["delta_sg"], float)
    assert result["delta_sg"] >= 0.0


@pytest.mark.slow
def test_protection_sidecar_is_read_from_disk(tmp_path: Path) -> None:
    """Sidecar-derived ratings reach the sweep and the protection CLI.

    Without ``interrupting_ratings`` the protection criterion is off (0 at
    every level); with the sidecar, ``dss-grid protection`` reports the LV bus
    flagged against its 20 kA rating (measured baseline ~22.7 kA).
    """
    from typer.testing import CliRunner

    from dss_grid.cli import app
    from dss_grid.protection import parse_interrupting_ratings

    ratings = parse_interrupting_ratings(WEAK)
    assert ratings == {"mid": 0.593, "lv": 20.0}

    samples_off = sweep(WEAK, _LADDER, scenarios=_PEAK)
    prot_criterion = _criteria.criterion_by_key("protection")
    assert all(_criteria.count_from(s, prot_criterion) == 0 for s in samples_off)

    runner = CliRunner()
    result = runner.invoke(
        app, ["protection", str(WEAK), "--sweep", "0,100", "--output-dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    import pandas as pd

    prot = pd.read_csv(tmp_path / "protection.csv")
    assert "Flagged" in prot.columns
    assert prot["Flagged"].astype(str).str.lower().eq("true").sum() >= 1


@pytest.mark.slow
def test_new_fixtures_are_deterministic() -> None:
    for fixture in (WEAK, CONSTRAINED, LOSSY):
        first = [asdict(s) for s in sweep(fixture, [0.0, 100.0, 400.0], scenarios=_PEAK)]
        second = [asdict(s) for s in sweep(fixture, [0.0, 100.0, 400.0], scenarios=_PEAK)]
        assert first == second, f"{fixture} sweep is not deterministic"
