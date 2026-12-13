"""PHASE-05 golden verification (v1.25.0).

The engine-port refactor must be provably value-preserving. These goldens were
captured on the pre-port code (TASK-05-01) and must still match after every
``_load_dss()`` call site was ported to ``DssSession``. Continuous solver
outputs compare with a tolerance (S1 field-kind split); discrete/ladder-quantized
values compare exactly. No golden literal in this repository may move.

Exception (v2.0.0, deliberate): ``controls_regulated_pre_port.json`` was
regenerated after the ``regulated`` fixture's source ``pu`` moved 1.0 -> 1.01
(DEC-003 of the 2026-08-26 plan) *and* the hosting-capacity aggregation was
corrected — both changes move the controls-comparison values by design, not by
refactor drift. The file name keeps its ``_pre_port`` suffix for history.

Exception (deliberate): ``locational_branched_pre_port.json`` was regenerated
after ``candidate_buses`` was fixed to convert OpenDSS's line-to-neutral
``Bus.kVBase()`` to line-to-line ``kV`` for 2- and 3-phase buses (previously
over-placing ~2.5x PV on 3-phase buses).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
GOLDEN = _FIXTURES / "golden"
MINI = _FIXTURES / "mini" / "Master.dss"
BRANCHED = _FIXTURES / "branched" / "Master.dss"
REGULATED = _FIXTURES / "regulated" / "Master.dss"


def _load(name: str) -> dict:
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


def _approx(a, b, rel=1e-6):
    return a == pytest.approx(b, rel=rel)


def test_exact_hc_branched_matches_golden() -> None:
    from dss_grid.hosting_capacity import exact_hosting_capacity

    golden = _load("exact_hc_branched_pre_port.json")
    hc = exact_hosting_capacity(BRANCHED, "end_b", 22.0, 3)
    assert _approx(hc, golden["hc_kva"])


def test_locational_branched_matches_golden() -> None:
    from dss_grid.hosting_capacity import locational_hosting_capacity

    golden = _load("locational_branched_pre_port.json")
    # The golden was captured peak-only; the v2.2.0 default scenario set added
    # min_load (ASM-007), so pass the legacy scenario set explicitly to keep
    # verifying engine-port value-neutrality of the same physical quantity.
    results = locational_hosting_capacity(
        BRANCHED, max_workers=2, scenarios=[{"name": "peak", "load_mult": 1.0}]
    )
    assert len(results) == len(golden)
    for r, g in zip(results, golden, strict=True):
        assert r.bus == g["bus"]
        assert _approx(r.hc_kva, g["hc_kva"])
        assert r.binding_criterion == g["binding_criterion"]


def test_controls_regulated_matches_golden() -> None:
    from dss_grid.hosting_capacity import controls_comparison

    golden = _load("controls_regulated_pre_port.json")
    result = controls_comparison(REGULATED)
    for key in golden:
        assert result.get(key) == golden[key], f"controls_comparison {key} moved"


def test_load_sweep_mini_matches_golden() -> None:
    from dataclasses import asdict

    from dss_grid.hosting_capacity import load_sweep

    golden = _load("load_sweep_mini_pre_port.json")
    results = [asdict(s) for s in load_sweep(MINI, [0.0, 0.1, 0.2])]
    assert len(results) == len(golden)
    for r, g in zip(results, golden, strict=True):
        for key in g:
            if key in {"min_pu_voltage", "max_pu_voltage", "losses_kw"}:
                assert _approx(r[key], g[key]), f"load_sweep {key} moved"
            else:
                assert r[key] == g[key], f"load_sweep {key} moved"


def test_timeseries_mini_matches_golden() -> None:
    from dataclasses import asdict

    from dss_grid.solver import solve_timeseries
    from tests._golden import assert_timeseries_match

    golden = _load("timeseries_mini_pre_port.json")
    results = [asdict(r) for r in solve_timeseries(MINI, n_steps=4)]
    # rel=1e-8 (not the 1e-9 default): total_power_kw drifts ~1.2e-9 relative
    # across platforms, just over 1e-9 (see test_phase04_criteria.py).
    assert_timeseries_match(results, golden, rel=1e-8)


def test_crosscheck_mini_matches_golden() -> None:
    from dataclasses import asdict

    from dss_grid.crosscheck import solve_pandapower

    golden = _load("crosscheck_mini_pre_port.json")
    result = asdict(solve_pandapower(MINI))
    assert result["converged"] == golden["converged"]
    assert _approx(result["max_abs_diff"], golden["max_abs_diff"])
    assert set(result["comparison"]) == set(golden["comparison"])
