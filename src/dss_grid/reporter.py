"""Output writers: CSV (partner-compatible), Plotly HTML dashboard, markdown narrative."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dss_grid.solver import SnapshotAnalysis


def write_snapshot_csvs(result_dir: Path, analysis: SnapshotAnalysis) -> list[Path]:
    """Write the partner-compatible snapshot CSVs into ``result_dir``.

    Reproduces the column order, sort order, and headers of the partner's
    ``ip_feeder.py`` / ``run_opendss_analysys.py`` output:
    ``peak_voltages.csv``, ``peak_over_voltages.csv``, ``peak_under_voltages.csv``,
    ``peak_transformer_overloads.csv``, ``peak_line_overloads.csv``,
    ``Summary_data.csv``, ``de-energized_nodes.csv``, ``blown_fuses.csv``.

    Returns the list of files written.
    """
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def _voltage_df(d: dict[str, float]) -> pd.DataFrame:
        rows = [{"OpenDSS Value (p.u.)": v, "Bus": b} for b, v in d.items()]
        df = pd.DataFrame(rows, columns=["OpenDSS Value (p.u.)", "Bus"])
        return df.sort_values(by=["OpenDSS Value (p.u.)"]).reset_index(drop=True)

    # Under / over voltages
    for fname, data in (
        ("peak_under_voltages.csv", analysis.undervoltages),
        ("peak_over_voltages.csv", analysis.overvoltages),
    ):
        path = result_dir / fname
        _voltage_df(data).to_csv(path, header=True, index=False)
        written.append(path)

    # Transformer overloads
    xfmr_rows = [
        {
            "Loading (p.u.)": v["Loading (p.u.)"],
            "Name": name,
            "Bus and Phases": v["Bus"],
            "kVA": v["kVA"],
            "Number of Phases": v["number_of_phases"],
        }
        for name, v in analysis.transformer_overloads.items()
    ]
    xfmr_df = pd.DataFrame(
        xfmr_rows,
        columns=["Loading (p.u.)", "Name", "Bus and Phases", "kVA", "Number of Phases"],
    ).sort_values(by=["Loading (p.u.)"]).reset_index(drop=True)
    path = result_dir / "peak_transformer_overloads.csv"
    xfmr_df.to_csv(path, header=True, index=False)
    written.append(path)

    # Line overloads
    line_rows = [
        {
            "Loading (p.u.)": v["Loading (p.u.)"],
            "Name": name,
            "Bus1": v["Bus1"],
            "Bus2": v["Bus2"],
        }
        for name, v in analysis.line_overloads.items()
    ]
    line_df = pd.DataFrame(
        line_rows, columns=["Loading (p.u.)", "Name", "Bus1", "Bus2"]
    ).sort_values(by=["Loading (p.u.)"]).reset_index(drop=True)
    path = result_dir / "peak_line_overloads.csv"
    line_df.to_csv(path, header=True, index=False)
    written.append(path)

    # Peak voltages (all energized buses, ascending)
    pv_df = pd.DataFrame(
        [{"OpenDSS Value (p.u.)": v, "Bus": b} for v, b in analysis.bus_voltages],
        columns=["OpenDSS Value (p.u.)", "Bus"],
    )
    path = result_dir / "peak_voltages.csv"
    pv_df.to_csv(path, header=True, index=False)
    written.append(path)

    # Summary
    r = analysis.result
    path = result_dir / "Summary_data.csv"
    with open(path, "w", newline="") as fp:
        fp.write(
            "Total peak time real losses (kW),Total peak time circuit power (kW),"
            "Percentage peak time real losses\n"
        )
        fp.write(f"{r.losses_kw},{r.total_power_kw},{r.pct_losses}\n")
    written.append(path)

    # De-energized nodes
    path = result_dir / "de-energized_nodes.csv"
    with open(path, "w", newline="") as fp:
        fp.write("De-Energized Bus due to Open Switch (or Blown Fuse)\n")
        for node in analysis.deenergized_buses:
            fp.write(node + "\n")
    written.append(path)

    # Blown fuses
    path = result_dir / "blown_fuses.csv"
    with open(path, "w", newline="") as fp:
        fp.write("Blown Fuse\n")
        for fuse in analysis.blown_fuses:
            fp.write(fuse + "\n")
    written.append(path)

    return written


def write_hca_csv(result_dir: Path, samples: list) -> Path:
    """Write a hosting-capacity sweep table to ``hosting_capacity.csv``."""
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "PV penetration (%)": s.penetration_pct,
            "Overvoltages": s.n_overvoltages,
            "Undervoltages": s.n_undervoltages,
            "Transformer overloads": s.n_xfmr_overloads,
            "Line overloads": s.n_line_overloads,
            "Total violations": s.total_violations,
            "Min p.u. voltage": s.min_pu_voltage,
            "Max p.u. voltage": s.max_pu_voltage,
            "Converged": s.converged,
        }
        for s in samples
    ]
    path = result_dir / "hosting_capacity.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_html_report(run_dir: Path) -> Path:
    """Render a Plotly HTML dashboard and return its path."""
    raise NotImplementedError("Phase 4 — Plotly HTML report")


def write_markdown_report(run_dir: Path, *, use_llm: bool = False) -> Path:
    """Render a markdown summary. If ``use_llm`` is True, prose is LLM-generated."""
    raise NotImplementedError("Phase 4 — markdown report")
