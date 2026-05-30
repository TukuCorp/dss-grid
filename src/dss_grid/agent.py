"""Provider-agnostic agent loop.

The agent plans a study from a natural-language goal, calls the analyzer
tools, and writes a markdown narrative. With ``provider="none"`` it runs a
deterministic scripted plan, so the entire package has zero LLM
dependencies at import time.

Pluggable backends (Phase 5):
- ``"none"``           — deterministic scripted plan
- ``"anthropic"``      — Claude via the ``anthropic`` SDK
- ``"openai-compatible"`` — any OpenAI-protocol endpoint (Ollama, vLLM, ...)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Provider = Literal["none", "anthropic", "openai-compatible"]


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    fn: Callable


class ToolRegistry:
    """Wraps the analyzer functions as JSON-schema'd tools the agent can call."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def schemas(self) -> list[dict]:
        return [
            {"name": t.name, "description": t.description, "input_schema": t.schema}
            for t in self._tools.values()
        ]

    def call(self, name: str, **kwargs):
        return self._tools[name].fn(**kwargs)


class Agent:
    def __init__(self, registry: ToolRegistry, provider: Provider = "none") -> None:
        self.registry = registry
        self.provider = provider

    def run(self, goal: str) -> str:
        """Plan and execute. Returns the path to the written markdown report."""
        raise NotImplementedError("Phase 5 — see plans/2026-05-25_dss-grid-replication.md")
