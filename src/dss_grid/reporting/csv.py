"""CSV writers (partner-compatible) and the run-directory CSV loader.

Split out of the former monolithic ``dss_grid.reporter`` module; behaviour is
unchanged. ``_read_run_csvs`` and ``_controls_val`` live here because both the
figure builders and the study report read run CSVs through them.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pandas as pd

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
    xfmr_df = (
        pd.DataFrame(
            xfmr_rows,
            columns=["Loading (p.u.)", "Name", "Bus and Phases", "kVA", "Number of Phases"],
        )
        .sort_values(by=["Loading (p.u.)"])
        .reset_index(drop=True)
    )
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
    line_df = (
        pd.DataFrame(line_rows, columns=["Loading (p.u.)", "Name", "Bus1", "Bus2"])
        .sort_values(by=["Loading (p.u.)"])
        .reset_index(drop=True)
    )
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

    # Distance-annotated voltages (dss-grid extension; feeds the report scatter)
    bv_df = pd.DataFrame(
        [
            {
                "Bus": b,
                "Distance (km)": analysis.bus_distances.get(b, float("nan")),
                "OpenDSS Value (p.u.)": v,
            }
            for v, b in analysis.bus_voltages
        ],
        columns=["Bus", "Distance (km)", "OpenDSS Value (p.u.)"],
    )
    path = result_dir / "bus_voltages.csv"
    bv_df.to_csv(path, header=True, index=False)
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
            "PV (kW)": getattr(s, "pv_kw", 0.0),
            "Scenario": s.scenario,
            "Overvoltages": s.n_overvoltages,
            "Undervoltages": s.n_undervoltages,
            "Transformer overloads": s.n_xfmr_overloads,
            "Line overloads": s.n_line_overloads,
            "Reverse flow": s.reverse_flow,
            "Protection violations": s.n_protection_violations,
            "Flicker violations": s.n_flicker_violations,
            "Total violations": s.total_violations,
            "Min p.u. voltage": s.min_pu_voltage,
            "Max p.u. voltage": s.max_pu_voltage,
            "Converged": s.converged,
            "Losses violations": getattr(s, "n_losses_violations", 0),
        }
        for s in samples
    ]
    path = result_dir / "hosting_capacity.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_protection_csv(result_dir: Path, rows: list[dict[str, Any]]) -> Path:
    """Write a per-bus protection/fault-current impact table to ``protection.csv``.

    ``rows`` are dicts with keys ``Bus``, ``Baseline Isc (kA)``,
    ``Max-penetration Isc (kA)``, ``Delta (kA)``, ``Rating (kA)``, ``Flagged``.
    """
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    path = result_dir / "protection.csv"
    columns = [
        "Bus",
        "Baseline Isc (kA)",
        "Max-penetration Isc (kA)",
        "Delta (kA)",
        "Rating (kA)",
        "Flagged",
    ]
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False)
    return path


def write_stochastic_csv(run_dir: Path, result: Any) -> Path:
    """Write one row per Monte-Carlo trial to ``stochastic_hca.csv``.

    ``result`` is a :class:`dss_grid.hosting_capacity.StochasticHCResult` (or
    anything with a ``trial_hc_pct: list[float]`` attribute). Columns:
    ``Trial`` (0-indexed), ``HC (%)``.
    """
    import pandas as pd

    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    rows = [{"Trial": i, "HC (%)": hc} for i, hc in enumerate(result.trial_hc_pct)]
    path = run_dir / "stochastic_hca.csv"
    pd.DataFrame(rows, columns=["Trial", "HC (%)"]).to_csv(path, index=False)
    return path


def write_smart_inverter_csv(result_dir: Path, result: dict[str, Any]) -> Path:
    """Write a plain-vs-smart-inverter HC comparison to ``smart_inverter.csv``.

    One row per key of ``result`` (the dict returned by
    :func:`dss_grid.hosting_capacity.smart_inverter_comparison`).
    """
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    rows = [{"Metric": key, "Value": value} for key, value in result.items()]
    path = result_dir / "smart_inverter.csv"
    pd.DataFrame(rows, columns=["Metric", "Value"]).to_csv(path, index=False)
    return path


def write_locational_hca_csv(result_dir: Path, results: list, feeder_label: str = "") -> Path:
    """Write a per-bus locational HC table to ``locational_hca.csv``."""
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "Bus": r.bus,
            "Feeder": r.feeder or feeder_label,
            "kV": r.kv,
            "Phases": r.phases,
            "HC_kVA": r.hc_kva,
            "Distance_km": r.distance_km,
            "Binding_criterion": r.binding_criterion,
        }
        for r in results
    ]
    path = result_dir / "locational_hca.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_sensitivity_csv(result_dir: Path, rows: list[dict[str, Any]]) -> Path:
    """Write sensitivity sweep results to ``sensitivity.csv``."""
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    path = result_dir / "sensitivity.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_timeseries_csv(result_dir: Path, results: list) -> Path:
    """Write QSTS per-step results to ``timeseries.csv``."""
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "Step": r.step,
            "Hour": r.hour,
            "Converged": r.converged,
            "Min p.u. voltage": r.min_pu_voltage,
            "Max p.u. voltage": r.max_pu_voltage,
            "Total power (kW)": r.total_power_kw,
            "Losses (kW)": r.losses_kw,
            "Losses (%)": r.pct_losses,
            "Overvoltages": r.n_overvoltages,
            "Undervoltages": r.n_undervoltages,
            "Transformer overloads": r.n_xfmr_overloads,
            "Line overloads": r.n_line_overloads,
            "Reverse flow": r.reverse_flow,
        }
        for r in results
    ]
    path = result_dir / "timeseries.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_controls_comparison_csv(result_dir: Path, result: dict[str, Any]) -> Path:
    """Write the controls comparison result to ``controls_comparison.csv``."""
    import pandas as pd

    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "Metric": "HC with controls (ICA-SG %)",
            "Value": result.get("hc_with_controls_sg", 0.0),
        },
        {
            "Metric": "HC without controls (ICA-SG %)",
            "Value": result.get("hc_without_controls_sg", 0.0),
        },
        {
            "Metric": "HC with controls (ICA-OF %)",
            "Value": result.get("hc_with_controls_of", 0.0),
        },
        {
            "Metric": "HC without controls (ICA-OF %)",
            "Value": result.get("hc_without_controls_of", 0.0),
        },
        {
            "Metric": "Delta ICA-SG (pp)",
            "Value": result.get("delta_sg", 0.0),
        },
        {
            "Metric": "Delta ICA-OF (pp)",
            "Value": result.get("delta_of", 0.0),
        },
        {
            "Metric": "Controls detected",
            "Value": result.get(
                "controls_detected",
                bool(result.get("regulator_present", False))
                or bool(result.get("capacitor_present", False)),
            ),
        },
        {
            "Metric": "Regulator present",
            "Value": result.get("regulator_present", False),
        },
        {
            "Metric": "Capacitor control present",
            "Value": result.get("capacitor_present", False),
        },
    ]
    path = result_dir / "controls_comparison.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def _read_run_csvs(run_dir: Path) -> dict:
    """Load whatever snapshot/HCA CSVs exist in ``run_dir`` into DataFrames."""
    import pandas as pd

    run_dir = Path(run_dir)
    data: dict = {}
    for key, fname in {
        "peak_voltages": "peak_voltages.csv",
        "bus_voltages": "bus_voltages.csv",
        "under": "peak_under_voltages.csv",
        "over": "peak_over_voltages.csv",
        "xfmr": "peak_transformer_overloads.csv",
        "line": "peak_line_overloads.csv",
        "summary": "Summary_data.csv",
        "hca": "hosting_capacity.csv",
        "crosscheck": "crosscheck.csv",
        "locational_hca": "locational_hca.csv",
        "sensitivity": "sensitivity.csv",
        "timeseries": "timeseries.csv",
        "controls": "controls_comparison.csv",
        "private_wire": "private_wire.csv",
        "tea_results": "tea_results.csv",
        "tea_sweep": "tea_sweep.csv",
        "tea_tornado": "tea_tornado.csv",
        "tea_dispatch": "tea_dispatch.csv",
    }.items():
        path = run_dir / fname
        if path.exists():
            try:
                data[key] = pd.read_csv(path)
            except pd.errors.EmptyDataError:
                data[key] = pd.DataFrame()
    return data


def _controls_val(df: pd.DataFrame, metric: str, default: Any) -> Any:
    """Return a single value from the controls comparison CSV for ``metric``."""
    rows = df[df["Metric"] == metric]
    if rows.empty:
        return default
    raw = rows["Value"].iloc[0]
    if isinstance(default, bool):
        return str(raw).strip().lower() in {"true", "1", "yes"}
    if isinstance(default, float):
        return float(raw)
    return raw
