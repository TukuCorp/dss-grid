"""Plan 4, Phase 1 — OpenDSS Storage element support."""

from __future__ import annotations

import pytest

from dss_grid.checks import check_storage_summary
from dss_grid.hosting_capacity import (
    _existing_storage_names,
    place_bess_at_bus,
)


class _FakeStorages:
    def __init__(self, names: list[str]) -> None:
        self._names = names
        self._idx = 0

    def AllNames(self) -> list[str]:
        return list(self._names) if self._names else ["NONE"]

    def Count(self) -> int:
        return len(self._names)

    def First(self) -> int:
        self._idx = 0
        return 1 if self._names else 0

    def Name(self) -> str:
        return self._names[self._idx]

    def Next(self) -> int:
        if self._idx + 1 < len(self._names):
            self._idx += 1
            return 1
        return 0

    def State(self) -> int:
        return 0

    def puSOC(self) -> float:
        return 0.5


class _FakeTextCommand:
    def __init__(self) -> None:
        self.commands: list[str] = []

    def Command(self, cmd: str) -> None:
        self.commands.append(cmd)


class _FakeDss:
    def __init__(self, names: list[str] | None = None) -> None:
        self.Storages = _FakeStorages(names or [])
        self._text = _FakeTextCommand()
        self.Text = self._text


def test_place_bess_at_bus_skips_zero_rating() -> None:
    dss = _FakeDss()
    place_bess_at_bus(dss, "lv", 0, 0)
    assert dss._text.commands == []


def test_place_bess_at_bus_emits_storage_command() -> None:
    dss = _FakeDss()
    place_bess_at_bus(dss, "lv", kw=50, kwh=100, state=50, suffix="_a")
    assert len(dss._text.commands) == 1
    cmd = dss._text.commands[0]
    assert cmd.startswith("New Storage.bess_bus_lv_a")
    assert "kWrated=50" in cmd
    assert "kWhrated=100" in cmd
    assert "%stored=50" in cmd


def test_existing_storage_names_empty() -> None:
    dss = _FakeDss(names=[])
    assert _existing_storage_names(dss) == []


def test_existing_storage_names_with_battery() -> None:
    dss = _FakeDss(names=["bat1", "bat2"])
    assert _existing_storage_names(dss) == ["bat1", "bat2"]


def test_existing_storage_names_handles_none() -> None:
    dss = _FakeDss(names=["NONE"])
    assert _existing_storage_names(dss) == []


def test_check_storage_summary_empty() -> None:
    dss = _FakeDss(names=[])
    assert check_storage_summary(dss) == []


def test_check_storage_summary_returns_rows() -> None:
    dss = _FakeDss(names=["bat1", "bat2"])
    rows = check_storage_summary(dss)
    assert len(rows) == 2
    assert rows[0]["name"] == "bat1"
    assert rows[0]["state"] == 0
    assert rows[0]["puSOC"] == 0.5


@pytest.mark.skip(reason="requires opendssdirect and the mini fixture")
def test_mini_fixture_storage_shifts_net_power() -> None:
    import opendssdirect as dss

    from dss_grid.solver import _command

    _command(dss, "Clear")
    _command(dss, 'Redirect "tests/fixtures/mini/Master.dss"')
    _command(dss, "Solve")
    baseline_kw = dss.Circuit.TotalPower()[0] * -1
    place_bess_at_bus(dss, "lv", kw=300, kwh=600, state=50)
    _command(dss, "Solve")
    with_bess_kw = dss.Circuit.TotalPower()[0] * -1
    assert baseline_kw > 0
    assert with_bess_kw != baseline_kw
