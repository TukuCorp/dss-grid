"""PHASE-03 — real solar/load profile ingestion (``dss_grid.profiles``)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "profiles"


def test_industrial_shape_length_and_range() -> None:
    from dss_grid.profiles import industrial_load_shape_24

    shape = industrial_load_shape_24()
    assert len(shape) == 24
    assert all(0.5 <= v <= 1.0 for v in shape)


def test_shape_daily_load_conserves_energy() -> None:
    from dss_grid.profiles import industrial_load_shape_24, shape_daily_load

    daily = shape_daily_load(100.0, industrial_load_shape_24())
    assert sum(daily) == pytest.approx(2400.0)


def test_resample_8760_to_24() -> None:
    from dss_grid.profiles import resample_8760_to_24

    # Two synthetic "days": day 0 flat at 0.0, day 1 flat at 1.0. Averaging
    # each clock-hour across the two days gives exactly 0.5 for every hour —
    # a clean demonstration of the clock-hour-mean resampling (Spec §4)
    # without a period-alignment artifact (a period-2 tiled input would
    # collide with the 24-column stride and never average toward 0.5).
    profile = [0.0] * 24 + [1.0] * 24
    result = resample_8760_to_24(profile)
    assert result == pytest.approx([0.5] * 24)


def test_resample_8760_to_24_rejects_short_input() -> None:
    from dss_grid.profiles import resample_8760_to_24

    with pytest.raises(ValueError):
        resample_8760_to_24([0.1] * 10)


def test_pvwatts_offline_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from dss_grid.profiles import ProfileCacheMissing, pvwatts_pv_profile

    monkeypatch.delenv("PVWATTS_API_KEY", raising=False)
    with pytest.raises(ProfileCacheMissing):
        pvwatts_pv_profile(10.72, 106.95, cache_dir=tmp_path)


def test_pvwatts_reads_cache(tmp_path: Path) -> None:
    from dss_grid.profiles import pvwatts_pv_profile

    cache_file = tmp_path / "pvwatts_10.72_106.95_2020.json"
    cache_file.write_text(json.dumps([0.5] * 8760), encoding="utf-8")

    profile = pvwatts_pv_profile(10.72, 106.95, cache_dir=tmp_path)

    assert len(profile) == 8760
    assert all(v == 0.5 for v in profile)


def test_solve_timeseries_rejects_wrong_length() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.solver import solve_timeseries

    with pytest.raises(ValueError):
        solve_timeseries(MINI, n_steps=24, load_shape=[1.0] * 23)


def test_solve_timeseries_accepts_custom_shapes() -> None:
    pytest.importorskip("opendssdirect")
    from dss_grid.solver import solve_timeseries

    results = solve_timeseries(
        MINI,
        n_steps=4,
        load_shape=[0.5, 0.6, 0.7, 0.8],
        pv_shape=[0.0, 0.2, 0.4, 0.6],
    )
    assert len(results) == 4


class _FakeREoptClient:
    """Stand-in for REoptClient that skips fixture-hash lookup entirely."""

    def __init__(self, cache_dir: Path, **kwargs: object) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.api_key = None
        self.cache_hits = 0

    def solve_many(self, payloads: list[dict], workers: int = 4) -> list[dict]:
        return [{} for _ in payloads]


def test_run_tea_study_default_unchanged(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import dss_grid.reopt_client as reopt_client_mod
    import dss_grid.tea as tea_mod

    recorded: dict[str, object] = {}
    real_build = tea_mod.build_8760_profiles

    def _recording_build_8760_profiles(load_24, pv_24):
        recorded["load_24"] = list(load_24)
        recorded["pv_24"] = list(pv_24)
        return real_build(load_24, pv_24)

    monkeypatch.setattr(tea_mod, "build_8760_profiles", _recording_build_8760_profiles)
    monkeypatch.setattr(reopt_client_mod, "REoptClient", _FakeREoptClient)

    from dss_grid.config import load_tea_config
    from dss_grid.studies import run_tea_study

    run_tea_study(
        MINI,
        load_tea_config({"scenario": "baseline"}),
        from_run=None,
        output_dir=tmp_path,
    )

    assert recorded["load_24"] == [1000.0] * 24
    assert recorded["pv_24"] == (
        [0.0] * 6
        + [0.08, 0.25, 0.5, 0.72, 0.88, 0.98, 1.0, 0.95, 0.78, 0.5, 0.2, 0.05]
        + [0.0] * 6
    )


def test_run_tea_study_uses_load_profile_csv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import dss_grid.reopt_client as reopt_client_mod

    monkeypatch.setattr(reopt_client_mod, "REoptClient", _FakeREoptClient)

    from dss_grid.config import load_tea_config
    from dss_grid.studies import run_tea_study

    results = run_tea_study(
        MINI,
        load_tea_config({"scenario": "baseline"}),
        from_run=None,
        output_dir=tmp_path,
        load_profile_csv=FIXTURES / "load_8760_sample.csv",
        pv_profile_csv=FIXTURES / "pv_8760_sample.json",
    )
    assert len(results) == 1

    meta = json.loads((tmp_path / "run_meta.json").read_text(encoding="utf-8"))
    assert meta["load_profile"] == str(FIXTURES / "load_8760_sample.csv")
    assert meta["pv_profile"] == str(FIXTURES / "pv_8760_sample.json")
