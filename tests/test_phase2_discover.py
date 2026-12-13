"""Phase 2 — feeder discovery + multi-feeder orchestration."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.discover import FeederRef, find_feeders

pytestmark = pytest.mark.slow



def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("! stub\n")


def test_find_feeders_synthetic(tmp_path: Path) -> None:
    # station rollup (no Loads.dss) -> excluded
    _touch(tmp_path / "Sta" / "Master.dss")
    _touch(tmp_path / "Sta" / "Lines.dss")
    # leaf feeder with loads -> included
    _touch(tmp_path / "Sta" / "fdr1" / "Master.dss")
    _touch(tmp_path / "Sta" / "fdr1" / "Loads.dss")
    # switch-only feeder with a reactor -> included
    _touch(tmp_path / "Sta" / "fdr2" / "Master.dss")
    _touch(tmp_path / "Sta" / "fdr2" / "Reactor.dss")
    # a directory with loads but no master -> excluded
    _touch(tmp_path / "Sta" / "notafeeder" / "Loads.dss")

    feeders = find_feeders(tmp_path)
    assert [(f.station, f.feeder) for f in feeders] == [("Sta", "fdr1"), ("Sta", "fdr2")]
    assert all(isinstance(f, FeederRef) for f in feeders)
    assert all(f.master_file.name == "Master.dss" for f in feeders)


def test_find_feeders_empty(tmp_path: Path) -> None:
    assert find_feeders(tmp_path) == []




