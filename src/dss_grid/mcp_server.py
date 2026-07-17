"""Model Context Protocol stdio server bridging the agent tool registry.

Exposes every tool in :func:`dss_grid.agent.build_default_registry` (or a
supplied registry) over MCP's stdio transport, so any MCP client (Claude
Code/Desktop, or any other MCP host) can drive a full dss-grid study without
going through the CLI or an LLM-provider integration. The ``mcp`` package is
an optional dependency (the ``[mcp]`` extra) and is imported lazily so this
module — and the rest of the package — stays importable without it.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcp.server import Server

    from dss_grid.agent import ToolRegistry


def build_server(registry: ToolRegistry | None = None) -> Server:
    """Return a configured MCP ``Server`` exposing ``registry``'s tools.

    ``registry=None`` uses :func:`dss_grid.agent.build_default_registry`.
    """
    from mcp import types
    from mcp.server import Server

    from dss_grid.agent import build_default_registry

    reg = registry or build_default_registry()
    server = Server("dss-grid")

    @server.list_tools()
    async def handle_list_tools() -> list[types.Tool]:
        return [
            types.Tool(name=t["name"], description=t["description"], inputSchema=t["input_schema"])
            for t in reg.schemas()
        ]

    @server.call_tool()
    async def handle_call_tool(
        name: str, arguments: dict[str, Any] | None
    ) -> list[types.TextContent]:
        try:
            result = reg.call(name, **(arguments or {}))
            text = json.dumps(result, default=str)
        except Exception as exc:  # surface tool errors to the MCP client, not a crash
            text = json.dumps({"error": str(exc)})
        return [types.TextContent(type="text", text=text)]

    return server


def serve_stdio(registry: ToolRegistry | None = None) -> None:
    """Block, serving ``registry``'s tools over MCP stdio until disconnect."""
    import asyncio

    from mcp.server.stdio import stdio_server

    server = build_server(registry)

    async def _run() -> None:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream, write_stream, server.create_initialization_options()
            )

    asyncio.run(_run())
