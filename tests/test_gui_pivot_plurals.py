"""One row is "1 row", in the pivot dialog and the pivot sidebar."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import QApplication, QEvent  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen  # noqa: E402


@pytest.fixture()
def win():
    from abax.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    _win = MainWindow(Settings())
    sheet = _win._doc.workbook.sheet
    for r, row in enumerate([("Team", "Cost"), ("a", 1), ("a", 3)]):
        for c, text in enumerate(row):
            sheet.set_cell(r, c, str(text))
    _win.refresh_table()
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def test_the_count_helper():
    from abax.gui.dialogs._outcell import count

    assert [count(n, "row") for n in (0, 1, 2)] == ["0 rows", "1 row", "2 rows"]


def test_the_pivot_dialog_says_one_row(win):
    from abax.gui.dialogs.pivot_dialog import PivotDialog

    dialog = PivotDialog(win)
    dialog._range.setText("A1:B3")
    dialog._reload_columns()
    dialog._value.setCurrentIndex(1)
    dialog._out.setText("E1")
    heard = listen(win)
    dialog._apply()
    assert heard.words == ["1 row written at E1, Group by"]


def test_the_pivot_sidebar_says_one_row(win):
    from abax.gui.dialogs.pivot_sidebar import PivotSidebar

    heard = listen(win)
    dock = PivotSidebar(win)
    dock.add_to("rows", "Team")
    dock.add_to("values", "Cost")
    assert heard.words[-1] == "1 row by 2 columns"
    dock._out.setText("E1")
    dock.do_insert()
    assert heard.words[-1] == "1 row inserted at E1"
