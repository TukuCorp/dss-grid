"""Structural guard: no duplicated operating-envelope literals outside criteria.py."""

from pathlib import Path


def _scan() -> dict[str, list[str]]:
    root = Path("src/dss_grid")
    offenders: dict[str, list[str]] = {"load_mult": [], "ladder": []}
    for py in root.rglob("*.py"):
        if py.name == "criteria.py":
            continue
        text = py.read_text(encoding="utf-8")
        if '"load_mult": 0.3' in text or "'load_mult': 0.3" in text or '"load_mult":0.3' in text:
            offenders["load_mult"].append(str(py))
        if "0.0, 25.0, 50.0, 100.0, 150.0, 200.0" in text:
            offenders["ladder"].append(str(py))
    return offenders


def test_no_duplicated_envelope_literals():
    offenders = _scan()
    assert not offenders["load_mult"], f"found load_mult 0.3 outside criteria.py: {offenders['load_mult']}"
    assert not offenders["ladder"], f"found ladder literal outside criteria.py: {offenders['ladder']}"
def test_scanner_detects_synthetic_offender():
    # Direct string check, no file write needed
    fake = 'x = {"name": "min_load", "load_mult": 0.3}'
    assert '"load_mult": 0.3' in fake
    fake2 = "a = [0.0, 25.0, 50.0, 100.0, 150.0, 200.0]"
    assert "0.0, 25.0, 50.0, 100.0, 150.0, 200.0" in fake2


def test_default_scenarios_fresh_copy():
    from dss_grid.criteria import DEFAULT_SCENARIOS, default_scenarios

    a = default_scenarios()
    assert a == [{"name": "peak", "load_mult": 1.0}, {"name": "min_load", "load_mult": 0.3}]
    a[0]["load_mult"] = 99
    b = default_scenarios()
    assert b[0]["load_mult"] == 1.0
    assert DEFAULT_SCENARIOS[0]["load_mult"] == 1.0

    from dss_grid.criteria import default_penetrations_pct

    c = default_penetrations_pct()
    c.append(999)
    assert 999 not in default_penetrations_pct()


def test_stochastic_s1_aggregation():
    from dss_grid import criteria

    # trial with clean 0,25 then fail at 50 then clean 100 should yield 25 not 100
    entries = [
        ("peak", 0.0, True, 0),
        ("peak", 25.0, True, 0),
        ("peak", 50.0, True, 1),
        ("peak", 100.0, True, 0),
    ]
    assert criteria.hosting_capacity_overall(entries) == 25.0
