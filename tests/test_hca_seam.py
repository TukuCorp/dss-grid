"""Static guards for the candidate-4 seam: the typed bundle is the interface,
the CSV is the adapter.

- ``write_hca_csv`` may only be called from its own module and from
  ``RunArtifacts.put_hca`` (the single writer). Any new direct writer would
  reopen the dual-write divergence this change closes.
- The headline readers (study + narrative reports) must cross the typed seam
  (``RunArtifacts.get_hca``), never derive headlines from CSV strings.
"""

from __future__ import annotations

from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "dss_grid"


def _lines_with(path: Path, literal: str) -> list[int]:
    return [
        i
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if literal in line
    ]


def test_hca_csv_has_no_direct_writers_outside_adapter() -> None:
    hits: dict[str, list[int]] = {}
    for path in SRC.rglob("*.py"):
        lines = _lines_with(path, "write_hca_csv(")
        if lines:
            hits[path.name] = lines
    allowed = {"csv.py", "run_artifacts.py"}
    rogue = {name: lines for name, lines in hits.items() if name not in allowed}
    assert not rogue, f"direct write_hca_csv writers outside the adapter: {rogue}"


def test_headline_readers_cross_typed_seam() -> None:
    for module in ("study.py", "narrative.py"):
        text = (SRC / "reporting" / module).read_text(encoding="utf-8")
        assert "get_hca()" in text, (
            f"reporting/{module} must read headlines via RunArtifacts.get_hca"
        )
