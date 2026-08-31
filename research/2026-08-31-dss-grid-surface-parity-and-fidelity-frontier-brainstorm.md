---
title: "Surface Parity, Solve Protocol, and the Fidelity Frontier"
date: "2026-08-31"
type: "brainstorm"
repo_state: "v2.4.0 @ 8ce978e — every plan in plans/ triaged closed; 475 passed / 0 xfailed; coverage 89% TOTAL (gate 86); ruff + mypy clean; wheel + GitHub Release published for v2.4.0"
supersedes_context:
  - "plans/2026-08-26-hosting-capacity-metric-fidelity-plan.md (complete, triaged 2026-08-31)"
  - "research/2026-08-16-dss-grid-shipping-integrity-brainstorm.md (§5 standing-scope table carried forward and re-scored below)"
---

# Brainstorm — dss-grid: Surface Parity, Solve Protocol, and the Fidelity Frontier

## How to read this

Every claim below was measured in this repository on 2026-08-31 against the
installed `.venv` and the bundled fixtures. Reproduction commands are inline and
in [Reproduction](#reproduction). Where a reading was ambiguous I adopted the
option I would have recommended, stated it in
[Assumptions adopted without asking](#assumptions-adopted-without-asking), and kept going.

**The headline.** The 2026-08-26 plan replaced `max()`-across-scenarios with the
conservative `min()` and did it properly — one shared implementation in
`criteria.hosting_capacity_overall`, five call sites routed through it, a
`grep "max(clean" src/` that returns nothing. That work is real and it holds.

But the fix landed in the *aggregation function* and not in the *scenario set that
gets aggregated*. `hosting_capacity.sweep(scenarios=None)` still defaults to
**peak only** — the one function in its family that does. Every one of its five
siblings (`locational_hosting_capacity`, `controls_comparison`,
`smart_inverter_comparison`, `sensitivity_sweep`) and both config front-ends default
to `peak + min_load`. `sweep()` is also what the agent/MCP tool
`sweep_hosting_capacity` calls, with no `scenarios` argument.

Measured, same model, same ladder:

```
AGENT/MCP tool    ICA-SG = 200    ICA-OF = 50
CLI dss-grid hca  ICA-SG = 150    ICA-OF = 25
```

The agent surface reports a hosting capacity **33% higher on ICA-SG and 100% higher
on ICA-OF**, in the non-conservative direction, for the same feeder. That is the exact
failure mode v2.0.0 existed to eliminate, still live on the surface an LLM client sees.

Second headline: PHASE-04's in-place trial protocol — the 8.1× win — reached `sweep`
and `exact_hosting_capacity` but never reached `stochastic_hosting_capacity`, the most
solve-intensive command in the tool. Measured: **41 `Redirect`s for 40 `Solve`s**, a
full circuit reparse per solve.

Everything else here is smaller than those two.

---

## Part 0 — Current state, briefly

| | |
|---|---|
| Version / HEAD | `2.4.0` @ `8ce978e`, tag `v2.4.0`, GitHub Release with sdist + wheel |
| Plans | 17 in `plans/`, **all closed** — the backlog is empty for the first time |
| Tests | 475 passed, 0 xfailed, ~110 s locally |
| Coverage | 89% TOTAL / 4,428 statements (gate 86) |
| Source | 11,266 lines across 32 modules; tests 8,920 lines |
| Surfaces | 20 CLI commands + `runs` group; 20 agent tools; MCP stdio server |
| Criteria | 8 in the registry; `LOCATIONAL_CRITERIA` (6), `STOCHASTIC_CRITERIA` (5), `QSTS_CRITERIA` (5) subsets |
| Fixtures | 7 synthetic feeders, **4–10 elements each** |
| CI | 5 jobs (matrix test, test-locked, security, docs, version-tag) on 3.11/3.12 × ubuntu/windows |

The engineering *process* here is genuinely strong, and unusually so: an AST test
enforces engine ownership (`test_engine_ownership.py`), an introspection test forbids
silently-dropped config fields (`test_config_field_consumption.py`), tool schemas are
derived from signatures rather than hand-written, criteria live in one validated
registry, and the README's command count is drift-guarded by a test. **This culture is
the repo's biggest asset, and most of what follows is an argument for pointing it at
three invariants it does not yet cover.**

---

## Part 1 — Correctness findings (evidence-first)

### F1 — The agent and MCP surfaces report a non-conservative hosting capacity ★★★

`hosting_capacity.py:330` — `sweep()` defaults to `[{"name": "peak", "load_mult": 1.0}]`.
Every sibling defaults to the envelope pair:

| Entry point | default `scenarios` | source |
|---|---|---|
| `sweep()` | **peak only** | `hosting_capacity.py:330` |
| `locational_hosting_capacity()` | peak + min_load | `hosting_capacity.py:1277` |
| `controls_comparison()` | peak + min_load | `hosting_capacity.py:1778` |
| `smart_inverter_comparison()` | peak + min_load | `hosting_capacity.py:1857` |
| `sensitivity_sweep()` | peak + min_load | `hosting_capacity.py:1929` |
| `dss-grid hca` (CLI) | peak + min_load | `cli.py:280-285` |
| `StudyConfig` | peak + min_load | `config.py:21` |

`agent.py:118` calls `sweep(Path(master_file), pens)` with no `scenarios`. So
`sweep_hosting_capacity` — exposed to every LLM client and every MCP host — silently
evaluates the most permissive operating point. On `tests/fixtures/mini`:

```
AGENT/MCP tool   ICA-SG = 200  ICA-OF = 50
CLI dss-grid hca ICA-SG = 150  ICA-OF = 25
```

`Agent._run_scripted`'s per-feeder comparison table quotes exactly this number, so the
deterministic no-LLM agent report is wrong the same way.

This is *not* the `max()` bug returning — the aggregation is correct. It is the
scenario **set** being peak-only, so `min()` over one scenario is that scenario.
`dss-grid study` is unaffected (it passes `cfg.scenarios` explicitly).

**Fix:** make `sweep()`'s `scenarios=None` resolve to the same shared default as
everything else (see [S1](#s1--seven-copies-of-the-operating-envelope-default-and-four-of-the-ladder)),
then add a parity test asserting that the agent tool and the CLI return the same
number for the same model — the drift guard that would have caught this.

**Watch out:** this *lowers* the agent's reported HC, so it will move
`test_agent_registry_parity.py` literals and any golden that captured an agent sweep.
That movement is the fix working.

---

### F2 — `--root` confinement fails open on 6 arguments across 5 of 20 tools ★★★

`mcp_server.py:39` — `_PATH_ARG_SUFFIXES = ("_file", "_dir")`. Confinement is a
**name-suffix heuristic**, and five tools take path arguments whose names do not end
in either suffix. Measured against the live registry:

```
UNCONFINED: discover_feeders -> root
UNCONFINED: tea_study        -> from_run
UNCONFINED: batch_solve      -> root
UNCONFINED: runs_list        -> runs_root
UNCONFINED: runs_diff        -> run_a
UNCONFINED: runs_diff        -> run_b
```

So `dss-grid mcp --root ./models` does not confine `discover_feeders` (walks any tree),
`batch_solve` (walks *and solves* any tree — i.e. executes arbitrary `.dss` scripts
outside the root), `runs_list`/`runs_diff` (read `manifest.json` from anywhere), or
`tea_study(from_run=...)`. `discover_feeders` has been unconfined since the flag
shipped; the other four arrived with PHASE-05's five new tools, because nothing
checks this property.

The README states the boundary plainly ("Pass `--root` to confine every tool's
`*_file`/`*_dir` arguments") — which is, read literally, accurate and, read as a
security posture, misleading. The failure is silent and open.

**Fix:** stop guessing from names. v2.4.0 already derives tool *schemas* from
signatures; derive the path-argument set the same way — annotate path parameters
(`PathArg = Annotated[str, "path"]`, or a per-tool declared key set on `Tool`) and
have `build_server` confine exactly the declared set. Then a structural test:
for every tool, every argument whose name or annotation is path-shaped must be in the
confined set, else the test names it. That test is ~20 lines and closes the class.

**Assumption adopted:** I treat this as a real (if low-severity, local-tool) security
finding rather than cosmetic, because the README sells `--root` as a containment
control and `batch_solve` escaping it means arbitrary OpenDSS script execution outside
the declared boundary.

---

### F3 — `stochastic_hosting_capacity` is peak-only by construction ★★

`hosting_capacity.py:1450` — the signature has **no `scenarios` parameter at all**.
PHASE-03 brought the locational path to scenario parity and left the stochastic path
behind. So the P10/P50/P90 uncertainty band — marketed as "a credibility step beyond a
single-siting HC number" — is computed against the most permissive scenario, while the
deterministic HC printed next to it in the same study report binds on `min_load`. Two
numbers in one document, measured against different envelopes, with nothing saying so.

Note the criteria *set* is correct here (`STOCHASTIC_CRITERIA` via the registry, and
`stochastic.json` records `criteria_evaluated`). It is the scenario axis that is
missing — provenance records what criteria were used but not that only one scenario was.

**Fix:** add `scenarios` with the shared default, thread it through
`_stochastic_trial_violation_free`, and record the resolved scenarios in
`stochastic.json` beside `criteria_evaluated`. Expect P50 to drop on fixtures where
`min_load` binds.

---

### F4 — The four opt-in composed analyses in `run_study` have zero test coverage ★★

`studies.py:358-420` — `run_locational`, `run_controls`, `run_smart_inverter`, and
`run_stochastic`, all shipped in PHASE-03 (v2.2.0). Coverage report:
`studies.py 84% ... 359-372, 389-400, 403-420` — i.e. **every one of the four blocks is
uncovered**. `test_config_field_consumption.py` passes because the field *names* appear
in `run_study`'s source; nothing ever sets one to `true` and runs it.

Two defects are visible on inspection of code no test executes:

- `run_locational` and `run_stochastic` do not forward `cache`, though `run_study`
  constructs one and `sweep` receives it. Both are the expensive paths.
- `run_stochastic` does not forward `interrupting_ratings`, `protection_margin_pct`, or
  `losses_max_increase_pct` (defensible — `STOCHASTIC_CRITERIA` excludes all three) but
  also not `voltage_step_pct`, which is silently fine only because flicker is excluded
  too. Neither is stated anywhere.

**Fix:** one test per flag on the `mini` fixture asserting the expected CSV appears and
is non-empty; forward `cache` in both places. Cheap, and it converts four shipped-but-
unexercised features into real ones.

---

### F5 — `smart_inverter.csv` is written and never read ★★

Measured — CSVs written by `src/dss_grid/` but absent from every report renderer:

```
blown_fuses.csv   de-energized_nodes.csv   smart_inverter.csv   tea_cashflow.csv
```

(`protection.csv` and `stochastic_hca.csv` also fail a naive grep but *do* have
dedicated section renderers — `_render_protection_section`, `_render_stochastic_section`
— so they are fine.)

`smart_inverter.csv` is the significant one. The volt-var uplift is a v2.1.0 headline
finding (a measured **+50.0 pp** on `reactive`, the result that closed ASM-004), it has
its own CLI command, its own agent tool, and its own `StudyConfig` flag — and it appears
in no `STUDY_REPORT.md` section and no figure. `reporting/figures.py` has 16 chart
builders and none for smart-inverter or protection.

**Fix:** a `## Smart-inverter hosting-capacity uplift` section (plain vs smart ICA-SG/OF
+ delta + the mode used) and a paired bar figure. While there, decide explicitly whether
`blown_fuses.csv` / `de-energized_nodes.csv` / `tea_cashflow.csv` are report content or
deliberately raw-only, and say which in the module docstring.

**Structural fix worth more than the section:** a test asserting every CSV any writer
emits is either rendered by the report or listed in an explicit
`_RAW_ONLY_OUTPUTS` set with a reason — the same shape as
`test_config_field_consumption.py`'s `_DELIBERATELY_UNUSED`. That is the pattern this
repo already trusts, applied to the output surface.

---

### F6 — The non-monotonic bisection branch is untested, and carries a latent `lo` bug ★

`hosting_capacity.py:995-1041`, the `transitions > 1` branch added in PHASE-04 to
replace the 200-step linear scan. Coverage: `1001-1041` uncovered — **the entire
branch**. No fixture produces a non-monotonic violation onset, so the bounded-bisection
rewrite has never executed in CI.

Inside it, `step = hi / 5.0` and `left = lo + last_clean_idx * step`, but `_coarse_scan`
evaluates at `kva = hi * i / n_steps` — from **0**, ignoring `lo` entirely. When
`lo != 0` the two disagree and the bisection brackets the wrong interval. It is latent:
`lo` is never passed a non-default value anywhere in `src/` or `tests/`, so `lo=0.0`
always and the expressions coincide.

**Fix:** either construct a fixture with a genuine non-monotonic onset (a capacitor
that switches out under export is the natural mechanism — `regulated` nearly does this
already), or unit-test the branch with a stubbed `_evaluate_bus_pv_cached` returning a
scripted `[T,T,F,T,F,F]` pattern. Then either honour `lo` in the coarse grid or delete
the parameter. A knob no caller sets and no test covers is worse than no knob.

---

## Part 2 — Performance findings

### S2 — The stochastic path never got PHASE-04's in-place protocol ★★★

Measured on `mini`, `n_trials=10`, ladder `0,25,50,100`:

```
41 Redirect  /  40 Solve     (stochastic_hosting_capacity)
```

A full `Clear` + `Redirect` circuit reparse per solve. `_stochastic_trial_violation_free`
says so in its own docstring ("Rebuild the circuit, site synthesized PV across
`subset`, solve"). Compare `sweep` after PHASE-04: **1 `Redirect` per scenario**.

At the shipped default `n_trials=50` with a 6-level ladder that is ~300 reparses. Using
PHASE-04's own measured 190 ms/parse on the 944-bus SMART-DS feeder, that is **~57 s of
pure parsing per stochastic run**, against ~0.2 s if the path used `DssSession.trial`.
The stochastic command is the single most solve-intensive thing this tool does, and it
is the one path the optimization skipped.

The obstacle is real but small: the trial protocol owns *one* PVSystem at one bus, and a
stochastic trial sites PV across a *subset* of buses. The generalization is a
multi-element trial handle — create one trial PVSystem per candidate load bus once, then
per trial `Edit` the subset's members to their kVA and disable the rest. That is one
`Redirect` per stochastic run instead of one per solve.

`SolveCache` already blunts the repeat case (identical `(model, level, subset)` draws),
but a Monte-Carlo run's whole point is that draws differ, so the cache hit rate on the
expensive path is low by construction.

### S2b — Three circuit parses per bus on the locational path ★

Measured, one `LocationalJob` on `branched`: **3 `Redirect` / 66 `Solve`**. The 66 solves
are correctly in-place; the 3 parses are `_evaluate_base_case_full`, `_coarse_scan`
(which opens its **own** `DssSession` at `hosting_capacity.py:826` even though the caller
holds a live handle), and the outer session. On a 500-bus `hca-map` that is 1,500
reparses ≈ 285 s of parsing at the 944-bus rate.

Threading the caller's `dss` into `_coarse_scan` and reusing one session for the base
case takes it to 1 parse/bus. Straightforward; worth doing when the stochastic work is
already open in the same file.

### S3 — No performance regression guard anywhere

The 8.1× and 48→24 numbers are recorded in the CHANGELOG and in one HTML report and
guarded by *solve-count* regressions (`test_inplace_trials.py` counts `Redirect`s) —
which is the right instrument, and better than wall-clock. But the counting guard covers
only the paths PHASE-04 touched. A `Redirect`-per-`Solve` ratio assertion applied to
*every* multi-solve entry point (`sweep`, `exact`, `locational`, `stochastic`,
`controls`, `smart_inverter`, `timeseries`) would have caught S2 the day it shipped, and
costs one parametrized test.

---

## Part 3 — Architecture and interface findings

### S1 — Seven copies of the operating-envelope default, and four of the ladder ★★★

```
{"name": "min_load", "load_mult": 0.3}
  cli.py:284   cli.py:429
  hosting_capacity.py:1277  :1778  :1857  :1929
  config.py:21

[0.0, 25.0, 50.0, 100.0, 150.0, 200.0]
  cli.py:277   config.py:49   config.py:157   hosting_capacity.py:1774
```

This is the same defect class the repo has now fixed twice — once for *which criteria
count* (`criteria.py`, 2026-07-25) and once for *how levels aggregate*
(`hosting_capacity_overall`, 2026-08-26). Both times the fix was: one definition, every
caller delegates. The **scenario set** and the **penetration ladder** are the two
remaining analysis inputs with no single source of truth, and F1 is the bug that
duplication already produced.

**Fix:** `criteria.py` (or a new `envelope.py`) gains
`DEFAULT_SCENARIOS: tuple[Scenario, ...]` and `DEFAULT_PENETRATIONS_PCT: tuple[float, ...]`,
every site delegates, and a grep-based structural test forbids the literals from
reappearing — exactly the shape of the existing `grep "max(clean" src/` check that the
v2.0.0 report used as evidence.

### S4 — `cli.py`: 1,249 lines, 65 `typer.Option`s, one resolution block copy-pasted

Seven commands repeat the same ~20-line flag/config/default resolution
(`_pick(upper_pu, cfg.voltage.upper_pu if cfg else None, 1.05)` ×5, plus scenarios,
plus ladder, plus ratings/margin/losses). The precedence rule is documented once in
`docs/cli.md` and implemented seven times.

**Fix:** one `resolve_analysis_options(cli_values, cfg) -> AnalysisOptions` frozen
dataclass, called by all seven. It shrinks `cli.py` materially, makes the precedence
rule testable in one place instead of seven, and — with S1 — removes the last home of
the duplicated defaults.

### S5 — `hosting_capacity.py` is 1,971 lines and 40 functions; the split is now unblocked

Deferred since 2026-07-20 P04, explicitly blocked on "complete engine port" (shipped
v2.4.0 — `evaluation.py` exists, `DssSession` is primitives-only, all seven
`type: ignore[attr-defined]` are gone) and on "goldens that survive a platform change"
(six `*_pre_inplace.json` goldens now exist with the field-kind split). **Both blockers
cleared.** The seams are clean and visible in the function list:

| new module | contents |
|---|---|
| `hc/placement.py` | `place_pv_at_bus`, `_synthesize_pv`, `_scale_existing_pv`, `_existing_pv_names`, `_load_buses`, `place_bess_at_bus`, `_issue_inverter_control_commands`, `_synthesize_load` |
| `hc/sweep.py` | `sweep`, `load_sweep`, `load_hosting_capacity` |
| `hc/locational.py` | `_evaluate_bus_pv*`, `_coarse_scan`, `exact_hosting_capacity`, `candidate_buses`, `LocationalJob`, `locational_hosting_capacity` |
| `hc/aggregate.py` | `_sg_entries`, `_of_entries`, `hosting_capacity*`, `binding_criterion*` |
| `hc/comparisons.py` | `controls_comparison`, `smart_inverter_comparison`, `sensitivity_sweep`, `stochastic_hosting_capacity` |
| → `protection.py` | `protection_report` (already the natural home; that module is 75 lines) |

Keep `hosting_capacity.py` as a re-export shim so no import in `cli.py`, `agent.py`,
`studies.py`, or any test moves. Value-neutrality is provable with the goldens that
already exist.

**Honest counter-argument:** a pure move is churn, and churn on a 1,971-line file with
104 uncovered statements risks moving a bug rather than finding one. Do it *after*
F1/F3/S2, not before — those changes touch four of the six proposed modules and are
easier to review against the current single file. The split is a consolidation of
finished work, not a prerequisite for it.

### S6 — Extend the structural-guard culture to three invariants it does not cover

The repo's strongest habit is turning a fixed bug into a test that makes its class
impossible. Four such tests exist. Three more are indicated by findings above, and each
is ~20–40 lines:

1. **Surface parity** — for the same model/ladder, agent tool ≡ CLI ≡ `run_study`
   headline HC. (catches F1)
2. **Path confinement completeness** — every path-shaped tool argument is in the
   confined set or explicitly exempted with a reason. (catches F2)
3. **Output reachability** — every CSV a writer emits is rendered by a report section or
   listed raw-only with a reason. (catches F5)

Add a fourth if the split lands: **`Redirect`-per-`Solve` ceiling** per entry point
(catches S2).

---

## Part 4 — The fidelity frontier

Everything above is repair. This part is the actual "next level" — and one item in it is
much closer to free than it looks.

### D1 — Time-series (hourly) hosting capacity ★★★ — a prototype already runs today

QSTS and hosting capacity are two disjoint universes in this codebase.
`solve_timeseries` runs 24 steps at **one fixed penetration** and reports per-step
violations, never an HC. `sweep` evaluates a ladder at **two hand-picked load
multipliers**. The `peak(1.0) + min_load(0.3)` pair is a two-point proxy for an operating
envelope that the *iterative* ICA methods this repo cites (CA Rule 21, EPRI DRIVE)
evaluate hourly.

The striking part: `criteria.hosting_capacity_by_scenario` takes
`(scenario_label, pct, converged, violations)` and is completely agnostic to what a
scenario *is*. So hourly HC needs no new aggregation — it works right now by passing 24
scenarios built from a load shape:

```
sweep(mini, [0,25,50,100,150,200], scenarios=[{'name':'h%02d'%i,'load_mult':m}
                                              for i,m in enumerate(synthetic_load_shape(24))])
-> 144 samples in 1.8 s
   overall ICA-SG = 150
   worst hours: h00..h03 = 150     best hours: h06..h08 = 200
```

That is a real, measured, hour-resolved hosting-capacity profile from existing code.
What is missing is the surface, not the math: a `hosting_capacity_timeseries` entry
point that builds scenarios from a real (or synthetic) 8760/24 shape, a `--shape` /
`load_profile` wiring to `profiles.py` (which already ingests real load CSVs and cached
PVWatts shapes), an hourly HC figure, and a report section naming the binding hour
instead of the binding scenario.

Two design decisions I would take without asking:

- **PV shape matters and must be paired with the load shape.** Scaling load hourly while
  holding PV at full irradiance is not an operating envelope, it is a worst case at every
  hour. The scenario dict needs a PV multiplier alongside `load_mult` — a genuine (small)
  extension to the sample loop, and the one piece of new physics here.
- **Do not go to 8760 first.** 24 representative hours × seasons (or the standard
  daytime-hours subset) is the defensible first cut; PHASE-04's in-place protocol makes
  even 8760 affordable at ~23 ms/trial, but the report and the fixtures should learn to
  read an hourly profile before the ladder gets 8,760 scenarios wide.

This is the highest-value *new capability* available: it converts the two hand-picked
scenarios from an assumption a reviewer must accept into a result the tool derives, it
reuses machinery that already exists and is already tested, and it is the item the last
three brainstorms have each named and deferred.

### D2 — Still no real feeder. Promoted four times now. ★★★

Every committed fixture is 4–10 elements. `mini` is 4. The only realistic circuit ever
measured (944-bus SMART-DS) lives outside the repo; the only real *validation* target
(`ref/`, UDICO) is proprietary and gitignored, so CI compares against license-safe
fingerprints and never against a circuit. The IEEE 13-bus benchmark has been recommended
in 2026-07-20 (P06), 2026-07-25 (§4.1), and 2026-08-16 (§5, "Promote again", three
stated reasons) and has never been built.

It is now wanted for five reasons, not three:

1. **External ground truth** — IEEE 13/34/123 have published reference solutions, so
   `crosscheck`/`validate` could make a *public, reproducible* accuracy claim instead of
   "our OpenDSS agrees with our own pandapower port to <0.5%".
2. **Unbalance** — 13-bus is unbalanced with single-phase laterals, which is what a real
   22 kV feeder is and what no fixture here is.
3. **Voltage-control equipment** — regulators and capacitors in a circuit that was not
   hand-tuned by this repo to make a specific test pass.
4. **Scale datapoint** — the first fixture where `hca-map`'s process fan-out and S2's
   reparse cost are visible in CI, behind `@pytest.mark.slow`.
5. **Fixture independence** — seven of seven current fixtures were authored *by this repo,
   and re-tuned by it twice* (`regulated` pu 1.0→1.01 in v2.0.0, `reactive` rebuilt in
   v2.1.0) specifically to make criteria bind. That is legitimate — the fixture README
   documents every tuning — but it means no committed circuit is an independent witness.
   A published IEEE feeder is the cheapest way to get one.

License is the reason to prefer IEEE over SMART-DS: the IEEE PES Distribution Test Feeder
Working Group models are freely redistributable, small, and ship in OpenDSS format.

### D3 — The cross-check cannot see the thing most likely to be wrong ★★

`crosscheck.py` builds a **balanced positive-sequence** pandapower equivalent and is
honest about it in its own docstring (it even counts skipped element classes so the
"<0.5% agreement" claim states its own boundary — good practice). But the tool's binding
criteria are per-*node* max/min voltages, which are unbalanced quantities. The second
opinion is structurally blind to phase imbalance, single-phase lateral voltage rise, and
neutral/grounding effects — i.e. to the failure modes a real feeder actually has.

Paired with D2 this becomes tractable: an unbalanced three-phase pandapower build
(`pandapower.pf.runpp_3ph`) validated against IEEE 13's published solution would give the
cross-check something to be right about.

### D4 — No voltage-unbalance criterion

The registry has 8 criteria. ANSI C84.1 / IEEE 1547 negative-sequence voltage unbalance
(commonly ≤ 2–3%) is a standard ICA screen and is absent. It is also the criterion most
likely to bind when single-phase PV lands on single-phase laterals — which
`_synthesize_pv` already models correctly (it places PV at each load's own phase count).
So the tool creates the condition and does not screen for it. Blocked on D2/D3 for a
circuit where the number would be non-trivial.

### D5 — The headline number is a percentage, not megawatts ★★

`STUDY_REPORT.md` quotes "150% ICA-SG". `HCSample` carries `pv_kw` and
`hosting_capacity.csv` has a `PV (kW)` column, but no aggregation function returns kW and
no report section states one. A client, a utility planner, or an NREL reviewer asks "how
much PV can this feeder host", and the answer is a ratio to a load base they have to go
find in another CSV.

Small fix, disproportionate effect on the deliverable: `hosting_capacity_kw()` alongside
`hosting_capacity_sg()`, taking the `pv_kw` of the binding level, and an executive summary
that reads "**8.4 MW (150% of connected load)**, binding scenario `min_load`, binding
criterion `overvoltage`".

### D6 — Mitigation ladder: the question that comes after the number ★★

The tool answers "what is the limit". A utility's next question is "what does it cost to
raise it", and most of the parts already exist and are unconnected: `controls_comparison`
(+25 pp on `regulated`), `smart_inverter_comparison` (+50 pp on `reactive`),
`size_bess_for_constraints` (bisects BESS kW against a constraint), and `tea.py`'s capex
machinery (`wire_capex_usd`, `recompute_cashflow`, `interpolate_breakeven`).

A `dss-grid mitigation` that walks a declared ladder — smart inverters → control
setpoints → export limit → BESS → transformer/reconductor — reporting Δ HC and $/kW of
hosting capacity unlocked, would be the first output this tool produces that no
individual existing command produces. It is also the natural join between the NREL
scope's Task 1 (HCA) and Task 3 (techno-economics), which are currently two sections of
one report that never reference each other.

Scope honestly: this is a plan of its own, sequenced after D1 and D2, and it needs the
`Experiment` abstraction below or it becomes a fifth parameter-sweep implementation.

### D7 — The `Experiment` abstraction (carried forward, standing improved)

`stochastic_hosting_capacity` (MC over siting), `sensitivity_sweep` (OAT over
thresholds), `tornado_sensitivity` (OAT over economics), and the proposed hourly sweep
and mitigation ladder are five implementations of *vary parameters, run the pipeline,
aggregate*. Standing improves again after v2.4.0: `evaluation.evaluate_sample` +
`SolveCache` + `DssSession.trial` is now most of the machinery such a runner needs. Still
worth doing before the fourth ships — and D1/D6 are the fourth and fifth.

---

## Part 5 — Packaging, docs, and operations

### P1 — The published wheel cannot run its own quickstart ★★

Built and inspected `dss_grid-2.4.0-py3-none-any.whl`: 39 files, and the only non-`.py`
payload is `data/tea_defaults.yaml` and `templates/report.md.j2`. The REopt replay
fixtures are not in it. `reopt_client._default_seed_dir()` resolves
`Path(__file__).parents[2] / "tests" / "fixtures" / "reopt"` — inside a wheel install that
is `<site-packages>/../tests/fixtures/reopt`, which does not exist. The docstring
anticipates this ("Resolves to an empty/nonexistent path for an installed wheel ... which
is fine — the offline fallback simply never matches there").

It is not fine for the user. The README's quickstart contains
`dss-grid tea ./models/.../Master.dss --scenario all`, sold as "fixture replay", and on a
`pip install dss-grid` that raises `FixtureMissingError` unless `NREL_API_KEY` is set.

**Fix:** move the replay fixtures under `src/dss_grid/data/reopt/` so hatchling ships
them, keep the source-tree path as a fallback, and add a wheel-content test (build once
in CI, assert the fixture set is present) — the same shape as `check_version_tag.py`,
which exists because a shipping gap went unnoticed once before.

### P2 — The drift guard covers the command count and not the tool count

`README.md:302` says the MCP server serves "**15 tools**". It has served 20 since v2.4.0.
Meanwhile `docs/cli.md` and README's "20 top-level subcommands" are both correct —
because `test_cli_surface.py::test_readme_command_count_matches_registered_commands`
guards that number and nothing guards the other. A near-perfect illustration of the
repo's own thesis: the guarded number stayed true and the unguarded one rotted.
Extend the existing test to the registry size and the `SYSTEM_PROMPT`'s tool inventory.

### P3 — `REPORT.md` is three months and two major versions stale; `lessons.md` is absent

`REPORT.md` — the "human-readable replication report" linked from the README's repo
layout — has not been touched since `5450c91` on 2026-05-25, the scaffolding commit. It
predates the criteria registry, both ICA envelopes, the conservative aggregation, the
private-wire study, the TEA layer, and 25 releases. It is the first document a reviewer
opens after the README.

`lessons.md` does not exist, though `CLAUDE.md` mandates it ("After any user correction:
update `lessons.md`") and the last two brainstorms both flagged its absence. The material
for it is real and currently scattered across CHANGELOG prose: one-tag-per-push, never
tag a red commit, `mcp>=1.2,<2`, `LoadMult` survives `Clear`, `deltaQ_factor=0.7`
limit-cycles, `PYTHONPATH` shadowing.

### P4 — Docs are 288 lines for a 4,428-statement package, and none of it is methodology

`docs/` is three files: a command table, a config schema, an index. There is no page
explaining **what the numbers mean** — the 8 criteria and their exact definitions and
thresholds, the ICA-SG vs ICA-OF envelope split, the S1 clean-prefix aggregation rule,
why `min()` across scenarios, what `binding_criterion_sg` vs `_of` are, what
`criteria_evaluated` in a manifest is telling you. All of that exists, well written, in
docstrings, CHANGELOG entries, and `reports/*.html` — i.e. everywhere except the docs
site a reviewer would read.

For a tool whose entire value proposition is a defensible number, the methodology page is
the most important page and it is the missing one. It is also nearly free: the content is
written, it needs assembling.

Secondary: `docs/cli.md` is hand-maintained one-liners. Generating per-command option
reference from Typer introspection would make it correct by construction.

### P5–P8 — smaller, all real

- **`mypy` does not check `tests/`** (`files = ["src"]`). 8,920 lines of unchecked test
  code, some of it AST/introspection helpers where a type error is a silently weakened
  guard. Flagged twice before; cheap.
- **Goldens encode one platform's float noise.** `cf36d0a` relaxed the timeseries golden
  to `rel=1e-8` for "known cross-platform `total_power_kw` drift" — a tolerance widened
  rather than root-caused. Genuine FP noise is a fine reason, but the better fix is to
  golden *analysis-relevant derived values* (violation counts, HC levels, binding
  criterion) exactly, and raw solver floats loosely-and-explicitly, rather than tuning one
  global knob per drift observed.
- **`present/` commits ~16 MB of build artifacts** (PPTX, rendered PNGs, a PDF) into a
  36 MB `.git`. These are outputs of `dss-grid charts` + `build_deck.py`. Keeping the
  template and the scripts and dropping the renders is the obvious call.
- **`agent.py`'s LLM loops (742-778, 783-821) are entirely untested** and both end a
  16-turn exhaustion by writing a report with an empty body and no error. `dss-grid agent`
  also writes **no `manifest.json`** — the one command with no provenance, in a repo whose
  differentiator is universal provenance. A fake-client test of both loops plus a
  provenance write is a half-day and closes the biggest coverage hole (70%).

---

## Part 6 — Proposed shape of the next work

Three arcs. The first is a plan; the second is a plan; the third is a plan with a
research brief in front of it.

### Arc A — "Surface parity and solve protocol" (the repair arc, ~1 plan, 4 phases)

Highest value per unit risk. Everything here is small, provable against existing
fixtures, and closes a class rather than an instance.

- **PHASE-01 — one operating envelope.** `DEFAULT_SCENARIOS` / `DEFAULT_PENETRATIONS_PCT`
  as single sources of truth; `sweep()` and `stochastic_hosting_capacity` adopt them
  (F1, F3, S1); grep guard against the literals reappearing; **surface-parity test**
  (agent ≡ CLI ≡ study). Expect agent-visible HC numbers to drop — that is the fix.
- **PHASE-02 — the confinement boundary is declared, not guessed.** Path arguments
  declared per tool, `build_server` confines the declared set, structural completeness
  test (F2).
- **PHASE-03 — stochastic joins the in-place protocol.** Multi-element trial handle;
  `Redirect`-per-`Solve` ceiling test across all seven multi-solve entry points; the
  locational path's 3 parses/bus → 1 (S2, S2b, S3).
- **PHASE-04 — outputs reach the reader.** Smart-inverter report section + figure; the
  four `run_study` opt-in flags get tests and their missing `cache` forwarding; output-
  reachability guard (F4, F5). Plus P1 (ship the REopt fixtures) and P2 (guard the tool
  count) — both one-liners riding along.

Deliberately *not* in Arc A: the `hosting_capacity.py` split. It touches four of the same
modules and would make every diff above harder to review. Sequence it immediately after,
as its own small consolidation plan, provable value-neutral with goldens that already
exist.

### Arc B — "Hourly hosting capacity" (the capability arc)

D1, sequenced after Arc A because it wants one scenario default to extend and a fast
stochastic path to borrow the multi-element trial from. The aggregation is already
scenario-agnostic and a 144-sample hourly sweep already runs in 1.8 s, so the work is
the PV-shape pairing, the `profiles.py` wiring, the hourly figure, and a report section
that names the binding *hour*. Carries D5 (report megawatts, not just percent) as a
sub-phase — the executive summary is being rewritten anyway.

### Arc C — "A feeder we did not write" (the credibility arc)

D2 first and alone: commit IEEE 13-bus, wire it into `crosscheck`/`validate` against the
published reference solution, add a `@pytest.mark.slow` scale assertion. That single
fixture unblocks D3 (unbalanced cross-check) and D4 (unbalance criterion), which then
form their own plan. This is the arc that changes what the tool can *claim*, and it has
been deferred four times — worth naming that explicitly when it is scoped, because the
reason each time was that something more urgent existed, and after Arc A that will be
less true than it has ever been.

D6 (mitigation ladder / cost of hosting capacity) and D7 (`Experiment`) sit after all
three. D6 is the most commercially interesting thing in this document and the least
ready; it should get a research brief before a plan.

---

## Assumptions adopted without asking

1. **F1 is a bug, not a deliberate performance choice.** `sweep()` could plausibly default
   to peak-only "so the library's cheapest call stays cheap". I rejected that reading:
   every sibling function chose the envelope pair, PHASE-03 changed `locational` to the
   pair *specifically for parity*, and the divergence is invisible at the surface where it
   matters most. If it were deliberate it would be documented; it is not.
2. **F2 is worth treating as a security finding**, not a cosmetic one — see the note
   under F2.
3. **Hourly HC pairs a PV shape with the load shape** (D1). Load-only hourly scaling is
   a worst case per hour, not an envelope. I would not ship the load-only version.
4. **IEEE 13-bus over 34/123 or SMART-DS** for D2 — smallest circuit that is unbalanced,
   has voltage-control equipment, has a published solution, and is freely
   redistributable. 123-bus is the better scale test and the worse first step.
5. **The `hosting_capacity.py` split happens after Arc A, not inside it.** Reviewability
   over tidiness while correctness changes are in flight.
6. **`blown_fuses.csv` / `de-energized_nodes.csv` / `tea_cashflow.csv` are raw-only by
   intent** and should be declared so, not rendered. Only `smart_inverter.csv` is a
   genuine omission — it has a CLI command, an agent tool, a config flag, and a headline
   measured result.
7. **The relaxed timeseries golden tolerance is acceptable as-is** and is worth revisiting
   only as part of a general golden-strategy change (P6), not as a standalone fix. Genuine
   cross-platform FP noise is a real phenomenon and 1e-8 is not a suspicious number.

---

## Reproduction

```bash
# F1 — agent/MCP surface vs CLI, same model and ladder
uv run python -c "
from dss_grid.agent import build_default_registry; import tempfile
o = build_default_registry().call('sweep_hosting_capacity',
        master_file='tests/fixtures/mini/Master.dss', output_dir=tempfile.mkdtemp())
print('agent ', o['hosting_capacity_sg_pct'], o['hosting_capacity_of_pct'])
from pathlib import Path
from dss_grid.hosting_capacity import sweep, hosting_capacity_sg, hosting_capacity_of
s = sweep(Path('tests/fixtures/mini/Master.dss'), [0,25,50,100,150,200],
          scenarios=[{'name':'peak','load_mult':1.0},{'name':'min_load','load_mult':0.3}])
print('cli   ', hosting_capacity_sg(s), hosting_capacity_of(s))"
#   agent  200 50
#   cli    150 25

# F2 — path arguments outside the --root confinement rule
uv run python -c "
from dss_grid.agent import build_default_registry
from dss_grid.mcp_server import _path_arg_keys
for s in build_default_registry().schemas():
    props = s['input_schema']['properties']; conf = set(_path_arg_keys(props))
    for p in props:
        if p not in conf and any(t in p for t in ('root','run','dir','file','path')):
            print('UNCONFINED:', s['name'], '->', p)"
#   discover_feeders->root  tea_study->from_run  batch_solve->root
#   runs_list->runs_root    runs_diff->run_a     runs_diff->run_b

# S2 — Redirect:Solve ratio in the stochastic path
#   (wrap dss_grid.solver._command with a counter, then)
#   stochastic_hosting_capacity(mini, [0,25,50,100], n_trials=10)
#   -> {'Redirect': 41, 'Solve': 40}       # sweep, for comparison: 1 Redirect / scenario
#   _locational_hc_one(branched, end_b)    -> {'Redirect': 3, 'Solve': 66}

# D1 — hourly hosting capacity, working today with no code change
uv run python -c "
from pathlib import Path
from dss_grid.hosting_capacity import sweep, hosting_capacity_sg, hosting_capacity_sg_by_scenario
from dss_grid.solver import synthetic_load_shape
sc = [{'name':'h%02d'%i,'load_mult':m} for i,m in enumerate(synthetic_load_shape(24))]
s = sweep(Path('tests/fixtures/mini/Master.dss'), [0,25,50,100,150,200], scenarios=sc)
print(len(s), 'samples; overall', hosting_capacity_sg(s))
print(sorted(hosting_capacity_sg_by_scenario(s).items(), key=lambda kv: kv[1])[:4])"
#   144 samples in 1.8 s; overall 150; worst hours h00-h03 = 150 (best h06-h08 = 200)

# F4/F6 — uncovered code
uv run python -m pytest -q --cov=dss_grid --cov-report=term-missing | grep -E 'studies|hosting_cap'
#   studies.py           84%   ... 359-372, 389-400, 403-420   (the four run_study flags)
#   hosting_capacity.py  84%   ... 1001-1041                   (non-monotonic bisection)

# F5 — CSVs written but never rendered
#   blown_fuses.csv  de-energized_nodes.csv  smart_inverter.csv  tea_cashflow.csv

# S1 — duplicated defaults
grep -rn '"min_load", "load_mult": 0.3' src/          # 6 hits + config.py:21
grep -rn '0.0, 25.0, 50.0, 100.0, 150.0, 200.0' src/  # 4 hits

# P1 — wheel contents
uv build --wheel && python -c "
import zipfile,glob; print([n for n in zipfile.ZipFile(glob.glob('dist/*.whl')[0]).namelist()
                            if not n.endswith('.py')])"
#   only data/tea_defaults.yaml + templates/report.md.j2 — no reopt fixtures
```
