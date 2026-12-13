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
``dss-grid mcp --root``) confines every declared path argument (those
annotated ``PathArg`` in :mod:`dss_grid.agent``) to that directory tree,
rejecting any that resolve outside it — this does not make solving an
arbitrary supplied model safe, only file *access* bounded.

**Process isolation:** ``opendssdirect`` is a process-global singleton
(see ``solver.py``'s module docstring) — engine access from more than one
thread in the same process is unsafe and was observed to segfault under
concurrent MCP tool calls. Every tool call is therefore dispatched to a
single, persistent child process via ``ProcessPoolExecutor(max_workers=1)``,
never run inline on an event-loop thread.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcp.server import Server

    from dss_grid.agent import ToolRegistry

# Module-global registry cache, built once per child process (see
# _call_tool_in_child). Each ProcessPoolExecutor worker is a separate
# interpreter, so this global is per-child, not shared across children.
_child_registry: ToolRegistry | None = None

# Every executor created by build_server(), so tests (which build many
# short-lived servers and would otherwise leak one child process each) can
# shut them all down explicitly instead of relying solely on interpreter-exit
# cleanup. Production callers (serve_stdio) shut their own executor down too.
_all_executors: list[Any] = []


def shutdown_all_executors() -> None:
    """Shut down and forget every executor tracked in ``_all_executors``.

    Test-only helper: production code has exactly one server/executor per
    process and relies on :func:`serve_stdio`'s own shutdown.
    """
    while _all_executors:
        executor = _all_executors.pop()
        executor.shutdown(wait=True, cancel_futures=True)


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


def _call_tool_in_child(name: str, arguments: dict[str, Any]) -> str:
    """Run one tool call inside the dedicated child process; never raises.

    Must stay a module-level function (not a closure/lambda) so it is
    importable under the ``spawn`` start method used on Windows and on
    Python 3.12 macOS. Builds and caches the tool registry once per child
    process. Catches every exception — a native ``DSSException`` may not
    pickle cleanly across the process boundary — and always returns a JSON
    string, either the tool's result or ``{"error": "<Type>: <message>"}``.
    """
    global _child_registry
    try:
        if _child_registry is None:
            from dss_grid.agent import build_default_registry

            _child_registry = build_default_registry()
        # Process isolation (this child) is the cross-request boundary; a
        # DssSession makes the in-process exclusivity explicit too, so every
        # engine touch inside a tool call holds the engine lock.
        from dss_grid.engine import DssSession

        with DssSession():
            result = _child_registry.call(name, **arguments)
        return json.dumps(result, default=str)
    except Exception as exc:  # must never raise across the process boundary
        return json.dumps({"error": f"{type(exc).__name__}: {exc}"})


def build_server(registry: ToolRegistry | None = None, root: Path | None = None) -> Server:
    """Return a configured MCP ``Server`` exposing ``registry``'s tools.

    ``registry=None`` uses :func:`dss_grid.agent.build_default_registry`.
    ``root``, when given, confines every declared path argument
    (``PathArg`` in :mod:`dss_grid.agent``) to that directory tree — an
    argument resolving outside it is rejected with an error result rather
    than reaching the tool. ``root=None`` (the default) preserves the
    original unconfined behavior.
    """
    import asyncio
    from concurrent.futures import ProcessPoolExecutor

    from mcp import types
    from mcp.server import Server

    from dss_grid.agent import build_default_registry

    reg = registry or build_default_registry()
    server = Server("dss-grid")
    root_resolved = root.resolve() if root is not None else None
    # A single persistent worker process owns every OpenDSS engine call for
    # this server's lifetime -- opendssdirect is a process-global singleton
    # and must never be entered from more than one thread/process at once.
    executor = ProcessPoolExecutor(max_workers=1)
    server._dss_grid_executor = executor  # type: ignore[attr-defined]
    _all_executors.append(executor)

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
        args = arguments or {}
        if root_resolved is not None:
            tool = reg._tools.get(name)
            if tool is None:
                text = json.dumps({"error": f"unknown tool {name!r}"})
                return [types.TextContent(type="text", text=text)]
            for key in tool.path_args:
                if key in args and _escapes_root(args[key], root_resolved):
                    text = json.dumps(
                        {
                            "error": (
                                f"argument {key!r} ({args[key]!r}) resolves outside the "
                                f"permitted root {root_resolved}"
                            )
                        }
                    )
                    return [types.TextContent(type="text", text=text)]
        # Dispatch to the dedicated child process -- the child serializes
        # the result (or error) to JSON itself, so only a str crosses back.
        loop = asyncio.get_running_loop()
        text = await loop.run_in_executor(executor, _call_tool_in_child, name, args)
        return [types.TextContent(type="text", text=text)]

    return server


def serve_stdio(registry: ToolRegistry | None = None, root: Path | None = None) -> None:
    """Block, serving ``registry``'s tools over MCP stdio until disconnect.

    ``root`` is forwarded to :func:`build_server` — see its docstring. Shuts
    the server's dedicated engine worker process down before returning, so
    the child process does not outlive the server.
    """
    import asyncio

    from mcp.server.stdio import stdio_server

    server = build_server(registry, root=root)
    executor = server._dss_grid_executor  # type: ignore[attr-defined]

    async def _run() -> None:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream, write_stream, server.create_initialization_options()
            )

    try:
        asyncio.run(_run())
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
