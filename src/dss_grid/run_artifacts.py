"""The Run directory's shape, owned by one module instead of six.

A run directory is an interface: ~23 filenames, each with a column layout,
written by ``reporting/csv.py``, ``results.py`` and ``run_context.py``, and
read back independently by ``reporting/figures.py``, ``reporting/study.py``,
``reporting/narrative.py``, ``runs_registry.py`` and ``tea.py``. Nothing
declared it. ``_read_run_csvs`` hard-coded 18 names; ``study.py`` built five
more paths by hand; ``runs_registry`` knew three. Renaming an artifact meant
six edits in six modules and produced no error at import time — the readers
just silently stopped finding the file.

:class:`RunArtifacts` is that declaration. :data:`ARTIFACTS` names every
artifact a run can contain, and every read and write goes through an instance
bound to one directory. A new artifact is one entry here; a renamed one is one
edit.

Scope note (v3.1.0): this owns *where* run artifacts live and how they are
read and written. Analyses still serialise to CSV and the report still parses
the frames back — carrying typed results end-to-end instead is a separate,
larger change to the reporting stack.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Logical artifact name -> file name inside a run directory.
#:
#: The keys are the vocabulary every reader and writer uses; the values are the
#: only place the on-disk names appear. The snapshot names reproduce the
#: partner's ``ip_feeder.py`` output and must not be renamed casually.
ARTIFACTS: dict[str, str] = {
    # --- snapshot (partner-compatible names) ---
    "peak_voltages": "peak_voltages.csv",
    "bus_voltages": "bus_voltages.csv",
    "under": "peak_under_voltages.csv",
    "over": "peak_over_voltages.csv",
    "xfmr": "peak_transformer_overloads.csv",
    "line": "peak_line_overloads.csv",
    "summary": "Summary_data.csv",
    "deenergized": "de-energized_nodes.csv",
    "blown_fuses": "blown_fuses.csv",
    # --- hosting capacity ---
    "hca": "hosting_capacity.csv",
    "hourly_hca": "hourly_hca.csv",
    "locational_hca": "locational_hca.csv",
    "stochastic_hca": "stochastic_hca.csv",
    "smart_inverter": "smart_inverter.csv",
    "protection": "protection.csv",
    "sensitivity": "sensitivity.csv",
    "timeseries": "timeseries.csv",
    "controls": "controls_comparison.csv",
    "crosscheck": "crosscheck.csv",
    # --- private wire & TEA ---
    "private_wire": "private_wire.csv",
    "tea_results": "tea_results.csv",
    "tea_sweep": "tea_sweep.csv",
    "tea_tornado": "tea_tornado.csv",
    "tea_dispatch": "tea_dispatch.csv",
    "tea_cashflow": "tea_cashflow.csv",
    # --- json results & provenance ---
    "snapshot": "snapshot.json",
    "manifest": "manifest.json",
    "run_meta": "run_meta.json",
    "validation": "validation.json",
    "stochastic": "stochastic.json",
    "hca_result": "hosting_capacity.json",
    # --- rendered output ---
    "report_md": "REPORT.md",
    "study_report_md": "STUDY_REPORT.md",
    "validation_md": "VALIDATION.md",
    "report_html": "report.html",
    "stochastic_png": "stochastic_hc.png",
}

#: The tables ``load_tables()`` offers to the reporting layer, in the order the
#: report consumes them. A subset of :data:`ARTIFACTS` — the rendered outputs
#: and the JSON blocks are not tables.
TABLE_KINDS: tuple[str, ...] = (
    "peak_voltages",
    "bus_voltages",
    "under",
    "over",
    "xfmr",
    "line",
    "summary",
    "hca",
    "hourly_hca",
    "crosscheck",
    "locational_hca",
    "sensitivity",
    "timeseries",
    "controls",
    "smart_inverter",
    "private_wire",
    "tea_results",
    "tea_sweep",
    "tea_tornado",
    "tea_dispatch",
)
#: Run outputs that are deliberately raw-only: written to the run directory
#: but never rendered into the narrative report or the HTML/PNG figures.
#: ``tests/test_output_reachability.py`` enforces that every other writer
#: target reaches a reader, and that these three stay exactly these three.
#: Defined here (not in ``reporting/csv.py``) so the on-disk names live in
#: exactly one module per ``tests/test_run_artifacts.py``.
_RAW_ONLY_OUTPUTS: dict[str, str] = {
    "blown_fuses.csv": (
        "single-column partner-compatibility diagnostic; the snapshot section "
        "quotes only the blown-fuse count"
    ),
    "de-energized_nodes.csv": (
        "single-column partner-compatibility diagnostic; the snapshot section "
        "quotes only the de-energized-bus count"
    ),
    "tea_cashflow.csv": (
        "per-year cashflow detail behind the TEA summary table; the report "
        "renders the per-scenario NPV/LCOE/IRR row, not the yearly series"
    ),
}


class UnknownArtifact(KeyError):
    """Raised when a caller names an artifact that no run declares."""


@dataclass(frozen=True)
class RunArtifacts:
    """Read and write one run directory's artifacts by logical name.

    ``RunArtifacts(run_dir).path("hca")`` beats ``run_dir / "hosting_capacity.csv"``
    because the second spelling is a fact about the run format that a caller
    should not have to know, and — before this module — five callers each knew
    a different subset of it.
    """

    run_dir: Path

    def path(self, kind: str) -> Path:
        """Return the path an artifact occupies, whether or not it exists."""
        try:
            return Path(self.run_dir) / ARTIFACTS[kind]
        except KeyError as exc:
            raise UnknownArtifact(
                f"unknown run artifact {kind!r}; known: {sorted(ARTIFACTS)}"
            ) from exc

    def exists(self, kind: str) -> bool:
        return self.path(kind).exists()

    def read_json(self, kind: str) -> dict[str, Any]:
        """Return a JSON artifact's contents, or ``{}`` when it is absent or empty."""
        path = self.path(kind)
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def write_json(self, kind: str, payload: Any) -> Path:
        path = self.path(kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        return path

    def read_table(self, kind: str) -> Any | None:
        """Return an artifact as a DataFrame, or ``None`` when absent.

        An empty file yields an empty DataFrame rather than ``None``: "the
        analysis ran and found nothing" and "the analysis never ran" are
        different states, and the report renders them differently.
        """
        import pandas as pd

        path = self.path(kind)
        if not path.exists():
            return None
        try:
            return pd.read_csv(path)
        except pd.errors.EmptyDataError:
            return pd.DataFrame()

    def load_tables(self, kinds: tuple[str, ...] = TABLE_KINDS) -> dict[str, Any]:
        """Load every table in ``kinds`` that this run actually has.

        Replaces ``reporting/csv.py::_read_run_csvs``, which hard-coded 18
        file names the writers also hard-coded separately.
        """
        loaded: dict[str, Any] = {}
        for kind in kinds:
            table = self.read_table(kind)
            if table is not None:
                loaded[kind] = table
        return loaded
