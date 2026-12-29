"""The calculators by ear: results are spoken once, digits never, Space reads."""

from __future__ import annotations

import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.calc.program import Step  # noqa: E402
from abax.core.calc.rpn12 import LEGENDS_12C, Voyager12Keypad  # noqa: E402
from abax.core.calc.rpn16 import LEGENDS_16C, Voyager16Keypad  # noqa: E402
from abax.core.calc.voyager import LEGENDS_15C, VoyagerKeypad  # noqa: E402
from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QEvent,
    QLabel,
    QPushButton,
    Qt,
    QWidget,
)
from abax.gui.calc import speech  # noqa: E402
from abax.gui.calc.algebraic_faceplate import _KEYS, AlgebraicFaceplate  # noqa: E402
from abax.gui.calc.calculator_panel import CalculatorPanel  # noqa: E402
from abax.gui.calc.faceplate import VoyagerFaceplate  # noqa: E402
from abax.gui.calc.image_faceplate import ImageFaceplate  # noqa: E402
from abax.gui.calc.program_panel import ProgramPanel  # noqa: E402
from abax.gui.calc.ti_faceplate import MENUS, SKINS, TIFaceplate, _build_keys  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402
from tests.test_gui_radio_accessibility import audit  # noqa: E402
from tests.test_image_faceplate import _make_assets  # noqa: E402

Key = Qt.Key
WORDS = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ,.-]*")
LEGENDS = {"12c": LEGENDS_12C, "15c": LEGENDS_15C, "16c": LEGENDS_16C}
KEYPADS = {"12c": Voyager12Keypad, "15c": VoyagerKeypad, "16c": Voyager16Keypad}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    _win = MainWindow(Settings())
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _hp(win, model="15c"):
    return VoyagerFaceplate(KEYPADS[model](), LEGENDS[model], win, model.upper())


def _type(face, text):
    for ch in text:
        press(face, 0, ch)


def _button(face, name):
    found = [b for b in face.findChildren(QPushButton) if b.accessibleName() == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


# --- results once, digits never --------------------------------------------


def test_algebraic_speaks_the_result_and_not_the_digits(win):
    heard = listen(win)
    face = AlgebraicFaceplate(win)
    _type(face, "12.5*2")
    press(face, Key.Key_Backspace)
    _type(face, "4")
    assert heard == []
    press(face, Key.Key_Return)
    assert heard == [("50", False)]


def test_algebraic_error_is_urgent(win):
    heard = listen(win)
    face = AlgebraicFaceplate(win)
    _type(face, "2*(")
    press(face, Key.Key_Return)
    assert heard == [("Error, check the expression", True)]


def test_a_negative_result_says_minus(win):
    heard = listen(win)
    face = AlgebraicFaceplate(win)
    _type(face, "3-8")
    press(face, Key.Key_Return)
    assert heard.words == ["minus 5"]


@pytest.mark.parametrize("model", ["12c", "15c"])
def test_hp_speaks_the_result_and_not_the_entry(win, model):
    heard = listen(win)
    face = _hp(win, model)
    _type(face, "12")
    press(face, Key.Key_Return)
    _type(face, "30")
    assert heard == []
    _type(face, "+")
    assert heard == [("42", False)]


def test_hp_shift_keys_are_silent_and_the_shifted_key_speaks(win):
    heard = listen(win)
    face = _hp(win, "15c")
    number = next(n for n, (_p, _g, blue) in LEGENDS_15C.items() if blue == "x^2")
    _type(face, "9")
    face._press(43)
    assert heard == []
    face._press(number)
    assert heard.words == ["81"]


def test_the_programmer_model_says_its_base(win):
    heard = listen(win)
    face = _hp(win, "16c")
    _type(face, "f")
    press(face, Key.Key_Return)
    _type(face, "1+")
    assert heard.words == ["10 hex"]


def test_hp_errors_are_urgent_and_the_weekday_is_not(win):
    heard = listen(win)
    face = _hp(win, "12c")
    _type(face, "1")
    press(face, Key.Key_Return)
    _type(face, "0/")
    assert len(heard) == 1 and heard[0][1] is True
    heard.clear()

    face = _hp(win, "12c")
    _type(face, "1.012026")
    press(face, Key.Key_Return)
    _type(face, "1")
    face._press(42)
    face._press(16)                               # gold f, DATE
    assert heard == [("1.022026, Friday", False)]


def test_ti_speaks_the_result_and_not_the_digits(win):
    heard = listen(win)
    face = TIFaceplate(win)
    _type(face, "6*7")
    assert heard == []
    press(face, Key.Key_Return)
    assert heard == [("42", False)]
    _type(face, "6*")
    press(face, Key.Key_Return)
    assert heard[1:] == [("Syntax error", True)]


def test_ti_menu_and_trace_can_be_followed(win):
    heard = listen(win)
    face = TIFaceplate(win)
    face._do("@math")
    assert heard.words[-1].startswith("To fraction, item 1 of 11")
    press(face, Key.Key_Down)
    assert heard.words[-1].startswith("To decimal, item 2 of 11")
    face._do("@clear")

    face.engine.set_function(1, "X^2")
    face._do("@trace")
    press(face, Key.Key_Right)
    x, y, _px, _py = face.trace_point()
    said = re.fullmatch(r"Y1, X (minus )?([\d.]+), Y ([\d.]+)", heard.words[-1])
    assert said, heard.words[-1]
    assert float(said[2]) * (-1 if said[1] else 1) == pytest.approx(x, abs=1e-3)
    assert float(said[3]) == pytest.approx(y, abs=1e-3)


def test_every_ti_menu_item_is_in_words():
    for spec in MENUS.values():
        for _tab, items in spec["tabs"]:
            for label, _paste in items:
                assert WORDS.fullmatch(speech.words_for(label)), label


# --- the read key and the announcement level -------------------------------


@pytest.mark.parametrize("build, typed, want", [
    (lambda w: AlgebraicFaceplate(w), "2*3", "2 times 3, radians"),
    (lambda w: _hp(w, "15c"), "42", "42"),
    (lambda w: _hp(w, "16c"), "", "0 hex"),
    (lambda w: TIFaceplate(w), "2+3", "Entry 2 plus 3"),
])
def test_space_reads_the_display(win, build, typed, want):
    heard = listen(win)
    face = build(win)
    _type(face, typed)
    heard.clear()
    press(face, Key.Key_Space, " ")
    assert heard.words == [want]


def test_read_says_an_armed_shift_key(win):
    heard = listen(win)
    face = _hp(win, "15c")
    face._press(42)
    press(face, Key.Key_Space, " ")
    assert heard.words == ["0, gold f is on"]


def test_the_level_none_silences_results_but_not_the_read_key(win):
    win._settings.announce_level = "none"
    heard = listen(win)
    for face in (AlgebraicFaceplate(win), _hp(win), TIFaceplate(win)):
        _type(face, "2")
        press(face, Key.Key_Return)
        _type(face, "3+")
        press(face, Key.Key_Return)
    assert heard == []
    press(face, Key.Key_Space, " ")
    assert len(heard) == 1


def test_the_read_display_button(win):
    heard = listen(win)
    panel = CalculatorPanel(win)
    panel.setParent(win)
    for i in range(panel._model_box.count()):
        panel._model_box.setCurrentIndex(i)
        heard.clear()
        _button(panel, "Read display").click()
        assert len(heard) == 1, panel._model_box.currentText()
        assert WORDS.fullmatch(heard.words[0])


# --- names in words --------------------------------------------------------


@pytest.mark.parametrize("model", list(LEGENDS))
def test_every_hp_key_is_a_button_named_in_words(win, model):
    face = _hp(win, model)
    names = [b.accessibleName() for b in face.findChildren(QPushButton)]
    assert len(names) == len([1 for p, _g, _b in LEGENDS[model].values() if p])
    assert {"Enter", "Plus", "Minus", "Times", "Divided by"} <= set(names)
    for legends in LEGENDS[model].values():
        for token in filter(None, legends):
            assert WORDS.fullmatch(speech.words_for(token)), token
    root = [b for b in face.findChildren(QPushButton)
            if "Square root" in b.accessibleName() + b.accessibleDescription()]
    assert len(root) == (0 if model == "12c" else 1)


def test_a_legend_shared_by_two_models_gets_the_right_name(win):
    assert "Gold f Interest" in _button(
        _hp(win, "12c"), "Interest rate").accessibleDescription()
    assert not [b for b in _hp(win, "15c").findChildren(QPushButton)
                if "Interest" in b.accessibleDescription()]
    _button(_hp(win, "16c"), "C")                 # the hex digit, not "Clear"


def test_pressing_a_named_hp_key_works(win):
    heard = listen(win)
    face = _hp(win, "15c")
    for name in ("9", "Square root"):
        _button(face, name).click()
    assert heard.words == ["3"]


def test_every_ti_and_algebraic_key_is_named_in_words(win):
    for skin in SKINS:
        face = TIFaceplate(win, skin)
        keys = face.findChildren(QPushButton)
        assert len(keys) == len(_build_keys("WINDOW"))
        assert {"Enter", "Plus", "X squared", "Up"} <= {b.accessibleName() for b in keys}
        for b in keys:
            assert WORDS.fullmatch(b.accessibleName()), b.accessibleName()
            assert WORDS.fullmatch(b.accessibleDescription() or "none")
    face = AlgebraicFaceplate(win)
    names = [b.accessibleName() for b in face.findChildren(QPushButton)]
    assert len(set(names)) == len(names) == sum(len(row) for row in _KEYS)
    assert {"Equals", "Plus", "Square root", "Clear", "Delete"} <= set(names)
    assert all(WORDS.fullmatch(n) for n in names)


def test_the_panels_are_labeled_in_words(win):
    panel = CalculatorPanel(win)
    panel.setParent(win)
    panel.toggle_program_panel(True)
    texts = [b.text() for b in panel.findChildren(QPushButton) if b.text()]
    assert {"Program", "Get from cell", "Send to cell", "Hide", "Record", "Run"} <= set(texts)
    assert all(WORDS.fullmatch(t) for t in texts), texts


def test_the_displays_are_named_with_their_value(win):
    for face in (AlgebraicFaceplate(win), _hp(win)):
        _type(face, "42")
        shown = [lbl.accessibleName() for lbl in face.findChildren(QLabel)]
        assert [s for s in shown if s.startswith("Display 42")], shown
    face = TIFaceplate(win)
    _type(face, "42")
    assert face._screen.accessibleDescription() == "Entry 42"


def test_typing_does_not_change_the_words_on_the_focused_face(win):
    # A screen reader speaks a change to the focused control's description.
    for face in (AlgebraicFaceplate(win), _hp(win), TIFaceplate(win)):
        before = (face.accessibleName(), face.accessibleDescription())
        assert all(before) and "Space" in before[1]
        _type(face, "42")
        assert (face.accessibleName(), face.accessibleDescription()) == before


def test_the_key_buttons_draw_nothing(win):
    # They are for a screen reader; the painted keys are the picture.
    for face in (_hp(win), TIFaceplate(win)):
        face.resize(400, 400)
        for b in face.findChildren(QPushButton):
            b.show()                              # or the picture leaves them out
        shown = face.grab().toImage()
        for b in face.findChildren(QPushButton):
            assert not b.geometry().isEmpty()
            b.hide()
        assert face.grab().toImage() == shown


def test_the_image_faceplate_passes_the_audit(win, tmp_path):
    heard = listen(win)
    face = ImageFaceplate(Voyager16Keypad(), _make_assets(tmp_path / "16c"), win,
                          legends=LEGENDS_16C)
    assert audit(face) == []
    assert {b.accessibleName() for b in face.findChildren(QPushButton)} == {"A", "Enter"}
    _type(face, "a")
    press(face, Key.Key_Space, " ")
    assert heard.words == ["A"]


# --- program memory and the model list -------------------------------------


def test_running_a_program_speaks_the_answer(win):
    heard = listen(win)
    host = QWidget(win)
    host._window = win
    face = _hp(host)
    panel = ProgramPanel(face, host, step_cap=50)
    panel._run()
    assert heard == [("Program is empty, record some keys first", True)]
    heard.clear()
    for token in ("6", "7", "*"):
        panel.append_step(Step.feed(token))
    panel._run()
    assert len(heard) == 1 and heard.words[0].startswith("42, ran 3 steps")
    heard.clear()
    panel._clear()
    panel.append_step(Step.lbl("a"))
    panel.append_step(Step.gto("a"))
    panel._run()
    assert heard[-1][1] is True and "step cap" in heard.words[-1]


def test_arrowing_through_the_models_keeps_focus_in_the_list(win, monkeypatch):
    panel = CalculatorPanel(win)
    panel.setParent(win)
    monkeypatch.setattr(panel._model_box, "hasFocus", lambda: True)
    taken = []
    monkeypatch.setattr(AlgebraicFaceplate, "setFocus", lambda self: taken.append(self))
    panel._model_box.setCurrentIndex(0)
    assert panel._kind == "alg" and taken == []
    monkeypatch.setattr(panel._model_box, "hasFocus", lambda: False)
    panel._rebuild()
    assert len(taken) == 1
