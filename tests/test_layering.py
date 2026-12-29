"""Layer-seam guard: ``abax.core`` imports only the standard library at import
time, and no layer imports from one above it, inside a function or out.

Optional third-party deps (numpy, pandas, pyte, …) are imported lazily inside
functions or under ``if TYPE_CHECKING``; core never reaches up into
``abax.engine`` / ``abax.gui`` / ``abax.tui`` (the dependency arrow points
downward). The one sanctioned cross-module dependency is ``abax._runtime`` — the
paths/dirs helper, itself stdlib-only. ``abax.engine`` may import core, never the
front ends. An import inside a function still ties the layers together, so those
count too. A reorg is exactly when a stray import can
slip across the seam, so this test pins the invariant the architecture doc states.
"""

from __future__ import annotations

import ast
import pathlib
import sys

import pytest

import abax

ROOT = pathlib.Path(abax.__file__).parent
CORE = ROOT / "core"
STDLIB = set(sys.stdlib_module_names)
ALLOWED_ABAX = {"abax", "abax._runtime"}


def _is_type_checking(test) -> bool:
    return ((isinstance(test, ast.Name) and test.id == "TYPE_CHECKING")
            or (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"))


def _runtime_imports(tree):
    """Yield import nodes that execute at import time — i.e. not inside a function
    and not under an ``if TYPE_CHECKING:`` block."""
    def walk(node, in_func):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield from walk(child, True)
            elif isinstance(child, ast.If) and _is_type_checking(child.test):
                continue  # type-only block; not executed at runtime
            else:
                if isinstance(child, (ast.Import, ast.ImportFrom)) and not in_func:
                    yield child
                yield from walk(child, in_func)
    yield from walk(tree, False)


def _abs_module(node: ast.ImportFrom, pkg_parts: list[str]) -> str | None:
    if node.level == 0:
        return node.module
    base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
    return ".".join(base + ([node.module] if node.module else []))


def _allowed(mod: str) -> bool:
    root = mod.split(".")[0]
    return root in STDLIB or mod in ALLOWED_ABAX or mod.startswith("abax.core")


def test_core_is_stdlib_only_at_import_time():
    offenders = []
    for path in sorted(CORE.rglob("*.py")):
        pkg = ["abax", *path.relative_to(ROOT).parts[:-1]]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in _runtime_imports(tree):
            mods = ([a.name for a in node.names] if isinstance(node, ast.Import)
                    else [_abs_module(node, pkg)])
            for mod in mods:
                if mod and not _allowed(mod):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno} imports {mod!r}")
    assert not offenders, (
        "abax.core must import only the standard library at import time "
        "(optional deps go in lazy/in-function imports):\n" + "\n".join(offenders))


# --- no import from an upper layer, wherever it is written ------------------

#: ``{layer: the packages above it}``
ABOVE = {"core": ("abax.engine", "abax.gui", "abax.tui"),
         "engine": ("abax.gui", "abax.tui")}


def _all_imports(tree):
    """Every import that can run: any depth, less the ``TYPE_CHECKING`` blocks.

    A ``import_module("...")`` or ``__import__("...")`` call is one as well, as
    far as its name can be read: the constant start of the string.
    """
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, ast.If) and _is_type_checking(child.test):
            for other in child.orelse:
                yield from _all_imports(ast.Module([other], []))
            continue
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            yield child
        elif isinstance(child, ast.Call) and child.args:
            name = getattr(child.func, "attr", getattr(child.func, "id", ""))
            if name in ("import_module", "__import__"):
                yield child
        yield from _all_imports(child)


def _constant_start(node) -> str:
    if isinstance(node, ast.JoinedStr) and node.values:
        node = node.values[0]
    value = getattr(node, "value", "")
    return value if isinstance(value, str) else ""


def _imported(node, pkg: list[str]) -> list[str]:
    """The absolute dotted names an import node may bring in."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.Call):
        name = _constant_start(node.args[0])
        level = len(name) - len(name.lstrip("."))
        if level:
            return [".".join(pkg[: len(pkg) - (level - 1)] + [name.lstrip(".")])]
        return [name]
    base = _abs_module(node, pkg) or ""
    return [base, *(f"{base}.{alias.name}" for alias in node.names)]   # from .. import engine


def upward_imports(source: str, pkg: list[str]) -> list[str]:
    """``line: module`` for each import in ``source`` from a layer above ``pkg``."""
    above = ABOVE[pkg[1]]
    found = []
    for node in _all_imports(ast.parse(source)):
        for mod in _imported(node, pkg):
            if any(mod == up or mod.startswith(up + ".") for up in above):
                found.append(f"{node.lineno}: {mod}")
                break
    return found


@pytest.mark.parametrize("layer", sorted(ABOVE))
def test_no_import_from_an_upper_layer(layer):
    offenders = []
    for path in sorted((ROOT / layer).rglob("*.py")):
        pkg = ["abax", *path.relative_to(ROOT).parts[:-1]]
        offenders += [f"{path.relative_to(ROOT)}:{hit}"
                      for hit in upward_imports(path.read_text(encoding="utf-8"), pkg)]
    assert not offenders, (
        f"abax.{layer} must not import from a layer above it; have the upper "
        "layer register what it offers:\n" + "\n".join(offenders))


@pytest.mark.parametrize("line", [
    "from ..engine.extloaders import load_external",
    "from .. import engine",
    "from abax import gui",
    "import abax.tui.editor",
    "importlib.import_module('abax.engine.document')",
    "import_module('..engine', __package__)",
    "__import__(f'abax.gui.{name}')",
])
def test_an_upward_import_inside_a_function_is_caught(line):
    source = f"def load(name):\n    try:\n        {line}\n    except ImportError:\n        pass\n"
    assert len(upward_imports(source, ["abax", "core"])) == 1
    assert len(upward_imports(line, ["abax", "core"])) == 1


def test_imports_that_are_allowed_are_not_caught():
    source = ("from typing import TYPE_CHECKING\n"
              "if TYPE_CHECKING:\n    from ..engine.document import Document\n"
              "from .._runtime import CACHE_DIR\nfrom . import sheet\nimport numpy\n")
    assert upward_imports(source, ["abax", "core"]) == []
    assert upward_imports("from ..core import sheet", ["abax", "engine"]) == []
