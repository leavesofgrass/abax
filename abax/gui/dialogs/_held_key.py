"""Speech for a cursor that the keyboard moves on a picture.

A key press speaks the new reading at once. A key that is held down repeats
many times a second, and each reading would queue behind the last, so a held
key speaks once, when it stops.
"""

from __future__ import annotations

from .._qtcompat import QTimer

__all__ = ["HELD_PAUSE_MS", "say_after_key", "settle_timer"]

#: How long after the last repeat of a held key the reading is spoken.
HELD_PAUSE_MS = 200


def settle_timer(widget, say) -> QTimer:
    """A one-shot timer on ``widget`` that calls ``say`` when it runs out."""
    timer = QTimer(widget)
    timer.setSingleShot(True)
    timer.timeout.connect(say)
    return timer


def say_after_key(timer: QTimer, event, say) -> None:
    """Call ``say`` now for a key press, or after the pause for a held key."""
    if event.isAutoRepeat():
        timer.start(HELD_PAUSE_MS)
    else:
        timer.stop()
        say()
