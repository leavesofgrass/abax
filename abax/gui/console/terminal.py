"""In-app terminal — a line-oriented passthrough to the system shell.

Runs each command through :class:`abax.core.shell.ShellSession` (which tracks
cwd across commands) on a background thread so the UI never freezes. Not a full
PTY — interactive/curses programs aren't supported; it's for `ls`, `git`,
`python`, build commands, etc.
"""

from __future__ import annotations

import threading

from .._qtcompat import (
    QDialog,
    QFont,
    QLineEdit,
    QPlainTextEdit,
    QTimer,
    QVBoxLayout,
)
from ..announce import ERROR, RESULT, announcer_for
from ...core.shell import ShellSession

_SPOKEN_MAX = 200


def output_words(text: str) -> str:
    """What to speak for a command's output: all of it when it is one line.

    Longer output is counted and its last line read, since that is where an
    answer or an error usually is; the rest is in the output box to read.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    said = lines[0] if len(lines) == 1 else f"{len(lines)} lines, last: {lines[-1]}"
    return said[:_SPOKEN_MAX]


class Terminal(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        # Capture the $ABAX_* selection context so commands see the active
        # cell / selection (parity with the PTY terminal and the TUI `:!`).
        getter = getattr(window, "_selection_env", None)
        self._session = ShellSession(env=getter() if getter is not None else None)
        self._result = None
        self._timer = None  # one reused poll timer (not one per command)
        self.setWindowTitle("Terminal")
        self.resize(680, 420)
        self.setModal(False)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        mono = QFont("monospace")
        mono.setStyleHint(QFont.StyleHint.TypeWriter)
        self._out = QPlainTextEdit(self)
        self._out.setAccessibleName("Terminal output")
        self._out.setReadOnly(True)
        self._out.setFont(mono)
        self._out.setStyleSheet("background:#0c1014; color:#c8e0c8;")
        self._out.setPlainText(f"abax terminal, runs system shell commands\n{self._session.prompt()}")
        layout.addWidget(self._out)
        self._in = QLineEdit(self)
        self._in.setAccessibleName("Shell command")
        self._in.setFont(mono)
        self._in.returnPressed.connect(self._run)
        layout.addWidget(self._in)

    def _append(self, text: str) -> None:
        self._out.appendPlainText(text)

    def _run(self) -> None:
        cmd = self._in.text().strip()
        self._in.clear()
        self._append(self._session.prompt() + cmd)
        if not cmd:
            self._append(self._session.prompt())
            return
        self._in.setEnabled(False)
        self._result = None
        threading.Thread(target=self._work, args=(cmd,), daemon=True).start()
        if self._timer is None:  # reuse a single timer across commands
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._poll)
        self._timer.start(40)

    def _work(self, cmd: str) -> None:
        self._result = self._session.execute(cmd)

    def _poll(self) -> None:
        if self._result is None:
            return
        self._timer.stop()
        res, self._result = self._result, None
        if res.stdout:
            self._append(res.stdout.rstrip("\n"))
        if res.stderr:
            self._append(res.stderr.rstrip("\n"))
        self._append(self._session.prompt())
        self._in.setEnabled(True)
        self._in.setFocus()
        if res.returncode:
            text = (f"Exit {res.returncode}, "
                    f"{output_words(res.stderr or res.stdout) or 'no output'}")
        else:
            text = output_words(res.stdout + res.stderr) or "Done, no output"
        # Spoken only: the output box already shows it.
        announcer_for(self._win).say(text, ERROR if res.returncode else RESULT,
                                     source=self, show=lambda _text: None)
