# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

[1.0.0]: https://github.com/tah-allotrope/dss-grid/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/tah-allotrope/dss-grid/releases/tag/v0.1.0
