# Fixture inventory

Every fixture is a synthetic `.dss` file authored in this repo (CON-003). Each
one exists so a specific hosting-capacity binding criterion is *demonstrably
reachable* by `dss_grid.hosting_capacity.sweep`, enforced by the parameterized
matrix test in `tests/test_criteria_binding_matrix.py`. Tuning levers, in order
of preference: line `length` (km) â†’ source `MVAsc3` â†’ `normamps` â†’ load `kw`.

| Fixture | Criteria it exists to bind | Tuning lever / notes |
|---|---|---|
| `mini/Master.dss` | `xfmr_overload`, `reverse_flow` | The original bundled feeder; the 2.5 MVA transformer is the first thermal element to overload as the load-bus PV (synthesized by `_synthesize_pv`) back-feeds through it. Golden literals are pinned by `tests/test_golden_mini_feeder.py` â€” do not edit without re-baselining that test. |
| `weak/Master.dss` | `overvoltage`, `undervoltage`, `flicker`, `protection` | A long, resistive 22 kV line (`R1=1.1 Î©/km Ã— 15 km`, 150 MVA source) with existing MV-side PV (`pv_mid`) that the sweep *scales* (synthesis is skipped when existing PV is present). Rising PV pushes `mid` above 1.05 p.u. at ~400% (overvoltage); the PV step exceeds the 3% flicker threshold at ~100%; the `high_load` scenario (`load_mult=2.5`) sags the LV bus below 0.95 p.u. (undervoltage). |
| `constrained/Master.dss` | `line_overload` | Same topology as `weak` but the 22 kV line (`normamps=60`) is the deliberately weak thermal element â€” sized below the transformer's high-side ampacity so `line_overload` binds at ~400% before `xfmr_overload` ever does. |
| `lossy/Master.dss` | `losses` | Same topology as `weak` with `R1=2.5 Î©/km Ã— 15 km`, so network losses under heavy export (`IÂ²R`) exceed the zero-PV baseline by >10% at `losses_max_increase_pct=10.0`. |

## Sidecar: `weak/interrupting_ratings.yaml`

The protection criterion is opt-in via interrupting ratings (bus â†’ kA). This
sidecar activates it. Per the plan's TASK-02-06, ratings were derived from a
zero-PV fault study (`solver.fault_study`), `rating = round(baseline_Isc * 1.01, 3)`
so a PV-driven fault-current *rise* would cross them.

**Measured finding (PHASE-02):** the `mid` baseline Isc is ~0.587 kA and its
rating is 0.593 kA, but PV scaling does **not** move fault current on this
fixture â€” OpenDSS's `PVSystem` constant-power model (`Model=1`) contributes no
fault current in a snapshot fault study, and the fault currents at every bus
slightly *drop* as penetration rises. The protection matrix entry therefore
uses the unit-level guard (direct `HCSample` construction) documented in
`test_criteria_binding_matrix.py`, per the plan's RISK-001 fallback. The
sidecar's `lv: 20.0` entry (baseline ~22.7 kA) keeps the end-to-end sidecar
path exercised by `test_protection_sidecar_is_read_from_disk`.

## Measured finding: smart-inverter (volt-var) comparison

The plan's `test_smart_inverter_uplift_is_nonzero_on_weak_feeder` intends the
ICA-SG delta to be positive on `weak`. It is not measurable there: the weak
feeder's overvoltage rise is driven by **real** power (`RÂ·P`, 16.5 Î© series
resistance), and an OpenDSS `InvControl` in `VOLTVAR` mode can absorb only
**reactive** power â€” so it cannot arrest that rise, and the sweep's control
loop raises `Max Control Iterations Exceeded` at the penetration where
overvoltage binds (â‰¥150% peak, and at min-load even earlier because the base
operating point approaches the 1.02 p.u. deadband). `delta_sg` is therefore
0.0/unmeasurable and the test pins the documented non-convergence instead of a
fabricated uplift (see the test's docstring). Overvoltage and flicker are still
covered by the matrix test's plain-sweep entries.

## PHASE-03 fixtures: feature-efficacy (2026-08-16 plan)

These fixtures exist so each *delta-producing* feature is falsifiable — a
fixture on which that feature provably moves — enforced by
`tests/test_feature_efficacy_matrix.py`. Each section records the measured
numbers.

### `regulated/Master.dss` — controls comparison (`dss-grid controls`)

The only fixture with voltage-control devices: a switched capacitor bank at
`mid` (`CapControl`, voltage mode) plus a step regulator (`RegControl`). The
bank is ON at base load and switches OFF as PV export raises the voltage past
its OFFsetting; a wide ON/OFFsetting deadband stops the control from hunting.
With `ControlMode=OFF` the bank stays ON, so its Q injection pushes `mid` over
1.05 p.u. at a lower penetration; with controls active the bank gets out of the
way. The bank also raises the base voltage enough that overvoltage binds
*before* flicker. The regulator sits at a high, wide-band setpoint so it stays
near neutral and does not fight the cap (it exists so `regulator_present` is
true, matching a real LTC + cap-bank feeder).

Measured (`controls_comparison`, peak + min-load scenarios, ladder 0-200%):
- `hc_with_controls_sg` = 100.0, `hc_without_controls_sg` = 50.0
- `delta_sg` = +50.0, `delta_of` = 0.0
- `regulator_present` = True, `capacitor_present` = True

### `branched/Master.dss` — locational (per-bus) hosting capacity

Two laterals of unequal length off `mid` (`lat_a` 2 km, `lat_b` 12 km), so the
far lateral's bus has strictly lower hosting capacity than the near one.

Measured (`locational_hosting_capacity`): `end_a` ˜ 3032 kVA (near lateral)
vs `end_b` ˜ 1000 kVA (far lateral), `lv_a`/`lv_b` ˜ 499/490 kVA, `mid` ˜
6085 kVA, `src` = 10000 kVA (search ceiling). Per-bus HC is non-uniform and
`end_b < end_a` as asserted.

### `reactive/Master.dss` — smart-inverter (volt-var) uplift — ASM-004 gap

X/R-dominated (`R1=0.15, X1=1.20`, X/R=8) counterpart to `weak`, where a
Q-only volt-var control *could* in principle arrest the voltage rise.

**Measured finding (2026-08-18):** after exhaustively tuning source stiffness
(25-150 MVA), line `R1`/`X1` (0.15-1.0 / 1.2-3.0), PV size (1000-3000 kVA),
source `pu` (1.0-1.05), volt-var `Qmax` (0.25-0.44) and ramp start
(1.02-1.10), with and without a raising capacitor, and load `pf` 0.95/1.0 —
the OpenDSS `InvControl` either fails to converge ("Max Control Iterations
Exceeded") once it starts absorbing reactive power on this X-dominated line,
or (when absorption is too gentle to oscillate) produces no measurable delta.
This is the same documented solver behavior the `weak` feeder exhibits. The
strict `delta_sg > 0` assertion on this fixture is therefore marked
`xfail(strict=True)` (ASM-004) in both `test_criteria_binding_matrix.py` and
`test_feature_efficacy_matrix.py`; it will fail loudly the day a stable
volt-var operating point is found. The `weak` fixture remains the documented
R*P-driven counter-example where no uplift is fabricated.
