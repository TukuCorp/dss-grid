"""Contract tests for scripts/check_version_tag.py (PHASE-02).

The script is standard-library-only and lives outside ``src/``, so it is
loaded by path. ``main()`` behaviors (mismatch exit 1, escape-hatch exit 0,
no-tag exit 1) are exercised for real at the repo root by the PHASE-02
release sequence itself — before the ``v1.22.0`` tag exists the script must
exit 1 naming both values — so these tests pin the pure functions.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_version_tag.py"


def _load_module() -> Any:
    spec = importlib.util.spec_from_file_location("check_version_tag", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_read_pyproject_version_reads_version(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[project]\nname = "x"\nversion = "9.9.9"\n', encoding="utf-8"
    )
    assert _load_module().read_pyproject_version(pyproject) == "9.9.9"


def test_read_pyproject_version_without_project_table_raises(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[tool.other]\nkey = 1\n", encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        _load_module().read_pyproject_version(pyproject)
    assert excinfo.value.code == 2


def test_read_pyproject_version_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        _load_module().read_pyproject_version(tmp_path / "nope.toml")
    assert excinfo.value.code == 2
