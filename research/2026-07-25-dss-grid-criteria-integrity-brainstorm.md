# dss-grid — Next-Level Brainstorm: Criteria Integrity, Provenance Consolidation, and the Cost of Six Feature Plans

**Date:** 2026-07-25
**Author:** Claude (unattended architecture review)
**Repo state:** `main` @ `89e7020`, tag `v1.11.0`. Working tree has two **untracked** files:
`research/2026-07-20-dss-grid-next-level-brainstorm.md` and
`plans/2026-07-20-next-level-credibility-distribution-plan.md` — the v1.12→v1.17 plan was
**written but never executed** (no commits after `89e7020`, no `validate_timeseries`,
`monte_carlo_tea`, `site_export.py`, `hosting_capacity/` package, `.github/dependabot.yml`, or
`examples/ieee13/` exist in the tree).

**Prior art read in full:** all six briefs in `research/` (2026-07-05 → 2026-07-20), the
2026-07-20 execution plan, `README.md`, `activeContext.md`, `CHANGELOG.md`, `docs/`.

**Evidence gathered this session (not inherited from prior briefs):** full test suite run with
coverage, four defect reproductions executed against the live code, a manifest audit across all
22 run directories, and a line-by-line read of `hosting_capacity.py`, `solver.py`, `checks.py`,
`validation.py`, `tea.py`, `protection.py`, `results.py`, `runs_registry.py`, `crosscheck.py`,
`studies.py`, `agent.py`, `mcp_server.py`, `config.py`, `solve_cache.py`, `reporting/study.py`.

---

## 0. TL;DR — what this review found that the last six did not

Every prior brief in this repo has been **forward-looking**: what feature to add next. This one is
mostly **backward-looking**, because I ran the code instead of only reading the plans, and the
answer changed. Six back-to-back feature plans have left a specific, measurable kind of debt:
**features that are wired into some of their consumers but not all of them.** The tool now claims
more than it computes, in ways a client reading `STUDY_REPORT.md` cannot detect.

Measured baseline (this session, `PYTHONPATH= .venv/Scripts/python -m pytest -q --cov=dss_grid`):

```
275 passed in 78.96s          TOTAL coverage 80%
cli.py 42%  ·  agent.py 75%  ·  tea.py 77%  ·  figures.py 79%  ·  hosting_capacity.py 80%
```

(The suite is green. Note the drift: README says "~3 min", `activeContext.md` says 273 tests — it
is 79 s and 275. The 2026-07-20 plan's PHASE-03 asks the executor to measure coverage before
setting a floor; the number is **80%**, so the rounded floor it prescribes is `--cov-fail-under=80`.)

**Five verified defects, each reproduced below (§1).** Ranked by how badly they mislead a reader:

1. **`dss-grid validate` returns PASS while comparing zero buses** — the flagship credibility
   feature can report machine-perfect agreement against a partner directory it shares no bus names
   with. Reproduced: `passed=True, n_buses=0`.
2. **The losses criterion (v1.10.0's headline) does not bind the headline HC number.**
   `hosting_capacity_sg()` — the ICA-SG figure in every report, CLI table, agent comparison, and
   the run registry — omits `n_losses_violations`. Reproduced: a sample with a losses violation
   still yields `HC(SG) = 100.0`.
3. **`binding_criterion()` cannot ever return `"losses"`** — it is not in the criteria map.
   Reproduced: returns `"none"` for a losses-bound sweep.
4. **Every `STUDY_REPORT.md` states a protection behavior the code deliberately abandoned in
   v1.6.0** — the template hardcodes *"Interrupting ratings: not available — 'rating unknown'
   flagged"* and *"Protection criterion flags 'rating unknown' when interrupting ratings are
   absent."* v1.6.0's entire point was that it does **not** flag unknown ratings.
5. **`simple_payback()` is arithmetically wrong** — it mirrors the fractional year.
   `simple_payback([-100, 60, 60])` returns `1.33`; the correct payback is `1.67`. This number is
   printed in the client-facing TEA table.

**One architectural root cause explains 1–4 (§2):** there is no single source of truth for "what
counts as a violation." The criteria set is re-implemented **four times** — in
`HCSample.total_violations`, in `hosting_capacity_sg()`, in `runs_registry._hc_from_result_samples()`,
and in `reporting/study.py::_binding_from_rows()` + its hardcoded `criteria_results` list — and the
four disagree. Every new criterion has to be threaded into all four by hand, and v1.10.0's losses
criterion reached only one and a half of them. This will happen again on the next criterion.

**A second consolidation problem (§2.2):** two provenance layers coexist (`run_meta.json`,
v1.3.0-era; `manifest.json`, v1.4.0) and **neither is universal**. Audit of `runs/`: **5 of 22 run
directories have a `manifest.json`.** Only 4 of 20 CLI commands write one. README asserts *"Every
run directory produced since v1.4.0 carries a `manifest.json`"* — that is false, and it is the
premise the entire v1.8.0 run registry rests on (`runs diff` raises `FileNotFoundError` on the
other 17).

**The 2026-07-20 plan is good work and should still ship — but not first (§5).** Adding QSTS
validation on top of a `validate()` that can pass vacuously deepens a hole. Adding Monte-Carlo TEA
on top of a broken `simple_payback()` multiplies a wrong number by 1,000 trials. The
`hosting_capacity.py` split (its PHASE-04) is the right *shape* but should be sequenced **after**
the criteria registry (§2.1), because the registry is what makes the split's module boundaries
obvious instead of arbitrary.

---

## 1. Verified defects, with reproductions

All commands below were run against the working tree at `89e7020` and their real output is quoted.

### 1.1 `dss-grid validate` can PASS having compared nothing — *severity: high*

`validation.compare_snapshot` computes every metric over the **intersection** of computed and
partner keys, and every empty-intersection branch degrades to the *perfect* value, not to a
failure: `voltage_rmse_pu = 0.0` (line 117), `voltage_max_abs_err_pu = 0.0` (118),
`violation_jaccard = 1.0` (123, `1.0 if not union`), `_loading_max_abs_err → 0.0` when
`shared` is empty (88). `ValidationMetrics.passes()` never checks `n_buses > 0`, even though
`n_buses` is recorded.

Reproduction — partner CSVs identical to the computed ones except every bus/element renamed
(the realistic failure: a naming-convention mismatch between partner export and this tool):

```
PASSED: True
{'n_buses': 0, 'voltage_rmse_pu': 0.0, 'voltage_max_abs_err_pu': 0.0,
 'violation_jaccard': 1.0, 'xfmr_loading_max_abs_err_pu': 0.0,
 'line_loading_max_abs_err_pu': 0.0, 'summary_loss_rel_err': 0.0}
```

`validate()` writes `VALIDATION.md` saying **PASS**, exits 0, and `runs list` shows a green
`validation_passed`. Against a wholly empty directory it does happen to fail — but only by
accident, because `_summary_loss` returns `0.0` for a missing file and the relative error explodes
against the `1e-9` floor. The guard is coincidental, not designed.

**Fix (small, high-value):** add `n_buses` and per-metric *coverage* to `passes()` — require a
minimum shared-bus count (and a minimum shared-element count for the loading metrics), and make an
empty intersection an explicit FAIL with a distinct message ("0 buses in common — check bus naming
between partner export and model"). This is ~15 lines and one test. It should land before
PHASE-01's `validate --timeseries` inherits the same pattern (the plan's TASK-01-01 explicitly
factors the voltage-diff comprehension out for reuse — it would propagate the bug verbatim).

### 1.2 The losses criterion does not affect the headline HC number — *severity: high*

`HCSample.total_violations` includes `n_losses_violations` (line 43). But
`hosting_capacity_sg()` (line 738) re-enumerates the criteria by hand and **omits it**:

```python
s.n_overvoltages + s.n_undervoltages + s.n_xfmr_overloads
+ s.n_line_overloads + s.n_protection_violations + s.n_flicker_violations
```

Reproduction:

```
total_violations at 100%: 1  ->  HC(SG): 100.0
```

`hosting_capacity_of()` *does* use `total_violations`, so OF binds on losses and SG does not — the
two envelope numbers now answer different questions, and SG is the one every surface reports first.
`runs_registry._hc_from_result_samples()` (line 62) reproduces the same omission independently, so
the registry's recomputed HC also ignores losses. `reporting/study.py` computes HC from the
`"Total violations"` CSV column, which *does* include losses — so the study report and the CLI can
print **different HC numbers for the same run**.

The existing `tests/test_losses_criterion.py` cannot catch this: its strongest assertion is
`s.total_violations >= s.n_losses_violations`. It never asserts that hosting capacity moves.

### 1.3 `binding_criterion()` has no `"losses"` entry — *severity: medium*

`criteria_flags` (line 1063) lists seven criteria; losses is absent. Reproduction returns
`"none"` for a sweep where losses is the only violated criterion. `_binding_from_rows()` in
`reporting/study.py` (line 540) has the same seven-entry map, so the study report agrees — wrongly.
`CRITERIA_CITATIONS` in the same file *does* have a `"losses"` entry (line 23), which is only ever
reachable if something else names the criterion. `reporting/study.py`'s hardcoded
`criteria_results` list (line 104) enumerates six criteria and omits **both** protection and
losses — so the client-facing "Per-Criterion Results" table silently drops the two newest criteria
even when they're active and present in `hosting_capacity.csv`.

Also dead in the same function: `criteria` (lines 1042–1060) is built and never read — superseded
by `criteria_flags`, left behind.

### 1.4 Study reports assert the pre-v1.6.0 protection behavior — *severity: medium, credibility*

`reporting/study.py:305` passes a **hardcoded literal**:

```python
interrupting_ratings_status="not available — 'rating unknown' flagged",
```

and `templates/report.md.j2:182` states *"Protection criterion flags 'rating unknown' when
interrupting ratings are absent."* Both describe the exact behavior PHASE-01/v1.6.0 removed — see
`activeContext.md`: *"`check_fault_current_violations(..., flag_unknown=False)` defaults OFF
instead of flagging every energized bus."* Every study report generated since v1.6.0 tells a
client the opposite of what the tool did. The status string should be derived from the run's
actual resolved config (ratings supplied? margin set? criterion active?), which `manifest.json`
already carries for `study` runs.

Related, still live: `checks.check_fault_current_violations` **contradicts its own docstring** for
partial ratings dicts. The docstring says unrated buses are flagged "only when `flag_unknown` is
True"; lines 215–216 flag them unconditionally:

```
check_fault_current_violations({'a':1.0,'b':2.0}, {'a':5.0})  ->  {'b': -1.0}
```

This function is now called only from `tests/test_phase2_protection.py` — `sweep()` uses
`protection.check_protection_impact` instead. It is **dead code in `src/` with a live test**,
which is the worst configuration: it looks maintained and it is wrong. Delete it or fix and
re-point the protection path at it; don't leave both.

### 1.5 `simple_payback()` mirrors the fractional year — *severity: medium, client-facing*

`tea.py:193`. The standard formula is `(year - 1) + |cum_before| / cashflow_that_year`; the code
returns `year - |cum_before| / cashflow_that_year`. Reproduction:

```
simple_payback([-100, 60, 60])  = 1.333   (correct: 1.667)
simple_payback([-100, 10, 100]) = 1.100   (correct: 1.900)
```

The error is `1 - 2f` in years, worst at the extremes: a project that pays back in the last week
of year 2 is reported at 1.01 years. `simple_payback_years` is a column in the TEA table inside
`STUDY_REPORT.md`. Fixing it changes committed golden numbers in TEA fixtures — do it as its own
commit with the before/after stated in the CHANGELOG.

### 1.6 Order-dependence in `sweep()`'s baselines — *severity: low, latent*

`sweep()` establishes both the protection and losses baselines with `if p == min_pen`
(lines 296, 310) while iterating `penetrations_pct` **in the caller's order**. Callers happen to
pass ascending ladders today, so it works. Given a descending or shuffled ladder — which nothing
validates or rejects — every level before the minimum falls back to `l0 = losses_kw` (itself) and
`faults_base = faults_pen` (itself), silently disabling both criteria for those samples. One-line
fix: iterate `sorted(penetrations_pct)`, or compute the baseline in a dedicated pre-pass.

---

## 2. The architectural root cause — and the two consolidations worth doing

### 2.1 A criteria registry: one definition, four consumers

Adding a binding criterion today means touching, by hand and with no compiler or test help:

| # | Site | What it defines | Losses wired in? |
|---|---|---|---|
| 1 | `HCSample.total_violations` | the sum | ✅ |
| 2 | `hosting_capacity_sg()` | SG envelope | ❌ |
| 3 | `binding_criterion()` (`criteria_flags`) | which criterion binds | ❌ |
| 4 | `runs_registry._hc_from_result_samples()` | registry's recomputed HC | ❌ |
| 5 | `reporting/study.py::_binding_from_rows()` + `criteria_results` | report table + binding | ❌ / partial |
| 6 | `reporting/csv.py` column name | CSV surface | ✅ |
| 7 | `CRITERIA_CITATIONS` | the citation | ✅ |

Protection (v1.6.0) reached 1, 2, 3, 4, 6, 7 but not 5's `criteria_results`. Losses (v1.10.0)
reached 1, 6, 7 only. **The next criterion will land in a subset too** — the failure mode is
structural, not a lapse of care.

**Recommendation — a declarative criterion registry.** One module (`criteria.py`) holding an
ordered list of records:

```python
Criterion(
    key="losses",
    sample_field="n_losses_violations",
    csv_column="Losses violations",
    label="Network Losses",
    description="Losses exceed the scenario baseline by more than the configured percentage.",
    citation="EPRI DRIVE; NREL §1.1.1",
    in_sg_envelope=True,          # ← the one genuinely per-criterion policy decision,
                                  #    made explicitly and in one place
)
```

Then: `total_violations`, `hosting_capacity_sg/of`, `binding_criterion`, the registry's
recompute, the CSV writer, `CRITERIA_CITATIONS`, and the report's per-criterion table all become
**derived** from that list. Adding a criterion becomes one record plus its physics. This is a
~200-line refactor that deletes more code than it adds, is fully test-coverable without OpenDSS
(pure data), and — importantly — it fixes §1.2, §1.3, and half of §1.4 as a *consequence* rather
than as five separate patches that can drift apart again.

**It should precede the 2026-07-20 plan's PHASE-04 split of `hosting_capacity.py`.** That plan
proposes seven modules (`placement`, `sweep`, `locational`, `stochastic`, `load`, `comparisons`,
protection bridge) — a sensible decomposition, but with the criteria definition still smeared
across `sweep.py`, `runs_registry.py`, and `reporting/study.py`, the split hardens the smear into
package boundaries. Registry first, split second; the split then gets a clean seam
(`criteria.py` ← `sweep.py`) instead of an implicit one.

**One deliberate ambiguity, resolved as an assumption (ASM-1):** should losses bind ICA-SG? The
NREL/EPRI-DRIVE framing treats losses as a screening criterion alongside thermal and voltage, and
`total_violations`/`hosting_capacity_of` already include it. I'd make **`in_sg_envelope=True` for
losses** — i.e. fix `hosting_capacity_sg` to match `of`, making SG "everything except reverse
flow", which is exactly what its docstring already claims ("HC ignoring reverse-flow violations").
The docstring is right; the code is wrong. Note this **will move golden HC literals for any run
with `losses_max_increase_pct` set** — which is no committed run today (the criterion defaults
off), so the blast radius is zero and the goldens are safe. Verify that before shipping.

### 2.2 One provenance write, at one choke point

Two overlapping layers exist: `run_meta.json` (`reporting/meta.py`) and `manifest.json`
(`results.py`). Audit of the 22 directories under `runs/`:

```
manifest.json present:  5  (protection, stochastic, stochastic2, study-deck-check, study-mini)
run_meta.json present: 12
neither:                8
```

Only `study`, `validate`, `protection`, and `stochastic` call `write_manifest`. `solve`, `hca`,
`hca-map`, `batch`, `controls`, `timeseries`, `sensitivity`, `smart-inverter`, `private-wire`,
`tea`, `crosscheck` do not. So:

- README's *"Every run directory produced since v1.4.0 carries a `manifest.json`"* is **false**,
  and `runs list`'s "degrades to a name-only row when one is absent — e.g. **pre-v1.4.0** runs"
  misattributes the cause: it's most *current* commands, not old runs.
- `runs diff` raises `FileNotFoundError` for 17 of 22 local run pairs. The v1.8.0 headline
  "same inputs, different results" regression signal is unavailable for the commands most likely
  to regress (`hca`, `timeseries`, `sensitivity`).

**Recommendation:** a single `run_context(command, master_file, config)` helper (context manager or
small decorator) that every CLI command and every `studies.py` entry point wraps, writing **one**
provenance file. Migrate `run_meta.json`'s extra fields into `manifest.json`'s `config` block and
keep writing `run_meta.json` as a thin compatibility shim for one release (`reporting/study.py`
and `tea.read_run_inputs` both read it). Add a test that iterates `app.registered_commands` and
asserts every output-producing command emits a manifest — the same style as the existing
`test_cli_surface.py` count assertion, which is the pattern this repo already trusts.

Three concrete integrity gaps to close in the same pass:

- **`collect_input_files` hashes only sibling `*.dss` files** (`results.py:27`) and does not parse
  `Redirect` statements. Models that redirect into subdirectories are partially unhashed. More
  importantly it never hashes **`interrupting_ratings.yaml`** (a sidecar that materially changes
  protection results), the study YAML, or the load/PV profile files. So the "same inputs, different
  results" alarm can fire spuriously the moment a user edits a ratings sidecar — the tool would
  report a regression where a real input changed.
- **`git_commit()` does not record dirty state.** A manifest can claim commit `89e7020` for a run
  produced from a modified tree. `git status --porcelain` is one extra call.
- **`RunDiff.same_inputs_different_results` ignores `commit_change`** (`runs_registry.py:48`, it
  checks `version_change` only). During normal development every commit changes the hash without a
  version bump, so the regression signal fires on ordinary work. It should treat a commit change
  as "code changed" and downgrade the alarm accordingly, while keeping a distinct
  same-commit-different-result signal as the real red flag.

### 2.3 `SolveCache` has no invalidation salt — *latent correctness hazard*

`solve_cache.key()` hashes `(input file hashes, params)` — model and parameters, but **not the
dss-grid version or any logic version**. `runs/.solve-cache` therefore survives a change to the
violation-check logic and will serve pre-change verdicts to a post-change run. Given that §1.2 and
§2.1 propose changing exactly that logic, this is live: mix `dss_grid.__version__` (or an explicit
`CACHE_SCHEMA` constant bumped whenever check semantics change) into the key. Two lines. Also
worth noting the cache is used **only** by `stochastic_hosting_capacity` — the far more expensive
`locational_hosting_capacity` path (§3) does not use it at all.

---

## 3. Performance: the locational HC hot path recomputes an invariant

`_evaluate_bus_pv_detail()` (`hosting_capacity.py:422`) does two things per call:

1. rebuild the circuit and evaluate the **base case with no PV at all** (lines 447–472), and
2. rebuild it again and evaluate **with `kva` PV at `bus`** (lines 474–500).

Step 1 depends on neither `bus` nor `kva` — it is the same answer for every candidate size and
every candidate bus on a feeder — yet it runs on **every** evaluation. `exact_hosting_capacity`
calls this ~6 times for the coarse scan plus ~14 bisection steps (`tol_kva=1.0`, `hi=10000`), and
`locational_hosting_capacity` calls that once per candidate bus. On a 100-bus feeder with two
scenarios that is on the order of **8,000 redundant `Clear`/`Redirect`/`Solve` cycles** —
plausibly half the wall-clock of `dss-grid hca-map`, the single slowest command in the tool.

**Fix:** hoist the base-case evaluation to once per `(feeder, scenario)` and pass the verdict in.
If the base case violates, the whole feeder's locational HC is 0 and every bus should report a
distinct `"baseline_infeasible"` binding criterion rather than the current behavior — which
returns the *base-case* violation name (e.g. `"undervoltage"`) as if PV had caused it. That
conflation is itself a reporting defect: a feeder that is already undervoltage at peak produces a
locational HC map reading "0 kVA everywhere, bound by undervoltage," which a reader will
reasonably interpret as "PV causes undervoltage here."

Two smaller notes in the same area:

- **`exact_hosting_capacity(dss=...)` is decorative.** The `dss` argument is forwarded to
  `_coarse_scan`, which *ignores its own `dss` parameter* and calls `_load_dss()` internally
  (line 555); the bisection loop also calls `_load_dss()` per step. Since `_load_dss()` returns the
  process-global `opendssdirect` **module**, none of these are independent engines anyway — the
  isolation comes solely from `ProcessPoolExecutor`. The code reads as if it manages engine
  lifetimes and does not. Either drop the unused parameters or document the singleton clearly
  (`solver.py`'s module docstring says it, but the call sites all read otherwise).
- **`_coarse_scan`'s `dss` parameter is unused** — ruff doesn't flag unused function arguments
  under the current rule set (`E,F,I,B,UP,RUF`). Adding `ARG` to the ruff select list would catch
  this class of drift for ~free; expect a handful of legitimate suppressions for the
  dependency-injection `dss: Any | None = None` seams.

---

## 4. Distribution surface: what `dss-grid mcp` implies that stdio hid

The 2026-07-20 brief proposed HTTP transport for MCP (§3.2) and correctly flagged auth as a design
question. Reading `mcp_server.py` and the registry it wraps, there are three properties worth
naming **before** any network transport, because stdio made them invisible:

1. **No path confinement.** Every tool takes `master_file` and `output_dir` as free strings and
   writes wherever told (`_tool_solve_snapshot`, `_tool_protection_report`, …). Over stdio on a
   trusted host that's fine. Over HTTP it is arbitrary filesystem write. A `--root` confinement
   flag on `dss-grid mcp` (reject paths outside it) is the cheap, correct answer, and is useful
   for local hosts too.
2. **Solving a supplied model executes an OpenDSS script.** `Redirect` runs whatever the `.dss`
   file says. Treating caller-supplied models as untrusted input deserves one paragraph in the
   docs regardless of transport — this is the same posture any "point this tool at a model file"
   utility needs, stated plainly rather than left implicit.
3. **Every tool runs synchronously inside the async handler.** `handle_call_tool` awaits nothing;
   `locational_hc_map` (minutes, with its own `ProcessPoolExecutor`) blocks the event loop
   entirely — no progress, no cancellation, no concurrent tool calls, and a nested process pool
   inside an MCP server child process is fragile on Windows `spawn`. Wrapping tool bodies in
   `asyncio.to_thread` and adding a per-tool timeout is a contained fix that matters more once a
   remote client is on the other end.

**Also worth closing, cheaply:**

- **`.github/workflows/release.yml` does not depend on CI.** Pushing a `v*` tag builds and
  publishes artifacts without running tests, lint, or type-check first. A `needs:`-style gate (or
  simply running the test job in the release workflow) makes a tagged artifact mean something.
- **CI never installs `[tea]` or `[agent]`.** The `test` matrix installs `.[dev,report]`;
  `test-locked` adds `mcp,deck`. `tea.py` (77% covered locally, where `httpx` *is* installed) and
  the agent's provider paths are exercised in CI only insofar as they don't need those extras.
  Adding `--extra tea` to `test-locked` is one word.
- **No Windows CI job**, despite the project being developed on Windows and having already been
  bitten by cross-platform line endings (`.gitattributes` was added in v1.6.0 precisely so
  manifest hashes are stable across platforms). A `windows-latest` entry in the matrix directly
  regression-guards the thing that motivated `.gitattributes`. This is a better use of a CI job
  than a second Linux Python version.
- **Dependabot + `pip-audit`** — unchanged from the 2026-07-20 brief §2.3; still absent, still
  near-zero cost, and now more warranted given §4.1–4.3.

---

## 5. Gaps in scope and generalization (largely confirming prior briefs)

These are not new findings; I re-verified them and note only what changed or sharpened.

- **`dss-grid study` cannot produce the full study.** `run_study` orchestrates snapshot + HCA +
  private-wire + TEA only. Protection, stochastic, validation, timeseries, controls, and
  smart-inverter must each be run as separate commands into the same directory before
  `write_study_report` will fold them in as conditional sections. So the "one YAML → one study"
  promise takes six commands. With `StudyConfig` already carrying `interrupting_ratings`,
  `protection_margin_pct`, and `losses_max_increase_pct`, adding optional `stochastic:`,
  `protection:`, `timeseries:`, and `validate:` blocks that `run_study` conditionally executes is
  a natural, high-leverage integration — and it's the piece that makes the static site export
  (2026-07-20 PHASE-05) worth building, because a run directory would finally contain everything.
- **`dss-grid hca` exposes almost none of the engine's parameters.** No voltage bounds, no
  scenarios, no ratings, no losses threshold, no inverter control — all reachable only through
  `study` YAML. Its rich table also omits the protection, flicker, and losses columns it already
  computes and writes to CSV. Low-effort, visible improvement.
- **`crosscheck` silently ignores element classes it can't convert.** `_build_net` handles
  Vsource/Line/Transformer/Load/PVSystem/Reactor — **not** Capacitor, RegControl/tap changers, or
  Storage. On a feeder with a cap bank or an LTC, the pandapower model is a different circuit, and
  the "<0.5% agreement" headline (README, `docs/index.md`) is computed against it with no warning.
  `CrossCheckResult` should carry a `skipped_element_classes` list and the report should qualify
  the agreement number when it is non-empty. This is a small change that materially protects a
  claim the project makes prominently.
- **Two sources of truth for TEA economics.** `TEAConfig`'s field defaults (`config.py:95`) and
  `data/tea_defaults.yaml` both define the tariff, FX, capex, and CIT schedule. `load_tea_config()`
  reads the YAML (with provenance URLs); a bare `TEAConfig()` uses the hardcoded values. They agree
  today. Make the YAML authoritative and the model's defaults unset, or assert equality in a test.
- **IEEE 13/34-bus benchmark** (2026-07-20 §4.1 / PHASE-06): still the right call, still the
  highest-value item for an outside reader who can never see `ref/`. Unchanged.
- **Balanced/positive-sequence only; protection is magnitude-only, not coordination**
  (2026-07-20 §4.2): confirmed by reading `checks.py` — every check reduces to bus aggregates.
  A related, smaller inconsistency: `check_voltage_violations` uses per-node `puVmagAngle()` while
  `bus_pu_voltages` averages nodes via `PuVoltage()`, so `HCSample.max_pu_voltage` can read below
  `upper_pu` on a sample that is flagged overvoltage. Both are defensible; reporting them side by
  side without a note is not.
- **`plans/2026-06-16-capacity-expansion-tea-plan.md` has no `src/` symbols** — I re-confirmed
  `grep -rn "capacity_expansion" src/` is empty. Still worth a status line in the plan itself
  marking it superseded or revived; it costs five minutes and stops the question recurring in
  every brief.

---

## 6. Recommended sequencing

The 2026-07-20 plan stays, re-ordered, with a new v1.12.0 in front of it.

**v1.12.0 — "the numbers mean what they say" (new; ~2–3 days).** §1.1 validation coverage guard,
§2.1 criteria registry (absorbing §1.2 and §1.3), §1.4 protection status derived from config +
delete-or-fix `check_fault_current_violations`, §1.5 payback fix, §1.6 baseline ordering, §2.3
cache salt. Ship with the coverage gate and Dependabot from the old PHASE-03 riding along — they
are near-zero cost and this is the release where regressions matter most. Every item here is
reproducible today, so every item gets a red test first.

**v1.13.0 — provenance consolidation (§2.2).** One `run_context`, every command writes a manifest,
a CLI-surface test enforcing it, `Redirect`/sidecar-aware input hashing, dirty-tree flag, and the
`runs diff` commit-vs-version distinction. This unblocks the static-site export, which is only as
good as the manifests it reads.

**v1.14.0 — old PHASE-01 (QSTS validation) + PHASE-02 (Monte-Carlo TEA)**, now landing on a
`validate()` that can't pass vacuously and a `simple_payback` that's correct — i.e. the plan as
written, with its premises repaired.

**v1.15.0 — old PHASE-04 (`hosting_capacity/` split)**, now with `criteria.py` as a natural seam,
plus the §3 base-case hoist and the `"baseline_infeasible"` binding criterion (a behavior change,
so it belongs in a release where the module is already moving and the diff is under scrutiny).

**v1.16.0 / v1.17.0 — old PHASE-05 (static site) and PHASE-06 (IEEE 13-bus)**, unchanged, plus
`run_study` orchestrating the remaining analyses (§5) so the site has complete runs to render.

If only one thing ships: **§2.1 the criteria registry**, because it is simultaneously a bug fix
(three defects), a refactor (deletes duplicated logic in four modules), and the precondition that
keeps the next criterion from arriving half-connected.

---

## 7. Assumptions adopted (unattended run — no questions asked)

1. **Analysis only; no code changed.** The two untracked 2026-07-20 files were left untracked and
   unmodified. The only writes this session were to a scratch directory and this file. The test
   suite was run read-only (it writes into `tmp_path`), and the two validation reproductions wrote
   solely under the session scratchpad.
2. **The 2026-07-20 plan is treated as unexecuted, not abandoned.** Evidence: no commits after
   `89e7020`, and none of its named outputs exist. I therefore treat it as a live artifact to
   re-sequence rather than to replace, and I did not re-derive the items it already covers well
   (IEEE benchmark, static site, MCP HTTP, Dependabot, coverage gate).
3. **"Losses binds ICA-SG" (§2.1, ASM-1) is my call, not the repo's.** The docstring of
   `hosting_capacity_sg` already says SG means "ignoring reverse-flow violations," which implies
   every other criterion counts. I adopt that reading. An executor who disagrees should encode
   `in_sg_envelope=False` for losses **explicitly in the registry** — the point of the registry is
   that this becomes a visible one-line policy decision rather than an accident of which function
   forgot which field.
4. **Severity rankings weigh "misleads a reader" above "breaks a run."** Nothing found crashes;
   everything found reports a number or a sentence that isn't true. For a tool whose entire value
   proposition is a defensible study document handed to a client, I treat that as the more serious
   class. An executor optimizing for something else (throughput, new physics) should re-rank.
5. **Coverage of 80% is the measured floor to adopt**, matching the 2026-07-20 plan's own
   round-down-to-nearest-5 rule. `cli.py` at 42% is the obvious target for the first real
   coverage work, but I did not scope test-writing here.
6. **I did not verify the `ref/` partner tree** (git-ignored, and validation regression tests are
   gated on its presence). All validation findings are from the code path and synthetic fixtures,
   which is sufficient for §1.1 — the vacuous-pass defect is in the comparison logic, independent
   of what the partner data contains. It does mean the committed fingerprints' machine-epsilon
   agreement is unverified by me; those tests skip without `ref/`, which is by design.
