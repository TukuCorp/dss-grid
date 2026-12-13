"""Protection / fault-current criterion (opt-in binding criterion).

A real, ratings-aware, PV-contribution-aware binding criterion: the
criterion is inactive (no bus is ever flagged) unless interrupting ratings
are supplied, via a sidecar ``interrupting_ratings.yaml`` beside the master
file or the ``interrupting_ratings`` config mapping — there is no "unknown
rating" flagging mode. See :func:`dss_grid.solver.fault_study_in_place` for
the in-place (PV-scaling-preserving) fault study this module consumes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dss_grid.criteria import Screen
from dss_grid.pv_placement import (
    _existing_pv_names,
    _scale_existing_pv,
    _synthesize_pv,
)


def parse_interrupting_ratings(master_file: Path) -> dict[str, float]:
    """Read a sidecar ``<master_dir>/interrupting_ratings.yaml`` if present.

    Expected format: a mapping of bus or device name to interrupting rating
    in kA, e.g. ``{"busA": 10.0, "busB": 12.5}``. Returns ``{}`` when the
    sidecar file does not exist.
    """
    import yaml

    path = Path(master_file).parent / "interrupting_ratings.yaml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not data:
        return {}
    return {str(k): float(v) for k, v in data.items()}


def fault_current_contribution(
    faults_base: dict[str, float],
    faults_pen: dict[str, float],
) -> dict[str, float]:
    """Return per-bus ``faults_pen[b] - faults_base.get(b, 0.0)`` (kA)."""
    return {bus: isc - faults_base.get(bus, 0.0) for bus, isc in faults_pen.items()}


def check_protection_impact(
    faults_base: dict[str, float],
    faults_pen: dict[str, float],
    ratings: dict[str, float] | None,
    *,
    margin_pct: float | None = None,
) -> int:
    """Count buses whose fault current now exceeds their interrupting rating.

    A rated bus ``b`` counts as a violation when its penetration-level fault
    current exceeds its rating outright, OR (when ``margin_pct`` is given)
    when it has grown past ``faults_base[b] * (1 + margin_pct/100)`` from a
    nonzero baseline AND has also crossed within ``margin_pct`` percent of
    its rating (``faults_pen[b] > ratings[b] * (1 - margin_pct/100)``) —
    signaling eroded coordination margin, not just an outright exceedance.
    Buses absent from ``ratings`` never count (unrated ⇒ criterion inactive
    for that bus); when ``ratings`` is empty or ``None``, returns 0.
    """
    if not ratings:
        return 0
    count = 0
    for bus, rating in ratings.items():
        pen = faults_pen.get(bus, 0.0)
        base = faults_base.get(bus, 0.0)
        exceeds = pen > rating
        margin_eroded = (
            margin_pct is not None
            and base > 0
            and pen > base * (1 + margin_pct / 100)
            and pen > rating * (1 - margin_pct / 100)
        )
        if exceeds or margin_eroded:
            count += 1
    return count


def protection_report(
    master_file: Path,
    penetrations_pct: list[float],
    screen: Screen | None = None,
) -> list[dict[str, Any]]:
    """Build per-bus protection-impact rows at baseline vs max-penetration PV.

    Runs an in-place fault study at ``min(penetrations_pct)`` (the baseline,
    least PV) and at ``max(penetrations_pct)`` (the most PV-scaled state), and
    returns one row per bus that appears in the max-penetration fault study:
    ``Bus``, ``Baseline Isc (kA)``, ``Max-penetration Isc (kA)``,
    ``Delta (kA)``, ``Rating (kA)`` (empty string when unrated), and
    ``Flagged`` (bool), using the same binding rule as
    :func:`dss_grid.protection.check_protection_impact`. Returns ``[]`` when
    ``penetrations_pct`` is empty.
    """
    from dss_grid.engine import DssSession
    from dss_grid.solver import _command, fault_study_in_place

    if not penetrations_pct:
        return []
    if screen is None:
        screen = Screen.defaults()
    ratings = dict(screen.interrupting_ratings)
    master_file = Path(master_file)

    with DssSession() as session:
        dss = session.raw()

        def _solve_at(pct: float) -> dict[str, float]:
            factor = pct / 100.0
            _command(dss, "Clear")
            _command(dss, f'Redirect "{master_file}"')
            if _existing_pv_names(dss):
                _scale_existing_pv(dss, factor)
            else:
                _synthesize_pv(dss, factor)
            _command(dss, "Solve")
            return fault_study_in_place(dss)

        faults_base = _solve_at(min(penetrations_pct))
        faults_max = _solve_at(max(penetrations_pct))

    rows: list[dict[str, Any]] = []
    for bus in sorted(faults_max):
        isc_max = faults_max[bus]
        isc_base = faults_base.get(bus, 0.0)
        rating = ratings.get(bus)
        if rating is None:
            flagged = False
        else:
            exceeds = isc_max > rating
            margin_eroded = (
                screen.protection_margin_pct is not None
                and isc_base > 0
                and isc_max > isc_base * (1 + screen.protection_margin_pct / 100)
                and isc_max > rating * (1 - screen.protection_margin_pct / 100)
            )
            flagged = exceeds or margin_eroded
        rows.append(
            {
                "Bus": bus,
                "Baseline Isc (kA)": isc_base,
                "Max-penetration Isc (kA)": isc_max,
                "Delta (kA)": isc_max - isc_base,
                "Rating (kA)": rating if rating is not None else "",
                "Flagged": flagged,
            }
        )
    return rows
