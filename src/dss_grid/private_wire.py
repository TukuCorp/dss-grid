"""Plan 4 - Private-wire (DPPA) scenario builder + BESS sizing.

Models a new 22 kV private wire connecting the IP feeder to a nearby solar
(+BESS) facility, then runs the Plans 1-2 grid-impact checks on the augmented
circuit. NREL Vietnam IP Energy Assessments sections 1.4-1.7.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Default 22 kV overhead line parameters (per km) used for the near case.
DEFAULT_LINE_R1_PER_KM: float = 0.10
DEFAULT_LINE_X1_PER_KM: float = 0.20
DEFAULT_LINE_C1_PER_KM: float = 3.0
DEFAULT_LINE_NORMAMPS: float = 400.0


@dataclass
class PrivateWireResult:
    """What the private-wire builder added to the circuit."""

    point_of_connection: str
    remote_bus: str
    line_name: str
    line_length_km: float
    pv_name: str
    pv_kw: float
    bess_name: str
    bess_kw: float
    bess_kwh: float


def _sanitize(name: str) -> str:
    return name.replace(".", "_").replace(" ", "_")


def _build_near_private_wire(
    dss: Any,
    *,
    point_of_connection: str,
    line_length_km: float,
    remote_pv_kw: float,
    remote_bess_kw: float,
    remote_bess_kwh: float,
    r1_per_km: float = DEFAULT_LINE_R1_PER_KM,
    x1_per_km: float = DEFAULT_LINE_X1_PER_KM,
    c1_per_km: float = DEFAULT_LINE_C1_PER_KM,
    normamps: float = DEFAULT_LINE_NORMAMPS,
) -> PrivateWireResult:
    """Near case: direct 22 kV line from the POC bus to a remote solar+BESS.

    Creates ``Line.privatewire_pvt`` plus a remote ``PVSystem`` and ``Storage``.
    The POC bus voltage is read from the active circuit to set the remote
    system voltage.
    """
    from dss_grid.solver import _command

    poc = point_of_connection
    remote_bus = f"pvt_remote_{_sanitize(poc)}"
    line_name = f"privatewire_pvt_{_sanitize(poc)}"
    pv_name = f"pvt_pv_{_sanitize(poc)}"
    bess_name = f"pvt_bess_{_sanitize(poc)}"

    dss.Circuit.SetActiveBus(poc)
    kv_base = abs(dss.Bus.kVBase()) or 22.0
    phases = dss.Bus.NumNodes() or 3

    r1 = r1_per_km * line_length_km
    x1 = x1_per_km * line_length_km
    c1 = c1_per_km * line_length_km

    _command(
        dss,
        f"New Line.{line_name} bus1={poc} bus2={remote_bus} "
        f"phases={phases} R1={r1:g} X1={x1:g} C1={c1:g} "
        f"length={line_length_km:g} units=km normamps={normamps:g}",
    )

    if remote_pv_kw > 0:
        _command(
            dss,
            f"New PVSystem.{pv_name} bus1={remote_bus} phases={phases} "
            f"kV={kv_base:g} kVA={remote_pv_kw:g} Pmpp={remote_pv_kw:g} "
            f"pf=1.0 irradiance=1 Model=1 %Cutin=0.1 %Cutout=0.1",
        )

    if remote_bess_kw > 0 and remote_bess_kwh > 0:
        _command(
            dss,
            f"New Storage.{bess_name} bus1={remote_bus} phases={phases} "
            f"kV={kv_base:g} kWrated={remote_bess_kw:g} kWhrated={remote_bess_kwh:g} "
            f"%stored=50 %EffCharge=90 %EffDischarge=90",
        )

    return PrivateWireResult(
        point_of_connection=poc,
        remote_bus=remote_bus,
        line_name=line_name,
        line_length_km=line_length_km,
        pv_name=pv_name,
        pv_kw=remote_pv_kw,
        bess_name=bess_name,
        bess_kw=remote_bess_kw,
        bess_kwh=remote_bess_kwh,
    )


def build_private_wire(
    dss: Any,
    *,
    point_of_connection: str,
    line_length_km: float,
    remote_pv_kw: float,
    remote_bess_kw: float = 0.0,
    remote_bess_kwh: float = 0.0,
    scenario: str = "near",
) -> PrivateWireResult:
    """Augment the active circuit with a private-wire scenario.

    ``scenario='near'`` (default) issues a direct 22 kV line from
    ``point_of_connection`` to a new remote bus carrying a PV system and an
    optional BESS. ``scenario='far'`` raises ``NotImplementedError`` — the
    substation/lumped-equivalent path is a Plan 4 follow-up (see the Grill Me
    on Q-001 in the plan file).
    """
    if scenario == "far":
        raise NotImplementedError(
            "Far-case private wire (110/22 kV substation / lumped-equivalent) "
            "is not yet implemented; pass scenario='near'."
        )
    if scenario != "near":
        raise ValueError(f"Unknown scenario: {scenario!r}; expected 'near' or 'far'.")
    if line_length_km <= 0:
        raise ValueError("line_length_km must be positive.")
    return _build_near_private_wire(
        dss,
        point_of_connection=point_of_connection,
        line_length_km=line_length_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=remote_bess_kw,
        remote_bess_kwh=remote_bess_kwh,
    )
