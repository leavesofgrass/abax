"""Tab on a focused chart leaves the chart; it never moves the cell behind it."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import QApplication, QEvent, Qt  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

Key = Qt.Key
SHIFT = Qt.KeyboardModifier.ShiftModifier


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    _win = MainWindow(Settings())
    _win._settings.chart_backend = "svg"
    sheet = _win._doc.workbook.sheet
    for row in range(5):
        sheet.set_cell(row, 0, str(row * 2))
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _focused_chart(win):
    win.insert_embedded_chart({"kind": "line", "source": "A1:A5", "labels": "",
                               "title": "Trend", "width": 320, "height": 200})
    chart = win._doc.workbook.sheet.charts[-1]
    overlay = win._chart_overlays._overlays[chart.id]
    win._table.setCurrentCell(1, 1)
    overlay.setFocus()
    assert win.focusWidget() is overlay
    return overlay


@pytest.mark.parametrize(("key", "mods"), [
    (Key.Key_Tab, Qt.KeyboardModifier.NoModifier),
    (Key.Key_Backtab, SHIFT),
])
def test_tab_leaves_the_chart_and_the_cell_stays(win, key, mods):
    overlay = _focused_chart(win)
    press(overlay, key, modifiers=mods)
    assert (win._table.currentRow(), win._table.currentColumn()) == (1, 1)
    assert win.focusWidget() is win._table


@pytest.mark.parametrize("label", ["007", "TRUE", "1e5", "=SUM(1,2)", "East", "3 apples"])
def test_a_text_label_stays_text_on_a_new_sheet(win, label):
    from abax.gui.dialogs.chart_data_dialog import _cell_input

    sheet = win._doc.workbook.sheet
    sheet.set_cell(8, 3, _cell_input(label))
    assert sheet.get_value(8, 3) == label


@pytest.mark.parametrize(("value", "typed"), [(90.0, "90"), (0.5, "0.5"), (None, "")])
def test_a_number_is_still_typed_as_a_number(value, typed):
    from abax.gui.dialogs.chart_data_dialog import _cell_input

    assert _cell_input(value) == typed


def test_next_chart_from_the_menu_says_there_are_none(win):
    heard = listen(win)
    for top in win.menuBar().actions():
        if top.text().replace("&", "") == "Insert":
            action = next(a for a in top.menu().actions()
                          if a.text().replace("&", "") == "Next chart")
            action.trigger()
    assert heard.words == ["No charts on this sheet"]
