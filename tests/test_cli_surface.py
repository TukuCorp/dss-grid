"""Drift guard: the README's documented CLI command count must match reality.

Prevents the README from silently going stale as commands (or command
groups, e.g. ``dss-grid runs ...``) are added — as happened before this test
existed, when the README said "16 subcommands" while `dss-grid protection`
shipped as the 17th with no doc update in the same commit.
"""

from __future__ import annotations

import re
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"


def test_readme_command_count_matches_registered_commands() -> None:
    from dss_grid.cli import app

    text = README.read_text(encoding="utf-8")
    match = re.search(
        r"The CLI exposes (\d+) top-level subcommands plus (\d+) command group", text
    )
    assert match, (
        "README is missing the "
        "'The CLI exposes N top-level subcommands plus N command group' line"
    )
    documented_commands = int(match.group(1))
    documented_groups = int(match.group(2))
    assert documented_commands == len(app.registered_commands)
    assert documented_groups == len(app.registered_groups)

def test_readme_tool_count_matches_registry() -> None:
    from dss_grid.agent import build_default_registry

    text = README.read_text(encoding="utf-8")
    match = re.search(r"tool registry \((\d+) tools", text)
    assert match, "README MCP paragraph is missing 'tool registry (N tools' count"
    documented = int(match.group(1))
    assert documented == len(build_default_registry().names()), (
        f"README says {documented} tools but registry has {len(build_default_registry().names())}"
    )

