"""The Qt shim's contract: both bindings export the same names, and spoken
announcements are posted when the binding can and skipped quietly when not.

Nothing here speaks. The class the shim posts through is replaced by a fake
that records the event, which is also how later tests should capture speech.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui import _qtcompat as qt  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return qt.QApplication.instance() or qt.QApplication([])


@pytest.fixture()
def widget(app):
    w = qt.QWidget()
    yield w
    w.deleteLater()


class _Recorder:
    """Stands in for ``QAccessible``; keeps the real enums, records the posts."""

    AnnouncementPoliteness = getattr(qt.QAccessible, "AnnouncementPoliteness", None)

    def __init__(self):
        self.events = []

    def updateAccessibility(self, event):  # noqa: N802 (Qt name)
        self.events.append((event.message(), event.politeness()))


needs_announcements = pytest.mark.skipif(
    not qt.ANNOUNCE_SUPPORTED, reason="this Qt binding has no announcement event")


def _binding_imports():
    """``{module tail: names}`` for each of the two required import blocks."""
    tree = ast.parse(Path(qt.__file__).read_text(encoding="utf-8"))
    block = next(n for n in tree.body if isinstance(n, ast.Try))
    found = []
    for body in (block.body, block.handlers[0].body):
        names = set()
        for node in body:
            if isinstance(node, ast.ImportFrom):
                names |= {(node.module.split(".")[-1], a.asname or a.name)
                          for a in node.names}
        found.append(names)
    return found


def test_both_bindings_export_the_same_names():
    pyside, pyqt = _binding_imports()
    assert pyside and pyside == pyqt


def test_every_imported_name_is_exported():
    pyside, _ = _binding_imports()
    assert {name for _, name in pyside} <= set(qt.__all__)
    assert all(hasattr(qt, name) for name in qt.__all__)


@pytest.mark.parametrize("name", [
    "QShortcut", "QGuiApplication", "QHeaderView", "QActionGroup",
    "QFocusEvent", "QFrame", "QSizePolicy", "QToolButton",
    "QAccessibleAnnouncementEvent", "ANNOUNCE_SUPPORTED", "post_announcement",
])
def test_names_the_later_lanes_need_are_exported(name):
    assert name in qt.__all__ and hasattr(qt, name)


@needs_announcements
@pytest.mark.parametrize("assertive, expected", [(False, "Polite"), (True, "Assertive")])
def test_announcement_is_posted_with_its_politeness(widget, monkeypatch, assertive, expected):
    rec = _Recorder()
    monkeypatch.setattr(qt, "QAccessible", rec)
    assert qt.post_announcement(widget, "Saved budget", assertive) is True
    assert rec.events == [
        ("Saved budget", getattr(rec.AnnouncementPoliteness, expected))]


def test_posting_through_the_real_binding_raises_nothing(widget):
    assert qt.post_announcement(widget, "Saved budget", False) is qt.ANNOUNCE_SUPPORTED


@pytest.mark.parametrize("missing", ["QAccessible", "QAccessibleAnnouncementEvent"])
def test_a_binding_without_the_classes_is_silent(widget, monkeypatch, missing):
    # What PyQt6 looks like from here: the names exist in the shim and are None.
    rec = _Recorder()
    monkeypatch.setattr(qt, "QAccessible", rec)
    monkeypatch.setattr(qt, missing, None)
    assert qt.post_announcement(widget, "Saved budget", True) is False
    assert rec.events == []


def test_no_object_or_no_words_posts_nothing(widget, monkeypatch):
    rec = _Recorder()
    monkeypatch.setattr(qt, "QAccessible", rec)
    assert qt.post_announcement(None, "Saved", False) is False
    assert qt.post_announcement(widget, "   ", False) is False
    assert rec.events == []


def test_a_failing_post_never_reaches_the_caller(widget, monkeypatch):
    class Broken(_Recorder):
        def updateAccessibility(self, event):  # noqa: N802
            raise RuntimeError("Internal C++ object already deleted")

    monkeypatch.setattr(qt, "QAccessible", Broken())
    assert qt.post_announcement(widget, "Saved", False) is False
