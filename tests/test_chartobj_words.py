"""Embedded charts in words: axis labels, missing values, and honest pairing."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

import pytest

from abax.core.chartobj import (
    CHART_KINDS,
    ChartError,
    ChartObject,
    chart_data,
    describe_chart,
    render_chart,
)
from abax.core.workbook import Workbook


def _book(rows):
    wb = Workbook()
    for r, row in enumerate(rows):
        for c, raw in enumerate(row):
            if raw != "":
                wb.sheet.set_cell(r, c, str(raw))
    return wb


def _chart(kind, source, **kw):
    return ChartObject(id="chart1", kind=kind, source=source, **kw)


def _words(wb, chart):
    return describe_chart(wb, wb.sheet.name, chart)


def _data(wb, chart):
    return chart_data(wb, wb.sheet.name, chart)


SALES = [["Month", "Sales"], ["Jan", 3], ["Feb", ""], ["Mar", 7], ["Apr", "n/a"], ["May", 9]]


# --- axis labels and units --------------------------------------------------

def test_axis_labels_round_trip_and_stay_out_of_the_file_when_empty():
    assert not {"x_label", "x_unit", "y_label", "y_unit"} & set(_chart("bar", "A1").to_dict())
    chart = _chart("line", "A1:B6", x_label="Month", y_label="Sales", y_unit="dollars")
    again = ChartObject.from_dict(chart.to_dict())
    assert again == chart
    assert (again.x_unit, again.y_unit) == ("", "dollars")


def test_a_chart_saved_before_axis_labels_still_loads():
    old = {"app": "abax", "schema_version": 3, "data": {"active": 0, "names": {}, "sheets": [
        {"name": "S", "cells": {"A1": "1", "A2": "2"}, "charts": [
            {"id": "chart1", "kind": "bar", "source": "A1:A2", "anchor": [1, 2],
             "width": 480, "height": 320, "title": "Old"}]}]}}
    wb = Workbook.from_envelope(old)
    chart = wb.sheet.charts[0]
    assert (chart.title, chart.anchor) == ("Old", (1, 2))
    assert (chart.x_label, chart.x_unit, chart.y_label, chart.y_unit) == ("", "", "", "")
    assert _words(wb, chart).summary == "2 bars, highest 2 at 2, lowest 1 at 1"
    # Saving it again adds nothing.
    assert wb.to_envelope()["data"]["sheets"][0]["charts"] == \
        old["data"]["sheets"][0]["charts"]


def test_axis_labels_are_spoken_and_drawn():
    wb = _book([[1], [2], [3]])
    chart = _chart("line", "A1:A3", x_label="Week", y_label="Level", y_unit="volts")
    d = _words(wb, chart)
    assert d.summary == "Rising line, low 1, high 3 volts"
    assert "X axis: Week." in d.long and "Y axis: Level, in volts." in d.long
    svg = render_chart(wb, wb.sheet.name, chart)
    assert ">Week</text>" in svg and ">Level (volts)</text>" in svg


@pytest.mark.parametrize("kind", ["histogram", "ecdf", "heatmap"])
def test_a_count_axis_unit_is_not_given_to_the_values(kind):
    wb = _book([[1, 2], [3, 4]])
    d = _words(wb, _chart(kind, "A1:B2", y_label="How many", y_unit="people"))
    assert "people" not in d.summary
    assert "Y axis: How many, in people." in d.long


# --- missing values ---------------------------------------------------------

@pytest.mark.parametrize("kind", ["line", "bar", "waterfall", "histogram", "qq", "box",
                                  "violin", "ecdf"])
def test_missing_and_text_values_are_counted(kind):
    d = _words(_book(SALES), _chart(kind, "A1:B6"))
    assert "1 value is missing." in d.long
    assert "1 value is not a finite number." in d.long


def test_missing_values_are_counted_in_scatter_and_heatmap():
    wb = _book([[1, 5], [2, ""], ["", 8], [4, 9]])
    d = _words(wb, _chart("scatter", "A1:B4"))
    assert "1 value is missing." in d.long and "1 point has no x value." in d.long
    d = _words(wb, _chart("heatmap", "A1:B4"))
    assert "2 values are missing." in d.long


def test_a_wholly_blank_source_counts_what_is_missing():
    d = _words(_book([]), _chart("line", "A1:A3"))
    assert d.summary == "No data, line chart"
    assert "3 values are missing." in d.long


def test_a_blank_column_with_a_header_is_not_passed_over():
    d = _words(_book([["Plan", "Actual"], [1, ""], [2, ""]]), _chart("line", "A1:B3"))
    assert d.summary == "2 lines, 1 rising, 1 empty"
    assert "Actual: no data." in d.long and "2 values are missing." in d.long


def test_a_blank_heatmap_cell_is_a_gap_not_a_zero():
    wb = _book([[5, 6], [7, ""]])
    matrix = _data(wb, _chart("heatmap", "A1:B2"))["matrix"]
    assert matrix[0] == [5.0, 6.0] and math.isnan(matrix[1][1])
    assert _words(wb, _chart("heatmap", "A1:B2")).summary == "2 by 2 heatmap, low 5, high 7"


# --- a blank must not move the values after it ------------------------------

def test_bars_keep_their_own_labels_past_a_blank():
    data = _data(_book(SALES), _chart("bar", "A1:B6"))
    assert list(zip(data["categories"], data["values"])) == \
        [("Jan", 3.0), ("Mar", 7.0), ("May", 9.0)]


def test_a_labels_range_keeps_step_past_a_blank_and_a_header():
    wb = _book(SALES)
    for labels in ("A2:A6", "A1:A6"):
        source = "B1:B6"
        data = _data(wb, _chart("bar", source, labels=labels))
        assert list(zip(data["categories"], data["values"])) == \
            [("Jan", 3.0), ("Mar", 7.0), ("May", 9.0)]


def test_a_blank_label_does_not_move_the_labels_after_it():
    wb = _book([["Jan", 3], ["", 5], ["Mar", 7]])
    data = _data(wb, _chart("bar", "B1:B3", labels="A1:A3"))
    assert data["categories"] == ["Jan", "", "Mar"]


def test_line_points_keep_their_place_past_a_blank():
    wb = _book([["x", "y"], [10, 1], [20, ""], [30, 3], ["", 4], [50, 5]])
    chart = _chart("line", "A1:B6", options={"first_col_x": True})
    assert _data(wb, chart)["series"] == [("y", [(10.0, 1.0), (30.0, 3.0), (50.0, 5.0)])]
    d = _words(wb, chart)
    assert "Low 1 at x 10, high 5 at x 50." in d.long
    assert "1 value is missing." in d.long and "1 point has no x value." in d.long
    plain = _data(wb, _chart("line", "B2:B6"))["series"]
    assert plain == [("A", [(1, 1.0), (3, 3.0), (4, 4.0), (5, 5.0)])]


def test_a_text_first_column_names_the_points():
    d = _words(_book(SALES), _chart("line", "A1:B6"))
    assert "Low 3 at Jan, high 9 at May." in d.long
    assert d.table.headers == ("Month", "Sales")
    assert d.table.rows[1] == ("Feb", None)
    # The drawing still places them at 1, 2, 3.
    assert _data(_book(SALES), _chart("line", "A1:B6"))["series"] == \
        [("Sales", [(1, 3.0), (3, 7.0), (5, 9.0)])]


def test_text_that_spells_infinity_is_not_plotted():
    wb = _book([["1"], ["inf"], ["nan"], ["4"]])
    assert _data(wb, _chart("line", "A1:A4"))["series"] == [("A", [(1, 1.0), (4, 4.0)])]


# --- the drawing carries the same words -------------------------------------

@pytest.mark.parametrize("kind", CHART_KINDS)
def test_rendered_chart_carries_its_description(kind):
    wb = _book([[1, 5], [2, ""], [3, 8], [4, 9]])
    chart = _chart(kind, "A1:B4", title="T")
    root = ET.fromstring(render_chart(wb, wb.sheet.name, chart))
    d = _words(wb, chart)
    assert (root[0].text, root[1].text) == (d.summary, d.long)
    assert "1 value is missing." in d.long


def test_an_unusable_bin_count_draws_and_describes_the_same_bins():
    wb = _book([[1], [2], [3]])
    chart = _chart("histogram", "A1:A3", options={"bins": "many"})
    assert render_chart(wb, wb.sheet.name, chart).startswith("<svg")
    assert len(_words(wb, chart).table.rows) == 10


def test_a_chart_that_cannot_be_read_raises():
    wb = _book([[1]])
    for chart in (_chart("pie", "A1"), _chart("bar", ""), _chart("bar", "Gone!A1:A2")):
        with pytest.raises(ChartError):
            _words(wb, chart)


# --- the words never claim more than the drawing shows ----------------------

def test_a_scatter_with_no_numbers_along_x_claims_no_points():
    wb = _book([["a", 1], ["b", 2], ["c", 3]])
    chart = _chart("scatter", "A1:B3")
    assert _data(wb, chart)["points"] == []
    d = _words(wb, chart)
    text = (d.summary + " " + d.long).lower()
    assert "rising" not in text and "3 points" not in text and "trend" not in text
    assert "3 values are missing." in d.long


def test_a_scatter_with_one_bad_x_still_says_which_point_is_lost():
    wb = _book([[1, 1], ["b", 2], [3, 3]])
    d = _words(wb, _chart("scatter", "A1:B3"))
    assert "2 points" in d.summary
    assert "1 point has no x value." in d.long


def test_a_bar_chart_names_its_values_from_the_header():
    wb = _book([["Name", "Sales"], ["Ann", 1], ["Bob", 2]])
    d = _words(wb, _chart("bar", "A1:B3"))
    assert d.table.headers == ("Name", "Sales")
    assert "Sales: average 1.5." in d.long and "Series 1" not in d.long
    one = _words(_book([["Sales"], [1], [2]]), _chart("bar", "A1:A3"))
    assert one.table.headers[1] == "Sales"


def test_a_bar_chart_says_which_value_columns_it_leaves_out():
    wb = _book([["Name", "Sales", "Cost"], ["Ann", 1, 5], ["Bob", 2, 6]])
    d = _words(wb, _chart("bar", "A1:C3"))
    assert "Only Sales is drawn. 1 more value column is left out." in d.long
    two = _words(_book([["Name", "Sales"], ["Ann", 1]]), _chart("bar", "A1:B2"))
    assert "left out" not in two.long


def test_a_blank_over_a_column_of_numbers_is_a_missing_value_not_a_heading():
    wb = _book([["Ann", ""], ["Bob", 2], ["Cy", 3]])
    chart = _chart("bar", "A1:B3")
    d = _words(wb, chart)
    assert "X axis: Ann" not in d.long
    assert "1 value is missing." in d.long
    assert d.table.rows[0] == ("Ann", None)
    assert _data(wb, chart)["categories"] == ["Bob", "Cy"]
    # A heading over text, with nothing over the numbers to mistake, is one.
    headed = _words(_book([["Name", "Sales"], ["Ann", 1]]), _chart("bar", "A1:B2"))
    assert headed.table.headers[0] == "Name"


HEAT = [["Region", "Q1", "Q2", "Q3"], ["North", 1, 2, 3], ["South", "", "", ""],
        ["West", 4, "", 6]]


def test_a_heatmap_names_its_rows_along_y_not_x():
    d = _words(_book(HEAT), _chart("heatmap", "A1:D4"))
    assert "X axis: Region" not in d.long
    assert "Y axis: Region." in d.long


def test_a_heatmap_keeps_a_named_row_of_blanks_and_counts_every_blank():
    wb = _book(HEAT)
    chart = _chart("heatmap", "A1:D4")
    d = _words(wb, chart)
    assert d.summary.startswith("3 by 3 heatmap")
    assert "4 values are missing." in d.long
    assert [row[0] for row in d.table.rows] == ["North", "South", "West"]
    assert len(_data(wb, chart)["matrix"]) == 3
    assert render_chart(wb, wb.sheet.name, chart).startswith("<svg")


def test_a_heatmap_keeps_a_blank_row_between_rows_of_numbers():
    wb = _book([[1, 2], ["", ""], [3, 4], ["", ""]])
    d = _words(wb, _chart("heatmap", "A1:B4"))
    assert d.summary.startswith("3 by 2 heatmap")      # the trailing row is dropped
    assert "2 values are missing." in d.long
