# dss-grid — Next-Moves Brainstorm

**Date:** 2026-07-17
**Author:** Claude (unattended architecture review)
**Repo state:** `main` @ `7f8c6e9` (v1.5.0) **plus uncommitted PHASE-04 work in the working tree**
**Prior art:**
- `research/2026-07-15-dss-grid-next-frontier-brainstorm.md` → `plans/2026-07-15-dss-grid-next-frontier-plan.md` (phases 01–03 **shipped** as v1.4.0/v1.5.0; PHASE-04 **in flight**; PHASE-05 pending)
- `plans/2026-07-11-post-v1-integrity-agent-mcp-fidelity-plan.md` phases 03–06 (**still unexecuted** — no v1.2.0/v1.3.0 tags exist; agent registry is still 4 tools, no `mcp_server.py`, no `InvControl` anywhere, no docs site)

---

## 0. TL;DR — the ordered move list

1. **Finish and ship PHASE-04 (protection criterion) — it is half-done and sitting uncommitted
   in the working tree.** Tasks 04-01..04-03 are implemented (verified in the diff); tasks
   04-04..04-09 are not. This is the single highest-priority item: uncommitted WIP is the
   riskiest state a repo can be in. (§1)
2. **Execute PHASE-05 (stochastic HC + solve cache) as already planned** → v1.7.0. (§2)
3. **Fix a real provenance defect found in this review: `manifest.json` input hashes are
   platform-dependent** because `.dss` fixtures lack `.gitattributes` normalization (CRLF on
   Windows, LF in CI ⇒ different SHA-256 for the same logical model). (§3.1 — small, ships with
   PHASE-04 or 05)
4. **Re-sequence and execute the stale 2026-07-11 backlog** (agent parity → MCP server →
   smart-inverter/losses → distribution polish) on a corrected version train (v1.8.0+, since its
   reserved v1.2/v1.3 numbers were consumed by the frontier plan). (§4)
5. **New frontier items enabled by what just shipped** — run registry/`runs diff` over
   `manifest.json`, validation breadth (feeder 477 + QSTS validation), folding
   validation/stochastic artifacts into the study report and deck, and (later) the interactive
   web surface over the typed JSON envelopes. (§5)
6. **Hygiene debt:** stale `activeContext.md` (still says v1.0.0), seven `.report_*.py`-style
   droppings in repo root, README `ditto` claim (advertised, never imported), README command
   count drift. (§6)

Guiding principle unchanged from the 2026-07-15 brief: **credibility before surface** — but the
credibility arc is now 80% done, so the balance shifts toward *finishing in-flight work, then
distribution* (MCP + agent parity + docs), which is where the tool starts getting used by people
other than its author.

---

## 1. Priority 1 — Land the in-flight PHASE-04 (protection as a real binding criterion)

**Observed state (verified against the working tree, 2026-07-17):**

| Task | Status | Evidence |
|---|---|---|
| 04-01 `flag_unknown` keyword in `check_fault_current_violations` | ✅ done | `git diff src/dss_grid/checks.py`; `tests/test_phase2_protection.py` updated |
| 04-02 `src/dss_grid/protection.py` | ✅ done (74 lines, matches plan signatures) | untracked file present |
| 04-03 `fault_study_in_place` in `solver.py` (+ `_collect_fault_currents` refactor, `finally` mode-restore) | ✅ done | `git diff src/dss_grid/solver.py` |
| 04-04 `sweep()` params + in-place fault study | ❌ **not done** | `hosting_capacity.py:233` still calls `fault_study(master_file, dss=dss)` (rebuilds the PV-free circuit) |
| 04-05 config threading (`protection_margin_pct`, `interrupting_ratings` on `StudyConfig`) | ❌ not done | no diff in `config.py`/`studies.py` |
| 04-06 `dss-grid protection` CLI + `write_protection_csv` | ❌ not done | 16 commands in `cli.py`, none named `protection` |
| 04-07 golden re-capture | ❌ not done | `tests/test_golden_mini_feeder.py` unmodified |
| 04-08 `tests/test_protection_criterion.py` | ❌ not done | file absent |
| 04-09 release v1.6.0 | ❌ not done | no tag |

**Recommendation:** resume exactly at TASK-04-04 following the plan's Spec §5 — the remaining
work is fully specified (function signatures, test specs, exit criteria) in
`plans/2026-07-15-dss-grid-next-frontier-plan.md` lines 553–663. Two cautions the executor must
honor:

- **CON-001 / RISK-04-01:** the golden mini-feeder HC currently binds at 0% *solely because* the
  protection stub flags every bus. Fixing the stub moves exactly two HC literals in
  `test_golden_mini_feeder.py`; if any *other* literal shifts, stop — that's a real regression.
- The already-implemented `checks.py` change (default `flag_unknown=False`) **silently changes
  `sweep()` behavior the moment it lands**, because `sweep` passes `ratings=None`. So the
  half-committed state is not shippable on its own: `n_protection_violations` would drop from
  "every bus" to 0 without the compensating golden re-capture. **Do not commit the current diff
  without finishing 04-04..04-07 in the same commit/release** (or the golden breaks and the
  changelog lies).

**Assumption adopted (unattended):** the in-flight work follows the existing plan rather than
being re-planned. Nothing in the diff contradicts the plan; it is a faithful partial execution.

---

## 2. Priority 2 — Execute PHASE-05 (stochastic HC + content-addressed solve cache)

Already fully specified (plan lines 665–741). No re-derivation needed. Two additions worth
folding in while there:

- **Reuse the cache under `sweep()` and `locational_hosting_capacity` too**, not just the
  stochastic path — the plan already allows this via the opt-in `cache:` keyword. The
  locational/per-bus map (`hca-map`) is the most solve-hungry existing command and gets the
  biggest wall-clock win.
- **Percentile bands belong in the study report** (see §5.3): a P10/P50/P90 HC statement is the
  EPRI-DRIVE-style credibility rung the deck currently lacks; don't leave it CLI-only.

---

## 3. Integrity findings from this review (new, not in prior briefs)

### 3.1 `manifest.json` input hashes are platform-dependent (CRLF vs LF) 🔴 fix cheap, fix now

`results.collect_input_files` + `sha256_file` hash the **checked-out bytes** of every `.dss`
file. The repo has no `.gitattributes`; git on this Windows host applies autocrlf (the
`LF will be replaced by CRLF` warnings appear on every diff). Consequence: the same committed
`tests/fixtures/mini/Master.dss` produces **different SHA-256 values on Windows checkouts vs
Linux CI**, so manifests are not comparable across machines — which is precisely the audit claim
the provenance layer exists to make. The UDICO fingerprint is *not* affected (`ref/` is
git-ignored, never normalized), but example/fixture models and any git-cloned customer model are.

**Fix (one small PR):** add a `.gitattributes` with `*.dss text eol=lf` (plus `*.csv`, `*.json`,
`*.yaml` normalization for fixtures), renormalize (`git add --renormalize .`), and note in
`results.py` that hashes are of on-disk bytes. Alternative (heavier, rejected): normalize line
endings inside `sha256_file` before hashing — that would make the hash lie about the actual
input bytes OpenDSS parsed.

### 3.2 Fingerprint covers feeder 475 only

`tests/fixtures/validation/udico_fingerprint.json` guards agreement on feeder **475**; feeder
**477** is solved in the partner reference too (the ref-gated pytest compares both). Author and
commit a second fingerprint for 477 next time work happens on the machine holding `ref/` —
near-zero effort, doubles the guarded surface.

### 3.3 Validation is snapshot-only

`dss-grid validate` proves the *snapshot* replication. The partner's `run_opendss_analysys.py`
also produced peak-day/timeseries outputs. A QSTS-level agreement metric (e.g. per-hour voltage
RMSE across the 24-step day against the partner's timeseries CSVs) would extend the "measured
replication" claim to the time domain. Medium effort; sequence after the backlog's smart-inverter
phase since that changes QSTS anyway.

---

## 4. Priority 3 — the stale 2026-07-11 backlog, re-sequenced

Still correct, still unexecuted, and now **its version numbers collide** (it reserved
v1.2.0/v1.3.0; the frontier plan shipped v1.4.0/v1.5.0 and will consume v1.6.0/v1.7.0).
**Adopted assumption:** renumber the backlog to v1.8.0+ rather than back-filling v1.2/v1.3 —
tags must stay monotonic with history.

Recommended order (unchanged logic, updated rationale):

1. **Agent tool-registry parity (4 → ~12 tools), now returning typed envelopes** → v1.8.0.
   This got *easier and better* since it was planned: PHASE-01's `dump_result_json` envelopes
   mean parity tools can return `json.load`-ed typed results instead of re-parsing CSVs — the
   exact synergy the 2026-07-15 brief predicted (§2 note). New tools should include the
   post-frontier capabilities too: `validate`, `protection`, `stochastic`, `tea` with profile
   args.
2. **`dss-grid mcp` stdio server bridging the registry** → v1.8.0. This is the distribution
   unlock: any MCP client (Claude Code/Desktop included) can drive full studies. The registry
   parity work is its prerequisite; ship together.
3. **Smart-inverter (IEEE 1547-2018 volt-var/volt-watt) HC uplift + losses criterion** → v1.9.0.
   Verified still absent (no `InvControl` match in `src/`). This is the last missing physics rung
   of the five NREL criteria and directly changes the headline HC numbers — after it lands,
   re-capture goldens and re-run the UDICO validation fingerprint check.
4. **Distribution polish: `study --deck`, release workflow, mkdocs site, root hygiene** → v1.9.x.

---

## 5. New frontier items (enabled by v1.4–v1.7 infrastructure)

### 5.1 Run registry: `dss-grid runs list` / `dss-grid runs diff A B` — cheap, high daily value

`runs/` already holds 14+ run directories, now with `manifest.json` + typed envelopes. A tiny
`runs` command group that (a) tabulates runs (command, date, git commit, model hash, headline
HC/NPV), and (b) diffs two runs — flagging *why* results differ (input hash changed? config
changed? dss-grid version changed? same-inputs-different-output = regression) — turns the
provenance layer from passive audit trail into an active tool. Est. ~150 LOC + tests. This is
the best effort-to-value item not in any existing plan.

### 5.2 Real-site PVWatts cache as a committed artifact

`profiles.py` supports cached PVWatts 8760s, but no cache for the actual site ships. One-time:
fetch Nhơn Trạch (≈10.72 N, 106.95 E) with a real API key, commit the per-unit JSON (it is
derived, license-safe data), and make `examples/study.yaml` reference it. Result: the *default
documented study* runs on the real solar resource — closing the "defensible NPV" loop that
PHASE-03 built machinery for but never exercised on real data.

### 5.3 Fold the new artifacts into the report + deck

The study report (`reporting/study.py`) and PPTX pipeline predate v1.4–v1.7. Add:
- a **Validation card** (voltage RMSE, Jaccard, pass/fail vs tolerances) sourced from
  `validation.json`;
- a **protection table/figure** (per-bus baseline vs at-penetration kA, ratings, flags) once
  PHASE-04 lands;
- a **P10/P50/P90 HC band figure** once PHASE-05 lands.
Reports are the client-facing surface; features that don't reach them don't exist for the
audience this project serves.

### 5.4 Monte-Carlo TEA (second-order, after PHASE-05)

The tornado sensitivity is one-at-a-time. PHASE-05's trial machinery + the profile layer make a
sampled TEA (draw FX, tariff escalation, capex, discount rate from documented ranges → NPV/IRR
distributions) a natural extension. Defer until stochastic HC proves the pattern.

### 5.5 Interactive web surface (F5) — still last, but now unblocked

Everything it needs (typed JSON results, manifests, run registry §5.1) will exist. A thin
read-only FastAPI/htmx or static-SPA viewer over `runs/` remains the right first cut. Sequence
after MCP: MCP serves the agent audience now; the web surface serves humans later.

---

## 6. Hygiene debt (batch into the next release commit)

- **`activeContext.md` is stale** (dated 2026-07-09, describes v1.0.0 as current; three releases
  behind). Per the repo's own CLAUDE.md convention it should reflect the live state — update at
  each release phase, or it's worse than absent.
- **Root droppings:** `.make_report.py`, `.probe.py`, `.xc.py`, `.report_phase{2..7}.py`,
  `.report_final.py` (all May 30) — already flagged 2026-07-15, still present. Move under
  `scripts/` or delete (they're one-shot report generators whose HTML outputs are committed).
- **README honesty:** `ditto` is advertised in the stack list but never imported nor a
  dependency — either implement ingestion or cut the bullet. README says "16 subcommands";
  after PHASE-04/05 it's 18 — consider a test asserting the documented count matches
  `len(app.registered_commands)` so it can't drift again.
- **`.gitattributes`** — see §3.1 (integrity, not just hygiene).
- **Line-ending noise in every diff** (`LF will be replaced by CRLF`) disappears with §3.1's fix.

---

## 7. Explicit assumptions adopted (unattended run — no questions asked)

1. **The uncommitted PHASE-04 work is intentional in-progress execution of the 2026-07-15 plan**
   and should be completed per that plan, not reverted or re-planned. (Diff content matches plan
   tasks 04-01..04-03 exactly.)
2. **Version-train conflict resolved by renumbering the 2026-07-11 backlog to v1.8.0+** (tags
   must stay monotonic; back-filling v1.2/v1.3 after v1.5.0 exists would corrupt ordering).
3. **No code was changed during this review** — the working tree was left exactly as found
   (including the uncommitted PHASE-04 diff), since analysis, not implementation, was requested.
4. The Nhơn Trạch coordinates in §5.2 are approximate; the executor should confirm the site
   lat/lon from the partner single-line diagram before fetching.

## 8. Recommended immediate next step

Resume **TASK-04-04** (`sweep()` integration of `fault_study_in_place` + protection params),
then 04-05 → 04-09, shipping everything currently in the working tree plus the remainder as one
coherent **v1.6.0** release with the golden re-capture in the same commit. Add the
`.gitattributes` fix (§3.1) to the same release. Then PHASE-05 → v1.7.0, then the renumbered
backlog starting with agent parity + MCP.
