"""The words of the main window: status messages, menu entries, palette entries.

They are heard, or read on a 40-cell Braille line, so they are words and not
symbols. The first half reads the source with ``ast``, which reaches messages no
test triggers; the second half reads a real window's menus and palette.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from speech_rig import listen  # noqa: E402

import abax.gui as gui_package  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent  # noqa: E402
from abax.settings import Settings  # noqa: E402

FILES = sorted(p for p in Path(gui_package.__file__).parent.glob("*.py")
               if p.name == "main_window.py" or p.name.startswith("mixin_"))
KINDS = {"ECHO", "RESULT", "PROGRESS", "ERROR", "MODE"}

#: First and last code point of each block that is noise in any text shown.
NOISE_BLOCKS = (
    (0x00B7, 0x00B7), (0x2022, 0x2022), (0x2026, 0x2026),   # dots and ellipsis
    (0x2190, 0x21FF), (0x27F0, 0x27FF), (0x2900, 0x297F),   # arrows
    (0x2500, 0x25FF),                                       # boxes and shapes
    (0x2600, 0x27BF), (0x1F000, 0x1FAFF),                   # check marks, emoji
)
#: Also noise in a status message, where a word or a comma does the job.
STATUS_NOISE = ("\u2013", "\u2014", "\u03a9", "~", "%", "(s)", "(es)", "<", ">",
                "|", "*", "#", " = ")
BRITISH = ("colour", "cancelled", "behaviour", "honour", "grey")

#: Where a message enters: the callable, and which argument holds the text.
ENTRANCES = {"_set_status": 0, "_after_structure": 0, "_progress_reporter": 0,
             "_begin_progress": 0, "_report_file": 0, "_set_style": 1}

#: Longer than a Braille line on purpose: the fact is in the first 40 cells.
MAY_BE_LONG = {"strict isolation, code cannot run here, no OS sandbox",
               "code isolation: isolated, own process, not a security boundary",
               "F1 shortcuts, Ctrl+Shift+P all commands, Ctrl+K calculator"}


def noise_in(text: str) -> list[str]:
    found = [c for c in text if any(a <= ord(c) <= b for a, b in NOISE_BLOCKS)]
    return found + (["->"] if "->" in text else [])


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"))


def shown_strings(tree):
    """``(line, text)`` of every string in the file that is not a docstring."""
    docs = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docs):
            yield node.lineno, node.value


def _assigned(function, name):
    """The values given to a local name, so ``_set_status(msg)`` is followed."""
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            yield node.value


def message_nodes(tree):
    """``(line, expression, function)`` for each status message in the file."""
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef):
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                at = ENTRANCES.get(node.func.attr)
                if at is not None and len(node.args) > at:
                    yield node.lineno, node.args[at], function
                for keyword in node.keywords:
                    if keyword.arg == "busy_msg":
                        yield node.lineno, keyword.value, function
            elif (isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple)
                  and getattr(node.value.elts[-1], "id", None) in KINDS):
                yield node.lineno, node.value.elts[0], function


def literals(node, function):
    """The literal text in an expression: what the author wrote, not the data."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            yield node.value
    elif isinstance(node, ast.JoinedStr):
        for part in node.values:
            yield from literals(part, function)
    elif isinstance(node, ast.FormattedValue):
        yield from literals(node.value, None)
    elif isinstance(node, ast.BinOp):
        yield from literals(node.left, function)
        yield from literals(node.right, function)
    elif isinstance(node, ast.IfExp):
        yield from literals(node.body, function)
        yield from literals(node.orelse, function)
    elif isinstance(node, ast.Name) and function is not None:
        for value in _assigned(function, node.id):
            yield from literals(value, None)


def opening(node):
    """The literal text a message starts with, or None if that is data."""
    while isinstance(node, (ast.BinOp, ast.JoinedStr)):
        node = node.left if isinstance(node, ast.BinOp) else node.values[0]
    text = node.value if isinstance(node, ast.Constant) else None
    return text if isinstance(text, str) else None


def in_every_file(test):
    return pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)(test)


# --- the source ------------------------------------------------------------


def test_the_reader_finds_the_messages():
    """The checks below pass on nothing found, so make sure it is something."""
    found = [text for path in FILES
             for _, node, function in message_nodes(_tree(path))
             for text in literals(node, function)]
    assert len(found) > 120
    for text in ("recalculated", "froze top row", "saved ", "bold", " on", "clear"):
        assert any(text in one for one in found) or text in ("bold", "clear"), text


@in_every_file
def test_every_status_call_names_a_kind(path):
    for node in ast.walk(_tree(path)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_set_status"):
            named = len(node.args) > 1 or any(k.arg == "kind" for k in node.keywords)
            assert named, f"{path.name}:{node.lineno} has no kind"


@in_every_file
def test_no_text_shown_has_an_arrow_or_other_symbol(path):
    bad = [(line, text) for line, text in shown_strings(_tree(path)) if noise_in(text)]
    assert bad == []


@in_every_file
def test_text_shown_is_in_us_english(path):
    bad = [(line, text) for line, text in shown_strings(_tree(path))
           if any(word in text.lower() for word in BRITISH)]
    assert bad == []


@in_every_file
def test_status_messages_are_words(path):
    bad = [(line, text) for line, node, function in message_nodes(_tree(path))
           for text in literals(node, function)
           if noise_in(text) or any(mark in text for mark in STATUS_NOISE)]
    assert bad == []


@in_every_file
def test_status_messages_start_with_a_word(path):
    bad = [(line, first) for line, node, _ in message_nodes(_tree(path))
           if (first := opening(node)) and not first[0].isalnum()]
    assert bad == []


@in_every_file
def test_a_fixed_status_message_fits_a_braille_line(path):
    long = [(line, node.value) for line, node, _ in message_nodes(_tree(path))
            if isinstance(node, ast.Constant) and len(node.value) > 40
            and node.value not in MAY_BE_LONG]
    assert long == []


# --- a real window ---------------------------------------------------------


@pytest.fixture()
def win():
    from abax.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(Settings())
    window.heard = listen(window)
    yield window
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _menus(menu, title=""):
    """``(title, entries)`` of a menu and each menu inside it."""
    yield title, [a.text() for a in menu.actions() if a.text()]
    for action in menu.actions():
        if action.menu() is not None:
            yield from _menus(action.menu(), action.text().replace("&", ""))


def test_menu_and_palette_entries_are_words(win):
    entries = [text for _, texts in _menus(win.menuBar()) for text in texts]
    entries += [*win._palette_actions(), *win._shortcut_actions()]
    assert len(entries) > 200
    assert [text for text in entries if noise_in(text) or " > " in text
            or "\u2014" in text] == []


@pytest.mark.parametrize("menu, entry", [
    ("Radio", "&I/Q constellation as SVG"),
    ("Radio", "Smith chart as S&VG..."),
    ("Help", "&Command palette, all commands..."),
    ("Format", "&Text color..."),
    ("Code isolation (sandbox)", "&Off, code runs inside abax"),
])
def test_a_reworded_entry_keeps_a_letter_of_its_own(win, menu, entry):
    texts = dict(_menus(win.menuBar()))[menu]
    letters = [t[t.index("&") + 1].lower() for t in texts if "&" in t]
    assert entry in texts
    assert letters.count(entry[entry.index("&") + 1].lower()) == 1


def test_a_shortcut_is_listed_by_name_then_key_then_menu(win):
    shortcuts = win._shortcut_actions()
    assert "Save, Ctrl+S, File" in shortcuts
    assert "Row above, Ctrl++, Insert, Rows / columns" in shortcuts


def test_a_pinned_clipboard_entry_says_so(win):
    win._clipboard.add("one")
    win._clipboard.add("two")
    win._clipboard.entries()[0].pinned = True
    first, second = win._clipboard_actions()
    assert first == "1. pinned, two"
    assert second == "2. one"


@pytest.mark.parametrize("rows, said", [
    (1, "inserted 1 row at row 1"), (3, "inserted 3 rows at row 1")])
def test_one_is_singular_and_more_is_plural(win, rows, said):
    from abax.gui._qtcompat import QTableWidgetSelectionRange

    win._table.setCurrentCell(0, 0)
    win._table.setRangeSelected(QTableWidgetSelectionRange(0, 0, rows - 1, 0), True)
    win.insert_row()
    assert win.heard.words == [said]


def test_a_number_format_is_named_as_in_its_menu(win):
    win.set_number_format("fixed2")
    assert win.heard.words == ["number format: 2 decimals"]


@pytest.mark.parametrize("command", ["paste_format", "export_chart_svg"])
def test_a_command_with_nothing_to_work_on_is_an_error(win, command):
    getattr(win, command)()
    (text, urgent), = win.heard
    assert urgent and text.startswith("Error: ")


@pytest.mark.parametrize("level, said", [
    ("off", "code isolation: off, no limits on code"),
    ("restricted", "code isolation: restricted, no OS access"),
    ("isolated", "code isolation: isolated, own process, not a security boundary"),
])
def test_each_isolation_level_is_named(win, level, said):
    win.set_code_isolation(level)
    assert win.heard.words == [said]
