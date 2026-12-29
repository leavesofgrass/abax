"""The announcer: what is shown, what is spoken, and how often.

Time comes from a fake clock and speech goes to a list, so nothing here waits
or makes a sound. The last tests run ``MainWindow._set_status`` itself.
"""

from __future__ import annotations

import gc
import os
import weakref

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui import announce  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent  # noqa: E402
from abax.gui.announce import (  # noqa: E402
    ECHO,
    ERROR,
    MODE,
    PROGRESS,
    RESULT,
    Announcer,
    announcer_for,
)
from abax.settings import Settings  # noqa: E402


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Bar:
    def __init__(self):
        self.shown = []

    def showMessage(self, text, timeout=0):  # noqa: N802 (Qt name)
        self.shown.append((text, timeout))


class Window:
    """The two things an announcer reads from a window."""

    def __init__(self, level="all"):
        self._settings = Settings(announce_level=level)
        self.bar = Bar()

    def statusBar(self):  # noqa: N802 (Qt name)
        return self.bar


class Rig:
    def __init__(self, level="all"):
        self.window = Window(level)
        self.clock = Clock()
        self.spoken = []
        self.post_works = True
        self.say = Announcer(self.window, clock=self.clock, post=self._post)

    def _post(self, source, text, assertive):
        if not self.post_works:
            return False
        self.spoken.append((source, text, assertive))
        return True

    def words(self):
        return [text for _, text, _ in self.spoken]


@pytest.fixture()
def rig():
    return Rig()


# --- kinds -----------------------------------------------------------------


@pytest.mark.parametrize("kind, assertive", [
    (RESULT, False), (PROGRESS, False), (ERROR, True), (MODE, True)])
def test_spoken_kinds_and_their_urgency(rig, kind, assertive):
    assert rig.say.say("Sorted 12 rows", kind) is True
    assert rig.spoken == [(rig.window, "Sorted 12 rows", assertive)]
    assert rig.window.bar.shown == [("Sorted 12 rows", 0)]


def test_echo_is_shown_and_never_spoken(rig):
    assert rig.say.say("B3", ECHO) is False
    assert rig.say.say("B4") is False          # echo is the default
    assert rig.window.bar.shown == [("B3", 0), ("B4", 0)]
    assert rig.spoken == []


# --- repeats and progress --------------------------------------------------


def test_the_same_text_is_dropped_for_a_second_and_a_half(rig):
    assert rig.say.say("Copied", RESULT)
    rig.clock.now += 1.25
    assert not rig.say.say("Copied", RESULT)
    rig.clock.now += 0.25                      # 1.5 s after it was spoken
    assert rig.say.say("Copied", RESULT)
    assert rig.words() == ["Copied", "Copied"]
    assert len(rig.window.bar.shown) == 3      # every one of them was shown


def test_only_the_last_text_spoken_counts_as_a_repeat(rig):
    # A toggle switched on, off and on again must end on "on"; a list walked
    # down and back up must name the item returned to.
    for text in ("Bold on", "Bold off", "Bold on"):
        assert rig.say.say(text, RESULT)
    assert rig.words() == ["Bold on", "Bold off", "Bold on"]
    assert not rig.say.say("Bold on", RESULT)  # the same text again, at once


@pytest.mark.parametrize("kind", [ERROR, MODE])
def test_errors_and_modes_are_never_dropped_as_repeats(rig, kind):
    assert rig.say.say("Error: no such cell", kind)
    assert rig.say.say("Error: no such cell", kind)
    assert len(rig.spoken) == 2


def test_progress_speaks_at_most_every_two_seconds(rig):
    for step in range(9):                      # every half second, 0 to 4 s
        rig.say.say(f"{step * 10} percent", PROGRESS)
        rig.clock.now += 0.5
    assert rig.words() == ["0 percent", "40 percent", "80 percent"]
    assert len(rig.window.bar.shown) == 9


def test_progress_does_not_hold_back_other_kinds(rig):
    rig.say.say("75 percent", PROGRESS)
    assert rig.say.say("Done, 900 cells", RESULT)
    assert rig.say.say("Error: disk full", ERROR)


def test_a_message_that_could_not_be_spoken_is_not_a_repeat(rig):
    rig.post_works = False
    assert rig.say.say("Copied", RESULT) is False
    rig.post_works = True
    assert rig.say.say("Copied", RESULT) is True


def test_a_repeat_is_measured_from_when_it_was_last_spoken(rig):
    assert rig.say.say("Copied", RESULT)
    rig.clock.now += 1.0
    assert not rig.say.say("Copied", RESULT)   # dropped, so the clock is not reset
    rig.clock.now += 0.5                       # 1.5 s after it was spoken
    assert rig.say.say("Copied", RESULT)


# --- how much is spoken ----------------------------------------------------


@pytest.mark.parametrize("level, spoken", [
    ("all", {RESULT, PROGRESS, ERROR, MODE}),
    ("errors", {ERROR, MODE}),
    ("none", set()),
    ("from-a-newer-abax", {RESULT, PROGRESS, ERROR, MODE}),
])
def test_the_setting_chooses_how_much_is_spoken(level, spoken):
    rig = Rig(level)
    got = {kind for kind in (ECHO, RESULT, PROGRESS, ERROR, MODE)
           if rig.say.say(f"Message {kind.value}", kind)}
    assert got == spoken
    assert len(rig.window.bar.shown) == 5      # the setting never hides text


def test_a_changed_setting_applies_to_the_next_message(rig):
    rig.window._settings.announce_level = "errors"
    assert not rig.say.say("Copied", RESULT)
    rig.window._settings.announce_level = "all"
    assert rig.say.say("Copied", RESULT)


# --- Read status -----------------------------------------------------------


def test_read_status_repeats_the_last_message_at_any_level():
    rig = Rig("none")
    rig.say.say("Sum 10   Avg 5")
    assert rig.say.last_message == "Sum 10   Avg 5"
    assert rig.say.read_status() is True
    assert rig.say.read_status() is True       # pressed twice, spoken twice
    assert rig.words() == ["Sum 10   Avg 5"] * 2


def test_the_last_notice_outlives_cursor_movement(rig):
    rig.say.say("Error: bad formula", ERROR)
    rig.say.say("A2", ECHO)
    assert rig.say.last_message == "A2"
    assert rig.say.last_notice == "Error: bad formula"
    rig.spoken.clear()
    assert rig.say.read_status(rig.say.last_notice)
    assert rig.words() == ["Error: bad formula"]


def test_read_status_with_nothing_said_yet(rig):
    assert rig.say.read_status() is False
    assert rig.spoken == []


def test_clearing_the_status_bar_keeps_the_last_message(rig):
    rig.say.say("Saved", RESULT)
    assert rig.say.say("", RESULT) is False
    assert rig.window.bar.shown[-1] == ("", 0)
    assert rig.say.last_message == "Saved"


# --- dialogs and timeouts --------------------------------------------------


def test_a_dialog_shows_in_its_own_label_and_speaks_for_itself(rig):
    label, dialog = [], object()
    assert rig.say.say("Fit found", RESULT, source=dialog, show=label.append)
    assert label == ["Fit found"]
    assert rig.window.bar.shown == []
    assert rig.spoken == [(dialog, "Fit found", False)]


def test_a_timeout_reaches_the_status_bar(rig):
    rig.say.say("Live data enabled", RESULT, timeout_ms=4000)
    assert rig.window.bar.shown == [("Live data enabled", 4000)]


# --- finding the announcer -------------------------------------------------


def test_one_announcer_per_window():
    window = Window()
    assert announcer_for(window) is announcer_for(window)
    assert announcer_for(Window()) is not announcer_for(window)


def test_no_window_or_a_bare_one_is_safe():
    # Panels can be built without a window, and tests use bare stand-ins.
    class Bare:
        pass

    for host in (None, Bare()):
        announcer = announcer_for(host)
        announcer.say("Recorded 3 steps")
        assert announcer.last_message == "Recorded 3 steps"


def test_the_announcer_does_not_keep_its_window_alive():
    window = Window()
    gone = weakref.ref(window)
    announcer = announcer_for(window)
    gc.disable()                               # freed by count, not by the collector
    try:
        del window
        assert gone() is None
    finally:
        gc.enable()
    assert announcer.say("Late message", RESULT) is False


# --- the main window -------------------------------------------------------


@pytest.fixture()
def win():
    from abax.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    _win = MainWindow(Settings())
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


@pytest.fixture()
def posted(monkeypatch):
    events = []
    monkeypatch.setattr(
        announce._qtcompat, "post_announcement",
        lambda obj, text, assertive=False: events.append((obj, text, assertive)) or True)
    return events


def test_set_status_shows_and_stays_quiet_by_default(win, posted):
    win._set_status("theme: nord")
    assert win.statusBar().currentMessage() == "theme: nord"
    assert announcer_for(win).last_message == "theme: nord"
    assert posted == []


def test_nothing_is_spoken_until_a_call_site_opts_in(win, posted):
    win.set_theme("nord")
    win._table.setCurrentCell(3, 2)
    win._commit_cell(3, 2, "=1/0")
    win._recalculate()
    assert [text for _, text, _ in posted] == ["theme: nord", "recalculated"]


def test_set_status_speaks_a_kind_that_is_spoken(win, posted):
    win._set_status("Error: no such cell", ERROR)
    assert win.statusBar().currentMessage() == "Error: no such cell"
    assert posted == [(win, "Error: no such cell", True)]
