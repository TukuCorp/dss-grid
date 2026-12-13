"""Every CSV a run writes must reach a reader — or declare why it does not.

Writers and readers used to hard-code file names independently, so a new
``write_*.csv`` could land with no report section and no figure ever reading
it back. This test scans ``src/dss_grid/**/*.py`` for quoted ``<name>.csv``
write targets and requires each to be either loaded by ``_read_run_csvs``
(``TABLE_KINDS``), rendered by a dedicated section renderer, or listed in
``_RAW_ONLY_OUTPUTS`` with a written reason. Any orphan fails naming it.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "dss_grid"

_CSV_LITERAL = re.compile(r"""["']([A-Za-z0-9_\-]+\.csv)["']""")

#: CSVs with a dedicated section renderer instead of a table slot: read back
#: directly from the run directory, never through ``_read_run_csvs``.
_DEDICATED_RENDER = frozenset({"protection.csv", "stochastic_hca.csv"})


def scan_csv_targets() -> set[str]:
    """Every quoted ``<name>.csv`` literal under ``src/dss_grid/``."""
    found: set[str] = set()
    for path in SRC.rglob("*.py"):
        found.update(_CSV_LITERAL.findall(path.read_text(encoding="utf-8")))
    return found


def find_orphans(extra_targets: tuple[str, ...] = ()) -> list[str]:
    """Write targets with no reader, no dedicated renderer, and no raw-only reason."""
    from dss_grid.reporting.csv import _RAW_ONLY_OUTPUTS
    from dss_grid.run_artifacts import ARTIFACTS, TABLE_KINDS

    readable = {
        ARTIFACTS[kind] for kind in TABLE_KINDS if ARTIFACTS[kind].endswith(".csv")
    }
    raw_only = set(_RAW_ONLY_OUTPUTS)
    targets = set(scan_csv_targets()) | set(extra_targets)
    return sorted(t for t in targets if t not in readable and t not in _DEDICATED_RENDER and t not in raw_only)


def test_no_orphan_csv_writers() -> None:
    orphans = find_orphans()
    assert not orphans, f"CSV write targets with no reader: {orphans}"


def test_raw_only_set_stays_exact() -> None:
    from dss_grid.reporting.csv import _RAW_ONLY_OUTPUTS

    assert set(_RAW_ONLY_OUTPUTS) == {
        "blown_fuses.csv",
        "de-energized_nodes.csv",
        "tea_cashflow.csv",
    }


def test_checker_catches_synthetic_orphan() -> None:
    assert find_orphans(extra_targets=("orphan.csv",)) == ["orphan.csv"]
