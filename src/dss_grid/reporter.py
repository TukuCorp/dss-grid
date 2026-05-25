"""Output writers: CSV (partner-compatible), Plotly HTML dashboard, markdown narrative."""

from __future__ import annotations

from pathlib import Path


def write_snapshot_csvs(result_dir: Path, /, **dataframes) -> None:
    """Write the six partner-compatible CSVs into ``result_dir``.

    Files: ``peak_voltages.csv``, ``peak_over_voltages.csv``,
    ``peak_under_voltages.csv``, ``peak_transformer_overloads.csv``,
    ``peak_line_overloads.csv``, ``Summary_data.csv``, ``de-energized_nodes.csv``,
    ``blown_fuses.csv``.
    """
    raise NotImplementedError("Phase 1 — partner-compatible CSV writer")


def write_html_report(run_dir: Path) -> Path:
    """Render a Plotly HTML dashboard and return its path."""
    raise NotImplementedError("Phase 4 — Plotly HTML report")


def write_markdown_report(run_dir: Path, *, use_llm: bool = False) -> Path:
    """Render a markdown summary. If ``use_llm`` is True, prose is LLM-generated."""
    raise NotImplementedError("Phase 4 — markdown report")
