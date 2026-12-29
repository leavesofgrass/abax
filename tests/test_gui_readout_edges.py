"""Edges of the spoken readouts and settings.

Signs said in words, a rule with no value, a held key, a function out of its
range, and High contrast acting when it is ticked. A real window runs
offscreen; speech goes to a list, so nothing makes a sound.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.calc.rpn12 import LEGENDS_12C  # noqa: E402
from abax.core.calc.rpn16 import LEGENDS_16C  # noqa: E402
from abax.core.calc.voyager import LEGENDS_15C, VoyagerKeypad  # noqa: E402
from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QEvent,
    QKeyEvent,
    QPushButton,
    Qt,
)
from abax.gui.calc import speech  # noqa: E402
from abax.gui.calc.faceplate import VoyagerFaceplate  # noqa: E402
from abax.gui.dialogs import antenna_modeler_dialog as modeler  # noqa: E402
from abax.gui.dialogs.antenna_dialog import AntennaDialog  # noqa: E402
from abax.gui.dialogs.condformat_dialog import CondFormatDialog  # noqa: E402
from abax.gui.dialogs.preferences_dialog import PreferencesDialog  # noqa: E402
from abax.gui.dialogs.smith_dialog import SmithDialog  # noqa: E402
from abax.gui.dialogs.theme_dialog import ThemeDialog  # noqa: E402
from abax.gui.theming import HIGH_CONTRAST, theme_for  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

Key = Qt.Key


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    _win = MainWindow(Settings(theme="nord"))
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    app.setStyleSheet("")


@pytest.fixture(autouse=True)
def own_solver(monkeypatch):
    """The dialog prefers PyNEC where it is installed; test abax's own solver."""
    from abax.engine import necpy

    monkeypatch.setattr(necpy, "available", lambda: False)


def _hold(widget, key, times):
    """``times`` repeats of a key that is held down."""
    for _ in range(times):
        QApplication.sendEvent(widget, QKeyEvent(
            QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, "", True))


def _settle(widget):
    """Let the pause after a held key run out, without waiting for it."""
    assert widget._settled.isActive()
    widget._settled.stop()
    widget._settled.timeout.emit()


def _key(legends, legend):
    """``(key number, shift key number or None)`` for ``legend``."""
    number, column = next((n, keys.index(legend)) for n, keys in legends.items()
                          if legend in keys)
    shift = {1: "f", 2: "g"}.get(column)
    return number, shift and next(n for n, keys in legends.items() if keys[0] == shift)


def _press_legend(face, legends, legend):
    number, shift = _key(legends, legend)
    if shift is not None:
        face._press(shift)
    face._press(number)


# --- High contrast ---------------------------------------------------------


def test_high_contrast_in_preferences_acts_at_once_and_says_so(win):
    heard = listen(win)
    dialog = PreferencesDialog(win)
    dialog._high_contrast.setChecked(True)
    dialog._apply()
    assert win._theme is HIGH_CONTRAST
    assert heard.words.count("High contrast on") == 1

    dialog._high_contrast.setChecked(False)
    dialog._apply()
    assert win._theme is theme_for("nord")
    assert heard.words.count("High contrast off") == 1


def test_preferences_say_nothing_about_high_contrast_left_alone(win):
    heard = listen(win)
    PreferencesDialog(win)._apply()
    assert not [text for text in heard.words if "contrast" in text.lower()]


def test_the_theme_dialog_says_so_when_high_contrast_is_also_the_saved_theme(win):
    win._settings.theme = "high_contrast"
    win._settings.high_contrast = True
    dialog = ThemeDialog(win)
    assert "High contrast is on" in dialog._list.accessibleDescription()


# --- the antenna modeler ---------------------------------------------------


def test_the_modeler_says_the_sign_of_the_reactance_in_words(win):
    dialog = modeler.AntennaModelerDialog(win)
    heard = listen(win)
    for length in ("0.44", "0.52"):          # short of resonance, then past it
        dialog._driven.setText(length)
        dialog._run_pressed()
    short, long = heard.words
    assert "minus j" in short and "plus j" in long
    for text in heard.words:
        assert " - j" not in text and " + j" not in text


def test_enter_in_a_modeler_field_presses_no_button(win):
    dialog = modeler.AntennaModelerDialog(win)
    assert not [b.text() for b in dialog.findChildren(QPushButton) if b.autoDefault()]


def test_enter_in_a_dimension_field_says_the_result_once(win):
    dialog = modeler.AntennaModelerDialog(win)
    heard = listen(win)
    dialog._driven.setText("0.5")
    dialog._driven.returnPressed.emit()
    assert len(heard) == 1 and heard.words[0].startswith("Gain: ")


def test_enter_in_the_height_field_says_the_pattern_it_drew(win):
    dialog = modeler.AntennaModelerDialog(win)
    dialog._plane.setCurrentIndex(1)
    dialog._ground.setCurrentIndex(2)
    heard = listen(win)
    dialog._height.setText("0.25")
    dialog._height.returnPressed.emit()
    assert len(heard) == 1
    assert heard.words[0].startswith("Angle ") and "ground" in heard.words[0]


# --- a held key ------------------------------------------------------------


def test_a_held_arrow_on_the_antenna_plot_speaks_once_when_it_stops(win):
    heard = listen(win)
    plot = AntennaDialog(win)._plotw
    _hold(plot, Key.Key_Up, 20)                 # from the peak, at 90
    assert heard == []
    _settle(plot)
    assert len(heard) == 1 and heard.words[0].startswith("Bearing 110, gain ")


def test_a_key_pressed_after_a_held_one_speaks_at_once_and_only_once(win):
    heard = listen(win)
    plot = AntennaDialog(win)._plotw
    _hold(plot, Key.Key_Up, 5)
    press(plot, Key.Key_Up)
    assert len(heard) == 1 and heard.words[0].startswith("Bearing 96, gain ")
    assert not plot._settled.isActive()


def test_a_held_arrow_on_the_smith_chart_speaks_once_when_it_stops(win):
    heard = listen(win)
    dialog = SmithDialog(win)
    dialog._r.setText("75")
    dialog._x.setText("25")
    dialog._plot()
    dialog._solution.setCurrentIndex(1)
    heard.clear()
    press(dialog._chart, Key.Key_Home)
    first = heard.words[-1]
    heard.clear()
    _hold(dialog._chart, Key.Key_Right, 20)
    assert heard == []
    _settle(dialog._chart)
    assert len(heard) == 1 and heard.words[0] != first


# --- conditional formats ---------------------------------------------------


def test_a_rule_with_no_value_is_refused_aloud(win):
    rules = win._doc.workbook.sheet.cond_rules
    rules.clear()
    heard = listen(win)
    dialog = CondFormatDialog(win)
    dialog._accept()                            # "greater than", nothing typed
    assert heard == [("No value entered", True)]

    dialog._kind.setCurrentIndex(dialog._kind.findData("between"))
    dialog._value.setText("1")
    dialog._accept()
    assert heard[-1] == ("No second value entered", True)
    assert rules == []


# --- the HP calculators ----------------------------------------------------


def test_inverse_sine_of_three_is_a_message_and_not_a_crash():
    pad = VoyagerKeypad()
    pad._apply("3")
    pad._apply("SIN-1")
    assert pad.message == "Out of range"


def test_an_hp_function_out_of_its_range_is_an_error_aloud(win):
    heard = listen(win)
    face = VoyagerFaceplate(VoyagerKeypad(), LEGENDS_15C, win, "15C")
    press(face, 0, "3")
    _press_legend(face, LEGENDS_15C, "SIN-1")
    assert heard == [("Out of range", True)]


def test_an_hp_key_with_nothing_behind_it_says_so_in_words(win):
    heard = listen(win)
    face = VoyagerFaceplate(VoyagerKeypad(), LEGENDS_15C, win, "15C")
    _press_legend(face, LEGENDS_15C, "x<=y")
    assert heard == [("Not available: X at most Y", True)]


@pytest.mark.parametrize("legends", [LEGENDS_12C, LEGENDS_15C, LEGENDS_16C])
def test_an_hp_message_leads_with_the_news_and_names_the_key_in_words(legends):
    for keys in legends.values():
        for legend in filter(None, keys):
            words = speech.words_for(legend)
            assert speech.spoken_message(
                f"{legend}: not implemented") == f"Not available: {words}"
            assert speech.spoken_message(
                f"{legend}: needs program/solver memory (use the console)"
            ) == f"Console only: {words}"


def test_a_message_that_names_no_key_is_left_as_it_is():
    assert speech.spoken_message("Division by zero") == "Division by zero"
