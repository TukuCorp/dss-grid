# dss-grid — Next-Level Brainstorm: Engine Safety, Physical Fidelity, and the Fixtures That Cannot Falsify

**Date:** 2026-07-25
**Author:** Claude (unattended architecture review — no questions asked, assumptions in §8)
**Repo state:** `main` @ `6fe202a`, `v1.17.0`, working tree clean. 74 commits, 338 tests.

**Prior art read in full:** all eight briefs in `research/`, the 2026-07-20 plan (partially
superseded), the 2026-07-25 criteria-integrity plan (fully shipped), `README.md`,
`activeContext.md`, `CHANGELOG.md`, `docs/`, `.github/workflows/ci.yml`.

**Evidence gathered *this* session (not inherited):** a full suite run with coverage
(338 passed, 158 s, TOTAL 80%), a second run under CI's actual extras configuration (326 passed,
TOTAL 78%), **the live GitHub Actions logs for `main`**, and **six executable probes** run against
the live engine — BESS dispatch, smart-inverter efficacy, per-criterion exercise coverage across
both CI fixtures, study-config threading via introspection, MCP thread-concurrency, and OpenDSS
error propagation.
Line-by-line reads of `solver.py`, `hosting_capacity.py`, `private_wire.py`, `studies.py`,
`config.py`, `tea.py`, `reopt_client.py`, `crosscheck.py`, `checks.py`, `criteria.py`,
`validation.py`, `results.py`, `run_context.py`, `runs_registry.py`, `mcp_server.py`,
`reporting/study.py`.

---

## 0. TL;DR — what running the engine found that reading it did not

The 2026-07-25 brief was right that the repo's debt is *features wired into some consumers but
not all*. That plan shipped and fixed what it named. This review went one layer down — into the
**physics and the engine lifecycle** — and found the same disease in a more consequential organ.
The previous brief checked whether the *bookkeeping* around a number was honest. This one checked
whether the *number moves when the thing it measures moves*. Three times, it does not.

**Ten findings, all reproduced (§1).** Ranked by blast radius:

**Before the list: CI on `main` is red right now**, and has been since the v1.17.0 push
(run `30154125137`, 2026-07-25T10:14:24Z). All five test jobs fail. Neither `activeContext.md`
("Full suite green") nor the final report mentions it. Both failures are findings below —
`test-locked` **segfaults (exit 139)** on §1.1's exact mechanism, and all four `test` matrix jobs
fail the coverage gate at **75.59%** per §1.9. The last green CI run on `main` was 2026-07-17.

| # | Finding | Sev |
|---|---|---|
| 1.1 | `dss-grid mcp` runs OpenDSS off the owning thread — **segfaults CI on `main` today**, and corrupts the engine under concurrency (native access violation, 3/3 attempts). A v1.17.0 regression. | **critical** |
| 1.2 | The private-wire BESS is `IDLING` in every solve. `size_bess_for_constraints` bisects on a knob worth **2.6% of its rating**. | **high** |
| 1.3 | `dss-grid study` silently discards **23 of 24** `TEAConfig` fields a user writes in study.yaml — the fields `docs/study-config.md` documents as settable. | **high** |
| 1.4 | `tornado_sensitivity()` has **zero callers**; the report layer reads a `tea_tornado.csv` **nothing writes**. The deck ships a chart no command can regenerate. | med |
| 1.5 | **6 of 8 criteria never fire on any fixture in the repo.** Overvoltage — the canonical PV binding criterion — never binds, even at 800% penetration. | med (systemic) |
| 1.6 | `stochastic_hosting_capacity` is a **5th** independent criteria implementation, bypassing the v1.13.0 registry; its P10/P50/P90 is not comparable to the ICA-SG printed beside it. | med |
| 1.7 | Smart-inverter volt-var (v1.10.0's headline) moves max voltage by **5.4e-5 p.u.** and HC by **exactly zero** on both fixtures. Untestable as shipped. | med |
| 1.8 | `git_commit()`/`git_dirty()` read the **caller's** CWD repo, not dss-grid's. Installed users get another project's commit stamped into their provenance. | med |
| 1.9 | The CI `test` job installs only `[dev,report]`, so `mcp`/`deck` tests skip and the new `--cov-fail-under=80` gate **fails at 75.59% on all four matrix jobs**. The gate was calibrated against a suite CI never runs. | **high** |
| 1.10 | `runs diff` keys input hashes on **basename**, so `475/Lines.dss` and `477/Lines.dss` collide — in exactly the shape the real partner tree has. | low/latent |

**The structural thesis (§2):** the repo has a rigorous *epistemic* layer (manifests, fingerprints,
citations, a criteria registry, a run registry) sitting on top of a *physical* layer nothing can
falsify. Two synthetic 3-bus feeders behind a near-infinite source are the entire physical
evidence base. They cannot produce an overvoltage, so they cannot test the criterion that defines
hosting capacity; they cannot make a smart inverter act, so they cannot test the uplift feature;
they never exercise a battery, so a battery that does nothing passes. **Every one of findings
1.2, 1.5, 1.6 and 1.7 is invisible to a green 338-test suite at 80% coverage** — and would remain
invisible at 95%.

**Two consolidations worth doing (§3):** an *engine session* that owns the OpenDSS singleton and
makes concurrent misuse impossible by construction (fixes 1.1 permanently, not once); and a
*resolved-config object* threaded end-to-end (fixes 1.3 permanently — the parameter-explosion in
`studies.py` is why fields get dropped).

**Sequencing (§7):** 1.1 and 1.9 are a hotfix, today, out of band — they are why CI is red, and
1.1 can crash a client's MCP host process. Then the adversarial fixture set
(§4.1), because it is the precondition that makes every physics fix *verifiable* instead of
merely plausible. Then the BESS and config-threading repairs. The unexecuted 2026-07-20 plan's
QSTS validation and Monte-Carlo TEA (§5) remain good work and are still last, for the reason that
brief gave and this one reinforces: do not build distributions on top of a knob that does not move.

---

## 1. Verified defects, with reproductions

Every probe below was executed against `main` @ `6fe202a` in the repo's own `.venv`. Probe scripts
were written to the session scratchpad, not the repo.

### 1.1 `dss-grid mcp` runs OpenDSS off the owning thread — segfaulting CI today — *severity: critical*

`solver.py`'s module docstring states the invariant plainly:

> The OpenDSS engine (`opendssdirect.py`) is a process-global singleton, so these functions
> operate on one active circuit at a time. **Multi-feeder parallelism must therefore use
> *processes*, not threads.**

v1.17.0's PHASE-06 moved every MCP tool call onto a thread pool:

```python
# src/dss_grid/mcp_server.py:98
result = await asyncio.to_thread(reg.call, name, **args)
```

The change was correct in motivation (the previous code blocked the event loop) and wrong in
mechanism: it made the server *capable* of running two OpenDSS solves simultaneously on the
process-global singleton. MCP's Python server dispatches requests concurrently, and
`asyncio.to_thread` uses the default executor (≥5 workers). Nothing serializes engine access.

**Reproduced** — two `sweep_hosting_capacity` calls on two different feeders, submitted to a
2-worker thread pool, exactly as `to_thread` would:

```
CONCURRENT on threads (what `dss-grid mcp` now does):
  attempt 0: 4160 raised -> DSSException: (#263) New Command: Object Type "vsource" not found.
             New object=vsource.source Bus1=SourceBus basekv=4.16 ...
  attempt 1: 4160 raised -> DSSException: (#303) ... Exception Raised While Processing DSS Command:
             New Circuit.demo4160 ...
             Error Description:
             Access violation
  attempt 2: 4160 raised -> (same access violation)
```

3 attempts, 3 failures, two distinct corruption modes — one where the engine loses its own class
registry mid-`Redirect`, one an **access violation inside the native library**. The other call in
each pair returned *without* error, on a circuit that had been concurrently torn down and rebuilt
underneath it. That is the dangerous case: a plausible-looking number from a corrupted engine.

**And it is worse than concurrency — it is already crashing CI.** The `test-locked` job on `main`
dies with `Fatal Python error: Segmentation fault` / exit 139. The stack is this mechanism exactly,
with **no concurrency at all** — a single MCP tool call, on one worker thread:

```
Fatal Python error: Segmentation fault
Current thread 0x00007fa2075ff6c0 (most recent call first):
  .venv/lib/python3.12/site-packages/opendssdirect/Text.py:26  in Command
  src/dss_grid/solver.py:72    in _command
  src/dss_grid/solver.py:89    in solve_snapshot
  src/dss_grid/solver.py:160   in analyze_snapshot
  src/dss_grid/agent.py:94     in _tool_solve_snapshot
  src/dss_grid/agent.py:75     in call
  concurrent/futures/thread.py:58 in run          <-- asyncio.to_thread's executor
  threading.py:1010            in run
Thread 0x00007fa215e42080 (main):
  tests/test_mcp_server.py:99  in test_root_confinement_accepts_path_within_root
```

That reframes the defect and widens it. DSS-Extensions binds engine state per-thread on first
use; the engine was initialized on the main thread (by every other test in the session) and is
then *entered from a pool thread*. It is not that two calls race — it is that **any** MCP tool
call touches the engine from a thread that does not own it. `--cov-fail-under=80` and
`asyncio.to_thread` shipped in the same commit; the coverage failure (§1.9) is loud and got
noticed, the segfault is in a second job and did not.

An access violation or SIGSEGV in a CFFI-backed native library is not a Python exception you can
rely on catching; it takes the interpreter down. `dss-grid mcp` is the surface the README
recommends wiring into Claude Desktop and Claude Code — so the failure mode for a user is the MCP
server dying mid-session.

**Fix (immediate):** run tool calls on a **single dedicated worker thread** that owns the engine
for the process lifetime — `ThreadPoolExecutor(max_workers=1)` created at server start, with
`loop.run_in_executor(that_pool, ...)` instead of `asyncio.to_thread`. That both restores
exclusivity *and* gives the engine one stable owning thread, which the bare lock alone would not.
Keeps the event loop free, which was the point of the v1.17.0 change.
**Fix (structural):** §3.1 — an engine session object that makes the unsynchronized call
unrepresentable, plus two regression tests: concurrent calls agree with serial ones, and the
existing MCP tests run *after* an engine-touching test in the same session (which is what exposed
this in `test-locked` and not in the matrix jobs, where `mcp` is not installed at all).

> Note in passing: the same probe established that `opendssdirect` **does** raise `DSSException`
> on malformed commands and on a missing `Redirect` target, and flags (does not raise) a
> non-convergent solve. `solver._command`'s lack of explicit error checking is therefore *not* a
> silent-failure hazard — a hypothesis this review formed while reading and then falsified by
> running. Recorded so a future review does not re-raise it.

### 1.2 The private-wire BESS never dispatches — `size_bess_for_constraints` is inert — *severity: high*

`private_wire.py:90` creates the battery:

```python
f"New Storage.{bess_name} bus1={remote_bus} phases={phases} "
f"kV={kv_base:g} kWrated={remote_bess_kw:g} kWhrated={remote_bess_kwh:g} "
f"%stored=50 %EffCharge=90 %EffDischarge=90"
```

No `State`, no dispatch mode. OpenDSS defaults a `Storage` element to **`IDLING`**, where it draws
only parasitic loss. It never charges, so it never absorbs the export it exists to absorb.

**Reproduced** — net feeder power against BESS size, near case, 2 MW remote PV on the mini feeder
(`TotalPower[0] > 0` means net export):

```
bess_kw=       0  TotalPower0=   4960.63  storages=[]
bess_kw=     500  TotalPower0=   4947.42  State=Idling
bess_kw=    1000  TotalPower0=   4934.20  State=Idling
bess_kw=    2000  TotalPower0=   4907.76  State=Idling
bess_kw=    5000  TotalPower0=   4828.35  State=Idling
```

A **5 MW** battery reduces net export by **132 kW** — 2.6% of its rating, perfectly linear, i.e.
idling loss. A charging battery would swing it by ~5,000 kW. Confirmed by adding one property:

```
as-shipped         : TotalPower0 = +1602.59   State=Idling
+State=Charging    : TotalPower0 =  -302.10   State=Charging   # 1,905 kW swing
```

Consequences, in order of who notices:

1. `size_bess_for_constraints` bisects on a variable with ~2.6% authority over its own objective.
   On the repo's own fixture it fails to find any feasible size and returns
   `BESSizingResult(bess_kw=2000.0, criteria_ok=False, backfeed_ok=False, binding='overvoltage')` —
   i.e. "even 2 MW of battery cannot fix this", which is a statement about the modelling, not the
   grid.
2. `dss-grid private-wire --size-bess` therefore reports a BESS requirement that is wrong in an
   unbounded direction.
3. That number flows into the TEA: `studies.run_private_wire_study` writes `remote_bess_kw/kwh`
   into `private_wire.csv`, `tea.read_run_inputs` harvests it, and
   `build_private_wire_scenario` sets REopt's `ElectricStorage.min_kw/min_kwh` from it. A wrong
   battery size becomes a wrong capital cost becomes a wrong NPV in a client deck.

**Why no test caught it.** `test_size_bess_for_constraints_mini_fixture` asserts, in full:

```python
assert result.bess_kw >= 0
assert result.bess_kwh == result.bess_kw * 2.0
```

The second assertion restates the function's own arithmetic. The first is true of every
non-negative float. This is the same vacuous-assertion shape as the v1.12.0 "PASS having compared
zero buses" defect, in a different module.

**Fix:** decide and encode a dispatch posture. A snapshot study needs an explicit worst-case
assumption, and the honest one for a back-feed screen is *battery charging at rated power during
the PV peak* (`State=Charging`), which is what an export-limiting BESS is for. Make it a named,
documented parameter (`bess_dispatch: "charging" | "idling" | "discharging"`), default
`"charging"` for the sizing path, and record it in the manifest — because it is exactly the kind
of assumption this repo is otherwise scrupulous about citing. Then replace the vacuous test with
one that asserts the sized BESS *actually clears* the back-feed constraint it was sized for.

### 1.3 `dss-grid study` silently discards 23 of 24 TEA config fields — *severity: high*

`StudyConfig.tea` is a full `TEAConfig`. `run_study` forwards one field of it:

```python
# src/dss_grid/studies.py:342
run_tea_study(
    cfg.master_file,
    scenario=tea_cfg.scenario,      # <- the only field that survives
    from_run=cfg.output_dir,
    output_dir=cfg.output_dir / "tea",
)
```

`run_tea_study` then calls `load_tea_config({"scenario": scenario})`, which reloads the packaged
`tea_defaults.yaml` — **discarding whatever the user wrote**. `run_tea_study` has no `TEAConfig`
parameter at all; there is no way to pass one.

**Reproduced** by parsing a study YAML with deliberately non-default economics:

```
StudyConfig parsed TEA: {'scenario': 'baseline', 'analysis_years': 15,
                         'discount_rate': 0.18, 'fx_vnd_per_usd': 31000.0,
                         'pv_capex_usd_per_kw': 1234.0}
TEAConfig has 24 fields; run_study forwards exactly 1 ('scenario').
   silently dropped: analysis_years, bess_capex_usd_per_kw, bess_capex_usd_per_kwh,
   bess_om_usd_per_kw_year, bess_replacement_fraction, bess_replacement_year,
   cit_holiday_years, cit_reduction_years, cit_standard_rate, discount_rate,
   fx_vnd_per_usd, latitude, longitude, pv_capex_usd_per_kw, pv_degradation,
   pv_om_usd_per_kw_year, sensitivity_fraction, substation_bay_usd,
   sweep_distances_km, tariff_escalation, tariff_vnd_per_kwh,
   wire_termination_usd, wire_usd_per_km
```

Three aggravating factors:

- **`docs/study-config.md` documents all 24 as settable**, with types and defaults, under a
  `TEAConfig` heading reached from the study-config page. The documentation actively promises
  behavior the code does not deliver, and `mkdocs build --strict` cannot detect that.
- **`examples/study.yaml` sets three of them** (`analysis_years: 25`, `discount_rate: 0.10`,
  `fx_vnd_per_usd: 25000.0`) — each of which happens to equal the packaged default. So the
  example silently "works", and no fixture would ever reveal the drop.
- **The manifest records the config that was *not* used.** `write_run_provenance` stores
  `cfg.model_dump()`, including the user's TEA block. So `runs diff` will report "config changed,
  results identical" — which is the *signature* of a dropped config, and is precisely the case
  `same_inputs_different_results` does not flag.

A smaller instance of the same shape: `PrivateWireConfig.voltage`, `.loading`, and
`.far_assumption_note` have no corresponding parameter on `run_private_wire_study`; and
`run_study` ignores `private_wire.master_file` / `private_wire.output_dir` entirely (it uses
`cfg.master_file` and `cfg.output_dir / "private-wire"`), so a study YAML can name a private-wire
master file that is never opened.

**Fix:** §3.2. Pass the `TEAConfig` object, not a scenario string. Then add the test that makes
the class of bug impossible: for each config model, assert every field is either consumed by the
orchestrator or explicitly listed in a documented `_UNUSED` set — the same introspection pattern
v1.15.0's provenance test already uses to enforce the manifest choke point.

### 1.4 The tornado analysis is an orphan; the report reads a file nothing writes — *severity: medium*

```
$ grep -rn "tornado_sensitivity" src/ tests/ present/
src/dss_grid/tea.py:431:def tornado_sensitivity(   # <- definition only. Zero callers.
```

`tornado_sensitivity()` is a 30-line client-facing analysis with **no caller in `src/`, no test,
and 0% coverage** (`tea.py` missing lines 438–462 in this session's run). Meanwhile the reporting
layer is fully wired for its output:

```
src/dss_grid/reporting/csv.py:365:      "tea_tornado": "tea_tornado.csv",
src/dss_grid/reporting/figures.py:403:  def _fig_tea_tornado(df) -> go.Figure
src/dss_grid/reporting/figures.py:638:  jobs.append(("tea_tornado", _fig_tea_tornado(tea_tornado)))
```

A reader with no writer. `present/assets/charts/tea_tornado.png` is in the committed client deck,
and `present/append_tea_slides.py` places it on a slide — so a chart that ships to clients cannot
be regenerated by any command in the tool. In a repo whose thesis is reproducibility and whose
manifest layer exists to make every number traceable, this is the sharpest single contradiction.

There is a second-order problem waiting behind the fix: `tornado_sensitivity` calls
`client.solve_many()` with 10 payloads whose configs differ. In fixture-replay mode
`REoptClient.solve` keys the cache on `request_hash(payload)`, so all 10 miss and raise
`FixtureMissingError`. **Wiring the function up as-is would break `dss-grid tea` offline** — the
mode the README says is the default and the only one CI uses.

**Fix:** the tornado's five parameters (`tariff_escalation`, `pv_capex`, `bess_capex`,
`discount_rate`, `fx`) are all parameters of `recompute_cashflow` / `_rates_usd`, not of REopt's
dispatch optimization. Compute the tornado **analytically** against the recomputed cashflow
(which the repo already validates to within 5% of REopt via `validate_recompute`), not by
re-soliciting REopt. That makes it deterministic, offline, free, and testable. Same argument
applies to `breakeven_distance_sweep`: it issues 9 REopt solves whose payloads differ only in a
`Meta` field REopt ignores, then subtracts a linear `wire_capex_usd(d)` — the NPV-vs-distance
curve is *exactly* a straight line by construction, and the breakeven is a closed-form root. Nine
solves compute one division.

### 1.5 Six of eight criteria never fire on any fixture in the repo — *severity: medium, systemic*

This is the finding that explains the others. Full sweep over both CI feeders, 0→800%
penetration, all eight registry criteria:

```
===== mini =====
    pen  overvolt  undervolt  xfmr_ovl  line_ovl  rev_flow  protect  flicker  losses    maxV
      0         0          0         0         0         0        0        0       0  1.0000
    100         0          0         0         0         1        0        0       0  1.0000
    400         0          0         1         0         1        0        0       0  1.0048
    800         0          0         1         0         1        0        0       0  1.0097
HC_SG 200.0  HC_OF 50.0  binding: reverse_flow

===== 4160 =====
    800         0          0         1         0         1        0        1       0  1.0196
HC_SG 200.0  HC_OF 50.0  binding: reverse_flow
```

Only **`xfmr_overload`** and **`reverse_flow`** ever fire (and `flicker` once, on 4160, at 800%).
`binding_criterion()` returns `"reverse_flow"` in every configuration either fixture can produce.

**Overvoltage never binds** — at eight times full penetration the worst bus on either feeder
reaches 1.0196 p.u. against a 1.05 limit. That is not a coincidence, it is the fixture design:

```dss
New Circuit.mini basekv=22 ... R1=0.0001 X1=0.0001 R0=0.0001 X0=0.0001
```

A source impedance of 0.1 mΩ is an infinite bus. Three buses, one 2 km line, one 500 kVA
transformer, one 300 kW load. Nothing can push the voltage anywhere. Consequences:

- **The criterion that *defines* hosting capacity in every citation this repo prints**
  (IEEE 1547-2018 §6.4.1.1, CA Rule 21 Screen A) has never been observed to bind in this codebase.
- `binding_criterion()`'s tie-breaking-by-declaration-order logic — a deliberate design decision,
  documented in `criteria.py` — has **never been exercised against an actual tie**, because two
  criteria have never competed.
- The reported HC is set by `reverse_flow`, which is `TotalPower[0] > 0` — arithmetic on the
  feeder-head balance. Every CI-verified HC number in this repo is, in effect, "PV exceeded load."
  No power flow is being validated by the HC path.
- The smart-inverter (1.7), losses, and protection criteria have no fixture that can activate
  them.

This is not a request for a bigger feeder for its own sake. It is the observation that the repo's
verification pyramid is inverted: enormous rigor about *whether a number was recorded honestly*,
and no fixture that can tell you whether the number is *right*. See §4.1.

### 1.6 `stochastic_hosting_capacity` is a fifth criteria implementation — *severity: medium*

v1.13.0 built `criteria.py` to end exactly this. `hosting_capacity.py` imports it at module
level. And then:

```python
# hosting_capacity.py:1017 — _stochastic_trial_violation_free
under, over = checks.check_voltage_violations(dss, upper_pu, lower_pu)
xfmr, _ = checks.check_transformer_overloads(dss, transformer_max_pu)
line, _ = checks.check_line_overloads(dss, line_max_pu)
return not under and not over and not xfmr and not line
```

Four criteria, hand-rolled, registry not consulted. The docstring says *"Protection and flicker
are not part of this criterion set"* — a defensible scoping decision, honestly stated. But it
omits **four** criteria, not two: **losses** and **reverse flow** are also silently absent, and
the docstring does not mention them.

Reverse flow is the omission that matters. It is the criterion that binds ICA-OF on *both*
fixtures at 50%. So `dss-grid stochastic` reports a P50 measured against a criteria set that
excludes the only criterion that actually binds — and `reporting/study.py` renders that P50 in
the same `STUDY_REPORT.md`, in a section beside the ICA-SG/ICA-OF headline, with no note that the
two numbers answer different questions.

Counting the locational path (`_evaluate_bus_pv_detail`, which `criteria.py` explicitly documents
as a separate vocabulary), the repo now has **three** live definitions of "violation": the
registry, the stochastic subset, and the locational vocabulary. The v1.13.0 consolidation
collapsed four into one and left two others standing.

**Fix:** route `_stochastic_trial_violation_free` through `criteria.total_sg_violations` on an
`HCSample`, with an explicit, parameterized opt-out for criteria the Monte-Carlo path genuinely
cannot afford (the in-place fault study per trial is a real cost) — and *record the active subset
in `stochastic.json`* so the report can state which criteria the P50 is measured against.

### 1.7 Smart-inverter volt-var has no measurable effect on anything in the repo — *severity: medium*

v1.10.0 shipped IEEE 1547-2018 volt-var/volt-watt as "the HC uplift smart-inverter functions
unlock." Measured, mini feeder, plain vs. volt-var:

```
pen=   0.0  plain maxV=1.00000 ov=0 | smart maxV=1.00000 ov=0 | dV=+0.000000
pen= 200.0  plain maxV=1.00004 ov=0 | smart maxV=1.00004 ov=0 | dV=-0.000000
pen= 400.0  plain maxV=1.00480 ov=0 | smart maxV=1.00474 ov=0 | dV=-0.000051
pen= 800.0  plain maxV=1.00968 ov=0 | smart maxV=1.00963 ov=0 | dV=-0.000054
HC_SG plain 200.0 smart 200.0        HC_OF plain 0.0 smart 0.0
```

Maximum effect: **5.4e-5 p.u.** Uplift: **exactly zero**, both envelopes. This is not a bug in the
InvControl commands — it is §1.5 again. The curve's deadband is 0.98–1.02 p.u.; the feeder
never leaves it, so the inverter is never asked to do anything. The four existing tests assert the
`InvControl` *object exists* and that the right *command strings were issued* — never that the
circuit responded.

So `dss-grid smart-inverter` will faithfully report `delta_sg = 0.0` on the repo's own examples,
and there is no fixture on which a regression that broke volt-var entirely would change a single
assertion. **The feature is correct-looking and unverified.** It becomes verifiable the moment
§4.1 lands, and not before.

### 1.8 Provenance records the *caller's* git repo, not dss-grid's — *severity: medium*

```python
def git_commit(cwd: Path | None = None) -> str:
    proc = subprocess.run(["git", "rev-parse", "HEAD"], ..., cwd=str(cwd) if cwd is not None else None)
```

Every caller passes `cwd=None`, so both `git_commit()` and `git_dirty()` run in the **process
working directory**. When you run `dss-grid` from inside the dss-grid checkout, that is right by
accident. For anyone who `pip install`s the package and runs it from their own model directory —
the documented distribution path — the manifest records *their* repository's HEAD and dirty flag
under keys named `git_commit` and `git_dirty`, inside a file whose entire purpose is to identify
which version of dss-grid produced a result. If their model directory is not a git repo, it
records `"unknown"` / `False`.

This silently degrades the two consumers that depend on it: `runs diff`'s `commit_change`
detection, and `same_inputs_different_results`, whose docstring explicitly reasons about "an
identical git commit (not just an identical package version)".

**Fix:** resolve relative to `Path(dss_grid.__file__).parent` and return `"unknown"` when that
tree is not a git checkout (the installed-wheel case) — which is the honest answer, and better
than a confidently wrong one. `dss_grid_version` remains the reliable identifier; the manifest
should say so.

### 1.9 The CI coverage gate measures a different suite than the one that calibrated it — *severity: high, CI is red*

v1.17.0 added `--cov-fail-under=80`, calibrated against a measured 80%. But the job it runs in
installs only two extras:

```yaml
- name: Install
  run: python -m pip install -e ".[dev,report]"
```

`tests/test_mcp_server.py` and `tests/test_deck.py` both begin with `pytest.importorskip(...)`, so
in that job they **skip** — while `mcp_server.py` (48 stmts) and `deck.py` (43 stmts) remain in
the `--cov=dss_grid` denominator. This session's 80.0% was measured with every extra installed;
CI's `test` job measures a strictly smaller numerator over the same denominator. The
locked-environment job that *does* install `mcp`/`deck`/`tea` runs `pytest -q` **without**
`--cov`, so nothing checks the gate under the configuration that calibrated it.

**Confirmed both ways.** Locally, deselecting just those two files: `326 passed, TOTAL 78%`
(749 → 840 missing statements — exactly the 91 that `mcp_server.py` + `deck.py` contribute). And
in CI, all four matrix jobs on `main`:

```
ERROR: Coverage failure: total of 76 is less than fail-under=80
FAIL Required test coverage of 80% not reached. Total coverage: 75.59%
##[error]Process completed with exit code 1.
```

75.59% in CI versus 80.0% locally — the extra gap beyond the local 78% is `[tea]`/`httpx` and
`[mcp]`/`[deck]` import paths that never execute there either. So the gate did not "catch a
regression"; it encoded a measurement taken in an environment CI does not reproduce, and it has
failed every push since.

**Fix:** install all extras in the coverage-gated job (or move the gate to the locked job, which
already installs them). Re-measure in *that* environment, then set the floor with headroom. Note
the meta-lesson for the plan that adds it: a threshold calibrated in a developer environment and
enforced in CI is a threshold measured twice, differently.

### 1.10 `runs diff` keys input hashes on basename — *severity: low, latent*

```python
# runs_registry.py:_scan_one
input_hashes = {Path(f["path"]).name: f["sha256"] for f in manifest.get("input_files", [])}
```

`collect_input_files` correctly resolves transitive `Redirect`s across directories and returns
full paths; the registry then throws the directories away. Two inputs sharing a basename collide,
last-writer-wins. The partner tree is exactly this shape — `TuyHaStation3T/475/Lines.dss` and
`.../477/Lines.dss`, `Master.dss` in every feeder directory — so a model that `Redirect`s a shared
`LineCodes.dss` alongside a local one loses one of them from the comparison. A change to the
shadowed file then reads as "inputs identical, result changed", firing
`same_inputs_different_results` — the exit-code-2 regression alarm — as a **false positive**, or
hiding a real input change as a false negative depending on ordering.

**Fix:** key on the path relative to the master file's directory (stable across machines, unlike
absolute paths, which is presumably why basename was chosen).

### 1.11 Smaller notes, recorded without ceremony

- **`MIN_SHARED_BUSES = 1`** (v1.12.0) closed the zero-bus hole with a floor of *one*. A partner
  directory sharing a single bus name still earns a PASS on an RMSE over one sample. Worse,
  `n_shared_loading_elements` is computed and stored but **not gated** in `passes()` — so
  `xfmr_loading_max_abs_err_pu` and `line_loading_max_abs_err_pu` can still be perfect-by-
  construction over zero shared elements. The fix was right in shape and stopped one field short.
- **`hosting_capacity_sg()` returns `max(clean)`**, the largest violation-free level — not the
  largest level *below the first violation*. On a non-monotonic ladder (reverse flow and the
  baseline-relative losses criterion are not guaranteed monotone) it can report an HC above a
  level that violates. Worth either proving monotonicity or changing the definition; the ICA
  literature means the latter.
- **Manifests are written before the work completes** in `run_private_wire_study` (line 184,
  before the first solve). A run that crashes mid-solve leaves a manifest, and `runs list`
  presents it as a completed run. A `"status"` field written on success would fix it.
- **`crosscheck` silently drops element classes.** `_build_net` converts Vsource/Line/Transformer/
  Load/PVSystem/Reactor — and nothing else. Capacitors, RegControls/LTCs, and **Storage** are not
  converted and not reported as skipped. So `dss-grid crosscheck` on a private-wire model
  compares OpenDSS-with-a-battery against pandapower-without-one, and the README's "<0.5%
  agreement" claim is made by a comparison that dropped physics. The module docstring lists its
  scope honestly; the *output* does not, and the output is what a client reads. Emit a
  `skipped_elements` list in `CrossCheckResult` and print it.
- **README drift:** "full test suite (~80 s)" — measured 158 s here (338 tests). Minor, but the
  same sentence was already corrected once in the last brief.

---

## 2. The structural thesis

Eight briefs and seven plans have built, in order: correctness of the port, then reporting, then
provenance, then validation, then criteria integrity. Each layer verifies the one below it. The
result is genuinely impressive — content-addressed solve caching, license-safe replication
fingerprints, a declarative criteria registry, a universal provenance choke point enforced by an
introspection test, a run registry with a same-inputs-different-results alarm.

**All of it verifies bookkeeping.** None of it verifies physics.

The tower rests on two synthetic 3-bus feeders behind an infinite bus. §1.5 measured what that
foundation can and cannot support: two of eight criteria. Findings 1.2, 1.5, 1.6, and 1.7 are all
the same failure — *a physical quantity that does not respond to the thing it models* — and all
four are invisible to the entire verification apparatus above them, because that apparatus checks
whether numbers were recorded faithfully, never whether they move.

The next level for this repo is not another criterion, another report section, or another
distribution surface. It is **making the physics falsifiable**, and then fixing what falsifies.
Everything in §4 follows from that.

**The reporting layer has the defect it was built to detect.** The 2026-07-25 plan's whole
premise was that this tool "reports numbers and sentences that aren't true." Its own final report
and `activeContext.md` state *"Full suite green … 338 tests, measured coverage 80% … now gated in
CI"*, written the same day CI went red with five failing jobs and 75.59% coverage. The claim was
true where it was measured (a developer machine, all extras installed) and false where it was
asserted (CI). That is precisely the failure the plan diagnosed everywhere else, reproduced one
level up — and it argues for the cheapest possible countermeasure: **a phase report may not claim
CI status without quoting the run URL and conclusion.** No amount of internal rigor substitutes
for reading the actual job.

A second, narrower thesis: **the engine lifecycle has no owner.** `opendssdirect` is a global
singleton threaded through 30+ functions as an optional `dss: Any | None = None` parameter, with
the exclusivity invariant enforced only by a docstring — which v1.17.0 then violated (§1.1). The
same absence explains why `sweep()`, `exact_hosting_capacity`, `_stochastic_trial_violation_free`,
and `_build_and_check` each re-implement `Clear` / `Redirect` / place-PV / `Solve` slightly
differently, and why the criteria set diverged along with them. §3.1.

---

## 3. Two consolidations worth doing

### 3.1 An engine session that owns the singleton

```python
class DssSession:
    """Exclusive, re-entrant-safe ownership of the process-global OpenDSS engine."""
    _lock = threading.RLock()

    def __enter__(self) -> DssSession: self._lock.acquire(); ...
    def load(self, master_file: Path, *, voltage_bases: list[float] | None = None) -> None
    def place_pv(self, factor: float, *, synthesize_if_missing: bool = True) -> None
    def solve(self, *, load_mult: float = 1.0, control_mode: str = "default") -> SolveResult
    def sample(self, bounds: Bounds) -> HCSample     # every criterion, once, in one place
```

What it buys, concretely:

- **§1.1 becomes unrepresentable.** The MCP server acquires a session; concurrent calls serialize.
  No lock to remember at each call site.
- **The four re-implementations of the solve loop collapse into one.** `sweep`,
  `exact_hosting_capacity`, `_stochastic_trial_violation_free`, and `_build_and_check` become
  policy over a shared mechanism — which is what would have prevented §1.6 from diverging.
- **`SolveCache` generalizes for free.** Today it memoizes only the stochastic path. Behind a
  session, `sweep()` and the locational bisection get it too — and per §1.5 those are the
  expensive paths (v1.16.0's base-case fix was 18→13 solves *for one bus*).
- **It is the natural home for the `hosting_capacity.py` split** the 2026-07-20 plan proposed
  (PHASE-04). That brief was right that the file should split and right that the criteria registry
  should come first; the session is the *second* precondition, and it makes the module boundaries
  fall out — `engine/`, `criteria/`, `sweeps/`, `locational/`, `stochastic/` — instead of being
  chosen by line count.

Scope note: this is a real refactor of a 1,408-line module. It should be a pure, test-preserving
move with the golden fixture unchanged, sequenced *after* §4.1 gives it a fixture set that can
detect a behavioral change.

### 3.2 One resolved config, threaded end to end

`run_private_wire_study` takes 13 keyword parameters; `run_tea_study` takes 7 and can express
**one** of `TEAConfig`'s 24 fields. Every new option widens a signature, and §1.3 is what happens
when someone stops widening.

Pass the pydantic models. `run_tea_study(master_file, cfg: TEAConfig, *, from_run, output_dir)`.
`run_private_wire_study(master_file, cfg: PrivateWireConfig, *, output_dir)`. The CLI builds a
config from its flags — which it half does already — and the study driver passes `cfg.tea`
straight through.

Then add the guard that makes the *class* of bug extinct, mirroring v1.15.0's provenance test:

```python
def test_every_config_field_is_consumed():
    """Each config model's fields must be read by its orchestrator, or listed as
    deliberately unused with a reason. A new field that nothing consumes fails here."""
```

That single test would have caught §1.3, the `PrivateWireConfig.voltage`/`.loading` orphans, and
the ignored `private_wire.master_file` — three defects, one mechanism.

---

## 4. Making the physics falsifiable

### 4.1 An adversarial fixture set — the precondition for everything else

The 2026-07-20 plan's PHASE-06 proposed an IEEE 13-bus benchmark. Right instinct; the framing
should be sharper. What the repo needs is not *a bigger feeder* but **a fixture set chosen so that
each criterion binds on at least one member**, plus a matrix test asserting exactly that.

Proposed additions under `tests/fixtures/`:

| Fixture | Designed to bind | How |
|---|---|---|
| `weak/` | **overvoltage** | mini's topology with a realistic source (`MVAsc3≈150`, X/R≈4) and 8 km of line — PV then actually raises voltage past 1.05 |
| `weak/` (min-load scenario) | **undervoltage** | same feeder at `load_mult=1.4`, no PV |
| `constrained/` | **line_overload** | `normamps` sized to the feeder's own peak, so PV export overloads the conductor before the transformer |
| `protected/` | **protection** | ships an `interrupting_ratings.yaml` sidecar with a rating the PV-scaled fault current exceeds — the sidecar path is currently untested end-to-end |
| `switched/` | **flicker** | a large single PV whose on/off step exceeds 3% |
| `lossy/` | **losses** | high-R feeder where export-direction losses exceed the baseline by >10% |
| `ieee13/` | cross-check credibility | the published IEEE 13-bus case with its **published reference voltages**, so `crosscheck` and `validate` gain an external ground truth that is not this repo's own output |

And the test that gives it teeth:

```python
@pytest.mark.parametrize("criterion", [c.key for c in CRITERIA])
def test_every_criterion_binds_on_some_fixture(criterion):
    """A criterion no fixture can activate is a criterion no test can regress."""
```

This is the single highest-leverage item in this brief. It converts §1.5, §1.7, and the
smart-inverter, protection, losses, and flicker features from *asserted* to *verified*; it gives
`binding_criterion()`'s tie-breaking its first real tie; and it is the precondition that makes the
§3.1 refactor safe and the §1.2 BESS fix provable.

Cost note: these are ~15-line `.dss` files. The IEEE 13-bus case is public and small. The
expensive part is choosing parameters that bind reliably across platforms — budget the design
time, not the typing.

### 4.2 Physics gaps worth closing, in order of client consequence

1. **BESS dispatch is a feature, not just a bug fix (§1.2).** Once the battery moves, a dispatch
   layer — `peak-shave` / `export-limit` / `self-consume`, evaluated over the QSTS path that
   already exists — is what a DPPA client actually buys. The current model cannot answer "how big
   a battery do I need", which is Task 2's central question.
2. **Hosting capacity is evaluated at two snapshots.** Peak and min-load. Modern ICA (CA Rule 21,
   EPRI DRIVE) is time-series — 576-hour or 8760-hour. The repo has `solve_timeseries` and real
   8760 profile ingestion (`profiles.py`) already; QSTS-based HC is mostly plumbing on top of §3.1
   and would be the most defensible methodological upgrade available. This is also the 2026-07-20
   plan's PHASE-01 (`validate_timeseries`) done in the right order — validate the QSTS path by
   *using* it for the headline number, rather than bolting validation onto a path nothing depends
   on.
3. **Everything is balanced positive-sequence.** `crosscheck` says so explicitly; `checks.py`
   reads per-node voltages but the fixtures are all balanced 3-phase. Real 22 kV distribution has
   single-phase laterals where unbalance drives the binding constraint. This is the largest
   remaining fidelity gap and the largest piece of work; flag it, scope it, don't start it before
   §4.1.
4. **`crosscheck` should declare what it dropped (§1.11).** Cheap, and it converts a silently
   partial validation into an honestly bounded one — squarely in this repo's established style.

### 4.3 One abstraction that subsumes three features

`stochastic_hosting_capacity` (Monte-Carlo over siting), `sensitivity_sweep` (OAT over thresholds),
and `tornado_sensitivity` (OAT over economics) are three separate one-off implementations of the
same shape: *vary parameters over a space, run the pipeline, aggregate*. The 2026-07-20 plan's
PHASE-02 proposes a fourth (Monte-Carlo TEA).

A single `Experiment` abstraction — parameter space, per-point runner, aggregator, plus the
existing `SolveCache` — would subsume all four, make Monte-Carlo TEA nearly free, and give every
one of them the same provenance and the same reporting section. Worth doing *before* PHASE-02
rather than after, or the fourth one-off ships and the consolidation never happens. That is the
exact pattern the criteria registry had to undo.

---

## 5. What the unexecuted 2026-07-20 plan still offers

Its PHASE-03 (CI coverage gate + pip-audit) shipped in v1.17.0 — with the calibration flaw in
§1.9. The rest is unbuilt, and each item's standing has changed:

| Phase | Standing after this review |
|---|---|
| **01 — QSTS validation** | **Reframe.** Better as §4.2.2: make QSTS the HC basis, then validate it. Validating a path nothing depends on buys less. |
| **02 — Monte-Carlo TEA** | **Hold** until §1.2 (BESS), §1.3 (config), and §4.3 (Experiment) land. Running 1,000 trials over a battery that idles and a config that is discarded multiplies two wrong numbers. |
| **04 — split `hosting_capacity.py`** | **Keep, resequence.** Right call; now blocked on §3.1 (session) and §4.1 (fixtures that can detect a behavior change), not just on the criteria registry. |
| **05 — static run-site export** | **Keep, unchanged.** Independent of everything here, genuinely useful, low risk. Good filler work between the heavy items. |
| **06 — IEEE 13-bus benchmark** | **Promote and broaden** into §4.1. It was scoped as one fixture; it should be the fixture *set*, plus the matrix test. |

---

## 6. Smaller opportunities worth listing

- **`cli.py` is 40% covered** (491 statements, 293 missed) — the single largest coverage hole and
  the surface users actually touch. `CliRunner` smoke tests for each of the 20 commands' happy
  paths would move both the number and the risk.
- **`mypy` runs on `src` only** (`files = ["src"]`). Tests are the place fixtures drift; including
  them is cheap.
- **`SolveCache` is used by exactly one caller.** Generalizing it behind §3.1 is where the
  performance is: `sweep()` re-`Clear`/`Redirect`s per level per scenario, and
  `exact_hosting_capacity` still runs ~13 solves per bus after v1.16.0's fix.
- **`runs list` has no completion status (§1.11)** and `runs diff` cannot compare across
  `SCHEMA_VERSION` 1.0 and 1.1 input sets — `results.py` documents the incomparability but
  `diff_runs` does not warn about it.
- **`REPORT.md` at repo root** dates from the first commit (2026-05-25) and describes a much
  smaller tool. `activeContext.md` and `CHANGELOG.md` are meticulously current; this one is not.
- **No `lessons.md`** despite the global CLAUDE.md convention calling for one after each user
  correction. Eight brainstorms' worth of recurring patterns — vacuous assertions, dropped
  config, duplicated criteria, thresholds calibrated in one environment and enforced in another —
  are exactly what it is for. Three of this brief's ten findings are repeats of a pattern a prior
  brief already named in a different module.
- **`activeContext.md` and the phase reports assert CI status without checking it** (§2). One
  line in the report skill's checklist — quote the run id and conclusion — closes it permanently.

---

## 7. Recommended sequencing

**v1.17.1 — hotfix, out of band, today. This is a red-CI fix, not an improvement.**
Exactly two things: §1.1 (a single dedicated engine-owning worker thread in `mcp_server.py`, plus
a concurrent-vs-serial regression test) and §1.9 (install all extras in the coverage-gated job,
re-measure, set the floor with headroom). Nothing else. CI on `main` has been failing since the
v1.17.0 push on 2026-07-25 — five jobs, two independent causes — and both `activeContext.md` and
`reports/2026-07-25-final-...html` state the suite is green. Whatever else this repo does next,
it should not be done on top of a red main and a status document that disagrees with it.

**v1.18.0 — the fixture set.** §4.1. Adversarial fixtures + the parameterized
"every criterion binds somewhere" matrix test + IEEE 13-bus with published reference voltages.
Also §1.9 (fix the coverage-gate configuration and re-measure). No production-code behavior
change — this release exists to make the next three provable.

**v1.19.0 — physics repairs, now verifiable.** §1.2 (BESS dispatch, with the assumption recorded
in the manifest and the vacuous test replaced), §1.6 (route stochastic through the registry and
record the active subset), §1.11's `crosscheck` skipped-elements report. Every one of these now
has a fixture that can prove it.

**v1.20.0 — config integrity.** §3.2 (pass config objects; the field-consumption test), §1.3,
§1.8 (git provenance), §1.10 (path-keyed hashes), §1.4 (analytic tornado + closed-form breakeven,
wired into `dss-grid tea` and the report).

**v1.21.0 — the engine session.** §3.1. Pure refactor, golden fixtures unchanged, `SolveCache`
generalized. Then the `hosting_capacity.py` split (2026-07-20 PHASE-04) falls out.

**v1.22.0+ — the frontier.** QSTS-based hosting capacity (§4.2.2), the `Experiment` abstraction
(§4.3) and Monte-Carlo TEA on top of it, static run-site export (2026-07-20 PHASE-05). Unbalanced
analysis (§4.2.3) scoped as its own plan.

---

## 8. Assumptions adopted (unattended run — no questions asked)

1. **`State=Charging` is the right default for BESS sizing.** A back-feed screen asks how much
   battery is needed to absorb export at the PV peak; a charging battery is the physical answer.
   Recorded as an explicit, manifest-recorded parameter rather than a hidden default, because
   the alternative (idling) is defensible for a *different* question and this repo documents its
   assumptions.
2. **The tornado should be computed analytically from `recompute_cashflow`, not from REopt.** Its
   five parameters do not enter REopt's dispatch, the repo already validates the recompute to
   within 5%, and the analytic form works offline — which is the mode CI and the README default to.
3. **`git_commit` returning `"unknown"` for an installed wheel is better than a confident wrong
   answer.** The alternative — recording the caller's unrelated repo — is what happens today.
4. **The fixture set is worth more than any single feature it unblocks**, so it is sequenced
   before the physics repairs even though those repairs are the ones with client-visible
   consequences. A fix you cannot prove is a fix you will re-break.
5. **The unbalanced/multi-phase gap is real but out of scope for a v1.1x arc.** Named, scoped,
   deferred to its own plan rather than folded into a release with five other things.
6. **The MCP fix is a single dedicated worker thread, not a bare lock.** A lock restores
   exclusivity but leaves the engine entered from arbitrary pool threads, which the CI segfault
   shows is independently unsafe. One long-lived owning thread fixes both and costs the same.
7. **CI being red is treated as the top of the sequence, not as context.** An unattended review
   could reasonably have filed it as an observation; it is instead v1.17.1, because every other
   recommendation here assumes a suite that can tell you when you break something.
8. **This brief does not re-litigate the 2026-07-25 plan's six shipped phases.** They were
   verified as landed (registry present and consumed by four consumers, `write_run_provenance`
   choke point present with its introspection test, `simple_payback` correct, `MIN_SHARED_BUSES`
   gate present). Where a fix stopped short — §1.6 (registry not reaching stochastic), §1.11
   (`MIN_SHARED_BUSES=1`, loading count ungated) — that is noted as a continuation, not a
   contradiction.
