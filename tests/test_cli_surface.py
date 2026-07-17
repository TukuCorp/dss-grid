"""Drift guard: the README's documented CLI command count must match reality.

Prevents the README from silently going stale as commands are added (as
happened before this test existed — the README said "16 subcommands" while
`dss-grid protection` shipped as the 17th with no doc update in the same
commit).
"""

from __future__ import annotations

import re
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"


def test_readme_command_count_matches_registered_commands() -> None:
    from dss_grid.cli import app

    match = re.search(r"The CLI exposes (\d+) subcommands", README.read_text(encoding="utf-8"))
    assert match, "README is missing the 'The CLI exposes N subcommands' line"
    documented_count = int(match.group(1))
    assert documented_count == len(app.registered_commands)
