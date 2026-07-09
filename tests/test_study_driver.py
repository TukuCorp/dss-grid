"""Tests for the unified study driver."""

from __future__ import annotations

from pathlib import Path

import pytest


def test_load_study_config() -> None:
    """load_study_config parses the example YAML."""
    from dss_grid.config import load_study_config

    example = Path("examples/study.yaml")
    if not example.exists():
        pytest.skip("examples/study.yaml not present")

    cfg = load_study_config(example)
    assert cfg.project_name == "Mini feeder study"
    assert cfg.master_file == Path("tests/fixtures/mini/Master.dss")
    assert cfg.private_wire is not None
    assert cfg.tea is not None


def test_run_study_produces_report(tmp_path: Path) -> None:
    """run_study produces a STUDY_REPORT.md."""
    from dss_grid.config import StudyConfig
    from dss_grid.studies import run_study

    mini = Path("tests/fixtures/mini/Master.dss")
    if not mini.exists():
        pytest.skip("mini feeder fixture not present")

    cfg = StudyConfig(
        project_name="test study",
        master_file=mini,
        output_dir=tmp_path,
    )
    report = run_study(cfg)
    assert report.exists()
    assert report.name == "STUDY_REPORT.md"
    text = report.read_text(encoding="utf-8")
    assert "Study Report" in text or "study report" in text.lower()
