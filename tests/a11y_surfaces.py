"""What the accessibility audit opens, and what it leaves out and why.

Data for ``test_gui_radio_accessibility.py``. The audit finds every ``QDialog``
and ``QDockWidget`` under ``abax/gui`` by itself and builds it as
``cls(window)``, so an ordinary new dialog needs no entry here. Add one when:

- it is built some other way, or is not a dialog: ``BUILDERS``;
- a file only defines parts of another surface: ``PART_OF``;
- it cannot be built in a test at all: ``NOT_BUILT``, with the reason.

``a11y_pending.txt`` beside this file lists the files whose controls are not
all named yet. When a file is finished, delete its line there. Paths are
relative to ``abax/gui``, with forward slashes.
"""

from __future__ import annotations

from pathlib import Path

PENDING_FILE = Path(__file__).with_name("a11y_pending.txt")


def pending() -> set[str]:
    """The files still waiting for names; ``#`` lines are comments."""
    lines = PENDING_FILE.read_text(encoding="utf-8").splitlines()
    return {ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")}


def _overlay(_cls, win):
    """A real embedded chart, floating over the grid."""
    win._settings.chart_backend = "svg"
    for row in range(5):
        win._doc.workbook.sheet.set_cell(row, 0, str(row * 2))
    win.insert_embedded_chart({"kind": "line", "source": "A1:A5", "labels": "",
                               "title": "Trend", "width": 320, "height": 200})
    return win._chart_overlays.widgets()[0]


def _adopt(widget, win):
    """Give a parentless panel to the window, which then owns its deletion."""
    widget.setParent(win)
    return widget


def _child(cls, win):
    return cls(parent=win)


#: ``{class name: build(cls, window)}``
BUILDERS = {
    "MainWindow": lambda _cls, win: win,
    "ChartOverlay": _overlay,
    "CommandPalette": lambda cls, win: cls(win, {"Save": lambda: None}),
    "AlgebraicFaceplate": _child,
    "TIFaceplate": _child,
    "CalculatorPanel": lambda cls, win: _adopt(cls(win), win),
    "ProgramPanel": _child,
    "PmScenarioDialog": lambda cls, win: cls(win, []),
    "ProjectSetupDialog": lambda cls, win: cls(win, win._doc.workbook),
    "CalendarView": _child,
    "CardView": _child,
    "DashboardView": _child,
    "FinanceView": _child,
    "GanttView": _child,
    "KanbanView": _child,
    "OkrView": _child,
    "ResourceView": _child,
    "RoadmapView": _child,
    "TimelineView": _child,
}

#: ``{file: the surface its widgets are audited in}``
PART_OF = {
    "calc/faceplate.py": "CalculatorPanel",
    "dialogs/_graphpanel.py": "CircuitDialog",
    "dialogs/_xyplot.py": "ExposureDialog",
    "grid/grid_view.py": "MainWindow",
}

#: ``{file: why a test cannot build it}``. Names there are checked by hand.
NOT_BUILT = {
    "calc/image_faceplate.py": "needs calculator pictures abax does not ship",
    "console/ptyterminal.py": "starts a real shell",
    "console/terminal.py": "starts a real shell",
}
