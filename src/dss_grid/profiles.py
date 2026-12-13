"""Real solar/load profile ingestion for TEA and QSTS.

Lets ``run_tea_study`` and ``solve_timeseries`` consume a real load CSV and
an offline-cached PVWatts solar shape instead of the synthetic day-shapes,
so grid impact and economics are driven by the same, real profile. All
fetches are offline-cache-only unless an explicit API key is supplied (no
network calls in tests, per CON-002).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

INDUSTRIAL_LOAD_SHAPE_24: list[float] = [
    0.55,
    0.55,
    0.55,
    0.55,
    0.55,
    0.60,
    0.70,
    0.85,
    0.95,
    1.00,
    1.00,
    1.00,
    0.95,
    1.00,
    1.00,
    1.00,
    0.95,
    0.85,
    0.75,
    0.70,
    0.65,
    0.60,
    0.58,
    0.55,
]


class ProfileCacheMissing(Exception):
    """Raised when a real profile is requested but no cache/fetch is available."""


def load_profile_csv(path: Path, column: str = "kw") -> list[float]:
    """Read the named column of ``path`` as a list of floats."""
    import pandas as pd

    df = pd.read_csv(path)
    return [float(v) for v in df[column]]


def industrial_load_shape_24() -> list[float]:
    """Return the 24 documented industrial-archetype values (per-unit of peak)."""
    return list(INDUSTRIAL_LOAD_SHAPE_24)


def resample_8760_to_24(profile_8760: Sequence[float]) -> list[float]:
    """Average each clock-hour across all days of an 8760 profile."""
    profile_8760 = list(profile_8760)
    n_days = len(profile_8760) // 24
    if n_days == 0:
        raise ValueError("profile_8760 must contain at least 24 values")
    totals = [0.0] * 24
    for day in range(n_days):
        for hour in range(24):
            totals[hour] += profile_8760[24 * day + hour]
    return [t / n_days for t in totals]


def shape_daily_load(load_kw: float, shape_24: Sequence[float]) -> list[float]:
    """Return an energy-conserving 24-h kW profile: sum equals 24 * load_kw."""
    shape_24 = list(shape_24)
    if len(shape_24) != 24:
        raise ValueError("shape_24 must contain exactly 24 values")
    mean_m = sum(shape_24) / 24.0
    if mean_m == 0:
        return [0.0] * 24
    return [load_kw * m / mean_m for m in shape_24]


def hourly_scenarios(
    n_steps: int = 24,
    load_shape: Sequence[float] | None = None,
    pv_shape: Sequence[float] | None = None,
) -> list[dict[str, float | str]]:
    """Build S4 hourly scenario list with optional PV multiplier."""
    from dss_grid.solver import synthetic_load_shape, synthetic_pv_shape

    if load_shape is not None and len(load_shape) != n_steps:
        raise ValueError(f"load_shape length {len(load_shape)} != n_steps {n_steps}")
    if pv_shape is not None and len(pv_shape) != n_steps:
        raise ValueError(f"pv_shape length {len(pv_shape)} != n_steps {n_steps}")
    load = list(load_shape) if load_shape is not None else synthetic_load_shape(n_steps)
    pv = list(pv_shape) if pv_shape is not None else synthetic_pv_shape(n_steps)
    return [{"name": f"h{i:02d}", "load_mult": float(load[i]), "pv_mult": float(pv[i])} for i in range(n_steps)]  # noqa: E501
def _pvwatts_cache_path(cache_dir: Path, lat: float, lon: float, year: int) -> Path:
    return Path(cache_dir) / f"pvwatts_{lat}_{lon}_{year}.json"


def pvwatts_pv_profile(
    lat: float,
    lon: float,
    *,
    cache_dir: Path,
    year: int = 2020,
    api_key: str | None = None,
) -> list[float]:
    """Return an 8760 per-unit AC PV profile from a PVWatts v8 cache or live fetch.

    Reads ``cache_dir/pvwatts_<lat>_<lon>_<year>.json`` if present. Otherwise,
    when ``api_key`` (or the ``PVWATTS_API_KEY`` environment variable) is set,
    fetches from the PVWatts v8 API and writes the cache. Raises
    ``ProfileCacheMissing`` when neither a cache nor an API key is available.
    """
    import os

    cache_dir = Path(cache_dir)
    cache_path = _pvwatts_cache_path(cache_dir, lat, lon, year)
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    key = api_key or os.environ.get("PVWATTS_API_KEY")
    if not key:
        raise ProfileCacheMissing(
            f"No cached PVWatts profile at {cache_path} and no PVWATTS_API_KEY set; "
            "supply api_key or pre-populate the cache."
        )

    import httpx

    response = httpx.get(
        "https://developer.nrel.gov/api/pvwatts/v8.json",
        params={
            "api_key": key,
            "lat": lat,
            "lon": lon,
            "system_capacity": 1,
            "azimuth": 180,
            "tilt": abs(lat),
            "array_type": 1,
            "module_type": 0,
            "losses": 14,
            "dataset": "nsrdb",
        },
        timeout=30.0,
    )
    response.raise_for_status()
    ac = response.json()["outputs"]["ac"]
    profile = [v / 1000.0 for v in ac]  # W/kW -> per-unit of 1 kW system_capacity

    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(profile), encoding="utf-8")
    return profile
