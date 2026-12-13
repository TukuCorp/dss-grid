"""REopt scenario assembly and independent techno-economic calculations."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from dss_grid.config import TEAConfig
from dss_grid.run_artifacts import RunArtifacts


def build_8760_profiles(
    load_24: Sequence[float], pv_24: Sequence[float]
) -> tuple[list[float], list[float]]:
    """Expand representative daily shapes to a non-negative 8760-hour year.

    Weekend demand is reduced then renormalized so annual load energy equals
    365 times the input daily energy. Monthly PV factors add seasonality and
    are likewise normalized to conserve annual energy.
    """
    if len(load_24) != 24 or len(pv_24) != 24:
        raise ValueError("load_24 and pv_24 must each contain 24 hourly values")
    load = np.tile(np.maximum(np.asarray(load_24, dtype=float), 0), 365)
    pv = np.tile(np.maximum(np.asarray(pv_24, dtype=float), 0), 365)
    weekend = np.repeat([0.88 if day % 7 in (5, 6) else 1.0 for day in range(365)], 24)
    load *= weekend / weekend.mean()
    month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    monthly = np.array([0.92, 0.96, 1.00, 1.03, 1.01, 0.96, 0.94, 0.96, 1.00, 1.04, 1.02, 0.96])
    pv_factor = np.concatenate(
        [np.repeat(factor, days * 24) for factor, days in zip(monthly, month_days, strict=True)]
    )
    pv *= pv_factor / pv_factor.mean()
    return load.tolist(), pv.tolist()


def _levelized_tax_rate(cfg: TEAConfig) -> float:
    rates = [
        0.0
        if year <= cfg.cit_holiday_years
        else cfg.cit_standard_rate / 2
        if year <= cfg.cit_holiday_years + cfg.cit_reduction_years
        else cfg.cit_standard_rate
        for year in range(1, cfg.analysis_years + 1)
    ]
    weights = [1 / (1 + cfg.discount_rate) ** year for year in range(1, len(rates) + 1)]
    return float(np.average(rates, weights=weights))


def _rates_usd(cfg: TEAConfig) -> dict[str, float]:
    return {key: value / cfg.fx_vnd_per_usd for key, value in cfg.tariff_vnd_per_kwh.items()}


def _base_scenario(
    cfg: TEAConfig, profiles: tuple[Sequence[float], Sequence[float]], name: str
) -> dict[str, Any]:
    load, pv = profiles
    return {
        "Settings": {"time_steps_per_hour": 1},
        "Meta": {"scenario": name, "currency": "USD"},
        "Site": {"latitude": cfg.latitude, "longitude": cfg.longitude},
        "Financial": {
            "analysis_years": cfg.analysis_years,
            "offtaker_discount_rate_fraction": cfg.discount_rate,
            "offtaker_tax_rate_fraction": _levelized_tax_rate(cfg),
        },
        "ElectricLoad": {"loads_kw": list(load), "year": 2025},
        "ElectricTariff": {
            "tou_energy_rates_per_kwh": _hourly_tariff(cfg),
            "wholesale_rate": 0.0,
        },
        "PV": {"production_factor_series": list(pv), "max_kw": 0.0},
        "ElectricStorage": {"max_kw": 0.0, "max_kwh": 0.0},
    }


def _hourly_tariff(cfg: TEAConfig) -> list[float]:
    rates = _rates_usd(cfg)
    hourly: list[float] = []
    for day in range(365):
        sunday = day % 7 == 6
        for hour in range(24):
            if hour < 6:
                key = "off_peak"
            elif not sunday and 17 <= hour < 23:
                key = "peak"
            else:
                key = "standard"
            hourly.append(rates[key])
    return hourly


def build_baseline_scenario(
    cfg: TEAConfig, profiles: tuple[Sequence[float], Sequence[float]]
) -> dict[str, Any]:
    return _base_scenario(cfg, profiles, "baseline")


def build_rooftop_scenario(
    cfg: TEAConfig,
    profiles: tuple[Sequence[float], Sequence[float]],
    hca_cap_kw: float,
) -> dict[str, Any]:
    payload = _base_scenario(cfg, profiles, "rooftop")
    payload["PV"].update(
        {
            "max_kw": max(0.0, hca_cap_kw),
            "installed_cost_per_kw": cfg.pv_capex_usd_per_kw,
            "om_cost_per_kw": cfg.pv_om_usd_per_kw_year,
            "can_net_meter": False,
            "can_wholesale": False,
            "can_export_beyond_nem_limit": False,
        }
    )
    payload["ElectricStorage"].update(
        {
            "max_kw": max(0.0, hca_cap_kw),
            "max_kwh": max(0.0, 2 * hca_cap_kw),
            "installed_cost_per_kw": cfg.bess_capex_usd_per_kw,
            "installed_cost_per_kwh": cfg.bess_capex_usd_per_kwh,
        }
    )
    return payload


@dataclass(frozen=True)
class TEAResult:
    scenario: str
    npv_usd: float
    lcoe_usd_per_kwh: float
    irr: float | None
    simple_payback_years: float | None
    year1_bill_savings_usd: float
    bill_savings_fraction: float
    pv_kw: float
    storage_kw: float
    storage_kwh: float
    capital_cost_usd: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _result_root(response: dict[str, Any]) -> dict[str, Any]:
    return response.get("outputs", response.get("results", response))


def extract_metrics(response: dict[str, Any], scenario: str = "unknown") -> TEAResult:
    root = _result_root(response)
    financial = root.get("Financial", {})
    tariff = root.get("ElectricTariff", {})
    pv = root.get("PV", {})
    storage = root.get("ElectricStorage", {})
    cashflows = root.get("cashflows", financial.get("annual_cashflows", []))
    irr = calculate_irr(cashflows) if cashflows else financial.get("irr")
    payback = simple_payback(cashflows) if cashflows else financial.get("simple_payback_years")
    baseline = float(tariff.get("year_one_bill_before_tax", 0.0))
    after = float(tariff.get("year_one_bill_after_tax", baseline))
    savings = baseline - after
    return TEAResult(
        scenario=scenario,
        npv_usd=float(financial.get("npv", financial.get("npv_us_dollars", 0.0))),
        lcoe_usd_per_kwh=float(pv.get("lcoe_per_kwh", financial.get("lcoe", 0.0))),
        irr=irr,
        simple_payback_years=payback,
        year1_bill_savings_usd=savings,
        bill_savings_fraction=savings / baseline if baseline else 0.0,
        pv_kw=float(pv.get("size_kw", 0.0)),
        storage_kw=float(storage.get("size_kw", 0.0)),
        storage_kwh=float(storage.get("size_kwh", 0.0)),
        capital_cost_usd=float(financial.get("initial_capital_costs", 0.0)),
    )


def calculate_irr(cashflows: Sequence[float]) -> float | None:
    if not cashflows or not (min(cashflows) < 0 < max(cashflows)):
        return None
    lo, hi = -0.999, 10.0
    for _ in range(100):
        mid = (lo + hi) / 2
        npv = sum(value / (1 + mid) ** year for year, value in enumerate(cashflows))
        if npv > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def simple_payback(cashflows: Sequence[float]) -> float | None:
    """Years until cumulative cashflow first turns non-negative.

    Let ``C[y]`` be the cumulative cashflow through year ``y`` and ``y*`` be
    the smallest ``y >= 1`` with ``C[y] >= 0``. Returns
    ``(y* - 1) + |C[y* - 1]| / c[y*]`` — full years already elapsed, plus the
    fraction of year ``y*`` needed to recover the remaining outlay. Returns
    ``0.0`` when ``cashflows[0] >= 0`` (nothing to pay back), and ``None``
    when ``cashflows`` is empty or the series never recovers its outlay.
    """
    if not cashflows:
        return None
    if cashflows[0] >= 0:
        return 0.0

    cumulative = 0.0
    previous = 0.0
    for year, value in enumerate(cashflows):
        previous = cumulative
        cumulative += value
        if year >= 1 and cumulative >= 0:
            if value == 0:
                return float(year - 1)
            return (year - 1) + abs(previous) / value
    return None


def recompute_cashflow(
    cfg: TEAConfig,
    *,
    capital_cost_usd: float,
    year1_bill_savings_usd: float,
    pv_kw: float = 0.0,
    storage_kw: float = 0.0,
    storage_kwh: float = 0.0,
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for year in range(cfg.analysis_years + 1):
        if year == 0:
            net = -capital_cost_usd
            savings = tax = om = replacement = 0.0
        else:
            savings = year1_bill_savings_usd * (1 + cfg.tariff_escalation) ** (year - 1)
            om = pv_kw * cfg.pv_om_usd_per_kw_year + storage_kw * cfg.bess_om_usd_per_kw_year
            replacement = (
                storage_kwh * cfg.bess_capex_usd_per_kwh * cfg.bess_replacement_fraction
                if year == cfg.bess_replacement_year
                else 0.0
            )
            taxable = max(0.0, savings - om - replacement)
            if year <= cfg.cit_holiday_years:
                rate = 0.0
            elif year <= cfg.cit_holiday_years + cfg.cit_reduction_years:
                rate = cfg.cit_standard_rate / 2
            else:
                rate = cfg.cit_standard_rate
            tax = taxable * rate
            net = savings - om - replacement - tax
        rows.append(
            {
                "year": float(year),
                "savings_usd": savings,
                "om_usd": om,
                "replacement_usd": replacement,
                "tax_usd": tax,
                "net_cashflow_usd": net,
                "discounted_cashflow_usd": net / (1 + cfg.discount_rate) ** year,
            }
        )
    return rows


def validate_recompute(reopt_npv: float, recomputed_npv: float) -> float:
    denominator = max(abs(reopt_npv), 1.0)
    gap = abs(recomputed_npv - reopt_npv) / denominator
    if gap > 0.05:
        raise ValueError(f"Cashflow recompute NPV gap {gap:.1%} exceeds 5%")
    return gap


def _harvest_run_dir(run_dir: Path) -> dict[str, float]:
    """Extract TEA input values from one run directory's meta/CSV outputs."""
    import pandas as pd

    values: dict[str, float] = {}
    meta_path = run_dir / "run_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        for key in ("distance_km", "remote_pv_kw", "remote_bess_kw", "remote_bess_kwh"):
            if key in meta:
                values[key] = float(meta[key])
    hca_path = RunArtifacts(run_dir).path("hca")
    if hca_path.exists():
        frame = pd.read_csv(hca_path)
        feasible = frame[frame.get("Total violations", 1) == 0]
        if not feasible.empty:
            if "PV (kW)" in feasible.columns:
                values["hca_cap_kw"] = float(feasible["PV (kW)"].max())
            else:
                values["hca_cap_kw"] = float(feasible["PV penetration (%)"].max())
    pw_path = RunArtifacts(run_dir).path("private_wire")
    if pw_path.exists():
        row = pd.read_csv(pw_path).iloc[-1]
        values.update(
            remote_pv_kw=float(row.get("Remote PV (kW)", 0)),
            remote_bess_kw=float(row.get("Remote BESS (kW)", 0)),
            remote_bess_kwh=float(row.get("Remote BESS (kWh)", 0)),
        )
    return values


def read_run_inputs(run_dir: Path | None) -> dict[str, float]:
    if run_dir is None:
        return {}
    run_dir = Path(run_dir)
    values = _harvest_run_dir(run_dir)
    pw_subdir = run_dir / "private-wire"
    pw = RunArtifacts(pw_subdir)
    if (pw_subdir / "run_meta.json").exists() or pw.exists("private_wire"):
        values.update(_harvest_run_dir(pw_subdir))
    return values


def write_tea_outputs(
    output_dir: Path,
    results: Sequence[TEAResult],
    cashflows: Sequence[dict[str, float]],
) -> None:
    import pandas as pd

    output_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([result.to_dict() for result in results]).to_csv(
        RunArtifacts(output_dir).path("tea_results"), index=False
    )
    pd.DataFrame(cashflows).to_csv(RunArtifacts(output_dir).path("tea_cashflow"), index=False)


def wire_capex_usd(length_km: float, cfg: TEAConfig, *, far: bool = False) -> float:
    if length_km < 0:
        raise ValueError("length_km must be non-negative")
    return (
        cfg.wire_termination_usd
        + cfg.wire_usd_per_km * length_km
        + (cfg.substation_bay_usd if far else 0.0)
    )


def build_private_wire_scenario(
    cfg: TEAConfig,
    profiles: tuple[Sequence[float], Sequence[float]],
    run_inputs: dict[str, float],
    *,
    distance_km: float | None = None,
) -> dict[str, Any]:
    pv_kw = run_inputs.get("remote_pv_kw", run_inputs.get("hca_cap_kw", 1000.0))
    bess_kw = run_inputs.get("remote_bess_kw", 0.0)
    bess_kwh = run_inputs.get("remote_bess_kwh", 0.0)
    length = distance_km if distance_km is not None else run_inputs.get("distance_km", 10.0)
    payload = build_rooftop_scenario(cfg, profiles, pv_kw)
    payload["Meta"].update(
        {
            "scenario": "private-wire",
            "wire_distance_km": length,
            "fixed_capital_adder_usd": wire_capex_usd(length, cfg),
        }
    )
    payload["ElectricStorage"].update(
        {
            "min_kw": bess_kw,
            "min_kwh": bess_kwh,
            "max_kw": max(bess_kw, pv_kw),
            "max_kwh": max(bess_kwh, 2 * pv_kw),
        }
    )
    return payload


def build_far_scenario(
    cfg: TEAConfig,
    profiles: tuple[Sequence[float], Sequence[float]],
    run_inputs: dict[str, float],
    *,
    distance_km: float | None = None,
) -> dict[str, Any]:
    payload = build_private_wire_scenario(cfg, profiles, run_inputs, distance_km=distance_km)
    payload["Meta"]["scenario"] = "far"
    length = float(payload["Meta"]["wire_distance_km"])
    payload["Meta"]["fixed_capital_adder_usd"] = wire_capex_usd(length, cfg, far=True)
    return payload


def interpolate_breakeven(points: Sequence[tuple[float, float]]) -> float | None:
    ordered = sorted(points)
    for (x1, y1), (x2, y2) in pairwise(ordered):
        if y1 == 0:
            return x1
        if y1 * y2 < 0:
            return x1 + (x2 - x1) * (-y1) / (y2 - y1)
    if ordered and ordered[-1][1] == 0:
        return ordered[-1][0]
    return None


def breakeven_distance_sweep(
    cfg: TEAConfig,
    profiles: tuple[Sequence[float], Sequence[float]],
    run_inputs: dict[str, float],
    client: Any,
    *,
    far: bool = False,
) -> list[dict[str, float | None]]:
    """Closed-form private-wire breakeven distance (S3 of the engine-safety plan).

    ``wire_capex_usd(d, cfg, far)`` is affine in distance, and a fixed
    wire/bay cost does not change REopt's dispatch, so the scenario NPV ``V0``
    from a **single** REopt response is distance-invariant. One solve (which
    offline fixture replay can satisfy) plus one division replaces the former
    9-solve loop:

        d_breakeven = (V0 - wire_termination_usd - (bay if far else 0)) / wire_usd_per_km

    The ``tea_sweep.csv`` schema is unchanged (``distance_km``, ``wire_capex_usd``,
    ``npv_usd``, ``lcoe_usd_per_kwh``, ``breakeven_km``) so the report figure and
    the agent narration keep working. ``breakeven_km`` is ``None`` when
    ``wire_usd_per_km <= 0`` or when the crossing falls outside
    ``cfg.sweep_distances_km`` (extrapolation beyond the studied range is not
    reported as a result).
    """
    builder = build_far_scenario if far else build_private_wire_scenario
    # One payload at the default (input-derived) distance; the Meta-only wire
    # adder does not enter REopt's dispatch, so V0 is distance-invariant.
    payload = builder(cfg, profiles, run_inputs)
    response = client.solve_many([payload])[0]
    result = extract_metrics(response, "far" if far else "private-wire")
    v0 = result.npv_usd
    rate = cfg.wire_usd_per_km
    termination = cfg.wire_termination_usd
    bay = cfg.substation_bay_usd if far else 0.0

    breakeven: float | None = None
    if rate > 0:
        candidate = (v0 - termination - bay) / rate
        lo, hi = min(cfg.sweep_distances_km), max(cfg.sweep_distances_km)
        if lo <= candidate <= hi:
            breakeven = candidate

    rows: list[dict[str, float | None]] = []
    for distance in cfg.sweep_distances_km:
        capex = wire_capex_usd(distance, cfg, far=far)
        rows.append(
            {
                "distance_km": distance,
                "wire_capex_usd": capex,
                "npv_usd": v0 - capex,
                "lcoe_usd_per_kwh": result.lcoe_usd_per_kwh,
                "breakeven_km": breakeven,
            }
        )
    return rows


# The five parameters the analytic tornado varies one-at-a-time (S2 of the
# engine-safety plan). None enters REopt's dispatch optimization, so an
# analytic form computed on the recomputed cashflow is faithful and works
# offline (CON-001 / DEC-004).
TORNADO_PARAMETERS: tuple[str, ...] = (
    "tariff_escalation",
    "pv_capex_usd_per_kw",
    "bess_capex_usd_per_kwh",
    "discount_rate",
    "fx_vnd_per_usd",
)


def tornado_sensitivity(cfg: TEAConfig, base: TEAResult) -> list[dict[str, float | str]]:
    """One-at-a-time low/high NPV sensitivity for the five principal inputs.

    For each parameter ``p`` and case ``c in {low, high}``::

        value(p, low)  = base(p) * (1 - f)
        value(p, high) = base(p) * (1 + f)

    with ``f = cfg.sensitivity_fraction``. NPV is the sum of the
    ``discounted_cashflow_usd`` column of :func:`recompute_cashflow` under the
    varied config, with the capital cost and year-1 bill savings held at
    ``base``'s values so each row isolates one parameter. Makes **no** network
    or REopt call. Returns exactly 10 rows (5 parameters x {low, high}) with
    keys ``parameter``, ``case``, ``value``, ``npv_usd`` matching what
    ``reporting/figures.py::_fig_tea_tornado`` reads.
    """
    fraction = cfg.sensitivity_fraction
    rows: list[dict[str, float | str]] = []
    for field in TORNADO_PARAMETERS:
        base_value = float(getattr(cfg, field))
        for label, multiplier in (("low", 1 - fraction), ("high", 1 + fraction)):
            value = base_value * multiplier
            varied = cfg.model_copy(update={field: value})
            npv = sum(
                row["discounted_cashflow_usd"]
                for row in recompute_cashflow(
                    varied,
                    capital_cost_usd=base.capital_cost_usd,
                    year1_bill_savings_usd=base.year1_bill_savings_usd,
                    pv_kw=base.pv_kw,
                    storage_kw=base.storage_kw,
                    storage_kwh=base.storage_kwh,
                )
            )
            rows.append(
                {
                    "parameter": field,
                    "case": label,
                    "value": value,
                    "npv_usd": float(npv),
                }
            )
    return rows
