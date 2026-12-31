"""What the main window says aloud, and what it only shows.

A real window runs offscreen. Speech goes to a list through the announcer's
``post`` hook, so nothing makes a sound, and time comes from a fake clock, so
the announcer's repeat and progress limits cannot hide a fault.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

import abax.gui as gui_package  # noqa: E402
from abax.gui import _qtcompat, main_window, mixin_io, mixin_tools  # noqa: E402
from abax.gui._qtcompat import QApplication, QDialog, QEvent, QKeyEvent, Qt  # noqa: E402
from abax.gui.announce import ERROR, RESULT, Announcer  # noqa: E402
from abax.gui.modes import Mode  # noqa: E402
from abax.settings import Settings  # noqa: E402

Key = Qt.Key
NONE = Qt.KeyboardModifier.NoModifier


class Clock:
    """Each reading is ``step`` seconds after the last; ten makes nothing a repeat."""

    def __init__(self, step=10.0):
        self.now = 0.0
        self.step = step

    def __call__(self):
        self.now += self.step
        return self.now


class Rig:
    def __init__(self, app, **settings):
        self.app = app
        self.win = main_window.MainWindow(Settings(**settings))
        self.clock = Clock()
        self.posted = []
        self.win._announcer = Announcer(self.win, clock=self.clock, post=self._post)
        self.grid = self.win._table

    def _post(self, source, text, assertive):
        self.posted.append((text, assertive))
        return True

    def show(self):
        self.win.show()
        self.win.activateWindow()
        self.app.processEvents()
        self.grid.setCurrentCell(0, 0)
        self.grid.setFocus()
        return self

    def words(self):
        return [text for text, _ in self.posted]

    def shown(self):
        return self.win.statusBar().currentMessage()

    def press(self, text="", key=0):
        QApplication.sendEvent(
            self.grid, QKeyEvent(QEvent.Type.KeyPress, key, NONE, text))

    def visual_from(self, row, col):
        """Normal, then Visual, with the cursor on one cell and nothing said yet."""
        self.grid.setCurrentCell(row, col)
        self.press("\x1b", Key.Key_Escape)
        self.press("v")
        assert self.win._mode.mode is Mode.VISUAL
        self.posted.clear()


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
    return make().show()


def _answer(monkeypatch, text):
    monkeypatch.setattr(_qtcompat.QInputDialog, "getText",
                        staticmethod(lambda *a, **k: (text, True)))


# --- errors, results and echo ----------------------------------------------


def test_an_error_interrupts_and_says_error_first(rig, monkeypatch):
    _answer(monkeypatch, "???")
    rig.win.show_goto()
    assert rig.posted == [("Error: not a cell or range: ???", True)]
    assert rig.shown() == "Error: not a cell or range: ???"


def test_a_result_is_spoken_and_waits_its_turn(rig):
    rig.win.copy_selection()
    assert rig.posted == [("copied 1 row, 1 column", False)]


def test_a_cut_is_one_message(rig):
    rig.win.cut_selection()
    assert rig.words() == ["cut"]


def test_moving_the_cursor_is_not_spoken(rig):
    rig.press(key=Key.Key_Down)
    rig.press(key=Key.Key_Right)
    rig.grid.selectRow(3)                      # an aggregate readout, still an echo
    assert rig.posted == []


def test_errors_only_silences_results_and_keeps_errors(make, monkeypatch):
    rig = make(announce_level="errors").show()
    rig.win.copy_selection()
    assert rig.posted == []
    assert rig.shown() == "copied 1 row, 1 column"
    _answer(monkeypatch, "???")
    rig.win.show_goto()
    assert rig.posted == [("Error: not a cell or range: ???", True)]


@pytest.mark.parametrize("action, said", [
    ("merge_selection", "Error: select two or more cells to merge"),
    ("unmerge_selection", "Error: no merged cells in the selection"),
    ("export_iq_svg", "Error: select I numbers, or I and Q"),
])
def test_a_command_that_cannot_run_is_an_error_even_at_errors_only(make, action, said):
    rig = make(announce_level="errors").show()
    getattr(rig.win, action)()
    assert rig.posted == [(said, True)]


def test_the_saved_label_follows_a_change_made_behind_a_message(rig):
    label = rig.win._sb_dirty
    assert label.text() == "Saved"
    rig.win._doc.mark_dirty()                  # as New project and its kin do
    rig.win._set_status("project 'Plan' created", RESULT)
    assert label.text() == "Unsaved"
    assert label.accessibleDescription() == "Unsaved"


def test_a_sheet_change_is_spoken_unless_the_tabs_have_the_focus(rig):
    wb = rig.win._doc.workbook
    wb.add_sheet("Two")
    rig.win.refresh_table()
    rig.win._tabs.setCurrentIndex(1)
    assert rig.words() == ["sheet: Two"]
    rig.win._tabs.setFocus()                   # the reader names the tab itself
    rig.win._tabs.setCurrentIndex(0)
    assert rig.words() == ["sheet: Two"]


def test_a_theme_previewed_in_a_dialog_is_left_to_the_dialog(rig):
    dialog = QDialog(rig.win)
    dialog.setModal(True)
    dialog.show()
    rig.win.set_theme("nord")
    assert rig.posted == []
    dialog.hide()
    rig.win.set_theme("dracula")
    assert rig.words() == ["theme: dracula"]


# --- recalculation and progress --------------------------------------------


def test_recalculating_is_spoken_but_not_for_live_data(rig):
    rig.win._recalculate()
    assert rig.words() == ["recalculated"]
    rig.posted.clear()
    rig.win._live_generation = -1              # as if a new value had arrived
    rig.win._poll_live_data()
    assert rig.win._live_generation != -1
    assert rig.posted == []


def test_a_recalculation_that_does_not_settle_is_an_error(make, monkeypatch):
    rig = make(calc_iterative=True).show()
    monkeypatch.setattr(rig.win._doc.workbook, "recalculate_iterative",
                        lambda: (100, False))
    rig.win._recalculate()
    (text, assertive), = rig.posted
    assert assertive and text.startswith("Error: not settled after 100 passes")


@pytest.mark.parametrize("seconds, spoken", [
    (3.0, ["25 percent, recalculating...", "50 percent, recalculating...",
           "75 percent, recalculating...", "recalculated"]),
    # A second apart, every other one is within two seconds of the last spoken.
    (1.0, ["25 percent, recalculating...", "75 percent, recalculating...",
           "recalculated"]),
])
def test_a_long_recalculation_speaks_quarters_and_the_end(
        rig, monkeypatch, seconds, spoken):
    monkeypatch.setattr(mixin_tools, "_RECALC_DIALOG_CELLS", 0)
    rig.clock.step = 0.0

    def recalculate(*, should_cancel, progress):
        for done in range(0, 101, 5):
            if done and done % 25 == 0:
                rig.clock.now += seconds
            progress(done, 100)
        return True

    monkeypatch.setattr(rig.win._doc.workbook, "recalculate", recalculate)
    rig.win._recalculate()
    assert rig.words() == spoken


def test_file_progress_speaks_every_two_seconds_and_always_the_end(rig, tmp_path):
    rig.clock.step = 0.0
    rig.win._begin_progress("saving book.abax...")
    shown = []
    for percent in range(0, 80, 5):            # 0.1 s apart, so all inside 2 s
        rig.clock.now += 0.1
        rig.win._on_io_progress(percent)
        if rig.shown() not in shown:
            shown.append(rig.shown())
    assert rig.words() == ["saving book.abax..."]
    assert shown == ["saving book.abax...", "25 percent, saving book.abax...",
                     "50 percent, saving book.abax...", "75 percent, saving book.abax..."]
    rig.win._save_succeeded(tmp_path / "book.abax")
    assert rig.words() == ["saving book.abax...", "saved book.abax"]


def test_slow_file_progress_speaks_each_quarter_once(rig):
    rig.win._begin_progress("saving book.abax...")
    for percent in (10, 30, 40, 60, 90, 95):
        rig.win._on_io_progress(percent)
    assert rig.words() == ["saving book.abax...", "25 percent, saving book.abax...",
                           "50 percent, saving book.abax...",
                           "75 percent, saving book.abax..."]
    rig.win._begin_progress("opening b.abax...")   # the next one starts over
    rig.win._on_io_progress(30)
    assert rig.words()[-1] == "25 percent, opening b.abax..."


def test_a_failed_file_operation_can_be_read_back(rig, monkeypatch):
    monkeypatch.setattr(mixin_io.QMessageBox, "critical", staticmethod(lambda *a: None))
    rig.win._begin_progress("opening book.abax...")
    rig.win._on_io_error("no such file\nmore detail")
    assert rig.posted[-1] == ("Error: no such file", True)
    assert rig.win._announcer.last_notice == "Error: no such file"


@pytest.mark.parametrize("response, text", [
    ({"error": "Traceback\n  line 1\nZeroDivisionError: division by zero\n"},
     "Error: Macro: ZeroDivisionError: division by zero"),
    ({"crashed": True}, "Error: Macro: the worker process exited"),
])
def test_a_failed_macro_can_be_read_back(rig, monkeypatch, response, text):
    monkeypatch.setattr(_qtcompat.QMessageBox, "critical", staticmethod(lambda *a: None))
    rig.win._begin_progress("running macro m...")
    rig.win._macro_finished(response, "m")
    assert rig.posted[-1] == (text, True)
    assert rig.win._announcer.last_notice == text


# --- Read status -----------------------------------------------------------


def _menu_actions(menu):
    for action in menu.actions():
        if action.menu() is not None:
            yield from _menu_actions(action.menu())
        else:
            yield action


def _read_status_action(win):
    key = main_window.READ_STATUS_KEY
    action, = [a for a in _menu_actions(win.menuBar()) if a.shortcut().toString() == key]
    return action


def test_read_status_repeats_the_last_error_or_result(rig):
    rig.win._set_status("Error: could not save", ERROR)
    rig.press(key=Key.Key_Down)
    assert rig.shown() == "A2"
    rig.posted.clear()
    _read_status_action(rig.win).trigger()
    assert rig.words() == ["Error: could not save"]
    assert rig.shown() == "Error: could not save"
    rig.win._palette_actions()["Read status"]()
    assert rig.words() == ["Error: could not save"] * 2


def test_read_status_reads_the_last_message_when_nothing_happened_yet(rig):
    rig.press(key=Key.Key_Down)
    rig.win.read_status()
    assert rig.words() == ["A2"]


# --- modes -----------------------------------------------------------------


def test_turning_vim_off_in_normal_speaks_once(rig):
    rig.press("\x1b", Key.Key_Escape)
    rig.posted.clear()
    rig.win.set_vim_mode(False)
    assert rig.posted == [("Insert mode", True)]
    assert rig.shown() == "vim mode: off"


def test_vim_keys_on_and_off_are_spoken_when_the_mode_stays(rig):
    rig.win.set_vim_mode(False)
    rig.win.set_vim_mode(True)
    assert rig.posted == [("vim mode: off", False), ("vim mode: on", False)]


def test_an_error_followed_by_escape_can_still_be_read(rig):
    rig.win._set_status("Error: could not save", ERROR)
    rig.press("\x1b", Key.Key_Escape)
    announcer = rig.win._announcer
    assert announcer.last_notice == announcer.last_message == "Error: could not save"
    rig.posted.clear()
    rig.win.read_status()
    assert rig.words() == ["Error: could not save"]


def test_visual_speaks_the_range_once_per_change(rig):
    rig.win._set_status("saved book.abax", RESULT)
    rig.visual_from(2, 2)
    rig.press("j")
    rig.press("j")
    rig.press(key=Key.Key_Right)
    rig.press("h")
    assert rig.posted == [("C3 to C4, 2 cells", False), ("C3 to C5, 3 cells", False),
                          ("C3 to D5, 6 cells", False), ("C3 to C5, 3 cells", False)]
    assert rig.win._announcer.last_notice == "saved book.abax"


def test_a_key_that_changes_no_range_says_nothing(rig):
    rig.visual_from(0, 0)
    rig.press("k")
    rig.press("h")
    assert rig.posted == []
    rig.press("j")
    rig.press("k")
    assert rig.words() == ["A1 to A2, 2 cells", "A1, 1 cell"]


def test_movement_in_normal_speaks_no_range(rig):
    rig.press("\x1b", Key.Key_Escape)
    rig.posted.clear()
    rig.press("j")
    assert rig.posted == []


# --- startup ---------------------------------------------------------------


def test_a_binding_that_cannot_speak_says_so_once(make, monkeypatch):
    monkeypatch.setattr(main_window, "ANNOUNCE_SUPPORTED", False)
    rig = make()
    assert rig.shown() == "Announcements need PySide6"
    rig.show()
    QApplication.sendEvent(rig.win, QEvent(QEvent.Type.ActivationChange))
    assert rig.words() == ["Announcements need PySide6"]


def test_a_broken_init_file_is_an_error_once_the_window_is_active(make, monkeypatch):
    from abax import userconfig

    config = userconfig.load_user_config()
    config.errors.append("NameError: x\nmore detail")
    monkeypatch.setattr(userconfig, "load_user_config", lambda: config)
    rig = make()
    assert rig.shown() == "Error: init.py: NameError: x"
    assert rig.posted == []                    # no reader is listening yet
    rig.show()
    assert rig.posted == [("Error: init.py: NameError: x", True)]


def test_building_the_window_speaks_nothing(app, monkeypatch):
    posted = []
    monkeypatch.setattr(_qtcompat, "post_announcement",
                        lambda *a: posted.append(a) or True)
    monkeypatch.setattr(main_window.MainWindow, "apply_dyslexic_font",
                        lambda self, *a, **k: self._set_status("font: X", RESULT))
    win = main_window.MainWindow(Settings(dyslexic_font=True))
    assert posted == []
    win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


# --- the status labels -----------------------------------------------------


def test_every_status_label_describes_its_own_text(rig, tmp_path):
    win = rig.win
    labels = (win._sb_vim, win._sb_theme, win._sb_dirty)

    def texts():
        for label in labels:
            assert label.accessibleDescription() == label.text()
        return [label.text() for label in labels[1:]]

    assert texts() == [win._settings.theme, "Saved"]
    win.set_theme("nord")
    win._commit_cell(0, 0, "x")
    assert texts() == ["nord", "Unsaved"]
    win._save_succeeded(tmp_path / "book.abax")
    assert texts() == ["nord", "Saved"]


def test_the_progress_bar_has_a_name(rig):
    assert rig.win._progress.accessibleName() == "Progress"


# --- every call site -------------------------------------------------------

_FILES = sorted(p for p in Path(gui_package.__file__).parent.glob("*.py")
                if p.name == "main_window.py" or p.name.startswith("mixin_"))


def _openings(node):
    """The literal text each form of a message starts with; None if computed."""
    if isinstance(node, ast.IfExp):
        return _openings(node.body) + _openings(node.orelse)
    if isinstance(node, ast.BinOp):
        return _openings(node.left)
    if isinstance(node, ast.JoinedStr):
        return _openings(node.values[0])
    return [node.value if isinstance(node, ast.Constant) else None]


def _status_calls(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_set_status"):
            yield node


@pytest.mark.parametrize("path", _FILES, ids=lambda p: p.stem)
def test_every_message_names_its_kind_and_starts_with_a_word(path):
    for call in _status_calls(path):
        where = f"{path.name}:{call.lineno}"
        assert len(call.args) == 2, f"{where} has no kind"
        kind = getattr(call.args[1], "id", None)
        for opening in _openings(call.args[0]):
            if opening is None:
                continue
            assert opening[0].isalnum(), f"{where} starts with a symbol"
            if kind is not None:               # not chosen at run time
                assert opening.startswith("Error:") == (kind == "ERROR"), where


@pytest.mark.parametrize("path", _FILES, ids=lambda p: p.stem)
def test_nothing_goes_around_the_announcer(path):
    assert "showMessage(" not in path.read_text(encoding="utf-8")
