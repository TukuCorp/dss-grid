"""No function may take a ``dss=`` handle to decide who owns the session.

Seven functions carried a ``dss: Any | None = None`` parameter whose only job
was "open a session, or trust the caller's", each with a private twin holding
the real body. That made session ownership a per-function decision repeated
seven times, and left an unlocked path into the engine whenever a caller
passed its own handle. ``engine._ENGINE_LOCK`` is an ``RLock`` and
``_load_dss`` just returns the module, so nesting ``DssSession()`` has always
been free -- the twins bought nothing.

The second test pins the invariant ``engine.py``'s own module docstring claims
("the engine module imports nothing from the criteria/hosting-capacity
layer") but which ``DssSession.place_pv`` broke.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "dss_grid"


def _dss_handle_params(source: str) -> list[tuple[str, int]]:
    """Return ``(function name, line)`` for every *optional* ``dss`` parameter.

    A **required** ``dss`` parameter is fine: ``checks.check_voltage_violations``
    and friends are probes over a circuit the caller has already solved inside
    its own session, and they never open one. The twin pattern is specifically
    ``dss: Any | None = None`` — an optional handle whose only purpose is to
    branch on "open a session, or trust the caller's" — so that is what this
    detects.
    """
    tree = ast.parse(source)
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if node.name.startswith("_"):
            continue
        args = node.args
        positional = [*args.posonlyargs, *args.args]
        # Defaults align to the tail of the positional parameters.
        optional = dict(
            zip(positional[len(positional) - len(args.defaults) :], args.defaults, strict=True)
        )
        optional.update(
            {a: d for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is not None}
        )
        for arg, default in optional.items():
            if arg.arg == "dss" and isinstance(default, ast.Constant) and default.value is None:
                found.append((node.name, node.lineno))
    return found


def test_no_public_function_takes_a_dss_handle() -> None:
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "engine.py":
            continue
        source = path.read_text(encoding="utf-8")
        for name, line in _dss_handle_params(source):
            offenders.append(f"{path.relative_to(SRC).as_posix()}:{line} {name}")
    assert not offenders, (
        "public function(s) take a raw dss handle to decide session ownership: "
        f"{offenders} — open a DssSession instead (the engine lock is re-entrant)"
    )


def test_detection_finds_a_public_dss_parameter() -> None:
    assert _dss_handle_params("def f(dss=None):\n    pass\n") == [("f", 1)]
    assert _dss_handle_params("def _f(dss=None):\n    pass\n") == []
    assert _dss_handle_params("def g(x):\n    pass\n") == []


def test_engine_does_not_import_the_criteria_layer() -> None:
    """The layering ``engine.py``'s docstring asserts, actually enforced."""
    tree = ast.parse((SRC / "engine.py").read_text(encoding="utf-8"))
    forbidden = {"hosting_capacity", "checks", "protection", "criteria", "evaluation"}
    leaked: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            tail = node.module.rsplit(".", 1)[-1]
            if tail in forbidden:
                leaked.append(f"line {node.lineno}: from {node.module} import ...")
    assert not leaked, (
        "engine.py imports the criteria/hosting-capacity layer, which its own "
        f"module docstring says it must not: {leaked}"
    )
