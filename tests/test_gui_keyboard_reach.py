"""Everything a mouse click can do here, the keyboard can do too.

Each test names a thing that used to need a click, or that a key did in
silence: the undo history, the pivot areas, the project views, and a result
sent to a cell that does not exist.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.pm.taskmodel import Task  # noqa: E402
from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QEvent,
    QFocusEvent,
    QMessageBox,
    Qt,
)
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    _win = MainWindow(Settings())
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture()
def warned(monkeypatch):
    boxes = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda _w, _t, text: boxes.append(text)))
    return boxes


def _fill(win, rows):
    sheet = win._doc.workbook.sheet
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            sheet.set_cell(r, c, str(text))
    win.refresh_table()
    return sheet


def _focus(widget) -> None:
    QApplication.sendEvent(widget, QFocusEvent(QEvent.Type.FocusIn))


def _task(**kw):
    base = dict(row=1, id="T1", title="Write docs", status="Doing",
                assignee="Pat", priority="High", start=date(2026, 7, 6),
                due=date(2026, 7, 10), effort=8.0)
    return Task(**{**base, **kw})


def _model(win):
    from abax.gui.pm.common import TaskViewModel

    return TaskViewModel(_fill(win, [
        ("ID", "Title", "Status", "Assignee", "Due"),
        ("T1", "Write docs", "Doing", "Pat", "2026-07-10"),
        ("T2", "Test it", "Doing", "Sam", "2026-07-12"),
        ("T3", "Ship", "Done", "Pat", "2026-07-20")]))


# --- undo history ----------------------------------------------------------


def test_enter_jumps_to_an_entry_in_the_undo_history(win, monkeypatch):
    from abax.gui.dialogs.undo_history_dialog import UndoHistoryDialog

    jumps = []
    monkeypatch.setattr(win._doc, "undo_history", lambda: (["first", "second"], ["third"]))
    monkeypatch.setattr(win, "jump_undo", lambda n: jumps.append(("undo", n)))
    monkeypatch.setattr(win, "jump_redo", lambda n: jumps.append(("redo", n)))
    dialog = UndoHistoryDialog(win)
    dialog.refresh()

    dialog._list.setCurrentRow(0)
    press(dialog._list, Qt.Key.Key_Return)
    dialog._list.setCurrentRow(3)
    press(dialog._list, Qt.Key.Key_Space, " ")
    dialog._list.setCurrentRow(2)                  # "Current state" goes nowhere
    press(dialog._list, Qt.Key.Key_Enter)
    assert jumps == [("undo", 2), ("redo", 1)]
    assert "Enter" in dialog._hint.text() and "Click" not in dialog._hint.text()


# --- pivot sidebar ---------------------------------------------------------


def _sidebar(win):
    from abax.gui.dialogs.pivot_sidebar import PivotSidebar

    _fill(win, [("Team", "Cost"), ("a", 1), ("b", 2), ("a", 3)])
    dock = PivotSidebar(win)
    dock.add_to("rows", "Team")
    dock.add_to("values", "Cost")
    return dock


def test_remove_takes_the_field_from_the_area_last_used(win):
    dock = _sidebar(win)
    rows = dock._areas["rows"]
    rows.setCurrentRow(0)
    _focus(rows)                                   # then focus goes to the button
    heard = listen(win)
    dock._remove_selected()
    assert rows.count() == 0
    assert dock._areas["values"].count() == 1
    assert heard.words[0] == "Team removed from Rows"


def test_delete_removes_a_field_from_its_area(win):
    dock = _sidebar(win)
    rows = dock._areas["rows"]
    rows.setCurrentRow(0)
    press(rows, Qt.Key.Key_Delete)
    assert rows.count() == 0
    assert dock._areas["values"].count() == 1


# --- a result sent to a cell that does not exist ---------------------------


def _matrix(win):
    from abax.gui.dialogs.matrix_dialog import MatrixDialog

    _fill(win, [(1, 2), (3, 4)])
    dialog = MatrixDialog(win)
    dialog._a.setText("A1:B2")
    return dialog


def _ml(win):
    from abax.gui.dialogs.ml_dialog import MLDialog

    _fill(win, [(1, 1), (1.1, 1), (1, 1.2), (9, 9), (9.1, 9), (9, 9.3)])
    dialog = MLDialog(win)
    dialog._in.setText("A1:B6")
    dialog._param.setText("2")
    return dialog


def _signal(win):
    from abax.gui.dialogs.signal_dialog import SignalDialog

    _fill(win, [(2,), (-2,), (2,), (-2,)])
    dialog = SignalDialog(win)
    dialog._in.setText("A1:A4")
    return dialog


def _welch(win):
    dialog = _signal(win)
    for i in range(dialog._op.count()):
        if dialog._op.itemText(i).startswith("Welch PSD"):
            dialog._op.setCurrentIndex(i)
    return dialog


def _stats(win):
    from abax.gui.dialogs.stats_dialog import StatsDialog

    _fill(win, [(1,), (2,), (3,)])
    dialog = StatsDialog(win)
    dialog._in.setText("A1:A3")
    return dialog


def _pivot(win):
    from abax.gui.dialogs.pivot_dialog import PivotDialog

    _fill(win, [("Team", "Cost"), ("a", 1), ("b", 2), ("a", 3)])
    dialog = PivotDialog(win)
    dialog._range.setText("A1:B4")
    dialog._reload_columns()
    dialog._value.setCurrentIndex(1)
    return dialog


@pytest.mark.parametrize("make", [_matrix, _ml, _signal, _welch, _stats, _pivot])
def test_a_bad_output_cell_is_refused_in_words(win, warned, make):
    dialog = make(win)
    dialog._out.setText("nowhere")
    heard = listen(win)
    dialog._apply()                                # must not raise
    assert warned == ["Not a cell: nowhere"]
    assert heard == []                             # and no result is claimed


# --- project views ---------------------------------------------------------


def test_kanban_arrows_move_focus_to_the_card(win):
    from abax.gui.pm.kanban_view import KanbanView

    board = KanbanView(parent=win)
    board.setModel(_model(win))
    doing, done = (col.cards for col in board.columns())
    _focus(doing[0])
    press(board, Qt.Key.Key_Down)
    assert board.focusWidget() is doing[1]
    press(board, Qt.Key.Key_Right)
    assert board.focusWidget() is done[0]


def test_enter_opens_a_card_in_the_card_view(win):
    from abax.gui.pm.card_view import CardView

    grid = CardView(parent=win)
    grid.setModel(_model(win))
    opened = []
    grid.taskSelected.connect(opened.append)
    card = grid.card_widgets()[1]
    press(card, Qt.Key.Key_Return)
    assert opened == [card.task.row]


def test_enter_opens_the_day_that_tab_reached(win):
    from abax.gui.pm.calendar_view import CalendarView

    cal = CalendarView(parent=win)
    cal.setDate(2026, 7)
    cal.setTasks([_task()])
    opened = []
    cal.taskSelected.connect(opened.append)
    cell = next(c for c in cal._day_cells if c.day_date == date(2026, 7, 10))
    _focus(cell)
    press(cal, Qt.Key.Key_Return)
    assert opened == [1]


def test_enter_reads_the_tasks_behind_a_workload_cell(win):
    from abax.gui.pm.resource_view import ResourceView

    view = ResourceView(parent=win)
    view.setData({"Pat": {"2026-W28": 12.0}, "Sam": {"2026-W28": 0.0}})
    view.setTasks([_task(), _task(row=2, id="T2", title="Review", effort=4.0)])
    heard = listen(win)
    view._table.setCurrentCell(0, 0)
    press(view._table, Qt.Key.Key_Return)
    view._table.setCurrentCell(1, 0)
    press(view._table, Qt.Key.Key_Return)
    assert heard.words == [
        "Pat, 2026-W28, 2 tasks: Write docs, 8 hours; Review, 4 hours",
        "Sam, 2026-W28: no tasks",
    ]
    assert "mouse" not in view._table.accessibleDescription()
    assert "Enter" in view._table.accessibleDescription()


def test_the_gantt_and_timeline_read_percent_done_as_a_percentage(win):
    from abax.gui.pm import gantt_view, timeline_view

    half = _task(percent_done=50.0)
    assert gantt_view.done_fraction(half) == 0.5
    assert timeline_view.done_fraction(half) == 0.5


def test_a_workload_cell_says_over_capacity_in_words(win):
    from abax.gui.pm.resource_view import ResourceView

    view = ResourceView(parent=win)
    view.setData({"Pat": {"2026-W28": 50.0, "2026-W29": 10.0}})
    spoken = Qt.ItemDataRole.AccessibleTextRole
    assert view._table.item(0, 0).data(spoken) == "50 hours, over capacity"
    assert view._table.item(0, 1).data(spoken) == "10 hours"
    assert "color only" not in view._table.accessibleDescription()


# --- a range that does not exist, and a formula that runs away --------------


@pytest.mark.parametrize("make, field", [
    (_matrix, "_a"), (_ml, "_in"), (_signal, "_in"), (_welch, "_in"),
    (_stats, "_in"), (_pivot, "_range")])
def test_a_bad_input_range_is_refused_in_words(win, warned, make, field):
    dialog = make(win)
    dialog._out.setText("E1")
    getattr(dialog, field).setText("nowhere")
    heard = listen(win)
    dialog._apply()                                # must not raise
    assert warned == ["Not a range: nowhere"]
    assert heard == []


@pytest.mark.parametrize("expr, mode, said", [
    ("1/x", 1, "Division by zero while solving."),
    ("1/x", 2, "Division by zero while solving."),
    ("2^(x*99999)", 0, "The numbers grow too large to compute."),
])
def test_the_solver_refuses_a_runaway_formula_in_words(win, warned, expr, mode, said):
    from abax.gui.dialogs.solver_dialog import SolverDialog

    dialog = SolverDialog(win)
    dialog._expr.setText(expr)
    dialog._mode.setCurrentIndex(mode)
    dialog._a.setText("0")
    dialog._b.setText("4")
    dialog._x0.setText("0")
    heard = listen(win)
    dialog._apply()                                # must not raise
    assert warned == [said]
    assert heard == []
