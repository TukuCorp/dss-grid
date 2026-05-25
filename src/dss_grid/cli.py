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
    raise NotImplementedError("Phase 1")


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
