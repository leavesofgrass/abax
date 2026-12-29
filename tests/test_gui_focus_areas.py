"""Getting around the main window by keyboard: F6, the tab order, frozen panes.

A real window runs offscreen; speech goes to a list through the announcer's
``post`` hook, so nothing makes a sound.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QDockWidget,
    QEvent,
    QKeyEvent,
    QLabel,
    QLineEdit,
    QPushButton,
    Qt,
    QVBoxLayout,
    QWidget,
)
from abax.gui.announce import ERROR, RESULT, Announcer  # noqa: E402
from abax.settings import Settings  # noqa: E402

Area = Qt.DockWidgetArea
HOME = ["Cell grid", "Formula bar", "Name box"]


class Rig:
    def __init__(self, app, **settings):
        from abax.gui.main_window import MainWindow

        self.app = app
        self.win = MainWindow(Settings(**settings))
        self.posted = []
        self.win._announcer = Announcer(self.win, post=self._post)
        self.win.show()
        self.win.activateWindow()
        app.processEvents()
        self.win._table.setCurrentCell(0, 0)
        self.win._table.setFocus()

    def _post(self, _source, text, assertive):
        self.posted.append((text, assertive))
        return True

    def words(self):
        return [text for text, _ in self.posted]

    def panel(self, title, area=Area.RightDockWidgetArea, fields=("First", "Second")):
        dock = QDockWidget(title, self.win)
        content = QWidget(dock)
        layout = QVBoxLayout(content)
        layout.addWidget(QLabel("Not a stop", content))
        for name in fields:
            field = QLineEdit(content)
            field.setAccessibleName(name)
            layout.addWidget(field)
        dock.setWidget(content)
        self.win.addDockWidget(area, dock)
        dock.show()
        self.app.processEvents()
        return dock

    def f6(self, shift=False):
        """Trigger the command F6 is bound to, and name what has the focus."""
        key = "Shift+F6" if shift else "F6"
        action, = [a for a in _actions(self.win.menuBar())
                   if a.shortcut().toString() == key]
        action.trigger()
        self.app.processEvents()
        return QApplication.focusWidget().accessibleName()


def _actions(menu):
    for action in menu.actions():
        if action.menu() is not None:
            yield from _actions(action.menu())
        else:
            yield action


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def make(app):
    rigs = []

    def _make(**settings):
        rigs.append(Rig(app, **settings))
        return rigs[-1]

    yield _make
    for rig in rigs:
        rig.win.hide()
        rig.win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture()
def rig(make):
    return make()


# --- F6 --------------------------------------------------------------------


def test_f6_goes_round_and_says_where(rig):
    assert [rig.f6() for _ in range(4)] == HOME[1:] + HOME[:2]
    assert rig.posted == [(name, False) for name in HOME[1:] + HOME[:2]]


def test_shift_f6_goes_the_other_way(rig):
    assert [rig.f6(shift=True) for _ in range(4)] == [
        "Name box", "Formula bar", "Cell grid", "Name box"]
    assert rig.words() == ["Name box", "Formula bar", "Cell grid", "Name box"]


def test_visible_panels_come_after_the_name_box(rig):
    rig.panel("Terminal", Area.BottomDockWidgetArea)
    rig.panel("Fields")
    rig.panel("Closed").hide()
    rig.panel("Nothing to focus", fields=())
    assert [rig.f6() for _ in range(5)] == [
        "Formula bar", "Name box", "First", "First", "Cell grid"]
    assert rig.words() == ["Formula bar", "Name box", "Fields", "Terminal", "Cell grid"]
    rig.posted.clear()
    for _ in range(3):
        rig.f6(shift=True)
    assert rig.words() == ["Terminal", "Fields", "Name box"]


def test_panels_sharing_a_place_are_each_visited(rig):
    """Bringing a tabbed panel to the front must not reshuffle the round."""
    one, two = rig.panel("One"), rig.panel("Two")
    rig.win.tabifyDockWidget(one, two)
    rig.app.processEvents()
    for _ in range(10):
        rig.f6()
    assert rig.words() == (HOME[1:] + ["One", "Two", "Cell grid"]) * 2


def test_a_panel_is_left_and_found_again_where_it_was(rig):
    dock = rig.panel("Fields")
    dock.widget().findChildren(QLineEdit)[1].setFocus()
    assert rig.f6() == "Cell grid"
    assert rig.f6(shift=True) == "Second"


def test_f6_from_anywhere_else_goes_to_the_grid(rig):
    for shift in (False, True):
        rig.win._tabs.setFocus()
        assert rig.f6(shift) == "Cell grid"


def test_f6_out_of_a_cell_being_edited_keeps_what_was_typed(rig):
    grid = rig.win._table
    QApplication.sendEvent(grid, QKeyEvent(
        QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, "7"))
    assert grid.state() == grid.State.EditingState
    assert rig.f6() == "Formula bar"
    assert rig.win._doc.workbook.sheet.get_raw(0, 0) == "7"
    assert not rig.win._mode.editing


def test_where_f6_went_is_not_the_last_message(rig):
    rig.win._set_status("Error: could not save", ERROR)
    rig.f6()
    assert rig.win._announcer.last_notice == "Error: could not save"
    assert rig.win.statusBar().currentMessage() == "Error: could not save"


@pytest.mark.parametrize("level", ["errors", "none"])
def test_f6_still_moves_when_results_are_silent(make, level):
    rig = make(announce_level=level)
    assert rig.f6() == "Formula bar"
    assert rig.posted == []


def test_the_palette_has_both_commands(rig):
    actions = rig.win._palette_actions()
    actions["Next area"]()
    actions["Previous area"]()
    assert rig.words() == ["Formula bar", "Cell grid"]


# --- Tab -------------------------------------------------------------------


def test_the_tab_order_is_the_reading_order(rig):
    first = rig.win._name_box
    names, widget = [], first
    while True:
        if (widget.isVisible() and widget.focusPolicy().value
                & Qt.FocusPolicy.TabFocus.value):
            names.append(widget.accessibleName())
        widget = widget.nextInFocusChain()
        if widget is first:
            break
    assert names == ["Name box", "Formula bar", "Cell grid", "Sheet tabs", "Add sheet"]


def test_the_add_sheet_button_is_named(rig):
    button, = [b for b in rig.win.centralWidget().findChildren(QPushButton)]
    assert (button.text(), button.accessibleName()) == ("+", "Add sheet")


# --- frozen panes ----------------------------------------------------------


def _overlays(rig, rows=2, cols=1):
    rig.win._frozen.freeze(rows, cols)
    views = rig.win._frozen._top, rig.win._frozen._left
    rig.app.processEvents()
    return views


def _where(rig, view, row, col):
    """Where ``view`` draws a cell, measured from the grid's own corner."""
    index = rig.win._model.index(row, col)
    return view.viewport().mapTo(rig.win._table, view.visualRect(index).topLeft())


def test_freezing_in_an_open_window_shows_the_views(rig):
    top, left = _overlays(rig)
    assert top.isVisible() and left.isVisible()


def test_a_frozen_cell_is_drawn_where_the_grid_draws_it(rig):
    top, left = _overlays(rig, rows=2, cols=1)
    table = rig.win._table
    def off(view, row, col):
        """How far ``view`` draws a cell from the grid's own, in pixels."""
        gap = _where(rig, view, row, col) - _where(rig, table, row, col)
        return max(abs(gap.x()), abs(gap.y()))

    # One pixel is the view's own border; a row is some twenty.
    assert off(top, 1, 3) <= 1
    assert off(left, 6, 0) <= 1

    table.verticalScrollBar().setValue(60)
    rig.app.processEvents()
    assert off(left, 9, 0) <= 1


def test_the_frozen_views_never_take_the_focus(rig):
    for view in _overlays(rig):
        for part in (view, *view.findChildren(QWidget)):
            assert not part.focusPolicy().value & Qt.FocusPolicy.StrongFocus.value
    assert rig.win._table.hasFocus()


def test_the_frozen_views_are_named_as_copies(rig):
    top, left = _overlays(rig)
    assert top.accessibleName() == "Frozen rows, a copy"
    assert left.accessibleName() == "Frozen columns, a copy"


def test_the_frozen_views_stay_put_when_the_cursor_moves(rig):
    """They share the grid's cursor, and must not scroll themselves to it."""
    top, left = _overlays(rig)
    rig.win._table.setCurrentCell(150, 20)
    rig.app.processEvents()
    assert top.verticalScrollBar().value() == 0
    assert left.horizontalScrollBar().value() == 0


@pytest.mark.parametrize("contrast", [False, True])
def test_the_frozen_views_lie_exactly_on_the_cells(make, contrast):
    rig = make(high_contrast=contrast)
    top, _left = _overlays(rig)
    assert top.pos() == rig.win._table.viewport().pos()


def test_result_kind_is_what_f6_uses():
    """Polite: an urgent message would cut off the reader naming the control."""
    from abax.gui import main_window

    assert main_window.AREA_KIND is RESULT
