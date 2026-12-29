"""Conditional formats in words: the matched rule, and colors told apart."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.format.condformat import CondRule  # noqa: E402
from abax.gui._qtcompat import QApplication, QColor, QEvent, QLabel, Qt  # noqa: E402
from abax.gui.dialogs.condformat_dialog import _KINDS, CondFormatDialog  # noqa: E402
from abax.gui.grid.grid_model import rule_words  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen  # noqa: E402

Role = Qt.ItemDataRole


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


def _fill(win, *values):
    for row, value in enumerate(values):
        win._doc.workbook.sheet.set_cell(row, 0, str(value))


def _rules(win, *rules):
    win._doc.workbook.sheet.cond_rules = list(rules)
    win.refresh_table()


def _words(win, row):
    return win._model.data(win._model.index(row, 0), Role.AccessibleDescriptionRole)


def test_a_matched_cell_says_which_rule_and_the_others_say_nothing(win):
    _fill(win, 5, 150)
    _rules(win, CondRule("A1:A9", ">", "100"))
    assert _words(win, 1) == "format: greater than 100"
    assert _words(win, 0) is None
    assert _words(win, 2) is None


def test_every_rule_that_matched_is_named_after_the_formula(win):
    _fill(win, "=100+50", 1)
    _rules(win, CondRule("A1:A9", ">", "100"), CondRule("A1:A9", "<", "3"),
           CondRule("A1:A9", "between", "120", "160"))
    assert _words(win, 0) == (
        "formula =100+50, format: greater than 100; between 120 and 160")


def test_a_color_scale_says_where_the_value_lies(win):
    _fill(win, 0, 25, 100, "text")
    _rules(win, CondRule("A1:A4", "colorscale", "#0000ff", "#ff8800"))
    assert [_words(win, r) for r in range(4)] == [
        "format: color scale, lowest", "format: color scale, 25 percent",
        "format: color scale, highest", None]


def test_the_words_follow_an_edit(win):
    _fill(win, 5)
    _rules(win, CondRule("A1:A9", ">", "100"))
    assert _words(win, 0) is None
    win._commit_cell(0, 0, "101")
    assert _words(win, 0) == "format: greater than 100"


def test_a_color_never_comes_without_words(win):
    """For each kind of rule: a filled cell has words, an unfilled one has none."""
    values = {"contains": "app", "beginswith": "app", "endswith": "ple", "regex": "^a",
              "between": "2", "top_n": "1", "bottom_n": "1", "top_pct": "20",
              "bottom_pct": "20", "==": "5", "!=": "5", ">": "5", "<": "5",
              ">=": "5", "<=": "5", "colorscale": "#0000ff", "colorscale3": "#0000ff"}
    _fill(win, 1, 5, 5, 9, "apple", "")
    for kind, _label in _KINDS:
        rule = CondRule("A1:A6", kind, values.get(kind),
                        "#ff8800" if kind.startswith("color") else "6")
        _rules(win, rule)
        filled = [win._model.data(win._model.index(r, 0), Role.BackgroundRole) is not None
                  for r in range(6)]
        assert any(filled), kind
        assert [_words(win, r) is not None for r in range(6)] == filled, kind


def test_every_kind_has_words_of_its_own():
    said = {rule_words(CondRule("A1", kind, "3", "7")) for kind, _ in _KINDS
            if not kind.startswith("color")}
    assert len(said) == len(_KINDS) - 2
    assert not any(ch in text for text in said for ch in "<>=!%^_")


# --- the dialog -----------------------------------------------------------------


@pytest.mark.parametrize("kind", ["colorscale", "colorscale3"])
def test_a_new_scale_runs_from_blue_to_orange(win, kind):
    dialog = CondFormatDialog(win)
    dialog._kind.setCurrentIndex(dialog._kind.findData(kind))
    dialog._accept()
    rule = win._doc.workbook.sheet.cond_rules[-1]
    low, high = QColor(rule.value), QColor(rule.value2)
    assert 200 <= low.hue() <= 240                            # blue
    assert 20 <= high.hue() <= 40                             # orange
    if kind == "colorscale3":
        middle = QColor(rule.color)
        assert middle.lightness() > 235 and middle.hsvSaturation() < 15


def test_a_saved_scale_keeps_its_colors(win):
    saved = CondRule("A1:A3", "colorscale3", "#a6e3a1", "#f38ba8", "#f9e2af").to_dict()
    _fill(win, 0, 5, 10)
    _rules(win, CondRule.from_dict(saved))
    dialog = CondFormatDialog(win)
    dialog._range.setText("B1:B2")
    dialog._accept()                                          # another rule beside it
    assert win._doc.workbook.sheet.cond_rules[0].to_dict() == saved
    shown = [win._model.data(win._model.index(r, 0), Role.BackgroundRole).color().name()
             for r in range(3)]
    assert shown == ["#a6e3a1", "#f9e2af", "#f38ba8"]


def test_color_buttons_say_the_color_in_words(win):
    dialog = CondFormatDialog(win)
    assert dialog._color_btn.accessibleName().startswith("Fill color, ")
    dialog._kind.setCurrentIndex(dialog._kind.findData("colorscale3"))
    names = [b.accessibleName() for b in
             (dialog._color_btn, dialog._color2_btn, dialog._color3_btn)]
    assert [n.split(", ")[0] for n in names] == [
        "Lowest color", "Highest color", "Middle color"]
    assert "blue" in names[0] and "orange" in names[1] and "white" in names[2]


def test_the_added_rule_is_announced_once(win):
    heard = listen(win)
    dialog = CondFormatDialog(win)
    dialog._value.setText("100")
    dialog._accept()
    assert heard.words == ["Format added: greater than 100"]


def test_a_picked_color_survives_a_change_of_kind(win):
    dialog = CondFormatDialog(win)
    dialog._color = "#123456"
    for kind in ("colorscale", ">", "colorscale3"):
        dialog._kind.setCurrentIndex(dialog._kind.findData(kind))
        assert dialog._color == "#123456"


def test_a_range_that_cannot_be_read_is_refused_aloud(win):
    win._doc.workbook.sheet.cond_rules.clear()
    heard = listen(win)
    dialog = CondFormatDialog(win)
    dialog._range.setText("the lot")
    dialog._accept()
    assert heard == [("Not a range: the lot", True)]
    assert win._doc.workbook.sheet.cond_rules == []


def test_the_dialog_is_in_us_spelling(win):
    dialog = CondFormatDialog(win)
    for i in range(dialog._kind.count()):
        dialog._kind.setCurrentIndex(i)
        said = [lbl.text() for lbl in dialog.findChildren(QLabel)]
        said += [dialog._kind.itemText(i), dialog._kind.accessibleDescription()]
        assert not any("colour" in text.lower() for text in said)
