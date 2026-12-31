"""The second half of the dialogs: every control named, in words, not symbols.

The audit in ``test_gui_radio_accessibility.py`` proves that a name exists.
These tests pin the names themselves, and keep symbols that a screen reader
or a Braille display reads as noise out of the labels.
"""

from __future__ import annotations

import importlib
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QEvent,
    QGroupBox,
    QLabel,
    QPushButton,
    QTableWidget,
    QTabWidget,
)
from abax.settings import Settings  # noqa: E402
from tests.a11y_surfaces import BUILDERS  # noqa: E402

#: ``{module: (class, {attribute: name})}`` for every dialog of this half.
DIALOGS = {
    "macro_manager_dialog": ("MacroManagerDialog", {
        "_list": "Macros", "_desc": "Macro description"}),
    "matrix_dialog": ("MatrixDialog", {
        "_a": "Matrix A (range)", "_b": "Matrix B or vector b (range)"}),
    "ml_dialog": ("MLDialog", {"_param": "Parameter"}),
    "name_manager_dialog": ("NameManagerDialog", {"_list": "Defined names"}),
    "ode_dialog": ("ODEDialog", {
        "_expr": "Derivative dy/dt", "_y0": "Start value of y",
        "_t0": "Start t", "_t1": "End t", "_n": "Number of steps"}),
    "paste_special_dialog": ("PasteSpecialDialog", {}),
    "pivot_dialog": ("PivotDialog", {"_index": "Group / index col"}),
    "pivot_sidebar": ("PivotSidebar", {
        "_range": "Data range", "_source": "Fields",
        "_filter_combo": "Keep value", "_agg": "Summarize by",
        "_pct": "Percent of", "_preview": "Pivot preview",
        "_out": "Insert at cell"}),
    "pm_scenario_dialog": ("PmScenarioDialog", {
        "_scenario_list": "Scenarios", "_override_table": "Overrides",
        "_task_combo": "Task", "_field_combo": "Field",
        "_new_value_edit": "New value", "_delta_display": "Before and after"}),
    "preferences_dialog": ("PreferencesDialog", {}),
    "profile_dialog": ("ProfileDialog", {
        "_scope": "Scope", "_repeat": "Repeat", "_report": "Profile report",
        "_direction": "Graph direction"}),
    "recode_dialog": ("RecodeDialog", {"_opts": "Options"}),
    "rf_dialog": ("RFDialog", {"_mode": "RF toolkit calculation"}),
    "rf_reference_dialog": ("RfReferenceDialog", {
        "_filter": "Filter bands and tones"}),
    "satellite_dialog": ("SatelliteDialog", {"_lat": "Latitude"}),
    "signal_dialog": ("SignalDialog", {"_param": "Parameter"}),
    "solver_dialog": ("SolverDialog", {"_expr": "f(x) =", "_x0": "x0"}),
    "sort_dialog": ("SortDialog", {}),
    "sql_dialog": ("SqlDialog", {
        "_sql": "SQL query", "_table": "Query results"}),
    "stats_dialog": ("StatsDialog", {
        "_method": "Correlation method", "_results": "Analysis results"}),
    "theme_dialog": ("ThemeDialog", {}),
    "undo_history_dialog": ("UndoHistoryDialog", {"_list": "Undo history"}),
    "validation_dialog": ("ValidationDialog", {
        "_p1": "Values", "_p2": "Upper bound"}),
    "whatif_dialog": ("WhatIfDialog", {"_sc_list": "Scenario"}),
}

SYMBOLS = ("→", "↔", "->", "≥", "≤", "₀", "₁", "½", "¼", "λ", "Ω", "∫",
           "′", "×", "°", "²", "µ", "ε", "|", "#")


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


def _open(win, module, name):
    cls = getattr(importlib.import_module(f"abax.gui.dialogs.{module}"), name)
    return BUILDERS.get(name, lambda c, w: c(w))(cls, win)


def _name(widget, surface) -> str:
    """The explicit name, or the label beside the field."""
    if widget.accessibleName():
        return widget.accessibleName()
    for label in surface.findChildren(QLabel):
        if label.buddy() is widget:
            return label.text().replace("&", "").rstrip(":")
    return ""


def _texts(surface) -> list[str]:
    """Every fixed text a reader meets in ``surface``."""
    found = [w.text() for kind in (QLabel, QPushButton, QCheckBox)
             for w in surface.findChildren(kind)]
    found += [w.title() for w in surface.findChildren(QGroupBox)]
    found += [w.suffix() for w in surface.findChildren(QDoubleSpinBox)]
    for combo in surface.findChildren(QComboBox):
        found += [combo.itemText(i) for i in range(combo.count())]
    for tabs in surface.findChildren(QTabWidget):
        found += [tabs.tabText(i) for i in range(tabs.count())]
    for table in surface.findChildren(QTableWidget):
        heads = [table.horizontalHeaderItem(i) for i in range(table.columnCount())]
        found += [h.text() for h in heads if h is not None]
    return found


@pytest.mark.parametrize("module", [m for m in DIALOGS if DIALOGS[m][1]])
def test_names_are_the_agreed_words(win, module):
    cls, names = DIALOGS[module]
    dialog = _open(win, module, cls)
    assert {a: _name(getattr(dialog, a), dialog) for a in names} == names


@pytest.mark.parametrize("module", DIALOGS)
def test_no_symbols_stand_for_words(win, module):
    dialog = _open(win, module, DIALOGS[module][0])
    bad = [t for t in _texts(dialog) if any(s in t for s in SYMBOLS)]
    assert bad == []


def test_the_rf_toolkit_uses_words_in_every_mode(win):
    from abax.gui.dialogs.rf_dialog import RFDialog

    dialog = RFDialog(win)
    for i in range(dialog._mode.count()):
        dialog._mode.setCurrentIndex(i)
        dialog._compute()
        words = [*_texts(dialog), dialog._results.toPlainText()]
        assert [t for t in words if any(s in t for s in SYMBOLS)] == []


def test_every_sort_level_has_its_own_names(win):
    dialog = _open(win, "sort_dialog", "SortDialog")
    assert [c.accessibleName() for c in dialog._cols] == [
        "First sort column", "Second sort column", "Third sort column"]
    assert [d.accessibleName() for d in dialog._dirs] == [
        "First sort direction", "Second sort direction", "Third sort direction"]


def test_the_pivot_areas_and_add_buttons_are_named(win):
    dock = _open(win, "pivot_sidebar", "PivotSidebar")
    assert {k: a.accessibleName() for k, a in dock._areas.items()} == {
        "filters": "Filters area", "columns": "Columns area",
        "rows": "Rows area", "values": "Values area"}
    names = [b.accessibleName() for b in dock.findChildren(QPushButton)]
    for kind in ("rows", "columns", "values", "filters"):
        assert f"Add field to {kind}" in names


def test_the_options_field_carries_its_hint(win):
    dialog = _open(win, "recode_dialog", "RecodeDialog")
    dialog._op.setCurrentIndex(dialog._op.findData("to_case"))
    assert dialog._opts.accessibleDescription() == "upper, lower or title"


def test_the_dependency_picture_says_where_the_words_are(win):
    dialog = _open(win, "profile_dialog", "ProfileDialog")
    if dialog._graph is None:
        pytest.skip("no Qt SVG module")
    assert dialog._graph.accessibleName() == "Dependency graph"
    words = dialog._graph.accessibleDescription()
    assert words.startswith("Visual only.")
    assert "Formula dependency trace" in words


def test_the_undo_list_uses_words_for_undo_and_redo(win):
    doc = win._doc
    for text in ("1", "2"):
        doc.checkpoint(f"type {text}")
        doc.workbook.sheet.set_cell(0, 0, text)
    win.undo_edit()
    dialog = _open(win, "undo_history_dialog", "UndoHistoryDialog")
    dialog.refresh()
    rows = [dialog._list.item(i).text() for i in range(dialog._list.count())]
    assert rows == ["Undo: type 1", "Current state", "Redo: type 2"]


def test_the_scenario_comparison_reads_in_words(win):
    dialog = _open(win, "pm_scenario_dialog", "PmScenarioDialog")
    dialog.setDelta({"projects": [{
        "name": "Apollo", "old_finish": "2026-08-01", "new_finish": "2026-08-06",
        "finish_delta_days": 5, "old_cost": 100.0, "new_cost": 300.0,
        "cost_delta": 200.0}]})
    assert dialog._delta_display.toPlainText().split("\n") == [
        "Apollo",
        "Finish: 2026-08-01 to 2026-08-06, +5 days",
        "Cost: 100.00 to 300.00, +200.00"]


def test_the_graph_panel_button_uses_words(win):
    from abax.gui.dialogs._graphpanel import GraphPanel

    panel = GraphPanel(win, win, "Gain chart", "Gain table", ["Hz", "dB"])
    assert panel.to_sheet.text() == "&Data to new sheet"
