"""Plan 2, Phase 2 — Per-bus locational HC sweep."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.hosting_capacity import LocationalHCResult, candidate_buses


def test_candidate_buses_imports() -> None:
    assert callable(candidate_buses)


def test_locational_hc_result_dataclass() -> None:
    r = LocationalHCResult(
        bus="test_bus",
        hc_kva=500.0,
        kv=22.0,
        phases=3,
        distance_km=5.0,
        binding_criterion="overvoltage",
    )
    assert r.bus == "test_bus"
    assert r.hc_kva == 500.0
    assert r.distance_km == 5.0


def test_locational_hc_result_with_feeder() -> None:
    r = LocationalHCResult(
        bus="bus_a",
        hc_kva=100.0,
        kv=0.4,
        phases=3,
        distance_km=1.0,
        binding_criterion="",
        feeder="FeederA",
    )
    assert r.feeder == "FeederA"


def test_write_locational_hca_csv_imports() -> None:
    from dss_grid.reporter import write_locational_hca_csv

    assert callable(write_locational_hca_csv)


def test_write_locational_hca_csv_creates_file(tmp_path: Path) -> None:
    from dss_grid.reporter import write_locational_hca_csv

    results = [
        LocationalHCResult(
            bus="bus_a",
            hc_kva=500.0,
            kv=22.0,
            phases=3,
            distance_km=5.0,
            binding_criterion="overvoltage",
        ),
        LocationalHCResult(
            bus="bus_b",
            hc_kva=0.0,
            kv=22.0,
            phases=3,
            distance_km=8.0,
            binding_criterion="xfmr_overload",
        ),
    ]
    path = write_locational_hca_csv(tmp_path, results)
    assert path.exists()
    content = path.read_text()
    assert "bus_a" in content
    assert "bus_b" in content
    assert "HC_kVA" in content
    assert "500.0" in content


def test_locational_hc_imports() -> None:
    from dss_grid.hosting_capacity import locational_hosting_capacity

    assert callable(locational_hosting_capacity)


def test_candidate_buses_on_mini(tmp_path: Path) -> None:
    pytest.importorskip("opendssdirect")
    from pathlib import Path

    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    buses = candidate_buses(mini)
    assert len(buses) > 0


def test_locational_hc_populates_binding_criterion() -> None:
    pytest.importorskip("opendssdirect")
    from pathlib import Path

    from dss_grid.hosting_capacity import candidate_buses, locational_hosting_capacity

    mini = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
    lv_bus = next(b for b in candidate_buses(mini) if b[0] == "lv")
    results = locational_hosting_capacity(
        mini,
        buses=[lv_bus],
        hi=600.0,
        tol_kva=10.0,
        max_workers=1,
    )
    assert len(results) == 1
    # "lv" hits the transformer's 500 kVA rating well before the 600 kVA
    # search ceiling, so the binding criterion must be populated, not "".
    assert results[0].binding_criterion != ""
    assert results[0].hc_kva < 600.0
