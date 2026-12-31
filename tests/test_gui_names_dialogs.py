"""The dialogs from Borders to Hex viewer: what they are called, what they say.

``test_gui_radio_accessibility.py`` proves that every control has *a* name.
This file proves the names tell controls apart, that results and failures are
spoken with the right urgency, and that words are used in place of symbols.
"""

from __future__ import annotations

import importlib
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QComboBox,
    QEvent,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QTableWidget,
    QWidget,
)
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen  # noqa: E402

#: ``{class: module}`` for every dialog this file covers.
DIALOGS = {
    "BorderDialog": "border_dialog",
    "BudgetWizard": "budget_dialog",
    "ClipboardDialog": "clipboard_dialog",
    "ConvertDialog": "convert_dialog",
    "CurveFitDialog": "curvefit_dialog",
    "DataFrameDialog": "dataframe_dialog",
    "DependencyChooser": "deps_dialog",
    "DepTraceDialog": "deptrace_dialog",
    "DescribeDialog": "describe_dialog",
    "EquationDialog": "equation_dialog",
    "FileManagerDialog": "filemanager_dialog",
    "FilterDialog": "filter_dialog",
    "FindReplaceDialog": "find_dialog",
    "FormulaBrowser": "formula_browser",
    "GoalSeekDialog": "goalseek_dialog",
    "HamLogDialog": "hamlog_dialog",
    "HexDialog": "hex_dialog",
}
SYMBOLS = set("→←↔×—–…✓✗▶◀📌≥≤·²“”") | {"->", "<dir>", "[ ]", "~"}


def _class(name):
    return getattr(importlib.import_module(f"abax.gui.dialogs.{DIALOGS[name]}"), name)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    window = MainWindow(Settings())
    window.heard = listen(window)
    yield window
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _fill(win, *rows):
    sheet = win._doc.workbook.sheet
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            sheet.set_cell(r, c, str(value))


def _buttons(dialog):
    return [w for w in dialog.findChildren(QWidget) if w.inherits("QAbstractButton")]


def _button(dialog, text):
    return next(b for b in _buttons(dialog) if b.text() == text)


# --- all of them -----------------------------------------------------------


@pytest.mark.parametrize("name", DIALOGS)
def test_opening_a_dialog_says_nothing_by_itself(win, name):
    """The screen reader reads the new window; a message would talk over it."""
    _class(name)(win)
    assert win.heard == []


@pytest.mark.parametrize("name", DIALOGS)
def test_controls_use_words_not_symbols(win, name):
    dialog = _class(name)(win)
    said = [dialog.windowTitle()]
    for button in _buttons(dialog):
        said += [button.text(), button.accessibleName(), button.toolTip()]
    for field in dialog.findChildren(QLineEdit):
        said += [field.accessibleName(), field.placeholderText()]
    for combo in dialog.findChildren(QComboBox):
        said += [combo.itemText(i) for i in range(combo.count())]
    skip = {"FormulaBrowser": "_info", "EquationDialog": "_preview"}.get(name)
    said += [lbl.text() for lbl in dialog.findChildren(QLabel)
             if skip is None or lbl is not getattr(dialog, skip)]
    if name in ("FileManagerDialog", "ConvertDialog"):
        folders = {f.text() for f in dialog.findChildren(QLineEdit)}
        said = [text for text in said if text not in folders]
    bad = [(text, mark) for text in said for mark in SYMBOLS if mark in text]
    assert not bad


@pytest.mark.parametrize("name", DIALOGS)
def test_no_two_fields_share_a_name(win, name):
    dialog = _class(name)(win)
    names = [w.accessibleName() for kind in
             (QLineEdit, QComboBox, QListWidget, QPlainTextEdit, QTableWidget)
             for w in dialog.findChildren(kind) if w.accessibleName()]
    assert len(names) == len(set(names))


# --- borders, budget -------------------------------------------------------


def test_the_border_presets_say_what_they_ticked(win):
    dialog = _class("BorderDialog")(win)
    assert dialog._style.accessibleName() == "Line weight"
    dialog._all_btn.click()
    dialog._none_btn.click()
    assert win.heard.words == ["All 4 edges ticked",
                               "No borders, OK clears the selection"]
    assert dialog._note.text() == win.heard.words[-1]


def test_the_budget_says_what_is_left_after_each_change(win):
    dialog = _class("BudgetWizard")(win)
    dialog._table.item(0, 1).setText("0")
    first = win.heard.words[-1]
    assert first.startswith("Unallocated ") and first.endswith(" of 3000")
    assert dialog._summary.text() == first
    assert len(win.heard) == 1

    _button(dialog, "Seed categories").click()
    assert win.heard.words[1:] == ["Unallocated 0, allocated 3000 of 3000"]

    rows = dialog._table.rowCount()
    _button(dialog, "Add row").click()
    assert win.heard.words[-1] == f"Row {rows + 1} added"


def test_the_budget_says_when_no_row_can_be_removed(win):
    dialog = _class("BudgetWizard")(win)
    dialog._table.setCurrentCell(-1, -1)
    _button(dialog, "Remove row").click()
    assert win.heard == [("No row selected", True)]
    dialog.create_budget()
    assert win.heard[-1] == ("Budget sheet 'Budget' created", False)


# --- circuit ---------------------------------------------------------------


def test_the_circuit_tabs_say_the_answer(win):
    dialog = _class_circuit()(win)
    assert win.heard == []
    dialog.compute_ohms()
    dialog.compute_tau()
    dialog.compute_resonance()
    dialog.compute_impedance()
    ohms, tau, resonance, impedance = win.heard
    assert ohms == ("Voltage 100 V, Current 2 A, Resistance 50 ohms, Power 200 W", False)
    assert tau == ("Time constant 220 s", False)
    assert resonance[0].startswith("Resonant frequency 3.559 MHz, Q ")
    assert impedance[0].startswith("Impedance 499")
    assert " ohms at -36.79 degrees" in impedance[0] and "voltage lags current" in impedance[0]
    assert not [ch for text in win.heard.words for ch in "Ωτ∠°−" if ch in text]


def test_the_circuit_tabs_interrupt_with_a_failure(win):
    dialog = _class_circuit()(win)
    dialog._ohm["current"].setText("1")
    dialog._tau_r.setText("bogus")
    dialog._res_r.setText("bogus")
    dialog._imp["freq"].setText("bogus")
    for compute in (dialog.compute_ohms, dialog.compute_tau,
                    dialog.compute_resonance, dialog.compute_impedance):
        compute()
    assert len(win.heard) == 4
    assert all(urgent and text.startswith("Could not ") for text, urgent in win.heard)


def _class_circuit():
    from abax.gui.dialogs.circuit_dialog import CircuitDialog

    return CircuitDialog


# --- clipboard -------------------------------------------------------------


def test_the_clipboard_history_says_each_change(win):
    win._clipboard.add("one")
    win._clipboard.add("two")
    dialog = _class("ClipboardDialog")(win)
    for press in ("Pin", "Pin", "Remove", "Pin", "Clear"):
        _button(dialog, press).click()
    assert win.heard.words == ["Pinned", "Unpinned", "Removed, 1 left", "Pinned",
                               "Cleared, 1 pinned kept"]
    assert dialog._list.item(0).text().startswith("Pinned: ")
    _button(dialog, "Paste").click()
    assert win.heard.words[-1] == "Pasted from history"


def test_an_empty_clipboard_history_refuses_aloud(win):
    dialog = _class("ClipboardDialog")(win)
    for press in ("Paste", "Copy", "Pin", "Remove"):
        _button(dialog, press).click()
    assert win.heard == [("No entry selected", True)] * 4


# --- convert ---------------------------------------------------------------


@pytest.fixture()
def book(tmp_path):
    """An .xlsx with a comment, which abax cannot carry."""
    openpyxl = pytest.importorskip("openpyxl")
    from openpyxl.comments import Comment

    wb = openpyxl.Workbook()
    wb.active.title = "Data"
    wb.active["A1"] = "site"
    wb.active["A1"].comment = Comment("look", "someone")
    path = tmp_path / "book.xlsx"
    wb.save(path)
    return path


def _convert(win, paths, ext=".json"):
    dialog = _class("ConvertDialog")(win, [str(p) for p in paths])
    dialog._fmt.setCurrentIndex(dialog._fmt.findData(ext))
    dialog._convert_btn.click()
    return dialog


def test_a_conversion_shows_and_counts_what_the_file_lost(win, book, tmp_path):
    dialog = _convert(win, [book])
    assert dialog._log.toPlainText().splitlines() == [
        "Converted: book.xlsx to book.json",
        "Note: 1 comment was not loaded, at Data!A1"]
    assert win.heard == [(f"1 note, converted 1 of 1 file to {tmp_path}", False)]


def test_a_failed_conversion_comes_first(win, tmp_path):
    good, gone = tmp_path / "good.csv", tmp_path / "gone.csv"
    good.write_text("1\n", encoding="utf-8")
    gone.write_text("1\n", encoding="utf-8")
    dialog = _class("ConvertDialog")(win, [str(good), str(gone)])
    gone.rename(tmp_path / "elsewhere.csv")
    dialog._fmt.setCurrentIndex(dialog._fmt.findData(".json"))
    dialog._convert_btn.click()
    lines = dialog._log.toPlainText().splitlines()
    assert lines[0] == "Converted: good.csv to good.json"
    assert lines[1].startswith("Failed: gone.csv, no such file")
    assert win.heard == [(f"1 failed, converted 1 of 2 files to {tmp_path}", True)]


def test_a_conversion_with_nothing_to_do_says_why(win, tmp_path):
    dialog = _convert(win, [])
    assert win.heard == [("No files to convert, add some first", True)]
    assert dialog._log.toPlainText() == win.heard.words[0]
    plain = tmp_path / "plain.csv"
    plain.write_text("1\n", encoding="utf-8")
    dialog._files.addItem(str(plain))
    dialog._out_dir.setText(str(tmp_path / "nowhere"))
    dialog._convert_btn.click()
    assert win.heard.words[-1].startswith("No such output folder: ")
    assert win.heard[-1][1]


def test_the_file_list_says_how_many_are_left(win, tmp_path):
    paths = [tmp_path / "a.csv", tmp_path / "b.csv"]
    for path in paths:
        path.write_text("1\n", encoding="utf-8")
    dialog = _class("ConvertDialog")(win, [str(p) for p in paths])
    _button(dialog, "Remove").click()
    dialog._files.item(0).setSelected(True)
    _button(dialog, "Remove").click()
    _button(dialog, "Clear").click()
    assert win.heard == [("No file selected", True), ("Removed 1, 1 left", False),
                         ("File list cleared", False)]


# --- curve fit, DataFrame, optional features -------------------------------


def test_a_curve_fit_says_its_quality_then_the_equation(win):
    _fill(win, (0, 1), (1, 3), (2, 5), (3, 7))
    dialog = _class("CurveFitDialog")(win)
    dialog._x.setText("A1:A4")
    dialog._y.setText("B1:B4")
    dialog._model.setCurrentIndex(0)
    dialog._apply()
    assert win.heard == [("R squared 1.000000, y = 1 + 2 x", False)]
    assert dialog._readout.text() == win.heard.words[0]


@pytest.mark.parametrize("model, start", [(1, "y = "), (2, "y = 1 times e to the power 1 x"),
                                          (3, "y = ")])
def test_every_fit_is_in_words(win, model, start):
    from math import exp

    dialog = _class("CurveFitDialog")(win)
    xs = [1.0, 2.0, 3.0, 4.0]
    text, fitted = dialog._fit(dialog._model.itemText(model), xs, [exp(x) for x in xs])
    quality, equation = text.split(", ", 1)
    assert quality.startswith("R squared ") and equation.startswith(start)
    assert len(fitted) == 4
    assert not [ch for ch in "·^²" if ch in text]


def test_the_dataframe_statistics_say_where_they_went(win):
    pytest.importorskip("pandas")
    _fill(win, ("n",), (1,), (2,))
    dialog = _class("DataFrameDialog")(win)
    assert dialog._view.accessibleName() == "DataFrame summary"
    dialog._write_describe()
    assert win.heard.words[-1].startswith("Statistics written at ")
    assert win.heard[-1][1] is False


def test_a_preset_says_how_many_features_it_ticked(win):
    dialog = _class("DependencyChooser")(win)
    dialog._apply_preset("all")
    ticked = sum(cb.isEnabled() and cb.isChecked() for cb in dialog._boxes.values())
    noun = "feature" if ticked == 1 else "features"
    assert win.heard == [(f"{ticked} {noun} ticked", False)]


def test_installing_nothing_says_so(win, monkeypatch):
    from abax import autodeps

    monkeypatch.setattr(autodeps, "ensure_feature", lambda _key: [])
    monkeypatch.setattr(autodeps, "set_enabled", lambda _on: None)
    monkeypatch.setattr("abax.settings.save_settings", lambda *a, **k: None)
    _class("DependencyChooser")(win)._install()
    assert win.heard == [("Nothing to install, all present", False)]


# --- dependency trace, statistics, equation --------------------------------


def test_the_trace_is_words_with_a_level_for_each_line(win):
    _fill(win, ("=B1+C1", 5, "=B1*2"))
    dialog = _class("DepTraceDialog")(win)
    assert dialog._view.toPlainText().splitlines() == [
        "A1 =B1+C1", "B1 5, level 1", "C1 =B1*2, level 1", "B1 5, level 2"]
    dialog.refresh()
    assert win.heard == [("Precedents of A1, 3 lines", False)]
    dialog._direction.setCurrentIndex(1)
    assert win.heard.words[-1] == "A1 has no dependents"
    assert dialog._view.toPlainText().startswith("A1 has no dependents")


def test_a_cycle_is_named_in_the_trace(win):
    _fill(win, ("=A1",))
    dialog = _class("DepTraceDialog")(win)
    assert dialog._view.toPlainText().splitlines()[1] == "A1 =A1, cycle, level 1"


def test_the_statistics_are_said_when_asked_for(win):
    _fill(win, (2,), (4,), (6,))
    dialog = _class("DescribeDialog")(win)
    dialog._in.setText("A1:A3")
    dialog._compute_btn.click()
    dialog._in.setText("Z1:Z3")
    dialog._compute_btn.click()
    assert win.heard == [("Mean 4, count 3", False), ("No numbers in this range", True)]
    assert dialog._table.item(4, 1).text() == "none"          # no mode of nothing
    dialog._in.setText("A1:A3")
    dialog._compute_btn.click()
    dialog._write_sheet()
    assert win.heard.words[-1] == "Statistics on sheet 'Describe'"


def test_the_equation_editor_says_what_it_did(win, monkeypatch):
    from abax.core import pandoc

    monkeypatch.setattr(pandoc, "available", lambda: False)
    monkeypatch.setattr(pandoc, "ensure", lambda: False)
    monkeypatch.setattr("abax.gui.dialogs.equation_dialog.to_mathml", lambda _t: "<math/>")
    dialog = _class("EquationDialog")(win)
    dialog._gen_mathml()
    dialog._insert()
    dialog._get_pandoc()
    assert win.heard == [
        ("MathML ready, made without pandoc", False),
        ("Equation inserted in A1", False),
        ("Installing pandoc", False),
        ("Pandoc not installed, check the network", True)]
    assert dialog._status.text() == win.heard.words[-1]


def test_the_equation_preview_reads_the_equation(win):
    dialog = _class("EquationDialog")(win)
    dialog._latex.setText("a+b")
    assert dialog._preview.accessibleName() == f"Preview: {dialog._preview.text()}"
    assert "a" in dialog._preview.text()


# --- file manager ----------------------------------------------------------


@pytest.fixture()
def files(win, tmp_path):
    """A file manager over left/ (a.txt, sub/) and right/ (empty)."""
    (tmp_path / "left" / "sub").mkdir(parents=True)
    (tmp_path / "right").mkdir()
    (tmp_path / "left" / "a.txt").write_text("alpha", encoding="utf-8")
    dialog = _class("FileManagerDialog")(win, start_dir=str(tmp_path / "left"))
    dialog.right.set_dir(str(tmp_path / "right"))
    dialog._set_active(dialog.left)
    win.heard.clear()
    return dialog


def test_the_two_panes_are_told_apart(files):
    for pane, side in ((files.left, "Left"), (files.right, "Right")):
        assert pane._table.accessibleName() == f"{side} files"
        assert pane._address.accessibleName() == f"{side} folder"
        assert pane._up.accessibleName() == f"Up, {side.lower()} pane"
    assert files._output.accessibleName() == "Command output"


def test_a_folder_says_it_is_one_after_its_name(files):
    shown = [files.left._table.item(r, 0).text() for r in range(2)]
    assert shown == ["sub, folder", "a.txt"]
    assert files.left._table.item(0, 1).text() == "folder"


def test_going_to_a_folder_says_where_and_how_full(win, files):
    files.left.go_up()
    assert win.heard.words[-1].endswith(", 2 items")
    files.left._address.setText("no-such-folder-here")
    files.left._address_entered()
    assert win.heard[-1] == ("No such folder: no-such-folder-here", True)


def test_a_copy_says_how_many(win, files):
    files.left.select_names(["a.txt"])
    files._copy()
    files.left._table.clearSelection()
    files._duplicate()
    assert win.heard == [("Copied 1", False), ("Nothing selected to duplicate", True)]


def test_a_partial_failure_is_said_first(win, files, monkeypatch):
    from abax.gui.dialogs import filemanager_dialog as module

    half = module.F.OpResult(done=["a"], failed=[("b", "denied")])
    monkeypatch.setattr(module.F, "move_paths", lambda *_a: half)
    files.left.select_names(["a.txt"])
    files._move()
    assert win.heard == [("1 failed, moved 1", True)]


def test_every_file_action_without_a_selection_says_so(win, files):
    files.left._table.clearSelection()
    for act in (files._copy, files._move, files._delete, files._rename, files._extract,
                files._view, files._open_in_archive, files._duplicate,
                lambda: files._archive(".zip")):
        win.heard.clear()
        act()
        assert len(win.heard) == 1, act
        text, urgent = win.heard[0]
        assert urgent and text.startswith("Nothing selected"), act


def test_selecting_all_says_the_count(win, files):
    files._select_all()
    files._invert_selection()
    assert win.heard.words == ["2 selected", "0 selected"]


def test_a_command_says_whether_it_worked(win, files, monkeypatch):
    from abax.core import fmbuttons

    for code, said in ((0, ("Mine finished", False)), (3, ("Mine failed, exit 3", True))):
        monkeypatch.setattr(
            fmbuttons, "run_button",
            lambda *_a, code=code, **_k: fmbuttons.RunResult("mine", code, "out", ""))
        files._run_button(fmbuttons.Button("Mine", "mine"))
        assert win.heard[-1] == said


def test_the_inner_windows_have_named_text(win, files, monkeypatch):
    from abax.gui import _qtcompat

    opened = []
    monkeypatch.setattr(_qtcompat.QDialog, "exec", lambda self: opened.append(self) or 0)
    files.left.select_names(["a.txt"])
    files._view()
    files._show_results([])
    assert opened[0].findChild(QPlainTextEdit).accessibleName() == "Text of a.txt"
    assert opened[1].findChild(QListWidget).accessibleName() == "Find results"


# --- filter, find, formulas, goal seek -------------------------------------


def test_the_filter_fields_say_their_condition(win):
    _fill(win, ("a", "b"), (1, 2))
    dialog = _class("FilterDialog")(win)
    assert [w.accessibleName() for w in dialog._rows[1]] == [
        "Column, condition 2", "Test, condition 2", "Value, condition 2"]
    dialog._rows[0][0].setCurrentIndex(0)
    dialog._apply()
    assert win.heard == [("No column chosen, nothing filtered", True)]


def test_find_says_the_cell_first(win):
    _fill(win, ("cat",), ("dog",), ("cat",))
    dialog = _class("FindReplaceDialog")(win)
    dialog.find_next()
    dialog._find.setText("cat")
    dialog.find_next()
    dialog._repl.setText("cow")
    dialog.replace_current()
    dialog.replace_all()
    dialog.find_next()
    dialog._find.setText("(")
    dialog.find_next()
    assert win.heard[:5] == [
        ("Nothing to find, type a pattern", True),
        ("A1, match 1 of 2", False),
        ("Replaced A1. A3, match 1 of 1", False),
        ("Replaced in 1 cell", False),
        ("No matches", False)]
    assert win.heard[5][1] and win.heard.words[5].startswith("Invalid pattern: ")
    assert dialog._status.text() == win.heard.words[-1]


def test_the_find_button_starts_a_plain_search(win):
    """A click passes ``checked``, which must not end up in the message."""
    _fill(win, ("cat",))
    dialog = _class("FindReplaceDialog")(win)
    dialog._find.setText("cat")
    _button(dialog, "Find Next").click()
    assert win.heard.words == ["A1, match 1 of 1"]


def test_moving_through_the_functions_reads_the_guidance(win):
    dialog = _class("FormulaBrowser")(win)
    dialog._filter.setText("ROUND")
    assert win.heard == []                                     # typing is not talked over
    dialog._list.setCurrentRow(1)
    name = dialog._list.item(1).text()
    assert len(win.heard) == 1 and win.heard.words[0].startswith(f"{name}(")
    assert "<" not in win.heard.words[0]
    assert dialog._info.accessibleName() == win.heard.words[0]
    dialog._insert()
    assert win.heard.words[-1] == f"{name} inserted, type its arguments"


def test_a_function_search_without_a_match_says_so(win):
    dialog = _class("FormulaBrowser")(win)
    dialog._filter.setText("NOSUCHFUNCTION")
    dialog._insert()
    assert win.heard == [("No functions match", False), ("No function selected", True)]


def test_goal_seek_says_the_cell_to_change_first(win):
    _fill(win, ("=B1*3", 2))
    dialog = _class("GoalSeekDialog")(win)
    dialog._target.setText("A1")
    dialog._value.setText("30")
    dialog._changing.setText("B1")
    dialog.solve()
    assert win.heard == [("B1 is now 10, so A1 is 30", False)]


# --- activation log, hex viewer --------------------------------------------


def test_the_log_says_each_contact_and_interrupts_for_a_duplicate(win):
    dialog = _class("HamLogDialog")(win)
    for _ in range(2):
        dialog._call.setText("w1aw")
        dialog._log_qso()
    dialog._remove_last()
    dialog._remove_last()
    dialog._remove_last()
    assert win.heard == [
        ("Logged W1AW, score 1", False), ("Duplicate: W1AW on 20M SSB", True),
        ("Removed W1AW, score 1", False), ("Removed W1AW, score 0", False),
        ("Nothing logged yet", True)]


def test_the_log_headers_are_words(win):
    dialog = _class("HamLogDialog")(win)
    heads = [dialog._table.horizontalHeaderItem(c).text() for c in range(7)]
    assert heads == ["Number", "Call", "Band", "Mode", "Time", "Points", "Status"]
    dialog.add_qso("W1AW", "20M", "SSB")
    dialog._write_sheet()
    assert win.heard.words[-1] == "Log on sheet 'Log', score 1"


def test_the_hex_viewer_says_where_it_is(win, tmp_path):
    dialog = _class("HexDialog")(win, rows_per_page=2)
    dialog.load_bytes(bytes(100))
    dialog.next_page()
    dialog._goto.setText("zz")
    dialog._go_to_offset()
    dialog.load_path(str(tmp_path / "missing"))
    assert win.heard[:3] == [
        ("Offset 0x0 to 0x20 of 100 bytes", False),
        ("Offset 0x20 to 0x40 of 100 bytes", False),
        ("Not an offset: zz", True)]
    assert win.heard[3][1] and win.heard.words[3].startswith("Could not open file: ")
    assert dialog._dump.accessibleName() == "Hex dump"
    dialog.load_bytes(b"")
    assert win.heard.words[-1] == "Empty file, 0 bytes"


# --- the announcement level ------------------------------------------------


def test_the_announcement_level_is_obeyed(win):
    """Proves the dialogs ask the window's announcer, not one of their own."""
    win._settings.announce_level = "errors"
    dialog = _class("ClipboardDialog")(win)
    _button(dialog, "Clear").click()
    assert win.heard == []
    _button(dialog, "Paste").click()
    assert win.heard == [("No entry selected", True)]
