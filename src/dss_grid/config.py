"""Pydantic models for project / scenario configuration."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class VoltageBounds(BaseModel):
    upper_pu: float = 1.05
    lower_pu: float = 0.95


class LoadingBounds(BaseModel):
    transformer_max_pu: float = 1.0
    line_max_pu: float = 1.0


class SnapshotConfig(BaseModel):
    master_file: Path
    output_dir: Path
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)


class HostingCapacityConfig(BaseModel):
    master_file: Path
    output_dir: Path
    penetrations_pct: list[float] = Field(
        default_factory=lambda: [0.0, 25.0, 50.0, 100.0, 150.0, 200.0]
    )
    voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    loading: LoadingBounds = Field(default_factory=LoadingBounds)
    # If a feeder has no PVSystem elements, synthesize one per load bus sized to
    # ``penetration_pct/100 * load_kVA``.
    synthesize_pv_if_missing: bool = True


class ProjectConfig(BaseModel):
    """Top-level config loadable from YAML."""

    project_name: str
    models_root: Path
    runs_dir: Path = Path("runs")
    default_voltage: VoltageBounds = Field(default_factory=VoltageBounds)
    default_loading: LoadingBounds = Field(default_factory=LoadingBounds)
