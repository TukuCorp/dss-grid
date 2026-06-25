"""Plan 4 - Private-wire (DPPA) scenario builder + BESS sizing.

Models a new 22 kV private wire connecting the IP feeder to a nearby solar
(+BESS) facility, then runs the Plans 1-2 grid-impact checks on the augmented
circuit. NREL Vietnam IP Energy Assessments sections 1.4-1.7.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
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


@dataclass
class BESSizingResult:
    """Outcome of :func:`size_bess_for_constraints`."""

    bess_kw: float
    bess_kwh: float
    criteria_ok: bool
    backfeed_ok: bool
    binding: str


def _build_and_check(
    dss: Any,
    master_file: Path,
    *,
    point_of_connection: str,
    line_length_km: float,
    remote_pv_kw: float,
    bess_kw: float,
    bess_kwh: float,
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
    allow_export: bool,
) -> tuple[bool, bool, str]:
    """Build the private wire, solve, and return (criteria_ok, backfeed_ok, binding)."""
    from dss_grid import checks
    from dss_grid.solver import _command

    _command(dss, "Clear")
    _command(dss, f'Redirect "{Path(master_file)}"')
    _command(dss, "Set Voltagebases=[22, 0.4]")
    _command(dss, "Calcvoltagebases")
    build_private_wire(
        dss,
        point_of_connection=point_of_connection,
        line_length_km=line_length_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=bess_kw,
        remote_bess_kwh=bess_kwh,
    )
    _command(dss, "Solve")
    if not bool(dss.Solution.Converged()):
        return False, False, "no_convergence"
    under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
    xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
    line, _ = checks.check_line_overloads(dss, line_max_pu)
    rev = checks.check_backfeed(dss, allow_export=allow_export)
    criteria_ok = not (under or over or xfmr or line)
    backfeed_ok = not rev
    if not criteria_ok:
        if over:
            binding = "overvoltage"
        elif under:
            binding = "undervoltage"
        elif xfmr:
            binding = "xfmr_overload"
        else:
            binding = "line_overload"
    elif not backfeed_ok:
        binding = "backfeed"
    else:
        binding = "none"
    return criteria_ok, backfeed_ok, binding


def size_bess_for_constraints(
    master_file: Path,
    *,
    point_of_connection: str,
    line_length_km: float,
    remote_pv_kw: float,
    lo_kw: float = 0.0,
    hi_kw: float = 5000.0,
    tol_kw: float = 10.0,
    duration_hours: float = 2.0,
    allow_export: bool = False,
    upper_pu: float = 1.05,
    lower_pu: float = 0.95,
    transformer_max_pu: float = 1.0,
    line_max_pu: float = 1.0,
) -> BESSizingResult:
    """Find the smallest BESS that holds the augmented circuit within criteria.

    Bisects on BESS kW with ``kWh = kW * duration_hours`` until the BESS just
    clears all voltage/thermal criteria and the no-back-feed constraint (unless
    ``allow_export`` is True). Returns a :class:`BESSizingResult` with the sized
    BESS, the criteria/back-feed status, and the binding criterion.
    """
    from dss_grid.solver import _load_dss

    dss = _load_dss()
    bess_kw = hi_kw
    bess_kwh = bess_kw * duration_hours
    binding = "none"
    criteria_ok = False
    backfeed_ok = False

    hi_crit, hi_back, hi_bind = _build_and_check(
        dss,
        master_file,
        point_of_connection=point_of_connection,
        line_length_km=line_length_km,
        remote_pv_kw=remote_pv_kw,
        bess_kw=hi_kw,
        bess_kwh=hi_kw * duration_hours,
        upper_pu=upper_pu,
        lower_pu=lower_pu,
        transformer_max_pu=transformer_max_pu,
        line_max_pu=line_max_pu,
        allow_export=allow_export,
    )
    if not (hi_crit and hi_back):
        return BESSizingResult(
            bess_kw=hi_kw,
            bess_kwh=hi_kw * duration_hours,
            criteria_ok=hi_crit,
            backfeed_ok=hi_back,
            binding=hi_bind,
        )

    lo, hi = lo_kw, hi_kw
    while hi - lo > tol_kw:
        mid = (lo + hi) / 2.0
        crit, back, bind = _build_and_check(
            dss,
            master_file,
            point_of_connection=point_of_connection,
            line_length_km=line_length_km,
            remote_pv_kw=remote_pv_kw,
            bess_kw=mid,
            bess_kwh=mid * duration_hours,
            upper_pu=upper_pu,
            lower_pu=lower_pu,
            transformer_max_pu=transformer_max_pu,
            line_max_pu=line_max_pu,
            allow_export=allow_export,
        )
        if crit and back:
            hi = mid
            binding = "none"
            criteria_ok = True
            backfeed_ok = True
        else:
            lo = mid
            binding = bind
            criteria_ok = crit
            backfeed_ok = back

    bess_kw = hi
    bess_kwh = hi * duration_hours
    return BESSizingResult(
        bess_kw=bess_kw,
        bess_kwh=bess_kwh,
        criteria_ok=criteria_ok,
        backfeed_ok=backfeed_ok,
        binding=binding,
    )
