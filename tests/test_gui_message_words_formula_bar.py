"""Text typed in the formula bar is kept when F6 or Tab leaves it without Enter."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from speech_rig import listen, press  # noqa: E402

from abax.gui._qtcompat import QApplication, QEvent, Qt  # noqa: E402
from abax.settings import Settings  # noqa: E402

KEPT = "Formula kept, not entered"
Key = Qt.Key


@pytest.fixture()
def win():
    from abax.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(Settings())
    window.show()
    window.activateWindow()
    app.processEvents()
    window._table.setCurrentCell(0, 0)
    window._formula_bar.setFocus()
    window.heard = listen(window)
    yield window
    window.hide()
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _type(win, text):
    for letter in text:
        press(win._formula_bar, text=letter)
    assert win._formula_bar.text() == text


LEAVE = {
    "F6": lambda win: win.focus_area(1),
    "Shift+F6": lambda win: win.focus_area(-1),
    "Tab": lambda win: press(win._formula_bar, Key.Key_Tab, "\t"),
    "Shift+Tab": lambda win: press(win._formula_bar, Key.Key_Backtab),
}


@pytest.mark.parametrize("key", LEAVE)
def test_leaving_keeps_the_text_and_says_so_once(win, key):
    _type(win, "12+3")
    LEAVE[key](win)
    assert not win._formula_bar.hasFocus()
    assert win._formula_bar.text() == "12+3"
    assert win._doc.workbook.sheet.get_raw(0, 0) == ""
    assert [one for one in win.heard if one[0] == KEPT] == [(KEPT, False)]
    assert win._announcer.last_notice == KEPT


def test_passing_through_again_does_not_repeat_it(win):
    _type(win, "12")
    for _ in range(4):                         # once round and out again
        win.focus_area(1)
    assert win.heard.words.count(KEPT) == 1


def test_more_typing_is_reported_again(win):
    _type(win, "12")
    win.focus_area(-1)
    win._formula_bar.setFocus()
    win._formula_bar.setCursorPosition(2)
    press(win._formula_bar, text="3")
    win.focus_area(-1)
    assert win.heard.words.count(KEPT) == 2


def test_the_kept_text_can_still_be_entered(win):
    _type(win, "12")
    win.focus_area(-1)
    win._formula_bar.setFocus()
    press(win._formula_bar, Key.Key_Return, "\r")
    assert win._doc.workbook.sheet.get_raw(0, 0) == "12"
    win._formula_bar.setFocus()
    win.focus_area(1)
    assert KEPT in win.heard.words and win.heard.words.count(KEPT) == 1


def test_nothing_typed_says_nothing(win):
    for leave in LEAVE.values():
        win._formula_bar.setFocus()
        leave(win)
    assert KEPT not in win.heard.words


def test_a_cell_changed_from_elsewhere_is_not_a_typed_formula(win):
    """The bar can be behind the cell, after an undo or a paste."""
    win._doc.workbook.sheet.set_cell(0, 0, "7")
    win.focus_area(1)
    assert KEPT not in win.heard.words


def test_escape_drops_the_text_and_says_nothing(win):
    _type(win, "12")
    press(win._formula_bar, Key.Key_Escape, "\x1b")
    assert win._formula_bar.text() == ""
    win._formula_bar.setFocus()
    win.focus_area(1)
    assert KEPT not in win.heard.words
