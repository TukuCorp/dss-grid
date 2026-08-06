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

The plan's `test_smart_inverter_uplift_is_nonzero_on_weak_feeder` intends the
ICA-SG delta to be positive on `weak`. It is not measurable there: the weak
feeder's overvoltage rise is driven by **real** power (`R·P`, 16.5 Ω series
resistance), and an OpenDSS `InvControl` in `VOLTVAR` mode can absorb only
**reactive** power — so it cannot arrest that rise, and the sweep's control
loop raises `Max Control Iterations Exceeded` at the penetration where
overvoltage binds (≥150% peak, and at min-load even earlier because the base
operating point approaches the 1.02 p.u. deadband). `delta_sg` is therefore
0.0/unmeasurable and the test pins the documented non-convergence instead of a
fabricated uplift (see the test's docstring). Overvoltage and flicker are still
covered by the matrix test's plain-sweep entries.
