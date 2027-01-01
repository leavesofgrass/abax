"""The project views name what they show, and say plainly what they do not.

The audit in ``test_gui_radio_accessibility.py`` opens each view empty. These
tests fill the views first, since cards, day cells and progress bars exist
only once there are tasks.
"""

from __future__ import annotations

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.pm.projects import Milestone, Project  # noqa: E402
from abax.core.pm.taskmodel import Task  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent, Qt  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

TODAY = date(2026, 7, 15)
ACC_TEXT = Qt.ItemDataRole.AccessibleTextRole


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


def _task(**kw):
    base = dict(row=1, id="T1", title="Write docs", status="Doing",
                assignee="Pat", priority="High", start=date(2026, 7, 1),
                due=date(2026, 7, 10), percent_done=40.0)
    return Task(**{**base, **kw})


def _fill_sheet(win):
    sheet = win._doc.workbook.sheet
    rows = [("ID", "Title", "Status", "Assignee", "Due"),
            ("T1", "Write docs", "Doing", "Pat", "2026-07-10"),
            ("T2", "Test it", "Doing", "Sam", "2026-07-12"),
            ("T3", "Ship", "Done", "Pat", "2026-07-20")]
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            sheet.set_cell(r, c, text)
    return sheet


def _model(win):
    from abax.gui.pm.common import TaskViewModel

    return TaskViewModel(_fill_sheet(win))


# --- words for one task ----------------------------------------------------


def test_a_task_is_described_in_words():
    from abax.gui.pm.common import describe_task

    assert describe_task(_task(), TODAY) == (
        "Status Doing. Due 2026-07-10, overdue. Assigned to Pat. "
        "Priority High. 40 percent done.")
    assert describe_task(Task(row=1, title="Bare"), TODAY).startswith("Status")


def test_a_milestone_and_a_task_due_later_say_so():
    from abax.gui.pm.common import describe_task

    words = describe_task(_task(milestone=True, due=date(2026, 8, 1)), TODAY)
    assert words.startswith("Milestone.")
    assert "overdue" not in words


# --- pictures --------------------------------------------------------------


@pytest.mark.parametrize("module, cls, name", [
    ("gantt_view", "GanttView", "Gantt chart"),
    ("timeline_view", "TimelineView", "Timeline chart"),
    ("roadmap_view", "RoadmapView", "Roadmap chart"),
])
def test_a_picture_says_it_is_visual_only(win, module, cls, name):
    mod = __import__(f"abax.gui.pm.{module}", fromlist=[cls])
    canvas = getattr(mod, cls)(parent=win)._canvas
    assert canvas.accessibleName() == name
    assert canvas.accessibleDescription().startswith("Visual only.")
    assert "sheet" in canvas.accessibleDescription()


def test_only_the_roadmap_says_that_arrow_keys_scroll(win):
    from abax.gui.pm.gantt_view import GanttView
    from abax.gui.pm.roadmap_view import RoadmapView
    from abax.gui.pm.timeline_view import TimelineView

    def says_scroll(cls):
        return "only scroll" in cls(parent=win)._canvas.accessibleDescription()

    assert says_scroll(RoadmapView)
    assert not says_scroll(GanttView) and not says_scroll(TimelineView)


def test_the_resource_view_is_named_as_a_table_not_a_picture(win):
    from abax.gui.pm.resource_view import ResourceView

    table = ResourceView(parent=win)._table
    assert table.accessibleName() == "Resource workload table"
    words = table.accessibleDescription()
    assert "over capacity is shown by color only" in words.lower()
    assert "visual only" not in words.lower()


# --- calendar --------------------------------------------------------------


def test_a_day_cell_lists_its_tasks(win):
    from abax.gui.pm.calendar_view import CalendarView

    cal = CalendarView(parent=win)
    cal.setDate(2026, 7)
    cal.setTasks([_task(), _task(row=2, title="Launch", milestone=True)])
    cells = {c.day_date: c for c in cal._day_cells}

    busy = cells[date(2026, 7, 10)]
    assert busy.accessibleName() == "2026-07-10 Friday, 2 tasks"
    assert "Write docs" in busy.accessibleDescription()
    assert "Launch, milestone" in busy.accessibleDescription()

    free = cells[date(2026, 7, 20)]
    assert free.accessibleName() == "2026-07-20 Monday"
    assert free.accessibleDescription() == "No tasks due."
    assert "Between a task's start and due dates." in (
        cells[date(2026, 7, 5)].accessibleDescription())
    assert "Outside this month." in (
        cells[date(2026, 6, 30)].accessibleDescription())


def test_a_task_added_to_a_day_is_named_too(win):
    from abax.gui.pm.calendar_view import CalendarView

    cell = CalendarView(parent=win)._day_cells[10]
    cell.addTask(_task(title="Late one"))
    assert "Late one" in cell.accessibleDescription()
    assert cell.accessibleName().endswith("1 task")


def test_the_calendar_speaks_the_month_it_turned_to(win):
    from abax.gui.pm.calendar_view import CalendarView

    cal = CalendarView(parent=win)
    cal.setDate(2026, 12)
    heard = listen(win)
    press(cal, Qt.Key.Key_PageDown)
    cal._prev_btn.click()
    assert heard == [("January 2027", False), ("December 2026", False)]
    assert not cal._month_label.accessibleName()   # its text is the name


# --- cards -----------------------------------------------------------------


def test_filled_card_views_pass_the_audit(win):
    from abax.gui.pm.card_view import CardView
    from abax.gui.pm.kanban_view import KanbanView
    from tests.test_gui_radio_accessibility import audit

    model = _model(win)
    for cls in (CardView, KanbanView):
        view = cls(parent=win)
        view.setModel(model)
        assert audit(view) == [], cls.__name__


def test_a_card_is_named_by_its_task(win):
    from abax.gui.pm.card_view import CardView
    from abax.gui.pm.kanban_view import KanbanView

    model = _model(win)
    board, grid = KanbanView(parent=win), CardView(parent=win)
    board.setModel(model)
    grid.setModel(model)
    cards = [c for col in board.columns() for c in col.cards]
    for card in cards + grid.card_widgets():
        assert card.accessibleName() == f"{card.task.title}, task card"
        assert f"Status {card.task.status}." in card.accessibleDescription()


def test_enter_opens_the_kanban_card_that_has_focus(win):
    from abax.gui.pm.kanban_view import KanbanView

    board = KanbanView(parent=win)
    board.setModel(_model(win))
    opened = []
    board.taskSelected.connect(opened.append)
    second = board.columns()[0].cards[1]
    QApplication.sendEvent(second, _focus_in())
    press(board, Qt.Key.Key_Return)
    assert opened == [second.task.row]


def _focus_in():
    from abax.gui._qtcompat import QFocusEvent

    return QFocusEvent(QEvent.Type.FocusIn)


# --- tables and tiles ------------------------------------------------------


def _project(**kw):
    return Project(name="Apollo", sheet="Sheet1", **kw)


def test_dashboard_numbers_carry_their_titles(win):
    from abax.gui.pm.dashboard import DashboardView

    dash = DashboardView(parent=win)
    project = _project(milestones=[Milestone(name="Launch", date="2026-08-01")])
    dash.setData([(project, [_task()])], TODAY)
    assert dash._kpi_overdue._value_label.accessibleName() == "Overdue: 1"
    assert dash._table.accessibleName() == "Project health"
    assert dash._table.item(0, 1).data(ACC_TEXT) == "40 percent"
    assert dash._table.cellWidget(0, 1).accessibleName() == "Apollo progress"
    assert dash._ms_list.text() == "Launch, 2026-08-01, Apollo"


def test_okr_rows_say_what_they_are(win):
    from abax.gui.pm.okr_view import KeyResult, Objective, OkrView

    view = OkrView(parent=win)
    view.setObjectives([Objective("Grow", [KeyResult("Users", 100, "25")])])
    assert view._table.accessibleName() == "Objectives and key results"
    assert view._table.item(0, 0).data(ACC_TEXT) == "Objective: Grow"
    assert view._table.item(1, 0).data(ACC_TEXT) == "Key result: Users"
    assert view._table.item(1, 3).data(ACC_TEXT) == "25 percent"
    assert view._table.cellWidget(1, 3).accessibleName() == "Users progress"


def test_a_budget_bar_says_over_budget_in_words(win):
    from abax.gui.pm.finance_view import FinanceView

    view = FinanceView(parent=win)
    view.setData({"per_project": [
        {"name": "Apollo", "budget": 100, "cost": 150, "pct_used": 150},
        {"name": "Gemini", "budget": 100, "cost": 50, "pct_used": 50}],
        "total_budget": 200}, {"PV": 10.0})
    over, under = (bar for _lbl, bar in view._bar_widgets)
    assert over.format() == "150 of 100, 150 percent, over budget"
    assert under.format() == "50 of 100, 50 percent"
    assert over.accessibleName() == "Apollo budget used"
    assert over.accessibleDescription() == over.format()
    assert view._tiles["PV"]._value.accessibleName() == "Planned value: 10.00"
    assert view._tiles["EV"]._value.accessibleName() == "Earned value: none"


# --- the panel and the setup dialog ----------------------------------------


def test_the_panel_names_its_project_list_and_tabs(win):
    from abax.gui.pm.view_host import PMViewHost

    host = PMViewHost(win)
    assert host._project_combo.accessibleName() == "Project"
    assert host._tabs.accessibleName() == "Project views"
    assert host._tabs.widget(0).text() == "Kanban view: choose a project"


def test_the_setup_dialog_lists_columns_by_letter(win):
    from abax.gui.pm.project_setup_dialog import ProjectSetupDialog

    _fill_sheet(win)
    dialog = ProjectSetupDialog(win, win._doc.workbook)
    assert "title: column B" in dialog._preview_label.text().split("\n")


def test_the_setup_dialog_says_why_it_stays_open(win):
    from abax.gui.pm.project_setup_dialog import ProjectSetupDialog

    win._doc.workbook.projects.add(_project())
    heard = listen(win)
    dialog = ProjectSetupDialog(win, win._doc.workbook)
    dialog._on_accept()
    dialog._name_edit.setText("Apollo")
    dialog._on_accept()
    assert heard == [("Error: project name is empty", True),
                     ("Error: name already in use: Apollo", True)]
    assert dialog.result_project() is None
