"""Plotly figure builders + HTML dashboard + slide-PNG export.

Split out of the former monolithic ``dss_grid.reporter`` module; behaviour is
unchanged. Each ``_fig_*`` returns one Plotly ``go.Figure`` (or ``None`` when its
source columns are absent) and is shared by both ``write_html_report`` and
``write_chart_pngs`` so the HTML dashboard and the slide PNGs render identical
charts. Plotly/numpy imports stay lazy so the core engine imports without the
``report`` extra.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from dss_grid.reporting.csv import _controls_val, _read_run_csvs
from dss_grid.run_artifacts import RunArtifacts

if TYPE_CHECKING:
    import pandas as pd
    import plotly.graph_objects as go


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


def _fig_hourly_hc(hourly: pd.DataFrame) -> go.Figure:
    """Hourly hosting capacity vs hour, with the binding hour marked.

    ``hourly`` is the ``hourly_hca`` table (``Hour``, ``ICA-SG (%)``,
    ``ICA-OF (%)``). The binding hour is the lowest ICA-SG hour, ties
    broken by hour order so the mark is deterministic.
    """
    import plotly.graph_objects as go

    fig = go.Figure()
    hours = hourly["Hour"].astype(str).tolist()
    for col, color in (("ICA-SG (%)", "#1f77b4"), ("ICA-OF (%)", "#ff7f0e")):
        if col in hourly.columns:
            fig.add_trace(
                go.Scatter(
                    x=hours,
                    y=hourly[col].tolist(),
                    mode="lines+markers",
                    name=col,
                    line={"color": color},
                )
            )
    binding = None
    if "ICA-SG (%)" in hourly.columns and len(hourly):
        vals = hourly["ICA-SG (%)"].tolist()
        binding = hours[vals.index(min(vals))]
        fig.add_trace(
            go.Scatter(
                x=[binding],
                y=[min(vals)],
                mode="markers",
                name=f"binding hour ({binding})",
                marker={"color": "#d62728", "size": 12, "symbol": "x"},
            )
        )
    fig.update_layout(
        title="Hourly hosting capacity vs hour",
        xaxis_title="hour",
        yaxis_title="hosting capacity (%)",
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


def _fig_smart_inverter(df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart of plain vs smart-inverter ICA-SG and ICA-OF."""
    import plotly.graph_objects as go

    plain_sg = _controls_val(df, "hc_plain_sg", 0.0)
    smart_sg = _controls_val(df, "hc_smart_sg", 0.0)
    plain_of = _controls_val(df, "hc_plain_of", 0.0)
    smart_of = _controls_val(df, "hc_smart_of", 0.0)

    fig = go.Figure()
    fig.add_trace(go.Bar(x=["ICA-SG", "ICA-OF"], y=[plain_sg, plain_of], name="Plain PV"))
    fig.add_trace(
        go.Bar(
            x=["ICA-SG", "ICA-OF"],
            y=[smart_sg, smart_of],
            name="Smart inverter",
        )
    )
    fig.update_layout(
        title="Hosting capacity: plain PV vs smart inverter",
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


def _fig_stochastic_hc(df: pd.DataFrame) -> go.Figure:
    """Histogram of per-trial stochastic HC with P10/P50/P90 reference lines.

    Percentiles are recomputed from ``df["HC (%)"]`` via the same pinned
    method as :func:`dss_grid.hosting_capacity._percentiles_10_50_90`
    (``statistics.quantiles(n=10, method="inclusive")``, indices 0/4/8) so the
    chart always agrees with the numbers in ``stochastic.json``.
    """
    import statistics

    import plotly.graph_objects as go

    values = df["HC (%)"].tolist()
    if len(values) >= 2:
        cuts = statistics.quantiles(values, n=10, method="inclusive")
        p10, p50, p90 = cuts[0], cuts[4], cuts[8]
    else:
        p10 = p50 = p90 = values[0] if values else 0.0

    fig = go.Figure(go.Histogram(x=values, nbinsx=20, marker_color="#2a6fdb", name="Trials"))
    for label, value, color in (
        ("P10", p10, "#d94e41"),
        ("P50", p50, "#177e89"),
        ("P90", p90, "#2ca02c"),
    ):
        fig.add_vline(x=value, line_dash="dash", line_color=color, annotation_text=label)
    fig.update_layout(
        title="Stochastic hosting capacity: trial distribution (P10/P50/P90)",
        xaxis_title="Trial HC (% PV penetration)",
        yaxis_title="trial count",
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

    hourly = data.get("hourly_hca")
    if hourly is not None and len(hourly):
        figures.append(to_html(_fig_hourly_hc(hourly), full_html=False, include_plotlyjs=False))

    sens = data.get("sensitivity")
    if sens is not None and len(sens):
        figures.append(to_html(_fig_sensitivity(sens), full_html=False, include_plotlyjs=False))

    ts = data.get("timeseries")
    if ts is not None and len(ts):
        figures.append(to_html(_fig_timeseries(ts), full_html=False, include_plotlyjs=False))

    ctrl = data.get("controls")
    if ctrl is not None and len(ctrl):
        figures.append(to_html(_fig_controls(ctrl), full_html=False, include_plotlyjs=False))

    si = data.get("smart_inverter")
    if si is not None and len(si):
        figures.append(to_html(_fig_smart_inverter(si), full_html=False, include_plotlyjs=False))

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
    out = RunArtifacts(run_dir).path("report_html")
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
    hourly_hca = data.get("hourly_hca")
    if hourly_hca is not None and len(hourly_hca):
        jobs.append(("hourly_hc", _fig_hourly_hc(hourly_hca)))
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
    si = data.get("smart_inverter")
    if si is not None and len(si):
        jobs.append(("smart_inverter", _fig_smart_inverter(si)))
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
