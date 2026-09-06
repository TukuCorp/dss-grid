# Fixture inventory

Every fixture is a synthetic `.dss` file authored in this repo (CON-003). Each
one exists so a specific hosting-capacity binding criterion is *demonstrably
reachable* by `dss_grid.hosting_capacity.sweep`, enforced by the parameterized
matrix test in `tests/test_criteria_binding_matrix.py`. Tuning levers, in order
of preference: line `length` (km) → source `MVAsc3` → `normamps` → load `kw`.

| Fixture | Criteria it exists to bind | Tuning lever / notes |
|---|---|---|
| `mini/Master.dss` | `xfmr_overload`, `reverse_flow` | The original bundled feeder; the 2.5 MVA transformer is the first thermal element to overload as the load-bus PV (synthesized by `_synthesize_pv`) back-feeds through it. Golden literals are pinned by `tests/test_golden_mini_feeder.py` — do not edit without re-baselining that test. |
| `weak/Master.dss` | `overvoltage`, `undervoltage`, `flicker`, `protection` | A long, resistive 22 kV line (`R1=1.1 Ω/km × 15 km`, 150 MVA source) with existing MV-side PV (`pv_mid`) that the sweep *scales* (synthesis is skipped when existing PV is present). Rising PV pushes `mid` above 1.05 p.u. at ~400% (overvoltage); the PV step exceeds the 3% flicker threshold at ~100%; the `high_load` scenario (`load_mult=2.5`) sags the LV bus below 0.95 p.u. (undervoltage). |
| `constrained/Master.dss` | `line_overload` | Same topology as `weak` but the 22 kV line (`normamps=60`) is the deliberately weak thermal element — sized below the transformer's high-side ampacity so `line_overload` binds at ~400% before `xfmr_overload` ever does. |
| `lossy/Master.dss` | `losses` | Same topology as `weak` with `R1=2.5 Ω/km × 15 km`, so network losses under heavy export (`I²R`) exceed the zero-PV baseline by >10% at `losses_max_increase_pct=10.0`. |

## Sidecar: `weak/interrupting_ratings.yaml`

The protection criterion is opt-in via interrupting ratings (bus → kA). This
sidecar activates it. Per the plan's TASK-02-06, ratings were derived from a
zero-PV fault study (`solver.fault_study`), `rating = round(baseline_Isc * 1.01, 3)`
so a PV-driven fault-current *rise* would cross them.

**Measured finding (PHASE-02):** the `mid` baseline Isc is ~0.587 kA and its
rating is 0.593 kA, but PV scaling does **not** move fault current on this
fixture — OpenDSS's `PVSystem` constant-power model (`Model=1`) contributes no
fault current in a snapshot fault study, and the fault currents at every bus
slightly *drop* as penetration rises. The protection matrix entry therefore
uses the unit-level guard (direct `HCSample` construction) documented in
`test_criteria_binding_matrix.py`, per the plan's RISK-001 fallback. The
sidecar's `lv: 20.0` entry (baseline ~22.7 kA) keeps the end-to-end sidecar
path exercised by `test_protection_sidecar_is_read_from_disk`.

## Measured finding: smart-inverter (volt-var) comparison

The `weak` feeder remains the documented **R·P counter-example**: its
overvoltage rise is driven by real power (16.5 Ω series resistance), and an
OpenDSS `InvControl` in `VOLTVAR` mode can absorb only reactive power — so no
Q-only control can fully arrest that rise. The rise is arrested only partially
where Q has leverage, and the sweep's control loop previously raised
`Max Control Iterations Exceeded` there. **Correction (v2.1.0):** that
non-convergence was a controller-tuning artifact, not an OpenDSS limitation —
the earlier campaign varied the circuit but never the controller's damping.
With `deltaQ_factor=0.1` (+ VarChangeTolerance=0.005,
VoltageChangeTolerance=0.0005, MaxControlIter=500) every previously-raising
case converges; on `weak` the call now returns with `delta_sg >= 0.0` (the
R·P rise still dominates, so no uplift is fabricated). Overvoltage and flicker
are still covered by the matrix test's plain-sweep entries.

## PHASE-03 fixtures: feature-efficacy (2026-08-16 plan)

These fixtures exist so each *delta-producing* feature is falsifiable � a
fixture on which that feature provably moves � enforced by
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

The source `pu=1.01` (re-tuned from 1.0 in v2.0.0) lifts base voltages just
enough that the cap-bank interaction survives the corrected conservative HC
aggregation: under the shipped max-across-scenarios formula both control modes
read 100% (the *peak* scenario's value), masking any delta.

Measured (`controls_comparison`, peak(1.0) + min_load(0.3) scenarios, ladder
0-200%, v2.0.0 aggregation — the delta is measured against the **binding**
scenario, `min_load`, whose clean prefix ends first):
- `hc_with_controls_sg` = 50.0, `hc_without_controls_sg` = 25.0
- `delta_sg` = +25.0, `delta_of` = 0.0
- `regulator_present` = True, `capacitor_present` = True

### `branched/Master.dss` � locational (per-bus) hosting capacity

Two laterals of unequal length off `mid` (`lat_a` 2 km, `lat_b` 12 km), so the
far lateral's bus has strictly lower hosting capacity than the near one.

Measured (`locational_hosting_capacity`): `end_a` � 3032 kVA (near lateral)
vs `end_b` � 1000 kVA (far lateral), `lv_a`/`lv_b` � 499/490 kVA, `mid` �
6085 kVA, `src` = 10000 kVA (search ceiling). Per-bus HC is non-uniform and
`end_b < end_a` as asserted.

### `reactive/Master.dss` — smart-inverter (volt-var) uplift (ASM-004 resolved)

Re-tuned for v2.1.0 (DEC-004): `Line.l1 R1=0.60 X1=0.90 normamps=800`,
`Transformer.t1 kvas=[5000,5000]`. Volt-var needs BOTH an `R·P`-driven voltage
rise to arrest AND enough line `X` for absorbed `Q` to have leverage; the
measured effective band is X/R ≈ 0.7–2.2. The shipped v1.23 fixture was tuned
to X/R = 8, where no export overvoltage forms at all (max p.u. voltage
*falls* with penetration: 1.0067 at 300% → 0.9953 at 800%) — so no volt-var
control could ever show a delta there.

**Measured resolution (v2.1.0):** the earlier "InvControl fails to converge"
finding was a controller-tuning artifact — the tuning campaign varied the
circuit but never the controller. OpenDSS's default `deltaQ_factor=0.7`
applies 70% of the computed Q correction per iteration and limit-cycles the
control once it absorbs Q; damping it to **0.1** (+ VarChangeTolerance=0.005,
VoltageChangeTolerance=0.0005, MaxControlIter=500) converges every previously-
raising case, including on `weak`. Under the corrected conservative
aggregation with the default ladder `[0,50,100,150,200,300,400]`:
plain ICA-SG HC = 100.0, volt-var ICA-SG HC = 150.0, **`delta_sg` = +50.0**,
stable across repeated runs; flicker still binds inside the ladder (200%
peak under control), so the fixture keeps binding on some criterion. The
strict uplift assertions in `test_criteria_binding_matrix.py` and
`test_feature_efficacy_matrix.py` now pass unmarked.
## `ieee13/Master.dss` — IEEE 13 Node Test Feeder (v3.5.0, externally sourced)

The first feeder in this repository it did not author: vendored byte-identical
from `dss-extensions/electricdss-tst`
(`Version8/Distrib/IEEETestCases/13Bus/`, BSD-3-Clause — see
`ieee13/LICENSE-NOTICE.md` for the copyright notice, licence text, source URLs,
and fetch date). `Master.dss` is this repo's own one-liner
(`Redirect IEEE13Nodeckt.dss`) so the fixture is addressable by direct path;
the vendored model files are never edited.

Its value here is unbalanced topology (14 of 15 loads single-phase), real
voltage-control equipment (a `RegControl`, no cap-bank control), external
provenance, and scale (16 buses). It is a **solver-validation case, not a
realistic planning envelope**: under dss-grid's default ANSI-A bounds the
base case already violates, so `study.yaml` declares widened bounds
(`upper_pu: 1.06`, `lower_pu: 0.90`, `transformer_max_pu: 1.25`,
`line_max_pu: 1.55`) under which the base case is clean.

Measured base case (controls enabled, locked `opendssdirect` version):

- overvoltage `rg60` 1.0560 p.u. (no undervoltages) — motivates `upper_pu: 1.06`
- `Transformer.xfm1` 1.1801 p.u. — motivates `transformer_max_pu: 1.25`
- `Line.650632` 1.4794 p.u., `Line.632670` 1.2047 p.u., `Line.670671`
  1.1844 p.u. (exactly these three) — motivate `line_max_pu: 1.55`

Measured hosting capacity under those bounds (ladder `0/25/50/100/150/200`,
peak + min_load): ICA-SG 25.0 / ICA-OF 25.0, binding on `flicker`.
`candidate_buses` returns 10 buses. Hourly (`n_steps=24`, study bounds):
midday hours bind at 25.0, binding hour `h10`.

Discovery note (by intent): this directory has no `Loads.dss` marker sibling,
so `discover.find_feeders` does not classify it as a leaf feeder and
`dss-grid discover` / `batch` never pick it up. Address it by direct path
(`tests/fixtures/ieee13/Master.dss`). Do not add a stub `Loads.dss` to game
discovery.
