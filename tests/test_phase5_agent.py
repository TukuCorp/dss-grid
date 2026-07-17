"""Phase 5 — provider-agnostic agent layer."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.agent import (
    Agent,
    Tool,
    ToolRegistry,
    build_default_registry,
    narrate_run,
    narrate_tea,
)

REF_ROOT = (
    Path(__file__).resolve().parents[1]
    / "ref"
    / "UDICO Hosting Capacity Analysis"
    / "opendss"
    / "22kVPowerNetwork"
    / "TuyHaStation3T"
)


def test_tool_registry_register_call_schema() -> None:
    reg = ToolRegistry()
    reg.register(
        Tool(
            "echo",
            "echo back",
            {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]},
            lambda x: {"x": x},
        )
    )
    assert reg.names() == ["echo"]
    assert reg.call("echo", x=5) == {"x": 5}
    schema = reg.schemas()[0]
    assert schema["name"] == "echo"
    assert "input_schema" in schema


def test_default_registry_exposes_analyzer_tools() -> None:
    reg = build_default_registry()
    # The original four scripted-plan tools must still be present (back-compat);
    # the full 14-tool parity set is asserted in test_agent_registry_parity.py.
    assert {
        "discover_feeders",
        "solve_snapshot",
        "sweep_hosting_capacity",
        "write_report",
    } <= set(reg.names())
    # Every tool must advertise a valid JSON-schema object.
    for s in reg.schemas():
        assert s["input_schema"]["type"] == "object"


def test_agent_none_requires_root() -> None:
    with pytest.raises(ValueError, match="model root"):
        Agent(provider="none").run("compare feeders", root=None)


def test_agent_unknown_provider() -> None:
    with pytest.raises(ValueError, match="unknown provider"):
        Agent(provider="bogus").run("x", root=Path("."))  # type: ignore[arg-type]


def test_narrate_run_without_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="no LLM provider"):
        narrate_run(1, 0, 2, 3, 0.9, 1.0, 0.0)


def test_agent_anthropic_without_key_raises_clear_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        Agent(provider="anthropic").run("x", root=tmp_path, output_dir=tmp_path)


def test_agent_openai_without_key_raises_clear_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        Agent(provider="openai-compatible").run("x", root=tmp_path, output_dir=tmp_path)


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
def test_agent_scripted_end_to_end(tmp_path: Path) -> None:
    report = Agent(provider="none").run(
        "compare hosting capacity of feeders 475 and 477",
        root=REF_ROOT,
        output_dir=tmp_path,
    )
    text = Path(report).read_text(encoding="utf-8")
    assert "agent report" in text.lower()
    assert "475" in text and "477" in text
    assert "HC (SG)" in text and "HC (OF)" in text
    assert "Interpretation" in text
    # Per-feeder run artifacts were written too.
    assert (tmp_path / "TuyHaStation3T" / "475" / "REPORT.md").exists()
    assert (tmp_path / "TuyHaStation3T" / "475" / "hosting_capacity.csv").exists()


def test_narrate_tea_picks_best_npv() -> None:
    results = [
        {"scenario": "baseline", "npv_usd": "0"},
        {"scenario": "rooftop", "npv_usd": "150000"},
        {"scenario": "private-wire", "npv_usd": "80000"},
    ]
    text = narrate_tea(results, breakeven_km=4.2)
    assert "rooftop" in text
    assert "150,000" in text
    assert "4.2 km" in text


def test_narrate_tea_no_breakeven() -> None:
    results = [{"scenario": "baseline", "npv_usd": "100"}]
    text = narrate_tea(results, breakeven_km=None)
    assert "No breakeven crossing" in text


def test_narrate_tea_empty() -> None:
    assert "No techno-economic" in narrate_tea([])


def test_agent_collects_tea_narration(tmp_path: Path) -> None:
    run_dir = tmp_path / "station" / "feeder"
    run_dir.mkdir(parents=True)
    (run_dir / "tea_results.csv").write_text(
        "scenario,npv_usd\nbaseline,0\nrooftop,100000\n", encoding="utf-8"
    )
    (run_dir / "tea_sweep.csv").write_text(
        "distance_km,npv_usd,breakeven_km\n1,100,,\n10,-100,5.0\n", encoding="utf-8"
    )
    agent = Agent(provider="none")
    fake_rows = [
        (
            {"station": "station", "feeder": "feeder"},
            {
                "pct_losses": 1.0,
                "n_undervoltages": 0,
                "n_overvoltages": 0,
                "n_transformer_overloads": 0,
                "n_line_overloads": 0,
                "min_pu_voltage": 0.95,
            },
            {
                "hosting_capacity_pct": 50.0,
                "hosting_capacity_sg_pct": 50.0,
                "hosting_capacity_of_pct": 25.0,
            },
            run_dir,
        )
    ]
    report_path = agent._write_comparison("test", tmp_path, fake_rows)
    text = Path(report_path).read_text(encoding="utf-8")
    assert "Techno-economic analysis" in text
    assert "rooftop" in text
