"""What the command palette says: the active item, and how many match.

Focus stays in the search box, so a screen reader does not follow the list by
itself. Messages wait for a pause in the typing; here the pause is over when
``settle`` says so, so no test waits for real time.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import QApplication, QEvent, QKeyEvent, Qt  # noqa: E402
from abax.gui.announce import ERROR, Announcer  # noqa: E402
from abax.gui.command_palette import CommandPalette  # noqa: E402
from abax.settings import Settings  # noqa: E402

Key = Qt.Key
LABELS = ("New", "Save", "Save As...", "Sort ascending", "Quit")


class Rig:
    def __init__(self, win, **options):
        self.win = win
        self.now = 0.0
        self.posted = []
        win._announcer = Announcer(win, clock=self._clock, post=self._post)
        self.ran = []
        self.palette = CommandPalette(
            win, {name: (lambda n=name: self.ran.append(n)) for name in LABELS},
            **options)

    def _clock(self):
        self.now += 10.0                       # so nothing is a repeat to the announcer
        return self.now

    def _post(self, source, text, assertive):
        self.posted.append((source, text, assertive))
        return True

    def words(self):
        return [text for _, text, _ in self.posted]

    def press(self, key, target=None, text=""):
        QApplication.sendEvent(target or self.palette._input, QKeyEvent(
            QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text))

    def type(self, text):
        for char in text:
            self.press(0, text=char)

    def settle(self):
        timer = self.palette._settled
        if timer.isActive():
            timer.stop()
            timer.timeout.emit()


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def make(app):
    from abax.gui.main_window import MainWindow

    windows = []

    def _make(options=None, **settings):
        windows.append(MainWindow(Settings(**settings)))
        return Rig(windows[-1], **(options or {}))

    yield _make
    for win in windows:
        win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture()
def rig(make):
    return make()


@pytest.mark.parametrize("options, name", [
    ({}, "Type a command"),
    ({"placeholder": "Filter shortcuts..."}, "Filter shortcuts"),
])
def test_the_search_box_and_the_list_are_named(make, options, name):
    palette = make(options).palette
    assert palette._input.accessibleName() == name
    assert palette._input.accessibleDescription()
    assert palette._list.accessibleName() == "Matches"


def test_opening_says_nothing_by_itself(rig):
    rig.settle()
    assert rig.posted == []


def test_the_arrow_keys_speak_the_item_and_its_place(rig):
    for key in (Key.Key_Down, Key.Key_Down, Key.Key_Up):
        rig.press(key)
        rig.settle()
    assert rig.posted == [(rig.palette, "Save, 2 of 5", False),
                          (rig.palette, "Save As..., 3 of 5", False),
                          (rig.palette, "Save, 2 of 5", False)]


def test_a_held_arrow_key_speaks_only_where_it_stops(rig):
    for _ in range(3):
        rig.press(Key.Key_Down)
    assert rig.posted == []
    rig.settle()
    assert rig.words() == ["Sort ascending, 4 of 5"]


def test_the_end_of_the_list_is_not_repeated(rig):
    for _ in range(3):
        rig.press(Key.Key_PageDown)
        rig.settle()
    assert rig.words() == ["Quit, 5 of 5"]


def test_typing_speaks_the_count_first_once_it_settles(rig):
    rig.type("save")
    assert rig.posted == []
    rig.settle()
    assert rig.words() == ["2 matches, Save"]


def test_one_match_and_none(rig):
    rig.type("qu")
    rig.settle()
    rig.type("zz")
    rig.settle()
    assert rig.words() == ["1 match, Quit", "No matches"]


def test_the_same_result_is_not_said_again(rig):
    for char in "sav":
        rig.type(char)
        rig.settle()
    assert rig.words() == ["3 matches, Save", "2 matches, Save"]


def test_an_arrow_key_replaces_a_count_not_yet_spoken(rig):
    rig.type("save")
    rig.press(Key.Key_Down)
    rig.settle()
    assert rig.words() == ["Save As..., 2 of 2"]


def test_nothing_is_spoken_after_it_closes(rig):
    rig.type("save")
    rig.press(Key.Key_Return)
    assert not rig.palette._settled.isActive()
    rig.palette.chosen()()
    assert rig.ran == ["Save"] and rig.posted == []


@pytest.mark.parametrize("level, spoken", [("all", 2), ("errors", 0), ("none", 0)])
def test_the_announcement_level_is_kept(make, level, spoken):
    rig = make(announce_level=level)
    rig.type("save")
    rig.settle()
    rig.press(Key.Key_Down)
    rig.settle()
    assert len(rig.posted) == spoken


def test_the_last_error_can_still_be_read(rig):
    rig.win._set_status("Error: could not save", ERROR)
    rig.press(Key.Key_Down)
    rig.settle()
    announcer = rig.win._announcer
    assert announcer.last_notice == announcer.last_message == "Error: could not save"
    assert rig.win.statusBar().currentMessage() == "Error: could not save"


def test_enter_works_from_the_list_too(rig):
    rig.palette._list.setCurrentRow(1)
    rig.press(Key.Key_Return, rig.palette._list)
    rig.palette.chosen()()
    assert rig.ran == ["Save"]
