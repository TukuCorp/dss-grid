"""The run driver: one module that turns a resolved study into a Run directory.

Before this module existed, three modules each re-implemented "run a hosting-
capacity sweep and write the results out" — ``cli.hca`` (152 lines),
``studies.run_study``, and ``agent._tool_sweep_hosting_capacity`` — and they
had already drifted. The agent tool called ``sweep(master, pens)`` with
library-default thresholds regardless of the study config, hard-coded its own
penetration ladder, and wrote no provenance at all: ``grep -c
write_run_provenance src/dss_grid/agent.py`` returned 0 against 11 in
``cli.py``, so every agent- and MCP-driven run was unprovenanced.

``tests/test_agent_registry_parity.py`` could not catch that. It checks the
tool count and the shape of the derived schemas — parity of *runs* was not
expressible, because no module owned a run. It does now: a run is
``HcaRun(...).execute()``, and the CLI, the study driver, and the agent tool
all go through it. The CLI parses flags, the agent tool marshals JSON, and
neither orchestrates.

Adding an analysis kind means adding a run module here, not a fourth copy of
the orchestration in whichever caller needs it first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dss_grid import criteria
from dss_grid.criteria import Screen


@dataclass(frozen=True)
class RunResult:
    """What a run produced: where it wrote, and the headline numbers.

    Returned instead of printed, so the CLI can render a table, the agent tool
    can serialise JSON, and a test can assert on the numbers — all from the
    same execution.
    """

    run_dir: Path
    samples: list[Any]
    hc_sg_pct: float
    hc_of_pct: float
    binding_criterion_sg: str
    binding_criterion_of: str
    hc_sg_by_scenario: dict[str, float]
    hc_of_by_scenario: dict[str, float]
    csv_path: Path


@dataclass(frozen=True)
class HcaRun:
    """One PV hosting-capacity sweep, from resolved inputs to a Run directory.

    The interface is the inputs a run needs and nothing else: the feeder, where
    to write, the penetration ladder, the :class:`~dss_grid.criteria.Screen` to
    evaluate against, the operating scenarios, and an optional solve cache.
    Everything a run *does* — sweep, provenance, CSV, headline metrics — is
    implementation.

    ``penetrations_pct``/``scenarios``/``screen`` all default to the library
    defaults when ``None``, so a caller that has no study config still produces
    a fully-provenanced run rather than a silently different one.
    """

    master_file: Path
    output_dir: Path
    penetrations_pct: list[float] | None = None
    screen: Screen | None = None
    scenarios: list[dict[str, Any]] | None = None
    cache: Any | None = None
    #: Recorded in the manifest so ``runs diff`` sees a config-file edit.
    study_config_path: Path | None = None
    extra_config: dict[str, Any] = field(default_factory=dict)

    def execute(self) -> RunResult:
        """Run the sweep, write provenance and the CSV, and return the metrics."""
        from dss_grid.hosting_capacity import (
            binding_criterion_of,
            binding_criterion_sg,
            hosting_capacity_of,
            hosting_capacity_of_by_scenario,
            hosting_capacity_sg,
            hosting_capacity_sg_by_scenario,
            sweep,
        )
        from dss_grid.reporting.csv import write_hca_csv
        from dss_grid.run_context import write_run_provenance

        master_file = Path(self.master_file)
        output_dir = Path(self.output_dir)
        penetrations = (
            list(self.penetrations_pct)
            if self.penetrations_pct is not None
            else criteria.default_penetrations_pct()
        )
        scenarios = (
            [dict(sc) for sc in self.scenarios]
            if self.scenarios is not None
            else criteria.default_scenarios()
        )
        screen = self.screen if self.screen is not None else Screen.defaults()

        samples = sweep(
            master_file,
            penetrations,
            scenarios=scenarios,
            screen=screen,
            cache=self.cache,
        )

        # Provenance is part of a run, not an optional extra a caller may skip.
        write_run_provenance(
            output_dir,
            command="hca",
            master_file=master_file,
            scenarios=scenarios,
            config={
                "sweep": penetrations,
                **screen.as_cache_params(),
                "cache_enabled": self.cache is not None,
                **(
                    {"study_config": str(self.study_config_path)}
                    if self.study_config_path
                    else {}
                ),
                **self.extra_config,
            },
        )
        csv_path = write_hca_csv(output_dir, samples)

        return RunResult(
            run_dir=output_dir,
            samples=samples,
            hc_sg_pct=hosting_capacity_sg(samples),
            hc_of_pct=hosting_capacity_of(samples),
            binding_criterion_sg=binding_criterion_sg(samples),
            binding_criterion_of=binding_criterion_of(samples),
            hc_sg_by_scenario=hosting_capacity_sg_by_scenario(samples),
            hc_of_by_scenario=hosting_capacity_of_by_scenario(samples),
            csv_path=csv_path,
        )
