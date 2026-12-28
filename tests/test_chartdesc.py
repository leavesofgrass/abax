"""Chart descriptions in words: summary, long description and data table."""

from __future__ import annotations

import csv
import dataclasses
import io
import json
import math

import pytest

from abax.core.chartobj import CHART_KINDS, ChartObject, chart_data
from abax.core.errors import CellError
from abax.core.science.chartdesc import (
    Axis,
    ChartDesc,
    Series,
    describe,
    from_chart_data,
    from_rows,
    from_series,
    outliers,
    trend,
)
from abax.core.workbook import Workbook


def _line(values, **kw):
    return from_series([("Sales", values)], kind="line", **kw)


# --- trend: least-squares slope ---------------------------------------------

def test_trend_is_the_least_squares_slope():
    # By hand: Sxy 8, Sxx 5, Syy 17, so slope 8 / 5 and r squared 64 / 85.
    # The endpoints alone would give 4 / 3.
    t = trend([1, 2, 3, 4], [2, 1, 5, 6])
    assert t.word == "rising"
    assert t.slope == pytest.approx(1.6)
    assert t.fit == pytest.approx(12.8 / 17.0)


def test_trend_words():
    assert trend([1, 2, 3], [9, 5, 1]).word == "falling"
    assert trend([1, 2, 3], [4, 4, 4]).word == "flat"
    # A symmetric V has slope zero, but calling it flat would mislead.
    assert trend([1, 2, 3, 4, 5], [9, 4, 1, 4, 9]).word == "no clear trend"


def test_trend_needs_two_points_and_two_x_positions():
    assert trend([], []) is None
    assert trend([1], [5]) is None
    assert trend([3, 3, 3], [1, 2, 3]) is None


def test_trend_treats_float_noise_as_flat():
    assert trend([1, 2, 3], [0.3, 0.1 + 0.2, 0.3]).word == "flat"


def test_trend_uses_real_x_spacing():
    d = describe(from_series([("s", [(0, 0), (10, 5), (20, 10)])], kind="line"))
    assert "about 0.5 for each 1 of x" in d.long


# --- outliers: 1.5 IQR ------------------------------------------------------

def test_outliers_outside_the_fences():
    # Quartiles 2.25 and 4.75 give fences at -1.5 and 8.5.
    assert outliers([1, 2, 3, 4, 5, 100]) == [5]
    assert outliers([1, 2, 3, 4, 5, 8.5]) == []


def test_outliers_edge_cases():
    assert outliers([]) == []
    assert outliers([7]) == []
    assert outliers([5, 5, 5, 5]) == []
    assert outliers([0.3, 0.3, 0.3, 0.3, 0.1 + 0.2]) == []
    assert outliers([5, 5, 5, 5, 9]) == [4]


# --- summaries --------------------------------------------------------------

@pytest.mark.parametrize("chart, expected", [
    (_line([1, 3, 5, 9]), "Rising line, low 1, high 9, 4 points"),
    (_line([9, 5, 3, 1]), "Falling line, low 1, high 9, 4 points"),
    (_line([5, 5, 5]), "Flat line, all 5, 3 points"),
    (_line([9, 4, 1, 4, 9]), "No clear trend, line, low 1, high 9"),
    (_line([]), "No data, line chart"),
    (_line([None, "x"]), "No data, line chart"),
    (_line([7]), "One point, 7, line chart"),
    (from_series([("a", [1, 2]), ("b", [2, 1]), ("c", [3, 5])], kind="line"),
     "3 lines, 2 rising, 1 falling"),
    (from_rows([["East", 90], ["West", 10], ["North", 40]], kind="bar"),
     "3 bars, highest East 90, lowest West 10"),
    (from_rows([["East", 5], ["West", 5]], kind="bar"), "2 bars, all 5"),
    (from_rows([["East", 5]], kind="bar"), "1 bar, East 5"),
    (from_series([("v", [1, 2, 3, 4, 5])], kind="histogram"),
     "Histogram, median 3, low 1, high 5"),
    (from_series([("v", [4, 4])], kind="box"), "Box plot, all 4, 2 values"),
    (from_series([("v", [4])], kind="qq"), "One value, 4, normal Q-Q plot"),
    (from_series([("a", [1, 2, 3]), ("b", [7, 8, 9])], kind="box"),
     "Box plot, 2 series, highest median b 8"),
    (from_chart_data({"kind": "heatmap", "title": "", "labels": None,
                      "matrix": [[0.0, 1.0, 2.0], [3.0, 4.0, 5.0]]}),
     "2 by 3 heatmap, low 0, high 5"),
    (from_chart_data({"kind": "waterfall", "title": "", "categories": ["a", "b"],
                      "values": [10.0, -4.0]}),
     "Waterfall, 2 steps, ends at 6"),
])
def test_summary_text(chart, expected):
    assert describe(chart).summary == expected


def test_summary_mentions_outliers_when_they_fit():
    assert "1 outlier" in describe(_line([1, 1, 2, 1, 2, 1, 60])).summary


def test_summary_stays_in_forty_cells_with_long_names_and_big_numbers():
    long_name = "Northwestern administrative region number seven"
    charts = [
        from_rows([[long_name, 123456789], [long_name + " b", -987654321.5]], kind=k)
        for k in ("bar", "line", "waterfall", "treemap", "histogram", "scatter")
    ]
    charts.append(from_series([(long_name, [1, 2]), (long_name, [3, 4])], kind="box"))
    charts.append(from_series([(str(i), [1, 2 * (i % 3), 3]) for i in range(12)],
                              kind="line"))
    charts.append(_line([1.23456e-9, 2.34567e-9, 8.7654e-9]))
    for chart in charts:
        s = describe(chart).summary
        assert len(s) <= 40, s


def test_units_are_spoken_when_they_fit():
    d = describe(_line([1, 2, 3], y_axis=Axis("Level", "volts")))
    assert d.summary == "Rising line, low 1, high 3 volts"
    assert "Y axis: Level, in volts." in d.long


def test_text_uses_words_not_symbols():
    d = describe(from_series(
        [("Up", [1, None, "x", 1000000.0, 2.5e19]), ("Down", [5, 4, 3, 2, 1e-9])],
        kind="line", title="Demo", x_axis=Axis("Month"), y_axis=Axis("Cost", "dollars")))
    for ch in d.summary + d.long:
        assert ch.isalnum() or ch in " .,:-'\n", repr(ch)


# --- long description -------------------------------------------------------

def test_long_description_lines():
    d = describe(from_series(
        [("Sales", [("Jan", 1), ("Feb", 3), ("Mar", 5), ("Apr", 7)])],
        kind="line", title="Year one", x_axis=Axis("Month")))
    assert d.long.split("\n") == [
        "Year one.",
        "Line chart, 1 series, 4 points.",
        "X axis: Month.",
        "Sales: rising, about 2 per step.",
        "The trend line fits 100 percent of the variation.",
        "Low 1 at Jan, high 7 at Apr.",
        "Starts at 1, ends at 7.",
    ]


def test_long_description_names_outliers_by_place():
    d = describe(from_rows([["a", 1], ["b", 2], ["c", 1], ["d", 2], ["e", 50]],
                           kind="line"))
    assert "1 outlier: 50 at e." in d.long


def test_long_outlier_list_is_capped():
    values = [1] * 40 + [100 + i for i in range(9)]
    d = describe(_line(values))
    assert "9 outliers:" in d.long
    assert "and 4 more." in d.long


def test_many_series_are_capped_in_words_but_not_in_the_table():
    chart = from_series([(f"s{i}", [i, i + 1]) for i in range(30)], kind="line")
    d = describe(chart)
    assert "18 more series are in the table." in d.long
    assert len(d.table.headers) == 31


# --- missing, text and unusable values --------------------------------------

def test_missing_and_text_values_are_counted_and_kept_in_the_table():
    err = CellError(CellError.DIV0)
    d = describe(_line([1, None, "", math.nan, "n/a", True, err, math.inf, 9]))
    assert "3 values are missing." in d.long
    assert "4 values are not finite numbers." in d.long
    assert "Low 1 at position 1, high 9 at position 9." in d.long
    assert [r[1] for r in d.table.rows] == [
        1.0, None, None, None, "n/a", "True", "#DIV/0!", "inf", 9.0]


def test_numbers_written_as_text_count_as_numbers():
    # Same rule as the chart itself (chartobj._num).
    assert describe(_line(["1,000", " 2000 "])).summary.startswith("Rising line")


def test_positions_keep_gaps_in_the_slope():
    d = describe(_line([0, None, None, 3]))
    assert "about 1 per step" in d.long


def test_points_without_a_usable_x_are_left_out():
    d = describe(from_series([("s", [(1, 1), (None, 500), (3, 3)])], kind="scatter"))
    assert "high 3" in d.summary
    assert "1 point has no x value." in d.long


def test_no_series_at_all():
    d = describe(ChartDesc("line"))
    assert d.summary == "No data, line chart"
    assert d.table.rows == ()


def test_all_missing_says_so():
    d = describe(_line([None, None]))
    assert "No data to plot." in d.long
    assert "2 values are missing." in d.long


def test_extreme_magnitudes_do_not_raise():
    for vals in ([1.7e308, -1.7e308, 1.7e308], [5e-324, 0, 5e-324],
                 [10 ** 400, 1], [-1.7e308, 0, 1.7e308]):
        for kind in ("line", "bar", "box", "histogram", "waterfall", "scatter"):
            describe(from_series([("s", vals)], kind=kind))


# --- tables -----------------------------------------------------------------

def test_wide_table_for_shared_x():
    t = describe(from_series([("A", [1, 2, 3]), ("B", [4, 5])], kind="line",
                             y_axis=Axis("", "kg"))).table
    assert t.headers == ("Position", "A (kg)", "B (kg)")
    assert t.rows == ((1, 1.0, 4.0), (2, 2.0, 5.0), (3, 3.0, None))


def test_long_table_when_x_differs():
    t = describe(from_series([("A", [(1, 1), (2, 2)]), ("B", [(5, 3)])],
                             kind="scatter")).table
    assert t.headers == ("Series", "X", "Y")
    assert t.rows == (("A", 1.0, 1.0), ("A", 2.0, 2.0), ("B", 5.0, 3.0))


def test_histogram_table_matches_the_drawn_bins():
    t = describe(from_chart_data({"kind": "histogram", "title": "", "bins": 2,
                                  "values": [0.0, 1.0, 2.0, 9.0, 10.0]})).table
    assert t.headers == ("From", "To", "Count")
    assert t.rows == ((0.0, 5.0, 3), (5.0, 10.0, 2))


def test_histogram_with_an_unusable_bin_count():
    for bad in (0, -3, None, "many"):
        d = describe(from_chart_data({"kind": "histogram", "title": "",
                                      "bins": bad, "values": [1.0, 2.0]}))
        assert sum(r[2] for r in d.table.rows) == 2


def test_distribution_table_is_the_five_number_summary():
    t = describe(from_series([("v", [1, 2, 3, 4, 5, 100]), ("w", [])],
                             kind="box")).table
    assert t.headers == ("Series", "Count", "Lowest", "Lower quartile", "Median",
                         "Upper quartile", "Highest", "Outliers")
    assert t.rows[0] == ("v", 6, 1.0, 2.25, 3.5, 4.75, 100.0, 1)
    assert t.rows[1] == ("w", 0, None, None, None, None, None, 0)


def test_waterfall_table_has_running_totals():
    data = {"kind": "waterfall", "title": "", "categories": ["a", "b"],
            "values": [10.0, -4.0], "total": True}
    t = describe(from_chart_data(data)).table
    assert t.headers == ("Step", "Change", "Running total")
    assert t.rows == (("a", 10.0, 10.0), ("b", -4.0, 6.0), ("Total", None, 6.0))
    data["total"] = False
    assert len(describe(from_chart_data(data)).table.rows) == 2


def test_heatmap_table_keeps_rows_as_rows():
    t = describe(from_chart_data({"kind": "heatmap", "title": "",
                                  "labels": ["p", "q"],
                                  "matrix": [[1.0, 2.0], [3.0, 4.0]]})).table
    assert t.headers == ("Row", "p", "q")
    assert t.rows == (("p", 1.0, 2.0), ("q", 3.0, 4.0))


def test_description_is_json_and_csv_ready():
    d = describe(_line([1, None, "n/a", math.inf, 4]))
    json.dumps(dataclasses.asdict(d), allow_nan=False)
    csv.writer(io.StringIO()).writerows([d.table.headers, *d.table.rows])


# --- builders ---------------------------------------------------------------

def test_from_rows_reads_a_header_and_a_label_column():
    c = from_rows([["Month", "Cost", "Income"], ["Jan", 1, 2], ["Feb", 3, 4]],
                  kind="line")
    assert [s.name for s in c.series] == ["Cost", "Income"]
    assert c.series[0].xs == ("Jan", "Feb")
    assert c.x_axis.label == "Month"


def test_from_rows_numeric_columns_are_all_series_unless_told():
    rows = [[1, 10], [2, 20]]
    assert len(from_rows(rows, kind="line").series) == 2
    assert len(from_rows(rows, kind="line", first_col_x=True).series) == 1
    assert from_rows(rows, kind="scatter").series[0].xs == (1, 2)


def test_from_rows_empty_and_ragged():
    assert describe(from_rows([], kind="bar")).summary == "No data, bar chart"
    c = from_rows([["a", 1, 2], ["b", 3], []], kind="line")
    assert c.series[1].values == (2, None, None)


def test_series_rejects_unequal_lengths():
    with pytest.raises(ValueError):
        Series("s", (1, 2), xs=(1,))


def test_from_chart_data_rejects_a_shape_it_cannot_read():
    with pytest.raises(ValueError):
        from_chart_data({"kind": "line", "title": ""})


@pytest.mark.parametrize("kind", CHART_KINDS)
def test_every_embedded_kind_is_described(kind):
    wb = Workbook()
    for r, row in enumerate([["Name", "Val"], ["a", "1"], ["b", "4"], ["c", "2"]]):
        for c, raw in enumerate(row):
            wb.sheet.set_cell(r, c, raw)
    chart = ChartObject(id="chart1", kind=kind, title="T",
                        source="B1:B4" if kind != "scatter" else "B2:C4")
    if kind == "scatter":
        for r in (1, 2, 3):
            wb.sheet.set_cell(r, 2, str(r * 2))
    d = describe(from_chart_data(chart_data(wb, "Sheet1", chart)))
    assert 0 < len(d.summary) <= 40
    assert not d.summary.startswith("No data")
    assert d.long.startswith("T.")
    assert d.table.rows
    assert all(len(r) == len(d.table.headers) for r in d.table.rows)


# --- two different values never read the same --------------------------------

def test_close_values_gain_digits_until_they_read_differently():
    d = describe(_line([20000.2, 20000.4, 20000.3]))
    assert d.summary == "Rising line, low 20,000.2, high 20,000.4"
    assert "Low 20,000.2 at" in d.long and "high 20,000.4 at" in d.long


def test_a_range_too_long_for_the_summary_is_left_out_not_blurred():
    d = describe(_line([100000.2, 100000.4, 100000.3]))
    assert "low 100,000, high 100,000" not in d.summary
    assert len(d.summary) <= 40
    assert "Low 100,000.2 at" in d.long and "high 100,000.4 at" in d.long


def test_close_large_values_gain_digits_in_the_long_description():
    d = describe(_line([1e9, 1.00001e9]))
    assert "Starts at 1 billion, ends at 1.00001 billion." in d.long


def test_values_that_read_differently_keep_their_short_form():
    d = describe(_line([1234.4, 5678.6]))
    assert "low 1234, high 5679" in d.summary
