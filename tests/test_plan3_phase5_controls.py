"""Plan 3, Phase 5 — Regulator / LTC / cap-bank interaction (PHASE-03 rewrite).

These tests feed the CSV writer and study report with **real**
``controls_comparison()`` results on the bundled fixtures rather than a
hand-written literal dict — the pre-PHASE-03 state proved only that a dict
renders, not that the feature works. The ``regulated`` fixture is the only one
with voltage-control devices, so it is the only feeder on which the
controls-on/off delta can be nonzero; the ``mini`` feeder exercises the
short-circuit (no devices, one sweep).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

from dss_grid.reporter import write_controls_comparison_csv, write_study_report

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINI = _FIXTURES / "mini" / "Master.dss"
REGULATED = _FIXTURES / "regulated" / "Master.dss"


def _real_controls(master_file: Path) -> dict:
    from dss_grid.hosting_capacity import controls_comparison

    return controls_comparison(master_file)


def test_controls_present_detects_mini_has_no_controls() -> None:
    import opendssdirect as dss

    from dss_grid.checks import controls_present
    from dss_grid.solver import _command

    _command(dss, "Clear")
    _command(dss, f'Redirect "{MINI}"')
    _command(dss, "Solve")
    ctrl = controls_present(dss)
    assert ctrl["regulator"] is False
    assert ctrl["capacitor"] is False


def test_controls_comparison_returns_keys() -> None:
    result = _real_controls(MINI)
    for key in (
        "hc_with_controls_sg",
        "hc_without_controls_sg",
        "hc_with_controls_of",
        "hc_without_controls_of",
        "delta_sg",
        "delta_of",
        "regulator_present",
        "capacitor_present",
        "controls_detected",
    ):
        assert key in result, f"controls_comparison result missing {key!r}"


def test_controls_comparison_short_circuits_when_no_devices() -> None:
    """On a device-free feeder the second sweep is skipped and deltas are zero."""
    result = _real_controls(MINI)
    assert result["controls_detected"] is False
    assert result["regulator_present"] is False
    assert result["capacitor_present"] is False
    assert result["delta_sg"] == 0.0
    assert result["delta_of"] == 0.0
    assert result["hc_with_controls_sg"] == result["hc_without_controls_sg"]


def test_controls_comparison_short_circuit_issues_fewer_solves(
    monkeypatch,
) -> None:
    """PHASE-03 measured: mini is one sweep (short-circuited), not two.

    Each sweep level issues three OpenDSS ``Solve`` commands (the main solve,
    the in-place fault study, and the flicker DER-off re-solve), so one sweep
    on the default 6-level x 2-scenario ladder is 36 solves and two sweeps
    are 72. Forcing the two-sweep path (by reporting a control device) on the
    same fixture measures the full count; the short-circuited single sweep
    must be strictly fewer and at most ~60% of it. Both ``solver._command``
    and ``engine._command`` resolve to the same function object but are bound
    in different module namespaces, so both must be wrapped.
    """
    import dss_grid.engine as engine_mod
    import dss_grid.solver as solver_mod

    def _run(force_device: bool) -> int:
        count = {"n": 0}
        original_solver = solver_mod._command
        if force_device:
            import dss_grid.checks as checks_mod

            def _fake_present(dss):
                return {"regulator": True, "capacitor": False}

            monkeypatch.setattr(checks_mod, "controls_present", _fake_present)

        def _counting(dss, cmd: str) -> str:
            if cmd.strip().lower() == "solve":
                count["n"] += 1
            return original_solver(dss, cmd)

        monkeypatch.setattr(solver_mod, "_command", _counting)
        monkeypatch.setattr(engine_mod, "_command", _counting)
        _real_controls(MINI)
        return count["n"]

    short_count = _run(force_device=False)
    full_count = _run(force_device=True)
    assert short_count < full_count, (
        f"short-circuited count {short_count} not below two-sweep count {full_count}"
    )
    assert short_count <= 0.6 * full_count, (
        f"short-circuited count {short_count} is not <= 60% of two-sweep count {full_count}"
    )


def test_write_controls_comparison_csv_uses_real_result(tmp_path: Path) -> None:
    """The CSV writer must be fed a real regulated-fixture result, no literals."""
    result = _real_controls(REGULATED)
    assert result["regulator_present"] is True
    assert result["controls_detected"] is True

    path = write_controls_comparison_csv(tmp_path, result)
    assert path.exists()
    content = path.read_text()
    assert "HC with controls (ICA-SG %)" in content
    assert "Controls detected" in content
    assert "Regulator present" in content
    # The Regulator present row must render a literal True from the real result.
    reg_row = next(
        line for line in content.splitlines() if line.startswith("Regulator present")
    )
    assert "True" in reg_row


def test_study_report_with_real_controls(tmp_path: Path, write_run_meta_json) -> None:
    """A real regulated run renders the present-devices sentence, not the empty one."""
    write_run_meta_json()
    write_controls_comparison_csv(tmp_path, _real_controls(REGULATED))
    content = write_study_report(tmp_path).read_text()
    assert "Voltage-Control Comparison" in content
    assert "Voltage controls are present" in content
    assert "No voltage-regulating devices were detected" not in content


def test_study_report_mini_renders_no_devices_sentence(
    tmp_path: Path, write_run_meta_json
) -> None:
    """A real mini (device-free) run renders the no-devices sentence."""
    write_run_meta_json()
    write_controls_comparison_csv(tmp_path, _real_controls(MINI))
    content = write_study_report(tmp_path).read_text()
    assert "Voltage-Control Comparison" in content
    assert (
        "No voltage-regulating devices were detected on this feeder"
        in content
    )
    assert "Voltage controls are present" not in content
