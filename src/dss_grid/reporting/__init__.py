"""Reporting subpackage: CSV writers, Plotly figures, markdown + study reports.

Decomposed out of the former 1,598-line ``dss_grid.reporter`` monolith. The old
module path ``dss_grid.reporter`` is preserved as a thin re-export façade for
backward compatibility, so external callers and tests keep working unchanged.

Layout:
- ``csv``       — partner-compatible CSV writers + the run-directory CSV loader
- ``meta``      — ``run_meta.json`` provenance writer
- ``figures``   — Plotly figure builders + HTML dashboard + slide-PNG export
- ``narrative`` — markdown run report + deterministic prose
- ``study``     — study-grade ``STUDY_REPORT.md`` + cited criteria
"""

from __future__ import annotations

from dss_grid.reporting.csv import (
    write_controls_comparison_csv,
    write_hca_csv,
    write_locational_hca_csv,
    write_protection_csv,
    write_sensitivity_csv,
    write_smart_inverter_csv,
    write_snapshot_csvs,
    write_stochastic_csv,
    write_timeseries_csv,
)
from dss_grid.reporting.figures import write_chart_pngs, write_html_report
from dss_grid.reporting.meta import write_run_meta
from dss_grid.reporting.narrative import write_markdown_report
from dss_grid.reporting.study import CRITERIA_CITATIONS, write_study_report
from dss_grid.results import dump_result_json, write_manifest

__all__ = [
    "CRITERIA_CITATIONS",
    "dump_result_json",
    "write_chart_pngs",
    "write_controls_comparison_csv",
    "write_hca_csv",
    "write_html_report",
    "write_locational_hca_csv",
    "write_manifest",
    "write_markdown_report",
    "write_protection_csv",
    "write_run_meta",
    "write_sensitivity_csv",
    "write_smart_inverter_csv",
    "write_snapshot_csvs",
    "write_stochastic_csv",
    "write_study_report",
    "write_timeseries_csv",
]
