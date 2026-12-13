"""Losses as the fifth NREL binding criterion (default off)."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

from dss_grid.criteria import Screen

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_losses_criterion_default_off() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(MINI, [0.0, 100.0])
    assert all(s.n_losses_violations == 0 for s in samples)
    assert all(s.total_violations == 0 for s in samples)


def test_losses_criterion_never_flags_with_huge_threshold() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(MINI, [0.0, 100.0], screen=Screen.defaults().merged(losses_max_increase_pct=1e9))
    assert all(s.n_losses_violations == 0 for s in samples)


def test_losses_criterion_flags_every_positive_loss_sample_at_zero_margin() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(
        MINI, [0.0, 100.0], screen=Screen.defaults().merged(losses_max_increase_pct=-100.0)
    )
    assert all(
        s.n_losses_violations == 1 for s in samples if s.losses_kw > 0
    )


def test_losses_criterion_included_in_total_violations() -> None:
    from dss_grid.hosting_capacity import sweep

    samples = sweep(
        MINI, [0.0, 100.0], screen=Screen.defaults().merged(losses_max_increase_pct=-100.0)
    )
    for s in samples:
        assert s.total_violations >= s.n_losses_violations


def test_losses_violation_actually_lowers_hosting_capacity_sg() -> None:
    """A losses violation must bind the headline ICA-SG number, not just be
    counted in ``total_violations`` without affecting the reported HC.

    ``losses_max_increase_pct=-100.0`` flags every sample with nonzero
    losses, so the only violation-free level (if any) is the ``0%``
    baseline — the mini feeder still has some loss at 0% PV, so every level
    is flagged and ICA-SG must be ``0.0``.
    """
    from dss_grid.hosting_capacity import hosting_capacity_sg, sweep

    samples = sweep(
        MINI,
        [0.0, 50.0, 100.0],
        screen=Screen.defaults().merged(losses_max_increase_pct=-100.0),
    )
    assert any(s.n_losses_violations == 1 for s in samples)
    assert hosting_capacity_sg(samples) == 0.0


def test_golden_mini_feeder_unaffected() -> None:
    """The losses criterion defaults off; the golden SG HC is unchanged.

    The ICA-OF golden moved from 50% to 0.0 with the corrected conservative
    aggregation (v2.0.0): on ``min_load`` reverse flow already occurs at 50%,
    so that scenario's clean prefix ends at 0 and it binds the overall value.
    """
    from dss_grid.hosting_capacity import hosting_capacity_of, hosting_capacity_sg, sweep

    scenarios = [
        {"name": "peak", "load_mult": 1.0},
        {"name": "min_load", "load_mult": 0.3},
    ]
    samples = sweep(MINI, [0.0, 50.0, 100.0], scenarios=scenarios)
    assert hosting_capacity_sg(samples) == 100.0
    assert hosting_capacity_of(samples) == 0.0


def test_study_config_accepts_losses_field(tmp_path) -> None:
    from dss_grid.config import StudyConfig

    cfg = StudyConfig(master_file=MINI, output_dir=tmp_path, losses_max_increase_pct=5.0)
    assert cfg.losses_max_increase_pct == 5.0


def test_run_study_threads_losses_max_increase_pct(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """``run_study`` must pass ``losses_max_increase_pct`` through to ``sweep()``.

    Only ``sweep`` is faked (capturing its kwargs); ``analyze_snapshot`` runs
    for real against the mini feeder so the rest of ``run_study`` (snapshot
    CSVs, report) sees well-formed data.
    """
    from dss_grid import studies
    from dss_grid.config import StudyConfig

    captured: dict = {}

    def fake_sweep(*args, **kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr("dss_grid.hosting_capacity.sweep", fake_sweep)

    cfg = StudyConfig(master_file=MINI, output_dir=tmp_path, losses_max_increase_pct=5.0)
    studies.run_study(cfg)

    assert captured["screen"].losses_max_increase_pct == 5.0
