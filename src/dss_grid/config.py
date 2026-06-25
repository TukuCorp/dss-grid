"""Pydantic models for project / scenario configuration."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class Scenario(BaseModel):
    name: str
    load_mult: float


class ScenarioConfig(BaseModel):
    scenarios: list[Scenario] = Field(
        default_factory=lambda: [
            Scenario(name="peak", load_mult=1.0),
            Scenario(name="min_load", load_mult=0.3),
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
        default_factory=lambda: [0.0, 25.0, 50.0, 100.0, 150.0, 200.0]
    )
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
    scenarios: ScenarioConfig = Field(default_factory=ScenarioConfig)
    # If a feeder has no PVSystem elements, synthesize one per load bus sized to
    # ``penetration_pct/100 * load_kVA``.
    synthesize_pv_if_missing: bool = True
    # Optional interrupting ratings for protection criterion: bus/device name -> kA
    interrupting_ratings: dict[str, float] = Field(default_factory=dict)


class ProjectConfig(BaseModel):
    """Top-level config loadable from YAML."""

    project_name: str
    models_root: Path
    runs_dir: Path = Path("runs")
    default_voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    default_loading: LoadingBounds = Field(default_factory=LoadingBounds)


class PrivateWireConfig(BaseModel):
    """Plan 4: scenario for augmenting the feeder with a 22 kV private wire."""

    master_file: Path
    output_dir: Path
    point_of_connection: str
    line_length_km: float = 10.0
    remote_pv_kw: float = 0.0
    remote_bess_kw: float = 0.0
    remote_bess_kwh: float = 0.0
    scenario: str = "near"
    allow_export: bool = False
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
