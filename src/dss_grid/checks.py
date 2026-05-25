"""Violation checks: voltage, transformer loading, line loading, blown fuses.

Pure-function ports of the partner's ``ip_feeder.py`` /
``run_opendss_analysys.py`` violation logic. Each function takes the
``opendssdirect`` module as a dependency injection point so unit tests can
substitute a fake.
"""

from __future__ import annotations

from typing import Any


def check_voltage_violations(
    dss: Any, upper_pu: float = 1.05, lower_pu: float = 0.95
) -> tuple[dict[str, float], dict[str, float]]:
    """Return ``(undervoltages, overvoltages)`` dicts keyed by bus name."""
    raise NotImplementedError("Phase 1 — port from ref/.../ip_feeder.py:8-24")


def check_transformer_overloads(
    dss: Any, max_pu: float = 1.0
) -> tuple[dict[str, dict], dict[str, dict]]:
    """Return ``(overloaded_xfmrs, unloaded_xfmrs)``."""
    raise NotImplementedError("Phase 1 — port from ref/.../ip_feeder.py:26-74")


def check_line_overloads(
    dss: Any, max_pu: float = 1.0
) -> tuple[dict[str, dict], dict[str, dict]]:
    """Return ``(overloaded_lines, unloaded_lines)``."""
    raise NotImplementedError("Phase 1 — port from ref/.../ip_feeder.py:76-107")


def check_blown_fuses(dss: Any) -> list[str]:
    """Return list of blown fuse names."""
    raise NotImplementedError("Phase 1 — port from ref/.../run_opendss_analysys.py:27-37")
