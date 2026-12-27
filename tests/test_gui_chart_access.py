"""Custom-painted charts: reachable by Tab, named, and described in words."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui import _qtcompat as qt  # noqa: E402
from abax.gui.chart_access import make_described, set_description  # noqa: E402


@pytest.fixture()
def widget():
    app = qt.QApplication.instance() or qt.QApplication([])
    w = qt.QWidget()
    yield w
    w.deleteLater()
    app.processEvents()


@pytest.fixture()
def changes(monkeypatch):
    """Record the description-changed events instead of sending them."""
    if qt.QAccessible is None:
        pytest.skip("this Qt binding has no accessibility classes")
    events = []

    class Recorder:
        Event = qt.QAccessible.Event

        @staticmethod
        def updateAccessibility(event):  # noqa: N802 (Qt name)
            events.append(event.type())

    monkeypatch.setattr(qt, "QAccessible", Recorder)
    return events


def test_make_described_names_it_and_puts_it_in_the_tab_order(widget):
    assert widget.focusPolicy() == qt.Qt.FocusPolicy.NoFocus
    make_described(widget, "Antenna pattern plot")
    assert widget.focusPolicy() == qt.Qt.FocusPolicy.StrongFocus
    assert widget.accessibleName() == "Antenna pattern plot"


def test_set_description_describes_and_notifies_once(widget, changes):
    assert set_description(widget, "Rising, 3 to 9") is True
    assert widget.accessibleDescription() == "Rising, 3 to 9"
    assert widget.toolTip() == "Rising, 3 to 9"
    assert set_description(widget, "Rising, 3 to 9") is False   # nothing new
    assert changes == [qt.QAccessible.Event.DescriptionChanged]


def test_set_description_works_without_accessibility_classes(widget, monkeypatch):
    monkeypatch.setattr(qt, "QAccessible", None)
    monkeypatch.setattr(qt, "QAccessibleEvent", None)
    assert set_description(widget, "Falling, 9 to 3") is True
    assert widget.accessibleDescription() == "Falling, 9 to 3"


def test_a_failing_notification_never_breaks_drawing(widget, monkeypatch):
    class Broken:
        Event = getattr(qt.QAccessible, "Event", None)

        @staticmethod
        def updateAccessibility(event):  # noqa: N802
            raise RuntimeError("no bridge")

    monkeypatch.setattr(qt, "QAccessible", Broken)
    assert set_description(widget, "Flat at 5") is True
    assert widget.accessibleDescription() == "Flat at 5"
