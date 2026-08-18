# Final Report — Shipping Integrity, Feature Falsifiability, Engine-Port Completion

**Plan:** `plans/2026-08-16-shipping-integrity-and-falsifiability-plan.md`
**Date:** 2026-08-18
**Status:** COMPLETE — all five phases shipped (v1.21.1 → v1.25.0)

## Summary

The 2026-08-16 plan repaired a repository whose published artifacts did not match its
documentation: CI had been red for 22 days, no GitHub Release had ever been produced, four
"shipped" versions were never tagged, and `pip install 'dss-grid[mcp]'` installed a broken
server. It fixed the shipping pipeline first (Phases 1–2), then closed the correctness gaps the
pipeline was hiding (Phases 3–5).

| Phase | Version | Outcome |
|---|---|---|
| PHASE-01 | v1.21.1 | `mcp` bounded `<2`; S1 field-kind golden comparison (`tests/_golden.py`); platform-independent smart-inverter assertion; CI green. |
| PHASE-02 | v1.22.0 | First-ever GitHub Releases (`v1.21.1`, `v1.22.0`, sdist+wheel); `workflow_dispatch`; `version-tag` CI gate + `scripts/check_version_tag.py`; Dependabot `pip`→`uv`; `requires-python >=3.11,<3.13`. |
| PHASE-03 | v1.23.0 | Three new fixtures (`regulated/`, `branched/`, `reactive/`) make delta features falsifiable; `controls_comparison` short-circuits the second sweep on device-free feeders (36→72 `Solve`s measured on `mini`); feature-efficacy matrix. One ASM-004 measured gap (reactive volt-var) marked `xfail(strict=True)`. |
| PHASE-04 | v1.24.0 | `criteria.py` is the single registry (`QSTS_CRITERIA`, `STOCHASTIC_CRITERIA`, `validate_subset`); QSTS records `criteria_evaluated`; 22 CLI smoke tests (cli.py 40%→91%); coverage gate 80→86 (TOTAL 88%). |
| PHASE-05 | v1.25.0 | `DssSession` is the only door into the engine — all 18 `_load_dss()` call sites ported; enforced by `tests/test_engine_ownership.py`; verified by six pre-port goldens; locational `SolveCache` (32→1 `Solve`s on `branched/end_b`). |

## Verification

- **Full suite:** 434 passed, 2 xfailed (both the ASM-004 reactive volt-var cases), 0 failures.
- **Coverage:** 89.2% TOTAL (gate 86).
- **Lint/type:** `ruff check src tests` clean; `mypy` clean (31 source files).
- **Golden integrity:** no pre-existing golden fixture moved; six new pre-port goldens prove the
  PHASE-05 engine port changed no analysis value.

## Measured numbers (recorded per the plan)

- `controls_comparison` short-circuit on `mini`: **36 vs 72** `Solve` commands.
- `regulated/` controls delta: `hc_with_controls_sg` 100.0 vs `hc_without_controls_sg` 50.0 → **+50 pp**.
- `branched/` locational spread: `end_a` ≈ 3032 kVA vs `end_b` ≈ 1000 kVA (non-uniform, `end_b < end_a`).
- Locational `SolveCache` on `branched/end_b`: **32 → 1** `Solve` commands on a second run.

## Known gaps (ASM-004, deliberate and documented)

The `reactive/` fixture's volt-var smart-inverter uplift is marked `xfail(strict=True)`: the OpenDSS
`InvControl` fails to converge ("Max Control Iterations Exceeded") once it absorbs reactive power
on the X-dominated line, and no tuning produced a stable nonzero uplift. The `weak/` feeder remains
the documented R·P-driven counter-example. See `tests/fixtures/README.md`.
