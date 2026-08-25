"""Criteria evaluation layer — the seam between the engine and the criteria.

``DssSession`` owns *engine access only* (load / place_pv / solve / trial /
raw); evaluating the eight hosting-capacity criteria on a solved circuit is
this module's job. Moving ``DssSession.sample`` here (v2.4.0) removes the
engine module's lazy imports of ``hosting_capacity``, ``checks``, and
``protection``, and replaces the private-attribute baseline passing
(``session._last_losses_kw`` / ``session._last_faults`` and their seven
``# type: ignore[attr-defined]`` comments in ``hosting_capacity.py``) with an
explicit :class:`SweepBaseline` object the caller owns.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from dss_grid.solver import _command, bus_pu_voltages, fault_study_in_place

if TYPE_CHECKING:
    from dss_grid.engine import DssSession


@dataclass
class SweepBaseline:
    """Per-scenario baselines captured at the minimum penetration level.

    The losses criterion compares each level's losses against the scenario's
    minimum-level baseline; the protection criterion compares fault currents
    against the minimum-level fault study. The sweep owns one baseline per
    scenario and passes it into every :func:`evaluate_sample` call, which
    updates it in place with the current level's values.
    """

    losses_kw: float | None = None
    faults: dict[str, float] | None = None


def evaluate_sample(
    session: DssSession,
    *,
    upper_pu: float,
    lower_pu: float,
    transformer_max_pu: float,
    line_max_pu: float,
    voltage_step_pct: float,
    penetration_pct: float,
    scenario: str,
    interrupting_ratings: dict[str, float] | None,
    protection_margin_pct: float | None,
    losses_max_increase_pct: float | None,
    baseline: SweepBaseline,
) -> Any:
    """Evaluate **every** criterion on the session's already-solved circuit.

    Body moved verbatim from ``DssSession.sample`` (v2.4.0). The losses and
    protection baselines are read from ``baseline`` (captured at the minimum
    penetration level); the fault study runs in-place (PV scaling intact)
    *before* the flicker comparison zeroes PV irradiance, preserving
    protection's view of DER fault contribution. The flicker DER-off
    re-solve happens here. Updates ``baseline`` in place with this level's
    losses and fault currents for the next level, and returns an
    ``HCSample``.
    """
    from dss_grid import checks
    from dss_grid.hosting_capacity import HCSample, _existing_pv_names
    from dss_grid.protection import check_protection_impact

    dss = session.raw()

    converged = bool(dss.Solution.Converged())
    under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
    xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
    line, _ = checks.check_line_overloads(dss, line_max_pu)
    rev_flow = checks.check_reverse_power_flow(dss)
    bus_v, _, _ = bus_pu_voltages(dss)
    min_v = bus_v[0][0] if bus_v else 0.0
    max_v = bus_v[-1][0] if bus_v else 0.0
    losses_kw = dss.Circuit.Losses()[0] / 1000.0
    pv_kw = 0.0
    for name in _existing_pv_names(dss):
        dss.PVsystems.Name(name)
        pv_kw += dss.PVsystems.Pmpp()

    losses_base_kw = baseline.losses_kw
    if losses_base_kw is None:
        losses_base_kw = losses_kw
    n_losses_violations = 0
    if losses_max_increase_pct is not None:
        if losses_base_kw > 0 and losses_kw > losses_base_kw * (
            1 + losses_max_increase_pct / 100
        ):
            n_losses_violations = 1

    der_on_v: dict[str, float] = {name: v for v, name in bus_v}

    # Fault study runs in-place (PV scaling intact) before the flicker block
    # below zeroes PV irradiance — otherwise protection would be blind to
    # DER fault contribution.
    faults_pen = fault_study_in_place(dss)
    faults_base = baseline.faults or faults_pen
    n_prot_violations = check_protection_impact(
        faults_base,
        faults_pen,
        interrupting_ratings,
        margin_pct=protection_margin_pct,
    )

    for name in _existing_pv_names(dss):
        _command(dss, f"Edit PVSystem.{name} irradiance=0")
    _command(dss, "Solve")
    der_off_bus_v, _, _ = bus_pu_voltages(dss)
    der_off_v: dict[str, float] = {name: v for v, name in der_off_bus_v}
    n_flicker = len(
        checks.check_voltage_fluctuation(
            der_on_v,
            der_off_v,
            max_step=voltage_step_pct,
        )
    )

    sample = HCSample(
        penetration_pct=penetration_pct,
        scenario=scenario,
        n_overvoltages=len(over),
        n_undervoltages=len(under),
        n_xfmr_overloads=len(xfmr),
        n_line_overloads=len(line),
        reverse_flow=bool(rev_flow),
        min_pu_voltage=min_v,
        max_pu_voltage=max_v,
        converged=converged,
        n_protection_violations=n_prot_violations,
        n_flicker_violations=n_flicker,
        n_losses_violations=n_losses_violations,
        losses_kw=losses_kw,
        pv_kw=pv_kw,
    )
    baseline.losses_kw = losses_kw
    baseline.faults = faults_pen
    return sample
