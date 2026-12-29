"""Every setting is read somewhere: a field nobody reads is a promise abax breaks.

A read is ``settings.field`` or ``getattr(settings, "field", ...)`` in ``abax/``
outside ``settings.py``, where the object is named like settings
(``self._settings``, ``win._settings``, ``settings``) or was assigned from
``load_settings`` or from something named like settings. An assignment to the
field, or an unrelated ``self.zoom``, does not count.
"""

from __future__ import annotations

import ast
from pathlib import Path

import abax
from abax import settings as settings_module

ROOT = Path(abax.__file__).parent

#: Read only by the migrations in settings.py, which is its whole job.
_INTERNAL = {"schema_version"}


def _fields() -> set[str]:
    return set(settings_module.Settings.__annotations__) - _INTERNAL


def _named_like_settings(node, aliases: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in aliases or node.id.lower().endswith("settings")
    if isinstance(node, ast.Attribute):
        return node.attr.lower().endswith("settings")
    if isinstance(node, ast.Call):
        func = node.func
        name = getattr(func, "id", getattr(func, "attr", ""))
        if name == "getattr" and len(node.args) > 1:   # getattr(win, "_settings", None)
            wanted = node.args[1]
            return isinstance(wanted, ast.Constant) and str(wanted.value).endswith("settings")
        return name in ("load_settings", "Settings")
    return False


def settings_read(source: str) -> set[str]:
    """The settings fields that ``source`` reads."""
    tree = ast.parse(source)
    aliases = {
        target.id
        for node in ast.walk(tree) if isinstance(node, ast.Assign)
        and _named_like_settings(node.value, set())
        for target in node.targets if isinstance(target, ast.Name)
    }
    found = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
                and _named_like_settings(node.value, aliases)):
            found.add(node.attr)
        elif (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "getattr"
                and len(node.args) > 1 and isinstance(node.args[1], ast.Constant)
                and _named_like_settings(node.args[0], aliases)):
            found.add(node.args[1].value)
    return found


def test_every_setting_is_read_somewhere():
    read = set()
    for path in ROOT.rglob("*.py"):
        if path != ROOT / "settings.py":
            read |= settings_read(path.read_text(encoding="utf-8"))
    unused = sorted(_fields() - read)
    assert not unused, f"settings nobody reads: {', '.join(unused)}"


def test_the_scan_tells_a_read_from_a_write():
    assert settings_read("self._settings.zoom") == {"zoom"}
    assert settings_read("getattr(win._settings, 'zoom', 1)") == {"zoom"}
    assert "zoom" in settings_read("s = load_settings(p)\nprint(s.zoom)")
    assert settings_read("self._settings.zoom = 2") == set()
    assert settings_read("self.zoom") == set()
