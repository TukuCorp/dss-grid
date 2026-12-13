"""PHASE-04 CLI smoke tests (v1.24.0).

One happy-path `CliRunner` invocation per registered command (22 total),
each asserting exit code 0 and that the command's primary output (its
``manifest.json``) was written — except ``discover``, ``crosscheck``, ``mcp``,
``runs list`` and ``runs diff``, which take no ``--output-dir`` (``mcp`` is
asserted via ``--help`` only, since starting a stdio server would block).

The purpose is smoke coverage, not fidelity: each command must run to
completion and write its outputs. Guarded by ``opendssdirect`` and the engine
touching cases marked ``slow``. Paths to ``tests/fixtures`` are relative to the
repo root (the working directory when pytest runs).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

from typer.testing import CliRunner

from dss_grid.cli import app

RUNNER = CliRunner()
_FIXTURES = Path(__file__).resolve().parent / "fixtures"
MINI = _FIXTURES / "mini" / "Master.dss"


def _invoke(args, tmp: Path):
    result = RUNNER.invoke(app, args)
    assert result.exit_code == 0, (
        f"`dss-grid {' '.join(str(a) for a in args[:2])}` exited "
        f"{result.exit_code}:\n{result.output}\n{result.exception}"
    )
    return result


def _discoverable_feeder(tmp: Path) -> Path:
    """Build ``tmp/station/feeder/{Master.dss,Loads.dss}`` from the mini fixture.

    ``find_feeders`` only classifies a directory as a leaf feeder when it holds
    ``Master.dss`` *and* a ``Loads.dss``/``Reactor.dss`` marker sibling, so a
    flat ``Master.dss`` (as in every bundled fixture) is not discoverable. The
    discovery-driving commands (batch, hca-map, agent) need this layout.
    """
    feeder_dir = tmp / "station" / "feeder"
    feeder_dir.mkdir(parents=True, exist_ok=True)
    (feeder_dir / "Master.dss").write_bytes(MINI.read_bytes())
    (feeder_dir / "Loads.dss").write_text("", encoding="utf-8")
    return tmp / "station"


@pytest.mark.slow
def test_discover(tmp_path: Path) -> None:
    _invoke(["discover", str(_FIXTURES)], tmp_path)


@pytest.mark.slow
def test_batch(tmp_path: Path) -> None:
    out = tmp_path / "batch"
    root = _discoverable_feeder(tmp_path)
    _invoke(["batch", str(root), "--output-dir", str(out)], tmp_path)
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_solve(tmp_path: Path) -> None:
    out = tmp_path / "solve"
    _invoke(["solve", str(MINI), "--output-dir", str(out)], tmp_path)
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_crosscheck(tmp_path: Path) -> None:
    # crosscheck takes an --output-dir here; pass one to keep the repo clean.
    out = tmp_path / "crosscheck"
    _invoke(["crosscheck", str(MINI), "--output-dir", str(out)], tmp_path)
    assert (out / "crosscheck.csv").exists()


@pytest.mark.slow
def test_hca(tmp_path: Path) -> None:
    out = tmp_path / "hca"
    _invoke(["hca", str(MINI), "--sweep", "0,50", "--output-dir", str(out)], tmp_path)
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_hca_map(tmp_path: Path) -> None:
    out = tmp_path / "hcamap"
    root = _discoverable_feeder(tmp_path)
    _invoke(
        ["hca-map", str(root), "--output-dir", str(out), "--workers", "1"],
        tmp_path,
    )
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_controls(tmp_path: Path) -> None:
    out = tmp_path / "controls"
    _invoke(["controls", str(MINI), "--output-dir", str(out)], tmp_path)
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_sensitivity(tmp_path: Path) -> None:
    out = tmp_path / "sensitivity"
    _invoke(["sensitivity", str(MINI), "--output-dir", str(out)], tmp_path)
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_timeseries(tmp_path: Path) -> None:
    out = tmp_path / "timeseries"
    _invoke(
        ["timeseries", str(MINI), "--n-steps", "4", "--output-dir", str(out)], tmp_path
    )
    assert (out / "manifest.json").exists()
    assert (out / "timeseries.json").exists()


@pytest.mark.slow
def test_protection(tmp_path: Path) -> None:
    out = tmp_path / "protection"
    _invoke(
        ["protection", str(MINI), "--sweep", "0,50", "--output-dir", str(out)], tmp_path
    )
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_smart_inverter(tmp_path: Path) -> None:
    out = tmp_path / "smart-inverter"
    _invoke(
        ["smart-inverter", str(MINI), "--mode", "volt-var", "--output-dir", str(out)],
        tmp_path,
    )
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_stochastic(tmp_path: Path) -> None:
    out = tmp_path / "stochastic"
    _invoke(
        [
            "stochastic",
            str(MINI),
            "--sweep",
            "0,50",
            "--n-trials",
            "2",
            "--seed",
            "0",
            "--output-dir",
            str(out),
            "--cache-dir",
            str(tmp_path / "cache"),
        ],
        tmp_path,
    )
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_private_wire(tmp_path: Path) -> None:
    out = tmp_path / "private-wire"
    _invoke(
        [
            "private-wire",
            str(MINI),
            "--poc",
            "mid",
            "--distance-km",
            "5",
            "--remote-pv-kw",
            "500",
            "--output-dir",
            str(out),
        ],
        tmp_path,
    )
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_tea(tmp_path: Path) -> None:
    out = tmp_path / "tea"
    _invoke(["tea", str(MINI), "--scenario", "all", "--output-dir", str(out)], tmp_path)
    assert (out / "manifest.json").exists()


@pytest.mark.slow
def test_study(tmp_path: Path) -> None:
    # Copy examples/study.yaml, rewrite its output paths to tmp (forward slashes
    # so YAML does not treat the Windows backslashes as escapes), and strip the
    # TEA block (its REopt fixture for these exact config params is not among the
    # committed replay fixtures; the TEA command path itself is covered by
    # test_tea). Runs the copy so the repo working tree is not polluted
    # (RISK-04-03).
    src = Path(__file__).resolve().parent.parent / "examples" / "study.yaml"
    out_dir = str(tmp_path).replace("\\", "/")
    text = src.read_text(encoding="utf-8")
    text = text.replace('output_dir: "runs/study-mini"', f'output_dir: "{out_dir}/study"')
    text = text.replace(
        'output_dir: "runs/study-mini/private-wire"', f'output_dir: "{out_dir}/study/pw"'
    )
    tea_marker = "# TEA study (optional)"
    if tea_marker in text:
        text = text[: text.index(tea_marker)].rstrip() + "\n"
    copy = tmp_path / "study.yaml"
    copy.write_text(text, encoding="utf-8")
    _invoke(["study", str(copy)], tmp_path)
    assert (tmp_path / "study" / "manifest.json").exists()


@pytest.mark.slow
def test_report(tmp_path: Path) -> None:
    run_dir = tmp_path / "report-run"
    _invoke(["hca", str(MINI), "--sweep", "0,50", "--output-dir", str(run_dir)], tmp_path)
    _invoke(["report", str(run_dir)], tmp_path)


@pytest.mark.slow
def test_charts(tmp_path: Path) -> None:
    run_dir = tmp_path / "charts-run"
    _invoke(["hca", str(MINI), "--sweep", "0,50", "--output-dir", str(run_dir)], tmp_path)
    out = tmp_path / "charts"
    _invoke(["charts", str(run_dir), "--output-dir", str(out)], tmp_path)


@pytest.mark.slow
def test_validate(tmp_path: Path) -> None:
    partner = tmp_path / "partner"
    _invoke(["solve", str(MINI), "--output-dir", str(partner)], tmp_path)
    out = tmp_path / "validate"
    _invoke(
        ["validate", str(MINI), str(partner), "--output-dir", str(out)], tmp_path
    )
    assert (out / "validation.json").exists()


@pytest.mark.slow
def test_agent(tmp_path: Path) -> None:
    out = tmp_path / "agent"
    root = _discoverable_feeder(tmp_path)
    _invoke(
        ["agent", "compare feeders", "--root", str(root), "--output-dir", str(out)],
        tmp_path,
    )
    # The scripted agent writes its report to <output_dir>/REPORT.md (it does
    # not write a top-level manifest; each tool writes under <output_dir>/st/fd).
    assert (out / "REPORT.md").exists()


def test_mcp_help(tmp_path: Path) -> None:
    # Do not start the stdio server (would block); --help is the smoke.
    result = RUNNER.invoke(app, ["mcp", "--help"])
    assert result.exit_code == 0, result.output


@pytest.mark.slow
def test_runs_list(tmp_path: Path) -> None:
    root = tmp_path / "runsroot"
    _invoke(["solve", str(MINI), "--output-dir", str(root / "a")], tmp_path)
    _invoke(["runs", "list", str(root)], tmp_path)


@pytest.mark.slow
def test_runs_diff(tmp_path: Path) -> None:
    a = tmp_path / "runsdiff" / "a"
    b = tmp_path / "runsdiff" / "b"
    _invoke(["solve", str(MINI), "--output-dir", str(a)], tmp_path)
    _invoke(["solve", str(MINI), "--output-dir", str(b)], tmp_path)
    _invoke(["runs", "diff", str(a), str(b)], tmp_path)
