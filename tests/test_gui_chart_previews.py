"""The business chart preview and the graph canvas, in words."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QEvent,
    QFileDialog,
    QPushButton,
    Qt,
    QTableWidgetSelectionRange,
    QWidget,
)
from abax.gui.dialogs import business_chart_dialog as business  # noqa: E402
from abax.gui.dialogs.chart_data_dialog import ChartDataDialog  # noqa: E402
from abax.gui.dialogs.graph_dialog import GraphDialog  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

SYMBOLS = set("—–→≥≤²±×·…>")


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
    """Put ``rows`` at A1 and select them."""
    sheet = win._doc.workbook.sheet
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            sheet.set_cell(r, c, str(v))
    win.refresh_table()
    win._table.setCurrentCell(0, 0)
    win._table.clearSelection()
    win._table.setRangeSelected(
        QTableWidgetSelectionRange(0, 0, len(rows) - 1, len(rows[0]) - 1), True)


def _click(dialog, text):
    next(b for b in dialog.findChildren(QPushButton)
         if b.text().replace("&", "") == text).click()


def _chart_data(dialog):
    _click(dialog, "Chart data")
    [data] = dialog.findChildren(ChartDataDialog)
    return data


# --- business chart -------------------------------------------------------------

ROWS = [["A", 10], ["B", -3], ["C", "none"], ["D", 7]]


@pytest.mark.skipif(business.QSvgWidget is None, reason="this Qt build has no SVG preview")
def test_the_business_preview_is_named_and_described(win, monkeypatch):
    _fill(win, ROWS)
    dialog = business.BusinessChartDialog(win)
    preview = dialog._preview
    assert preview.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert preview.accessibleName() == "Waterfall of selection"
    assert preview.accessibleDescription() == "Waterfall, 3 steps, ends at 14"
    plain = preview.grab().toImage()
    monkeypatch.setattr(type(preview), "hasFocus", lambda self: True)
    assert preview.grab().toImage() != plain


def test_a_change_of_business_chart_is_spoken(win):
    _fill(win, ROWS)
    heard = listen(win)
    dialog = business.BusinessChartDialog(win)
    assert heard == []                                    # opening is silent
    dialog._kind.setCurrentText("Treemap")
    assert heard == [("3 items, highest A 10, lowest B -3", False)]
    _click(dialog, "Refresh")
    assert len(heard) == 2


def test_the_business_chart_data_counts_what_is_not_drawn(win):
    _fill(win, ROWS)
    dialog = business.BusinessChartDialog(win)
    assert dialog._status.text().endswith("1 cell without a number left out.")
    words = _chart_data(dialog)._words
    assert words.table.rows[0] == ("A", 10.0, 10.0)
    assert "1 cell without a number left out." in words.long
    dialog._kind.setCurrentText("Treemap")
    assert "1 item is not drawn: zero or below." in dialog._words.long
    dialog._kind.setCurrentText("Sparkline")
    assert dialog._words.table.rows[-1] == ("D", 7.0)


def test_a_business_chart_with_no_numbers_says_so(win, monkeypatch):
    _fill(win, [["a"], ["b"]])
    dialog = business.BusinessChartDialog(win)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: pytest.fail("asked for a file")))
    heard = listen(win)
    for button in ("Refresh", "Save SVG", "Chart data"):
        _click(dialog, button)
        assert heard[-1][0].startswith("Error: ") and heard[-1][1] is True
    assert not dialog.findChildren(ChartDataDialog)


def test_saving_a_business_chart_is_spoken(win, tmp_path, monkeypatch):
    _fill(win, ROWS)
    dialog = business.BusinessChartDialog(win)
    paths = iter([tmp_path / "b.svg", tmp_path / "no" / "b.svg"])
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(next(paths)), "")))
    heard = listen(win)
    _click(dialog, "Save SVG")
    assert heard[-1] == ("Saved b.svg", False)
    assert (tmp_path / "b.svg").read_text(encoding="utf-8").startswith("<svg")
    _click(dialog, "Save SVG")
    assert heard[-1][0].startswith("Error: not saved.") and heard[-1][1] is True


# --- graph ----------------------------------------------------------------------


@pytest.fixture()
def graph(win):
    return GraphDialog(win)


def test_the_graph_canvas_is_named_and_described(win, monkeypatch):
    heard = listen(win)
    graph = GraphDialog(win)
    assert heard == []                                    # opening is silent
    canvas = graph._canvas
    assert canvas.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert canvas.accessibleName() == "Graph of sin(x)"
    assert "low -1, high 1" in canvas.accessibleDescription()
    plain = canvas.grab().toImage()
    monkeypatch.setattr(type(canvas), "hasFocus", lambda self: True)
    assert canvas.grab().toImage() != plain


def test_undefined_points_are_counted(win, graph):
    graph._expr.setText("1/x")
    graph._xmin.setText("0")
    graph._xmax.setText("239")
    heard = listen(win)
    _click(graph, "Plot")
    assert heard[-1] == (graph._canvas.words.summary, False)
    assert "1 value is missing." in graph._canvas.words.long
    assert len(graph._canvas.words.table.rows) == 240


def test_a_bad_function_is_an_error_and_keeps_the_picture(win, graph):
    before = graph._canvas.words
    graph._expr.setText("nonsense(")
    heard = listen(win)
    _click(graph, "Plot")
    assert heard[-1][0].startswith("Error: ") and heard[-1][1] is True
    assert graph._canvas.words is before


def test_the_graph_opens_its_chart_data(graph):
    data = _chart_data(graph)
    assert data.windowTitle() == "Graph of sin(x), chart data"
    assert data._words is graph._canvas.words


NUMBERS = [[i, 2 * i + (i % 3), i % 5] for i in range(1, 25)]
PLOTS = {
    "Plot selection": "Rising",
    "Spectrum (FFT)": "Strongest at 0 cycles",
    "Spectrogram": "heatmap",
    "Scatter": "Rising scatter",
    "PCA scatter": "PCA, ",
    "Cluster scatter": "3 clusters, 24 points",
    "Histogram": "Histogram, median 12.5",
    "Regression": "Slope ",
}


@pytest.mark.parametrize("button, words", PLOTS.items())
def test_every_plot_says_its_result_in_words(win, graph, button, words):
    _fill(win, NUMBERS)
    heard = listen(win)
    _click(graph, button)
    assert len(heard) == 1 and heard[0][1] is False
    canvas = graph._canvas
    assert words in heard[0][0]
    assert canvas.accessibleDescription() == canvas.words.summary == heard[0][0]
    assert graph._status.text() == heard[0][0]
    assert not SYMBOLS & set(heard[0][0] + canvas.words.long + canvas.accessibleName())
    assert canvas.words.table.rows
    assert not canvas.grab().isNull()                     # and it still paints


def test_roc_leads_with_the_area(win, graph):
    _fill(win, [[0, 0.1], [0, 0.4], [1, 0.35], [1, 0.8]])
    heard = listen(win)
    _click(graph, "ROC curve")
    assert heard.words == ["Area under the curve 0.750"]
    assert graph._canvas.words.table.headers == ("False positive rate", "True positive rate")


def test_every_plot_refuses_an_empty_selection_out_loud(win, graph):
    _fill(win, [["a"]])
    heard = listen(win)
    for button in [*PLOTS, "ROC curve", "Box", "Violin", "Q-Q", "ECDF",
                   "Heatmap"]:
        _click(graph, button)
        assert heard[-1][0].startswith("Error: ") and heard[-1][1] is True, button
        assert not SYMBOLS & set(heard[-1][0])


def test_clusters_differ_by_shape_and_name_not_only_by_color(win, graph):
    _fill(win, [[0, 0], [0, 1], [50, 50], [50, 51], [99, 0], [99, 1]])
    _click(graph, "Cluster scatter")
    points = graph._canvas.scatter
    assert len({p.shape for p in points}) == 3
    assert {label for _x, _y, label in graph._canvas.scatter_labels} == {
        "Cluster 1", "Cluster 2", "Cluster 3"}
    assert {row[0] for row in graph._canvas.words.table.rows} == {
        "Cluster 1", "Cluster 2", "Cluster 3"}
    assert "Cluster 1 has 2 points." in graph._canvas.words.long


def test_a_third_column_shows_as_size_and_is_in_the_table(win, graph):
    _fill(win, [[1, 1, 10], [2, 2, 20], [3, 3, 30]])
    _click(graph, "Scatter")
    radii = [p.radius for p in graph._canvas.scatter]
    assert radii == sorted(radii) and radii[0] < radii[-1]
    table = graph._canvas.words.table
    assert table.headers[-1] == "Column C"
    assert [row[-1] for row in table.rows] == [10, 20, 30]


def test_cells_read_as_zero_are_told(win, graph):
    _fill(win, [[1, 2], ["x", 3], [4, 5]])
    _click(graph, "Scatter")
    assert "1 cell without a number is read as 0." in graph._canvas.words.long


def test_saving_a_distribution_chart_is_spoken(win, graph, tmp_path, monkeypatch):
    _fill(win, NUMBERS)
    paths = iter([tmp_path / "box.svg", tmp_path / "no" / "box.svg"])
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(next(paths)), "")))
    heard = listen(win)
    _click(graph, "Box")
    assert heard[-1] == ("Saved box.svg, 3 series", False)
    _click(graph, "Box")
    assert heard[-1][0].startswith("Error: not saved.") and heard[-1][1] is True


def test_enter_in_a_field_runs_that_field_once(win, graph):
    _fill(win, NUMBERS)
    graph.show()
    heard = listen(win)
    graph._xmin.setFocus()
    press(graph._xmin, Qt.Key.Key_Return)
    assert heard.words == [graph._canvas.words.summary]
    assert graph._canvas.accessibleName() == "Graph of sin(x)"
    graph._k.setFocus()
    press(graph._k, Qt.Key.Key_Return)
    assert len(heard) == 2 and heard.words[-1].startswith("3 clusters")
    graph.hide()


def test_enter_on_a_picture_opens_its_data(win, graph):
    _fill(win, ROWS)
    for dialog in (graph, business.BusinessChartDialog(win)):
        picture = getattr(dialog, "_canvas", None) or dialog._preview
        if picture is None:                               # no SVG preview here
            continue
        picture.setFocus()
        press(dialog, Qt.Key.Key_Return)
        assert len(dialog.findChildren(ChartDataDialog)) == 1


def test_no_tooltip_is_read_out_with_symbols(graph):
    for widget in graph.findChildren(QWidget):
        assert not SYMBOLS & set(widget.toolTip()), widget.toolTip()
