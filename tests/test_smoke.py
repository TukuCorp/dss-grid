"""Smoke tests — verify the package imports and CLI is wired up.

Real coverage lands in Phase 1 (checks) and Phase 3 (hosting capacity).
"""

from __future__ import annotations


def test_package_imports() -> None:
    import dss_grid

    assert dss_grid.__version__


def test_cli_app_exists() -> None:
    from dss_grid.cli import app

    assert app is not None


def test_config_models_construct() -> None:
    from pathlib import Path

    from dss_grid.config import HostingCapacityConfig, SnapshotConfig

    SnapshotConfig(master_file=Path("Master.dss"), output_dir=Path("out"))
    HostingCapacityConfig(master_file=Path("Master.dss"), output_dir=Path("out"))
