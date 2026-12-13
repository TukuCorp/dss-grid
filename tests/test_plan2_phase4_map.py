"""Plan 2, Phase 4 — Locational HC map figure + CLI."""

from __future__ import annotations

import pytest


def test_hca_map_cli_imports() -> None:
    from dss_grid.cli import app

    assert app is not None


def test_fig_hc_map_imports() -> None:
    from dss_grid.reporter import _fig_hc_map

    assert callable(_fig_hc_map)


def test_fig_hc_map_with_distance(tmp_path: pytest.TempPathFactory) -> None:
    import pandas as pd

    from dss_grid.reporter import _fig_hc_map

    df = pd.DataFrame(
        {
            "Bus": ["bus_a", "bus_b", "bus_c"],
            "HC_kVA": [100.0, 500.0, 50.0],
            "Distance_km": [1.0, 5.0, 10.0],
            "Feeder": ["FeederA", "FeederA", "FeederA"],
        }
    )
    fig = _fig_hc_map(df)
    assert fig is not None
    assert len(fig.data) == 1


def test_fig_hc_map_with_coords() -> None:
    import pandas as pd

    from dss_grid.reporter import _fig_hc_map

    df = pd.DataFrame(
        {
            "Bus": ["bus_a", "bus_b"],
            "HC_kVA": [200.0, 300.0],
            "x": [0.0, 1.0],
            "y": [0.0, 1.0],
            "Feeder": ["FeederA", "FeederB"],
        }
    )
    fig = _fig_hc_map(df)
    assert fig is not None


def test_fig_hc_map_no_data() -> None:
    import pandas as pd

    from dss_grid.reporter import _fig_hc_map

    df = pd.DataFrame({"Bus": [], "HC_kVA": []})
    fig = _fig_hc_map(df)
    assert fig is None


def test_write_locational_hca_csv_with_feeder(tmp_path: pytest.TempPathFactory) -> None:
    from dss_grid.hosting_capacity import LocationalHCResult
    from dss_grid.reporter import write_locational_hca_csv

    results = [
        LocationalHCResult(
            bus="bus_a",
            hc_kva=100.0,
            kv=22.0,
            phases=3,
            distance_km=5.0,
            binding_criterion="",
            feeder="FeederA",
        ),
        LocationalHCResult(
            bus="bus_b",
            hc_kva=0.0,
            kv=0.4,
            phases=1,
            distance_km=8.0,
            binding_criterion="",
            feeder="FeederB",
        ),
    ]
    path = write_locational_hca_csv(tmp_path, results)
    content = path.read_text()
    assert "FeederA" in content
    assert "FeederB" in content
