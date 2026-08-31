"""The single declarative registry of hosting-capacity binding criteria.

Before this module existed, "what counts as a violation" was re-implemented
independently in ``HCSample.total_violations``, ``hosting_capacity_sg``,
``binding_criterion`` (``hosting_capacity.py``),
``runs_registry._hc_from_result_samples``, and
``reporting/study.py::_binding_from_rows`` plus its hardcoded
``criteria_results`` list — and the copies disagreed (most notably: the
losses criterion, added in v1.10.0, reached the CSV writer and
``HCSample.total_violations`` but not ``hosting_capacity_sg`` or
``binding_criterion``, so it never actually bound the headline ICA-SG
number). Every consumer of "the criteria" now derives from :data:`CRITERIA`.

This module MUST NOT import ``opendssdirect``, ``pandas``, or any module
that does — it stays importable without the OpenDSS engine, matching the
guarantee :mod:`dss_grid.solve_cache` makes for the same reason (the run
registry, which never touches OpenDSS, imports this module directly).

Note on vocabulary: the *locational* hosting-capacity path
(``exact_hosting_capacity`` / ``_evaluate_bus_pv_detail`` /
``locational_hosting_capacity``) returns criterion names from a related but
distinct vocabulary that additionally includes ``"no_convergence"`` and
(from the 2026-07-25 plan's PHASE-05) ``"baseline_infeasible"`` — those are
per-bus PV-siting outcomes, not sweep-level binding criteria, and are
deliberately not entries in :data:`CRITERIA`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Criterion:
    key: str
    sample_field: str
    csv_column: str
    label: str
    description: str
    citation: str
    is_boolean: bool = False
    in_sg_envelope: bool = True


CRITERIA: tuple[Criterion, ...] = (
    Criterion(
        key="overvoltage",
        sample_field="n_overvoltages",
        csv_column="Overvoltages",
        label="Overvoltage",
        description="Buses exceeding upper voltage limit.",
        citation="IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A",
    ),
    Criterion(
        key="undervoltage",
        sample_field="n_undervoltages",
        csv_column="Undervoltages",
        label="Undervoltage",
        description="Buses below lower voltage limit.",
        citation="IEEE 1547-2018 §6.4.1.1; CA Rule 21 Screen A",
    ),
    Criterion(
        key="xfmr_overload",
        sample_field="n_xfmr_overloads",
        csv_column="Transformer overloads",
        label="Transformer Overload",
        description="Transformers exceeding loading limit.",
        citation="EPRI DRIVE; CA Rule 21 Screen B",
    ),
    Criterion(
        key="line_overload",
        sample_field="n_line_overloads",
        csv_column="Line overloads",
        label="Line Overload",
        description="Lines exceeding loading limit.",
        citation="EPRI DRIVE; CA Rule 21 Screen B",
    ),
    Criterion(
        key="reverse_flow",
        sample_field="reverse_flow",
        csv_column="Reverse flow",
        label="Reverse Power Flow (ICA-OF)",
        description="Net export at feeder head.",
        citation="CA ICA OF screen; NREL §1.5 back-feed constraint",
        is_boolean=True,
        in_sg_envelope=False,
    ),
    Criterion(
        key="protection",
        sample_field="n_protection_violations",
        csv_column="Protection violations",
        label="Protection / Fault Current",
        description="Buses whose fault current exceeds their interrupting rating.",
        citation="IEEE 1547-2018 §6.4.2; EPRI DRIVE protection screen",
    ),
    Criterion(
        key="flicker",
        sample_field="n_flicker_violations",
        csv_column="Flicker violations",
        label="Voltage Fluctuation (Flicker)",
        description="DER switching voltage step exceeds threshold.",
        citation="IEEE 1547-2018 §6.4.1.2; IEC 61000-3-7",
    ),
    Criterion(
        key="losses",
        sample_field="n_losses_violations",
        csv_column="Losses violations",
        label="Network Losses",
        description=(
            "Network losses exceed the scenario baseline by more than the configured percentage."
        ),
        citation="EPRI DRIVE; NREL §1.1.1",
    ),
)

_BY_KEY: dict[str, Criterion] = {c.key: c for c in CRITERIA}


def validate_subset(keys: Sequence[str]) -> tuple[str, ...]:
    """Return ``tuple(keys)`` when every entry is a key in :data:`CRITERIA`.

    Raises ``KeyError`` naming the first unknown key otherwise. Called at
    import time on :data:`STOCHASTIC_CRITERIA` and :data:`QSTS_CRITERIA` so a
    typo cannot ship.
    """
    for key in keys:
        if key not in _BY_KEY:
            raise KeyError(f"unknown criterion key {key!r} (not in CRITERIA)")
    return tuple(keys)


# The exact criteria the Monte-Carlo PV-siting path evaluates per trial. The
# stochastic path must share the single criteria registry (this module); it
# deliberately does NOT evaluate protection, flicker, or losses: protection
# needs an extra fault study, flicker needs a DER-off re-solve, and losses
# needs a per-scenario zero-PV baseline — each multiplies per-trial solve cost
# that a Monte-Carlo draw cannot afford. Recorded in ``stochastic.json`` so a
# reader can see which criteria the P50 is measured against.
STOCHASTIC_CRITERIA: tuple[str, ...] = validate_subset(
    ("overvoltage", "undervoltage", "xfmr_overload", "line_overload", "reverse_flow")
)

# The exact criteria the quasi-static time-series (QSTS) path evaluates per
# step. The QSTS path excludes protection (needs a fault study per step),
# flicker (needs a DER-off re-solve per step), and losses (needs a per-step
# zero-PV baseline) — each would multiply the per-step solve cost.
QSTS_CRITERIA: tuple[str, ...] = validate_subset(
    ("overvoltage", "undervoltage", "xfmr_overload", "line_overload", "reverse_flow")
)

# The exact criteria the per-bus locational hosting-capacity path evaluates
# (``exact_hosting_capacity`` / ``_evaluate_bus_pv_detail`` /
# ``locational_hosting_capacity``). Protection and losses are excluded because
# each needs a per-bus baseline the bisection cannot afford: protection needs a
# fault study per candidate evaluation, losses a zero-PV baseline re-solve per
# bus — each would multiply the ~20-evaluation search cost. Recorded in a run's
# provenance ``config.criteria_evaluated`` so readers see what the per-bus
# number is measured against.
LOCATIONAL_CRITERIA: tuple[str, ...] = validate_subset(
    (
        "overvoltage",
        "undervoltage",
        "xfmr_overload",
        "line_overload",
        "reverse_flow",
        "flicker",
    )
)

DEFAULT_SCENARIOS: tuple[dict[str, float | str], ...] = (
    {"name": "peak", "load_mult": 1.0},
    {"name": "min_load", "load_mult": 0.3},
)
DEFAULT_PENETRATIONS_PCT: tuple[float, ...] = (0.0, 25.0, 50.0, 100.0, 150.0, 200.0)


def default_scenarios() -> list[dict[str, Any]]:
    """Return a fresh mutable copy of :data:`DEFAULT_SCENARIOS`."""
    return [dict(sc) for sc in DEFAULT_SCENARIOS]


def default_penetrations_pct() -> list[float]:
    """Return a fresh mutable copy of :data:`DEFAULT_PENETRATIONS_PCT`."""
    return list(DEFAULT_PENETRATIONS_PCT)




def criterion_by_key(key: str) -> Criterion:
    """Return the criterion matching ``key``; raises ``KeyError`` if unknown."""
    return _BY_KEY[key]


def sg_criteria() -> tuple[Criterion, ...]:
    """Return the criteria that count toward the ICA-SG envelope."""
    return tuple(c for c in CRITERIA if c.in_sg_envelope)


def _is_nan(value: Any) -> bool:
    return isinstance(value, float) and value != value


def count_from(source: Any, criterion: Criterion) -> int:
    """Return ``criterion``'s violation count from ``source``.

    ``source`` may be an ``HCSample`` (or anything exposing
    ``criterion.sample_field`` as an attribute), a ``hosting_capacity.csv``
    row mapping (keyed by ``criterion.csv_column``), or a
    ``hosting_capacity.json`` sample mapping (keyed by
    ``criterion.sample_field``, as produced by ``dataclasses.asdict``).
    Returns ``0`` when the value is absent, ``None``, or NaN.
    """
    value: Any = None
    if hasattr(source, criterion.sample_field):
        value = getattr(source, criterion.sample_field)
    elif isinstance(source, Mapping) and criterion.csv_column in source:
        value = source[criterion.csv_column]
    elif isinstance(source, Mapping) and criterion.sample_field in source:
        value = source[criterion.sample_field]

    if value is None or _is_nan(value):
        return 0
    if criterion.is_boolean:
        return 1 if bool(value) else 0
    return int(value)


def total_sg_violations(source: Any) -> int:
    """Return the sum of :func:`count_from` over :func:`sg_criteria`."""
    return sum(count_from(source, c) for c in sg_criteria())


def sg_violation_count(source: Any) -> int:
    """Return the summed ICA-SG violation count for one sample/row/mapping.

    The sum of :func:`count_from` over :func:`sg_criteria` — the seven
    criteria with ``in_sg_envelope=True``. ``reverse_flow`` is excluded.
    """
    return sum(count_from(source, c) for c in sg_criteria())


def of_violation_count(source: Any) -> int:
    """Return the summed ICA-OF violation count for one sample/row/mapping.

    ``sg_violation_count`` plus 1 when the ``reverse_flow`` criterion counts
    nonzero. Note ``total_violations`` on ``HCSample`` already excludes
    reverse flow — do not assume it covers the OF envelope.
    """
    return sg_violation_count(source) + count_from(source, criterion_by_key("reverse_flow"))


def binding_criterion_from_counts(
    entries: Sequence[tuple[float, Mapping[str, int]]],
    keys: Sequence[str] | None = None,
) -> str:
    """Return the key of the criterion that first binds as penetration rises.

    ``entries`` is a sequence of ``(penetration_pct, counts)`` pairs, where
    ``counts`` maps a criterion key to its violation count at that
    penetration level (already restricted to converged samples by the
    caller). Ties at the same minimum penetration are broken by declaration
    order in :data:`CRITERIA`. Returns ``"none"`` when no criterion ever
    violates.

    When ``keys`` is supplied, only criteria whose key appears in it are
    considered (still in :data:`CRITERIA` declaration order) — this is how
    the ICA-SG envelope restricts the binding-criterion search to its own
    seven criteria.
    """
    allowed = set(keys) if keys is not None else None
    first_violation_pct: dict[str, float] = {}
    for pct, counts in entries:
        for criterion in CRITERIA:
            if allowed is not None and criterion.key not in allowed:
                continue
            count = counts.get(criterion.key, 0)
            if count and count > 0:
                existing = first_violation_pct.get(criterion.key)
                if existing is None or pct < existing:
                    first_violation_pct[criterion.key] = pct

    if not first_violation_pct:
        return "none"

    for criterion in CRITERIA:
        if criterion.key not in first_violation_pct:
            continue
        min_pct = min(first_violation_pct.values())
        if first_violation_pct[criterion.key] == min_pct:
            return criterion.key
    # Unreachable: every key in first_violation_pct is a CRITERIA key, so the
    # loop above always returns.
    return "none"


def hosting_capacity_by_scenario(
    entries: Sequence[tuple[str, float, bool, int]],
) -> dict[str, float]:
    """Aggregate sweep entries into a per-scenario hosting capacity.

    ``entries`` is a sequence of ``(scenario, penetration_pct, converged,
    violation_count)`` tuples spanning every scenario and level evaluated.
    For each scenario, the hosting capacity is the largest evaluated
    penetration such that that level *and every lower evaluated level* is
    converged and violation-free — an ascending walk with an early stop, so
    a clean level above a violating level is never promoted (the result is
    monotone from the lowest evaluated level). Levels are never extrapolated
    below the ladder: if a ladder starts at 25.0 and 25.0 is clean, the
    scenario's HC is at least 25.0. A scenario whose lowest evaluated level
    already fails yields 0.0. Duplicate ``(scenario, penetration_pct)``
    entries are conjunctive — a level is clean only if *every* entry for it
    is converged and violation-free. Returns ``{}`` for empty input.
    """
    levels: dict[str, dict[float, bool]] = {}
    for scenario, pct, converged, violations in entries:
        clean = bool(converged) and violations <= 0
        per_level = levels.setdefault(scenario, {})
        per_level[pct] = per_level.get(pct, True) and clean

    result: dict[str, float] = {}
    for scenario, per_level in levels.items():
        hc = 0.0
        for pct in sorted(per_level):
            if not per_level[pct]:
                break
            hc = pct
        result[scenario] = hc
    return result


def hosting_capacity_overall(
    entries: Sequence[tuple[str, float, bool, int]],
) -> float:
    """The conservative overall hosting capacity: minimum across scenarios.

    Implements the definition every cited standard uses (CA Rule 21 ICA,
    EPRI DRIVE): the binding scenario decides. Returns ``0.0`` for empty
    input. See :func:`hosting_capacity_by_scenario` for the per-scenario
    rule.
    """
    per_scenario = hosting_capacity_by_scenario(entries)
    if not per_scenario:
        return 0.0
    return min(per_scenario.values())
