"""ICA-SG/ICA-OF aggregation wrappers over sweep samples.

Thin wrappers around the single S1 definitions in :mod:`dss_grid.criteria`.

Pure move from ``hosting_capacity.py`` (v3.4.0) — no behaviour change."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dss_grid import criteria

if TYPE_CHECKING:
    from .sweep import HCSample

__all__ = [
    "_of_entries",
    "_percentiles_10_50_90",
    "_sg_entries",
    "binding_criterion",
    "binding_criterion_of",
    "binding_criterion_sg",
    "binding_scenario",
    "hosting_capacity",
    "hosting_capacity_kw",
    "hosting_capacity_of",
    "hosting_capacity_of_by_scenario",
    "hosting_capacity_sg",
    "hosting_capacity_sg_by_scenario",
]


def _sg_entries(samples: list[HCSample]) -> list[tuple[str, float, bool, int]]:
    """Build the S1 entry list ``(scenario, pct, converged, v_sg)`` for ICA-SG."""
    return [
        (s.scenario, s.penetration_pct, s.converged, criteria.sg_violation_count(s))
        for s in samples
    ]


def _of_entries(samples: list[HCSample]) -> list[tuple[str, float, bool, int]]:
    """Build the S1 entry list ``(scenario, pct, converged, v_of)`` for ICA-OF."""
    return [
        (s.scenario, s.penetration_pct, s.converged, criteria.of_violation_count(s))
        for s in samples
    ]


def hosting_capacity(samples: list[HCSample]) -> float:
    """Return the conservative overall ICA-SG hosting capacity (percent).

    Per scenario, the largest evaluated penetration such that that level and
    every lower evaluated level is converged and violation-free; overall,
    the minimum across scenarios (the binding scenario decides). Returns
    ``0.0`` when no level is clean. See :func:`criteria.hosting_capacity_overall`.
    """
    return criteria.hosting_capacity_overall(_sg_entries(samples))


def hosting_capacity_sg(samples: list[HCSample]) -> float:
    """ICA-SG: HC ignoring reverse-flow violations (every other criterion counts).

    Every criterion in :func:`dss_grid.criteria.sg_criteria` binds this
    envelope, including losses — see :mod:`dss_grid.criteria` for the single
    definition every other consumer shares. Aggregated conservatively:
    minimum across scenarios of each scenario's monotone clean-prefix walk.
    """
    return criteria.hosting_capacity_overall(_sg_entries(samples))


def hosting_capacity_of(samples: list[HCSample]) -> float:
    """ICA-OF: HC including reverse-flow as a binding criterion."""
    return criteria.hosting_capacity_overall(_of_entries(samples))


def hosting_capacity_sg_by_scenario(samples: list[HCSample]) -> dict[str, float]:
    """Per-scenario ICA-SG hosting capacity in percent."""
    return criteria.hosting_capacity_by_scenario(_sg_entries(samples))


def hosting_capacity_of_by_scenario(samples: list[HCSample]) -> dict[str, float]:
    """Per-scenario ICA-OF hosting capacity in percent."""
    return criteria.hosting_capacity_by_scenario(_of_entries(samples))


def hosting_capacity_kw(samples: list[HCSample]) -> float:
    """PV nameplate in kW placed at the overall ICA-SG level in the binding scenario."""
    if not samples:
        return 0.0
    hc_pct = hosting_capacity_sg(samples)
    binding = binding_scenario(samples)
    candidates = [s.pv_kw for s in samples if s.scenario == binding and s.penetration_pct == hc_pct]
    return max(candidates) if candidates else 0.0


def binding_scenario(samples: list[HCSample]) -> str:
    """Scenario whose per-scenario ICA-SG equals the overall value; ties broken by sorted name."""
    if not samples:
        return "n/a"
    per = hosting_capacity_sg_by_scenario(samples)
    if not per:
        return "n/a"
    overall = min(per.values())
    tied = [k for k, v in per.items() if v == overall]
    return sorted(tied)[0]


def _percentiles_10_50_90(values: list[float]) -> tuple[float, float, float]:

    import statistics

    if len(values) < 2:
        v = values[0] if values else 0.0
        return v, v, v
    cuts = statistics.quantiles(values, n=10, method="inclusive")
    return cuts[0], cuts[4], cuts[8]


def binding_criterion_sg(samples: list[HCSample]) -> str:
    """Return the criterion that first binds the ICA-SG envelope.

    Restricted to the seven ``in_sg_envelope=True`` criteria — a sample list
    whose only violation is reverse flow therefore reports ``"none"`` here.
    When no converged sample violates any criterion but at least one sample
    failed to converge, returns ``"no_convergence"``.
    """
    keys = tuple(c.key for c in criteria.sg_criteria())
    entries = [
        (s.penetration_pct, {c.key: criteria.count_from(s, c) for c in criteria.CRITERIA})
        for s in samples
        if s.converged
    ]
    result = criteria.binding_criterion_from_counts(entries, keys=keys)
    if result == "none" and any(not s.converged for s in samples):
        return "no_convergence"
    return result


def binding_criterion_of(samples: list[HCSample]) -> str:
    """Return the criterion that first binds the ICA-OF envelope (all eight).

    When no converged sample violates any criterion but at least one sample
    failed to converge, returns ``"no_convergence"``.
    """
    entries = [
        (s.penetration_pct, {c.key: criteria.count_from(s, c) for c in criteria.CRITERIA})
        for s in samples
        if s.converged
    ]
    result = criteria.binding_criterion_from_counts(
        entries, keys=tuple(c.key for c in criteria.CRITERIA)
    )
    if result == "none" and any(not s.converged for s in samples):
        return "no_convergence"
    return result


def binding_criterion(samples: list[HCSample]) -> str:
    """Return the name of the criterion that first binds the HC across scenarios.

    Alias for :func:`binding_criterion_of` — the full eight-criterion
    (ICA-OF) envelope. Use :func:`binding_criterion_sg` when the ICA-SG
    envelope is what is being reported. Evaluates each criterion
    independently (via :mod:`dss_grid.criteria`) and returns the one that
    first produces a violation as penetration increases, across all
    scenarios. Ties at the same minimum penetration are broken by
    declaration order in :data:`dss_grid.criteria.CRITERIA`. If no violations
    occur across all penetrations, returns 'none'.
    """
    return binding_criterion_of(samples)
