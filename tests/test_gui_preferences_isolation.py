"""Preferences offers every code-isolation level the Code menu offers.

A saved level that the Preferences list lacked was shown as the first
item, "off", and pressing OK then turned isolation off.
"""
import pytest

pytest.importorskip("PySide6")

from abax.gui.dialogs import preferences_dialog  # noqa: E402
from abax.gui.mixin_console import ConsoleMixin  # noqa: E402


def test_preferences_lists_every_isolation_level():
    offered = [key for key, _label in preferences_dialog._ISOLATION]
    assert offered == list(ConsoleMixin._ISOLATION_ORDER)


def test_isolation_labels_are_plain_words():
    for _key, label in preferences_dialog._ISOLATION:
        assert label.strip()
        assert label[0].isupper()
