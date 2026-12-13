"""Pydantic models for project / scenario configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class Scenario(BaseModel):
    name: str
    load_mult: float


class ScenarioConfig(BaseModel):
    scenarios: list[Scenario] = Field(
        default_factory=lambda: [
            Scenario(name=str(sc["name"]), load_mult=float(sc["load_mult"]))
            for sc in __import__("dss_grid.criteria", fromlist=["DEFAULT_SCENARIOS"]).DEFAULT_SCENARIOS  # noqa: E501
        ]
    )


class VoltageBounds(BaseModel):
    upper_pu: float = 1.05
    lower_pu: float = 0.95
    voltage_step_pct: float = 0.03


class LoadingBounds(BaseModel):
    transformer_max_pu: float = 1.0
    line_max_pu: float = 1.0


class SnapshotConfig(BaseModel):
    master_file: Path
    output_dir: Path
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
    scenarios: ScenarioConfig = Field(default_factory=ScenarioConfig)


class HostingCapacityConfig(BaseModel):
    master_file: Path
    output_dir: Path
    penetrations_pct: list[float] = Field(
        default_factory=lambda: list(
            __import__("dss_grid.criteria", fromlist=["DEFAULT_PENETRATIONS_PCT"]).DEFAULT_PENETRATIONS_PCT  # noqa: E501
        )
    )
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
    scenarios: ScenarioConfig = Field(default_factory=ScenarioConfig)
    # If a feeder has no PVSystem elements, synthesize one per load bus sized to
    # ``penetration_pct/100 * load_kVA``.
    synthesize_pv_if_missing: bool = True
    # Optional interrupting ratings for protection criterion: bus/device name -> kA
    interrupting_ratings: dict[str, float] = Field(default_factory=dict)
    # Optional coordination-margin threshold (percent) for the protection criterion
    protection_margin_pct: float | None = None
    # Optional losses-increase threshold (percent) for the losses criterion
    losses_max_increase_pct: float | None = None


class ProjectConfig(BaseModel):
    """Top-level config loadable from YAML."""

    project_name: str
    models_root: Path
    runs_dir: Path = Path("runs")
    default_voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    default_loading: LoadingBounds = Field(default_factory=LoadingBounds)


class PrivateWireConfig(BaseModel):
    """Plan 4: scenario for augmenting the feeder with a 22 kV private wire.

    ``master_file``/``output_dir`` are Optional because ``run_study`` supplies
    them from the enclosing ``StudyConfig`` when unset — they exist so a
    standalone private-wire YAML can pin them, but must not look required
    when they are in fact supplied by the caller.
    """

    master_file: Path | None = None
    output_dir: Path | None = None
    point_of_connection: str
    line_length_km: float = 10.0
    remote_pv_kw: float = 0.0
    remote_bess_kw: float = 0.0
    remote_bess_kwh: float = 0.0
    scenario: str = "near"
    bess_dispatch: str = "charging"
    substation_sc_mva: float = 350.0
    substation_xr_ratio: float = 9.0
    far_assumption_note: str = "Assumed 110/22 kV source strength; replace with utility data"
    allow_export: bool = False
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
    voltage_bases_kv: list[float] = Field(default_factory=lambda: [22.0, 0.4])


class TEAConfig(BaseModel):
    """Techno-economic assumptions and scenario controls."""

    analysis_years: int = 25
    discount_rate: float = 0.10
    tariff_escalation: float = 0.03
    fx_vnd_per_usd: float = 25_000.0
    tariff_vnd_per_kwh: dict[str, float] = Field(
        default_factory=lambda: {"off_peak": 1190.0, "standard": 1833.0, "peak": 3398.0}
    )
    pv_capex_usd_per_kw: float = 700.0
    pv_om_usd_per_kw_year: float = 12.0
    pv_degradation: float = 0.005
    bess_capex_usd_per_kwh: float = 300.0
    bess_capex_usd_per_kw: float = 200.0
    bess_om_usd_per_kw_year: float = 8.0
    bess_replacement_year: int = 12
    bess_replacement_fraction: float = 0.55
    cit_standard_rate: float = 0.20
    cit_holiday_years: int = 4
    cit_reduction_years: int = 9
    wire_usd_per_km: float = 100_000.0
    wire_termination_usd: float = 75_000.0
    substation_bay_usd: float = 500_000.0
    sweep_distances_km: list[float] = Field(
        default_factory=lambda: [1.0, 2.0, 5.0, 10.0, 15.0, 20.0, 30.0, 40.0, 50.0]
    )
    sensitivity_fraction: float = 0.20
    scenario: str = "all"
    latitude: float = 10.77
    longitude: float = 106.70


def load_tea_config(overrides: dict[str, Any] | None = None) -> TEAConfig:
    """Load packaged cited defaults, applying explicit shallow overrides."""
    path = Path(__file__).with_name("data") / "tea_defaults.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    values = {
        key: item["value"] if isinstance(item, dict) and "value" in item else item
        for key, item in raw.items()
    }
    values.update(overrides or {})
    return TEAConfig.model_validate(values)


class StudyConfig(BaseModel):
    """Unified study configuration composing HCA, private-wire, and TEA."""

    project_name: str = "dss-grid study"
    master_file: Path
    output_dir: Path = Path("runs/study")
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
    scenarios: ScenarioConfig = Field(default_factory=ScenarioConfig)
    hca_penetrations_pct: list[float] = Field(
        default_factory=lambda: list(
            __import__("dss_grid.criteria", fromlist=["DEFAULT_PENETRATIONS_PCT"]).DEFAULT_PENETRATIONS_PCT  # noqa: E501
        )
    )
    private_wire: PrivateWireConfig | None = None
    tea: TEAConfig | None = None
    interrupting_ratings: dict[str, float] = Field(default_factory=dict)
    # Optional coordination-margin threshold (percent) for the protection criterion
    protection_margin_pct: float | None = None
    # Optional losses-increase threshold (percent) for the losses criterion
    losses_max_increase_pct: float | None = None
    # Optional additional analyses ``run_study`` composes into the study output
    # directory (all opt-in — a study runs HCA + private-wire + TEA by default).
    run_locational: bool = False
    run_controls: bool = False
    run_smart_inverter: bool = False
    run_stochastic: bool = False
    stochastic_trials: int = 50
    stochastic_seed: int = 0
    # Optional content-addressed solve cache shared by every sweep the study runs.
    cache_dir: Path | None = None


def load_study_config(path: Path) -> StudyConfig:
    """Load a StudyConfig from a YAML file."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return StudyConfig.model_validate(raw)
