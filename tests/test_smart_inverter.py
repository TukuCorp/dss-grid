"""IEEE 1547-2018 volt-var/volt-watt smart-inverter hosting-capacity comparison."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"


def test_sweep_issues_invcontrol_commands() -> None:
    from dss_grid.hosting_capacity import sweep
    from dss_grid.solver import _load_dss

    dss = _load_dss()
    sweep(MINI, [50.0], inverter_control="volt-var", dss=dss)
    dss.Circuit.SetActiveClass("InvControl")
    names = [n.lower() for n in dss.ActiveClass.AllNames()]
    assert any("dssgrid_vv" in n for n in names)


def test_sweep_issues_voltwatt_invcontrol_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[str] = []
    from dss_grid import solver

    real_command = solver._command

    def _record(dss, cmd) -> None:  # type: ignore[no-untyped-def]
        recorded.append(cmd)
        return real_command(dss, cmd)

    monkeypatch.setattr(solver, "_command", _record)
    from dss_grid.hosting_capacity import sweep

    sweep(MINI, [0.0], inverter_control="volt-watt")
    assert any(c.startswith("New InvControl.dssgrid_vw") for c in recorded)


def test_sweep_rejects_unknown_inverter_control() -> None:
    from dss_grid.hosting_capacity import sweep

    with pytest.raises(ValueError, match="volt-var"):
        sweep(MINI, [0.0], inverter_control="bogus")


class _RecordingFakeDss:
    """Minimal stand-in capturing every command string passed to ``_command``."""

    def __init__(self) -> None:
        self.commands: list[str] = []


@pytest.fixture()
def _recorded_commands(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    recorded: list[str] = []

    def _record(dss: object, cmd: str) -> None:
        recorded.append(cmd)

    monkeypatch.setattr("dss_grid.solver._command", _record)
    return recorded


def test_invcontrol_commands_carry_damping_tokens(_recorded_commands: list[str]) -> None:
    """The damped controller defaults must reach the emitted InvControl line.

    Guards the ASM-004 resolution (v2.1.0): a future edit silently dropping
    ``deltaQ_factor``/tolerance tokens would reintroduce the limit cycle.
    """
    from dss_grid.hosting_capacity import _issue_inverter_control_commands

    _issue_inverter_control_commands(_RecordingFakeDss(), "volt-var")
    inv_line = next(c for c in _recorded_commands if "InvControl.dssgrid_vv" in c)
    for token in (
        "deltaQ_factor=0.1",
        "VarChangeTolerance=0.005",
        "VoltageChangeTolerance=0.0005",
        "RefReactivePower=VARMAX",
    ):
        assert token in inv_line, f"missing damping token {token!r} in {inv_line!r}"
    assert any(c.startswith("Set MaxControlIter=500") for c in _recorded_commands)


def test_invcontrol_commands_forward_overrides(_recorded_commands: list[str]) -> None:
    from dss_grid.hosting_capacity import _issue_inverter_control_commands

    _issue_inverter_control_commands(
        _RecordingFakeDss(), "volt-var", deltaq_factor=0.3
    )
    inv_line = next(c for c in _recorded_commands if "InvControl.dssgrid_vv" in c)
    assert "deltaQ_factor=0.3" in inv_line


def test_invcontrol_commands_voltwatt_carry_damping_tokens(
    _recorded_commands: list[str],
) -> None:
    from dss_grid.hosting_capacity import _issue_inverter_control_commands

    _issue_inverter_control_commands(_RecordingFakeDss(), "volt-watt")
    inv_line = next(c for c in _recorded_commands if "InvControl.dssgrid_vw" in c)
    assert "deltaQ_factor=0.1" in inv_line
    assert any(c.startswith("Set MaxControlIter=500") for c in _recorded_commands)


def test_invcontrol_rejects_unknown_mode() -> None:
    from dss_grid.hosting_capacity import _issue_inverter_control_commands

    with pytest.raises(ValueError, match="not-a-mode"):
        _issue_inverter_control_commands(_RecordingFakeDss(), "not-a-mode")


def test_sweep_none_issues_no_invcontrol(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[str] = []
    from dss_grid import solver

    real_command = solver._command

    def _record(dss, cmd) -> None:  # type: ignore[no-untyped-def]
        recorded.append(cmd)
        return real_command(dss, cmd)

    monkeypatch.setattr(solver, "_command", _record)
    from dss_grid.hosting_capacity import sweep

    sweep(MINI, [0.0, 100.0])
    assert not any("InvControl" in c for c in recorded)


def test_smart_inverter_comparison_keys() -> None:
    from dss_grid.hosting_capacity import smart_inverter_comparison

    result = smart_inverter_comparison(MINI)
    for key in (
        "hc_plain_sg",
        "hc_smart_sg",
        "hc_plain_of",
        "hc_smart_of",
        "delta_sg",
        "delta_of",
        "mode",
    ):
        assert key in result
    assert isinstance(result["hc_plain_sg"], float)
    assert isinstance(result["hc_smart_sg"], float)
    assert result["delta_sg"] == pytest.approx(result["hc_smart_sg"] - result["hc_plain_sg"])
    assert result["delta_of"] == pytest.approx(result["hc_smart_of"] - result["hc_plain_of"])
    assert result["mode"] == "volt-var"


def test_smart_inverter_comparison_volt_watt_mode() -> None:
    from dss_grid.hosting_capacity import smart_inverter_comparison

    result = smart_inverter_comparison(MINI, mode="volt-watt")
    assert result["mode"] == "volt-watt"


def test_smart_inverter_cli_writes_csv(tmp_path) -> None:
    from typer.testing import CliRunner

    from dss_grid.cli import app

    runner = CliRunner()
    output_dir = tmp_path / "smart-inverter"
    result = runner.invoke(
        app, ["smart-inverter", str(MINI), "--output-dir", str(output_dir)]
    )
    assert result.exit_code == 0, result.output
    assert (output_dir / "smart_inverter.csv").exists()


def test_smart_inverter_cli_rejects_bad_mode(tmp_path) -> None:
    from typer.testing import CliRunner

    from dss_grid.cli import app

    runner = CliRunner()
    result = runner.invoke(
        app,
        ["smart-inverter", str(MINI), "--mode", "bogus", "--output-dir", str(tmp_path)],
    )
    assert result.exit_code != 0
