"""Backward-compatible façade over the :mod:`dss_grid.reporting` subpackage.

The reporting code used to live in this single 1,598-line module. It now lives in
``dss_grid.reporting.{csv,meta,figures,narrative,study}``. This module re-exports
the same public surface — plus the handful of private symbols that existing
callers and tests import directly (``_read_run_csvs``, ``_narrative``,
``_binding_from_rows``, the ``_fig_*`` builders, ``_controls_val``, the
``_count_*`` / ``_study_executive_summary`` helpers) — so no import site changed.

Legacy note (candidate 4): ``_binding_from_rows`` and the ``_count_*`` helpers
are now fallback-only — the reports read HCA headlines from the typed
``RunArtifacts`` bundle and reach these only for pre-bundle run directories
(CSV, no JSON). They are slated for removal together with the CSV fallback.
"""

from __future__ import annotations

from dss_grid.reporting.csv import (
    _RAW_ONLY_OUTPUTS,
    _controls_val,
    _read_run_csvs,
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
from dss_grid.reporting.figures import (
    _fig_breakeven_distance,
    _fig_controls,
    _fig_crosscheck,
    _fig_distance_scatter,
    _fig_hc_map,
    _fig_hca_curve,
    _fig_private_wire,
    _fig_sensitivity,
    _fig_smart_inverter,
    _fig_stochastic_hc,
    _fig_tea_dispatch_day,
    _fig_tea_metrics,
    _fig_tea_tornado,
    _fig_timeseries,
    _fig_violation_summary,
    _fig_voltage_hist,
    _fig_voltage_percentiles,
    write_chart_pngs,
    write_html_report,
)
from dss_grid.reporting.meta import write_run_meta
from dss_grid.reporting.narrative import _narrative, write_markdown_report
from dss_grid.reporting.study import (
    CRITERIA_CITATIONS,
    _binding_from_rows,
    _count_col,
    _count_rev,
    _render_smart_inverter_section,
    _study_executive_summary,
    format_capacity_kw,
    write_study_report,
)
from dss_grid.results import dump_result_json, write_manifest

__all__ = [
    "CRITERIA_CITATIONS",
    # Re-exported private helpers (imported directly by existing tests/callers).
    "_RAW_ONLY_OUTPUTS",
    "_binding_from_rows",
    "_controls_val",
    "_count_col",
    "_count_rev",
    "_fig_breakeven_distance",
    "_fig_controls",
    "_fig_crosscheck",
    "_fig_distance_scatter",
    "_fig_hc_map",
    "_fig_hca_curve",
    "_fig_private_wire",
    "_fig_sensitivity",
    "_fig_smart_inverter",
    "_fig_stochastic_hc",
    "_fig_tea_dispatch_day",
    "_fig_tea_metrics",
    "_fig_tea_tornado",
    "_fig_timeseries",
    "_fig_violation_summary",
    "_fig_voltage_hist",
    "_fig_voltage_percentiles",
    "_narrative",
    "_read_run_csvs",
    "_render_smart_inverter_section",
    "_study_executive_summary",
    "dump_result_json",
    "format_capacity_kw",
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
