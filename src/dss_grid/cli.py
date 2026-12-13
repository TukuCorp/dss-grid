"""Typer entry point: ``dss-grid <subcommand>``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer

from dss_grid import criteria
from dss_grid.run_artifacts import RunArtifacts

app = typer.Typer(
    name="dss-grid",
    help="Agentic OpenDSS hosting-capacity & violations analyzer.",
    no_args_is_help=True,
)

# Precedence for every option that also exists in a ``--config`` study YAML
# (RISK-03-03): an explicit command-line option beats the config file, which
# beats the built-in default.


def _load_config(config: Path | None) -> Any:
    """Load a :class:`StudyConfig` from ``--config`` (or return ``None``)."""
    if config is None:
        return None
    from dss_grid.config import load_study_config

    return load_study_config(config)


def _screen(cfg: Any, **flags: Any) -> Any:
    """Resolve the criterion thresholds once: flag > --config > library default.

    Replaces the per-option ``_pick(flag, cfg.x, default)`` chains that every
    sweep command re-implemented (v3.1.0). ``flags`` are CLI option values,
    where ``None`` means the option was not given.
    """
    from dss_grid.criteria import Screen

    return Screen.from_config(cfg).merged(**flags)


def _pick(cli_value: Any, cfg_value: Any, default: Any) -> Any:
    """Resolve one option under the CLI > config > default precedence."""
    if cli_value is not None:
        return cli_value
    if cfg_value is not None:
        return cfg_value
    return default


@app.command()
def tea(
    master_file: Path,
    scenario: str = typer.Option("all", help="baseline|rooftop|private-wire|far|all"),
    from_run: Path | None = typer.Option(None, "--from-run"),
    output_dir: Path = typer.Option(Path("runs/tea"), "--output-dir"),
    sweep_distance: bool = typer.Option(False, "--sweep-distance"),
    tornado: bool = typer.Option(
        False, "--tornado", help="Write the analytic TEA tornado to tea_tornado.csv"
    ),
    load_profile: Path | None = typer.Option(
        None, "--load-profile", help="CSV with a 'kw' column (24 or 8760 rows)"
    ),
    pv_profile: Path | None = typer.Option(
        None, "--pv-profile", help="JSON list of per-unit AC values (24 or 8760 entries)"
    ),
) -> None:
    """Run fixture-replayed REopt techno-economic scenarios."""
    from rich.console import Console

    from dss_grid.config import load_tea_config
    from dss_grid.studies import run_tea_study

    if scenario not in {"baseline", "rooftop", "private-wire", "far", "all"}:
        raise typer.BadParameter("expected baseline, rooftop, private-wire, far, or all")
    cfg = load_tea_config({"scenario": scenario})
    run_tea_study(
        master_file,
        cfg,
        from_run=from_run,
        output_dir=output_dir,
        sweep_distance=sweep_distance,
        tornado=tornado,
        load_profile_csv=load_profile,
        pv_profile_csv=pv_profile,
    )
    Console().print(f"[green]Wrote TEA outputs to {output_dir}[/green]")


@app.command()
def study(
    config_file: Path,
    deck: bool = typer.Option(False, "--deck/--no-deck", help="Also build a client .pptx deck"),
) -> None:
    """Run a unified study from a YAML config (HCA + private-wire + TEA)."""
    from rich.console import Console

    from dss_grid.config import load_study_config
    from dss_grid.studies import run_study

    console = Console()
    cfg = load_study_config(config_file)
    console.print(f"[cyan]Running study: {cfg.project_name}[/cyan]")
    report = run_study(cfg, config_path=config_file)
    console.print(f"[green]Study complete. Report: {report}[/green]")

    if deck:
        try:
            from dss_grid.deck import build_study_deck
        except ImportError as exc:
            raise typer.BadParameter(
                "Install the deck extra: pip install 'dss-grid[deck]'"
            ) from exc
        deck_path = build_study_deck(cfg.output_dir)
        console.print(f"[green]Wrote {deck_path}[/green]")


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
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solver import solve_all

    console = Console()
    feeders = find_feeders(root)
    if not feeders:
        console.print(f"[yellow]No leaf feeders found under {root}[/yellow]")
        return

    write_run_provenance(
        output_dir,
        command="batch",
        master_file=root,
        config={"workers": workers, "feeder_count": len(feeders)},
    )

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

    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solver import analyze_snapshot

    console = Console()
    analysis = analyze_snapshot(master_file)
    write_run_provenance(output_dir, command="solve", master_file=master_file)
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


def _read_hourly_shape(
    console: Any, path: Path | None, kind: str, n_steps: int
) -> list[float] | None:
    """Read a ``--load-profile`` / ``--pv-profile`` file as an ``n_steps`` shape.

    Load profiles are CSVs with a ``kw`` column (peak-normalized to per-unit);
    PV profiles are JSON lists of per-unit AC values (a CSV with a ``kw``
    column is also accepted). An 8760-entry profile is averaged to 24 clock
    hours when ``n_steps == 24``; any other length mismatch exits with code 1.
    ``None`` selects the built-in synthetic shape.
    """
    import json

    import typer

    from dss_grid.profiles import load_profile_csv, resample_8760_to_24

    if path is None:
        return None
    if not Path(path).exists():
        console.print(f"[red]--{kind}-profile not found: {path}[/red]")
        raise typer.Exit(1)
    if kind == "pv":
        try:
            raw = [float(v) for v in json.loads(Path(path).read_text(encoding="utf-8"))]
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            raw = load_profile_csv(Path(path))
    else:
        raw = load_profile_csv(Path(path))
        peak = max(raw) if raw else 0.0
        if peak <= 0.0:
            console.print(f"[red]Empty --{kind}-profile {path}: no positive values[/red]")
            raise typer.Exit(1)
        raw = [v / peak for v in raw]
    if len(raw) == n_steps:
        return raw
    if len(raw) == 8760 and n_steps == 24:
        return resample_8760_to_24(raw)
    console.print(
        f"[red]--{kind}-profile {path} has {len(raw)} entries, expected {n_steps}[/red]"
    )
    raise typer.Exit(1)


def _run_hca_hourly(
    console: Any,
    *,
    master_file: Path,
    output_dir: Path,
    penetrations: list[float],
    screen: Any,
    n_steps: int,
    load_profile: Path | None,
    pv_profile: Path | None,
    cache: Any | None,
    study_config_path: Path | None,
) -> None:
    """Sweep the hourly scenario set and report overall HC plus the binding hour."""
    import typer

    from dss_grid.hosting_capacity import hosting_capacity_hourly
    from dss_grid.reporting.csv import write_hourly_hca_csv
    from dss_grid.run_artifacts import RunArtifacts
    from dss_grid.run_context import write_run_provenance

    if n_steps < 1:
        console.print("[red]--n-steps must be >= 1[/red]")
        raise typer.Exit(1)
    load_shape = _read_hourly_shape(console, load_profile, "load", n_steps)
    pv_shape = _read_hourly_shape(console, pv_profile, "pv", n_steps)
    try:
        result = hosting_capacity_hourly(
            master_file,
            penetrations,
            n_steps=n_steps,
            load_shape=load_shape,
            pv_shape=pv_shape,
            screen=screen,
            cache=cache,
        )
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc
    write_run_provenance(
        output_dir,
        command="hca",
        master_file=master_file,
        scenarios=result.scenarios,
        config={
            "sweep": penetrations,
            **screen.as_cache_params(),
            "cache_enabled": cache is not None,
            "hourly": True,
            "n_steps": n_steps,
            "load_profile": str(load_profile) if load_profile else None,
            "pv_profile": str(pv_profile) if pv_profile else None,
            **(
                {"study_config": str(study_config_path)} if study_config_path else {}
            ),
        },
        extra_inputs=[p for p in (load_profile, pv_profile) if p is not None],
    )
    csv_path = RunArtifacts(output_dir).put_hca(result.samples)
    hourly_path = write_hourly_hca_csv(output_dir, result)
    console.print(f"[green]ICA-SG HC: {result.hc_sg_pct:g}%[/green]")
    console.print(f"[green]ICA-OF HC: {result.hc_of_pct:g}%[/green]")
    if result.by_hour_sg:
        breakdown = ", ".join(
            f"{hour}: {result.by_hour_sg[hour]:g}% "
            f"(OF {result.by_hour_of.get(hour, 0.0):g}%)"
            for hour in sorted(result.by_hour_sg)
        )
        console.print(f"[cyan]Per-hour: {breakdown}[/cyan]")
        console.print(f"[cyan]Binding hour: {result.binding_hour}[/cyan]")
    console.print(f"[green]Wrote {csv_path}[/green]")
    console.print(f"[green]Wrote {hourly_path}[/green]")


@app.command()
def hca(
    master_file: Path,
    sweep: str | None = typer.Option(
        None, help="Comma-separated PV penetration %s (default: the --config ladder "
        "or 0,25,50,100,150,200; explicit option beats config)"
    ),
    output_dir: Path = Path("runs/hca"),
    upper_pu: float | None = typer.Option(
        None, "--upper-pu", help="Upper voltage limit (beats --config)"
    ),
    lower_pu: float | None = typer.Option(
        None, "--lower-pu", help="Lower voltage limit (beats --config)"
    ),
    xfmr_max_pu: float | None = typer.Option(
        None, "--xfmr-max-pu", help="Transformer loading limit (beats --config)"
    ),
    line_max_pu: float | None = typer.Option(
        None, "--line-max-pu", help="Line loading limit (beats --config)"
    ),
    voltage_step_pct: float | None = typer.Option(
        None, "--voltage-step-pct", help="Flicker step threshold, fraction (beats --config)"
    ),
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying defaults for every option not given explicitly"
    ),
    cache_dir: Path = typer.Option(Path("runs/.solve-cache"), "--cache-dir"),
    no_cache: bool = typer.Option(False, "--no-cache"),
    hourly: bool = typer.Option(
        False, "--hourly", help="Sweep hourly scenarios for a representative day "
        "instead of the peak + min_load envelope"
    ),
    n_steps: int = typer.Option(24, "--n-steps", help="Hour count for --hourly (default 24)"),
    load_profile: Path | None = typer.Option(
        None, "--load-profile", help="CSV with a 'kw' column for --hourly (peak-normalized)"
    ),
    pv_profile: Path | None = typer.Option(
        None, "--pv-profile", help="JSON list of per-unit AC values for --hourly"
    ),
) -> None:
    """PV hosting-capacity sweep across operating-envelope scenarios."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.runs import HcaRun
    from dss_grid.solve_cache import SolveCache

    console = Console()
    cfg = _load_config(config)
    ladder_str = _pick(sweep, None, None)
    if ladder_str is not None:
        try:
            penetrations = [float(x) for x in ladder_str.split(",") if x.strip()]
        except ValueError as exc:
            console.print(f"[red]Invalid --sweep value {sweep!r}: {exc}[/red]")
            raise typer.Exit(1) from exc
    else:
        penetrations = (
            list(cfg.hca_penetrations_pct)
            if cfg is not None
            else criteria.default_penetrations_pct()
        )
    scenarios = (
        [{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]
        if cfg is not None
        else criteria.default_scenarios()
    )
    screen = _screen(
        cfg,
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=xfmr_max_pu,
        line_max_pu=line_max_pu,
        voltage_step_pct=voltage_step_pct,
    )
    if hourly:
        _run_hca_hourly(
            console,
            master_file=master_file,
            output_dir=output_dir,
            penetrations=penetrations,
            screen=screen,
            n_steps=n_steps,
            load_profile=load_profile,
            pv_profile=pv_profile,
            cache=None if no_cache else SolveCache(cache_dir),
            study_config_path=config,
        )
        return

    result = HcaRun(
        master_file=master_file,
        output_dir=output_dir,
        penetrations_pct=penetrations,
        screen=screen,
        scenarios=scenarios,
        cache=None if no_cache else SolveCache(cache_dir),
        study_config_path=config,
    ).execute()
    samples = result.samples
    csv_path = result.csv_path
    hc_sg = result.hc_sg_pct
    hc_of = result.hc_of_pct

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
    bc_sg = result.binding_criterion_sg
    bc_of = result.binding_criterion_of
    sg_by_scenario = result.hc_sg_by_scenario
    of_by_scenario = result.hc_of_by_scenario
    console.print(f"[green]ICA-SG HC: {hc_sg:g}%[/green]")
    console.print(f"[green]ICA-OF HC: {hc_of:g}%[/green]")
    from dss_grid.hosting_capacity import binding_scenario as _binding_scenario
    from dss_grid.hosting_capacity import hosting_capacity_kw
    from dss_grid.reporting.study import format_capacity_kw

    console.print(
        f"[green]ICA-SG capacity: {format_capacity_kw(hosting_capacity_kw(samples), hc_sg)}[/green]"
    )
    if sg_by_scenario:
        breakdown = ", ".join(
            f"{sc}: {sg_by_scenario[sc]:g}% (OF {of_by_scenario.get(sc, 0.0):g}%)"
            for sc in sorted(sg_by_scenario)
        )
        console.print(f"[cyan]Per-scenario: {breakdown}[/cyan]")
        binding_scenario = _binding_scenario(samples)
        console.print(f"[cyan]Binding scenario: {binding_scenario}[/cyan]")
    console.print(f"[green]Binding criterion (ICA-SG): {bc_sg}[/green]")
    console.print(f"[green]Binding criterion (ICA-OF): {bc_of}[/green]")
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command("hca-map")
def hca_map(
    root: Path,
    output_dir: Path = Path("runs/hca-map"),
    workers: int = 0,
    upper_pu: float | None = typer.Option(
        None, "--upper-pu", help="Upper voltage limit (beats --config)"
    ),
    lower_pu: float | None = typer.Option(
        None, "--lower-pu", help="Lower voltage limit (beats --config)"
    ),
    xfmr_max_pu: float | None = typer.Option(
        None, "--xfmr-max-pu", help="Transformer loading limit (beats --config)"
    ),
    line_max_pu: float | None = typer.Option(
        None, "--line-max-pu", help="Line loading limit (beats --config)"
    ),
    voltage_step_pct: float | None = typer.Option(
        None, "--voltage-step-pct", help="Flicker step threshold, fraction (beats --config)"
    ),
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying defaults for every option not given explicitly"
    ),
    cache_dir: Path = typer.Option(Path("runs/.solve-cache"), "--cache-dir"),
    no_cache: bool = typer.Option(False, "--no-cache"),
) -> None:
    """Per-bus locational HC map across all discovered feeders (aggregated)."""
    from rich.console import Console
    from rich.progress import Progress
    from rich.table import Table

    from dss_grid import criteria
    from dss_grid.discover import find_feeders
    from dss_grid.hosting_capacity import locational_hosting_capacity
    from dss_grid.reporter import write_locational_hca_csv
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solve_cache import SolveCache

    console = Console()
    cfg = _load_config(config)
    screen = _screen(
        cfg,
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=xfmr_max_pu,
        line_max_pu=line_max_pu,
        voltage_step_pct=voltage_step_pct,
    )
    scenarios = (
        [{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]
        if cfg is not None
        else criteria.default_scenarios()
    )
    cache: SolveCache | None = None
    if not no_cache:
        cache = SolveCache(cache_dir)

    feeders = find_feeders(root)
    if not feeders:
        console.print(f"[yellow]No leaf feeders found under {root}[/yellow]")
        return

    write_run_provenance(
        output_dir,
        command="hca-map",
        master_file=root,
        config={
            "workers": workers,
            "feeder_count": len(feeders),
            "criteria_evaluated": list(criteria.LOCATIONAL_CRITERIA),
            "scenarios": scenarios,
            **screen.as_cache_params(),
            "cache_enabled": not no_cache,
        },
        extra={"feeder_count": len(feeders)},
    )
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
                    cache=cache,
                    scenarios=scenarios,
                    screen=screen,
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
    bess_dispatch: str = typer.Option(
        "charging",
        "--bess-dispatch",
        help="charging|idling|discharging — snapshot dispatch posture for the BESS",
    ),
    substation_sc_mva: float = typer.Option(350.0, help="Far-case fault level (assumed MVA)"),
    substation_xr_ratio: float = typer.Option(9.0, help="Far-case source X/R (assumed)"),
    size_bess: bool = typer.Option(
        False, "--size-bess", help="Bisect on BESS kW to find the minimum that holds criteria"
    ),
    output_dir: Path = Path("runs/private-wire"),
) -> None:
    """Plan 4: model a new private wire + remote solar/BESS and run grid-impact checks."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.studies import run_private_wire_study

    console = Console()
    if scenario not in {"near", "far"}:
        raise typer.BadParameter("--scenario must be near or far")
    if bess_dispatch not in {"charging", "idling", "discharging"}:
        raise typer.BadParameter("--bess-dispatch must be charging, idling, or discharging")
    console.print(
        f"[cyan]Building private wire: POC={poc}, {distance_km} km, {remote_pv_kw} kW PV[/cyan]"
    )

    from dss_grid.config import PrivateWireConfig

    cfg = PrivateWireConfig(
        point_of_connection=poc,
        line_length_km=distance_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=remote_bess_kw,
        remote_bess_kwh=remote_bess_kwh,
        allow_export=allow_export,
        scenario=scenario,
        bess_dispatch=bess_dispatch,
        substation_sc_mva=substation_sc_mva,
        substation_xr_ratio=substation_xr_ratio,
    )
    result = run_private_wire_study(
        master_file,
        cfg,
        size_bess=size_bess,
        output_dir=output_dir,
    )

    import pandas as pd

    rows = pd.read_csv(result["csv_path"]).to_dict("records")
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
    console.print(f"[green]Wrote {result['csv_path']}[/green]")


@app.command()
def crosscheck(
    master_file: Path, tol: float = 0.005, output_dir: Path = Path("runs/crosscheck")
) -> None:
    """Independent pandapower power-flow cross-check of OpenDSS bus voltages."""
    import pandas as pd
    from rich.console import Console
    from rich.table import Table

    from dss_grid.crosscheck import solve_pandapower
    from dss_grid.run_context import write_run_provenance

    console = Console()
    result = solve_pandapower(master_file)
    if not result.converged:
        console.print("[red]pandapower power flow did not converge[/red]")
        raise typer.Exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)
    write_run_provenance(
        output_dir,
        command="crosscheck",
        master_file=master_file,
        config={"tol": tol},
    )
    rows = [
        {"Bus": b, "OpenDSS p.u.": o, "pandapower p.u.": p, "abs diff": d}
        for b, (o, p, d) in sorted(result.comparison.items(), key=lambda kv: -kv[1][2])
    ]
    if result.skipped_elements:
        for element_class, count in sorted(result.skipped_elements.items()):
            # NaN keeps the numeric columns numeric (the report figure reads
            # them); the row names what the pandapower model did not convert.
            rows.append(
                {
                    "Bus": f"SKIPPED {element_class} ({count})",
                    "OpenDSS p.u.": float("nan"),
                    "pandapower p.u.": float("nan"),
                    "abs diff": float("nan"),
                }
            )
    csv_path = RunArtifacts(output_dir).path("crosscheck")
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
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying ladder/scenarios/criterion thresholds"
    ),
    cache_dir: Path = typer.Option(Path("runs/.solve-cache"), "--cache-dir"),
    no_cache: bool = typer.Option(False, "--no-cache"),
) -> None:
    """Compare hosting capacity with voltage controls active vs disabled."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import controls_comparison
    from dss_grid.reporter import write_controls_comparison_csv
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solve_cache import SolveCache

    console = Console()
    cfg = _load_config(config)
    result = controls_comparison(
        master_file,
        penetrations_pct=list(cfg.hca_penetrations_pct) if cfg else None,
        scenarios=(
            [{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]
            if cfg
            else None
        ),
        screen=_screen(cfg),
        cache=None if no_cache else SolveCache(cache_dir),
    )
    write_run_provenance(
        output_dir,
        command="controls",
        master_file=master_file,
        config={
            "cache_enabled": not no_cache,
            **({"study_config": str(config)} if config else {}),
        },
    )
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
    upper_pu: float | None = typer.Option(None, "--upper-pu", help="Beats --config"),
    lower_pu: float | None = typer.Option(None, "--lower-pu", help="Beats --config"),
    xfmr_max_pu: float | None = typer.Option(None, "--xfmr-max-pu", help="Beats --config"),
    line_max_pu: float | None = typer.Option(None, "--line-max-pu", help="Beats --config"),
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying bounds for options not given explicitly"
    ),
) -> None:
    """Run a 24-step QSTS with synthetic load/PV shapes and write per-step CSV."""
    from dataclasses import asdict

    from rich.console import Console
    from rich.table import Table

    from dss_grid import criteria
    from dss_grid.reporter import write_timeseries_csv
    from dss_grid.results import dump_result_json
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solver import solve_timeseries

    console = Console()
    cfg = _load_config(config)
    results = solve_timeseries(
        master_file,
        n_steps=n_steps,
        penetration_pct=penetration_pct,
        screen=_screen(
            cfg,
            upper_pu=upper_pu,
            lower_pu=lower_pu,
            transformer_max_pu=xfmr_max_pu,
            line_max_pu=line_max_pu,
        ),
    )
    write_run_provenance(
        output_dir,
        command="timeseries",
        master_file=master_file,
        config={
            "n_steps": n_steps,
            "penetration_pct": penetration_pct,
            "criteria_evaluated": list(criteria.QSTS_CRITERIA),
        },
        extra={"n_steps": n_steps, "penetration_pct": penetration_pct},
    )
    csv_path = write_timeseries_csv(output_dir, results)
    dump_result_json(
        output_dir,
        "timeseries",
        {
            "steps": [asdict(r) for r in results],
            "criteria_evaluated": list(criteria.QSTS_CRITERIA),
        },
    )

    table = Table(title=f"QSTS ({n_steps} steps): {master_file}")
    table.add_column("Step")
    table.add_column("Hour", justify="right")
    table.add_column("Min p.u.", justify="right")
    table.add_column("Max p.u.", justify="right")
    table.add_column("Losses %", justify="right")
    table.add_column("Violations", justify="right")
    for r in results:
        total_v = (
            r.n_overvoltages
            + r.n_undervoltages
            + r.n_xfmr_overloads
            + r.n_line_overloads
            + (1 if r.reverse_flow else 0)
        )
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
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying ladder/bounds/scenarios"
    ),
    cache_dir: Path = typer.Option(Path("runs/.solve-cache"), "--cache-dir"),
    no_cache: bool = typer.Option(False, "--no-cache"),
) -> None:
    """Run a threshold/assumption sensitivity sweep and write CSV + study report."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import sensitivity_sweep
    from dss_grid.reporter import write_sensitivity_csv
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solve_cache import SolveCache

    console = Console()
    cfg = _load_config(config)
    rows = sensitivity_sweep(
        master_file,
        base_screen=_screen(cfg),
        penetrations_pct=list(cfg.hca_penetrations_pct) if cfg else None,
        scenarios=(
            [{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]
            if cfg
            else None
        ),
        cache=None if no_cache else SolveCache(cache_dir),
    )
    write_run_provenance(
        output_dir,
        command="sensitivity",
        master_file=master_file,
        config={"study_config": str(config)} if config else None,
    )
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
def protection(
    master_file: Path,
    sweep: str = typer.Option("0,50,100", help="Comma-separated PV penetration %s"),
    margin_pct: float | None = typer.Option(
        None, "--margin-pct", help="Coordination-margin erosion threshold (percent)"
    ),
    output_dir: Path = typer.Option(Path("runs/protection"), "--output-dir"),
) -> None:
    """Report fault-current/protection impact of PV penetration, bus by bus.

    Reads interrupting ratings from ``<master_dir>/interrupting_ratings.yaml``
    when present (bus/device name -> kA); with no ratings file, every bus is
    reported unflagged (the criterion is informational only in that case).
    """
    from rich.console import Console
    from rich.table import Table

    from dss_grid.criteria import Screen
    from dss_grid.hosting_capacity import protection_report
    from dss_grid.protection import parse_interrupting_ratings
    from dss_grid.reporter import write_protection_csv
    from dss_grid.run_context import write_run_provenance

    console = Console()
    try:
        penetrations = [float(x) for x in sweep.split(",") if x.strip()]
    except ValueError as exc:
        console.print(f"[red]Invalid --sweep value {sweep!r}: {exc}[/red]")
        raise typer.Exit(1) from exc

    ratings = parse_interrupting_ratings(master_file)
    rows = protection_report(
        master_file,
        penetrations,
        screen=Screen.defaults().merged(
            interrupting_ratings=ratings or None, protection_margin_pct=margin_pct
        ),
    )
    write_run_provenance(
        output_dir,
        command="protection",
        master_file=master_file,
        config={"sweep": penetrations, "margin_pct": margin_pct, "ratings": ratings},
    )
    csv_path = write_protection_csv(output_dir, rows)

    table = Table(title=f"Protection impact: {master_file}")
    table.add_column("Bus")
    table.add_column("Baseline (kA)", justify="right")
    table.add_column("Max-pen (kA)", justify="right")
    table.add_column("Delta (kA)", justify="right")
    table.add_column("Rating (kA)", justify="right")
    table.add_column("Flagged", justify="right")
    for r in rows:
        table.add_row(
            r["Bus"],
            f"{r['Baseline Isc (kA)']:.3f}",
            f"{r['Max-penetration Isc (kA)']:.3f}",
            f"{r['Delta (kA)']:+.3f}",
            f"{r['Rating (kA)']:.3f}" if r["Rating (kA)"] != "" else "",
            "Y" if r["Flagged"] else "N",
        )
    console.print(table)
    n_flagged = sum(1 for r in rows if r["Flagged"])
    console.print(f"[green]{n_flagged}/{len(rows)} buses flagged[/green]")
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def smart_inverter(
    master_file: Path,
    mode: str = typer.Option("volt-var", help="volt-var|volt-watt"),
    output_dir: Path = typer.Option(Path("runs/smart-inverter"), "--output-dir"),
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying ladder/scenarios/criterion thresholds"
    ),
    cache_dir: Path = typer.Option(Path("runs/.solve-cache"), "--cache-dir"),
    no_cache: bool = typer.Option(False, "--no-cache"),
) -> None:
    """Compare hosting capacity with plain PV vs IEEE 1547-2018 smart-inverter PV."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import smart_inverter_comparison
    from dss_grid.reporter import write_smart_inverter_csv
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solve_cache import SolveCache

    if mode not in {"volt-var", "volt-watt"}:
        raise typer.BadParameter("--mode must be volt-var or volt-watt")

    console = Console()
    cfg = _load_config(config)
    result = smart_inverter_comparison(
        master_file,
        mode=mode,
        penetrations_pct=list(cfg.hca_penetrations_pct) if cfg else None,
        scenarios=(
            [{"name": s.name, "load_mult": s.load_mult} for s in cfg.scenarios.scenarios]
            if cfg
            else None
        ),
        screen=_screen(cfg),
        cache=None if no_cache else SolveCache(cache_dir),
    )
    write_run_provenance(
        output_dir, command="smart-inverter", master_file=master_file, config={"mode": mode}
    )
    csv_path = write_smart_inverter_csv(output_dir, result)

    table = Table(title=f"Smart-inverter ({mode}) comparison: {master_file}")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_row("HC plain (ICA-SG %)", f"{result['hc_plain_sg']:g}")
    table.add_row("HC smart (ICA-SG %)", f"{result['hc_smart_sg']:g}")
    table.add_row("HC plain (ICA-OF %)", f"{result['hc_plain_of']:g}")
    table.add_row("HC smart (ICA-OF %)", f"{result['hc_smart_of']:g}")
    table.add_row("Delta ICA-SG (pp)", f"{result['delta_sg']:g}")
    table.add_row("Delta ICA-OF (pp)", f"{result['delta_of']:g}")
    console.print(table)
    console.print(f"[green]Wrote {csv_path}[/green]")


@app.command()
def stochastic(
    master_file: Path,
    sweep: str | None = typer.Option(
        None, help="Comma-separated PV penetration %s (default: the --config ladder "
        "or 0,25,50,100; explicit option beats config)"
    ),
    n_trials: int = typer.Option(50, "--n-trials"),
    seed: int = typer.Option(0, "--seed"),
    cache_dir: Path = typer.Option(Path("runs/.solve-cache"), "--cache-dir"),
    output_dir: Path = typer.Option(Path("runs/stochastic"), "--output-dir"),
    config: Path | None = typer.Option(
        None, "--config", help="Study YAML supplying the default penetration ladder"
    ),
) -> None:
    """Monte-Carlo PV-siting hosting-capacity distribution (P10/P50/P90)."""
    from dataclasses import asdict

    from rich.console import Console
    from rich.table import Table

    from dss_grid.hosting_capacity import stochastic_hosting_capacity
    from dss_grid.reporter import write_stochastic_csv
    from dss_grid.results import dump_result_json
    from dss_grid.run_context import write_run_provenance
    from dss_grid.solve_cache import SolveCache

    console = Console()
    cfg = _load_config(config)
    ladder_str = _pick(sweep, None, None)
    if ladder_str is not None:
        try:
            penetrations = [float(x) for x in ladder_str.split(",") if x.strip()]
        except ValueError as exc:
            console.print(f"[red]Invalid --sweep value {sweep!r}: {exc}[/red]")
            raise typer.Exit(1) from exc
    else:
        penetrations = (
            list(cfg.hca_penetrations_pct) if cfg is not None else [0.0, 25.0, 50.0, 100.0]
        )

    cache = SolveCache(cache_dir)
    result = stochastic_hosting_capacity(
        master_file,
        penetrations,
        n_trials=n_trials,
        seed=seed,
        cache=cache,
    )
    write_run_provenance(
        output_dir,
        command="stochastic",
        master_file=master_file,
        config={
            "sweep": penetrations,
            "n_trials": n_trials,
            "seed": seed,
            "criteria_evaluated": list(result.criteria_evaluated),
            "scenarios": result.scenarios,
        },
        extra={"seed": seed},
    )
    csv_path = write_stochastic_csv(output_dir, result)
    dump_result_json(output_dir, "stochastic", asdict(result))

    table = Table(title=f"Stochastic hosting capacity: {master_file}")
    table.add_column("Percentile")
    table.add_column("HC (%)", justify="right")
    table.add_row("P10", f"{result.p10_pct:g}")
    table.add_row("P50", f"{result.p50_pct:g}")
    table.add_row("P90", f"{result.p90_pct:g}")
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
def validate(
    master_file: Path,
    partner_dir: Path,
    output_dir: Path = typer.Option(Path("runs/validate"), "--output-dir"),
) -> None:
    """Measure replication agreement against a partner snapshot directory."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.validation import COUNT_FIELDS, failure_reasons
    from dss_grid.validation import validate as run_validate

    console = Console()
    result = run_validate(master_file, partner_dir, output_dir)
    table = Table(title="Validation metrics")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_column("Tolerance")
    for key, value in result["metrics"].items():
        if key in COUNT_FIELDS:
            continue
        table.add_row(key, f"{value:.6g}", f"{result['tolerances'][key]:.6g}")
    console.print(table)
    status = "[green]PASS[/green]" if result["passed"] else "[red]FAIL[/red]"
    console.print(f"Overall: {status}  (wrote {output_dir}/validation.json)")
    if not result["passed"]:
        from dss_grid.validation import ValidationMetrics

        metrics = ValidationMetrics(**result["metrics"])
        for reason in failure_reasons(metrics, result["tolerances"]):
            console.print(f"[red]{reason}[/red]")
        raise typer.Exit(code=1)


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


@app.command()
def mcp(
    root: Path | None = typer.Option(
        None,
        "--root",
        help=(
            "Confine every tool's *_file/*_dir arguments to this directory tree, "
            "rejecting any that resolve outside it. Solving a caller-supplied model "
            "still executes the OpenDSS script it contains — treat models from "
            "untrusted sources as untrusted input regardless of --root."
        ),
    ),
) -> None:
    """Serve the agent tool registry over MCP stdio (for any MCP client).

    Client config: {"command": "dss-grid", "args": ["mcp"]}. Requires the
    ``[mcp]`` extra (``pip install 'dss-grid[mcp]'``).
    """
    try:
        from dss_grid.mcp_server import serve_stdio
    except ImportError as exc:
        raise typer.BadParameter(
            "Install the MCP extra: pip install 'dss-grid[mcp]'"
        ) from exc
    serve_stdio(root=root)


runs_app = typer.Typer(help="Inspect recorded runs via their manifest.json provenance.")
app.add_typer(runs_app, name="runs")


@runs_app.command("list")
def runs_list(root: Path = typer.Argument(Path("runs"))) -> None:
    """Tabulate every run directory under ROOT from its manifest.json."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.runs_registry import scan_runs

    console = Console()
    records = scan_runs(root)
    records.sort(key=lambda r: r.created_utc or "", reverse=True)

    table = Table(title=f"Runs under {root}")
    table.add_column("Run dir")
    table.add_column("Command")
    table.add_column("Created (UTC)")
    table.add_column("Version")
    table.add_column("HC-SG %", justify="right")
    table.add_column("HC-OF %", justify="right")
    table.add_column("Validation")
    table.add_column("Stochastic P50 %", justify="right")
    for r in records:
        table.add_row(
            r.path.name,
            r.command or "-",
            r.created_utc or "-",
            r.dss_grid_version or "-",
            f"{r.hc_sg_pct:g}" if r.hc_sg_pct is not None else "-",
            f"{r.hc_of_pct:g}" if r.hc_of_pct is not None else "-",
            "-"
            if r.validation_passed is None
            else ("PASS" if r.validation_passed else "FAIL"),
            f"{r.stochastic_p50_pct:g}" if r.stochastic_p50_pct is not None else "-",
        )
    console.print(table)


@runs_app.command("diff")
def runs_diff(dir_a: Path, dir_b: Path) -> None:
    """Explain why two run directories' results differ (or flag a regression).

    Exits with code 2 (distinct from the generic error code 1) when the two
    runs had identical inputs, config, and dss-grid version, yet produced a
    different result — the signal that something silently changed behavior.
    """
    from rich.console import Console

    from dss_grid.runs_registry import diff_runs

    console = Console()
    diff = diff_runs(dir_a, dir_b)
    console.print(f"[bold]Diff: {dir_a} vs {dir_b}[/bold]")
    console.print(f"Input changes: {diff.input_changes or 'none'}")
    console.print(f"Config changes: {diff.config_changes or 'none'}")
    console.print(f"Version change: {diff.version_change or 'none'}")
    console.print(f"Commit change: {diff.commit_change or 'none'}")
    for key, (va, vb) in diff.result_deltas.items():
        console.print(f"{key}: {va} -> {vb}")
    if diff.same_inputs_different_results:
        console.print(
            "[red]WARNING: identical inputs/config/version produced different "
            "results — investigate before trusting either run.[/red]"
        )
        raise typer.Exit(code=2)
    if diff.code_changed and any(a != b for a, b in diff.result_deltas.values()):
        console.print(
            "Results differ, but the code changed (version/commit) — not "
            "flagged as a regression."
        )


if __name__ == "__main__":
    app()
