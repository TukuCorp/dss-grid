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
def discover(root: Path) -> None:
    """Walk ``root`` and list every discovered (station, feeder, master_file)."""
    raise NotImplementedError("Phase 2")


@app.command()
def solve(master_file: Path, output_dir: Path = Path("runs/snapshot")) -> None:
    """Snapshot solve + violation checks. Writes partner-compatible CSVs."""
    from rich.console import Console
    from rich.table import Table

    from dss_grid.reporter import write_snapshot_csvs
    from dss_grid.solver import analyze_snapshot

    console = Console()
    analysis = analyze_snapshot(master_file)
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
    """PV hosting-capacity sweep."""
    raise NotImplementedError("Phase 3")


@app.command()
def report(run_dir: Path, llm: bool = False) -> None:
    """Render Plotly HTML + markdown report for a completed run."""
    raise NotImplementedError("Phase 4")


@app.command()
def agent(
    goal: str,
    provider: str = typer.Option(
        "none", help="LLM provider: 'none' | 'anthropic' | 'openai-compatible'"
    ),
) -> None:
    """Run the orchestrator agent: plan → execute tools → write report."""
    raise NotImplementedError("Phase 5")


if __name__ == "__main__":
    app()
