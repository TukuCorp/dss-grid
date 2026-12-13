"""Plan 4, Phase 2 — Private-wire scenario builder (near + far)."""

from __future__ import annotations

import pytest

from dss_grid.config import PrivateWireConfig
from dss_grid.private_wire import build_private_wire

from .conftest import FakeTextCommand


class _FakeBus:
    def __init__(self, kv: float = 22.0, nodes: int = 3) -> None:
        self._kv = kv
        self._nodes = nodes

    def kVBase(self) -> float:
        return self._kv

    def NumNodes(self) -> int:
        return self._nodes


class _FakeCircuit:
    def __init__(self, kv: float = 22.0, nodes: int = 3) -> None:
        self._bus = _FakeBus(kv, nodes)

    def SetActiveBus(self, name: str) -> None:
        self._active = name


class _FakeDss:
    def __init__(self, kv: float = 22.0) -> None:
        self.Circuit = _FakeCircuit(kv=kv)
        self.Bus = _FakeBus(kv=kv)
        self._text = FakeTextCommand()
        self.Text = self._text


def test_build_private_wire_emits_line_pv_bess() -> None:
    dss = _FakeDss()
    result = build_private_wire(
        dss,
        point_of_connection="src",
        line_length_km=10.0,
        remote_pv_kw=2000.0,
        remote_bess_kw=500.0,
        remote_bess_kwh=1000.0,
    )
    cmds = dss._text.commands
    assert any(c.startswith("New Line.privatewire_pvt_src") for c in cmds)
    assert any(c.startswith("New PVSystem.pvt_pv_src") for c in cmds)
    assert any(c.startswith("New Storage.pvt_bess_src") for c in cmds)
    assert result.remote_bus == "pvt_remote_src"
    assert result.line_length_km == 10.0
    assert result.pv_kw == 2000.0
    assert result.bess_kw == 500.0
    assert result.bess_kwh == 1000.0


def test_build_private_wire_omits_pv_when_zero() -> None:
    dss = _FakeDss()
    build_private_wire(
        dss,
        point_of_connection="src",
        line_length_km=5.0,
        remote_pv_kw=0.0,
        remote_bess_kw=0.0,
        remote_bess_kwh=0.0,
    )
    cmds = dss._text.commands
    assert any(c.startswith("New Line.") for c in cmds)
    assert not any(c.startswith("New PVSystem.") for c in cmds)
    assert not any(c.startswith("New Storage.") for c in cmds)


def test_build_private_wire_far_dispatches_far_builder() -> None:
    """Far case (implemented in b3a6455) builds a Thevenin bay + line + PV, no raise."""
    dss = _FakeDss()
    result = build_private_wire(
        dss,
        point_of_connection="src",
        line_length_km=50.0,
        remote_pv_kw=1000.0,
        scenario="far",
    )
    cmds = dss._text.commands
    assert any(c.startswith("New Vsource.pvt_far_source_src") for c in cmds)
    assert any(c.startswith("New Line.") for c in cmds)
    assert any(c.startswith("New PVSystem.") for c in cmds)
    # The reported POC is restored to the caller's bus, not the internal bay bus.
    assert result.point_of_connection == "src"
    assert result.pv_kw == 1000.0


def test_build_private_wire_rejects_zero_length() -> None:
    dss = _FakeDss()
    with pytest.raises(ValueError, match="line_length_km"):
        build_private_wire(
            dss,
            point_of_connection="src",
            line_length_km=0.0,
            remote_pv_kw=1000.0,
        )


def test_build_private_wire_rejects_unknown_scenario() -> None:
    dss = _FakeDss()
    with pytest.raises(ValueError, match="Unknown scenario"):
        build_private_wire(
            dss,
            point_of_connection="src",
            line_length_km=10.0,
            remote_pv_kw=1000.0,
            scenario="mystery",
        )


def test_private_wire_config_defaults() -> None:
    from pathlib import Path

    cfg = PrivateWireConfig(
        master_file=Path("Master.dss"),
        output_dir=Path("runs/pvt"),
        point_of_connection="src",
    )
    assert cfg.line_length_km == 10.0
    assert cfg.remote_pv_kw == 0.0
    assert cfg.scenario == "near"
    assert cfg.allow_export is False
