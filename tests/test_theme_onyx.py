"""Onyx: the default theme, its contrast, and the lists that offer it."""

from __future__ import annotations

import hashlib
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from abax.gui import theming
from abax.settings import Settings
from abax.tui import textual_app
from abax.tui.themes import THEMES, _hex_to_256

ONYX = theming.PRESETS.get("onyx", theming.Theme())


def _luminance(red, green, blue):
    def linear(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)


def _rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _ratio(one, two):
    low, high = sorted((_luminance(*_rgb(one)), _luminance(*_rgb(two))))
    return (high + 0.05) / (low + 0.05)


# --- the default -------------------------------------------------------------


def test_a_new_install_starts_in_onyx():
    assert Settings().theme == Settings().tui_theme == "onyx"
    assert "onyx" in theming.PRESETS and "onyx" in THEMES and "onyx" in textual_app._HEX


def test_a_name_nobody_knows_is_shown_as_onyx():
    from abax.engine.document import Document
    from abax.tui.editor import TuiEditor

    assert theming.theme_for("no_such_theme") is theming.PRESETS["onyx"]
    editor = TuiEditor(Document())
    assert editor.theme_name == "onyx"
    editor.theme_name = "no such theme"
    pytest.importorskip("rich")
    wrong = textual_app.render_grid(editor, 60, 8)
    editor.theme_name = "onyx"
    assert wrong.spans == textual_app.render_grid(editor, 60, 8).spans


@pytest.mark.parametrize("name", theming.PRESETS)
def test_every_theme_still_loads(name):
    theme = theming.theme_for(name)
    assert theme is theming.PRESETS[name]
    text = theming._read_qss(name).format(**theme.tokens())
    assert theme.bg_primary in text and "{" in text


def test_onyx_is_first_everywhere():
    assert next(iter(theming.PRESETS)) == "onyx"


# --- contrast ----------------------------------------------------------------


@pytest.mark.parametrize("front, back, least", [
    ("fg_primary", "bg_primary", 7), ("fg_primary", "bg_secondary", 7),
    ("fg_primary", "bg_tertiary", 7),
    ("fg_secondary", "bg_primary", 4.5), ("fg_secondary", "bg_secondary", 4.5),
    ("selection_fg", "selection_bg", 4.5),
    ("error", "bg_primary", 4.5), ("accent", "bg_primary", 4.5),
    ("warning", "bg_primary", 4.5), ("success", "bg_primary", 4.5),
    ("border", "bg_primary", 3), ("border", "bg_secondary", 3),
    ("border", "bg_tertiary", 3), ("accent", "bg_tertiary", 3),
])
def test_onyx_contrast(front, back, least):
    colors = ONYX.tokens()
    assert _ratio(colors[front], colors[back]) >= least


def test_good_and_bad_are_told_apart_without_red_and_green():
    """Blue and a light orange red: the blue channel alone tells them apart."""
    good, bad = _rgb(ONYX.success), _rgb(ONYX.error)
    assert good[2] > good[0] and bad[0] > bad[2]


@pytest.mark.parametrize("role", ["lcd", "label", "dim", "accent", "banner", "cursor"])
def test_the_terminal_has_the_same_colors(role):
    true, page = textual_app._HEX["onyx"][role], textual_app._HEX["onyx"]["bg"]
    assert _ratio(true, page) >= 4.5
    assert true in ONYX.tokens().values() and page == ONYX.bg_primary
    # The 256-color number is near the same color: no channel more than a step off.
    index = THEMES["onyx"].roles[role][0]
    if index >= 232:
        near = (8 + 10 * (index - 232),) * 3
    else:
        steps = (0, 95, 135, 175, 215, 255)
        near = tuple(steps[(index - 16) // size % 6] for size in (36, 6, 1))
    assert all(abs(a - b) <= 40 for a, b in zip(near, _rgb(true)))
    assert _hex_to_256(true) >= 16


# --- the style sheet ---------------------------------------------------------


def test_the_other_themes_look_as_before():
    """Galaxy's style text, byte for byte as 0.1.21 made it."""
    galaxy = theming.PRESETS["galaxy"]
    assert galaxy == theming.Theme()
    text = theming._read_qss("galaxy").format(**galaxy.tokens())
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == (
        "db04ee113c8acfa0d4db2761030d5509e9fbbdedaa32ebd66e8b84e8bab7a21f")


class _App:
    def setStyleSheet(self, text):  # noqa: N802 (Qt name)
        self.text = text


def _applied(name):
    app = _App()
    theming.apply_theme(app, name, theming.theme_for(name).tokens())
    return app.text


def test_onyx_marks_a_selection_in_its_own_colors():
    text = _applied("onyx")
    # A field, the grid, and the rule for every text box.
    assert text.count("selection-background-color: #1c3554") == 3
    assert text.count("selection-color: #d6d6d6") == 2
    assert "selection-background-color: #7ab4f5" not in text
    menu = text[text.index("QMenu::item:selected"):]
    assert "background-color: #1c3554" in menu[:menu.index("}")]
    assert "border: 1px solid #7ab4f5" in text                      # focus is the accent
    own = text[text.rindex("QMenu::item:selected"):]
    assert "border: 1px solid #7ab4f5" in own[:own.index("}")]
    assert _applied("nowhere") == text


def test_galaxy_gets_no_extra_rule():
    assert _applied("galaxy") == theming._read_qss("galaxy").format(
        **theming.PRESETS["galaxy"].tokens())


# --- the lists ---------------------------------------------------------------


@pytest.fixture(scope="module")
def app():
    pytest.importorskip("abax.gui._qtcompat")
    from abax.gui._qtcompat import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture()
def make(app):
    from abax.gui._qtcompat import QEvent
    from abax.gui.main_window import MainWindow

    windows = []

    def _make(**settings):
        windows.append(MainWindow(Settings(**settings)))
        return windows[-1]

    yield _make
    for win in windows:
        win.hide()
        win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    app.setStyleSheet("")


def test_the_three_lists_agree(make):
    from abax.gui._qtcompat import QMenu
    from abax.gui.dialogs.preferences_dialog import _THEMES
    from abax.gui.dialogs.theme_dialog import _NICE

    win = make()
    menu = next(m for m in win.findChildren(QMenu) if m.title() == "&Theme")
    shown = [action.text() for action in menu.actions()]
    assert len(shown) == len(_THEMES) == len(_NICE) == len(theming.PRESETS)
    assert {key for key, _label in _THEMES} == set(_NICE) == set(theming.PRESETS)
    assert shown[0] == _THEMES[0][1] == next(iter(_NICE.values())) == "Onyx (default)"
    assert shown[1] == _THEMES[1][1] == _NICE["galaxy"] == "Galaxy"
    chosen = []
    win.set_theme = chosen.append
    for action in menu.actions():
        action.trigger()
    assert set(chosen) == set(theming.PRESETS) and chosen[0] == "onyx"


def test_preferences_offer_the_terminal_themes(make):
    from abax.gui.dialogs.preferences_dialog import PreferencesDialog

    dialog = PreferencesDialog(make())
    box = dialog._tui_theme
    names = [box.itemData(i) for i in range(box.count())]
    assert set(names) == set(THEMES) and names[0] == "onyx"
    assert box.currentData() == dialog._theme.currentData() == "onyx"
    assert box.itemText(0) == "Onyx (default)" and box.itemText(names.index("mono")) == "Mono"


def test_a_theme_preferences_does_not_know_is_kept(make):
    from abax.gui.dialogs.preferences_dialog import PreferencesDialog

    win = make(theme="my own", tui_theme="light")
    assert win._theme is theming.PRESETS["onyx"]
    dialog = PreferencesDialog(win)
    assert dialog._theme.currentText() == "my own" and dialog._tui_theme.currentText() == "light"
    dialog._on_ok()
    assert (win._settings.theme, win._settings.tui_theme) == ("my own", "light")


# --- the style sheet and the grid, drawn -------------------------------------


@pytest.mark.parametrize("kind", ["QLineEdit", "QPlainTextEdit"])
def test_selected_text_has_onyx_colors_in_every_text_box(app, kind):
    from abax.gui import _qtcompat
    from abax.gui._qtcompat import QColor

    theming.apply_theme(app, "onyx", ONYX.tokens())
    try:
        box = getattr(_qtcompat, kind)()
        box.ensurePolished()
        palette = box.palette()
        assert palette.highlight().color() == QColor("#1c3554")
        assert palette.highlightedText().color() == QColor("#d6d6d6")
    finally:
        app.setStyleSheet("")


def _selected_block(make, theme, **merge):
    """A window with B2:C3 selected and B2 current; the grid's view."""
    from abax.gui._qtcompat import QItemSelection, QItemSelectionModel

    win = make(theme=theme)
    sheet = win._doc.workbook.sheet
    for row in range(5):
        for col in range(5):
            sheet.set_cell(row, col, str(row * 10 + col))
    if merge:
        sheet.merge_cells(*merge["cells"])
    win.refresh_table()
    win.resize(700, 400)
    win.show()
    table = win._table
    table.setCurrentCell(1, 1)
    model = table.model()
    table.selectionModel().select(QItemSelection(model.index(1, 1), model.index(2, 2)),
                                  QItemSelectionModel.SelectionFlag.ClearAndSelect)
    return win, table


def _cell(view, row, col):
    """The colors of one drawn cell, as rows of names."""
    image = view.viewport().grab().toImage()
    rect = view.visualRect(view.model().index(row, col))
    return [[image.pixelColor(x, y).name() for x in range(rect.left(), rect.right() + 1)]
            for y in range(rect.top(), rect.bottom() + 1)]


def _ring(cell, width=2):
    """The colors in the outer ``width`` pixels of a cell."""
    return {color for y, line in enumerate(cell) for x, color in enumerate(line)
            if min(x, y, len(line) - 1 - x, len(cell) - 1 - y) < width}


def test_the_current_cell_stands_out_in_an_onyx_selection(make):
    win, table = _selected_block(make, "onyx")
    assert _ring(_cell(table, 1, 1)) == {"#7ab4f5"}
    inside = [line[2:-2] for line in _cell(table, 1, 1)[2:-2]]
    assert "#7ab4f5" not in {color for line in inside for color in line}
    for other in ((1, 2), (2, 1), (2, 2), (3, 3)):
        assert "#7ab4f5" not in _ring(_cell(table, *other))
    table.setCurrentCell(3, 3)
    assert _ring(_cell(table, 1, 1)) != {"#7ab4f5"} and "#7ab4f5" in _ring(_cell(table, 3, 3))


@pytest.mark.parametrize("style", ["windows11", "windowsvista", "fusion"])
def test_selected_cells_keep_light_text_in_every_style(app, make, style):
    """The Windows 11 style wrote it in the page's own black, on the dark blue."""
    before = app.style().objectName()
    if app.setStyle(style) is None:
        pytest.skip(f"no {style} style here")
    try:
        _win, table = _selected_block(make, "onyx")
        found = {color for line in _cell(table, 1, 2) for color in line}
        assert "#1c3554" in found and "#d6d6d6" in found
        inside = {color for line in _cell(table, 1, 2)[5:-5] for color in line[5:-5]}
        assert "#000000" not in inside
    finally:
        app.setStyle(before)


def test_a_merged_current_cell_is_outlined_whole(make):
    _win, table = _selected_block(make, "onyx", cells=(1, 1, 2, 2))
    table.setCurrentIndex(table.model().index(2, 2))   # inside the merge, never drawn
    assert table.currentRow() == 2
    cell = _cell(table, 1, 1)
    assert len(cell) > table.rowHeight(1)
    assert "#7ab4f5" in _ring(cell) <= {"#7ab4f5", "#3b82f6", "#ffffff"}   # the fill handle


def test_frozen_rows_show_the_current_cell_too(make):
    win, _table = _selected_block(make, "onyx")
    win._frozen.freeze(3, 0)
    assert _ring(_cell(win._frozen._top, 1, 1)) == {"#7ab4f5"}
    assert "#7ab4f5" not in _ring(_cell(win._frozen._top, 1, 2))


@pytest.mark.parametrize("theme", ["galaxy", "light", "nord"])
def test_the_other_themes_draw_the_current_cell_as_before(make, monkeypatch, theme):
    """Every pixel, with the outline code and without it.

    Also with nothing selected: the accent, which an outline would have, is the
    color of a selection in these themes, and would not show on one.
    """
    from abax.gui.grid import grid_view

    win, table = _selected_block(make, theme)
    win._frozen.freeze(0, 1)
    left = win._frozen._left

    def drawn():
        cells = []
        for row, col, view in ((1, 1, table), (1, 0, left)):
            for clear in (False, True):
                table.setCurrentCell(row, col)
                if clear:
                    table.clearSelection()
                cells += [_cell(view, row, col), _cell(table, 2, 2)]
        return cells

    now = drawn()
    monkeypatch.setattr(grid_view, "paint_current_outline", lambda *_a: None)
    assert drawn() == now
