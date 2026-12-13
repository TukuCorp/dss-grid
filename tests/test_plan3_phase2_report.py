"""Plan 3, Phase 2 — Study-grade report skeleton with cited thresholds."""

from __future__ import annotations

from pathlib import Path

from dss_grid.reporter import CRITERIA_CITATIONS, write_study_report


def test_criteria_citations_has_all_criteria() -> None:
    expected = {
        "overvoltage",
        "undervoltage",
        "xfmr_overload",
        "line_overload",
        "flicker",
        "reverse_flow",
        "protection",
        "losses",
    }
    assert expected <= set(CRITERIA_CITATIONS)


def test_criteria_citations_contain_source_names() -> None:
    for name, citation in CRITERIA_CITATIONS.items():
        assert len(citation) > 10, f"{name} citation too short"
        assert any(src in citation for src in ("IEEE", "EPRI", "CA", "NREL", "IEC")), (
            f"{name} citation missing recognized source"
        )


def test_template_file_exists() -> None:
    p = Path(__file__).resolve().parents[1]
    template = p / "src" / "dss_grid" / "templates" / "report.md.j2"
    assert template.exists()


def test_write_study_report_creates_file(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    path = write_study_report(tmp_path)
    assert path.exists()
    assert path.name == "STUDY_REPORT.md"


def test_study_report_contains_all_sections(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    path = write_study_report(tmp_path)
    content = path.read_text()
    for section in (
        "Executive Summary",
        "Methodology",
        "Data Provenance",
        "Assumptions",
        "Criteria & Thresholds",
        "Per-Criterion Results",
        "Hosting Capacity",
        "Validation",
        "Sensitivity",
        "Limitations",
        "Recommendations",
        "References",
    ):
        assert section in content, f"missing section: {section}"


def test_study_report_contains_citations(tmp_path: Path, write_run_meta_json) -> None:
    write_run_meta_json()
    content = write_study_report(tmp_path).read_text()
    assert "IEEE 1547" in content
    assert "EPRI DRIVE" in content
