"""Phase 1 — snapshot analysis.

Two layers:
- Fake-``dss`` unit tests for the pure check functions (run everywhere, incl. CI).
- A regression test that solves the partner feeders and diffs the generated CSVs
  against the partner deliverable. Skipped automatically when ``ref/`` is absent
  (it is git-ignored, so CI never sees it).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid import checks


# --------------------------------------------------------------------------- #
# Fake-dss unit tests
# --------------------------------------------------------------------------- #
class _FakeBusCircuit:
    """Minimal fake exposing the surface ``check_voltage_violations`` needs."""

    def __init__(self, buses: dict[str, list[float]]) -> None:
        # buses maps name -> puVmagAngle vector [mag, ang, mag, ang, ...]
        self._buses = buses
        self._active: str | None = None
        self.Circuit = self
        self.Bus = self

    def AllBusNames(self) -> list[str]:
        return list(self._buses)

    def SetActiveBus(self, name: str) -> None:
        self._active = name

    def puVmagAngle(self) -> list[float]:
        return self._buses[self._active]


def test_check_voltage_violations_flags_high_and_low() -> None:
    dss = _FakeBusCircuit(
        {
            "ok": [1.00, 0.0, 1.01, 0.0],
            "low": [0.90, 0.0, 0.92, 0.0],
            "high": [1.06, 0.0, 1.02, 0.0],
        }
    )
    under, over = checks.check_voltage_violations(dss, upper_pu=1.05, lower_pu=0.95)
    assert set(under) == {"low"}
    assert under["low"] == pytest.approx(0.90)
    assert set(over) == {"high"}
    assert over["high"] == pytest.approx(1.06)


def test_check_voltage_violations_skips_empty_bus() -> None:
    dss = _FakeBusCircuit({"deenergized": []})
    under, over = checks.check_voltage_violations(dss)
    assert under == {} and over == {}


class _FakeFuses:
    def __init__(self, fuses: list[tuple[str, bool]]) -> None:
        self._fuses = fuses
        self._i = 0
        self.Fuses = self

    def Count(self) -> int:
        return len(self._fuses)

    def First(self) -> int:
        self._i = 0
        return 1 if self._fuses else 0

    def Next(self) -> int:
        self._i += 1
        return 1 if self._i < len(self._fuses) else 0

    def Name(self) -> str:
        return self._fuses[self._i][0]

    def IsBlown(self) -> bool:
        return self._fuses[self._i][1]


def test_check_blown_fuses_empty() -> None:
    assert checks.check_blown_fuses(_FakeFuses([])) == []


def test_check_blown_fuses_reports_only_blown() -> None:
    dss = _FakeFuses([("f1", False), ("f2", True), ("f3", True)])
    assert checks.check_blown_fuses(dss) == ["f2", "f3"]


# --------------------------------------------------------------------------- #
# Regression against the partner deliverable
# --------------------------------------------------------------------------- #


def _read_csv(path: Path):
    import pandas as pd

    return pd.read_csv(path)


