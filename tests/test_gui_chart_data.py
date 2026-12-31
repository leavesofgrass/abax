"""Embedded charts by keyboard and by ear, and the chart data dialog."""

from __future__ import annotations

import csv
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.chartobj import describe_chart  # noqa: E402
from abax.core.science.chartdesc import Description, Table  # noqa: E402
from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QEvent,
    QFileDialog,
    QKeyEvent,
    QPushButton,
    Qt,
)
from abax.gui.dialogs.chart_data_dialog import (  # noqa: E402
    ChartDataDialog,
    open_chart_data,
)
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

Key = Qt.Key
CTRL = Qt.KeyboardModifier.ControlModifier
WORDS = Description("2 bars, highest East 90", "Sales.\nBar chart, 1 series, 2 bars.",
                    Table(("Region", "Sales"),
                          (("East", 90.0), ("West", 0.1 + 0.2), ("=SUM(1,2)", None),
                           ('=a"b', 3))))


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


def _insert(win, title="Trend", source="A1:A5", kind="line"):
    win.insert_embedded_chart({"kind": kind, "source": source, "labels": "",
                               "title": title, "width": 320, "height": 200})
    chart = win._doc.workbook.sheet.charts[-1]
    return chart, win._chart_overlays._overlays[chart.id]


def _hold(widget, key, times):
    """One press of Ctrl and ``key``, then ``times`` repeats while it is held."""
    press(widget, key, modifiers=CTRL)
    for _ in range(times):
        QApplication.sendEvent(widget, QKeyEvent(
            QEvent.Type.KeyPress, key, CTRL, "", True))


def _click(dialog, text):
    button = next(b for b in dialog.findChildren(QPushButton)
                  if b.text().replace("&", "") == text)
    button.click()


# --- the chart data dialog ------------------------------------------------------


def test_the_dialog_shows_the_words_and_a_table_with_headers(win):
    dialog = ChartDataDialog(win, "Sales", WORDS)
    assert dialog.windowTitle() == "Sales, chart data"
    assert dialog._summary.text() == WORDS.summary and dialog._summary.isReadOnly()
    assert dialog._long.toPlainText() == WORDS.long and dialog._long.isReadOnly()
    model = dialog._table.model()
    down, across = Qt.Orientation.Vertical, Qt.Orientation.Horizontal
    assert [model.headerData(c, across) for c in range(2)] == ["Region", "Sales"]
    assert [model.headerData(r, down) for r in range(2)] == ["East", "West"]
    assert [[model.index(r, c).data() for c in range(2)] for r in range(3)] == [
        ["East", "90"], ["West", "0.3"], ["=SUM(1,2)", ""]]
    spoken = model.index(2, 1).data(Qt.ItemDataRole.AccessibleTextRole)
    assert spoken == "blank"
    assert not model.flags(model.index(0, 0)) & Qt.ItemFlag.ItemIsEditable


def test_tab_is_never_trapped_in_the_dialog(win):
    dialog = ChartDataDialog(win, "Sales", WORDS)
    assert dialog._long.tabChangesFocus()
    assert not dialog._table.tabKeyNavigation()


def test_copy_description_copies_and_says_so(win):
    dialog = ChartDataDialog(win, "Sales", WORDS)
    heard = listen(win)
    _click(dialog, "Copy description")
    assert QApplication.clipboard().text() == f"{WORDS.summary}\n{WORDS.long}"
    assert heard == [("Description copied", False)]
    assert dialog._status.text() == "Description copied"


def test_data_goes_to_a_new_sheet_as_one_undo_step(win):
    workbook = win._doc.workbook
    dialog = ChartDataDialog(win, "Sales", WORDS)
    heard = listen(win)
    _click(dialog, "Data to new sheet")
    sheet = workbook.sheet
    assert sheet.name == "Chart data"
    assert [sheet.get_value(0, c) for c in range(2)] == ["Region", "Sales"]
    assert sheet.get_value(1, 1) == 90
    assert sheet.get_value(2, 1) == 0.1 + 0.2             # every digit
    assert sheet.get_value(3, 0) == "=SUM(1,2)"           # text, not a formula
    assert sheet.get_raw(3, 1) == ""
    assert sheet.get_value(4, 0) == '=a"b'
    assert heard.words[-1] == "Data is on new sheet Chart data"
    _click(dialog, "Data to new sheet")
    assert workbook.sheet.name == "Chart data 2"
    win.undo_edit()
    win.undo_edit()
    assert [s.name for s in win._doc.workbook.sheets] == ["Sheet1"]


def test_save_csv_is_utf_8(win, tmp_path, monkeypatch):
    path = tmp_path / "out.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(path), "")))
    words = Description("s", "l", Table(("Région", "Ω"), (("東", 1.5), ("b", None))))
    dialog = ChartDataDialog(win, "Sales", words)
    heard = listen(win)
    _click(dialog, "Save CSV")
    with open(path, encoding="utf-8", newline="") as fh:
        assert list(csv.reader(fh)) == [["Région", "Ω"], ["東", "1.5"], ["b", ""]]
    assert heard == [("Saved out.csv", False)]


def test_a_failed_save_and_an_empty_chart_are_errors(win, tmp_path, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "no" / "x.csv"), "")))
    dialog = ChartDataDialog(win, "Sales", WORDS)
    heard = listen(win)
    _click(dialog, "Save CSV")
    assert heard[-1][0].startswith("Error: not saved.") and heard[-1][1] is True
    empty = ChartDataDialog(win)
    for button in ("Save CSV", "Data to new sheet"):
        _click(empty, button)
        assert heard[-1] == ("Error: this chart has no data", True)
    assert len(win._doc.workbook.sheets) == 1


def test_a_long_table_is_not_built_cell_by_cell(win):
    table = Table(("X", "Y"), tuple((i, float(i)) for i in range(200_000)))
    dialog = ChartDataDialog(win, "Big", Description("s", "l", table))
    assert dialog._table.model().rowCount() == 200_000


# --- embedded charts ------------------------------------------------------------


def test_an_embedded_chart_is_named_and_described(win):
    chart, overlay = _insert(win)
    assert overlay.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert overlay.accessibleName() == "Trend"
    words = describe_chart(win._doc.workbook, "Sheet1", chart)
    assert overlay.accessibleDescription() == words.summary
    win._commit_cell(4, 0, "-50")                         # the words follow the data
    assert overlay.accessibleDescription() != words.summary
    assert "50" in overlay.accessibleDescription()


def test_an_edit_elsewhere_does_not_describe_the_chart_again(win, monkeypatch):
    _chart, overlay = _insert(win)
    asked = []
    words = win._chart_overlays.words
    monkeypatch.setattr(win._chart_overlays, "words",
                        lambda chart: asked.append(chart) or words(chart))
    win._commit_cell(20, 5, "7")
    assert asked == []
    win._commit_cell(4, 0, "-50")
    assert len(asked) == 1 and "50" in overlay.accessibleDescription()


@pytest.mark.parametrize("kind, source, name", [
    ("line", "A1:A5", "Line chart of A1 to A5"),
    ("qq", "A1:A5", "Normal Q-Q plot of A1 to A5"),
    ("bar", "Sheet1!A1:A5", "Bar chart of Sheet1, A1 to A5"),
    ("line", "", "Line chart, no data range"),
])
def test_a_chart_without_a_title_is_named_by_kind_and_range(win, kind, source, name):
    _chart, overlay = _insert(win, title="", source=source, kind=kind)
    assert overlay.accessibleName() == name


def test_a_broken_chart_says_what_is_wrong(win):
    _chart, overlay = _insert(win, source="Nope!A1:B2")
    assert overlay.accessibleDescription().startswith("Error: ")
    assert "Nope" in overlay.accessibleDescription()
    heard = listen(win)
    press(overlay, Key.Key_Return)
    assert heard[-1][0].startswith("Error: ") and heard[-1][1] is True
    assert not win.findChildren(ChartDataDialog)


@pytest.mark.parametrize("key", [Key.Key_Return, Key.Key_Enter, Key.Key_F2])
def test_enter_and_f2_open_the_chart_data(win, key):
    chart, overlay = _insert(win)
    press(overlay, key)
    [dialog] = win.findChildren(ChartDataDialog)
    assert dialog.windowTitle() == "Trend, chart data"
    assert dialog._words == describe_chart(win._doc.workbook, "Sheet1", chart)


def test_data_to_new_sheet_from_an_embedded_chart(win, app):
    """The chart goes away while its own dialog is open."""
    _chart, overlay = _insert(win)
    overlay.setFocus()
    press(overlay, Key.Key_Return)
    [dialog] = win.findChildren(ChartDataDialog)
    _click(dialog, "Data to new sheet")
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert win._chart_overlays.widgets() == []
    assert win.focusWidget() is win._table
    dialog.accept()


def test_ctrl_and_an_arrow_move_the_chart_and_say_where(win):
    chart, overlay = _insert(win)
    chart.anchor = (2, 3)
    heard = listen(win)
    for key, place in ((Key.Key_Right, "E3"), (Key.Key_Down, "E4"),
                       (Key.Key_Left, "D4"), (Key.Key_Up, "D3")):
        press(overlay, key, modifiers=CTRL)
        assert heard[-1] == (f"Moved to {place}", False)
    assert chart.anchor == (2, 3)
    assert len(heard) == 4
    win.undo_edit()                                       # one step a press
    assert win._doc.workbook.sheet.charts[0].anchor == (3, 3)


def test_a_held_arrow_speaks_when_it_stops_and_is_one_undo_step(win):
    chart, overlay = _insert(win)
    start = chart.anchor
    heard = listen(win)
    _hold(overlay, Key.Key_Down, 10)
    assert chart.anchor == (start[0] + 11, start[1])
    assert heard.words == ["Moved to C2"]
    overlay._settled.timeout.emit()
    assert heard.words == ["Moved to C2", "Moved to C12"]
    win.undo_edit()
    assert win._doc.workbook.sheet.charts[0].anchor == start


def test_the_edge_of_the_sheet_is_said_and_changes_nothing(win):
    chart, overlay = _insert(win)
    chart.anchor = (0, 0)
    before = win._doc.undo_history()[0]
    heard = listen(win)
    press(overlay, Key.Key_Up, modifiers=CTRL)
    assert heard.words == ["Edge of the sheet, at A1"]
    assert win._doc.undo_history()[0] == before
    _hold(overlay, Key.Key_Up, 3)                         # held there, it says the same
    overlay._settled.timeout.emit()
    assert set(heard.words) == {"Edge of the sheet, at A1"}


def test_a_move_skips_rows_a_filter_hides(win):
    chart, overlay = _insert(win)
    chart.anchor = (1, 3)
    for row in (2, 3):
        win._table.setRowHidden(row, True)
    press(overlay, Key.Key_Down, modifiers=CTRL)
    assert chart.anchor == (4, 3)


def test_a_moved_chart_stays_in_view(win):
    win.show()
    _chart, overlay = _insert(win)
    _hold(overlay, Key.Key_Down, 60)
    port = win._table.viewport().rect()
    assert port.contains(overlay.geometry().topLeft())


def test_keys_on_a_chart_never_reach_the_grid(win):
    chart, overlay = _insert(win)
    place = chart.anchor
    win._table.setCurrentCell(1, 0)
    for key, text in ((Key.Key_Delete, ""), (Key.Key_5, "5"), (Key.Key_Down, ""),
                      (Key.Key_Home, "")):
        press(overlay, key, text)
    assert win._doc.workbook.sheet.get_raw(1, 0) == "2"
    assert chart.anchor == place                          # a move needs Ctrl
    assert (win._table.currentRow(), win._table.currentColumn()) == (1, 0)
    assert win._table.state() != win._table.State.EditingState


def test_escape_goes_back_to_the_grid(win):
    _chart, overlay = _insert(win)
    overlay.setFocus()
    assert win.focusWidget() is overlay
    mode = win._mode
    press(overlay, Key.Key_Escape)
    assert win.focusWidget() is win._table
    assert win._mode == mode


def test_the_focus_is_visible(win, monkeypatch):
    _chart, overlay = _insert(win)
    plain = overlay.grab().toImage()
    monkeypatch.setattr(type(overlay), "hasFocus", lambda self: True)
    assert overlay.grab().toImage() != plain


def test_a_deleted_chart_hands_its_focus_to_the_grid(win):
    chart, overlay = _insert(win)
    overlay.setFocus()
    win.delete_embedded_chart(chart)
    assert win.focusWidget() is win._table


def test_another_sheets_chart_is_another_control(win):
    """Both are called chart1; the focus must not jump between them unsaid."""
    _chart, overlay = _insert(win)
    win._doc.workbook.add_sheet("Two")
    win._doc.workbook.active = 1
    win.refresh_table()
    _other, second = _insert(win, title="Other")
    second.setFocus()
    win._doc.workbook.active = 0
    win.refresh_table()
    assert win.focusWidget() is win._table
    assert win._chart_overlays.widgets()[0].accessibleName() == "Trend"


def test_mouse_moves_and_resizes_are_spoken(win):
    chart, overlay = _insert(win)
    heard = listen(win)
    overlay.move(win._table.columnViewportPosition(4) + 2,
                 win._table.rowViewportPosition(3) + 2)
    win._chart_overlays.commit_move(overlay)
    assert heard.words[-1] == "Moved to E4"
    overlay.resize(300, 180)
    win._chart_overlays.commit_resize(overlay)
    assert heard.words[-1] == "Resized to 300 by 180 pixels"


def test_the_missing_matplotlib_hint_is_spoken(win, app, monkeypatch):
    import abax.engine.chartmpl as chartmpl

    monkeypatch.setattr(chartmpl, "HAS_MATPLOTLIB", False)
    win._settings.chart_backend = "matplotlib"
    heard = listen(win)
    _insert(win)
    app.processEvents()
    assert any("matplotlib is not installed" in text for text in heard.words)


# --- next chart -----------------------------------------------------------------


def test_next_chart_goes_round_and_says_each_name(win):
    first = _insert(win, title="One")[1]
    second = _insert(win, title="Two")[1]
    heard = listen(win)
    seen = []
    for _ in range(3):
        win.focus_next_chart()
        seen.append(win.focusWidget())
    assert seen == [first, second, first]
    assert heard.words == ["One, chart 1 of 2", "Two, chart 2 of 2", "One, chart 1 of 2"]


def test_next_chart_goes_on_from_the_chart_in_focus(win):
    first = _insert(win, title="One")[1]
    second = _insert(win, title="Two")[1]
    first.setFocus()
    win.focus_next_chart()
    assert win.focusWidget() is second


def test_next_chart_brings_the_chart_into_view(win):
    win.show()
    chart, overlay = _insert(win)
    chart.anchor = (120, 2)
    win.refresh_table()
    port = win._table.viewport().rect()
    assert not port.intersects(overlay.geometry())
    win.focus_next_chart()
    assert port.contains(overlay.geometry())


def test_next_chart_is_not_left_under_frozen_rows(win):
    win.show()
    chart, overlay = _insert(win)
    chart.anchor = (60, 2)
    win.refresh_table()
    win._frozen.freeze(4, 0)
    bar = win._table.verticalScrollBar()
    bar.setValue(bar.maximum())
    win.focus_next_chart()
    assert overlay.y() >= sum(win._table.rowHeight(r) for r in range(4)) > 0


def test_next_chart_says_when_there_is_none(win):
    heard = listen(win)
    win.focus_next_chart()
    assert heard.words == ["No charts on this sheet"]
    chart, _overlay = _insert(win)
    win.delete_embedded_chart(chart)
    win.focus_next_chart()
    assert heard.words[-1] == "No charts on this sheet"


def test_open_chart_data_returns_at_once(win):
    dialog = open_chart_data(win, "Sales", WORDS)
    assert isinstance(dialog, ChartDataDialog)
    dialog.accept()
