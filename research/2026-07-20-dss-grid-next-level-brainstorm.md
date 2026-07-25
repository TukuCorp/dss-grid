# dss-grid — Next-Level Brainstorm

**Date:** 2026-07-20
**Author:** Claude (unattended architecture review)
**Repo state:** `main` @ `89e7020`, tag `v1.11.0`, working tree clean
**Prior art (read in full before writing this):**
`research/2026-07-05_task3-tea-reopt-integration-brainstorm.md`,
`research/2026-07-09-dss-grid-next-level-brainstorm.md`,
`research/2026-07-11-dss-grid-post-v1-brainstorm.md`,
`research/2026-07-15-dss-grid-next-frontier-brainstorm.md`,
`research/2026-07-17-dss-grid-next-moves-brainstorm.md` and the plans/reports they spawned.

## 0. TL;DR

Every phase of the 2026-07-17 execution plan shipped (v1.6.0 → v1.11.0): protection is a real
PV-aware criterion, stochastic HC + a solve cache exist, the run registry works, the agent/MCP
tool registry has full parity (15 tools), smart inverters and losses are in, and distribution
polish (deck, release workflow, docs site) landed. **The credibility arc that the last five
brainstorms were building toward is now essentially complete.** This review found:

1. **Three items explicitly flagged "pending" in earlier reports are still open** and are the
   cheapest, highest-credibility next moves: the real-site PVWatts cache (§1.1), QSTS-level
   validation (§1.2), and Monte-Carlo TEA (§1.3). None require new architecture — they exercise
   machinery that already exists.
2. **`hosting_capacity.py` has grown into a 1,238-line, 9-responsibility module** — the single
   biggest code-health risk in the repo now that the feature backlog is drained. (§2.1)
3. **CI installs `pytest-cov` but never uses it** — there is no coverage number anywhere, so
   "well-tested" (273 tests) is a headcount claim, not a measured one. (§2.2)
4. **No dependency-vulnerability scanning** (no Dependabot, no `pip-audit`/`uv audit` CI step) —
   the project ships REopt/PVWatts network clients and an MCP server that will run inside other
   people's agent hosts; this is worth closing before "distribution" becomes real usage. (§2.3)
5. **The MCP server is stdio-only** and the deliverable is still fundamentally a CLI + files —
   there is no way for a non-technical stakeholder (the actual audience of a TEA/HCA study) to
   open a run's results without cloning the repo and reading CSVs. A thin read-only viewer is the
   highest-leverage *new* capability, not just polish. (§3.1)
6. **Every economic and regulatory assumption is Vietnam/UDICO-specific and lightly load-bearing**
   — `voltage_bases_kv` defaults to `[22.0, 0.4]`, the TEA tariff schedule is EVN Decision
   1279/QD-BCT, and the only feeders in the repo are the UDICO one (gitignored) plus one synthetic
   4.16 kV example. There is no IEEE benchmark feeder (13/34/123-bus) to demonstrate the tool
   against a standard the power-systems community already trusts. This matters if the goal is
   "this is a general open-source HCA tool" rather than "this is the UDICO replication tool."
   (§4.1)
7. **The engineering physics still has real, named gaps**: everything is positive-sequence /
   balanced (no per-phase unbalance, no neutral/grounding analysis), protection stops at
   fault-current magnitude (no relay time-current coordination), and there's no multi-year load
   growth or capacity-expansion planning despite `plans/2026-06-16-capacity-expansion-tea-plan.md`
   existing in the repo (worth checking whether it was ever executed — grep shows no
   `capacity_expansion` symbol in `src/`, so it appears to be a planned-but-dropped scope). (§4.2)

Guiding principle, continuing the last five briefs: **the tool now has enough physics and
provenance depth that the next unlock is trust from an outside reader** — either a fresh engineer
validating the physics against a known benchmark, or a client opening a report without a terminal.

---

## 1. Priority 1 — close three explicitly "pending" items (cheap, already-scoped)

These were each *scoped and deferred*, not discovered here — closing them is the lowest-risk,
highest-credibility work available, because the machinery for all three already exists and is
tested.

### 1.1 Commit a real-site PVWatts cache for `examples/study.yaml`

Flagged pending in CHANGELOG v1.11.0. `profiles.pvwatts_pv_profile` already fetches-and-caches a
per-unit 8760 AC profile when `PVWATTS_API_KEY` is set; no cache exists in the repo, so
`examples/study.yaml`'s "default documented study" still runs on the synthetic PV-bell shape, not
a real solar resource. **Action:** fetch Nhơn Trạch (~10.72°N, 106.95°E — confirm against the
partner single-line diagram before fetching, per the 2026-07-17 brief's own caveat), commit the
JSON under `tests/fixtures/profiles/` or a new `examples/` cache location, and wire
`examples/study.yaml` to reference it via `--pv-profile`. Effort: ~1 hour once an API key is
available (this is credential-gated, not effort-gated — flag to the user that a `PVWATTS_API_KEY`
is the only blocker).

### 1.2 QSTS-level validation against partner timeseries

Flagged in the 2026-07-17 brief (§3.3) and still unimplemented — `dss_grid.validation` and
`tests/test_validation.py` only compare snapshot CSVs. The partner's
`run_opendss_analysys.py` also produced peak-day/timeseries outputs; a per-hour voltage RMSE
across the 24-step day against the partner's timeseries CSVs would extend the "measured
replication" claim from a single operating point to the full daily cycle, which is the more
scientifically defensible claim (a snapshot can agree by coincidence at one loading level; 24
hours of agreement cannot). **Action:** add `validate_timeseries(...)` mirroring the existing
`validate(...)` shape (RMSE/max-abs-error per hour, aggregate Jaccard on violations across the
day), a `dss-grid validate --timeseries` flag, and extend both fingerprint files
(`udico_fingerprint.json`/`_477.json`) with the new metrics. Effort: medium (a day) — the pattern
is a direct extension of existing code, gated on partner `ref/` data being present locally (same
as today's snapshot validation).

### 1.3 Monte-Carlo TEA

Flagged in the 2026-07-17 brief (§5.4), still absent (`grep` confirms no `n_trials`/stochastic
logic in `tea.py`). The tornado sensitivity in `tea.py` is one-factor-at-a-time; PHASE-05's
solve-cache + Monte-Carlo trial pattern from `hosting_capacity.stochastic_hosting_capacity` is a
direct template. Sample FX rate, tariff escalation, capex, and discount rate from documented
ranges (the same ranges already implicit in the tornado's swept bounds) → NPV/IRR distributions
with P10/P50/P90, reported the same way `stochastic.json` is today. This is the most valuable new
BESS/DPPA decision-support number for a client (an IRR point estimate invites false precision; an
IRR *distribution* is what a real investment committee asks for). Effort: medium — reuses
`SolveCache`-style memoization is unnecessary here (REopt requests are already disk-cached by
`request_hash`), so it's mostly `n_trials` orchestration + percentile reporting, following the
`stochastic_hosting_capacity` code shape almost line-for-line.

---

## 2. Priority 2 — code health, now that the feature backlog is drained

With six execution plans shipped back-to-back, this is the first natural pause point to spend a
cycle on maintainability before the next feature wave makes it more expensive.

### 2.1 Split `hosting_capacity.py` (1,238 lines, ~30 top-level functions, 9 distinct concerns)

It is by a wide margin the largest module (next is `cli.py` at 857, then `agent.py` at 828) and
mixes: PV/BESS placement primitives, the core `sweep()` binding-criteria engine, protection
reporting, exact/coarse-scan HC search, locational (per-bus, multiprocess) HC, stochastic
Monte-Carlo HC, load-side HC, controls comparison, smart-inverter comparison, and sensitivity
sweeps. None of this is wrong — it's the natural result of six plans each adding "one more HC
mode" to the file that already had HC modes — but it is now the file most likely to produce a
confusing diff or a merge conflict on the next phase. **Recommended split** (mirroring the
`reporting/` subpackage precedent already set in this repo — `reporter.py` → `reporting/{csv,
figures, narrative, study, meta}.py` in v1.0.0):

```
hosting_capacity/
├── __init__.py        # re-export façade — zero call-site changes, same pattern as reporting/
├── placement.py        # place_pv_at_bus, place_bess_at_bus, _synthesize_*, _issue_inverter_control_commands
├── sweep.py             # sweep(), HCSample, binding_criterion, hosting_capacity_sg/of
├── locational.py        # exact_hosting_capacity, candidate_buses, locational_hosting_capacity, _coarse_scan
├── stochastic.py         # stochastic_hosting_capacity, StochasticHCResult, _percentiles_10_50_90
├── load.py               # load_sweep, load_hosting_capacity, _synthesize_load
├── comparisons.py        # controls_comparison, smart_inverter_comparison, sensitivity_sweep
└── protection.py-bridge  # protection_report (or fold into src/dss_grid/protection.py, which already exists)
```

This is a pure refactor (no behavior change), so it's a good candidate for a Red/Green-free,
test-gated mechanical move: run the full suite before and after, diff nothing but import paths.
Effort: medium (a day), and it should happen *before* the next physics feature (§4.2) adds another
few hundred lines to the same file.

### 2.2 Wire up `pytest-cov` in CI and set a floor

`pytest-cov>=5.0` is a declared dev dependency but `pytest -q` in both CI jobs never passes
`--cov`. With 273 tests across 55 files, there's almost certainly good real coverage — but nobody
can currently say what it is, and a future contributor could add a whole untested code path (e.g.
a new CLI command with no `test_cli_errors.py` case) without any signal. **Action:** add
`--cov=dss_grid --cov-report=term-missing` to the `test` job, publish the number (a badge or just
a CI log line — no need for Codecov/coveralls infrastructure), and consider a soft floor (e.g.
`--cov-fail-under=80`) once the current number is known, so it can only go up. Effort: small (an
hour, plus whatever the first real number requires to reach a chosen floor).

### 2.3 Dependency vulnerability scanning

No Dependabot config, no `pip-audit`/`uv audit`/`safety` CI step. This project now ships two
things that make this matter more than it would for a pure analysis script: (a) an MCP server
(`dss-grid mcp`) that other people's agent hosts will `pip install` and run with stdio access, and
(b) live network clients (`reopt_client.py`, `profiles.py`) that hit external APIs with a user's
key. Neither is exotic risk, but "agentic tool other people install and point an API key at"
crosses the threshold where a supply-chain scan is standard practice, not paranoia. **Action:**
enable GitHub's Dependabot for `pyproject.toml`/`uv.lock` (a one-file `.github/dependabot.yml`,
zero code), and optionally add a `uv run pip-audit` (or `uvx pip-audit`) step to CI. Effort:
trivial (Dependabot config) to small (CI step).

---

## 3. Priority 3 — the study needs a surface a non-CLI person can open

### 3.1 Read-only web viewer over `runs/`

This has been "last, but unblocked" in every brief since 2026-07-17 (§5.5 there), and it's time to
promote it: everything it needs now exists — typed JSON result envelopes (`results.py`,
v1.4.0), `manifest.json` provenance, the run registry (`runs_registry.scan_runs`/`diff_runs`,
v1.8.0), and Plotly HTML dashboards already produced per-run. What's still missing is a *single
entry point* that lists runs and lets someone click into one, instead of navigating a filesystem.
A client, an internal reviewer, or a future teammate currently has to `dss-grid runs list runs`
from a terminal and then open individual HTML/markdown files by path — there is no page that says
"here are the studies, here is what each one found."

**Recommended shape** (thin, read-only, no new solve capability — deliberately conservative):
a small FastAPI (or even a static-site generator, since every input is already a file — this
could plausibly be a `dss-grid runs export-site runs/ --output-dir site/` that writes static HTML
with zero server, using the existing `reporting/study.py` Jinja templates as a base) that:
- lists runs via `scan_runs()` with headline HC/NPV/validation-pass columns (i.e., productionizes
  `runs list`'s table as a webpage instead of a terminal table);
- links each row to its existing `STUDY_REPORT.md` (rendered) and Plotly dashboard;
- surfaces `runs diff`'s "same inputs, different results" flag visually.

A static-export approach is worth strongly preferring over a live server: it has zero new attack
surface, zero new deployment story, and can be dropped straight into GitHub Pages or emailed as a
zip — consistent with this project's existing bias toward files-over-services (manifest.json,
CSV/JSON envelopes, the deck builder). Effort: medium-large (this is the biggest single item in
this brief) but high leverage — it's the difference between "an analyst's tool" and "something you
can hand to a client."

### 3.2 MCP over a network transport, not just stdio

`dss-grid mcp` is stdio-only, which works for Claude Code/Desktop on the same machine as the
model, but not for a remotely-hosted agent or a shared team deployment. The `mcp` Python SDK
supports Streamable HTTP; adding `dss-grid mcp --transport http --port PORT` alongside the
existing stdio default would let the same 15-tool registry be reachable from a hosted agent
without requiring the tool to be installed next to the LLM. Sequence after §3.1, since a hosted
MCP server implies auth/exposure questions (at minimum: don't bind `0.0.0.0` by default, document
that solves execute arbitrary-ish OpenDSS models supplied by the caller) that a purely local stdio
tool never had to answer. Effort: small-medium for the transport itself; the auth/exposure
question is a design decision, not a coding task — default to loopback-only and let the user
opt into wider binding explicitly.

---

## 4. Priority 4 — physics and generalization depth

### 4.1 Benchmark against a standard IEEE test feeder (13-bus or 34-bus)

The only feeders exercised end-to-end are the UDICO 22 kV model (proprietary, gitignored — most
readers can never run it) and one synthetic 4.16 kV example added in v1.1.0 to prove
generalization. Neither is a feeder the wider power-systems community can independently check
against a known-good answer. The **IEEE 13-bus** (unbalanced, short, standard) or **34-bus**
(long, lightly loaded, standard) test feeders are the de facto benchmark every OpenDSS-adjacent
tool gets validated against, and OpenDSS itself ships reference `.dss` files for them (they're
in `opendssdirect.py`'s upstream test corpus / freely republishable EPRI examples — worth
confirming license terms before committing, but they are standardly used exactly this way across
the field). Committing an IEEE 13-bus example plus a `dss-grid crosscheck`/`validate`-style
comparison against published reference results would let an outside reviewer (a hiring manager,
a grid-planning engineer evaluating the tool, a contributor) verify correctness without ever
touching UDICO data. This is the credibility move for readers who aren't Allotrope/NREL/UDICO
stakeholders — i.e., it's what turns "replication of a specific partner deliverable" into
"general-purpose open-source HCA tool with public paper trail." Effort: medium (a day or two,
mostly around obtaining/verifying published reference results to diff against).

### 4.2 Named physics gaps worth being explicit about (whether or not addressed soon)

- **Balanced/positive-sequence only.** OpenDSS itself supports unbalanced multi-phase circuits and
  the UDICO model presumably has phase imbalance in reality; nothing in `checks.py`/
  `hosting_capacity.py` reports per-phase voltage deviation or neutral current — everything reads
  as a single aggregate. A "phase imbalance" check (max phase-to-phase voltage/current spread) is
  a bounded, well-specified addition using data OpenDSS already exposes.
  `plans/2026-06-16-operating-envelope-criteria-plan.md` may be worth re-reading for whether this
  was scoped and dropped.
- **Protection is fault-current magnitude only, not coordination.** `dss_grid.protection` compares
  baseline vs PV-scaled fault current against a static interrupting rating. Real protection
  studies also check relay/fuse **time-current coordination** (does PV infeed shift the
  fault-clearing sequence so a downstream device no longer trips before an upstream one?) — a
  meaningfully deeper (and harder) study. Worth scoping explicitly as future work rather than
  letting "protection criterion" implicitly over-claim completeness.
- **`plans/2026-06-16-capacity-expansion-tea-plan.md` exists but has no corresponding `src/`
  symbols** (`grep -rn "capacity_expansion" src/` is empty). Either this scope was superseded by
  the TEA/private-wire work that did ship, or it's a dropped thread. Worth a five-minute check
  (read the plan, compare against what TEA/private-wire now cover) to close the loop — either mark
  it superseded in the plan's own status line, or revive it as a named future phase. Multi-year
  load growth (a load-growth-rate parameter feeding repeated HCA sweeps across a study horizon,
  flagging the year a feeder's HC is exhausted) is the natural "what does this look like in 2030"
  question a real utility client would ask next, and nothing in the current tool answers it.

### 4.3 Grid-upgrade deferral value in TEA

`activeContext.md`'s own "Scope decisions" section states: *"Economics are DER-versus-EVN-baseline
only. Grid-upgrade deferral value is excluded."* This was a deliberate, documented scope cut, not
an oversight — flagging it here only because it's the most commonly requested TEA extension in
real DER/BESS studies (the avoided-cost value of *not* needing a transformer/feeder upgrade
because storage or smart inverters raised hosting capacity) and the tool now computes both HC
uplift (§ smart inverters, stochastic HC) and TEA economics separately — connecting them (a
scenario's DER package's HC delta translated into an avoided-upgrade-cost line item) is a natural
next TEA scenario once bandwidth allows, not a new subsystem.

---

## 5. Smaller items worth batching into whichever release picks up §1–§2

- **PyPI publish remains manual** (`activeContext.md`/README document this as a deliberate choice,
  not an oversight — noted here only as a reminder it's a one-time decision to revisit if the
  package should get pip-installable-by-name for a non-technical audience someday).
- **No `Dockerfile`.** OpenDSS + pandapower have real native-dependency friction (`README.md`
  already flags "3.11–3.12 only, wheels don't cover 3.14"); a container would remove the "which
  Python do I have" question for a client trying to reproduce a study locally. Lower priority than
  §3.1 (a web viewer solves the same "let someone else see this" problem without asking them to
  run anything at all).
- **`present/slide-map.md` + the legacy template-based deck builder co-exist with the newer generic
  `dss-grid study --deck` builder** (`deck.py`, v1.11.0). Worth a follow-up check on whether the
  legacy `present/append_tea_slides.py` path is now fully subsumed — if so, note it as
  superseded/deprecated rather than leaving two deck-building code paths of unclear precedence.
- **CLI help/error taxonomy**: `test_cli_errors.py` exists (good), but with 20 top-level commands
  now, a quick audit of whether every command's error messages are actionable (path not found →
  suggests `dss-grid discover`, config validation error → points at the offending YAML key) would
  be a good low-effort UX pass given how much surface area has accumulated since v1.0.0.

---

## 6. Explicit assumptions adopted (unattended run — no questions asked)

1. **Scope of this brainstorm is analysis only** — no code was changed; the working tree was
   confirmed clean before and is left clean.
2. **Priority ordering assumes "credibility to an outside reader" is still the guiding principle**,
   consistent with every prior brief in this repo, rather than pivoting to a different goal (e.g.
   pure performance optimization or a UI redesign) that nothing in the repo's history signals.
3. **§4.1's IEEE 13/34-bus recommendation assumes standard EPRI/IEEE test-feeder data is safe to
   redistribute** the way every other open-source OpenDSS-adjacent project does; the executor
   should do a one-time license check (these are widely republished as public reference data, but
   worth confirming before committing files to a repo with an MIT license) rather than treating
   this brief as clearance to do so.
4. **§4.2's capacity-expansion plan status is flagged as "worth a five-minute check," not resolved
   here** — this brief does not have enough evidence to say definitively whether it was superseded
   or dropped, only that no matching code exists today.
5. Nothing in this review found a correctness bug, a failing test, or an unshipped/uncommitted
   change — unlike the 2026-07-17 review (which found in-flight PHASE-04 work sitting uncommitted),
   this repo's working tree and CI state are clean, so this brief is pure forward-looking
   brainstorm rather than partly a "finish what's started" triage.

## 7. Recommended immediate next step

Given the "cheapest + highest-credibility first" pattern every prior brief in this repo has
followed successfully: start with **§1.2 (QSTS validation)** and **§1.3 (Monte-Carlo TEA)** as a
single next execution plan (both are direct extensions of existing, tested patterns —
`validate()` and `stochastic_hosting_capacity()` respectively — with no new architecture), ship as
v1.12.0. Fold in **§2.2 (wire up `pytest-cov`)** and **§2.3 (Dependabot config)** as near-zero-cost
additions to the same release, matching how `.gitattributes` rode along with PHASE-01 in v1.6.0.
Treat **§2.1 (split `hosting_capacity.py`)** as its own plan immediately after, since it's a pure
refactor best done in isolation (clean diff, easy to verify nothing behavioral moved) rather than
mixed into a feature release. Then **§3.1 (static run-site export)** as the next major feature
arc — it's the largest single item here but also the one that changes who can use this tool
without becoming a second full plan cycle of physics work first.
