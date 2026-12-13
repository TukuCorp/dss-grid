"""Shared golden-comparison helper implementing the plan's S1 field-kind split.

OpenDSS is a native solver whose continuous outputs are not bit-reproducible
across platforms or BLAS builds; its discrete outputs are. Every golden
comparison in this repository therefore partitions the compared record's keys
into a discrete set (compared with ``==``) and a continuous set (compared with
``pytest.approx(..., rel=1e-9, abs=1e-9)``). The relative tolerance is ~20x
the largest relative drift ever observed in CI on O(1)-magnitude values; the
absolute floor exists because the solver's float noise is *absolute* (~1e-10
kW on ``losses_kw``), and on a near-zero continuous value — losses at
PV ≈ load, measured 0.0205 kW with 3.6e-11 kW drift on Linux CI — a pure
relative rule amplifies that noise past any fixed rel (there 1.74e-9). Both
tolerances are ~7+ orders of magnitude below any physically meaningful
change. A key in neither set is an error, not a pass: a new ``HCSample``
field must be classified here rather than silently escaping the comparison.

Introduced in PHASE-01 of the 2026-08-16 shipping-integrity plan
(``tests/test_engine_session.py`` uses it); PHASE-05 and any future golden
test must reuse it instead of re-deriving the rule.
"""

from __future__ import annotations

from typing import Any

import pytest

REL = 1e-9

# Absolute tolerance floor for continuous fields (in each field's own units).
# The observed cross-platform float noise on losses_kw is absolute (~1e-10 kW);
# on the golden sweep's smallest value (0.0205 kW) that is a 1.74e-9 relative
# difference — outside any fixed rel. 1e-9 kW is ~28x the observed absolute
# drift and physically meaningless (a microwatt).
ABS = 1e-9

_DISCRETE_HCSAMPLE_FIELDS: frozenset[str] = frozenset(
    {
        "penetration_pct",
        "scenario",
        "n_overvoltages",
        "n_undervoltages",
        "n_xfmr_overloads",
        "n_line_overloads",
        "reverse_flow",
        "converged",
        "n_protection_violations",
        "n_flicker_violations",
        "n_losses_violations",
    }
)

_CONTINUOUS_HCSAMPLE_FIELDS: frozenset[str] = frozenset(
    {
        "min_pu_voltage",
        "max_pu_voltage",
        "losses_kw",
        "pv_kw",
    }
)

_DISCRETE_TIMESERIES_FIELDS: frozenset[str] = frozenset(
    {
        "step",
        "converged",
        "n_overvoltages",
        "n_undervoltages",
        "n_xfmr_overloads",
        "n_line_overloads",
        "reverse_flow",
    }
)

_CONTINUOUS_TIMESERIES_FIELDS: frozenset[str] = frozenset(
    {
        "hour",
        "min_pu_voltage",
        "max_pu_voltage",
        "total_power_kw",
        "losses_kw",
        "pct_losses",
    }
)

_KNOWN_FIELDS = _DISCRETE_HCSAMPLE_FIELDS | _CONTINUOUS_HCSAMPLE_FIELDS


def _assert_keys_classified(sample: dict[str, Any], *, side: str, index: int) -> None:
    unclassified = sorted(set(sample) - _KNOWN_FIELDS)
    assert not unclassified, (
        f"{side}[{index}] has field(s) classified as neither discrete nor continuous "
        f"({unclassified}); classify them in tests/_golden.py before comparing — "
        "a new HCSample field must not silently escape the golden comparison"
    )


def assert_hcsamples_match(
    actual: list[dict[str, Any]],
    expected: list[dict[str, Any]],
    *,
    rel: float = REL,
    abs_tol: float = ABS,
) -> None:
    """Compare two ``HCSample``-as-dict lists with the S1 field-kind split.

    Discrete fields (counts, flags, strings, and the caller-supplied sweep
    ladder value ``penetration_pct``) compare exactly; continuous solver
    outputs compare with ``pytest.approx(expected, rel=rel, abs=abs_tol)``
    (the absolute floor keeps near-zero continuous values from amplifying
    float noise past the relative tolerance). Raises
    ``AssertionError`` with a per-field diff on any disagreement, on a list
    length mismatch (naming both lengths), or on any key present in neither
    field set. Returns ``None`` on success.
    """
    assert len(actual) == len(expected), (
        f"sample count mismatch: actual has {len(actual)} sample(s), "
        f"expected has {len(expected)}"
    )
    for index, (a, e) in enumerate(zip(actual, expected, strict=True)):
        _assert_keys_classified(a, side="actual", index=index)
        _assert_keys_classified(e, side="expected", index=index)
        assert set(a) == set(e), (
            f"sample[{index}] key sets differ: "
            f"only in actual {sorted(set(a) - set(e))}, "
            f"only in expected {sorted(set(e) - set(a))}"
        )
        for key in sorted(a):
            if key in _DISCRETE_HCSAMPLE_FIELDS:
                assert a[key] == e[key], (
                    f"sample[{index}].{key}: discrete field differs "
                    f"(actual {a[key]!r} != expected {e[key]!r}); "
                    "discrete fields never get a tolerance"
                )
            else:
                assert a[key] == pytest.approx(e[key], rel=rel, abs=abs_tol), (
                    f"sample[{index}].{key}: continuous field outside "
                    f"rel={rel}/abs={abs_tol} "
                    f"(actual {a[key]!r} vs expected {e[key]!r})"
                )


def _compare_lists(
    actual: list[dict[str, Any]],
    expected: list[dict[str, Any]],
    *,
    kind: str,
    discrete: frozenset[str],
    continuous: frozenset[str],
    rel: float,
    abs_tol: float,
) -> None:
    """General S1 field-kind-split comparison shared by every golden helper.

    ``kind`` names the record type in error messages; ``discrete``/``continuous``
    are the field sets for that record. A key in neither set is an error.
    """
    assert len(actual) == len(expected), (
        f"{kind} count mismatch: actual has {len(actual)}, expected has {len(expected)}"
    )
    known = discrete | continuous
    for index, (a, e) in enumerate(zip(actual, expected, strict=True)):
        unclassified = sorted((set(a) - known) | (set(e) - known))
        assert not unclassified, (
            f"{kind}[{index}] has field(s) classified as neither discrete nor "
            f"continuous ({unclassified}); classify them in tests/_golden.py"
        )
        assert set(a) == set(e), (
            f"{kind}[{index}] key sets differ: "
            f"only in actual {sorted(set(a) - set(e))}, "
            f"only in expected {sorted(set(e) - set(a))}"
        )
        for key in sorted(a):
            if key in discrete:
                assert a[key] == e[key], (
                    f"{kind}[{index}].{key}: discrete field differs "
                    f"(actual {a[key]!r} != expected {e[key]!r})"
                )
            else:
                assert a[key] == pytest.approx(e[key], rel=rel, abs=abs_tol), (
                    f"{kind}[{index}].{key}: continuous field outside "
                    f"rel={rel}/abs={abs_tol} "
                    f"(actual {a[key]!r} vs expected {e[key]!r})"
                )


def assert_timeseries_match(
    actual: list[dict[str, Any]],
    expected: list[dict[str, Any]],
    *,
    rel: float = REL,
    abs_tol: float = ABS,
) -> None:
    """Compare two ``TimeseriesResult``-as-dict lists with the S1 field-kind split.

    Discrete (counts/flags/step) fields compare exactly; continuous solver
    outputs (voltages, powers, losses) compare with ``pytest.approx``.
    """
    _compare_lists(
        actual,
        expected,
        kind="timeseries",
        discrete=_DISCRETE_TIMESERIES_FIELDS,
        continuous=_CONTINUOUS_TIMESERIES_FIELDS,
        rel=rel,
        abs_tol=abs_tol,
    )
