"""The keyboard modes, driven through real key events on a real window.

The state machine has its own table test (``test_gui_modes``); this file checks
that the keys reach it, and that each change is shown and spoken. Speech goes
to a list through the announcer's ``post`` hook, so nothing makes a sound.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QComboBox,
    QEvent,
    QKeyEvent,
    QLineEdit,
    Qt,
)
from abax.gui.announce import Announcer  # noqa: E402
from abax.gui.modes import Mode, State  # noqa: E402
from abax.settings import ANNOUNCE_LEVELS, VIM_START_MODES, Settings  # noqa: E402

Key = Qt.Key
NONE = Qt.KeyboardModifier.NoModifier


class Rig:
    """A shown window, its speech, and a keyboard."""

    def __init__(self, app, **settings):
        from abax.gui.main_window import MainWindow

        self.app = app
        self.win = MainWindow(Settings(**settings))
        self.posted = []
        self.win._announcer = Announcer(self.win, post=self._post)
        self.palette = 0
        self.win.show_command_palette = self._open_palette
        self.win.show()
        self.win.activateWindow()
        app.processEvents()
        self.grid = self.win._table
        self.grid.setCurrentCell(0, 0)
        self.grid.setFocus()

    def _post(self, source, text, assertive):
        self.posted.append((text, assertive))
        return True

    def _open_palette(self):
        self.palette += 1

    def words(self):
        return [text for text, _ in self.posted]

    def press(self, text="", key=0, target=None, mods=NONE):
        """Send one key press; an ignored one climbs to the window, as in use."""
        event = QKeyEvent(QEvent.Type.KeyPress, key, mods, text)
        QApplication.sendEvent(target or self.grid, event)

    def escape(self, target=None):
        self.press("\x1b", Key.Key_Escape, target)

    def editor(self, kind=QLineEdit):
        """The open cell editor, or None."""
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        if self.grid.state() != self.grid.State.EditingState:
            return None
        return self.grid.viewport().findChild(kind)

    def cell(self):
        return self.grid.currentRow(), self.grid.currentColumn()

    def raw(self, row=0, col=0):
        return self.win._doc.workbook.sheet.get_raw(row, col)

    def selected(self):
        return self.grid._selection_bounds()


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


# --- Insert, the default ---------------------------------------------------


@pytest.mark.parametrize("vim", [True, False])
@pytest.mark.parametrize("char", ["j", "h", "g", "/", ":", "i"])
def test_typing_in_insert_edits_the_cell(make, vim, char):
    rig = make(vim_mode=vim)
    rig.press(char)
    assert rig.editor() is not None
    assert rig.editor().text() == char
    assert rig.cell() == (0, 0)
    assert rig.palette == 0


def test_a_new_window_starts_in_insert_and_says_nothing(rig):
    assert rig.win._mode == State(Mode.INSERT)
    assert rig.words() == []


# --- Escape and Normal -----------------------------------------------------


def test_escape_then_j_moves(rig):
    rig.escape()
    rig.press("j")
    assert rig.cell() == (1, 0)
    assert rig.editor() is None
    assert rig.posted == [("Normal mode", True)]


def test_i_goes_back_to_insert(rig):
    rig.escape()
    rig.press("i")
    assert rig.editor() is None                # i changes the mode, no more
    rig.press("j")
    assert rig.editor().text() == "j"
    assert rig.words() == ["Normal mode", "Insert mode"]


def test_every_movement_key_in_normal(rig):
    rig.grid.setCurrentCell(5, 5)
    rig.escape()
    for char, where in (("j", (6, 5)), ("k", (5, 5)), ("l", (5, 6)), ("h", (5, 5)),
                        ("g", (0, 5)), ("G", (rig.grid.rowCount() - 1, 5))):
        rig.press(char)
        assert rig.cell() == where, char


@pytest.mark.parametrize("char", ["x", "7", "=", " ", "I"])
def test_a_letter_with_no_command_does_not_edit_in_normal(rig, char):
    rig.escape()
    rig.press(char)
    assert rig.editor() is None
    assert rig.win._mode == State(Mode.NORMAL)


def test_with_vim_off_escape_changes_nothing(make):
    rig = make(vim_mode=False)
    rig.escape()
    rig.press("j")
    assert rig.editor().text() == "j"
    assert rig.cell() == (0, 0)
    assert rig.words() == []


def test_escape_outside_the_grid_does_not_change_the_mode(rig):
    rig.win._name_box.setFocus()
    rig.escape(rig.win._name_box)
    assert rig.win._mode == State(Mode.INSERT)
    assert rig.words() == []
    assert rig.grid.hasFocus()                 # Escape goes back to the grid


# --- editing a cell --------------------------------------------------------


@pytest.mark.parametrize("normal", [False, True])
def test_escape_in_the_editor_cancels_and_restores_the_mode(rig, normal):
    rig.win._commit_cell(0, 0, "old")
    if normal:
        rig.escape()
    before = rig.win._mode
    spoken = rig.words()
    rig.press(key=Key.Key_F2)
    assert rig.win._mode == State(before.mode, editing=True)
    editor = rig.editor()
    editor.setText("new")
    rig.escape(editor)
    assert rig.editor() is None
    assert rig.raw() == "old"
    assert rig.win._mode == before
    assert rig.words() == spoken               # the mode never changed


def test_enter_commits_and_keeps_the_mode(rig):
    rig.escape()
    rig.press(key=Key.Key_F2)
    editor = rig.editor()
    editor.setText("42")
    rig.press("\r", Key.Key_Return, editor)
    assert rig.raw() == "42"
    assert rig.win._mode == State(Mode.NORMAL)
    assert rig.cell() == (1, 0)


def test_letters_typed_in_an_editor_opened_from_normal_are_text(rig):
    rig.escape()
    rig.press(key=Key.Key_F2)
    editor = rig.editor()
    for char in "hi:":
        rig.press(char, target=editor)
    assert editor.text() == "hi:"
    assert rig.palette == 0


def test_an_editor_that_vanished_does_not_leave_the_mode_stuck(rig):
    rig.escape()
    rig.press(key=Key.Key_F2)
    rig.win._model.beginResetModel()           # Qt drops the editor and says nothing
    rig.win._model.endResetModel()
    assert rig.win._mode.editing and rig.editor() is None
    rig.grid.setCurrentCell(0, 0)
    rig.press("j")
    assert rig.cell() == (1, 0)


def test_escape_in_the_formula_bar_cancels_and_returns_to_the_grid(rig):
    rig.win._commit_cell(0, 0, "old")
    rig.escape()
    rig.press("/")
    bar = rig.win._formula_bar
    assert bar.hasFocus()
    bar.setText("new")
    rig.escape(bar)
    assert bar.text() == "old" and rig.raw() == "old"
    assert rig.grid.hasFocus()
    assert rig.win._mode == State(Mode.NORMAL)


# --- the colon key ---------------------------------------------------------


def test_colon_opens_the_palette_only_in_normal(rig):
    rig.escape()
    rig.press(":")
    assert rig.palette == 1
    rig.press("v")
    rig.press(":")                             # Visual: not a command, not text
    assert rig.palette == 1
    assert rig.editor() is None


# --- Visual ----------------------------------------------------------------


def test_visual_extends_the_selection_and_escape_drops_it(rig):
    rig.grid.setCurrentCell(2, 2)
    rig.escape()
    for char in "vjl":
        rig.press(char)
    assert rig.selected() == (2, 2, 3, 3)
    rig.press("k")
    rig.press("k")
    assert rig.selected() == (1, 2, 2, 3)      # back past where it began
    rig.press(key=Key.Key_Right)
    assert rig.selected() == (1, 2, 2, 4)      # arrows extend too
    rig.escape()
    assert rig.selected() == (1, 4, 1, 4)
    assert rig.words() == [
        "Normal mode", "Visual mode",
        "C3 to C4, 2 cells", "C3 to D4, 4 cells", "C3 to D3, 2 cells",
        "C2 to D3, 4 cells", "C2 to E3, 6 cells", "Normal mode"]


def test_v_toggles_visual(rig):
    rig.escape()
    rig.press("v")
    rig.press("v")
    assert rig.win._mode == State(Mode.NORMAL)
    assert rig.words()[-2:] == ["Visual mode", "Normal mode"]


# --- settings --------------------------------------------------------------


def test_starting_in_normal_is_announced_once(make):
    rig = make(vim_start_mode="normal")
    assert rig.posted == [("Normal mode", True)]
    # Coming back to the window, which the offscreen platform cannot act out.
    assert rig.win.isActiveWindow()
    QApplication.sendEvent(rig.win, QEvent(QEvent.Type.ActivationChange))
    assert rig.words() == ["Normal mode"]
    rig.press("j")
    assert rig.cell() == (1, 0)


def test_the_start_mode_needs_vim_keys(make):
    rig = make(vim_mode=False, vim_start_mode="normal")
    assert rig.win._mode == State(Mode.INSERT)
    assert rig.words() == []


def test_turning_vim_off_leaves_normal(rig):
    rig.escape()
    rig.win.set_vim_mode(False)
    assert rig.win._mode == State(Mode.INSERT)
    assert rig.words() == ["Normal mode", "Insert mode"]


# --- the mode label --------------------------------------------------------


def test_the_label_shows_the_mode_first(rig):
    label = rig.win._sb_vim
    assert label.accessibleName() == "Mode"

    def shown():
        assert label.accessibleDescription() == label.text()
        return label.text()

    assert shown() == "Insert, vim on"
    rig.escape()
    assert shown() == "Normal, vim on"
    rig.press("v")
    assert shown() == "Visual, vim on"
    rig.press(key=Key.Key_F2)
    assert shown() == "Edit, vim on"
    rig.escape(rig.editor())
    assert shown() == "Visual, vim on"
    rig.win.set_vim_mode(False)
    assert shown() == "Insert"


def test_a_mode_change_leaves_the_status_message_alone(rig):
    rig.win._set_status("Sum 60")
    rig.escape()
    assert rig.win.statusBar().currentMessage() == "Sum 60"


# --- the cell editor's name ------------------------------------------------


def test_the_cell_editor_is_named_for_its_cell(rig):
    rig.grid.setCurrentCell(2, 1)
    rig.press("5")
    assert rig.editor().accessibleName() == "Edit B3"


def test_the_list_editor_is_named_too(rig):
    from abax.core.validation import ValidationRule

    rig.win._doc.workbook.sheet.validations.append(
        (0, 0, 0, 0, ValidationRule(kind="list", values=("yes", "no"))))
    rig.press(key=Key.Key_F2)
    combo = rig.editor(QComboBox)
    assert combo.accessibleName() == "Edit A1, list"
    assert combo.lineEdit().accessibleName() == "Edit A1, list"


# --- the argument hint -----------------------------------------------------


def _type(rig, field, text):
    for char in text:
        rig.press(char, target=field)


def test_the_hint_is_spoken_once_per_argument_in_the_cell_editor(rig):
    # Ten seconds pass between any two messages, so the announcer's own
    # repeat limit cannot hide a hint spoken on every key.
    ticks = iter(range(0, 10 ** 6, 10))
    rig.win._announcer = Announcer(rig.win, post=rig._post,
                                   clock=lambda: next(ticks))
    rig.press("=")
    before = rig.win.statusBar().currentMessage()
    _type(rig, rig.editor(), "ROUND(12,3)")
    hints = [(t, a) for t, a in rig.posted if "argument" in t]
    assert hints == [("number, argument 1 of ROUND", False),
                     ("num digits, argument 2 of ROUND", False)]
    assert rig.win.statusBar().currentMessage() == before


def test_the_hint_is_spoken_in_the_formula_bar(rig):
    bar = rig.win._formula_bar
    bar.setFocus()
    _type(rig, bar, "=ROUND(1")
    assert rig.words()[-1] == "number, argument 1 of ROUND"


def test_moving_onto_an_unfinished_formula_speaks_no_hint(rig):
    rig.win._doc.workbook.sheet.set_cell(1, 0, "=ROUND(")
    rig.grid.setCurrentCell(1, 0)
    assert rig.words() == []


@pytest.mark.parametrize("params, index, words", [
    (["col_index"], 0, "col index, argument 1 of F"),
    (["a", "[b]"], 1, "b, optional, argument 2 of F"),
    (["[z0=50]"], 0, "z0, default 50, argument 1 of F"),
    (["z | r"], 0, "z or r, argument 1 of F"),
    (["a", "..."], 4, "more values, argument 5 of F"),
    ([], 0, "argument 1 of F"),
])
def test_hints_are_words_with_the_argument_first(params, index, words):
    from abax.gui.completion import spoken_hint

    assert spoken_hint({"name": "F", "arg_index": index, "params": params}) == words


# --- the suggestion list ---------------------------------------------------


def test_the_active_suggestion_is_spoken(rig):
    rig.press("=")
    editor = rig.editor()
    _type(rig, editor, "SUMI")
    popup = editor._abax_completer._completer.popup()
    assert popup.accessibleName() == "Suggestions"
    assert rig.words() == []                   # nothing is chosen yet
    for _ in range(2):
        rig.press(key=Key.Key_Down, target=popup)
    count = popup.model().rowCount()
    assert rig.posted == [(f"SUMIF, 1 of {count}", False),
                          (f"SUMIFS, 2 of {count}", False)]
    popup.hide()


# --- Preferences -----------------------------------------------------------


@pytest.fixture()
def prefs(rig):
    from abax.gui.dialogs.preferences_dialog import PreferencesDialog

    return PreferencesDialog(rig.win)          # the window deletes it


def test_preferences_offers_every_value_by_name(prefs):
    for combo, name, values in (
            (prefs._vim_start, "Mode at start", VIM_START_MODES),
            (prefs._announce, "Announcements", ANNOUNCE_LEVELS)):
        assert combo.accessibleName() == name
        assert tuple(combo.itemData(i) for i in range(combo.count())) == values
        assert combo.currentData() == values[0]


def test_preferences_saves_both(prefs, rig, abax_user_dirs):
    from abax.settings import load_settings

    prefs._select(prefs._vim_start, "normal")
    prefs._select(prefs._announce, "errors")
    prefs._on_ok()
    saved = load_settings(abax_user_dirs["CONFIG_DIR"] / "settings.toml")
    for settings in (rig.win._settings, saved):
        assert (settings.vim_start_mode, settings.announce_level) == ("normal", "errors")
    assert rig.win._mode == State(Mode.INSERT)  # the start mode waits for a start


def test_the_start_mode_control_follows_the_vim_checkbox(prefs):
    assert prefs._vim_start.isEnabled()
    prefs._vim.setChecked(False)
    assert not prefs._vim_start.isEnabled()


# --- Visual keeps its selection, whatever key moves the cursor --------------

SHIFT = Qt.KeyboardModifier.ShiftModifier


def _select_c3_to_c5(rig):
    rig.grid.setCurrentCell(2, 2)
    rig.escape()
    for char in "vjj":
        rig.press(char)
    assert rig.selected() == (2, 2, 4, 2)


def test_shift_arrow_in_visual_extends_the_selection(rig):
    _select_c3_to_c5(rig)
    rig.press(key=Key.Key_Down, mods=SHIFT)
    assert rig.selected() == (2, 2, 5, 2)
    assert rig.win._mode == State(Mode.VISUAL)


@pytest.mark.parametrize("key, bounds", [
    (Key.Key_Return, (2, 2, 5, 2)),
    (Key.Key_Enter, (2, 2, 5, 2)),
    (Key.Key_Tab, (2, 2, 4, 3)),
])
def test_enter_and_tab_in_visual_extend_the_selection(rig, key, bounds):
    _select_c3_to_c5(rig)
    rig.press(key=key)
    assert rig.selected() == bounds
    assert rig.win._mode == State(Mode.VISUAL)


def test_page_down_in_visual_keeps_where_the_selection_began(rig):
    _select_c3_to_c5(rig)
    rig.press(key=Key.Key_PageDown)
    top, left, bottom, right = rig.selected()
    assert (top, left, right) == (2, 2, 2)
    assert bottom > 4
    assert rig.cell() == (bottom, 2)
    rig.press(key=Key.Key_PageUp)
    assert rig.selected() == (2, 2, 4, 2)


# --- commands act only while the grid has the focus -------------------------


def test_normal_commands_need_the_grid_focused(rig):
    rig.escape()
    tabs = rig.win._tabs
    tabs.setFocus()
    for char in "vji":
        rig.press(char, target=tabs)
    assert rig.win._mode == State(Mode.NORMAL)
    assert rig.cell() == (0, 0)


# --- merged cells count as one cell ----------------------------------------


def _merge_a3_to_a5(rig):
    rig.win._doc.workbook.sheet.merge_cells(2, 0, 4, 0)
    rig.grid.apply_merges()


def test_j_and_k_step_over_a_merged_cell(rig):
    _merge_a3_to_a5(rig)
    rig.grid.setCurrentCell(2, 0)
    rig.escape()
    rig.press("j")
    assert rig.cell() == (5, 0)
    rig.press("k")
    assert rig.cell() == (2, 0)
    rig.press("k")
    assert rig.cell() == (1, 0)


def test_visual_never_rests_inside_a_merged_cell(rig):
    _merge_a3_to_a5(rig)
    rig.grid.setCurrentCell(1, 0)
    rig.escape()
    rig.press("v")
    rig.press("j")
    assert rig.cell() == (2, 0)
    rig.press("j")
    assert rig.cell() == (5, 0)
    assert rig.selected() == (1, 0, 5, 0)
    rig.press("k")
    assert rig.cell() == (2, 0)


# --- a hint is not the last message -----------------------------------------


def test_a_hint_does_not_replace_the_last_notice(rig):
    from abax.gui.announce import Kind

    rig.win._set_status("Error: could not save", Kind.ERROR)
    bar = rig.win._formula_bar
    bar.setFocus()
    _type(rig, bar, "=ROUND(1")
    assert rig.words()[-1] == "number, argument 1 of ROUND"
    announcer = rig.win._announcer
    assert announcer.last_notice == "Error: could not save"
    assert "argument" not in announcer.last_message
