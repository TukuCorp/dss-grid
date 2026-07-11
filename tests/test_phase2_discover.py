"""Phase 2 — feeder discovery + multi-feeder orchestration."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.discover import FeederRef, find_feeders

pytestmark = pytest.mark.slow

REF_ROOT = (
    Path(__file__).resolve().parents[1]
    / "ref"
    / "UDICO Hosting Capacity Analysis"
    / "opendss"
    / "22kVPowerNetwork"
)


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


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
def test_find_feeders_on_partner_tree() -> None:
    feeders = find_feeders(REF_ROOT)
    pairs = {(f.station, f.feeder) for f in feeders}
    # The two TuyHa feeders must be found; the station rollup must NOT be.
    assert ("TuyHaStation3T", "475") in pairs
    assert ("TuyHaStation3T", "477") in pairs
    assert not any(f.feeder == "TuyHaStation3T" for f in feeders)


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
def test_solve_all_parallel() -> None:
    from dss_grid.solver import solve_all

    station = REF_ROOT / "TuyHaStation3T"
    feeders = [f for f in find_feeders(station) if f.feeder in {"475", "477"}]
    assert len(feeders) == 2
    results = solve_all(feeders, max_workers=2)
    assert set(results) == set(feeders)
    by_feeder = {f.feeder: results[f] for f in feeders}
    # 475 is heavily overloaded; 477 has only its single DAIDAT transformer
    # marginally over (1.04 p.u.) and no line overloads — matches the partner.
    assert by_feeder["475"].result.converged
    assert len(by_feeder["475"].transformer_overloads) == 15
    assert len(by_feeder["475"].line_overloads) == 4
    assert by_feeder["477"].result.converged
    assert len(by_feeder["477"].transformer_overloads) == 1
    assert len(by_feeder["477"].line_overloads) == 0
