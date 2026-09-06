"""Hosting-capacity analysis package.

Pure move of ``hosting_capacity.py`` (v3.4.0) — every public and private name
the former module exported is re-exported here, so no import changes are
needed anywhere. Submodules:

- :mod:`dss_grid.hosting_capacity.placement` — PV/BESS/load placement + candidates
- :mod:`dss_grid.hosting_capacity.aggregate` — ICA-SG/ICA-OF aggregation (S1 rule)
- :mod:`dss_grid.hosting_capacity.sweep` — system-wide, load, and hourly sweeps
- :mod:`dss_grid.hosting_capacity.locational` — per-bus exact search + locational map
- :mod:`dss_grid.hosting_capacity.comparisons` — stochastic, controls, smart-inverter,
  sensitivity
- :mod:`dss_grid.protection` — home of :func:`protection_report` (re-exported here)
"""

from __future__ import annotations

import math  # noqa: F401 - re-exported (was a module attribute pre-split)
from collections.abc import Sequence  # re-exported (pre-split module attribute)
from dataclasses import dataclass, field  # re-exported (pre-split module attribute)
from pathlib import Path  # re-exported (pre-split module attribute)
from typing import Any  # re-exported (pre-split module attribute)

from dss_grid import criteria  # noqa: F401 - re-exported (was a module attribute pre-split)
from dss_grid.criteria import STOCHASTIC_CRITERIA, Screen
from dss_grid.protection import protection_report

from .aggregate import (
    _of_entries,
    _percentiles_10_50_90,
    _sg_entries,
    binding_criterion,
    binding_criterion_of,
    binding_criterion_sg,
    binding_scenario,
    hosting_capacity,
    hosting_capacity_kw,
    hosting_capacity_of,
    hosting_capacity_of_by_scenario,
    hosting_capacity_sg,
    hosting_capacity_sg_by_scenario,
)
from .comparisons import (
    StochasticHCResult,
    _stochastic_trial_violation_free,
    controls_comparison,
    sensitivity_sweep,
    smart_inverter_comparison,
    stochastic_hosting_capacity,
)
from .locational import (
    LocationalHCResult,
    LocationalJob,
    _coarse_scan,
    _evaluate_base_case,
    _evaluate_base_case_full,
    _evaluate_bus_pv,
    _evaluate_bus_pv_cached,
    _evaluate_bus_pv_detail,
    _exact_hosting_capacity,
    _locational_hc_one,
    exact_hosting_capacity,
    locational_hosting_capacity,
)
from .placement import (
    _existing_pv_names,
    _existing_storage_names,
    _issue_inverter_control_commands,
    _load_buses,
    _restore_pv_irradiance,
    _scale_existing_pv,
    _synthesize_load,
    _synthesize_pv,
    candidate_buses,
    place_bess_at_bus,
    place_pv_at_bus,
)
from .sweep import (
    HCSample,
    HourlyHCResult,
    _load_hosting_capacity,
    _load_sweep,
    hosting_capacity_hourly,
    load_hosting_capacity,
    load_sweep,
    sweep,
)

__all__ = [
    "STOCHASTIC_CRITERIA",
    "Any",
    "HCSample",
    "HourlyHCResult",
    "LocationalHCResult",
    "LocationalJob",
    "Path",
    "Screen",
    "Sequence",
    "StochasticHCResult",
    "_coarse_scan",
    "_evaluate_base_case",
    "_evaluate_base_case_full",
    "_evaluate_bus_pv",
    "_evaluate_bus_pv_cached",
    "_evaluate_bus_pv_detail",
    "_exact_hosting_capacity",
    "_existing_pv_names",
    "_existing_storage_names",
    "_issue_inverter_control_commands",
    "_load_buses",
    "_load_hosting_capacity",
    "_load_sweep",
    "_locational_hc_one",
    "_of_entries",
    "_percentiles_10_50_90",
    "_restore_pv_irradiance",
    "_scale_existing_pv",
    "_sg_entries",
    "_stochastic_trial_violation_free",
    "_synthesize_load",
    "_synthesize_pv",
    "annotations",
    "binding_criterion",
    "binding_criterion_of",
    "binding_criterion_sg",
    "binding_scenario",
    "candidate_buses",
    "controls_comparison",
    "dataclass",
    "exact_hosting_capacity",
    "field",
    "hosting_capacity",
    "hosting_capacity_hourly",
    "hosting_capacity_kw",
    "hosting_capacity_of",
    "hosting_capacity_of_by_scenario",
    "hosting_capacity_sg",
    "hosting_capacity_sg_by_scenario",
    "load_hosting_capacity",
    "load_sweep",
    "locational_hosting_capacity",
    "place_bess_at_bus",
    "place_pv_at_bus",
    "protection_report",
    "sensitivity_sweep",
    "smart_inverter_comparison",
    "stochastic_hosting_capacity",
    "sweep",
]
