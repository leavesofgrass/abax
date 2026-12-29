"""What the window says: every status message, shown and (when it matters) spoken.

One :class:`Announcer` per main window decides, for each message, whether a
screen reader is asked to speak it. The caller only names the *kind*:

``ECHO``
    Shown, never spoken. The default. For text the screen reader already says
    by itself, such as the cell the cursor moved to.
``RESULT``
    Something finished or changed. Waits for current speech.
``PROGRESS``
    Work under way. Waits for current speech, at most one every two seconds.
    Send the final "done" as a ``RESULT``, or the limit may swallow it.
``ERROR``, ``MODE``
    Spoken at once, interrupting, and never dropped as a repeat.

The same words twice in a row within 1.5 seconds are spoken once (other words
in between make them news again), and the ``announce_level``
setting says how much is spoken. Neither ever changes what is *shown*.

From a window: ``self._set_status("Sorted 12 rows", RESULT)``. From a dialog
with its own status label, so the message speaks for the window in front::

    announcer_for(self._win).say(
        "Fit found", RESULT, source=self, show=self._status.setText)

Tests capture speech by patching ``_qtcompat.post_announcement``.
"""

from __future__ import annotations

import enum
import time
import weakref

from . import _qtcompat

__all__ = ["ECHO", "ERROR", "MODE", "PROGRESS", "RESULT",
           "Announcer", "Kind", "announcer_for"]

REPEAT_SECONDS = 1.5
PROGRESS_SECONDS = 2.0


class Kind(enum.Enum):
    ECHO = "echo"
    RESULT = "result"
    PROGRESS = "progress"
    ERROR = "error"
    MODE = "mode"


ECHO, RESULT, PROGRESS, ERROR, MODE = Kind

_URGENT = frozenset({ERROR, MODE})


class Announcer:
    """Shows and speaks messages for ``window`` (held weakly).

    ``last_message`` is the text shown most recently, of any kind.
    ``last_notice`` is the most recent text that was not an echo, so an error
    can still be read after the cursor has moved on.
    """

    def __init__(self, window=None, *, clock=time.monotonic, post=None) -> None:
        self._window = weakref.ref(window) if window is not None else lambda: None
        self._clock = clock
        self._post = post
        self._last_spoken: tuple[str, float] | None = None   # text, when
        self._last_progress: float | None = None
        self.last_message = ""
        self.last_notice = ""

    def say(self, text: str, kind: Kind = ECHO, *, timeout_ms: int = 0,
            source=None, show=None, remember: bool = True) -> bool:
        """Show ``text``, speak it if its kind calls for that; True if spoken.

        ``timeout_ms`` clears the status bar after that long (0 keeps it).
        ``show`` replaces the window's status bar, and ``source`` the window
        the speech comes from; a dialog passes both. ``remember=False`` is
        for passing help, such as an argument hint: it is spoken but does
        not become the last message, so "Read status" still reads the error
        or result that came before it.
        """
        if show is not None:
            show(text)
        else:
            self._show_in_status_bar(text, timeout_ms)
        if not text.strip():
            return False
        if remember:
            self.last_message = text
            if kind is not ECHO:
                self.last_notice = text
        if not self._wanted(kind):
            return False
        now = self._clock()
        if kind not in _URGENT and self._too_soon(text, kind, now):
            return False
        if not self._speak(text, kind in _URGENT, source):
            return False
        self._last_spoken = (text, now)
        if kind is PROGRESS:
            self._last_progress = now
        return True

    def read_status(self, text: str | None = None, *, source=None) -> bool:
        """Speak the last message again, or ``text`` when given.

        For the "Read status" command. The user asked, so it ignores the
        announcement level and the repeat limit.
        """
        text = self.last_message if text is None else text
        return bool(text.strip()) and self._speak(text, False, source)

    # --- internals ----------------------------------------------------------

    def _show_in_status_bar(self, text: str, timeout_ms: int) -> None:
        status_bar = getattr(self._window(), "statusBar", None)
        if status_bar is not None:
            status_bar().showMessage(text, timeout_ms)

    def _wanted(self, kind: Kind) -> bool:
        # Read on every message, so a change in Preferences applies at once.
        settings = getattr(self._window(), "_settings", None)
        level = getattr(settings, "announce_level", "all")
        if kind is ECHO or level == "none":
            return False
        return kind in _URGENT or level != "errors"

    def _too_soon(self, text: str, kind: Kind, now: float) -> bool:
        # Only the text spoken last can be a repeat: a toggle switched back,
        # or a list item returned to, is news again.
        if self._last_spoken is not None:
            last, at = self._last_spoken
            if text == last and now - at < REPEAT_SECONDS:
                return True
        return (kind is PROGRESS and self._last_progress is not None
                and now - self._last_progress < PROGRESS_SECONDS)

    def _speak(self, text: str, assertive: bool, source) -> bool:
        source = source if source is not None else self._window()
        post = self._post or _qtcompat.post_announcement
        return post(source, text, assertive)


def announcer_for(window) -> Announcer:
    """The window's one announcer, made on first use.

    ``None`` is accepted, for panels built without a window: the result shows
    and speaks only what a caller passes ``show`` and ``source`` for.
    """
    if window is None:
        return Announcer()
    announcer = getattr(window, "_announcer", None)
    if announcer is None:
        announcer = window._announcer = Announcer(window)
    return announcer
