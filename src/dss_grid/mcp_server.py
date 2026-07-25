"""Model Context Protocol stdio server bridging the agent tool registry.

Exposes every tool in :func:`dss_grid.agent.build_default_registry` (or a
supplied registry) over MCP's stdio transport, so any MCP client (Claude
Code/Desktop, or any other MCP host) can drive a full dss-grid study without
going through the CLI or an LLM-provider integration. The ``mcp`` package is
an optional dependency (the ``[mcp]`` extra) and is imported lazily so this
module — and the rest of the package — stays importable without it.

**Trust boundary:** solving a caller-supplied model executes the OpenDSS
script it contains (``Redirect``-ed ``.dss`` files can run arbitrary
OpenDSS commands). Treat models from untrusted sources as untrusted input,
the same way you would treat any "point this tool at a file" utility.
Passing ``root`` to :func:`build_server`/:func:`serve_stdio` (or
``dss-grid mcp --root``) confines every path-shaped tool argument to that
directory tree, rejecting any that resolve outside it — this does not make
solving an arbitrary supplied model safe, only file *access* bounded.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcp.server import Server

    from dss_grid.agent import ToolRegistry

# Argument keys treated as filesystem paths for --root confinement.
_PATH_ARG_SUFFIXES = ("_file", "_dir")


def _path_arg_keys(arguments: dict[str, Any]) -> list[str]:
    return [k for k in arguments if k.endswith(_PATH_ARG_SUFFIXES)]


def _escapes_root(value: Any, root: Path) -> bool:
    """True when ``value`` is a path-shaped string that resolves outside ``root``."""
    if not isinstance(value, str) or not value:
        return False
    try:
        return not Path(value).resolve().is_relative_to(root.resolve())
    except (ValueError, OSError):
        # A malformed path (e.g. a different drive on Windows, where
        # is_relative_to can raise) is treated as escaping, not accepted.
        return True


def build_server(registry: ToolRegistry | None = None, root: Path | None = None) -> Server:
    """Return a configured MCP ``Server`` exposing ``registry``'s tools.

    ``registry=None`` uses :func:`dss_grid.agent.build_default_registry`.
    ``root``, when given, confines every ``*_file``/``*_dir`` tool argument
    to that directory tree — an argument resolving outside it is rejected
    with an error result rather than reaching the tool. ``root=None``
    (the default) preserves the original unconfined behavior.
    """
    from mcp import types
    from mcp.server import Server

    from dss_grid.agent import build_default_registry

    reg = registry or build_default_registry()
    server = Server("dss-grid")
    root_resolved = root.resolve() if root is not None else None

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
        import asyncio

        args = arguments or {}
        if root_resolved is not None:
            for key in _path_arg_keys(args):
                if _escapes_root(args[key], root_resolved):
                    text = json.dumps(
                        {
                            "error": (
                                f"argument {key!r} ({args[key]!r}) resolves outside the "
                                f"permitted root {root_resolved}"
                            )
                        }
                    )
                    return [types.TextContent(type="text", text=text)]
        try:
            # Run synchronously in a worker thread — every tool body blocks
            # (OpenDSS solves, subprocess REopt calls, ProcessPoolExecutor
            # locational sweeps) and would otherwise stall the event loop
            # for the whole server, including unrelated concurrent calls.
            result = await asyncio.to_thread(reg.call, name, **args)
            text = json.dumps(result, default=str)
        except Exception as exc:  # surface tool errors to the MCP client, not a crash
            text = json.dumps({"error": str(exc)})
        return [types.TextContent(type="text", text=text)]

    return server


def serve_stdio(registry: ToolRegistry | None = None, root: Path | None = None) -> None:
    """Block, serving ``registry``'s tools over MCP stdio until disconnect.

    ``root`` is forwarded to :func:`build_server` — see its docstring.
    """
    import asyncio

    from mcp.server.stdio import stdio_server

    server = build_server(registry, root=root)

    async def _run() -> None:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream, write_stream, server.create_initialization_options()
            )

    asyncio.run(_run())
