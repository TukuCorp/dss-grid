"""Phase 6 — pandapower cross-check."""

from __future__ import annotations

from pathlib import Path

import pytest

from dss_grid.crosscheck import CrossCheckResult, _strip_nodes, _vsource_bus

pytestmark = pytest.mark.slow

REF_ROOT = (
    Path(__file__).resolve().parents[1]
    / "ref"
    / "UDICO Hosting Capacity Analysis"
    / "opendss"
    / "22kVPowerNetwork"
    / "TuyHaStation3T"
)


def test_strip_nodes() -> None:
    assert _strip_nodes("BusName.1.2.3") == "busname"
    assert _strip_nodes("plain") == "plain"


class _FakeCircuit:
    def __init__(self) -> None:
        self.active_element = ""

    def SetActiveElement(self, name: str) -> None:
        self.active_element = name


class _FakeVsources:
    def AllNames(self) -> list[str]:
        return ["source"]


class _FakeProperties:
    def Value(self, key: str) -> str:
        assert key == "bus1"
        return "remotebus.1.2.3"


class _FakeVsourceDSS:
    """AllBusNames()[0] would be 'firstbus', but the Vsource is on 'remotebus'."""

    def __init__(self) -> None:
        self.Circuit = _FakeCircuit()
        self.Vsources = _FakeVsources()
        self.Properties = _FakeProperties()

    def AllBusNames(self) -> list[str]:
        return ["firstbus", "remotebus"]


def test_vsource_bus_is_not_assumed_to_be_first_bus() -> None:
    dss = _FakeVsourceDSS()
    assert _vsource_bus(dss) == "remotebus"
    assert dss.Circuit.active_element == "Vsource.source"


def test_crosscheck_result_exceedances() -> None:
    r = CrossCheckResult(
        converged=True,
        comparison={
            "a": (1.00, 1.00, 0.001),
            "b": (0.95, 0.94, 0.010),
        },
        max_abs_diff=0.010,
    )
    assert set(r.exceedances(0.005)) == {"b"}
    assert r.exceedances(0.02) == {}


def test_crosscheck_reports_skipped_storage(tmp_path: Path) -> None:
    pytest.importorskip("pandapower")
    from dss_grid.crosscheck import solve_pandapower

    master = tmp_path / "storage.dss"
    master.write_text(
        "Clear\n"
        "Set DefaultBaseFrequency=50\n"
        "New Circuit.x basekv=22 pu=1.0 phases=3 bus1=src "
        "MVAsc3=500 MVAsc1=500 x1r1=4 x0r0=4\n"
        "New Line.l1 bus1=src bus2=mid phases=3 R1=0.4 X1=0.6 C1=3.0 "
        "length=5 units=km normamps=400\n"
        "New Load.load1 phases=3 bus1=mid conn=wye kv=22 kw=500 pf=0.95 model=1\n"
        "New Storage.bess bus1=mid phases=3 kV=22 kWrated=500 kWhrated=1000 %stored=50\n"
        "Set Voltagebases=[22]\n"
        "Calcvoltagebases\n",
        encoding="utf-8",
    )
    result = solve_pandapower(master)
    assert result.skipped_elements.get("Storage") == 1


def test_crosscheck_mini_skipped_elements_empty() -> None:
    pytest.importorskip("pandapower")
    from dss_grid.crosscheck import solve_pandapower

    result = solve_pandapower(Path("tests/fixtures/mini/Master.dss"))
    assert result.skipped_elements == {}


@pytest.mark.skipif(not REF_ROOT.exists(), reason="partner ref/ tree not present")
@pytest.mark.parametrize("feeder", ["475", "477"])
def test_pandapower_agrees_within_half_percent(feeder: str) -> None:
    pytest.importorskip("pandapower")
    from dss_grid.crosscheck import solve_pandapower

    result = solve_pandapower(REF_ROOT / feeder / "Master.dss")
    assert result.converged
    # Independent NR power flow must reproduce OpenDSS bus voltages to <0.5%,
    # despite the documented positive-sequence / transformer-%R approximations.
    assert result.max_abs_diff < 0.005, result.exceedances(0.005)
