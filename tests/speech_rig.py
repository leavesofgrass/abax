"""Hear what a window would say, without a sound. Helpers, not tests.

``listen(win)`` puts an announcer on the window whose speech goes to a list.
Its clock runs ten seconds a reading, so the announcer's repeat limit cannot
hide a fault; pass ``step=0`` to test that limit.
"""

from __future__ import annotations

from abax.gui._qtcompat import QApplication, QEvent, QKeyEvent, Qt
from abax.gui.announce import Announcer


class Clock:
    def __init__(self, step: float = 10.0) -> None:
        self.now, self.step = 0.0, step

    def __call__(self) -> float:
        self.now += self.step
        return self.now


class Heard(list):
    """``(text, urgent)`` pairs, in the order they were spoken."""

    @property
    def words(self) -> list[str]:
        return [text for text, _ in self]


def listen(win, step: float = 10.0) -> Heard:
    heard = Heard()

    def post(_source, text, assertive):
        heard.append((text, assertive))
        return True

    win._announcer = Announcer(win, clock=Clock(step), post=post)
    return heard


def press(widget, key=0, text: str = "",
          modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    QApplication.sendEvent(
        widget, QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text))
