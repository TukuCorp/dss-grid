"""CLI-boundary error handling: bad user input should exit cleanly, not traceback."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from dss_grid.cli import app

runner = CliRunner()


def test_hca_invalid_sweep_exits_cleanly_instead_of_traceback(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "hca",
            "tests/fixtures/mini/Master.dss",
            "--sweep",
            "abc",
            "--output-dir",
            str(tmp_path / "hca"),
        ],
    )
    assert result.exit_code == 1
    assert not isinstance(result.exception, ValueError)
