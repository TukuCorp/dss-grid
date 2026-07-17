"""PHASE-02 — measured validation artifact (``dss_grid.validation``)."""

from __future__ import annotations

from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
FINGERPRINT = Path(__file__).resolve().parent / "fixtures" / "validation" / "udico_fingerprint.json"
FINGERPRINT_477 = (
    Path(__file__).resolve().parent / "fixtures" / "validation" / "udico_fingerprint_477.json"
)
REF_ROOT = (
    Path(__file__).resolve().parents[1]
    / "ref"
    / "UDICO Hosting Capacity Analysis"
    / "opendss"
    / "22kVPowerNetwork"
    / "TuyHaStation3T"
)


def _write_voltage_csv(path: Path, rows: list[tuple[str, float]]) -> None:
    import pandas as pd

    df = pd.DataFrame(
        [{"Bus": b, "OpenDSS Value (p.u.)": v} for b, v in rows],
        columns=["Bus", "OpenDSS Value (p.u.)"],
    )
    df.to_csv(path, index=False)


def _write_empty_loading_csvs(directory: Path) -> None:
    import pandas as pd

    for fname in ("peak_under_voltages.csv", "peak_over_voltages.csv"):
        pd.DataFrame(columns=["Bus", "OpenDSS Value (p.u.)"]).to_csv(directory / fname, index=False)
    for fname in ("peak_transformer_overloads.csv", "peak_line_overloads.csv"):
        pd.DataFrame(columns=["Name", "Loading (p.u.)"]).to_csv(directory / fname, index=False)


def _write_summary(directory: Path, losses_kw: float) -> None:
    with open(directory / "Summary_data.csv", "w", newline="") as fp:
        fp.write(
            "Total peak time real losses (kW),Total peak time circuit power (kW),"
            "Percentage peak time real losses\n"
        )
        fp.write(f"{losses_kw},1000.0,{losses_kw / 1000.0}\n")


def test_compare_snapshot_perfect_agreement(tmp_path: Path) -> None:
    from dss_grid.validation import DEFAULT_TOLERANCES, compare_snapshot

    computed = tmp_path / "computed"
    partner = tmp_path / "partner"
    computed.mkdir()
    partner.mkdir()

    rows = [("busA", 0.98), ("busB", 1.01)]
    for d in (computed, partner):
        _write_voltage_csv(d / "peak_voltages.csv", rows)
        _write_empty_loading_csvs(d)
        _write_summary(d, 5.0)

    metrics = compare_snapshot(computed, partner)

    assert metrics.voltage_rmse_pu == 0.0
    assert metrics.voltage_max_abs_err_pu == 0.0
    assert metrics.violation_jaccard == 1.0
    assert metrics.summary_loss_rel_err == 0.0
    assert metrics.passes(DEFAULT_TOLERANCES) is True


def test_compare_snapshot_detects_voltage_error(tmp_path: Path) -> None:
    from dss_grid.validation import DEFAULT_TOLERANCES, compare_snapshot

    computed = tmp_path / "computed"
    partner = tmp_path / "partner"
    computed.mkdir()
    partner.mkdir()

    _write_voltage_csv(computed / "peak_voltages.csv", [("busA", 0.99)])
    _write_voltage_csv(partner / "peak_voltages.csv", [("busA", 0.98)])
    for d in (computed, partner):
        _write_empty_loading_csvs(d)
        _write_summary(d, 5.0)

    metrics = compare_snapshot(computed, partner)

    assert metrics.voltage_max_abs_err_pu == pytest.approx(0.01)
    assert metrics.passes(DEFAULT_TOLERANCES) is False


def test_validate_writes_artifacts(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot
    from dss_grid.validation import validate

    partner_dir = tmp_path / "partner"
    analysis = analyze_snapshot(MINI)
    write_snapshot_csvs(partner_dir, analysis)

    result = validate(MINI, partner_dir, tmp_path / "out")

    assert (tmp_path / "out" / "validation.json").exists()
    assert (tmp_path / "out" / "VALIDATION.md").exists()
    assert (tmp_path / "out" / "manifest.json").exists()
    assert result["passed"] is True


def test_fingerprint_round_trip(tmp_path: Path) -> None:
    from dss_grid.validation import ValidationMetrics, check_fingerprint, write_fingerprint

    metrics = ValidationMetrics(
        n_buses=10,
        voltage_rmse_pu=0.0001,
        voltage_max_abs_err_pu=0.0005,
        violation_jaccard=1.0,
        xfmr_loading_max_abs_err_pu=0.0,
        line_loading_max_abs_err_pu=0.0,
        summary_loss_rel_err=0.0,
    )
    fp_path = tmp_path / "fp.json"
    write_fingerprint(metrics, tmp_path, fp_path)

    assert check_fingerprint(metrics, fp_path) is True

    different = ValidationMetrics(
        n_buses=10,
        voltage_rmse_pu=0.5,
        voltage_max_abs_err_pu=0.0005,
        violation_jaccard=1.0,
        xfmr_loading_max_abs_err_pu=0.0,
        line_loading_max_abs_err_pu=0.0,
        summary_loss_rel_err=0.0,
    )
    assert check_fingerprint(different, fp_path) is False


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present (git-ignored)")
@pytest.mark.skipif(not FINGERPRINT.exists(), reason="udico_fingerprint.json not committed")
def test_udico_fingerprint_regression(tmp_path: Path) -> None:
    from dss_grid.validation import ValidationMetrics, check_fingerprint, validate

    partner_dir = REF_ROOT / "475" / "analysis"
    master = REF_ROOT / "475" / "Master.dss"
    result = validate(master, partner_dir, tmp_path / "validate-475")
    metrics = ValidationMetrics(**result["metrics"])

    assert check_fingerprint(metrics, FINGERPRINT) is True
    assert result["passed"] is True


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present (git-ignored)")
@pytest.mark.skipif(not FINGERPRINT_477.exists(), reason="udico_fingerprint_477.json not committed")
def test_udico_fingerprint_477_regression(tmp_path: Path) -> None:
    from dss_grid.validation import ValidationMetrics, check_fingerprint, validate

    partner_dir = REF_ROOT / "477" / "analysis"
    master = REF_ROOT / "477" / "Master.dss"
    result = validate(master, partner_dir, tmp_path / "validate-477")
    metrics = ValidationMetrics(**result["metrics"])

    assert check_fingerprint(metrics, FINGERPRINT_477) is True
    assert result["passed"] is True
