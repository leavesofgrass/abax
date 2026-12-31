"""The Python console and the two terminals: names, and results that are spoken.

Nothing here starts a shell or a Python process. The line terminal starts its
shell only when a command runs, and the painted one only in ``start()``, so
both can be built; finished commands are handed in by hand.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.shell import Result, ShellSession  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent, Qt, QTimer  # noqa: E402
from abax.gui.console import terminal as terminal_module  # noqa: E402
from abax.gui.console.ptyterminal import PtyTerminalDialog, PtyView  # noqa: E402
from abax.gui.console.pyconsole import PyConsole  # noqa: E402
from abax.gui.console.terminal import Terminal  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen  # noqa: E402
from tests.test_gui_radio_accessibility import audit  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    window = MainWindow(Settings(code_consent=True))
    window.heard = listen(window)
    yield window
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def test_output_is_said_whole_when_short_and_counted_when_long():
    output_words = terminal_module.output_words
    assert output_words("42\n") == "42"
    assert output_words("a\n\nb\nc\n") == "3 lines, last: c"
    assert output_words(" \n") == ""
    assert len(output_words("x" * 5000)) <= 200


# --- the Python console ----------------------------------------------------


@pytest.fixture()
def console(win):
    dialog = PyConsole(win)
    yield dialog
    dialog._shutdown()


def _answer(console, **response):
    response.setdefault("output", "")
    response.setdefault("envelope", console._win._doc.workbook.to_envelope())
    console._on_result(response)


def test_the_console_controls_are_named(console):
    assert audit(console) == []
    assert console._in.accessibleName() == "Python command"
    assert "Shift+Tab" in console._in.accessibleDescription()     # Tab does not leave
    assert console._out.accessibleName() == "Python output"
    assert "—" not in console._out.toPlainText()


def test_the_console_says_what_a_command_gave(win, console):
    _answer(console, output="42\n")
    _answer(console)
    assert win.heard == [("42", False), ("Done, no output", False)]


def test_a_console_failure_interrupts(win, console):
    _answer(console, output="Traceback (most recent call last):\n  x\nNameError: q\n")
    _answer(console, crashed=True, stderr="killed")
    _answer(console, error="Strict mode refused")
    console._on_error("lost")
    assert win.heard == [
        ("NameError: q", True), ("Console stopped, next command restarts", True),
        ("Strict mode refused", True), ("Console error: lost", True)]
    shown = console._out.toPlainText()
    assert "killed" in shown and "[Strict mode refused]" in shown


def test_interrupting_says_so(win, console, monkeypatch):
    monkeypatch.setattr(console._bridge, "interrupt", lambda: None)
    console._interrupt()
    assert win.heard.words == ["Interrupting"]


def test_tab_completion_says_what_it_typed(win, console):
    field = console._in
    for typed in ("compile_e", "zzz"):
        field.setText(typed)
        field._tab_complete()
    assert win.heard.words == ["compile_expr", "No completion"]
    # Passing help: "Read status" still finds the last real message.
    assert win._announcer.last_notice == ""


# --- the line terminal -----------------------------------------------------


@pytest.fixture()
def terminal(win, monkeypatch):
    def refuse(*_args):
        raise AssertionError("a test must not start a shell")

    monkeypatch.setattr(ShellSession, "execute", refuse)
    dialog = Terminal(win)
    dialog._timer = QTimer(dialog)
    return dialog


def _finish(terminal, result):
    terminal._result = result
    terminal._poll()


def test_the_terminal_controls_are_named(terminal):
    assert audit(terminal) == []
    assert terminal._in.accessibleName() == "Shell command"
    assert terminal._out.accessibleName() == "Terminal output"
    assert "—" not in terminal._out.toPlainText()


def test_the_terminal_says_the_result(win, terminal):
    _finish(terminal, Result("one\ntwo\n", "", 0))
    _finish(terminal, Result("", "", 0))
    _finish(terminal, Result("", "no such file\n", 2))
    _finish(terminal, Result("", "", 1))
    assert win.heard == [("2 lines, last: two", False), ("Done, no output", False),
                         ("Exit 2, no such file", True), ("Exit 1, no output", True)]
    assert terminal._in.isEnabled()


# --- the painted terminal --------------------------------------------------


def test_the_painted_terminal_is_named_and_honest(win):
    view = PtyView(win)
    assert audit(view) == []
    assert view.accessibleName() == "Terminal screen"
    assert view.accessibleDescription().startswith("Not read aloud")
    assert view.focusPolicy() == Qt.FocusPolicy.StrongFocus


class _Ended:
    """A shell that has exited, in place of the real one."""

    alive = False
    env = None

    def read_cells(self):
        return []

    def cursor(self):
        return (0, 0)

    def close(self):
        pass


def test_the_end_of_the_shell_is_said_once(win):
    view = PtyView(win)
    view._term = _Ended()
    view._started = True
    view._poll()
    view._poll()
    assert win.heard.words == ["Terminal closed, the shell ended"]


def test_the_terminal_window_speaks_through_the_main_window(win, monkeypatch):
    monkeypatch.setattr(PtyView, "start", lambda self: None)
    dialog = PtyTerminalDialog(win)
    assert audit(dialog) == []
    dialog.view._term = _Ended()
    dialog.view._started = True
    dialog.view._poll()
    assert len(win.heard) == 1
