---
title: "Metric Fidelity, Analysis Parity, and Scale"
date: "2026-08-26"
type: "brainstorm"
repo_state: "v1.25.0 @ df7308d — all plans through 2026-08-16 triaged complete; 434 passed / 2 xfailed; coverage 89% (gate 86); CI 32116614703 green"
supersedes_context:
  - "plans/2026-08-16-shipping-integrity-and-falsifiability-plan.md (complete)"
  - "plans/2026-07-25-engine-safety-fidelity-remediation-plan.md (complete)"
---

# Brainstorm — dss-grid: Metric Fidelity, Analysis Parity, and Scale

## How to read this

Every claim below was measured in this repository on 2026-08-26 against the
installed `.venv` and the bundled fixtures (plus the git-ignored `ref/` tree for
scale tests). Reproduction commands are given inline. Where I had to choose
between readings, I state the assumption and move on — nothing here is blocked
on a decision.

**The headline:** the repository has spent five consecutive plans making its
*process* trustworthy — shipping pipeline, provenance, criteria registry, engine
ownership, falsifiability. That work is genuinely done. What it has not yet
audited is the **arithmetic of the headline number itself**. `hosting_capacity_sg`
— the single number every report, deck, CSV, agent tool, and run-diff quotes —
aggregates across scenarios with `max()`, which reports the *most permissive*
operating point rather than the binding one. This is not a style question: it
inflates the bundled `mini` fixture's HC from 150% to 200%, and it is the sole
reason the PHASE-03 "+50 pp controls delta" — the measured number that certified
the `controls` feature as falsifiable — is nonzero.

Fixing that one function is the highest-value change available, and it cascades:
it turns a strict-`xfail` into a passing test, it forces two fixtures to be
re-tuned, and it makes the locational path's peak-only evaluation visibly wrong
rather than invisibly wrong.

---

## Part 0 — Current state, briefly

| Dimension | State |
|---|---|
| Version / release | v1.25.0, tagged, GitHub Release with sdist + wheel |
| Source | 10,205 lines across 30 modules; largest `hosting_capacity.py` (1,663) |
| Tests | 8,145 lines / 101 files; 434 passed, 2 xfailed; 89% coverage (gate 86) |
| CI | 8 jobs (4× test matrix, test-locked, security, docs, version-tag) — green |
| Criteria | 8, single registry in `criteria.py`, all reachable by a fixture |
| Engine | `DssSession` is the only door; enforced by an AST scan test |
| Fixtures | 7 synthetic feeders + 8 goldens + REopt replay fixtures |
| Docs | mkdocs, 3 pages (index, cli, study-config); no API reference |
| Interfaces | 20 CLI commands + `runs` group; 15 agent tools; MCP stdio server |

This is a mature codebase. The findings below are not "it's unfinished" — they
are "the finished thing computes one number in a way nobody has re-derived from
the standard since it was written."

---

## Part 1 — Correctness findings (evidence-first)

### F1. `hosting_capacity_sg` takes the max across scenarios, not the min — **severity: critical**

`src/dss_grid/hosting_capacity.py:1123`:

```python
clean = [s.penetration_pct for s in samples
         if s.converged and criteria.total_sg_violations(s) == 0]
return max(clean) if clean else 0.0
```

`samples` contains every `(scenario, penetration)` pair. `max()` over that set
answers *"what is the highest penetration at which **some** scenario was
clean?"* The ICA/EPRI-DRIVE definition is the opposite: the highest penetration
at which **every** evaluated operating point is clean. The current formula
reports the capacity of the most forgiving scenario and discards the binding
one — which is exactly the scenario (`min_load`, `load_mult=0.3`) the sweep goes
to the trouble of computing.

**Measured, on the bundled fixtures** (ladder `0,25,50,100,150,200`, scenarios
peak + min_load):

| Fixture | shipped `hosting_capacity_sg` | correct (min across scenarios) | per-scenario |
|---|---|---|---|
| `mini` | **200.0** | **150.0** | min_load 150, peak 200 |
| `regulated` | **100.0** | **50.0** | min_load 50, peak 100 |
| `weak` | 50.0 | 50.0 | both 50 |
| `constrained` | 200.0 | 200.0 | both 200 |
| `lossy` | 25.0 | 25.0 | both 25 |
| `branched` | 200.0 | 200.0 | both 200 |
| `reactive` | 200.0 | 200.0 | both 200 |

Two of seven bundled fixtures are actively mis-reported today, including the
canonical `mini` feeder used in the quick-start and in most goldens.

The identical `max(clean)` formula is duplicated in
`runs_registry._hc_from_result_samples` (`src/dss_grid/runs_registry.py:64`), so
`dss-grid runs list` and `dss-grid runs diff` inherit the same inflation — and
the criteria-registry consolidation that made the two copies *agree* made them
agree on the wrong answer.

### F2. The same `max()` ignores non-monotonic violation onset — **severity: high**

Within a single scenario, `max(clean)` answers "the highest level that happened
to be clean," not "the highest level below which nothing violated." A feeder
that violates at 150% and is clean again at 200% reports 200%.

This is not hypothetical in this codebase: `_coarse_scan` /
`_exact_hosting_capacity` (`hosting_capacity.py:736,867`) exist **specifically
because** violation onset is non-monotonic — they count sign transitions and
fall back to a linear scan when there is more than one. The locational path
knows this. The sweep path, which produces the headline number, does not.

*(On today's seven fixtures the monotone and max-clean readings coincide
per-scenario, so F2 is latent, not active. It becomes active the moment a
regulator, cap bank, or volt-var control is in the loop — i.e. on the fixtures
this repo just added.)*

### F3. `binding_criterion` and `hosting_capacity_sg` use contradictory conventions — **severity: high**

- `binding_criterion_from_counts` (`criteria.py:206`) takes the **minimum**
  penetration at which any criterion first violates, **across all scenarios**,
  over **all 8 criteria including `reverse_flow`**.
- `hosting_capacity_sg` takes the **maximum** clean penetration, across all
  scenarios, over the **7 SG criteria excluding `reverse_flow`**.

So `dss-grid hca` prints, from the same sample set:

```
ICA-SG HC: 200%
ICA-OF HC: 50%
Binding criterion: reverse_flow
```

`reverse_flow` is by construction *not* in the SG envelope
(`Criterion(in_sg_envelope=False)`), so the criterion named as "binding" cannot
be what bound the SG number printed directly above it. Measured: `binding` came
back `reverse_flow` for **all seven** bundled fixtures — the label is currently
explaining ICA-OF while sitting under ICA-SG.

The fix is small (report an SG-binding and an OF-binding criterion separately,
each restricted to its own envelope) but it is a user-visible truthfulness
issue in every study report and deck.

### F4. ASM-004 ("volt-var cannot be made to work") is a control-tuning bug, not an OpenDSS limitation — **severity: high**

`tests/fixtures/README.md` and the `reactive/Master.dss` header record an
exhaustive tuning campaign — source stiffness 25–150 MVA, `R1` 0.15–1.0, `X1`
1.2–3.0, PV 1000–3000 kVA, source `pu`, volt-var `Qmax` and ramp start, with and
without a raising capacitor — concluding that OpenDSS's `InvControl` "fails to
converge once it absorbs reactive power," and pinning two `xfail(strict=True)`
tests.

That campaign varied the *circuit* in every dimension and never varied the
*controller*. `_issue_inverter_control_commands`
(`hosting_capacity.py:184`) issues:

```
New InvControl.dssgrid_vv mode=VOLTVAR voltage_curvex_ref=rated
    vvc_curve1=dssgrid_vv1547b eventlog=no
Set MaxControlIter=100
```

It never sets `deltaQ_factor`. OpenDSS's default is 0.7 — a very aggressive
Q-step relative to the control error, and the canonical cause of `InvControl`
limit-cycling and "Max Control Iterations Exceeded."

**Measured.** Adding the standard damping set —
`deltaQ_factor=0.1 VarChangeTolerance=0.005 VoltageChangeTolerance=0.0005
RefReactivePower=VARMAX` with `MaxControlIter=500` — converged **every** case
that previously raised, on both `weak` and synthetic X/R variants:

| R1, X1 (Ω/km) | X/R | pen | maxV no control | maxV damped volt-var | PV kvar |
|---|---|---|---|---|---|
| 1.10, 0.35 | 0.3 | 300% | 1.0883 | **1.0661** | −1002 |
| 1.10, 0.35 | 0.3 | 800% | 1.2836 | **1.0989** | −4606 |
| 0.80, 0.60 | 0.7 | 800% | 1.1806 | **1.0726** | −3058 |
| 0.60, 0.90 | 1.5 | 800% | 1.1110 | **1.0487** | −1663 |
| 0.45, 1.00 | 2.2 | 800% | 1.0723 | **1.0360** | −915 |
| 0.15, 1.20 | 8.0 | 800% | 0.9953 | 0.9953 | −0.9 |

With the current (undamped) settings, the same runs raise
`(#485) Max Control Iterations Exceeded`.

Note the last row — **the shipped `reactive/` fixture's own R/X**. At X/R = 8
there is no voltage rise to arrest at all: max p.u. voltage *falls* as
penetration rises (1.0067 at 300% → 0.9953 at 800%), because the line's own
`I²X` reactive consumption swamps the `R·P` rise. The fixture was tuned in
precisely the wrong direction. Volt-var needs **both** an `R·P`-driven rise and
enough `X` for `Q` to have leverage — measured sweet spot X/R ≈ 0.7–2.2, not 8.

**Consequence, measured end-to-end:** with the damped control *and* the F1
aggregation fix, on an R=0.6 / X=0.9 feeder:

| control | shipped `_sg` | correct `_sg` | per-scenario |
|---|---|---|---|
| none | 150.0 | **100.0** | min_load 150, peak 100 |
| volt-var | 150.0 | **150.0** | min_load 150, peak 150 |

A real, physical **+50 pp** smart-inverter uplift — invisible today because the
buggy aggregation reports 150 for both. Both `xfail(strict=True)` markers can
become passing assertions.

### F5. The PHASE-03 "+50 pp controls delta" is an artifact of F1 — **severity: high**

`controls_comparison` on `regulated/`, shipped:

```
hc_with_controls_sg = 100.0   hc_without_controls_sg = 50.0   delta_sg = +50.0
```

Under correct min-across-scenarios aggregation, both readings are **50.0** and
`delta_sg = 0.0`. The `min_load` scenario binds at 50% in both control modes;
only the `peak` scenario differs, and `max()` promotes it.

This matters beyond one number: `tests/test_feature_efficacy_matrix.py` asserts
this delta is nonzero as the proof that the `controls` feature is falsifiable.
Fixing F1 will turn that test red. **That is the correct outcome** — the fixture
must be re-tuned so the control devices move the *binding* scenario, not the
non-binding one. Any F1 fix must land together with a `regulated/` re-tune, or
the repo trades a silent metric bug for a red suite.

### F6. The locational path is a second, weaker analysis with no way to configure it — **severity: high**

`locational_hosting_capacity` (`hosting_capacity.py:1079`) accepts
`buses, hi, tol_kva, max_workers, feeder_label, cache` — and **no criteria
bounds and no scenarios**. `_locational_hc_one` calls `exact_hosting_capacity`
without scenarios, so every per-bus number is **peak-load only**;
`_exact_hosting_capacity` then hardcodes `upper_pu=1.05, lower_pu=0.95,
transformer_max_pu=1.0, line_max_pu=1.0, voltage_step_pct=0.03` in each of its
three internal call sites. `dss-grid hca-map` exposes only `--workers`.

So: `dss-grid hca` honours the sweep's configured thresholds and runs peak +
min_load; `dss-grid hca-map` silently uses ANSI Range A at peak only. Two
commands, one vocabulary, different physics.

**Measured on `branched/`** (`exact_hosting_capacity`, hi=6000, tol=10):

| bus | peak only (shipped) | min_load | both |
|---|---|---|---|
| `end_a` | 3029 | 2959 | 2959 |
| `end_b` | 996 | 891 | **891** (−10.5%) |
| `lv_a` | 498 | 428 | **428** (−14.1%) |
| `lv_b` | 486 | 416 | **416** (−14.4%) |
| `mid` | 6000 | 5947 | 5947 |

The locational map over-states hosting capacity by up to 14% on a three-bus
synthetic feeder; on a real feeder with a deep minimum-load valley the gap is
larger. PV overvoltage is a **minimum-load** phenomenon — evaluating it at peak
is the one operating point guaranteed to miss it.

The path also evaluates 6 of 8 criteria (no protection, no losses), and this
is nowhere recorded in the output, unlike `STOCHASTIC_CRITERIA` /
`QSTS_CRITERIA`, which are registry-validated and written into provenance. A
`LOCATIONAL_CRITERIA` entry in `criteria.py` would close the last hole in the
"one registry" invariant.

---

## Part 2 — Performance findings

### F7. Every trial solve re-parses the model from disk — **severity: high, 8× measured**

`_evaluate_bus_pv_detail` (`hosting_capacity.py:520`) issues `Clear` +
`Redirect "<master>"` before *every* PV placement, and again before the base
case, per scenario. `sweep` does the same via `session.load()` per penetration
level per scenario.

**Measured** on the SMART-DS 944-bus / 722-load / 784-line feeder in `ref/`:

```
A  Clear+Redirect per trial : 190 ms/trial
B  in-place (add PV, solve, PVSystem.x.enabled=no) :  23 ms/trial
   → 8.1× speedup
```

The solve itself is ~10 ms; the other ~180 ms is text parsing the same file
again. Cost model for one locational map on that feeder: ~20 trials/bus
(6 coarse + ~14 bisection) × 944 buses × 190 ms ≈ **60 minutes single-threaded**,
of which ~53 minutes is re-parsing a file that did not change. In-place element
management brings the same work to ~7 minutes before any parallelism.

Related: the non-monotonic fallback in `_exact_hosting_capacity` is a **200-step
linear scan** (`fine_step = hi/200`) — ≈38 s for a single bus at measured rates,
and it is the branch taken precisely on the controlled feeders where
non-monotonicity is expected.

### F8. QSTS evaluates the voltage check twice per step — **severity: medium**

`_evaluate_qsts_step` (`solver.py:456`) loops over `QSTS_CRITERIA` and calls
`checks.check_voltage_violations(dss, ...)` once for the `"overvoltage"` key and
again for `"undervoltage"` — two full `AllBusNames` × `SetActiveBus` ×
`puVmagAngle` passes for one result that returns both. The registry-driven loop
that made the criteria set honest also made it redundant. Memoise per step, or
group criteria by the probe they need.

### F9. `SolveCache` is wired to exactly one of twenty CLI commands — **severity: medium**

`grep -n cache src/dss_grid/cli.py` returns only the `stochastic` command
(`cli.py:729–757`). `hca`, `hca-map`, `study`, `controls`, `smart-inverter`,
`sensitivity` — all of which call `sweep` or `locational_hosting_capacity`,
both of which accept `cache=` — pass nothing. Two plans built and generalised
this cache (schema 2 → 3, extended to `sweep`, then to the locational path,
with measured 32 → 1 and 36 → 0 solve counts) and no user-facing path except
one reaches it.

This is the same class of gap the last plan was written to close, one level up:
the capability exists, is tested, and is unreachable in production.

---

## Part 3 — Architecture and interface findings

### F10. Configuration is bifurcated: complete via YAML, hardcoded via CLI — **severity: medium**

`HostingCapacityConfig` (`config.py:44`) carries penetrations, voltage bounds,
loading bounds, scenarios, `interrupting_ratings`, `protection_margin_pct`,
`losses_max_increase_pct`. `run_study` plumbs all of it into `sweep`.

`dss-grid hca` (`cli.py:196`) hardcodes `[{peak,1.0},{min_load,0.3}]`, passes no
bounds, no ratings, no losses threshold, no inverter control — so **the standalone
`hca` command silently runs 6 of 8 criteria** with protection and losses off,
and no flag exists to turn them on. No individual command accepts `--config`.

Users therefore get materially different analyses from `dss-grid hca X` and a
`study.yaml` naming the same feeder, with nothing in either output saying so.

### F11. The "unified study" is not unified — **severity: medium**

`run_study` (`studies.py:299`) composes snapshot + sweep + private-wire + TEA. It
does **not** run locational HC, controls comparison, smart-inverter comparison,
stochastic HC, or sensitivity — five of the repo's headline capabilities — and
passes neither `inverter_control` nor `cache`. The study report has render
sections for several of these (`_render_stochastic_section`,
`_fig_controls`, `_fig_hc_map`) that only populate if the user separately ran
the matching command into the same directory.

### F12. `engine.py` knows about hosting capacity, protection, and flicker — **severity: medium**

`DssSession.sample()` (`engine.py:127–228`) evaluates all eight criteria, runs
the fault study, performs the flicker DER-off re-solve, and constructs an
`HCSample`. To do that, the lowest-level module in the stack lazily imports
`hosting_capacity`, `checks`, and `protection` from inside its methods — because
top-level imports would be circular, as its own docstring explains.

The circularity is the symptom. `DssSession` should own the engine (load, place,
solve, raw probes); a separate evaluator should own "what counts as a
violation." Today the sweep body exists twice — once in `sweep`, once in
`sample` — and the docstring of the latter says so ("Replicates the per-level
body of `hosting_capacity.sweep`").

Related smell: `sweep` reaches into `session._last_losses_kw` and
`session._last_faults` from outside, with `# type: ignore[attr-defined]` at eight
call sites (8 of the 10 `type: ignore` comments in the entire `src/` tree). The
per-scenario baseline state wants to be an explicit `SweepBaseline` object
passed through, not private attributes on the engine lock.

### F13. Agent tool registry is missing the five highest-leverage commands — **severity: medium**

15 registered tools vs 20 CLI commands + the `runs` group. Absent: `study`
(the whole-analysis entry point), `batch`, `charts`, `runs list`, `runs diff`
(the regression detector, which exits 2 on regression and is arguably the single
most agent-shaped operation in the repo), and the deck builder.

Registration is ~240 lines of hand-written JSON Schema in
`build_default_registry`, duplicating information already present in each
`_tool_*` function's type annotations. Deriving schemas from signatures would
delete the boilerplate and make drift structurally impossible — the parity test
(`test_agent_registry_parity.py`) currently guards a hand-maintained name set.

### F14. `mcp` is pinned `<2` with the port still deferred — **severity: medium**

`pyproject.toml:52` bounds the extra to `mcp>=1.2,<2` because 2.x removed
`Server.list_tools` / `Server.call_tool` and renamed `Tool.inputSchema`. This was
the right hotfix — it restored a working `pip install 'dss-grid[mcp]'` — but it
is now the only dependency in the project pinned away from current, and it
prevents co-installation with any environment that has already moved to MCP 2.x.

### F15. Distribution and documentation — **severity: low**

- No PyPI publish; the release workflow attaches sdist + wheel to GitHub
  Releases only (a documented deliberate choice, but it means `pip install
  dss-grid` does not work for anyone).
- `docs/` is three pages; `docs/cli.md` is 66 lines for 20 commands; there is no
  API reference despite every module carrying substantial docstrings
  (`mkdocstrings` would generate one from what is already written).
- `REPORT.md` at repo root is dated 2026-05-25 and last touched then — it
  describes the state at v0.x and is the first document a visitor opens after
  the README.
- No `lessons.md` at repo root, which the global working agreement asks for and
  reads at session start.

### F16. Domain coverage still deferred after five plans — **severity: context**

Named out-of-scope in the 2026-07-25 *and* 2026-08-16 plans, still absent:

1. **QSTS-based hosting capacity.** HC is snapshot-based at 2 load multipliers.
   Contemporary ICA practice (EPRI DRIVE, CA Rule 21 ICA) evaluates 576-hour or
   8760-hour profiles. The QSTS machinery exists (`solve_timeseries`, real
   profile loading in `profiles.py`) but does not feed the HC number.
2. **Unbalanced / per-phase DER siting.** `checks.py` reads per-node voltages
   (good), but `candidate_buses` and `_synthesize_pv` place PV using the *load's*
   phase count, and there is no path to site single-phase DER on a single-phase
   lateral — the dominant residential-PV case in the SMART-DS models bundled in
   `ref/`.
3. **Geographic output.** SMART-DS models ship `Buscoords.dss`; nothing in `src/`
   reads bus coordinates. `_fig_hc_map` is a distance scatter, not a map.
4. **`hosting_capacity.py` module split** — 1,663 lines, 40 functions, five
   distinct analyses (sweep, exact/locational, stochastic, load-HC, comparisons).

---

## Part 4 — Proposed shape of the next plan

Sequenced so each phase is independently shippable and each one's verification
is a number, not an opinion.

### PHASE-A — Fix the headline metric (the prerequisite for everything else)

1. Redefine `hosting_capacity_sg` / `hosting_capacity_of` as: per scenario, the
   largest penetration such that that level **and every lower level** is clean;
   overall, the **minimum** across scenarios. Fixes F1 and F2 together.
2. Apply the identical definition to `runs_registry._hc_from_result_samples`
   (share a pure helper in `criteria.py` so a third copy cannot appear).
3. Split `binding_criterion` into SG-binding and OF-binding, each restricted to
   its own envelope; update the CLI, study report, CSV writer, and deck. (F3)
4. Re-tune `regulated/` so the control devices move the **min_load** scenario,
   restoring a real nonzero controls delta; re-baseline `mini`'s affected
   goldens. (F5)
5. Record the old and new numbers for every bundled fixture in the CHANGELOG —
   this changes published results and must be legible as such.

*Verification:* the table in F1 recomputed with shipped == correct for all seven
fixtures; `test_feature_efficacy_matrix.py` green with a re-tuned `regulated`.

### PHASE-B — Close ASM-004 with a damped controller and a correctly-tuned fixture

1. Add `deltaQ_factor`, `VarChangeTolerance`, `VoltageChangeTolerance`,
   `RefReactivePower=VARMAX` to `_issue_inverter_control_commands`; raise
   `MaxControlIter`. Expose `deltaQ_factor` as a parameter with the damped
   default. (F4)
2. Re-tune `reactive/` to X/R ≈ 1–2 with real `R·P` rise (measured candidate:
   `R1=0.6, X1=0.9, length=15 km, normamps=800`, 5 MVA transformer).
3. Convert both `xfail(strict=True)` markers to positive assertions with the
   measured uplift.
4. Rewrite the ASM-004 sections of `tests/fixtures/README.md` and
   `reactive/Master.dss` — they currently document a false conclusion, and
   `strict=True` was explicitly designed to make this moment loud.

*Verification:* `smart_inverter_comparison` returns `delta_sg > 0` on the
re-tuned fixture with no exception; the previously-raising `weak` volt-var case
converges.

### PHASE-C — Analysis parity: one configuration, one criteria set, everywhere

1. Give `locational_hosting_capacity` / `exact_hosting_capacity` / `_coarse_scan`
   full criteria-bounds and `scenarios` parameters; thread them from `hca-map`.
   Default to the same peak + min_load pair the sweep uses. (F6)
2. Add `LOCATIONAL_CRITERIA` to `criteria.py`, validated at import, recorded in
   the run manifest like the QSTS and stochastic sets.
3. Add `--config <study.yaml>` to `hca`, `hca-map`, `controls`, `smart-inverter`,
   `sensitivity`, `stochastic`, `timeseries`, so a single YAML drives both the
   individual commands and `study`. (F10)
4. Extend `run_study` to compose locational HC, controls, smart-inverter, and
   stochastic when configured — making the study report's existing render
   sections reachable. (F11)

*Verification:* `hca-map` on `branched` reproduces the min-load column of the F6
table; a study YAML and the equivalent CLI invocations produce byte-identical
`hosting_capacity.csv`.

### PHASE-D — Scale: stop re-parsing the model

1. Replace `Clear` + `Redirect` per trial with in-place element lifecycle
   (`New` once, then `Edit`/`enabled=no` between trials) behind a
   `DssSession.trial()` context so the invariant is enforced, not remembered.
   Target: the measured 8.1×. (F7)
2. Replace the 200-step non-monotonic linear scan with a bounded bracket search.
3. Memoise per-step probes in `_evaluate_qsts_step`. (F8)
4. Wire `SolveCache` into every CLI command that calls `sweep` or the locational
   path, with `--cache-dir` / `--no-cache` and a reported hit count. (F9)

*Verification:* a solve-count regression test (the repo already has the
harness — PHASE-03 and PHASE-05 both measured `Solve` command counts) plus a
wall-clock number on the 944-bus `ref/` feeder, recorded but not asserted.

### PHASE-E — Layering and interfaces

1. Extract criteria evaluation out of `DssSession` into an evaluator that takes
   a session; delete the duplicated sweep body; replace
   `session._last_*` with an explicit `SweepBaseline` (removes 8 of 10
   `type: ignore`). (F12)
2. Derive agent tool schemas from function signatures; register `study`, `batch`,
   `charts`, `runs_list`, `runs_diff`. (F13)
3. Port `mcp_server.py` to the MCP 2.x API and unpin. (F14)
4. Split `hosting_capacity.py` along its five natural seams. (F16.4)

### Deliberately deferred (name them, don't start them)

QSTS-based HC, unbalanced/per-phase siting, geographic mapping, PyPI publish,
`mkdocstrings` API reference. Each is a plan of its own; PHASE-A through PHASE-C
are prerequisites for the first two being worth doing (there is no point running
8760 QSTS through an aggregator that takes a max across operating points).

---

## Assumptions adopted without asking

- **ASM-1.** The intended definition of ICA-SG is the conservative one —
  minimum across evaluated scenarios, monotone from zero. I adopted this because
  it is what `binding_criterion` already implements, what
  `_evaluate_bus_pv_detail` already implements (it returns the *first*
  violating criterion across scenarios), and what every cited standard in
  `criteria.py` (CA Rule 21 ICA, EPRI DRIVE) specifies. The `max()` in
  `hosting_capacity_sg` is the outlier, not the intent.
- **ASM-2.** Changing the headline number is acceptable and expected. PHASE-A
  changes published results for `mini` and `regulated`; I treat that as the
  point of the exercise, with the CHANGELOG carrying the before/after.
- **ASM-3.** The `regulated` and `reactive` fixtures are re-tunable rather than
  replaceable — both are ~10-line synthetic feeders authored in-repo, and
  `tests/fixtures/README.md` already documents the tuning-lever order.
- **ASM-4.** The `deltaQ_factor` remedy generalises. I measured it on `weak` and
  six synthetic R/X variants at three penetrations each; I did **not** measure it
  on the `ref/` SMART-DS feeders. If it fails there, the fallback is to expose
  the damping parameters and document a per-feeder tuning step rather than to
  revert to the undamped default.
- **ASM-5.** Locational HC should default to the same scenario set as the sweep
  (peak + min_load). This changes `hca-map` output downward by up to ~14% on
  `branched`; I treat that as a correction, and it should be called out in the
  CHANGELOG the same way PHASE-A's is.
- **ASM-6.** In-place element lifecycle preserves numerical results. The repo's
  golden-fixture practice (six `*_pre_port.json` files from PHASE-05) is exactly
  the right instrument to prove or disprove this before the change lands; I
  assume PHASE-D captures pre-change goldens the same way.

## Reproduction

```bash
# F1 / F5 — aggregation across the bundled fixtures
.venv/Scripts/python -c "..."   # sweep(fixture, [0,25,50,100,150,200],
                                #       scenarios=[peak 1.0, min_load 0.3])
                                # compare hosting_capacity_sg vs
                                # min-over-scenarios of monotone-clean

# F4 — volt-var damping
#   baseline : New InvControl ... (as shipped)      -> (#485) Max Control Iterations Exceeded
#   damped   : ... deltaQ_factor=0.1 VarChangeTolerance=0.005
#              VoltageChangeTolerance=0.0005 RefReactivePower=VARMAX
#              Set MaxControlIter=500                -> converges, Q absorbed

# F6 — locational scenario sensitivity
#   exact_hosting_capacity(branched, bus, hi=6000, tol_kva=10)
#   with scenarios=None vs [min_load 0.3] vs [peak, min_load]

# F7 — reload vs in-place, on ref/ SMART-DS p10udt966 (944 buses)
#   A: Clear+Redirect+place+Solve per trial   -> 190 ms/trial
#   B: place+Solve+enabled=no per trial       ->  23 ms/trial
```
