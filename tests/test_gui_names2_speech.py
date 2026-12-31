"""The second half of the dialogs says how each action went.

An outcome waits its turn, a failure interrupts. ``listen(win)`` records what
a screen reader would be asked to say, as ``(text, urgent)``.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import QApplication, QEvent  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen  # noqa: E402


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


def _fill(win, rows):
    sheet = win._doc.workbook.sheet
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            sheet.set_cell(r, c, str(text))
    win.refresh_table()
    return sheet


def _pick(combo, start: str) -> None:
    for i in range(combo.count()):
        if combo.itemText(i).startswith(start):
            combo.setCurrentIndex(i)
            return
    raise AssertionError(f"no choice starts with {start!r}")


# --- tools that write their result and close -------------------------------


@pytest.mark.parametrize("op, said", [
    ("Transpose", "Transpose done at E1"),
    ("QR, Q", "QR, Q factor done at E1"),
    ("QR, R", "QR, R factor done at E1"),
    ("Determinant", "Determinant: -2"),
])
def test_matrix(win, op, said):
    from abax.gui.dialogs.matrix_dialog import MatrixDialog

    _fill(win, [(1, 2), (3, 4)])
    dialog = MatrixDialog(win)
    dialog._a.setText("A1:B2")
    dialog._out.setText("E1")
    _pick(dialog._op, op)
    heard = listen(win)
    dialog._apply()
    assert heard == [(said, False)]


@pytest.mark.parametrize("op, start", [
    ("PCA", "PCA explained variance: "),
    ("K-means", "2 clusters by k-means, inertia "),
    ("GMM", "2 clusters by GMM, BIC "),
    ("Suggest", "Suggested cluster count: 2"),
    ("Linear", "Linear regression, R squared "),
    ("Standardize", "Standardized 6 rows"),
])
def test_ml(win, op, start):
    from abax.gui.dialogs.ml_dialog import MLDialog

    _fill(win, [(1, 1), (1.1, 1), (1, 1.2), (9, 9), (9.1, 9), (9, 9.3)])
    dialog = MLDialog(win)
    dialog._in.setText("A1:B6")
    dialog._out.setText("E1")
    dialog._param.setText("2")
    _pick(dialog._op, op)
    heard = listen(win)
    dialog._apply()
    assert len(heard) == 1 and not heard[0][1]
    assert heard.words[0].startswith(start)


@pytest.mark.parametrize("op, said", [
    ("Normalize, minmax", "Normalize, minmax: 4 rows at E1"),
    ("Normalize, zscore", "Normalize, zscore: 4 rows at E1"),
    ("RMS", "RMS: 2"),
])
def test_signal(win, op, said):
    from abax.gui.dialogs.signal_dialog import SignalDialog

    _fill(win, [(2,), (-2,), (2,), (-2,)])
    dialog = SignalDialog(win)
    dialog._in.setText("A1:A4")
    dialog._out.setText("E1")
    _pick(dialog._op, op)
    heard = listen(win)
    dialog._apply()
    assert heard == [(said, False)]


def test_solver_says_the_result(win):
    from abax.gui.dialogs.solver_dialog import SolverDialog

    dialog = SolverDialog(win)
    dialog._expr.setText("x^2 - 4")
    dialog._b.setText("4")
    heard = listen(win)
    dialog._apply()
    assert heard == [("Root: 2", False)]


def test_solver_says_when_the_cell_was_not_written(win):
    from abax.gui.dialogs.solver_dialog import SolverDialog

    dialog = SolverDialog(win)
    dialog._expr.setText("x^2 - 4")
    dialog._b.setText("4")
    dialog._out.setText("nowhere")
    heard = listen(win)
    dialog._apply()
    assert heard == [("Error: not written to nowhere. Root: 2", True)]


def test_pivot_dialog(win):
    from abax.gui.dialogs.pivot_dialog import PivotDialog

    _fill(win, [("Team", "Cost"), ("a", 1), ("b", 2), ("a", 3)])
    dialog = PivotDialog(win)
    dialog._range.setText("A1:B4")
    dialog._reload_columns()
    dialog._value.setCurrentIndex(1)
    dialog._out.setText("E1")
    heard = listen(win)
    dialog._apply()
    assert heard == [("2 rows written at E1, Group by", False)]


def test_recode(win):
    from abax.gui.dialogs.recode_dialog import RecodeDialog

    _fill(win, [("ab",), ("CD",)])
    dialog = RecodeDialog(win)
    dialog._range.setText("A1:A2")
    dialog._op.setCurrentIndex(dialog._op.findData("to_case"))
    dialog._opts.setText("upper")
    heard = listen(win)
    dialog._apply()
    assert len(heard) == 1 and not heard[0][1]
    assert heard.words[0].startswith("1 cell recoded, ")


def test_sort_with_no_column_says_nothing_was_sorted(win):
    from abax.gui.dialogs.sort_dialog import SortDialog

    dialog = SortDialog(win)
    for combo in dialog._cols:
        combo.setCurrentIndex(0)
    heard = listen(win)
    dialog._apply()
    assert heard == [("Nothing sorted, no column chosen", False)]


# --- tools that stay open --------------------------------------------------


def test_rf_toolkit_says_the_results(win):
    from abax.gui.dialogs.rf_dialog import RFDialog

    dialog = RFDialog(win)
    heard = listen(win)
    dialog._compute()
    assert len(heard) == 1 and not heard[0][1]
    assert heard.words[0].startswith("Free-space path loss: ")
    assert "Link margin: " in heard.words[0]


def test_rf_reference(win):
    from abax.gui.dialogs.rf_reference_dialog import RfReferenceDialog

    dialog = RfReferenceDialog(win)
    win._table.setCurrentCell(0, 0)
    heard = listen(win)
    dialog._send_value("146")
    dialog._band_table.setCurrentItem(None)
    dialog._active_table = dialog._band_table
    dialog._send_selected()
    dialog._bands_to_sheet()
    assert [h for h in heard if not h[0].startswith("A1")] == [
        ("146 sent to A1", False),
        ("Error: no value selected", True),
        ("Sheet added: Bands", False)]


def test_satellite(win, monkeypatch):
    from datetime import datetime, timezone

    from abax.gui.dialogs import satellite_dialog as mod

    when = datetime(2026, 7, 1, tzinfo=timezone.utc)
    one = dict(satellite="ISS", rise=when, rise_azimuth=10.0, culmination=when,
               max_elevation=50.0, max_azimuth=90.0, set=when,
               set_azimuth=170.0, duration_s=600.0)
    monkeypatch.setattr(mod.satellite, "predict_passes", lambda *a, **k: [one])
    dialog = mod.SatelliteDialog(win)
    heard = listen(win)
    dialog.predict()
    assert dialog._status.text() == "1 pass predicted"
    assert dialog._table.item(0, 2).text() == "10.0 degrees"
    dialog._passes_to_sheet()
    assert heard == [("1 pass predicted", False), ("Sheet added: Passes", False)]


def test_sql(win):
    from abax.gui.dialogs.sql_dialog import SqlDialog

    _fill(win, [("n",), (1,), (2,)])
    dialog = SqlDialog(win)
    heard = listen(win)
    dialog.run_query()
    dialog._sql.setPlainText(f"SELECT n FROM {win._doc.workbook.sheet.name}")
    dialog.run_query()
    assert dialog._status.text() == "2 rows"
    dialog._results_to_sheet()
    assert heard == [("Error: query is empty", True), ("2 rows", False),
                     ("Sheet added: Query", False)]


def test_stats(win):
    from abax.gui.dialogs.stats_dialog import StatsDialog

    _fill(win, [(1,), (2,), (3,)])
    dialog = StatsDialog(win)
    dialog._in.setText("A1:A3")
    dialog._out.setText("E1")
    heard = listen(win)
    dialog._apply()
    assert len(heard) == 1 and not heard[0][1]
    assert "---" not in dialog._results.toPlainText()


def test_profile(win):
    from abax.gui.dialogs.profile_dialog import ProfileDialog

    _fill(win, [(1,), ("=A1+1",)])
    dialog = ProfileDialog(win)
    heard = listen(win)
    dialog._run()
    dialog._draw_graph()
    assert heard == [("1 cell timed, slowest Sheet1!A2", False),
                     ("Graph drawn for A1", False)]


def test_a_refused_validation_rule_says_why(win):
    from abax.gui.dialogs.validation_dialog import ValidationDialog

    dialog = ValidationDialog(win)
    dialog._kind.setCurrentIndex(dialog._kind.findData("textlen"))
    dialog._p1.setText("5")
    heard = listen(win)
    dialog._apply()
    assert len(heard) == 1
    assert heard.words[0].startswith("Error: rule not applied, ")
    assert heard[0][1]


# --- lists and scenarios ---------------------------------------------------


class _Registry:
    def __init__(self, **macros):
        self.macros = macros


def test_macro_manager(win):
    from abax.gui.dialogs.macro_manager_dialog import MacroManagerDialog

    def boom(name):
        raise RuntimeError("kaboom")

    win._macro_registry = _Registry(tidy=lambda: None)
    entry = SimpleNamespace(name="greet", desc="", action=lambda w: None)
    win.user_config = SimpleNamespace(macro_menu=[entry])
    heard = listen(win)
    dialog = MacroManagerDialog(win)
    assert heard == []                          # opening it is not news
    assert dialog._status.text() == "2 macros"
    assert dialog._list.item(0).text() == "tidy, macro"
    win._run_macro = lambda name: None
    dialog.run_selected()
    assert dialog._status.text() == "Macro started: tidy"
    assert heard == []                          # the window itself says that
    dialog._list.setCurrentRow(1)
    dialog.run_selected()
    dialog._list.setCurrentRow(0)
    win._run_macro = boom
    dialog.run_selected()
    dialog._list.setCurrentRow(-1)
    dialog.run_selected()
    assert heard == [("Macro run: greet", False),
                     ("Error: macro tidy failed: kaboom", True),
                     ("Error: no macro selected", True)]


def test_name_manager(win):
    from abax.gui.dialogs.name_manager_dialog import NameManagerDialog

    win._doc.workbook.names.define("rate", "B2")
    dialog = NameManagerDialog(win)
    heard = listen(win)
    dialog._delete()
    dialog._list.setCurrentRow(0)
    dialog._delete()
    assert heard == [("Error: no name selected", True),
                     ("Name deleted: rate", False)]


def test_pivot_sidebar(win):
    from abax.gui.dialogs.pivot_sidebar import PivotSidebar

    _fill(win, [("Team", "Cost"), ("a", 1), ("b", 2), ("a", 3)])
    heard = listen(win)
    dock = PivotSidebar(win)
    assert heard == []                          # opening it is not news
    dock.add_to("rows", "Team")
    dock.add_to("values", "Cost")
    assert heard[-1] == ("2 rows by 2 columns", False)
    dock._out.setText("E1")
    dock.do_insert()
    assert heard[-1] == ("2 rows inserted at E1", False)
    dock._range.setText("nowhere")
    dock.load_fields()
    text, urgent = heard[-1]
    assert urgent and text.startswith("Error: data range not read, ")
    assert dock._status.text() == text          # and nothing wrote over it


def test_whatif(win):
    from abax.gui.dialogs.whatif_dialog import WhatIfDialog

    dialog = WhatIfDialog(win)
    heard = listen(win)
    dialog._on_apply_scenario()
    dialog.undo_scenario()
    dialog._sc_changes.setPlainText("A1=5")
    dialog._on_add_scenario()
    dialog._on_apply_scenario()
    assert dialog._readout.text() == "Scenario applied: Scenario 1"
    dialog.undo_scenario()
    dialog.run_two_var("A1", [1, 2], "B1", [1, 2, 3], "C1", "E1")
    assert heard == [("Error: no scenario chosen", True),
                     ("Nothing to undo", False),
                     ("Scenario saved: Scenario 1, 1 cell", False),
                     ("Scenario applied: Scenario 1", False),
                     ("Scenario undone", False),
                     ("3 by 2 table written at E1", False)]


def test_pm_scenario(win):
    from abax.core.pm.taskmodel import Task
    from abax.gui.dialogs.pm_scenario_dialog import PmScenarioDialog

    dialog = PmScenarioDialog(win, [Task(row=1, id="T1", title="Docs")])
    heard = listen(win)
    dialog._field_combo.setCurrentText("cost")
    dialog._new_value_edit.setText("50")
    dialog._on_add_override()
    dialog._on_remove_override()
    dialog._override_table.setCurrentCell(0, 0)
    dialog._on_remove_override()
    dialog._on_add_scenario()
    dialog._on_remove_scenario()
    assert heard == [("Override added: T1 cost 50", False),
                     ("Error: no override selected", True),
                     ("Override removed: T1 cost", False),
                     ("Scenario added: Scenario 2", False),
                     ("Scenario removed: Scenario 2", False)]


def test_the_graph_panel_says_which_sheet_it_added(win):
    from abax.gui.dialogs._graphpanel import rows_to_new_sheet

    heard = listen(win)
    name = rows_to_new_sheet(win, "Gain chart", ["Hz"], [(1.0,)])
    assert heard == [(f"Sheet added: {name}", False)]


def test_no_message_is_spoken_when_announcements_are_off(win):
    from abax.gui.dialogs.sql_dialog import SqlDialog

    win._settings.announce_level = "none"
    dialog = SqlDialog(win)
    heard = listen(win)
    dialog.run_query()
    assert heard == []
    assert dialog._status.text() == "Error: query is empty"
