"""Plan 4 - Private-wire (DPPA) scenario builder + BESS sizing.

Models a new 22 kV private wire connecting the IP feeder to a nearby solar
(+BESS) facility, then runs the Plans 1-2 grid-impact checks on the augmented
circuit.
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
    bess_dispatch: str = "charging"


_VALID_DISPATCH = ("charging", "idling", "discharging")


def _validate_bess_dispatch(bess_dispatch: str) -> str:
    if bess_dispatch not in _VALID_DISPATCH:
        raise ValueError(
            f"unknown bess_dispatch: {bess_dispatch!r} (expected one of "
            f"'charging', 'idling', 'discharging')"
        )
    return bess_dispatch


def _dispatch_state_token(bess_dispatch: str) -> str:
    """Return the ``State=`` token (or '') to append to a Storage command."""
    _validate_bess_dispatch(bess_dispatch)
    if bess_dispatch == "charging":
        return "State=Charging"
    if bess_dispatch == "discharging":
        return "State=Discharging"
    return ""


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
    bess_dispatch: str = "charging",
    r1_per_km: float = DEFAULT_LINE_R1_PER_KM,
    x1_per_km: float = DEFAULT_LINE_X1_PER_KM,
    c1_per_km: float = DEFAULT_LINE_C1_PER_KM,
    normamps: float = DEFAULT_LINE_NORMAMPS,
) -> PrivateWireResult:
    """Near case: direct 22 kV line from the POC bus to a remote solar+BESS.

    Creates ``Line.privatewire_pvt`` plus a remote ``PVSystem`` and ``Storage``.
    The POC bus voltage is read from the active circuit to set the remote
    system voltage. ``bess_dispatch`` is the dispatch posture a snapshot solve
    should hold the battery in: ``"charging"`` (default, rated power absorption
    — what an export-limiting battery does during a PV peak), ``"idling"``
    (legacy behavior, no ``State=`` token), or ``"discharging"``.
    """
    from dss_grid.pv_placement import bus_element_kv, bus_phase_nodes, resolve_bus_nodes
    from dss_grid.solver import _command

    poc = point_of_connection
    remote_bus = f"pvt_remote_{_sanitize(poc)}"
    line_name = f"privatewire_pvt_{_sanitize(poc)}"
    pv_name = f"pvt_pv_{_sanitize(poc)}"
    bess_name = f"pvt_bess_{_sanitize(poc)}"
    _validate_bess_dispatch(bess_dispatch)

    poc_base, *poc_node_tokens = poc.split(".")
    explicit_nodes = [n for n in poc_node_tokens if n and n != "0"]
    bus_idx = dss.Circuit.SetActiveBus(poc_base)
    if bus_idx == -1:
        # Bus not yet in OpenDSS's bus list (e.g. far bay before Calcvoltagebases);
        # default 22.0 is already line-to-line and must not be scaled by sqrt(3).
        phases = len(explicit_nodes) if explicit_nodes else 3
        kv_base = 22.0
    else:
        live_nodes = bus_phase_nodes(dss, poc_base)
        phases = (
            len(explicit_nodes)
            if explicit_nodes
            else (len(live_nodes) or dss.Bus.NumNodes() or 3)
        )
        raw_kv_base = abs(dss.Bus.kVBase())
        # Fallback 22.0 (when kVBase is 0) is already line-to-line.
        kv_base = bus_element_kv(raw_kv_base, phases) if raw_kv_base > 0 else 22.0

    poc_bus1 = resolve_bus_nodes(dss, poc, phases=phases)
    _command(
        dss,
        f"New Line.{line_name} bus1={poc_bus1} bus2={remote_bus} "
        f"phases={phases} R1={r1_per_km:g} X1={x1_per_km:g} C1={c1_per_km:g} "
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
        state_token = _dispatch_state_token(bess_dispatch)
        state_suffix = f" {state_token}" if state_token else ""
        _command(
            dss,
            f"New Storage.{bess_name} bus1={remote_bus} phases={phases} "
            f"kV={kv_base:g} kWrated={remote_bess_kw:g} kWhrated={remote_bess_kwh:g} "
            f"%stored=50 %EffCharge=90 %EffDischarge=90{state_suffix}",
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
        bess_dispatch=bess_dispatch,
    )


def _build_far_private_wire(
    dss: Any,
    *,
    point_of_connection: str,
    line_length_km: float,
    remote_pv_kw: float,
    remote_bess_kw: float,
    remote_bess_kwh: float,
    bess_dispatch: str = "charging",
    substation_sc_mva: float = 350.0,
    substation_xr_ratio: float = 9.0,
) -> PrivateWireResult:
    """Build an independent 22 kV bay behind a lumped Thevenin source."""
    from dss_grid.solver import _command

    suffix = _sanitize(point_of_connection)
    bay_bus = f"pvt_far_bay_{suffix}"
    _command(
        dss,
        f"New Vsource.pvt_far_source_{suffix} bus1={bay_bus} phases=3 basekv=22 pu=1 "
        f"MVAsc3={substation_sc_mva:g} MVAsc1={substation_sc_mva:g} "
        f"x1r1={substation_xr_ratio:g} x0r0={substation_xr_ratio:g}",
    )
    result = _build_near_private_wire(
        dss,
        point_of_connection=bay_bus,
        line_length_km=line_length_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=remote_bess_kw,
        remote_bess_kwh=remote_bess_kwh,
        bess_dispatch=bess_dispatch,
    )
    result.point_of_connection = point_of_connection
    return result


def build_private_wire(
    dss: Any,
    *,
    point_of_connection: str,
    line_length_km: float,
    remote_pv_kw: float,
    remote_bess_kw: float = 0.0,
    remote_bess_kwh: float = 0.0,
    scenario: str = "near",
    bess_dispatch: str = "charging",
    substation_sc_mva: float = 350.0,
    substation_xr_ratio: float = 9.0,
) -> PrivateWireResult:
    """Augment the active circuit with a private-wire scenario.

    ``scenario='near'`` (default) issues a direct 22 kV line from
    ``point_of_connection`` to a new remote bus carrying a PV system and an
    optional BESS. ``scenario='far'`` uses an independent 22 kV bay behind a
    lumped 110/22 kV Thevenin source equivalent. ``bess_dispatch`` is the
    snapshot dispatch posture for the battery (see
    :func:`_build_near_private_wire`); any value outside
    ``{"charging", "idling", "discharging"}`` raises ``ValueError``.
    """
    if line_length_km <= 0:
        raise ValueError("line_length_km must be positive.")
    _validate_bess_dispatch(bess_dispatch)
    if scenario == "far":
        return _build_far_private_wire(
            dss,
            point_of_connection=point_of_connection,
            line_length_km=line_length_km,
            remote_pv_kw=remote_pv_kw,
            remote_bess_kw=remote_bess_kw,
            remote_bess_kwh=remote_bess_kwh,
            bess_dispatch=bess_dispatch,
            substation_sc_mva=substation_sc_mva,
            substation_xr_ratio=substation_xr_ratio,
        )
    if scenario != "near":
        raise ValueError(f"Unknown scenario: {scenario!r}; expected 'near' or 'far'.")
    return _build_near_private_wire(
        dss,
        point_of_connection=point_of_connection,
        line_length_km=line_length_km,
        remote_pv_kw=remote_pv_kw,
        remote_bess_kw=remote_bess_kw,
        remote_bess_kwh=remote_bess_kwh,
        bess_dispatch=bess_dispatch,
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
    scenario: str = "near",
    bess_dispatch: str = "charging",
    substation_sc_mva: float = 350.0,
    substation_xr_ratio: float = 9.0,
    voltage_bases_kv: list[float] | None = None,
) -> tuple[bool, bool, str]:
    """Build the private wire, solve, and return (criteria_ok, backfeed_ok, binding)."""
    from dss_grid import checks
    from dss_grid.engine import DssSession
    from dss_grid.solver import _command

    if voltage_bases_kv is None:
        voltage_bases_kv = [22.0, 0.4]
    bases_str = ", ".join(str(v) for v in voltage_bases_kv)

    with DssSession() as session:
        dss = session.raw()
        _command(dss, "Clear")
        _command(dss, f'Redirect "{Path(master_file)}"')
        _command(dss, f"Set Voltagebases=[{bases_str}]")
        _command(dss, "Calcvoltagebases")
        build_private_wire(
            dss,
            point_of_connection=point_of_connection,
            line_length_km=line_length_km,
            remote_pv_kw=remote_pv_kw,
            remote_bess_kw=bess_kw,
            remote_bess_kwh=bess_kwh,
            scenario=scenario,
            bess_dispatch=bess_dispatch,
            substation_sc_mva=substation_sc_mva,
            substation_xr_ratio=substation_xr_ratio,
        )
        # Re-calc voltage bases: the private-wire remote bus is created after the
        # first Calcvoltagebases, so without this it inherits kVBase=0 and every
        # p.u. voltage on it reads as a false overvoltage (~1e4 p.u.).
        _command(dss, "Calcvoltagebases")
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
    scenario: str = "near",
    bess_dispatch: str = "charging",
    substation_sc_mva: float = 350.0,
    substation_xr_ratio: float = 9.0,
) -> BESSizingResult:
    """Find the smallest BESS that holds the augmented circuit within criteria.

    Bisects on BESS kW with ``kWh = kW * duration_hours`` until the BESS just
    clears all voltage/thermal criteria and the no-back-feed constraint (unless
    ``allow_export`` is True). Returns a :class:`BESSizingResult` with the sized
    BESS, the criteria/back-feed status, and the binding criterion.
    """
    from dss_grid.engine import DssSession

    with DssSession() as session:
        dss = session.raw()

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
            scenario=scenario,
            bess_dispatch=bess_dispatch,
            substation_sc_mva=substation_sc_mva,
            substation_xr_ratio=substation_xr_ratio,
        )
        if not (hi_crit and hi_back):
            return BESSizingResult(
                bess_kw=hi_kw,
                bess_kwh=hi_kw * duration_hours,
                criteria_ok=hi_crit,
                backfeed_ok=hi_back,
                binding=hi_bind,
            )

        # Invariant: `hi` always corresponds to a config that has already passed
        # `_build_and_check` (established above and reasserted below), so the
        # returned diagnostics for `bess_kw=hi` are always "all clear" — no need
        # to carry over whichever branch the bisection loop happened to run last.
        lo, hi = lo_kw, hi_kw
        while hi - lo > tol_kw:
            mid = (lo + hi) / 2.0
            crit, back, _bind = _build_and_check(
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
                scenario=scenario,
                bess_dispatch=bess_dispatch,
                substation_sc_mva=substation_sc_mva,
                substation_xr_ratio=substation_xr_ratio,
            )
            if crit and back:
                hi = mid
            else:
                lo = mid

    return BESSizingResult(
        bess_kw=hi,
        bess_kwh=hi * duration_hours,
        criteria_ok=True,
        backfeed_ok=True,
        binding="none",
    )
