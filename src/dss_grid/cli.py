"""Typer entry point: ``dss-grid <subcommand>``."""

from __future__ import annotations

from pathlib import Path

import typer

app = typer.Typer(
    name="dss-grid",
    help="Agentic OpenDSS hosting-capacity & violations analyzer.",
    no_args_is_help=True,
)


@app.command()
def tea(
    master_file: Path,
    scenario: str = typer.Option("all", help="baseline|rooftop|private-wire|far|all"),
    from_run: Path | None = typer.Option(None, "--from-run"),
    output_dir: Path = typer.Option(Path("runs/tea"), "--output-dir"),
    sweep_distance: bool = typer.Option(False, "--sweep-distance"),
) -> None:
    """Run fixture-replayed REopt techno-economic scenarios."""
    import pandas as pd
    from rich.console import Console

    from dss_grid.config import load_tea_config
    from dss_grid.reopt_client import REoptClient
    from dss_grid.reporter import write_run_meta
    from dss_grid.tea import (
        build_8760_profiles,
        build_baseline_scenario,
        build_rooftop_scenario,
        extract_metrics,
        read_run_inputs,
        recompute_cashflow,
        write_tea_outputs,
    )

    if scenario not in {"baseline", "rooftop", "private-wire", "far", "all"}:
        raise typer.BadParameter("expected baseline, rooftop, private-wire, far, or all")
    cfg = load_tea_config({"scenario": scenario})
    inputs = read_run_inputs(from_run)
    profiles = build_8760_profiles(
        [max(inputs.get("load_kw", 1000.0), 0.0)] * 24,
        [0.0] * 6
        + [0.08, 0.25, 0.5, 0.72, 0.88, 0.98, 1.0, 0.95, 0.78, 0.5, 0.2, 0.05]
        + [0.0] * 6,
    )
    payloads = []
    names = []
    if scenario in {"baseline", "all"}:
        payloads.append(build_baseline_scenario(cfg, profiles))
        names.append("baseline")
    if scenario in {"rooftop", "all"}:
        payloads.append(build_rooftop_scenario(cfg, profiles, inputs.get("hca_cap_kw", 1000.0)))
        names.append("rooftop")
    # Private-wire builders are added in phases 3-4 below.
    from dss_grid.tea import build_far_scenario, build_private_wire_scenario

    if scenario in {"private-wire", "all"}:
        payloads.append(build_private_wire_scenario(cfg, profiles, inputs))
        names.append("private-wire")
    if scenario in {"far", "all"}:
        payloads.append(build_far_scenario(cfg, profiles, inputs))
        names.append("far")
    client = REoptClient(output_dir / "reopt_cache")
    responses = client.solve_many(payloads)
    results = [
        extract_metrics(response, name) for response, name in zip(responses, names, strict=True)
    ]
    cashflows: list[dict] = []
    for result in results:
        cashflows.extend(
            {"scenario": result.scenario, **row}
            for row in recompute_cashflow(
                cfg,
                capital_cost_usd=result.capital_cost_usd,
                year1_bill_savings_usd=result.year1_bill_savings_usd,
                pv_kw=result.pv_kw,
                storage_kw=result.storage_kw,
                storage_kwh=result.storage_kwh,
            )
        )
    write_tea_outputs(output_dir, results, cashflows)
    if sweep_distance:
        from dss_grid.tea import breakeven_distance_sweep

        sweep = breakeven_distance_sweep(cfg, profiles, inputs, client, far=scenario == "far")
        pd.DataFrame(sweep).to_csv(output_dir / "tea_sweep.csv", index=False)
    write_run_meta(
        output_dir,
        master_file,
        extra={
            "command": "tea",
            "scenario": scenario,
            "fixture_replay": not bool(client.api_key),
            "cache_hits": client.cache_hits,
            "fx_vnd_per_usd": cfg.fx_vnd_per_usd,
            "source_run": str(from_run) if from_run else None,
        },
    )
    Console().print(f"[green]Wrote TEA outputs to {output_dir}[/green]")


@app.command()
def discover(root: Path) -> None:
    """Walk ``root`` and list every discovered (station, feeder, master_file)."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.discover import find_feeders

    console = Console()
    feeders = find_feeders(root)
    if not feeders:
        console.print(f"[yellow]No leaf feeders found under {root}[/yellow]")
        return
    table = Table(title=f"Feeders under {root}")
    table.add_column("Station")
    table.add_column("Feeder")
    table.add_column("Master")
    for f in feeders:
        table.add_row(f.station, f.feeder, str(f.master_file))
    console.print(table)
    console.print(f"[green]{len(feeders)} feeder(s) discovered[/green]")


@app.command()
def batch(root: Path, output_dir: Path = Path("runs/batch"), workers: int = 0) -> None:
    """Discover every feeder under ``root`` and solve them all in parallel."""
    from rich.console import Console
    from rich.progress import Progress
    from rich.table import Table

    from dss_grid.discover import find_feeders
    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import solve_all

    console = Console()
    feeders = find_feeders(root)
    if not feeders:
        console.print(f"[yellow]No leaf feeders found under {root}[/yellow]")
        return

    with Progress(console=console) as progress:
        task = progress.add_task("Solving feeders", total=len(feeders))
        results = solve_all(
            feeders,
            max_workers=workers or None,
            on_done=lambda _f: progress.advance(task),
        )

    table = Table(title=f"Batch results ({len(results)} feeders)")
    table.add_column("Station")
    table.add_column("Feeder")
    table.add_column("Losses %", justify="right")
    table.add_column("V-viol", justify="right")
    table.add_column("Xfmr", justify="right")
    table.add_column("Line", justify="right")
    for f in feeders:
        a = results[f]
        write_snapshot_csvs(output_dir / f.station / f.feeder, a)
        n_v = len(a.undervoltages) + len(a.overvoltages)
        table.add_row(
            f.station,
            f.feeder,
            f"{a.result.pct_losses:.2f}",
            str(n_v),
            str(len(a.transformer_overloads)),
            str(len(a.line_overloads)),
        )
    console.print(table)
    console.print(f"[green]Wrote per-feeder CSVs under {output_dir}[/green]")


@app.command()
def solve(master_file: Path, output_dir: Path = Path("runs/snapshot")) -> None:
    """Snapshot solve + violation checks. Writes partner-compatible CSVs."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.reporter import write_run_meta, write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    console = Console()
    analysis = analyze_snapshot(master_file)
    write_run_meta(output_dir, master_file)
    written = write_snapshot_csvs(output_dir, analysis)

    r = analysis.result
    table = Table(title=f"Snapshot: {master_file}")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("Converged", str(r.converged))
    table.add_row("Total power (kW)", f"{r.total_power_kw:,.1f}")
    table.add_row("Losses (kW)", f"{r.losses_kw:,.1f}")
    table.add_row("Losses (%)", f"{r.pct_losses:.2f}")
    table.add_row("Undervoltage buses", str(len(analysis.undervoltages)))
    table.add_row("Overvoltage buses", str(len(analysis.overvoltages)))
    table.add_row("Transformer overloads", str(len(analysis.transformer_overloads)))
    table.add_row("Line overloads", str(len(analysis.line_overloads)))
    table.add_row("Blown fuses", str(len(analysis.blown_fuses)))
    table.add_row("De-energized buses", str(len(analysis.deenergized_buses)))
    console.print(table)
    console.print(f"[green]Wrote {len(written)} CSVs to {output_dir}[/green]")


@app.command()
def hca(
    master_file: Path,
    sweep: str = typer.Option("0,25,50,100,150,200", help="Comma-separated PV penetration %s"),
    output_dir: Path = Path("runs/hca"),
) -> None:
    """PV hosting-capacity sweep across operating-envelope scenarios."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import (
        binding_criterion,
        hosting_capacity_of,
        hosting_capacity_sg,
    )
    from dss_grid.hosting_capacity import sweep as run_sweep
    from dss_grid.reporter import write_hca_csv, write_run_meta

    console = Console()
    try:
        penetrations = [float(x) for x in sweep.split(",") if x.strip()]
    except ValueError as exc:
        console.print(f"[red]Invalid --sweep value {sweep!r}: {exc}[/red]")
        raise typer.Exit(1) from exc
    scenarios = [
        {"name": "peak", "load_mult": 1.0},
        {"name": "min_load", "load_mult": 0.3},
    ]
    samples = run_sweep(master_file, penetrations, scenarios=scenarios)
    write_run_meta(output_dir, master_file, scenarios=scenarios)
    csv_path = write_hca_csv(output_dir, samples)
    hc_sg = hosting_capacity_sg(samples)
    hc_of = hosting_capacity_of(samples)

    table = Table(title=f"Hosting-capacity sweep: {master_file}")
    table.add_column("Scenario")
    table.add_column("PV %", justify="right")
    table.add_column("Over-V", justify="right")
    table.add_column("Under-V", justify="right")
    table.add_column("Xfmr", justify="right")
    table.add_column("Line", justify="right")
    table.add_column("RevFlow", justify="right")
    table.add_column("min p.u.", justify="right")
    table.add_column("max p.u.", justify="right")
    for s in samples:
        table.add_row(
            s.scenario,
            f"{s.penetration_pct:g}",
            str(s.n_overvoltages),
            str(s.n_undervoltages),
            str(s.n_xfmr_overloads),
            str(s.n_line_overloads),
            "Y" if s.reverse_flow else "N",
            f"{s.min_pu_voltage:.3f}",
            f"{s.max_pu_voltage:.3f}",
        )
    console.print(table)
    bc = binding_criterion(samples)
    console.print(f"[green]ICA-SG HC: {hc_sg:g}%[/green]")
    console.print(f"[green]ICA-OF HC: {hc_of:g}%[/green]")
    console.print(f"[green]Binding criterion: {bc}[/green]")
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def hca_map(
    root: Path,
    output_dir: Path = Path("runs/hca-map"),
    workers: int = 0,
) -> None:
    """Per-bus locational HC map across all discovered feeders (aggregated)."""
    from rich.console import Console
    from rich.progress import Progress
    from rich.table import Table

    from dss_grid.discover import find_feeders
    from dss_grid.hosting_capacity import locational_hosting_capacity
    from dss_grid.reporter import write_locational_hca_csv, write_run_meta

    console = Console()
    feeders = find_feeders(root)
    if not feeders:
        console.print(f"[yellow]No leaf feeders found under {root}[/yellow]")
        return

    write_run_meta(output_dir, root, extra={"command": "hca-map", "feeder_count": len(feeders)})
    all_results: list = []
    with Progress(console=console) as progress:
        task = progress.add_task("Computing locational HC per feeder", total=len(feeders))
        for f in feeders:
            label = f"{f.station}/{f.feeder}"
            try:
                results = locational_hosting_capacity(
                    f.master_file,
                    max_workers=workers or None,
                    feeder_label=label,
                )
                for r in results:
                    r.feeder = label
                all_results.extend(results)
            except Exception as e:
                console.print(f"[red]{label}: {e}[/red]")
            progress.advance(task)

    csv_path = write_locational_hca_csv(output_dir, all_results)

    n_b = len(all_results)
    n_f = len(feeders)
    table = Table(title=f"Locational HC map ({n_b} buses across {n_f} feeders)")
    table.add_column("Feeder")
    table.add_column("Bus")
    table.add_column("HC kVA", justify="right")
    table.add_column("kV", justify="right")
    for r in sorted(all_results, key=lambda x: (-x.hc_kva, x.feeder, x.bus))[:20]:
        table.add_row(r.feeder, r.bus, f"{r.hc_kva:.0f}", f"{r.kv:.1f}")
    console.print(table)
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def private_wire(
    master_file: Path,
    poc: str = typer.Option(..., "--poc", help="Point of connection bus on the feeder"),
    distance_km: float = typer.Option(10.0, "--distance-km", help="Private-wire length in km"),
    remote_pv_kw: float = typer.Option(0.0, "--remote-pv-kw", help="Remote PV size in kW"),
    remote_bess_kw: float = typer.Option(0.0, "--remote-bess-kw", help="Remote BESS power in kW"),
    remote_bess_kwh: float = typer.Option(0.0, "--remote-bess-kwh", help="BESS energy (kWh)"),
    allow_export: bool = typer.Option(False, "--allow-export", help="Allow back-feed/export"),
    scenario: str = typer.Option("near", help="near or far"),
    substation_sc_mva: float = typer.Option(350.0, help="Far-case fault level (assumed MVA)"),
    substation_xr_ratio: float = typer.Option(9.0, help="Far-case source X/R (assumed)"),
    size_bess: bool = typer.Option(
        False, "--size-bess", help="Bisect on BESS kW to find the minimum that holds criteria"
    ),
    output_dir: Path = Path("runs/private-wire"),
) -> None:
    """Plan 4: model a new private wire + remote solar/BESS and run grid-impact checks."""
    import pandas as pd
    from rich.console import Console
    from rich.table import Table

    from dss_grid.private_wire import build_private_wire, size_bess_for_constraints
    from dss_grid.reporter import write_run_meta

    console = Console()
    if scenario not in {"near", "far"}:
        raise typer.BadParameter("--scenario must be near or far")
    console.print(
        f"[cyan]Building private wire: POC={poc}, {distance_km} km, {remote_pv_kw} kW PV[/cyan]"
    )

    if size_bess:
        result = size_bess_for_constraints(
            master_file,
            point_of_connection=poc,
            line_length_km=distance_km,
            remote_pv_kw=remote_pv_kw,
            allow_export=allow_export,
            scenario=scenario,
            substation_sc_mva=substation_sc_mva,
            substation_xr_ratio=substation_xr_ratio,
        )
        console.print(
            f"[green]Sized BESS: {result.bess_kw:.0f} kW / {result.bess_kwh:.0f} kWh[/green]"
        )
        console.print(
            f"[green]Criteria OK: {result.criteria_ok}, "
            f"Backfeed OK: {result.backfeed_ok}, Binding: {result.binding}[/green]"
        )
        remote_bess_kw = result.bess_kw
        remote_bess_kwh = result.bess_kwh

    write_run_meta(
        output_dir,
        master_file,
        extra={
            "command": "private-wire",
            "poc": poc,
            "distance_km": distance_km,
            "remote_pv_kw": remote_pv_kw,
            "remote_bess_kw": remote_bess_kw,
            "remote_bess_kwh": remote_bess_kwh,
            "allow_export": allow_export,
            "scenario": scenario,
            "substation_sc_mva": substation_sc_mva,
            "substation_xr_ratio": substation_xr_ratio,
            "far_source_parameters_assumed": scenario == "far",
        },
    )

    from dss_grid.solver import _command, _load_dss

    dss = _load_dss()
    _command(dss, "Clear")
    _command(dss, f'Redirect "{master_file}"')
    _command(dss, "Set Voltagebases=[22, 0.4]")
    _command(dss, "Calcvoltagebases")
    _command(dss, "Solve")
    baseline_kw = dss.Circuit.TotalPower()[0] * -1

    build_private_wire(
        dss,
        point_of_connection=poc,
        line_length_km=distance_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=remote_bess_kw,
        remote_bess_kwh=remote_bess_kwh,
        scenario=scenario,
        substation_sc_mva=substation_sc_mva,
        substation_xr_ratio=substation_xr_ratio,
    )
    _command(dss, "Solve")
    augmented_kw = dss.Circuit.TotalPower()[0] * -1

    rows = [
        {
            "Scenario": "baseline",
            "Net feeder power (kW)": baseline_kw,
            "POC bus": poc,
            "Remote PV (kW)": 0.0,
            "Remote BESS (kW)": 0.0,
            "Remote BESS (kWh)": 0.0,
        },
        {
            "Scenario": "with_private_wire",
            "Net feeder power (kW)": augmented_kw,
            "POC bus": poc,
            "Remote PV (kW)": remote_pv_kw,
            "Remote BESS (kW)": remote_bess_kw,
            "Remote BESS (kWh)": remote_bess_kwh,
        },
    ]
    csv_path = output_dir / "private_wire.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    table = Table(title=f"Private wire: {master_file}")
    table.add_column("Scenario")
    table.add_column("Net kW", justify="right")
    table.add_column("Remote PV (kW)", justify="right")
    table.add_column("Remote BESS (kW)", justify="right")
    for r in rows:
        table.add_row(
            r["Scenario"],
            f"{r['Net feeder power (kW)']:,.0f}",
            f"{r['Remote PV (kW)']:,.0f}",
            f"{r['Remote BESS (kW)']:,.0f}",
        )
    console.print(table)
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def crosscheck(
    master_file: Path, tol: float = 0.005, output_dir: Path = Path("runs/crosscheck")
) -> None:
    """Independent pandapower power-flow cross-check of OpenDSS bus voltages."""
    import pandas as pd
    from rich.console import Console
    from rich.table import Table

    from dss_grid.crosscheck import solve_pandapower

    console = Console()
    result = solve_pandapower(master_file)
    if not result.converged:
        console.print("[red]pandapower power flow did not converge[/red]")
        raise typer.Exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        {"Bus": b, "OpenDSS p.u.": o, "pandapower p.u.": p, "abs diff": d}
        for b, (o, p, d) in sorted(result.comparison.items(), key=lambda kv: -kv[1][2])
    ]
    csv_path = output_dir / "crosscheck.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    exceed = result.exceedances(tol)
    table = Table(title=f"pandapower cross-check (top diffs): {master_file}")
    table.add_column("Bus")
    table.add_column("OpenDSS p.u.", justify="right")
    table.add_column("pandapower p.u.", justify="right")
    table.add_column("abs diff", justify="right")
    for r in rows[:8]:
        table.add_row(
            str(r["Bus"]),
            f"{r['OpenDSS p.u.']:.4f}",
            f"{r['pandapower p.u.']:.4f}",
            f"{r['abs diff']:.5f}",
        )
    console.print(table)
    console.print(f"Max abs diff: {result.max_abs_diff * 100:.3f}%")
    if exceed:
        console.print(
            f"[yellow]{len(exceed)} bus(es) exceed the {tol * 100:.2f}% tolerance[/yellow]"
        )
    else:
        console.print(
            f"[green]All buses agree within {tol * 100:.2f}% — models are consistent[/green]"
        )
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def controls(
    master_file: Path,
    output_dir: Path = Path("runs/controls"),
) -> None:
    """Compare hosting capacity with voltage controls active vs disabled."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import controls_comparison
    from dss_grid.reporter import write_controls_comparison_csv, write_run_meta

    console = Console()
    result = controls_comparison(master_file)
    write_run_meta(output_dir, master_file, extra={"command": "controls"})
    csv_path = write_controls_comparison_csv(output_dir, result)

    table = Table(title=f"Voltage-control comparison: {master_file}")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("HC with controls (ICA-SG %)", f"{result['hc_with_controls_sg']:g}")
    table.add_row("HC without controls (ICA-SG %)", f"{result['hc_without_controls_sg']:g}")
    table.add_row("HC with controls (ICA-OF %)", f"{result['hc_with_controls_of']:g}")
    table.add_row("HC without controls (ICA-OF %)", f"{result['hc_without_controls_of']:g}")
    table.add_row("Delta ICA-SG (pp)", f"{result['delta_sg']:g}")
    table.add_row("Delta ICA-OF (pp)", f"{result['delta_of']:g}")
    table.add_row("Regulator present", str(result["regulator_present"]))
    table.add_row("Capacitor control present", str(result["capacitor_present"]))
    console.print(table)
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def timeseries(
    master_file: Path,
    n_steps: int = 24,
    penetration_pct: float = 100.0,
    output_dir: Path = Path("runs/timeseries"),
) -> None:
    """Run a 24-step QSTS with synthetic load/PV shapes and write per-step CSV."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.reporter import write_run_meta, write_timeseries_csv
    from dss_grid.solver import solve_timeseries

    console = Console()
    results = solve_timeseries(
        master_file,
        n_steps=n_steps,
        penetration_pct=penetration_pct,
    )
    write_run_meta(
        output_dir,
        master_file,
        extra={"command": "timeseries", "n_steps": n_steps, "penetration_pct": penetration_pct},
    )
    csv_path = write_timeseries_csv(output_dir, results)

    table = Table(title=f"QSTS ({n_steps} steps): {master_file}")
    table.add_column("Step")
    table.add_column("Hour", justify="right")
    table.add_column("Min p.u.", justify="right")
    table.add_column("Max p.u.", justify="right")
    table.add_column("Losses %", justify="right")
    table.add_column("Violations", justify="right")
    for r in results:
        total_v = r.n_overvoltages + r.n_undervoltages + r.n_xfmr_overloads + r.n_line_overloads
        table.add_row(
            str(r.step),
            f"{r.hour:.1f}",
            f"{r.min_pu_voltage:.3f}",
            f"{r.max_pu_voltage:.3f}",
            f"{r.pct_losses:.2f}",
            str(total_v),
        )
    console.print(table)
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def sensitivity(
    master_file: Path,
    output_dir: Path = Path("runs/sensitivity"),
) -> None:
    """Run a threshold/assumption sensitivity sweep and write CSV + study report."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import sensitivity_sweep
    from dss_grid.reporter import write_run_meta, write_sensitivity_csv

    console = Console()
    rows = sensitivity_sweep(master_file)
    write_run_meta(output_dir, master_file, extra={"command": "sensitivity"})
    csv_path = write_sensitivity_csv(output_dir, rows)

    table = Table(title=f"Sensitivity sweep: {master_file}")
    table.add_column("Parameter")
    table.add_column("Label")
    table.add_column("Delta")
    table.add_column("HC-SG peak (%)", justify="right")
    table.add_column("HC-SG min (%)", justify="right")
    table.add_column("Binding", justify="right")
    for r in rows:
        table.add_row(
            r["parameter"],
            r["label"],
            f"{r['delta']:.3f}" if isinstance(r["delta"], float) else str(r["delta"]),
            f"{r['hc_sg_peak']:g}",
            f"{r['hc_sg_min']:g}",
            r["binding_criterion"],
        )
    console.print(table)
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def report(run_dir: Path, llm: bool = False) -> None:
    """Render Plotly HTML + markdown report for a completed run."""
    from rich.console import Console

    from dss_grid.reporter import write_html_report, write_markdown_report, write_study_report

    console = Console()
    html = write_html_report(run_dir)
    md = write_markdown_report(run_dir, use_llm=llm)
    study = write_study_report(run_dir, use_llm=llm)
    console.print(f"[green]Wrote {html}[/green]")
    console.print(f"[green]Wrote {md}[/green]")
    console.print(f"[green]Wrote {study}[/green]")


@app.command()
def charts(
    run_dir: Path,
    output_dir: Path = Path("present/assets/charts"),
) -> None:
    """Render a run's headline figures as slide-ready PNGs (for presentations)."""
    from rich.console import Console

    from dss_grid.reporter import write_chart_pngs

    console = Console()
    pngs = write_chart_pngs(run_dir, output_dir)
    for p in pngs:
        console.print(f"[green]Wrote {p}[/green]")
    if not pngs:
        console.print("[yellow]No plottable CSVs found in this run directory.[/yellow]")


@app.command()
def agent(
    goal: str,
    root: Path | None = typer.Option(None, help="Model root dir (required for provider 'none')"),
    provider: str = typer.Option(
        "none", help="LLM provider: 'none' | 'anthropic' | 'openai-compatible'"
    ),
    output_dir: Path = Path("runs/agent"),
) -> None:
    """Run the orchestrator agent: plan → execute tools → write report."""
    from rich.console import Console

    from dss_grid.agent import Agent

    console = Console()
    report_path = Agent(provider=provider).run(goal, root=root, output_dir=output_dir)
    console.print(f"[green]Agent report written to {report_path}[/green]")


if __name__ == "__main__":
    app()
