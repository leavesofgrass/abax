"""Commands that later lanes added are reachable from a menu and the palette."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from speech_rig import listen  # noqa: E402

from abax.gui._qtcompat import QApplication, QEvent  # noqa: E402
from abax.settings import Settings  # noqa: E402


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


def _menu_action(window, menu_title: str, text: str):
    """The action with this text, mnemonic marks left out, in the named menu."""
    for top in window.menuBar().actions():
        if top.text().replace("&", "") != menu_title:
            continue
        for action in top.menu().actions():
            if action.text().replace("&", "") == text:
                return action
    return None


@pytest.mark.parametrize(
    ("menu", "text"),
    [("Insert", "Next chart"), ("File", "File notes...")],
)
def test_the_command_is_in_its_menu(win, menu, text):
    assert _menu_action(win, menu, text) is not None


@pytest.mark.parametrize("name", ["Next chart", "File notes..."])
def test_the_command_is_in_the_palette(win, name):
    assert name in win._palette_actions()


def test_file_notes_from_the_menu_says_when_there_are_none(win):
    _menu_action(win, "File", "File notes...").trigger()
    assert "no notes about this file" in win.heard.words


def test_next_chart_from_the_menu_says_when_there_are_none(win):
    before = len(win.heard)
    _menu_action(win, "Insert", "Next chart").trigger()
    assert len(win.heard) > before


def test_a_menu_has_no_mnemonic_twice_among_the_new_entries(win):
    """The two new entries do not take a letter another entry in their menu has."""
    for menu, text in (("Insert", "Next chart"), ("File", "File notes...")):
        action = _menu_action(win, menu, text)
        letter = action.text()[action.text().index("&") + 1].lower()
        for top in win.menuBar().actions():
            if top.text().replace("&", "") != menu:
                continue
            others = [
                a.text()
                for a in top.menu().actions()
                if a is not action and "&" in a.text()
            ]
            taken = [t[t.index("&") + 1].lower() for t in others]
            assert letter not in taken
