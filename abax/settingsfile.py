"""A settings file in TOML: read it, write it, change one line of it.

Standard library only, and nothing in it knows whose settings they are, so the
file can be copied into another program unchanged. ``tomllib`` reads TOML; this
adds a small writer, an editor that keeps every byte it was not asked to change,
a write that never leaves half a file, and copies of a damaged one.
"""

from __future__ import annotations

import copy
import os
import re
import shutil
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

TRIES = 5          # of a read or the final replace, when another program holds the file
WAIT = 0.1         # seconds between them

NOT_UTF8 = "not UTF-8 text"    # the reason ``read`` gives for that kind of damage

_BOM = "\ufeff"


class EditRefused(Exception):
    """The text cannot be changed safely; ``str()`` is a sentence that says why."""


class CheckFailed(Exception):
    """The new file did not pass the caller's check, so the old one stays."""


class _Remove:
    def __repr__(self) -> str:
        return "REMOVE"


REMOVE = _Remove()     # in ``edit``: take this setting's line out


# --- reading -----------------------------------------------------------------


@dataclass
class ReadResult:
    """What ``read`` found. ``status`` is missing, ok, damaged or unreadable."""

    values: dict = field(default_factory=dict)
    status: str = "ok"
    line: "int | None" = None      # where the damage is, when tomllib says
    reason: str = ""
    text: str = ""                 # as it is in the file, for ``edit``


def _bytes(path) -> bytes:
    """The file's bytes. Windows refuses for a moment while a file is replaced."""
    for left in reversed(range(TRIES)):
        try:
            with open(path, "rb") as file:
                return file.read()
        except PermissionError:
            if not left:
                raise
            time.sleep(WAIT)


def _loads(text: str) -> dict:
    """``text`` as values of its own; ``ValueError`` or ``RecursionError`` if it cannot be.

    Some text reads but makes values nothing can use: a hexadecimal number too
    long for Python to print, or tables too deep to walk. Printing and copying
    them here finds that out before anything else meets them.
    """
    values = tomllib.loads(text)
    repr(values)
    return copy.deepcopy(values)


def read(path) -> ReadResult:
    """Read a TOML file. Never raises."""
    try:
        text = _bytes(path).decode("utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return ReadResult(status="missing")
    except UnicodeDecodeError:
        return ReadResult(status="damaged", reason=NOT_UTF8)
    except (OSError, ValueError) as exc:       # ValueError: no file can have this name
        return ReadResult(status="unreadable", reason=str(exc))
    try:
        return ReadResult(values=_loads(text.removeprefix(_BOM)), text=text)
    except (ValueError, RecursionError) as exc:
        # The line is only in the message: "... (at line 3, column 5)".
        place = re.search(r"\(at line (\d+), column", str(exc))
        return ReadResult(status="damaged", line=int(place[1]) if place else None,
                          reason=str(exc), text=text)


# --- writing values ----------------------------------------------------------

_ESCAPES = {"\\": "\\\\", '"': '\\"', "\b": "\\b", "\t": "\\t", "\n": "\\n",
            "\f": "\\f", "\r": "\\r"}


def _format_text(text: str) -> str:
    return '"' + "".join(
        _ESCAPES.get(c) or (f"\\u{ord(c):04x}" if c < " " or c == "\x7f" else c)
        for c in text) + '"'


def _format_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _format_text(key)


def dotted(path) -> str:
    """A setting's full name, such as ``display.zoom``."""
    return ".".join(_format_key(key) for key in path)


def format_value(value) -> str:
    """One value as TOML on one line; ``ValueError`` when TOML has no such value."""
    if isinstance(value, bool):                # before int, which bool also is
        return "true" if value else "false"
    if isinstance(value, int):
        return str(int(value))
    if isinstance(value, float):
        return repr(float(value))
    if isinstance(value, str):
        return _format_text(value)
    if isinstance(value, list):
        return "[" + ", ".join(format_value(item) for item in value) + "]"
    if isinstance(value, dict):
        pairs = ", ".join(f"{_format_key(k)} = {format_value(v)}"
                          for k, v in value.items() if v is not None)
        return "{" + pairs + "}"
    raise ValueError(f"TOML cannot hold {type(value).__name__}")


def dumps(values: dict) -> str:
    """Nested dicts as TOML: plain keys first, then each section."""
    blocks = []

    def add(table: dict, path: tuple) -> None:
        lines = [f"[{dotted(path)}]"] if path else []
        lines += [f"{_format_key(key)} = {format_value(value)}"
                  for key, value in table.items()
                  if value is not None and not isinstance(value, dict)]
        inner = [(key, value) for key, value in table.items() if isinstance(value, dict)]
        if len(lines) > bool(path) or (path and not inner):
            blocks.append("\n".join(lines) + "\n")
        for key, value in inner:
            add(value, (*path, key))

    add(values, ())
    return "\n".join(blocks)


# --- changing one setting in existing text -----------------------------------


@dataclass
class _Statement:
    kind: str              # "section" for [a], "array" for [[a]], "pair" for a = 1
    path: tuple            # the full name: of the section, or of the setting
    section: tuple         # the section a pair stands in
    start: int             # its line, or lines, in the text
    end: int
    value: "tuple[int, int]" = (0, 0)
    dotted: bool = False   # the pair's own key has a dot in it


def _skip_string(text: str, pos: int) -> int:
    """The position after the string that starts at ``pos``."""
    quote = text[pos]
    mark = quote * 3 if text.startswith(quote * 3, pos) else quote
    pos += len(mark)
    while not text.startswith(mark, pos):
        pos += 2 if quote == '"' and text[pos] == "\\" else 1
    pos += len(mark)
    if len(mark) == 3:                         # up to two quotes may end the text
        for _ in range(2):
            pos += text.startswith(quote, pos)
    return pos


def _skip_to(text: str, pos: int, stops: str) -> int:
    """The position of the first of ``stops`` that is not inside a string."""
    while text[pos] not in stops:
        pos = _skip_string(text, pos) if text[pos] in "\"'" else pos + 1
    return pos


def _line_end(text: str, pos: int) -> int:
    found = text.find("\n", pos)
    return len(text) if found < 0 else found + 1


def _value_end(text: str, pos: int) -> int:
    depth = 0
    while pos < len(text):
        char = text[pos]
        if char in "\"'":
            pos = _skip_string(text, pos)
            continue
        if char == "#":
            if not depth:
                break
            pos = _line_end(text, pos)
            continue
        if char == "\n" and not depth:
            break
        depth += (char in "[{") - (char in "]}")
        pos += 1
    return pos


def _key_path(text: str) -> tuple:
    found, path = tomllib.loads(f"{text} = 0"), []
    while isinstance(found, dict):
        ((key, found),) = found.items()
        path.append(key)
    return tuple(path)


def _statements(text: str) -> "list[_Statement]":
    """Every section header and setting in valid TOML text, in order."""
    found: list[_Statement] = []
    section: tuple = ()
    pos = 0
    while pos < len(text):
        start = pos
        while pos < len(text) and text[pos] in " \t":
            pos += 1
        if pos == len(text) or text[pos] in "#\r\n":
            pos = _line_end(text, pos)
            continue
        if text[pos] == "[":
            array = text.startswith("[[", pos)
            pos += 2 if array else 1
            close = _skip_to(text, pos, "]")
            section = _key_path(text[pos:close])
            pos = _line_end(text, close)
            found.append(_Statement("array" if array else "section", section, section,
                                    start, pos))
            continue
        equals = _skip_to(text, pos, "=")
        key = _key_path(text[pos:equals])
        begin = equals + 1
        while text[begin] in " \t":
            begin += 1
        stop = _value_end(text, begin)
        pos = _line_end(text, stop)
        stop = begin + len(text[begin:stop].rstrip(" \t\r"))
        found.append(_Statement(
            "pair", section + key, section, start, pos, (begin, stop), len(key) > 1))
    return found


def _find(statements, target: tuple) -> "_Statement | None":
    """The line that sets ``target``; refuses every form but a plain ``key = value``."""
    name = dotted(target)
    section = target[:-1]
    for item in statements:
        if item.path == target and item.kind == "pair" and not item.dotted:
            return item
        if item.kind == "array" and target[:len(item.path)] == item.path:
            raise EditRefused(f"{name} is in a list of tables.")
        if item.path[:len(target)] == target:
            raise EditRefused(f"{name} is written with dots, or as a section.")
        if item.kind != "pair":
            continue
        if target[:len(item.path)] == item.path:
            raise EditRefused(f"{dotted(item.path)} is one value, so {name} has no "
                              "line of its own.")
        if item.dotted and len(item.section) < len(section) \
                and item.path[:len(section)] == section:
            raise EditRefused(f"{dotted(section)} is written with dots, so {name} "
                              "has no safe place.")
    return None


def _with_line_end(text: str, newline: str) -> str:
    return text if not text or text.endswith("\n") else text + newline


def _add(text: str, statements, section: tuple, line: str, newline: str) -> str:
    """``text`` with ``line`` at the end of ``section``, which is added if missing."""
    own = [item for item in statements
           if item.section == section and (item.kind == "pair" or section)]
    if own:
        at = own[-1].end
        return _with_line_end(text[:at], newline) + line + text[at:]
    if section:
        text = _with_line_end(text, newline)
        gap = newline if text and not text.endswith(("\n\n", "\n\r\n")) else ""
        return f"{text}{gap}[{dotted(section)}]{newline}{line}"
    if not statements:
        return _with_line_end(text, newline) + line
    # Above the first section. A comment block at the very top stays on top when
    # a blank line sets it apart; otherwise it belongs to what follows it.
    top = re.match(r"(?:[ \t]*#[^\n]*\n)+[ \t]*\r?\n", text)
    at = top.end() if top else 0
    return text[:at] + line + newline + text[at:]


def _change_one(text: str, target: tuple, value) -> str:
    statements = _statements(text)
    item = _find(statements, target)
    if item is None:
        newline = "\r\n" if "\r\n" in text else "\n"
        return _add(text, statements, target[:-1],
                    f"{_format_key(target[-1])} = {format_value(value)}{newline}", newline)
    begin, stop = item.value
    if "\n" in text[begin:stop]:
        raise EditRefused(f"{dotted(target)} runs over more than one line.")
    if value is REMOVE:
        return text[:item.start] + text[item.end:]
    return text[:begin] + format_value(value) + text[stop:]


def _same(one, two) -> bool:
    """Equal, and of the same kind: 2 is not 2.0, and true is not 1."""
    if type(one) is not type(two):
        return False
    if isinstance(one, dict):
        return one.keys() == two.keys() and all(_same(one[key], two[key]) for key in one)
    if isinstance(one, list):
        return len(one) == len(two) and all(map(_same, one, two))
    return one == two or (one != one and two != two)     # nan is not equal to nan


def _parse(text: str) -> dict:
    try:
        return _loads(text)
    except (ValueError, RecursionError) as exc:
        raise EditRefused("The file is not valid TOML.") from exc


def edit(text: str, changes: dict) -> str:
    """``text`` with single settings changed and every other byte kept.

    ``changes`` maps ``(section path, key)`` to a new value, or to ``REMOVE``.
    Raises ``EditRefused`` when a setting is written in a form this does not
    handle, or when the result would differ in anything that was not asked for.
    """
    mark = _BOM if text.startswith(_BOM) else ""
    text = text.removeprefix(_BOM)
    expected = _parse(text)
    for (section, key), value in changes.items():
        table = expected
        if value is REMOVE:
            for name in section:
                table = table.get(name, {}) if isinstance(table, dict) else table
            # A list may hold tables that have it; finding the line refuses those.
            if not isinstance(table, list) and (
                    not isinstance(table, dict) or key not in table):
                continue
            text = _change_one(text, (*section, key), value)
            table.pop(key)
        else:
            text = _change_one(text, (*section, key), value)
            for name in section:
                table = table.setdefault(name, {})
            table[key] = value
    if not _same(_parse(text), expected):
        names = ", ".join(dotted((*section, key)) for section, key in changes)
        raise EditRefused(f"Changing {names} would change something else too.")
    return mark + text


# --- replacing the file ------------------------------------------------------


def _replace_bytes(path, data: bytes, check=None) -> None:
    target = Path(os.path.realpath(path))      # a link stays a link
    # Named for this program, so that two writing at once never share a file.
    new = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        with open(new, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if os.name == "posix" and target.exists():
            shutil.copymode(target, new)
        if check is not None and not check(new):
            raise CheckFailed(f"{target.name} did not pass its check.")
        for left in reversed(range(TRIES)):
            try:
                return os.replace(new, target)
            except PermissionError:
                if not left:
                    raise
                time.sleep(WAIT)
    except BaseException:
        try:
            os.remove(new)
        except OSError:
            pass
        raise


def write_atomic(path, text: str, check=None) -> None:
    """Replace the file with ``text``, all of it or not at all.

    ``check``, when given, is called with the finished new file before it takes
    the old one's place; a false answer raises ``CheckFailed``. A failed write
    raises ``OSError``, and text that is not valid Unicode ``ValueError``.
    """
    _replace_bytes(path, text.encode("utf-8"), check)


# --- copies of a damaged file ------------------------------------------------


def copies(path) -> "list[Path]":
    """The copies ``keep_copy`` has made of this file, oldest name first."""
    path = Path(path)
    name = re.compile(re.escape(path.name) + r"\.bad(\d*)")
    try:
        found = [(int(match[1] or 1), item) for item in path.parent.iterdir()
                 if (match := name.fullmatch(item.name))]
    except OSError:
        return []
    return [item for _number, item in sorted(found)]


def keep_copy(path) -> "tuple[Path | None, str]":
    """Copy a damaged file to ``NAME.bad``, ``NAME.bad2`` and so on.

    Returns the copy and no reason, or ``None`` and why it failed. A copy with
    the same bytes is used again. The file itself is only read.
    """
    path = Path(path)
    try:
        data = _bytes(path)
        taken = copies(path)
        for item in taken:
            try:
                if _bytes(item) == data:
                    return item, ""
            except OSError:
                continue                       # not ours to judge: leave it alone
        number, names = 1, {item.name for item in taken}
        while (name := f"{path.name}.bad{number if number > 1 else ''}") in names:
            number += 1
        copy_path = path.with_name(name)
        _replace_bytes(copy_path, data)
        return copy_path, ""
    except OSError as exc:
        return None, str(exc)
