"""Make a custom-painted chart reachable by keyboard and described in words.

A widget that paints itself is blank to a screen reader. Call
:func:`make_described` once when building it, then :func:`set_description`
with new words each time the picture changes. The widget still has to paint
its own focus outline, so a sighted keyboard user can see where focus is.
"""

from __future__ import annotations

from . import _qtcompat

__all__ = ["make_described", "set_description"]


def make_described(widget, name: str) -> None:
    """Put ``widget`` in the tab order and give it the spoken name ``name``."""
    widget.setFocusPolicy(_qtcompat.Qt.FocusPolicy.StrongFocus)
    widget.setAccessibleName(name)


def set_description(widget, text: str) -> bool:
    """Describe what ``widget`` shows now; True if the words changed.

    The same words become the tooltip, and assistive technology is told the
    description changed.
    """
    if text == widget.accessibleDescription():
        return False
    widget.setAccessibleDescription(text)
    widget.setToolTip(text)
    accessible, event = _qtcompat.QAccessible, _qtcompat.QAccessibleEvent
    if accessible is not None and event is not None:
        try:
            accessible.updateAccessibility(
                event(widget, accessible.Event.DescriptionChanged))
        except Exception:  # noqa: BLE001 — a failed notice must never break drawing
            pass
    return True
