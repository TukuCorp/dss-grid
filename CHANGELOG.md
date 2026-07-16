# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.5.0] - 2026-07-16

### Added
- **Real solar/load profile ingestion** (`dss_grid.profiles`): `dss-grid tea` now accepts
  `--load-profile PATH` (a CSV with a `kw` column) and `--pv-profile PATH` (a JSON list of
  per-unit AC values, matching the PVWatts cache format), either a 24-value day shape or a
  longer series (e.g. 8760 hourly values) that is resampled to a representative day
  (`resample_8760_to_24`) — so the techno-economic analysis can run on a real measured load
  and/or a real solar resource shape instead of the synthetic flat-load / PV-bell defaults
- **Offline-cached PVWatts v8 solar profile** (`pvwatts_pv_profile`): reads a cached 8760
  per-unit AC profile, or fetches and caches one when an API key is supplied; raises
  `ProfileCacheMissing` otherwise (no network calls in tests or default runs)
- **Documented industrial load archetype** (`industrial_load_shape_24`) and an
  energy-conserving daily shaping helper (`shape_daily_load`) for building a realistic
  24-h load day from a single mean-load figure
- **`solve_timeseries` now accepts custom `load_shape`/`pv_shape`** (validated against
  `n_steps`), and `solver.synthetic_load_shape`/`synthetic_pv_shape` are now public, so QSTS
  can also be driven by the same real profiles used in TEA
- Committed hermetic fixtures `tests/fixtures/profiles/{pv_8760_sample.json,load_8760_sample.csv}`
  for offline profile tests

### Notes
- Default behavior (no `--load-profile`/`--pv-profile` supplied) is byte-for-byte unchanged;
  the mini-feeder golden regression passes unmodified

## [1.4.0] - 2026-07-16

### Added
- **Typed result + provenance layer** (`dss_grid.results`): every `dss-grid study` run now
  writes `manifest.json` (schema version, `dss-grid` version, git commit, SHA-256 hashes of every
  input `.dss` file, resolved config) and typed `*.json` result envelopes
  (`hosting_capacity.json`, `snapshot.json`) beside the existing CSVs — machine-truth alongside
  the human-readable outputs, with zero changes to any existing CSV or JSON
- **`dss-grid validate`** (`dss_grid.validation`): measures replication agreement against a
  partner snapshot directory — per-bus voltage RMSE/max-abs-error, violation-set Jaccard
  agreement, transformer/line loading error, and summary-loss relative error — writing
  `validation.json` + `VALIDATION.md` and exiting non-zero on tolerance failure
- **Committed UDICO validation fingerprint** (`tests/fixtures/validation/udico_fingerprint.json`):
  a license-safe snapshot (agreement metrics + partner-file SHA-256 hashes, never partner data)
  that CI regression-guards whenever the proprietary `ref/` tree is present locally; measured
  agreement against feeder 475 is machine-epsilon (voltage RMSE/max-abs-error and loading errors
  all round to `0.0` at 6 decimal places, violation-set Jaccard `1.0`)
- **README "Validation" section** documenting `dss-grid validate` and the fingerprint mechanism

## [1.1.0] - 2026-07-11

### Added
- **PV (kW) column** in `hosting_capacity.csv`: `HCSample` now carries the actual installed PV
  size (summed `PVSystem.Pmpp`) alongside the existing PV-penetration-percent column
- **Second example feeder** (`examples/feeder-4160/`, 4.16/0.48 kV, 60 Hz) and
  `examples/study-4160.yaml`, proving the unified study driver generalizes beyond the UDICO
  22 kV / 50 Hz feeder, including a non-default `voltage_bases_kv`
- **REopt live-poll timeout**: `REoptClient` accepts `max_wait_seconds` (default 600s) and
  raises `TimeoutError` instead of polling forever against a stuck run
- **`slow` pytest marker** and a fast test tier (`pytest -m "not slow"`, ~14s) for the three
  OpenDSS-heavy modules (`test_phase6_crosscheck.py`, `test_phase8_charts.py`,
  `test_phase2_discover.py`)
- **`test-locked` CI job**: runs ruff/mypy/pytest against the committed `uv.lock` via
  `uv sync --frozen`, so the reproducibility story is actually exercised in CI (existing pip
  matrix job is unchanged)

### Fixed
- **`dss-grid study study.yaml` now honors its own config**: `StudyConfig.voltage`,
  `.loading`, and `.scenarios` were previously validated but silently ignored by `run_study`;
  they are now threaded into `analyze_snapshot` and `sweep`
- **HCA results now flow into TEA**: the unified study previously ran the TEA sub-study without
  `from_run`, so it always used hard-coded 1,000 kW defaults instead of the HCA/private-wire
  results computed earlier in the same run
- **Percent-as-kW bug**: `read_run_inputs` fed the *PV penetration percentage* into REopt's
  `PV.max_kw` (a kilowatt field); it now prefers the new `PV (kW)` column, with a fallback for
  run directories produced by older versions
- **`HCSample.pct_losses` renamed to `losses_kw`**: the field always held kilowatts, never a
  percentage
- **`run_private_wire_study` voltage bases**: now threads `voltage_bases_kv` (from
  `PrivateWireConfig`) instead of hard-coding `[22.0, 0.4]`
- **`run_study` hosting-capacity metric**: now records the ICA-SG/ICA-OF operating-envelope
  pair (`hc_sg_pct`, `hc_of_pct`) in `run_meta.json` instead of computing and discarding the
  legacy single-number `hosting_capacity()`
- **mypy `python_version`** bumped to `3.12` so mypy can parse dependency stubs (numpy) that
  use newer syntax; runtime 3.11 compatibility remains enforced by the CI pytest matrix
- **Repo hygiene**: removed orchestrated-run droppings (`.oc_cmd.sh`, `phase3-5_cmd.txt`,
  `present/dss-grid-hosting-capacity.pptx.bak`) and ignored their patterns going forward

## [1.0.0] - 2026-07-09

### Added
- **Unified study driver** (`dss-grid study study.yaml`): single-command full study composing HCA, private-wire, and TEA from one validated config
- **StudyConfig** Pydantic model for unified configuration
- **Library-level study functions** (`run_tea_study`, `run_private_wire_study`, `run_study`) separating orchestration from CLI
- **Configurable voltage bases**: `voltage_bases_kv` field in `PrivateWireConfig` (default `[22.0, 0.4]`)
- **TEA integration**: agent narration wired into deterministic scripted plan
- **TEA deck slides**: 4-slide addendum (metrics, breakeven, tornado) via `present/append_tea_slides.py`
- **TEA chart PNGs**: `tea_metrics.png`, `tea_breakeven.png`, `tea_tornado.png`

### Changed
- **Thin CLI**: `tea` and `private_wire` commands now call library functions instead of embedding orchestration
- **Reporting subpackage**: `reporter.py` decomposed into `reporting/` subpackage (csv.py, figures.py, narrative.py, study.py, meta.py) with stable re-export façade
- **Model IDs refreshed**: `DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"`, `DEFAULT_OPENAI_MODEL = "gpt-4o-mini"`
- **README updated**: Quick Start lists all 14 CLI commands with examples

### Fixed
- **Far-case private wire**: replaced `NotImplementedError` stub with lumped 110/22 kV Thevenin equivalent (350 MVA, X/R=9)
- **Stale test updated**: `test_build_private_wire_far_dispatches_far_builder` now asserts correct behavior
- **Golden regression**: end-to-end test on mini feeder pins numeric outputs

## [0.1.0] - 2026-05-30

### Added
- Initial feature-complete v1: all seven plan phases
- Snapshot violation analysis + multi-feeder discovery + parallel solve
- PV hosting-capacity sweep (locational exact)
- Study-grade time-series (QSTS) + operating-envelope criteria
- Interactive Plotly dashboard + markdown narrative + study report
- Provider-agnostic agent (deterministic / Claude / OpenAI-compatible)
- Independent pandapower power-flow cross-check
- PowerPoint deck builder with template-based slides
- REopt TEA integration (fixture replay, 4 scenarios, breakeven sweep, tornado)
- Private-wire DPPA/BESS analysis (near + far cases)
- CI on Python 3.11/3.12, ruff + mypy clean, 171 tests passing

[1.5.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.1.0...v1.4.0
[1.1.0]: https://github.com/tah-allotrope/dss-grid/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/tah-allotrope/dss-grid/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/tah-allotrope/dss-grid/releases/tag/v0.1.0
