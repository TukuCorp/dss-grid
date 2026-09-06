"""PHASE-05: ``hosting_capacity`` package export parity (pure move, DEC-003).

The ``hosting_capacity.py`` -> ``hosting_capacity/`` split must move code
without changing behaviour. These tests pin the package's public surface:
the exact export set (captured pre-split in the golden JSON), the
``protection_report`` re-export, the OpenDSS-free import, and the
spawn-picklable ``LocationalJob`` module path.
"""

from __future__ import annotations

import inspect
import json
import subprocess
import sys
import types
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "golden" / "hosting_capacity_exports.json"


def _export_set(mod: types.ModuleType) -> list[str]:
    """Non-dunder, non-module attributes — submodule imports inevitably add
    module attributes to a package, and the pre-split module carried the
    ``criteria``/``math`` module attributes, so modules are excluded on both
    sides (covered by ``test_module_attrs_preserved`` instead)."""
    return sorted(
        n
        for n in dir(mod)
        if not n.startswith("__") and not isinstance(getattr(mod, n, None), types.ModuleType)
    )


def test_export_set_matches_golden() -> None:
    import dss_grid.hosting_capacity as hc

    assert _export_set(hc) == json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_module_attrs_preserved() -> None:
    import math

    import dss_grid.hosting_capacity as hc
    from dss_grid import criteria

    assert hc.criteria is criteria
    assert hc.math is math
    assert inspect.ismodule(hc.placement)
    assert inspect.ismodule(hc.aggregate)
    assert inspect.ismodule(hc.locational)
    assert inspect.ismodule(hc.comparisons)
    # `hc.sweep` is the sweep *function* (backward compat wins the attribute;
    # the submodule stays reachable via sys.modules and direct from-imports).
    assert hc.sweep.__module__ == "dss_grid.hosting_capacity.sweep"
    assert inspect.ismodule(sys.modules["dss_grid.hosting_capacity.sweep"])

def test_protection_report_resolves() -> None:
    from dss_grid.hosting_capacity import protection_report
    from dss_grid.protection import protection_report as direct

    assert protection_report is direct


def test_import_leaves_opendssdirect_out() -> None:
    root = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        [sys.executable, "-c", "import sys, dss_grid.hosting_capacity; print('opendssdirect' in sys.modules)"],
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "False"


def test_locational_job_pickle_round_trip() -> None:
    import pickle

    from dss_grid.hosting_capacity import LocationalJob

    assert LocationalJob.__module__ == "dss_grid.hosting_capacity.locational"
    job = LocationalJob(
        master_file="m.dss",
        bus="b1",
        kv=12.47,
        phases=3,
        hi=10000.0,
        tol_kva=1.0,
        feeder="f",
        cache_dir=None,
    )
    assert pickle.loads(pickle.dumps(job)) == job
