"""Output writers: CSV (partner-compatible), Plotly HTML dashboard, markdown narrative."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

CRITERIA_CITATIONS: dict[str, str] = {
    "overvoltage": "IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A",
    "undervoltage": "IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A",
    "xfmr_overload": "EPRI DRIVE; CA Rule 21 Screen B",
    "line_overload": "EPRI DRIVE; CA Rule 21 Screen B",
    "flicker": "IEEE 1547-2018 §6.4.1.2; IEC 61000-3-7",
    "reverse_flow": "CA ICA OF screen; NREL §1.5 back-feed constraint",
    "protection": "IEEE 1547-2018 §6.4.2; EPRI DRIVE protection screen",
    "losses": "EPRI DRIVE; NREL §1.1.1",
}

if TYPE_CHECKING:
    import pandas as pd
    import plotly.graph_objects as go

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
        }
        for s in samples
    ]
    path = result_dir / "hosting_capacity.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_run_meta(
    run_dir: Path,
    master_file: Path,
    scenarios: list[dict[str, Any]] | None = None,
    voltage: dict | None = None,
    loading: dict | None = None,
    voltage_step_pct: float = 0.03,
    extra: dict | None = None,
) -> Path:
    """Write ``run_meta.json`` capturing provenance + thresholds for a run.

    Records: master file path + hash, scenarios, criteria thresholds,
    dss-grid + opendssdirect versions, timestamp.
    """
    import hashlib
    import json
    import time

    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    master_file = Path(master_file)
    file_hash = ""
    if master_file.exists():
        with open(master_file, "rb") as f:
            file_hash = hashlib.sha256(f.read()).hexdigest()[:16]

    try:
        import dss_grid

        dss_grid_version = dss_grid.__version__
    except Exception:
        dss_grid_version = "unknown"

    opendssdirect_version = "not-installed"
    try:
        import opendssdirect

        opendssdirect_version = getattr(opendssdirect, "__version__", "unknown")
    except Exception:
        pass

    meta = {
        "master_file": str(master_file),
        "master_file_sha256_16": file_hash,
        "scenarios": scenarios or [{"name": "peak", "load_mult": 1.0}],
        "voltage_bounds": voltage or {"upper_pu": 1.05, "lower_pu": 0.95},
        "loading_bounds": loading or {"transformer_max_pu": 1.0, "line_max_pu": 1.0},
        "voltage_step_pct": voltage_step_pct,
        "dss_grid_version": dss_grid_version,
        "opendssdirect_version": opendssdirect_version,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if extra:
        meta.update(extra)

    path = run_dir / "run_meta.json"
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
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


# --- shared figure builders -------------------------------------------------
# Each returns one Plotly ``go.Figure`` (or ``None`` when its source columns are
# absent). Used by both ``write_html_report`` and ``write_chart_pngs`` so the
# HTML dashboard and the slide PNGs render identical charts. Plotly/numpy
# imports stay lazy so the core engine imports without the ``report`` extra.


def _fig_voltage_hist(pv: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    vals = pv["OpenDSS Value (p.u.)"].to_numpy()
    fig = go.Figure(go.Histogram(x=vals, nbinsx=50, marker_color="#2a6fdb"))
    fig.update_layout(
        title="Bus p.u. voltage distribution",
        xaxis_title="p.u. voltage",
        yaxis_title="bus count",
        template="plotly_white",
    )
    return fig


def _fig_voltage_percentiles(pv: pd.DataFrame) -> go.Figure:
    import numpy as np
    import plotly.graph_objects as go

    vals = pv["OpenDSS Value (p.u.)"].to_numpy()
    pct = np.percentile(vals, np.arange(0, 100))
    fig = go.Figure(go.Bar(x=list(range(100)), y=pct, marker_color="#2ca02c"))
    fig.update_layout(
        title="Bus voltage percentiles",
        xaxis_title="percentile",
        yaxis_title="p.u. voltage",
        template="plotly_white",
    )
    return fig


def _fig_distance_scatter(bv: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    fig = go.Figure(
        go.Scatter(
            x=bv["Distance (km)"],
            y=bv["OpenDSS Value (p.u.)"],
            mode="markers",
            marker={"color": bv["OpenDSS Value (p.u.)"], "colorscale": "RdYlGn", "size": 9},
            text=bv["Bus"],
        )
    )
    fig.add_hline(y=0.95, line_dash="dash", line_color="red")
    fig.update_layout(
        title="Voltage vs distance from source",
        xaxis_title="distance (km)",
        yaxis_title="p.u. voltage",
        template="plotly_white",
    )
    return fig


def _fig_hca_curve(hca: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    fig = go.Figure()
    for col, color in (
        ("Overvoltages", "#d62728"),
        ("Undervoltages", "#1f77b4"),
        ("Transformer overloads", "#ff7f0e"),
        ("Line overloads", "#9467bd"),
    ):
        if col in hca.columns:
            fig.add_trace(
                go.Scatter(
                    x=hca["PV penetration (%)"],
                    y=hca[col],
                    mode="lines+markers",
                    name=col,
                    line={"color": color},
                )
            )
    fig.update_layout(
        title="Hosting capacity: violations vs PV penetration",
        xaxis_title="PV penetration (%)",
        yaxis_title="violation count",
        template="plotly_white",
    )
    return fig


def _fig_violation_summary(data: dict[str, Any]) -> go.Figure | None:
    """Bar chart of baseline violation counts (row counts of the violation CSVs)."""
    import plotly.graph_objects as go

    cats = [
        ("Undervoltages", "under", "#1f77b4"),
        ("Overvoltages", "over", "#d62728"),
        ("Transformer overloads", "xfmr", "#ff7f0e"),
        ("Line overloads", "line", "#9467bd"),
    ]
    if not any(key in data for _, key, _ in cats):
        return None
    labels = [label for label, _, _ in cats]
    counts = [len(data[key]) if key in data else 0 for _, key, _ in cats]
    colors = [color for _, _, color in cats]
    fig = go.Figure(
        go.Bar(x=labels, y=counts, marker_color=colors, text=counts, textposition="outside")
    )
    fig.update_layout(
        title="Baseline violations by type",
        xaxis_title="violation type",
        yaxis_title="count",
        template="plotly_white",
    )
    return fig


def _fig_hc_map(lhca: pd.DataFrame) -> go.Figure | None:
    """Scatter of per-bus locational HC, colored by HC_kVA.

    Uses x/y coordinates if available, otherwise falls back to distance
    on the x-axis. Returns None if no coordinate data exists.
    """
    import plotly.graph_objects as go

    has_coords = "x" in lhca.columns and "y" in lhca.columns
    if has_coords:
        fig = go.Figure(
            go.Scatter(
                x=lhca["x"],
                y=lhca["y"],
                mode="markers",
                marker={
                    "color": lhca["HC_kVA"],
                    "colorscale": "Viridis",
                    "size": 12,
                    "colorbar": {"title": "HC (kVA)"},
                    "showscale": True,
                },
                text=lhca["Bus"],
                hovertemplate=("<b>%{text}</b><br>HC: %{marker.color:.0f} kVA<br><extra></extra>"),
            )
        )
        fig.update_layout(
            title="Locational hosting capacity by bus",
            xaxis_title="x coordinate",
            yaxis_title="y coordinate",
            template="plotly_white",
        )
    elif "Distance_km" in lhca.columns:
        fig = go.Figure(
            go.Scatter(
                x=lhca["Distance_km"],
                y=lhca["HC_kVA"],
                mode="markers",
                marker={
                    "color": lhca["HC_kVA"],
                    "colorscale": "Viridis",
                    "size": 12,
                    "colorbar": {"title": "HC (kVA)"},
                    "showscale": True,
                },
                text=lhca["Bus"],
                hovertemplate=(
                    "<b>%{text}</b><br>"
                    "HC: %{marker.color:.0f} kVA<br>"
                    "Dist: %{x:.1f} km<br>"
                    "<extra></extra>"
                ),
            )
        )
        fig.update_layout(
            title="Locational hosting capacity vs distance from source",
            xaxis_title="distance from source (km)",
            yaxis_title="hosting capacity (kVA)",
            template="plotly_white",
        )
    else:
        return None
    return fig


def _fig_crosscheck(xc: pd.DataFrame) -> go.Figure:
    """Scatter of OpenDSS vs pandapower bus p.u. voltages with a y=x reference."""
    import plotly.graph_objects as go

    o = xc["OpenDSS p.u."]
    p = xc["pandapower p.u."]
    lo = float(min(o.min(), p.min()))
    hi = float(max(o.max(), p.max()))
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=[lo, hi],
            y=[lo, hi],
            mode="lines",
            line={"color": "#888888", "dash": "dash"},
            name="perfect agreement",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=o,
            y=p,
            mode="markers",
            marker={
                "color": xc["abs diff"],
                "colorscale": "Viridis",
                "size": 9,
                "colorbar": {"title": "|Δ| p.u."},
            },
            text=xc["Bus"],
            name="buses",
        )
    )
    fig.update_layout(
        title="Power-flow cross-check: OpenDSS vs pandapower (bus p.u.)",
        xaxis_title="OpenDSS p.u.",
        yaxis_title="pandapower p.u.",
        template="plotly_white",
        # Points trend bottom-left -> top-right, so park the legend in the empty
        # top-left corner — keeps it clear of the colorbar on the right.
        legend={
            "x": 0.02,
            "y": 0.98,
            "xanchor": "left",
            "yanchor": "top",
            "bgcolor": "rgba(255,255,255,0.6)",
        },
    )
    return fig


def _fig_sensitivity(df: pd.DataFrame) -> go.Figure:
    """Tornado-style bar chart of HC sensitivity to threshold/assumption changes."""
    import plotly.graph_objects as go

    base_row = df[df["parameter"] == "base"].iloc[0]
    df = df[df["parameter"] != "base"].copy()
    df["hc_sg_peak_delta"] = df["hc_sg_peak"] - base_row["hc_sg_peak"]
    df["label_delta"] = df.apply(
        lambda r: f"{r['label']} ({r['delta']:+.3f})" if r["parameter"] != "base" else "base",
        axis=1,
    )

    fig = go.Figure(
        go.Bar(
            y=df["label_delta"],
            x=df["hc_sg_peak_delta"],
            orientation="h",
            marker_color=["#2a6fdb" if v >= 0 else "#d94e41" for v in df["hc_sg_peak_delta"]],
        )
    )
    fig.update_layout(
        title="Sensitivity of ICA-SG HC (peak) to threshold/assumption changes",
        xaxis_title="Δ HC (% PV penetration)",
        yaxis_title="Parameter variation",
        template="plotly_white",
    )
    return fig


def _fig_timeseries(df: pd.DataFrame) -> go.Figure:
    """Dual-axis QSTS plot: min/max voltage and violations over steps."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Scatter(
            x=df["Hour"],
            y=df["Max p.u. voltage"],
            mode="lines+markers",
            name="Max p.u. voltage",
            line={"color": "#d94e41"},
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=df["Hour"],
            y=df["Min p.u. voltage"],
            mode="lines+markers",
            name="Min p.u. voltage",
            line={"color": "#2a6fdb"},
        ),
        secondary_y=False,
    )
    total_violations = (
        df["Overvoltages"]
        + df["Undervoltages"]
        + df["Transformer overloads"]
        + df["Line overloads"]
    )
    fig.add_trace(
        go.Bar(
            x=df["Hour"],
            y=total_violations,
            name="Total violations",
            marker_color="#888888",
        ),
        secondary_y=True,
    )
    fig.update_layout(
        title="QSTS: voltage envelope and violations over 24 hours",
        xaxis_title="Hour",
        template="plotly_white",
    )
    fig.update_yaxes(title_text="p.u. voltage", secondary_y=False)
    fig.update_yaxes(title_text="violation count", secondary_y=True)
    return fig


def _fig_controls(ctrl: pd.DataFrame) -> go.Figure:
    """Bar chart comparing HC with and without voltage controls."""
    import plotly.graph_objects as go

    with_sg = _controls_val(ctrl, "HC with controls (ICA-SG %)", 0.0)
    without_sg = _controls_val(ctrl, "HC without controls (ICA-SG %)", 0.0)
    with_of = _controls_val(ctrl, "HC with controls (ICA-OF %)", 0.0)
    without_of = _controls_val(ctrl, "HC without controls (ICA-OF %)", 0.0)

    fig = go.Figure()
    fig.add_trace(go.Bar(x=["ICA-SG", "ICA-OF"], y=[with_sg, with_of], name="With controls"))
    fig.add_trace(
        go.Bar(
            x=["ICA-SG", "ICA-OF"],
            y=[without_sg, without_of],
            name="Without controls",
        )
    )
    fig.update_layout(
        title="Hosting capacity: with vs without voltage controls",
        xaxis_title="Hosting capacity definition",
        yaxis_title="HC (% PV penetration)",
        barmode="group",
        template="plotly_white",
    )
    return fig


def _fig_private_wire(pw: pd.DataFrame) -> go.Figure:
    """Bar chart of baseline vs augmented net feeder power."""
    import plotly.graph_objects as go

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=pw["Scenario"],
            y=pw["Net feeder power (kW)"],
            name="Net feeder power",
        )
    )
    fig.update_layout(
        title="Private wire: net feeder power (baseline vs augmented)",
        xaxis_title="Scenario",
        yaxis_title="Net feeder power (kW)",
        template="plotly_white",
    )
    return fig


def _fig_tea_metrics(df: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    fig = go.Figure(go.Bar(x=df["scenario"], y=df["npv_usd"], marker_color="#177e89"))
    fig.update_layout(
        title="TEA scenario comparison",
        xaxis_title="Scenario",
        yaxis_title="NPV (USD)",
        template="plotly_white",
    )
    return fig


def _fig_breakeven_distance(df: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    fig = go.Figure(go.Scatter(x=df["distance_km"], y=df["npv_usd"], mode="lines+markers"))
    fig.add_hline(y=0, line_dash="dash", line_color="red")
    fig.update_layout(
        title="Private-wire breakeven distance",
        xaxis_title="Distance (km)",
        yaxis_title="NPV (USD)",
        template="plotly_white",
    )
    return fig


def _fig_tea_tornado(df: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    fig = go.Figure()
    for case, color in (("low", "#d95f02"), ("high", "#1b9e77")):
        subset = df[df["case"] == case]
        fig.add_trace(
            go.Bar(
                y=subset["parameter"],
                x=subset["npv_usd"],
                orientation="h",
                name=case,
                marker_color=color,
            )
        )
    fig.update_layout(
        title="TEA tornado sensitivity",
        barmode="group",
        xaxis_title="NPV (USD)",
        template="plotly_white",
    )
    return fig


def _fig_tea_dispatch_day(df: pd.DataFrame) -> go.Figure:
    import plotly.graph_objects as go

    day = df.head(24)
    fig = go.Figure()
    for column in ("load_kw", "pv_kw", "storage_kw", "grid_kw"):
        if column in day:
            fig.add_trace(go.Scatter(x=list(range(len(day))), y=day[column], name=column))
    fig.update_layout(
        title="Representative-day dispatch",
        xaxis_title="Hour",
        yaxis_title="kW",
        template="plotly_white",
    )
    return fig


def write_html_report(run_dir: Path) -> Path:
    """Render a self-contained Plotly HTML dashboard for a completed run.

    Reads the CSVs produced by ``dss-grid solve`` / ``dss-grid hca`` and renders:
    a bus p.u.-voltage histogram, a percentile curve, a distance-vs-voltage
    scatter, and (when present) the hosting-capacity violations-vs-penetration
    curve. Returns the path to ``report.html``.
    """
    from plotly.io import to_html

    run_dir = Path(run_dir)
    data = _read_run_csvs(run_dir)
    figures: list[str] = []
    include_js: str | bool = "cdn"

    pv = data.get("peak_voltages")
    if pv is not None and len(pv):
        figures.append(to_html(_fig_voltage_hist(pv), full_html=False, include_plotlyjs=include_js))
        include_js = False
        figures.append(
            to_html(_fig_voltage_percentiles(pv), full_html=False, include_plotlyjs=False)
        )

    bv = data.get("bus_voltages")
    if bv is not None and len(bv) and "Distance (km)" in bv.columns:
        figures.append(to_html(_fig_distance_scatter(bv), full_html=False, include_plotlyjs=False))

    hca = data.get("hca")
    if hca is not None and len(hca):
        figures.append(to_html(_fig_hca_curve(hca), full_html=False, include_plotlyjs=False))

    sens = data.get("sensitivity")
    if sens is not None and len(sens):
        figures.append(to_html(_fig_sensitivity(sens), full_html=False, include_plotlyjs=False))

    ts = data.get("timeseries")
    if ts is not None and len(ts):
        figures.append(to_html(_fig_timeseries(ts), full_html=False, include_plotlyjs=False))

    ctrl = data.get("controls")
    if ctrl is not None and len(ctrl):
        figures.append(to_html(_fig_controls(ctrl), full_html=False, include_plotlyjs=False))

    pw = data.get("private_wire")
    if pw is not None and len(pw):
        figures.append(to_html(_fig_private_wire(pw), full_html=False, include_plotlyjs=False))

    tea_results = data.get("tea_results")
    if tea_results is not None and len(tea_results):
        figures.append(
            to_html(_fig_tea_metrics(tea_results), full_html=False, include_plotlyjs=False)
        )
    tea_sweep = data.get("tea_sweep")
    if tea_sweep is not None and len(tea_sweep):
        figures.append(
            to_html(_fig_breakeven_distance(tea_sweep), full_html=False, include_plotlyjs=False)
        )
    tea_tornado = data.get("tea_tornado")
    if tea_tornado is not None and len(tea_tornado):
        figures.append(
            to_html(_fig_tea_tornado(tea_tornado), full_html=False, include_plotlyjs=False)
        )
    tea_dispatch = data.get("tea_dispatch")
    if tea_dispatch is not None and len(tea_dispatch):
        figures.append(
            to_html(_fig_tea_dispatch_day(tea_dispatch), full_html=False, include_plotlyjs=False)
        )

    lhca = data.get("locational_hca")
    if lhca is not None and len(lhca):
        hc_map = _fig_hc_map(lhca)
        if hc_map is not None:
            figures.append(to_html(hc_map, full_html=False, include_plotlyjs=False))

    body = "\n".join(f'<div class="fig">{f}</div>' for f in figures) or (
        '<p class="empty">No plottable CSVs found in this run directory.</p>'
    )
    page = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>dss-grid report :: {run_dir.name}</title>"
        "<style>body{font-family:Segoe UI,Helvetica,Arial,sans-serif;margin:0;"
        "background:#f4f6f8;color:#1b2733}h1{padding:24px 28px;margin:0;"
        "background:#11314f;color:#fff}.wrap{max-width:1100px;margin:0 auto;padding:24px}"
        ".fig{background:#fff;border:1px solid #dde3e8;border-radius:12px;margin:18px 0;"
        "padding:10px;box-shadow:0 2px 10px rgba(0,0,0,.05)}.empty{padding:40px;text-align:center}"
        "</style></head><body>"
        f"<h1>dss-grid run report &mdash; {run_dir.name}</h1>"
        f"<div class='wrap'>{body}</div></body></html>"
    )
    out = run_dir / "report.html"
    out.write_text(page, encoding="utf-8")
    return out


def write_chart_pngs(
    run_dir: Path,
    out_dir: Path,
    *,
    width: int = 1600,
    height: int = 900,
    scale: int = 2,
) -> list[Path]:
    """Render the headline figures for a completed run as standalone PNGs.

    Reuses the same figure builders as :func:`write_html_report` and exports each
    via Plotly's kaleido backend at slide resolution (16:9, 2x supersampled).
    Figures whose source CSV is absent are skipped, so a snapshot-only or
    crosscheck-only run directory works without error. The crosscheck chart
    typically lives in a separate run dir (e.g. ``runs/p6_*``). Returns the list
    of PNG paths written, in render order.
    """
    run_dir = Path(run_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = _read_run_csvs(run_dir)

    jobs: list[tuple[str, go.Figure]] = []
    pv = data.get("peak_voltages")
    if pv is not None and len(pv):
        jobs.append(("voltage_histogram", _fig_voltage_hist(pv)))
        jobs.append(("voltage_percentiles", _fig_voltage_percentiles(pv)))
    bv = data.get("bus_voltages")
    if bv is not None and len(bv) and "Distance (km)" in bv.columns:
        jobs.append(("distance_scatter", _fig_distance_scatter(bv)))
    vs = _fig_violation_summary(data)
    if vs is not None:
        jobs.append(("violation_summary", vs))
    hca = data.get("hca")
    if hca is not None and len(hca):
        jobs.append(("hosting_capacity", _fig_hca_curve(hca)))
    xc = data.get("crosscheck")
    if xc is not None and len(xc):
        jobs.append(("crosscheck", _fig_crosscheck(xc)))
    lhca = data.get("locational_hca")
    if lhca is not None and len(lhca):
        hc_map = _fig_hc_map(lhca)
        if hc_map is not None:
            jobs.append(("locational_hc_map", hc_map))
    sens = data.get("sensitivity")
    if sens is not None and len(sens):
        jobs.append(("sensitivity", _fig_sensitivity(sens)))
    ts = data.get("timeseries")
    if ts is not None and len(ts):
        jobs.append(("timeseries", _fig_timeseries(ts)))
    ctrl = data.get("controls")
    if ctrl is not None and len(ctrl):
        jobs.append(("controls", _fig_controls(ctrl)))
    pw = data.get("private_wire")
    if pw is not None and len(pw):
        jobs.append(("private_wire", _fig_private_wire(pw)))
    tea_results = data.get("tea_results")
    if tea_results is not None and len(tea_results):
        jobs.append(("tea_metrics", _fig_tea_metrics(tea_results)))
    tea_sweep = data.get("tea_sweep")
    if tea_sweep is not None and len(tea_sweep):
        jobs.append(("tea_breakeven", _fig_breakeven_distance(tea_sweep)))
    tea_tornado = data.get("tea_tornado")
    if tea_tornado is not None and len(tea_tornado):
        jobs.append(("tea_tornado", _fig_tea_tornado(tea_tornado)))
    tea_dispatch = data.get("tea_dispatch")
    if tea_dispatch is not None and len(tea_dispatch):
        jobs.append(("tea_dispatch", _fig_tea_dispatch_day(tea_dispatch)))

    written: list[Path] = []
    for name, fig in jobs:
        path = out_dir / f"{name}.png"
        fig.write_image(str(path), width=width, height=height, scale=scale)
        written.append(path)
    return written


def write_markdown_report(run_dir: Path, *, use_llm: bool = False) -> Path:
    """Render a markdown summary of a completed run.

    Values are filled from the run CSVs via a Jinja2 template. When ``use_llm``
    is True the narrative paragraph is generated by the configured LLM provider
    (see :mod:`dss_grid.agent`); otherwise a deterministic summary is used.
    """
    from jinja2 import Template

    run_dir = Path(run_dir)
    data = _read_run_csvs(run_dir)

    summary = data.get("summary")
    losses = power = pct = None
    if summary is not None and len(summary):
        row = summary.iloc[0]
        losses = float(row.get("Total peak time real losses (kW)", float("nan")))
        power = float(row.get("Total peak time circuit power (kW)", float("nan")))
        pct = float(row.get("Percentage peak time real losses", float("nan")))

    n_under = len(data.get("under", [])) if data.get("under") is not None else 0
    n_over = len(data.get("over", [])) if data.get("over") is not None else 0
    n_xfmr = len(data.get("xfmr", [])) if data.get("xfmr") is not None else 0
    n_line = len(data.get("line", [])) if data.get("line") is not None else 0

    pv = data.get("peak_voltages")
    min_v = float(pv["OpenDSS Value (p.u.)"].min()) if pv is not None and len(pv) else None
    max_v = float(pv["OpenDSS Value (p.u.)"].max()) if pv is not None and len(pv) else None

    hca = data.get("hca")
    hca_rows = hca.to_dict("records") if hca is not None and len(hca) else []
    hosting = None
    if hca_rows:
        clean = [r["PV penetration (%)"] for r in hca_rows if r.get("Total violations", 1) == 0]
        hosting = max(clean) if clean else 0.0

    if hca_rows and "Scenario" in hca_rows[0]:
        # Group HC by scenario for display
        scenario_hc: dict[str, float] = {}
        for r in hca_rows:
            sc = r.get("Scenario", "peak")
            if r.get("Total violations", 1) == 0:
                scenario_hc[sc] = max(scenario_hc.get(sc, 0), r["PV penetration (%)"])
        hca_scenario_block = "".join(
            f"- **{sc}:** {hc:g}%\n" for sc, hc in sorted(scenario_hc.items())
        )
    else:
        hca_scenario_block = ""

    narrative = _narrative(n_under, n_over, n_xfmr, n_line, min_v, max_v, hosting, use_llm=use_llm)

    # Precompute the variable-shape rows in Python to keep the template readable.
    power_lines = ""
    if power is not None:
        power_lines = (
            f"| Total circuit power | {power:.1f} kW |\n"
            f"| Real losses | {losses:.1f} kW ({pct:.2f}%) |\n"
        )
    voltage_line = ""
    if min_v is not None:
        voltage_line = f"| Min / max bus voltage | {min_v:.3f} / {max_v:.3f} p.u. |\n"

    hca_block = ""
    if hca_rows:
        has_scenario = "Scenario" in hca_rows[0]
        header_cols = "PV % | Scenario | Over-V | Under-V | Xfmr | Line | min p.u. | max p.u."
        sep_cols = "---:|---:|---:|---:|---:|---:|---:|---:"
        if has_scenario:
            rows = "".join(
                "| {p:g} | {sc} | {ov} | {uv} | {x} | {ln} | {mn:.3f} | {mx:.3f} |\n".format(
                    p=r["PV penetration (%)"],
                    sc=r.get("Scenario", "peak"),
                    ov=r["Overvoltages"],
                    uv=r["Undervoltages"],
                    x=r["Transformer overloads"],
                    ln=r["Line overloads"],
                    mn=r["Min p.u. voltage"],
                    mx=r["Max p.u. voltage"],
                )
                for r in hca_rows
            )
        else:
            rows = "".join(
                "| {p:g} | peak | {ov} | {uv} | {x} | {ln} | {mn:.3f} | {mx:.3f} |\n".format(
                    p=r["PV penetration (%)"],
                    ov=r["Overvoltages"],
                    uv=r["Undervoltages"],
                    x=r["Transformer overloads"],
                    ln=r["Line overloads"],
                    mn=r["Min p.u. voltage"],
                    mx=r["Max p.u. voltage"],
                )
                for r in hca_rows
            )
        hca_block = f"## Hosting-capacity sweep\n\n| {header_cols} |\n|{sep_cols}|\n{rows}\n"
        if hca_scenario_block:
            hca_block += f"**Hosting capacity by scenario:**\n{hca_scenario_block}\n"
        else:
            hca_block += (
                f"**Hosting capacity: {hosting:g}%** (highest violation-free penetration).\n\n"
            )

    template = Template(
        "# dss-grid run report — {{ run }}\n\n"
        "## Snapshot summary\n\n"
        "| Metric | Value |\n"
        "|---|---|\n"
        "{{ power_lines }}"
        "| Undervoltage buses | {{ n_under }} |\n"
        "| Overvoltage buses | {{ n_over }} |\n"
        "| Transformer overloads | {{ n_xfmr }} |\n"
        "| Line overloads | {{ n_line }} |\n"
        "{{ voltage_line }}\n"
        "{{ hca_block }}"
        "## Interpretation\n\n"
        "{{ narrative }}\n"
    )
    md = template.render(
        run=run_dir.name,
        power_lines=power_lines,
        n_under=n_under,
        n_over=n_over,
        n_xfmr=n_xfmr,
        n_line=n_line,
        voltage_line=voltage_line,
        hca_block=hca_block,
        narrative=narrative,
    )
    out = run_dir / "REPORT.md"
    out.write_text(md, encoding="utf-8")
    return out


def _narrative(n_under, n_over, n_xfmr, n_line, min_v, max_v, hosting, *, use_llm: bool) -> str:
    """Deterministic prose summary (LLM-backed prose lands in Phase 5)."""
    if use_llm:
        try:
            from dss_grid.agent import narrate_run

            return narrate_run(n_under, n_over, n_xfmr, n_line, min_v, max_v, hosting)
        except Exception:
            pass  # fall back to deterministic prose

    total = n_under + n_over + n_xfmr + n_line
    if total == 0:
        head = "The feeder meets all voltage and thermal limits at the analysed operating point."
    else:
        parts = []
        if n_under:
            parts.append(f"{n_under} undervoltage bus(es)")
        if n_over:
            parts.append(f"{n_over} overvoltage bus(es)")
        if n_xfmr:
            parts.append(f"{n_xfmr} overloaded transformer(s)")
        if n_line:
            parts.append(f"{n_line} overloaded line(s)")
        head = (
            "The feeder violates limits at the analysed operating point: " + ", ".join(parts) + "."
        )
    if min_v is not None:
        head += f" Bus voltages span {min_v:.3f} to {max_v:.3f} p.u."
    if hosting is not None:
        if hosting > 0:
            head += (
                f" PV can be added up to {hosting:g}% penetration before any limit is breached "
                "(hosting capacity)."
            )
        else:
            head += (
                " Because limits are already breached at the base case, the PV hosting capacity "
                "is 0% — upstream reinforcement is required before new PV can be hosted."
            )
    return head


def write_study_report(run_dir: Path, *, use_llm: bool = False) -> Path:
    """Render the full study-grade report from the Jinja2 template.

    Reads ``run_meta.json`` + all run CSVs and produces ``STUDY_REPORT.md`` with
    the full section skeleton: Executive Summary, Methodology, Data Provenance,
    Assumptions, Criteria & Thresholds (cited), Per-Criterion Results, Hosting
    Capacity (feeder + locational), Validation, Sensitivity, Limitations,
    Recommendations, References.
    """
    import json

    from jinja2 import Template

    run_dir = Path(run_dir)
    data = _read_run_csvs(run_dir)

    meta_path = run_dir / "run_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    title = f"dss-grid Study Report — {run_dir.name}"
    timestamp = meta.get("timestamp", "unknown")
    master_file = meta.get("master_file", "unknown")
    master_hash = meta.get("master_file_sha256_16", "")
    dss_grid_version = meta.get("dss_grid_version", "unknown")
    opendssdirect_version = meta.get("opendssdirect_version", "unknown")
    scenarios = meta.get("scenarios", [{"name": "peak", "load_mult": 1.0}])
    scenarios_summary = ", ".join(
        f"{s['name']} (load_mult={s.get('load_mult', 1.0)})" for s in scenarios
    )
    voltage = meta.get("voltage_bounds", {"upper_pu": 1.05, "lower_pu": 0.95})
    loading = meta.get("loading_bounds", {"transformer_max_pu": 1.0, "line_max_pu": 1.0})
    voltage_step_pct = meta.get("voltage_step_pct", 0.03)
    min_load_mult = next(
        (s.get("load_mult", 1.0) for s in scenarios if s["name"] == "min_load"), 1.0
    )

    hca = data.get("hca")
    hca_rows = hca.to_dict("records") if hca is not None and len(hca) else []
    hc_sg_peak = hc_of_peak = hc_sg_min = hc_of_min = 0.0
    binding = "none"
    if hca_rows:
        peak_rows = [r for r in hca_rows if r.get("Scenario") == "peak"]
        min_rows = [r for r in hca_rows if r.get("Scenario") == "min_load"]
        clean_peak = [
            r["PV penetration (%)"] for r in peak_rows if r.get("Total violations", 1) == 0
        ]
        clean_min = [r["PV penetration (%)"] for r in min_rows if r.get("Total violations", 1) == 0]
        hc_sg_peak = max(clean_peak) if clean_peak else 0.0
        hc_sg_min = max(clean_min) if clean_min else 0.0
        of_peak = [
            r["PV penetration (%)"]
            for r in peak_rows
            if r.get("Total violations", 1) == 0 and not r.get("Reverse flow", False)
        ]
        of_min = [
            r["PV penetration (%)"]
            for r in min_rows
            if r.get("Total violations", 1) == 0 and not r.get("Reverse flow", False)
        ]
        hc_of_peak = max(of_peak) if of_peak else 0.0
        hc_of_min = max(of_min) if of_min else 0.0
        binding = _binding_from_rows(hca_rows)

    lhca = data.get("locational_hca")
    locational_table = []
    if lhca is not None and len(lhca):
        for _, row in lhca.head(20).iterrows():
            locational_table.append(
                {
                    "bus": row.get("Bus", ""),
                    "feeder": row.get("Feeder", ""),
                    "hc_kva": f"{row.get('HC_kVA', 0):.0f}",
                    "distance_km": f"{row.get('Distance_km', 0):.1f}",
                    "binding": row.get("Binding_criterion", ""),
                }
            )

    criteria_results = [
        {
            "name": "Overvoltage",
            "description": "Buses exceeding upper voltage limit.",
            "violations_peak": _count_col(hca_rows, "Overvoltages", "peak"),
            "violations_min_load": _count_col(hca_rows, "Overvoltages", "min_load"),
            "binding": binding == "overvoltage",
        },
        {
            "name": "Undervoltage",
            "description": "Buses below lower voltage limit.",
            "violations_peak": _count_col(hca_rows, "Undervoltages", "peak"),
            "violations_min_load": _count_col(hca_rows, "Undervoltages", "min_load"),
            "binding": binding == "undervoltage",
        },
        {
            "name": "Transformer Overload",
            "description": "Transformers exceeding loading limit.",
            "violations_peak": _count_col(hca_rows, "Transformer overloads", "peak"),
            "violations_min_load": _count_col(hca_rows, "Transformer overloads", "min_load"),
            "binding": binding == "xfmr_overload",
        },
        {
            "name": "Line Overload",
            "description": "Lines exceeding loading limit.",
            "violations_peak": _count_col(hca_rows, "Line overloads", "peak"),
            "violations_min_load": _count_col(hca_rows, "Line overloads", "min_load"),
            "binding": binding == "line_overload",
        },
        {
            "name": "Voltage Fluctuation (Flicker)",
            "description": "DER switching voltage step exceeds threshold.",
            "violations_peak": _count_col(hca_rows, "Flicker violations", "peak"),
            "violations_min_load": _count_col(hca_rows, "Flicker violations", "min_load"),
            "binding": binding == "flicker",
        },
        {
            "name": "Reverse Power Flow (ICA-OF)",
            "description": "Net export at feeder head.",
            "violations_peak": _count_rev(hca_rows, "peak"),
            "violations_min_load": _count_rev(hca_rows, "min_load"),
            "binding": binding == "reverse_flow",
        },
    ]

    xc = data.get("crosscheck")
    if xc is not None and len(xc):
        max_diff = float(xc["abs diff"].max()) if "abs diff" in xc.columns else 0.0
        validation_text = (
            f"Independent pandapower Newton-Raphson power flow agrees with OpenDSS "
            f"to {max_diff * 100:.3f}% max bus-voltage difference."
        )
    else:
        validation_text = "*Pandapower cross-check not run for this study.*"

    sens = data.get("sensitivity")
    sensitivity_rows = []
    if sens is not None and len(sens):
        for _, row in sens.iterrows():
            sensitivity_rows.append(
                {
                    "parameter": row.get("parameter", ""),
                    "label": row.get("label", ""),
                    "delta": row.get("delta", 0.0),
                    "value": row.get("value", ""),
                    "hc_sg_peak": row.get("hc_sg_peak", 0.0),
                    "hc_sg_min": row.get("hc_sg_min", 0.0),
                    "binding": row.get("binding_criterion", ""),
                }
            )
        base_hc = next((r["hc_sg_peak"] for r in sensitivity_rows if r["parameter"] == "base"), 0.0)
        sensitivity_text = (
            f"A coarse sensitivity sweep around the base case (ICA-SG HC peak = {base_hc:g}%) "
            "varied voltage bounds, flicker threshold, and thermal limits. "
            "The table below shows how each assumption shifts the peak-load HC."
        )
    else:
        sensitivity_text = "*Sensitivity analysis not yet computed for this run.*"

    ts = data.get("timeseries")
    timeseries_rows = []
    if ts is not None and len(ts):
        for _, row in ts.iterrows():
            timeseries_rows.append(
                {
                    "step": int(row.get("Step", 0)),
                    "hour": float(row.get("Hour", 0.0)),
                    "min_v": float(row.get("Min p.u. voltage", 0.0)),
                    "max_v": float(row.get("Max p.u. voltage", 0.0)),
                    "losses_pct": float(row.get("Losses (%)", 0.0)),
                    "violations": int(row.get("Overvoltages", 0))
                    + int(row.get("Undervoltages", 0))
                    + int(row.get("Transformer overloads", 0))
                    + int(row.get("Line overloads", 0)),
                }
            )
        n_violating_steps = sum(1 for r in timeseries_rows if r["violations"] > 0)
        timeseries_text = (
            f"A 24-hour quasi-static time-series (QSTS) run was performed using synthetic "
            f"illustrative load and PV shapes. {n_violating_steps} of {len(timeseries_rows)} "
            "steps recorded at least one violation."
        )
    else:
        timeseries_text = "*QSTS analysis not yet computed for this run.*"

    controls = data.get("controls")
    controls_row: dict | None = None
    if controls is not None and len(controls):
        controls_row = {
            "hc_with_sg": _controls_val(controls, "HC with controls (ICA-SG %)", 0.0),
            "hc_without_sg": _controls_val(controls, "HC without controls (ICA-SG %)", 0.0),
            "delta_sg": _controls_val(controls, "Delta ICA-SG (pp)", 0.0),
            "regulator_present": _controls_val(controls, "Regulator present", False),
            "capacitor_present": _controls_val(controls, "Capacitor control present", False),
        }
        if controls_row["regulator_present"] or controls_row["capacitor_present"]:
            controls_text = (
                f"Voltage controls are present (regulator={controls_row['regulator_present']}, "
                f"capacitor={controls_row['capacitor_present']}). Disabling controls reduces the "
                f"ICA-SG HC from {controls_row['hc_with_sg']:g}% to "
                f"{controls_row['hc_without_sg']:g}% "
                f"(delta {controls_row['delta_sg']:g} pp)."
            )
        else:
            controls_text = (
                "No regulator or capacitor controls were detected in the model; the "
                "with-controls and without-controls HC values are identical."
            )
    else:
        controls_text = "*Voltage-control comparison not yet computed for this run.*"

    pw = data.get("private_wire")
    private_wire_rows: list[dict[str, Any]] = []
    if pw is not None and len(pw):
        for _, row in pw.iterrows():
            private_wire_rows.append(
                {
                    "scenario": str(row.get("Scenario", "")),
                    "net_kw": float(row.get("Net feeder power (kW)", 0.0)),
                    "poc": str(row.get("POC bus", "")),
                    "pv_kw": float(row.get("Remote PV (kW)", 0.0)),
                    "bess_kw": float(row.get("Remote BESS (kW)", 0.0)),
                    "bess_kwh": float(row.get("Remote BESS (kWh)", 0.0)),
                }
            )
        if private_wire_rows:
            augmented = next(
                (r for r in private_wire_rows if r["scenario"] == "with_private_wire"),
                private_wire_rows[-1],
            )
            baseline = next(
                (r for r in private_wire_rows if r["scenario"] == "baseline"),
                private_wire_rows[0],
            )
            delta = augmented["net_kw"] - baseline["net_kw"]
            private_wire_text = (
                f"The private wire scenario augments the feeder with a new 22 kV line from "
                f"bus `{augmented['poc']}` to a remote solar (+ optional BESS) facility. "
                f"With {augmented['pv_kw']:g} kW remote PV and {augmented['bess_kw']:g} kW / "
                f"{augmented['bess_kwh']:g} kWh BESS, the net feeder power shifts by "
                f"{delta:+.0f} kW relative to the baseline. The NREL Vietnam IP scope "
                "requires no back-feed; a sized BESS (via `--size-bess`) absorbs excess PV."
            )
        else:
            private_wire_text = "*Private wire scenario not yet computed for this run.*"
    else:
        private_wire_text = "*Private wire scenario not yet computed for this run.*"

    executive_summary = _study_executive_summary(
        hc_sg_peak=hc_sg_peak,
        hc_of_peak=hc_of_peak,
        binding=binding,
        n_under=_count_col(hca_rows, "Undervoltages", "peak"),
        n_over=_count_col(hca_rows, "Overvoltages", "peak"),
        n_xfmr=_count_col(hca_rows, "Transformer overloads", "peak"),
        n_line=_count_col(hca_rows, "Line overloads", "peak"),
        n_rev=_count_rev(hca_rows, "peak"),
        use_llm=use_llm,
    )
    recommendations = (
        f"The feeder-level ICA-SG hosting capacity is {hc_sg_peak:g}% at peak load "
        f"and {hc_sg_min:g}% at minimum load. The binding criterion is '{binding}'. "
        "Refer to the per-criterion sections and locational HC table for siting guidance."
    )

    template_path = Path(__file__).parent / "templates" / "report.md.j2"
    template = Template(template_path.read_text(encoding="utf-8"))
    md = template.render(
        title=title,
        timestamp=timestamp,
        master_file=master_file,
        master_file_sha256_16=master_hash,
        dss_grid_version=dss_grid_version,
        opendssdirect_version=opendssdirect_version,
        scenarios_summary=scenarios_summary,
        min_load_mult=min_load_mult,
        voltage_lower_pu=voltage.get("lower_pu", 0.95),
        voltage_upper_pu=voltage.get("upper_pu", 1.05),
        voltage_step_pct=voltage_step_pct,
        transformer_max_pu=loading.get("transformer_max_pu", 1.0),
        line_max_pu=loading.get("line_max_pu", 1.0),
        interrupting_ratings_status="not available — 'rating unknown' flagged",
        criteria_results=criteria_results,
        hc_sg_peak=hc_sg_peak,
        hc_of_peak=hc_of_peak,
        hc_sg_min_load=hc_sg_min,
        hc_of_min_load=hc_of_min,
        binding_criterion=binding,
        locational_hc_table=locational_table,
        validation_text=validation_text,
        sensitivity_text=sensitivity_text,
        sensitivity_rows=sensitivity_rows,
        timeseries_text=timeseries_text,
        timeseries_rows=timeseries_rows,
        controls_text=controls_text,
        controls_row=controls_row,
        private_wire_text=private_wire_text,
        private_wire_rows=private_wire_rows,
        executive_summary=executive_summary,
        recommendations=recommendations,
    )
    tea_results = data.get("tea_results")
    if tea_results is not None and len(tea_results):
        fx = float(meta.get("fx_vnd_per_usd", 25000.0))
        lines = [
            "\n## Techno-economic analysis (REopt fixture replay)\n",
            "| Scenario | NPV (USD) | NPV (VND equivalent) | LCOE (USD/kWh) | IRR | Payback |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for _, row in tea_results.iterrows():
            npv = float(row.get("npv_usd", 0.0))
            lines.append(
                f"| {row.get('scenario', '')} | {npv:,.0f} | {npv * fx:,.0f} | "
                f"{float(row.get('lcoe_usd_per_kwh', 0.0)):.4f} | "
                f"{row.get('irr', '')} | {row.get('simple_payback_years', '')} |"
            )
        lines.extend(
            [
                (
                    "\nThe model reports DER-versus-EVN-baseline economics only; "
                    "it does not assign grid-upgrade deferral value."
                ),
                "The far-case 350 MVA fault level and X/R=9 are assumed pending utility data.",
                (
                    "This is a single-site REopt approximation constrained by grid HCA, "
                    "not CADET network capacity-expansion optimization."
                ),
                (
                    "Tariff: EVN Decision 1279/QD-BCT (9 May 2025). FX: pinned "
                    "State Bank of Vietnam central-rate study value; see "
                    "`tea_defaults.yaml` for URLs and all assumptions.\n"
                ),
            ]
        )
        md += "\n".join(lines)
    out = run_dir / "STUDY_REPORT.md"
    out.write_text(md, encoding="utf-8")
    return out


def _count_col(rows: list[dict[str, Any]], col: str, scenario: str) -> int:
    """Sum a violation column across rows matching ``scenario``."""
    vals = [r.get(col, 0) for r in rows if r.get("Scenario") == scenario]
    return sum(int(v) for v in vals if v is not None)


def _count_rev(rows: list[dict[str, Any]], scenario: str) -> int:
    """Count reverse-flow occurrences in a scenario."""
    return sum(1 for r in rows if r.get("Scenario") == scenario and r.get("Reverse flow", False))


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


def _study_executive_summary(
    *,
    hc_sg_peak: float,
    hc_of_peak: float,
    binding: str,
    n_under: int,
    n_over: int,
    n_xfmr: int,
    n_line: int,
    n_rev: int,
    use_llm: bool,
) -> str:
    """Build a coherent study-grade executive summary from HC facts."""
    if use_llm:
        try:
            from dss_grid.agent import narrate_run

            return narrate_run(n_under, n_over, n_xfmr, n_line, None, None, hc_sg_peak)
        except Exception:
            pass
    thermal_voltage = n_under + n_over + n_xfmr + n_line
    if thermal_voltage == 0 and n_rev == 0:
        if hc_sg_peak > 0:
            return (
                f"The feeder is clean at the base case and can host up to {hc_sg_peak:g}% "
                "PV penetration before voltage or thermal limits bind."
            )
        return (
            "The feeder meets all voltage and thermal limits at the analysed operating point, "
            "but the hosting capacity is 0% because no penetration levels were evaluated."
        )
    if binding == "reverse_flow":
        return (
            f"The feeder is electrically healthy from a voltage and thermal standpoint, but "
            f"reverse power flow binds the ICA-OF hosting capacity at {hc_of_peak:g}%. "
            f"The ICA-SG hosting capacity is {hc_sg_peak:g}%."
        )
    if binding != "none":
        return (
            f"The binding criterion is {binding}. The feeder-level ICA-SG hosting capacity is "
            f"{hc_sg_peak:g}% and the ICA-OF hosting capacity is {hc_of_peak:g}%."
        )
    return (
        f"The feeder-level ICA-SG hosting capacity is {hc_sg_peak:g}% and the ICA-OF hosting "
        f"capacity is {hc_of_peak:g}%."
    )


def _binding_from_rows(rows: list[dict[str, Any]]) -> str:
    """Infer the binding criterion from HCA CSV rows.

    Ranks by the lowest ``PV penetration (%)`` at which each criterion first
    violates, not by raw row order — rows are written scenario-major (all of
    one scenario, then all of the next), so row index conflates "which
    scenario block" with "how early within it" a violation occurred.
    """
    criteria_map = {
        "overvoltage": "Overvoltages",
        "undervoltage": "Undervoltages",
        "xfmr_overload": "Transformer overloads",
        "line_overload": "Line overloads",
        "flicker": "Flicker violations",
        "reverse_flow": "",
        "protection": "Protection violations",
    }
    first_pct: dict[str, float] = {}
    for name, col in criteria_map.items():
        if name == "reverse_flow":
            pcts = [r["PV penetration (%)"] for r in rows if r.get("Reverse flow", False)]
        else:
            pcts = [r["PV penetration (%)"] for r in rows if r.get(col, 0) > 0]
        if pcts:
            first_pct[name] = min(pcts)
    if not first_pct:
        return "none"
    return min(first_pct, key=first_pct.__getitem__)
