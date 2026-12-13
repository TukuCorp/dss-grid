"""Study report integration: conditional validation/protection/stochastic sections.

Each section is appended to STUDY_REPORT.md only when its source artifact
(validation.json / protection.csv / stochastic.json) exists in the run
directory — existing report content and section order must stay untouched.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dss_grid.reporter import write_study_report


def test_validation_section_present_when_file_exists(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    payload = {
        "metrics": {
            "n_buses": 10,
            "voltage_rmse_pu": 0.0,
            "voltage_max_abs_err_pu": 0.0,
            "violation_jaccard": 1.0,
            "xfmr_loading_max_abs_err_pu": 0.0,
            "line_loading_max_abs_err_pu": 0.0,
            "summary_loss_rel_err": 0.0,
        },
        "passed": True,
        "tolerances": {
            "voltage_rmse_pu": 1e-3,
            "voltage_max_abs_err_pu": 5e-3,
            "violation_jaccard": 1.0,
            "xfmr_loading_max_abs_err_pu": 5e-3,
            "line_loading_max_abs_err_pu": 5e-3,
            "summary_loss_rel_err": 1e-2,
        },
    }
    (tmp_path / "validation.json").write_text(json.dumps(payload), encoding="utf-8")

    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "Replication validation" in content
    assert "PASS" in content


def test_validation_section_absent_when_file_missing(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "Replication validation" not in content


def test_protection_section_present_when_csv_exists(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    csv_text = (
        "Bus,Baseline Isc (kA),Max-penetration Isc (kA),Delta (kA),Rating (kA),Flagged\n"
        "busA,1.0,5.0,4.0,4.0,True\n"
        "busB,2.0,2.1,0.1,,False\n"
    )
    (tmp_path / "protection.csv").write_text(csv_text, encoding="utf-8")

    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "Protection impact" in content
    assert "busA" in content
    assert "1 flagged" in content


def test_protection_section_absent_when_csv_missing(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "Protection impact" not in content


@pytest.mark.slow
def test_stochastic_section_present_when_json_exists(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    envelope = {
        "schema_version": "1.0",
        "kind": "stochastic",
        "result": {
            "penetrations_pct": [0.0, 50.0],
            "n_trials": 4,
            "seed": 0,
            "p10_pct": 0.0,
            "p50_pct": 50.0,
            "p90_pct": 50.0,
            "trial_hc_pct": [0.0, 50.0, 50.0, 50.0],
        },
    }
    (tmp_path / "stochastic.json").write_text(json.dumps(envelope), encoding="utf-8")

    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "Hosting-capacity uncertainty" in content
    assert "P50=50" in content


def test_stochastic_section_absent_when_json_missing(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "Hosting-capacity uncertainty" not in content


def test_existing_sections_unaffected_by_new_artifacts(
    tmp_path: Path, write_run_meta_json
) -> None:
    """Adding the three new artifacts must not disturb the existing report skeleton."""
    write_run_meta_json()
    (tmp_path / "validation.json").write_text(
        json.dumps({"metrics": {"n_buses": 1}, "passed": True, "tolerances": {}}),
        encoding="utf-8",
    )
    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    for section in (
        "Executive Summary",
        "Methodology",
        "Data Provenance",
        "Hosting Capacity",
        "Recommendations",
        "References",
    ):
        assert section in content, f"missing section: {section}"


def test_criterion_status_wording_without_manifest(
    tmp_path: Path, write_run_meta_json
) -> None:
    """No manifest.json (or a manifest with no ratings/losses config) — both
    criteria must read as inactive, and the pre-v1.6.0 'rating unknown'
    wording must never appear.
    """
    write_run_meta_json()
    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "none supplied — protection criterion inactive (no buses flagged)" in content
    assert "not configured — losses criterion inactive" in content
    assert "rating unknown" not in content


def test_criterion_status_wording_with_ratings_and_losses_configured(
    tmp_path: Path, write_run_meta_json
) -> None:
    write_run_meta_json()
    manifest = {
        "schema_version": "1.0",
        "command": "study",
        "config": {
            "interrupting_ratings": {"src": 10.0},
            "losses_max_increase_pct": 5.0,
        },
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    content = write_study_report(tmp_path).read_text(encoding="utf-8")
    assert "1 device rating(s) supplied; protection criterion active" in content
    assert "by more than 5.0%" in content
