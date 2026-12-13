"""Every run path produces a Run: same screen, same ladder, same provenance.

The architecture review of ``main@99b38da`` found a live divergence, not a
smell. ``dss-grid hca`` and ``studies.run_study`` both resolved the criterion
thresholds from the study config and both wrote provenance;
``agent._tool_sweep_hosting_capacity`` did neither. It called
``sweep(master, pens)`` with library-default thresholds and its own hard-coded
penetration ladder, and ``grep -c write_run_provenance src/dss_grid/agent.py``
returned 0 against 11 in ``cli.py``. Every agent- and MCP-driven run was
therefore unprovenanced and silently ignored the study config.

``test_agent_registry_parity.py`` could not catch this: it checks tool count
and derived schema shape, not that two paths produce the same Run. These tests
check the thing that was actually broken.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("opendssdirect")

from dss_grid.criteria import Screen

MINI = Path(__file__).resolve().parent / "fixtures" / "mini" / "Master.dss"
_LADDER = [0.0, 50.0]


def _manifest(run_dir: Path) -> dict:
    path = run_dir / "manifest.json"
    assert path.exists(), f"no manifest.json in {run_dir} — the run wrote no provenance"
    return json.loads(path.read_text(encoding="utf-8"))


def test_agent_hca_run_writes_provenance(tmp_path: Path) -> None:
    """The agent path must leave a manifest, like every other run path."""
    from dss_grid.agent import _tool_sweep_hosting_capacity

    _tool_sweep_hosting_capacity(str(MINI), str(tmp_path), penetrations=_LADDER)

    manifest = _manifest(tmp_path)
    assert manifest["command"] == "hca"
    assert (tmp_path / "run_meta.json").exists()


def test_agent_hca_run_records_the_screen_it_used(tmp_path: Path) -> None:
    """A run's manifest must say which thresholds it screened against."""
    from dss_grid.agent import _tool_sweep_hosting_capacity

    _tool_sweep_hosting_capacity(str(MINI), str(tmp_path), penetrations=_LADDER)

    config = _manifest(tmp_path)["config"]
    for field in ("upper_pu", "lower_pu", "transformer_max_pu", "line_max_pu"):
        assert field in config, f"manifest config omits {field}"


def test_hca_run_honours_a_non_default_screen(tmp_path: Path) -> None:
    """The run module screens against the Screen it is handed, not the defaults."""
    from dss_grid.runs import HcaRun

    screen = Screen.defaults().merged(upper_pu=1.02, lower_pu=0.98)
    HcaRun(master_file=MINI, output_dir=tmp_path, penetrations_pct=_LADDER, screen=screen).execute()

    config = _manifest(tmp_path)["config"]
    assert config["upper_pu"] == 1.02
    assert config["lower_pu"] == 0.98


def test_agent_and_run_module_agree_on_the_same_inputs(tmp_path: Path) -> None:
    """Two paths, one Run: identical screen and ladder must give identical HC."""
    from dss_grid.agent import _tool_sweep_hosting_capacity
    from dss_grid.runs import HcaRun

    direct = HcaRun(
        master_file=MINI, output_dir=tmp_path / "direct", penetrations_pct=_LADDER
    ).execute()
    via_agent = _tool_sweep_hosting_capacity(
        str(MINI), str(tmp_path / "agent"), penetrations=_LADDER
    )

    assert direct.hc_sg_pct == via_agent["hosting_capacity_sg_pct"]
    assert direct.hc_of_pct == via_agent["hosting_capacity_of_pct"]


def test_run_writes_the_hosting_capacity_csv(tmp_path: Path) -> None:
    from dss_grid.runs import HcaRun

    result = HcaRun(
        master_file=MINI, output_dir=tmp_path, penetrations_pct=_LADDER
    ).execute()

    assert (tmp_path / "hosting_capacity.csv").exists()
    assert result.run_dir == tmp_path
    assert len(result.samples) > 0
