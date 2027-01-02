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
    ("border", "bg_primary", 3), ("accent", "bg_tertiary", 3),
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
    assert text.count("selection-background-color: #1c3554") == 2   # a field and the grid
    assert text.count("selection-color: #d6d6d6") == 2
    assert "selection-background-color: #7ab4f5" not in text
    menu = text[text.index("QMenu::item:selected"):]
    assert "background-color: #1c3554" in menu[:menu.index("}")]
    assert "border: 1px solid #7ab4f5" in text                      # focus is the accent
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
