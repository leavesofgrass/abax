"""Every SVG chart can be read without seeing it, and without seeing color.

Each emitted file is parsed as XML: the root must carry a role, a title and a
description, and they must say what the chart's own description says.
"""

from __future__ import annotations

import colorsys
import re
import xml.etree.ElementTree as ET
from datetime import date

import pytest

from abax.core.pm import pmsvg
from abax.core.pm.projects import Milestone
from abax.core.pm.taskmodel import Task
from abax.core.science import chartsvg
from abax.core.science.chartdesc import Axis, describe, from_chart_data, from_series
from abax.core.sparkcell import Sparkline

NS = "{http://www.w3.org/2000/svg}"
TWO = [("North", [1.0, 2.0, 3.0]), ("South", [4.0, 3.0, 1.0])]
LINES = [(name, list(enumerate(vals, start=1))) for name, vals in TWO]
TREE = {"name": "root", "children": [
    {"name": "a", "children": [{"name": "a1", "value": 3}, {"name": "a2", "value": 1}]},
    {"name": "b", "value": 5}]}
TASKS = [
    Task(row=0, title="Design", id="T1", start=date(2025, 1, 1), due=date(2025, 1, 10)),
    Task(row=1, title="Build", id="T2", start=date(2025, 1, 8), due=date(2025, 1, 20),
         depends=["T1"], percent_done=50.0),
    Task(row=2, title="Undated", id="T3"),
]
ITEMS = [{"name": "Phase A", "start": date(2025, 2, 1), "end": date(2025, 2, 10), "lane": "Ann"},
         {"name": "Phase B", "start": date(2025, 2, 8), "end": date(2025, 2, 20)}]


def _parts(svg: str) -> tuple[str, str]:
    """The accessible title and description, after checking how they are wired."""
    root = ET.fromstring(svg)
    assert root.tag == NS + "svg"
    assert root.get("role") == "img"
    title, desc = root[0], root[1]
    assert title.tag == NS + "title" and desc.tag == NS + "desc"
    assert root.get("aria-labelledby").split() == [title.get("id"), desc.get("id")]
    assert title.text.strip() and desc.text.strip()
    assert len(title.text) <= 40, title.text
    return title.text, desc.text


# --- every emitter, against the description of the same data ----------------

CHARTS = [
    ("line", {"series": LINES}, lambda **k: chartsvg.line_svg(LINES, **k)),
    ("bar", {"categories": ["x", "y"], "values": [3.0, 1.0]},
     lambda **k: chartsvg.bar_svg(["x", "y"], [3.0, 1.0], **k)),
    ("scatter", {"points": [(0, 1), (2, 5), (4, 9)]},
     lambda **k: chartsvg.scatter_svg([(0, 1), (2, 5), (4, 9)], **k)),
    ("histogram", {"values": [1, 2, 2, 9], "bins": 4},
     lambda **k: chartsvg.histogram_svg([1, 2, 2, 9], bins=4, **k)),
    ("box", {"series": TWO}, lambda **k: chartsvg.box_svg(TWO, **k)),
    ("violin", {"series": TWO}, lambda **k: chartsvg.violin_svg(TWO, **k)),
    ("qq", {"values": [1, 2, 4]}, lambda **k: chartsvg.qq_svg([1, 2, 4], **k)),
    ("ecdf", {"series": TWO}, lambda **k: chartsvg.ecdf_svg(TWO, **k)),
    ("heatmap", {"matrix": [[1, 2], [3, 4]], "labels": ["p", "q"]},
     lambda **k: chartsvg.heatmap_svg([[1, 2], [3, 4]], ["p", "q"], **k)),
    ("waterfall", {"categories": ["x", "y"], "values": [5.0, -2.0]},
     lambda **k: chartsvg.waterfall_svg(["x", "y"], [5.0, -2.0], **k)),
    ("treemap", {"categories": ["x", "y"], "values": [5.0, 2.0]},
     lambda **k: chartsvg.treemap_svg([("x", 5.0), ("y", 2.0)], **k)),
]


@pytest.mark.parametrize("kind, data, emit", CHARTS, ids=[c[0] for c in CHARTS])
def test_title_and_description_match_the_data(kind, data, emit):
    want = describe(from_chart_data({"kind": kind, "title": "Sales & <cost>", **data}))
    title, desc = _parts(emit(title="Sales & <cost>"))
    assert title == want.summary
    assert desc == want.long
    assert desc.startswith("Sales & <cost>.")


@pytest.mark.parametrize("kind, data, emit", CHARTS, ids=[c[0] for c in CHARTS])
def test_a_given_description_is_used_and_its_axis_labels_are_drawn(kind, data, emit):
    chart = from_series([("Mine", [1, None, 7])], kind=kind,
                        x_axis=Axis("Month"), y_axis=Axis("Rain", "mm"))
    svg = emit(description=chart)
    words = chartsvg.chart_words(chart)
    assert _parts(svg) == (words.summary, words.long)
    assert "1 value is missing." in words.long
    # On these the Y axis counts something else, so its unit is not the values'.
    assert not (kind in ("histogram", "ecdf", "heatmap") and words.summary.endswith("mm"))
    if kind != "treemap":  # it has no axes
        texts = [t.text for t in ET.fromstring(svg).iter(NS + "text")]
        assert "Month" in texts and "Rain (mm)" in texts


@pytest.mark.parametrize("svg", [
    chartsvg.line_svg([]), chartsvg.bar_svg([], []), chartsvg.scatter_svg([]),
    chartsvg.histogram_svg([]), chartsvg.box_svg([]), chartsvg.violin_svg([]),
    chartsvg.qq_svg([]), chartsvg.ecdf_svg([]), chartsvg.heatmap_svg([]),
    chartsvg.waterfall_svg([], []), chartsvg.treemap_svg([]), chartsvg.sunburst_svg({}),
    chartsvg.sunburst_svg(None), chartsvg.sparkline_svg([]),
    Sparkline([], "bar").to_svg(), Sparkline([], "winloss").to_svg(),
])
def test_an_empty_chart_says_no_data(svg):
    assert _parts(svg)[0].startswith("No data")


def test_treemap_says_which_items_are_not_drawn():
    _title, desc = _parts(chartsvg.treemap_svg([("a", 5), ("b", 0), ("c", -1)]))
    assert "2 items are not drawn: zero or below." in desc


def test_sunburst_names_each_part_and_its_parent():
    title, desc = _parts(chartsvg.sunburst_svg(TREE, title="Disk"))
    assert title == "3 items, highest b 5, lowest a2 in a 1"
    assert "a: 4 in all, 2 parts." in desc
    names = [t.text for t in ET.fromstring(chartsvg.sunburst_svg(TREE)).iter(NS + "text")]
    assert {"a", "b", "a1"} <= set(names)


def test_control_characters_do_not_break_the_file():
    _title, desc = _parts(chartsvg.bar_svg(["a\x00b\x1b"], [1], title="t\x07"))
    assert "ab" in desc


def test_sparkline_is_described():
    values = [1.0, 3.0, 2.0, 5.0]
    want = describe(from_series([("", values)], kind="sparkline"))
    assert _parts(chartsvg.sparkline_svg(values)) == (want.summary, want.long)
    assert _parts(Sparkline(values).to_svg())[0].startswith("Rising sparkline")


def test_cell_sparklines_of_each_kind_are_described():
    title, _desc = _parts(Sparkline([1, 4, 2], "bar").to_svg())
    assert title == "3 bars, highest 4 at position 2"
    title, desc = _parts(Sparkline([1, -1, 2, 0], "winloss").to_svg())
    assert title == "Win-loss, 2 up, 1 down, 1 zero"
    assert "Down at position 2." in desc
    for kind in ("line", "bar", "winloss"):
        spark = Sparkline([1, -1, 2, 0], kind)
        assert _parts(spark.to_svg()) == (spark.describe().summary, spark.describe().long)


# --- project charts ---------------------------------------------------------

def test_gantt_is_described():
    svg = pmsvg.gantt_svg(TASKS, critical={"T2"}, today=date(2025, 1, 15), title="Plan",
                          milestones=[Milestone(name="Alpha", date="2025-01-12", done=False)])
    title, desc = _parts(svg)
    assert title == "2 tasks, 1 critical, ends 2025-01-20"
    assert desc.split("\n") == [
        "Plan.",
        "Gantt chart, 2 tasks, 2025-01-01 to 2025-01-20.",
        "Critical path: Build.",
        "Design: 2025-01-01 to 2025-01-10.",
        "Build: 2025-01-08 to 2025-01-20, critical, 50 percent done, after Design.",
        "Milestone Alpha: 2025-01-12.",
        "Today: 2025-01-15.",
        "1 task is not drawn: no start or due date.",
    ]


def test_gantt_description_has_a_table_with_the_same_facts():
    table = pmsvg.describe_gantt(TASKS, critical={"T2"}).table
    assert table.headers == ("Task", "Start", "Due", "Percent done", "Critical")
    assert table.rows == (("Design", "2025-01-01", "2025-01-10", 0, "no"),
                          ("Build", "2025-01-08", "2025-01-20", 50, "yes"))


def test_critical_task_has_the_word_and_a_dashed_border():
    root = ET.fromstring(pmsvg.gantt_svg(TASKS, critical={"T2"}))
    assert [t.text for t in root.iter(NS + "text")].count("critical") == 1
    assert len([r for r in root.iter(NS + "rect") if r.get("stroke-dasharray")]) == 1
    plain = ET.fromstring(pmsvg.gantt_svg(TASKS))
    assert "critical" not in [t.text for t in plain.iter(NS + "text")]
    assert not [r for r in plain.iter(NS + "rect") if r.get("stroke-dasharray")]


def test_timeline_and_calendar_are_described():
    title, desc = _parts(pmsvg.timeline_svg(ITEMS, title="Road"))
    assert title == "2 items, 2025-02-01 to 2025-02-20"
    assert "Phase A: 2025-02-01 to 2025-02-10, lane Ann." in desc
    title, desc = _parts(pmsvg.calendar_month_svg(2025, 1, TASKS))
    assert title == "January 2025, 2 tasks due"
    assert "January 10: Design is due." in desc
    assert "Build runs 2025-01-08 to 2025-01-20." in desc


def test_empty_project_charts_say_so():
    assert _parts(pmsvg.gantt_svg([]))[0] == "No dated tasks, Gantt chart"
    assert _parts(pmsvg.timeline_svg([]))[0] == "No dated items, timeline"
    assert _parts(pmsvg.calendar_month_svg(2025, 6, []))[0] == "June 2025, no tasks due"


# --- color is never the only signal -----------------------------------------

def _look(el) -> tuple:
    return el.get("stroke"), el.get("stroke-dasharray")


@pytest.mark.parametrize("emit", [chartsvg.line_svg, chartsvg.ecdf_svg])
def test_no_two_series_differ_by_color_alone(emit):
    n = 20
    values = [(1, 1), (2, 2)] if emit is chartsvg.line_svg else [1, 2]
    root = ET.fromstring(emit([(f"s{i}", values) for i in range(n)]))
    paths = list(root.iter(NS + "path"))
    curves = [p for p in paths if p.get("fill") == "none" and p.get("data-marker") is None]
    marks = {p.get("data-series"): p.get("data-marker") for p in paths if p.get("data-marker")}
    assert len(curves) == n
    looks = [(p.get("stroke-dasharray"), marks.get(p.get("data-series"))) for p in curves]
    assert len(set(looks)) == n
    # The legend shows the same dashes, in the same order.
    samples = [ln for ln in root.iter(NS + "line") if ln.get("data-legend")]
    assert [_look(s) for s in samples] == [_look(c) for c in curves]


def test_neighboring_boxes_and_violins_differ_by_outline():
    for svg, tag in ((chartsvg.box_svg(TWO), "rect"), (chartsvg.violin_svg(TWO), "path")):
        shapes = [e for e in ET.fromstring(svg).iter(NS + tag) if e.get("fill-opacity")]
        assert len({e.get("stroke-dasharray") for e in shapes}) == 2


def test_waterfall_says_up_and_down_and_dashes_the_falls():
    root = ET.fromstring(chartsvg.waterfall_svg(["x", "y", "z"], [5, -2, 0]))
    texts = [t.text for t in root.iter(NS + "text")]
    assert "up 5" in texts and "down 2" in texts and "no change" in texts
    dashed = [r for r in root.iter(NS + "rect") if r.get("stroke-dasharray")]
    assert len(dashed) == 1
    # The tallest bar reaches the top, so its words sit on it, in white.
    assert [t.get("fill") for t in root.iter(NS + "text") if t.text == "up 5"] == ["white"]


def _hue(color: str) -> str:
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, _v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.25:
        return "gray"
    deg = h * 360
    if deg < 18 or deg > 330:
        return "red"
    return "green" if 75 < deg < 170 else "blue" if 190 < deg < 250 else "orange"


def test_palette_is_blue_orange_gray_with_no_red_or_green():
    hues = [_hue(c) for c in chartsvg._PALETTE]
    assert hues[:3] == ["blue", "orange", "gray"]
    assert not {"red", "green"} & set(hues)


def _contrast(color: str) -> float:
    lum = 0.0
    for i, weight in ((1, 0.2126), (3, 0.7152), (5, 0.0722)):
        c = int(color[i:i + 2], 16) / 255
        lum += weight * (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 1.05 / (lum + 0.05)


def test_palette_stands_out_on_white():
    assert min(map(_contrast, chartsvg._PALETTE)) >= 3.0


def test_labels_on_color_are_readable():
    # The better of black and white on any color is at least 4.5 to 1.
    for color in chartsvg._PALETTE:
        on_white = _contrast(color)
        got = on_white if chartsvg._ink(color) == "white" else 21 / on_white
        assert got >= 4.5, color


def test_no_chart_draws_red_with_green():
    svgs = [emit() for _k, _d, emit in CHARTS if _k != "heatmap"]
    svgs += [chartsvg.sunburst_svg(TREE), chartsvg.sparkline_svg([1, 2]),
             Sparkline([1, -1, 0], "winloss").to_svg(), Sparkline([1, 2], "bar").to_svg(),
             pmsvg.gantt_svg(TASKS, critical={"T2"}, today=date(2025, 1, 9)),
             pmsvg.timeline_svg(ITEMS * 4)]
    for svg in svgs:
        hues = {_hue(c) for c in re.findall(r"#[0-9a-f]{6}", svg)}
        assert not {"red", "green"} <= hues
