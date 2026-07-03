"""Edge cases for checks.py: malformed/zero-rated elements must not crash a sweep."""

from __future__ import annotations

from dss_grid.checks import check_line_overloads, check_transformer_overloads


class _FakeActiveClass:
    def __init__(self, count: int) -> None:
        self._count = count
        self._i = 0

    def First(self) -> int:
        self._i = 0
        return 1 if self._count > 0 else 0

    def Next(self) -> int:
        self._i += 1
        return 1 if self._i < self._count else 0


class _FakeCircuit:
    def __init__(self) -> None:
        self.active_class = ""

    def SetActiveClass(self, name: str) -> None:
        self.active_class = name


class _FakeProperties:
    def __init__(self, values: list[dict[str, str]]) -> None:
        self._values = values
        self._i = 0

    def Value(self, key: str) -> str:
        return self._values[self._i][key]


class _FakeCktElement:
    def __init__(self, names: list[str], n_phases: list[int], currents: list[list[float]]) -> None:
        self._names = names
        self._n_phases = n_phases
        self._currents = currents
        self._i = 0

    def Name(self) -> str:
        return self._names[self._i]

    def NumPhases(self) -> int:
        return self._n_phases[self._i]

    def CurrentsMagAng(self) -> list[float]:
        return self._currents[self._i]

    def Currents(self) -> list[float]:
        # length 4x phase count, matching check_line_overloads' 0.25 * len() convention.
        return [0.0] * (4 * self._n_phases[self._i])

    def NormalAmps(self) -> float:
        return self._normal_amps[self._i]


class _FakeTransformerDSS:
    """Two transformers: index 0 has a valid kVs, index 1 has hs_kv == 0."""

    def __init__(self, kvs_values: list[str]) -> None:
        n = len(kvs_values)
        self.Circuit = _FakeCircuit()
        self.ActiveClass = _FakeActiveClass(n)
        self.Properties = _FakeProperties(
            [{"kVs": kvs, "kVA": "100", "buses": "[a, b]"} for kvs in kvs_values]
        )
        self.CktElement = _FakeCktElement(
            names=[f"t{i}" for i in range(n)],
            n_phases=[3] * n,
            currents=[[10.0, 0, 10.0, 0, 10.0, 0]] * n,
        )
        self.Properties._i = 0
        self._advance = 0

        active_class = self.ActiveClass
        properties = self.Properties
        ckt_element = self.CktElement

        orig_first = active_class.First
        orig_next = active_class.Next

        def first() -> int:
            properties._i = 0
            ckt_element._i = 0
            return orig_first()

        def next_() -> int:
            r = orig_next()
            properties._i = active_class._i
            ckt_element._i = active_class._i
            return r

        active_class.First = first  # type: ignore[method-assign]
        active_class.Next = next_  # type: ignore[method-assign]


def test_check_transformer_overloads_skips_zero_kv_instead_of_crashing() -> None:
    # First transformer has hs_kv=0 (malformed/edge-case rating) which would
    # divide-by-zero; second is a normal, valid transformer.
    dss = _FakeTransformerDSS(["[0, 0.4]", "[22, 0.4]"])
    overloaded, unloaded = check_transformer_overloads(dss, max_pu=1.0)
    # Must not raise, and must still evaluate the valid second transformer.
    assert "t0" not in overloaded and "t0" not in unloaded
    assert "t1" in overloaded or "t1" in unloaded


def test_check_transformer_overloads_skips_malformed_kvs_instead_of_crashing() -> None:
    # First transformer's kVs has no comma (single value, no second winding kV).
    dss = _FakeTransformerDSS(["[22]", "[22, 0.4]"])
    overloaded, unloaded = check_transformer_overloads(dss, max_pu=1.0)
    assert "t0" not in overloaded and "t0" not in unloaded
    assert "t1" in overloaded or "t1" in unloaded


def test_check_transformer_overloads_skips_kvs_with_no_brackets_instead_of_crashing() -> None:
    # First transformer's kVs property has no "[" at all (fully malformed string).
    dss = _FakeTransformerDSS(["22, 0.4", "[22, 0.4]"])
    overloaded, unloaded = check_transformer_overloads(dss, max_pu=1.0)
    assert "t0" not in overloaded and "t0" not in unloaded
    assert "t1" in overloaded or "t1" in unloaded


def test_check_transformer_overloads_skips_zero_kva_instead_of_crashing() -> None:
    # First transformer has kVA=0, which would divide-by-zero in limit_per_phase.
    dss = _FakeTransformerDSS(["[22, 0.4]", "[22, 0.4]"])
    dss.Properties._values[0]["kVA"] = "0"
    overloaded, unloaded = check_transformer_overloads(dss, max_pu=1.0)
    assert "t0" not in overloaded and "t0" not in unloaded
    assert "t1" in overloaded or "t1" in unloaded


def test_check_transformer_overloads_skips_empty_currents_instead_of_crashing() -> None:
    # First transformer reports zero measured phases (empty magnitudes list).
    dss = _FakeTransformerDSS(["[22, 0.4]", "[22, 0.4]"])
    dss.CktElement._currents[0] = []
    overloaded, unloaded = check_transformer_overloads(dss, max_pu=1.0)
    assert "t0" not in overloaded and "t0" not in unloaded
    assert "t1" in overloaded or "t1" in unloaded


class _FakeLineDSS:
    def __init__(self, normal_amps: list[float]) -> None:
        n = len(normal_amps)
        self.Circuit = _FakeCircuit()
        self.ActiveClass = _FakeActiveClass(n)
        self.Properties = _FakeProperties(
            [{"bus1": "a", "bus2": "b"} for _ in range(n)]
        )
        self.CktElement = _FakeCktElement(
            names=[f"l{i}" for i in range(n)],
            n_phases=[3] * n,
            currents=[[10.0, 0, 10.0, 0, 10.0, 0]] * n,
        )
        self.CktElement._normal_amps = normal_amps
        properties = self.Properties
        ckt_element = self.CktElement
        active_class = self.ActiveClass
        orig_first = active_class.First
        orig_next = active_class.Next

        def first() -> int:
            properties._i = 0
            ckt_element._i = 0
            return orig_first()

        def next_() -> int:
            r = orig_next()
            properties._i = active_class._i
            ckt_element._i = active_class._i
            return r

        active_class.First = first  # type: ignore[method-assign]
        active_class.Next = next_  # type: ignore[method-assign]


def test_check_line_overloads_skips_zero_normal_amps_instead_of_crashing() -> None:
    # First line has NormalAmps=0 (unset ampacity), which would divide-by-zero.
    # Second line has a real, exceeded rating (10 A over a 5 A limit).
    dss = _FakeLineDSS([0.0, 5.0])
    overloaded, unloaded = check_line_overloads(dss, max_pu=1.0)
    assert "l0" not in overloaded and "l0" not in unloaded
    assert "l1" in overloaded


def test_check_line_overloads_skips_empty_currents_instead_of_crashing() -> None:
    # First line reports zero measured phases (empty magnitudes list) despite a
    # valid NormalAmps rating; second line has a real, exceeded rating.
    dss = _FakeLineDSS([5.0, 5.0])
    dss.CktElement._currents[0] = []
    dss.CktElement._n_phases[0] = 0
    overloaded, unloaded = check_line_overloads(dss, max_pu=1.0)
    assert "l0" not in overloaded and "l0" not in unloaded
    assert "l1" in overloaded
