"""Embedded chart objects: sheet-anchored charts persisted in the envelope.

A :class:`ChartObject` records *what* to draw (a chart kind from
``core/science/chartsvg.py``), *from where* (an A1 source range, optionally
sheet-qualified, resolved at render time so a recalc is all it takes to
refresh the picture), and *where it sits* (a cell anchor + pixel size).
The objects live on ``Sheet.charts`` and round-trip through the workbook
envelope (schema v3, additive — older files simply have none).

Rendering is pure: :func:`render_chart` reads current cell values through
the normal evaluation path and returns an SVG string. Nothing here caches,
so "re-render on recalc" is just calling it again.

:func:`describe_chart` says the same chart in words and as a table. It counts
the blank and unusable cells of the source, which the drawing leaves out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .reference import parse_a1, to_a1
from .science.chartdesc import Axis, ChartDesc, Description, Series

__all__ = ["CHART_KINDS", "ChartError", "ChartObject", "chart_data",
           "describe_chart", "new_chart_id", "render_chart"]

# Kinds render through the matching *_svg function in core/science/chartsvg.py.
# sunburst/treemap need hierarchical input and sparkline is a formula function,
# so none of those are embeddable kinds.
CHART_KINDS = ("line", "bar", "scatter", "histogram", "box", "violin",
               "qq", "ecdf", "heatmap", "waterfall")

# Kind-specific options forwarded to the renderer (anything else is ignored,
# so an option written by a newer abax never breaks an older one).
_KIND_OPTIONS = {
    "histogram": ("bins",),
    "waterfall": ("total",),
}

_AXIS_FIELDS = ("x_label", "x_unit", "y_label", "y_unit")


class ChartError(ValueError):
    """A chart can't be rendered (unknown kind, missing sheet, dead range)."""


@dataclass
class ChartObject:
    """One embedded chart, anchored to a cell of its host sheet."""

    id: str
    kind: str                      # one of CHART_KINDS (validated at render)
    source: str                    # data range, e.g. "A1:C10" or "Data!A1:C10"
    title: str = ""
    labels: str = ""               # optional category/label range (bar/waterfall/heatmap)
    anchor: Tuple[int, int] = (0, 0)   # (row, col) the top-left corner floats over
    width: int = 480
    height: int = 320
    options: Dict[str, Any] = field(default_factory=dict)
    # What each axis measures, and in what unit. All optional.
    x_label: str = ""
    x_unit: str = ""
    y_label: str = ""
    y_unit: str = ""

    def to_dict(self) -> dict:
        d: dict = {
            "id": self.id,
            "kind": self.kind,
            "source": self.source,
            "anchor": [self.anchor[0], self.anchor[1]],
            "width": self.width,
            "height": self.height,
        }
        # Omitted when empty to keep files lean (older readers ignore extras).
        if self.title:
            d["title"] = self.title
        if self.labels:
            d["labels"] = self.labels
        if self.options:
            d["options"] = dict(self.options)
        for key in _AXIS_FIELDS:
            if getattr(self, key):
                d[key] = getattr(self, key)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "ChartObject":
        anchor = d.get("anchor") or [0, 0]
        return cls(
            id=str(d.get("id", "")),
            kind=str(d.get("kind", "")),
            source=str(d.get("source", "")),
            title=str(d.get("title", "")),
            labels=str(d.get("labels", "")),
            anchor=(int(anchor[0]), int(anchor[1])),
            width=int(d.get("width", 480)),
            height=int(d.get("height", 320)),
            options=dict(d.get("options", {})),
            **{key: str(d.get(key) or "") for key in _AXIS_FIELDS},
        )


def new_chart_id(existing: "list[ChartObject]") -> str:
    """Smallest unused ``chartN`` id among ``existing``."""
    taken = {ch.id for ch in existing}
    n = 1
    while f"chart{n}" in taken:
        n += 1
    return f"chart{n}"


# --- range resolution ------------------------------------------------------

def _split_range(ref: str, host_sheet: str) -> Tuple[str, str, str]:
    """``"Data!A1:C10"`` -> ``("Data", "A1", "C10")`` (host sheet when bare)."""
    sheet = host_sheet
    body = ref.strip()
    if "!" in body:
        sheet, body = body.rsplit("!", 1)
        sheet = sheet.strip("'")
    if ":" in body:
        a, b = body.split(":", 1)
    else:
        a = b = body
    return sheet, a.strip(), b.strip()


def _load_grid(workbook, host_sheet: str, ref: str) -> List[List[Any]]:
    """Resolve an A1 range to a rectangle of computed cell values."""
    if not ref.strip():
        raise ChartError("chart has no source range (it may have been deleted)")
    sheet_name, a, b = _split_range(ref, host_sheet)
    sheet = workbook.get_sheet(sheet_name)
    if sheet is None:
        raise ChartError(f"chart source sheet {sheet_name!r} does not exist")
    try:
        r1, c1 = parse_a1(a)
        r2, c2 = parse_a1(b)
    except Exception:
        raise ChartError(f"chart source range {ref!r} is not a valid A1 range")
    if r2 < r1:
        r1, r2 = r2, r1
    if c2 < c1:
        c1, c2 = c2, c1
    return [[sheet.get_value(r, c) for c in range(c1, c2 + 1)]
            for r in range(r1, r2 + 1)]


def _num(v: Any) -> Optional[float]:
    """Coerce a cell value to a finite float; ``None`` for anything else."""
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return None
    try:
        n = float(v.replace(",", "") if isinstance(v, str) else v)
    except (ValueError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def _has_header(grid: List[List[Any]]) -> bool:
    """First row is a header when it has text and no numbers.

    A blank above a column of numbers is a value that is missing, not a
    heading left out, so a row with one is data: ``Ann, (blank)`` over
    ``Bob, 2`` is three people, one of them without a value.
    """
    if len(grid) < 2:
        return False
    first = grid[0]
    texts = [v for v in first if v not in (None, "")]
    if not texts or any(_num(v) is not None for v in texts):
        return False
    return not any(_is_blank(v) and any(_num(row[c]) is not None for row in grid[1:])
                   for c, v in enumerate(first))


def _is_blank(v: Any) -> bool:
    return v is None or v == ""


class _Source:
    """A source range split into header, label column and value columns.

    A first column of text beside other columns names the rows; it is never a
    series of its own. Cells keep their place, blanks included.
    """

    def __init__(self, grid: List[List[Any]]) -> None:
        self.header = _has_header(grid)
        self.rows = grid[1:] if self.header else grid
        columns = [list(col) for col in zip(*self.rows)]
        names = [str(grid[0][c]) if self.header and not _is_blank(grid[0][c])
                 else to_a1(0, c).rstrip("1")       # bare column letter
                 for c in range(len(columns))]
        self.row_names: Optional[List[str]] = None
        self.label_header = ""
        if (len(columns) > 1 and any(not _is_blank(v) for v in columns[0])
                and all(_num(v) is None for v in columns[0])):
            self.row_names = ["" if _is_blank(v) else str(v) for v in columns.pop(0)]
            name = names.pop(0)
            self.label_header = name if self.header and not _is_blank(grid[0][0]) else ""
        self.columns = list(zip(names, columns))

    def used(self) -> List[Tuple[str, List[Any]]]:
        """The columns with a header or any content; all of them when none has."""
        used = [(name, col) for i, (name, col) in enumerate(self.columns)
                if any(not _is_blank(v) for v in col) or self._has_name(i)]
        return used or self.columns

    def _has_name(self, i: int) -> bool:
        letter = to_a1(0, i + (self.row_names is not None)).rstrip("1")
        return self.header and self.columns[i][0] != letter

    def heading(self, i: int) -> str:
        """The header text over value column ``i``; empty when it has none."""
        return self.columns[i][0] if self._has_name(i) else ""

    def flat(self) -> List[Any]:
        """Every value cell, row by row."""
        return [v for row in zip(*(col for _name, col in self.columns)) for v in row]


def _labels_or_default(workbook, host_sheet: str, chart: "ChartObject",
                       n: int, header: bool = False) -> List[str]:
    """One label for each of ``n`` cells: from the labels range, else ``1..n``.

    A blank label stays blank, so the ones after it keep step with their
    values. A labels range one cell longer than a source with a ``header``
    starts with a header too.
    """
    if chart.labels:
        grid = _load_grid(workbook, host_sheet, chart.labels)
        labs = ["" if _is_blank(v) else str(v) for row in grid for v in row]
        if header and len(labs) == n + 1:
            labs = labs[1:]
        if any(labs):
            return labs[:n] + [""] * (n - len(labs))
    return [str(i + 1) for i in range(n)]


# --- data shaping ----------------------------------------------------------

def _shape(workbook, host_sheet: str, chart: "ChartObject") -> ChartDesc:
    """The chart with every source cell still in it, blanks and text included.

    Both the drawing (:func:`chart_data`) and the words
    (:func:`describe_chart`) come from this one reading of the source.
    """
    if chart.kind not in CHART_KINDS:
        raise ChartError(f"unknown chart kind {chart.kind!r} "
                         f"(expected one of {', '.join(CHART_KINDS)})")
    src = _Source(_load_grid(workbook, host_sheet, chart.source))
    kind = chart.kind
    x_name = y_name = ""
    if kind == "line":
        columns, xs = src.used(), None
        numeric = [i for i, (_n, col) in enumerate(columns)
                   if any(_num(v) is not None for v in col)]
        if chart.options.get("first_col_x") and len(numeric) >= 2:
            x_name, x_cells = columns.pop(numeric[0])
            x_name = x_name if src.header else ""
            xs = tuple(_num(v) for v in x_cells)
        elif src.row_names:
            x_name, xs = src.label_header, tuple(src.row_names)
        series = [Series(name, tuple(col), xs) for name, col in columns]
    elif kind in ("box", "violin", "ecdf"):
        series = [Series(name, tuple(col)) for name, col in src.used()]
    elif kind == "scatter":
        # The first two columns, whatever they hold.
        pairs = [(row + [None, None])[:2] for row in src.rows]
        xs = tuple(_num(x) for x, _y in pairs)
        ys = tuple(y for _x, y in pairs)
        if all(x is None for x in xs):
            # Nothing can be placed, so nothing is drawn. Without this the
            # words would fall back to 1, 2, 3 along x and describe a trend
            # in points that are not there.
            ys = (None,) * len(ys)
        series = [Series("", ys, xs)]
    elif kind in ("histogram", "qq"):
        series = [Series("", tuple(src.flat()))]
    elif kind == "heatmap":
        # The first column names the rows, which run down the side.
        series, y_name = _heatmap_series(workbook, host_sheet, chart, src), src.label_header
    else:  # bar / waterfall: a text first column, the labels range, or 1..n
        if src.row_names:
            x_name, cats = src.label_header, src.row_names
            name, values = src.heading(0), src.columns[0][1]
        else:
            name = src.heading(0) if len(src.columns) == 1 else ""
            values = src.flat()
            cats = _labels_or_default(workbook, host_sheet, chart, len(values), src.header)
        series = [Series(name, tuple(values), tuple(cats))]
    try:
        bins = max(1, int(chart.options.get("bins", 10)))
    except (TypeError, ValueError, OverflowError):
        bins = 10
    return ChartDesc(kind, chart.title or "", tuple(series),
                     Axis(chart.x_label or x_name, chart.x_unit),
                     Axis(chart.y_label or y_name, chart.y_unit),
                     bins, bool(chart.options.get("total", True)))


def _heatmap_series(workbook, host_sheet: str, chart: "ChartObject",
                    src: _Source) -> List[Series]:
    """One series per column, over the rows that belong to the grid.

    A row belongs when it holds a number, has a name, or lies between two
    rows that hold numbers: its blanks are then values that are missing, and
    are counted. Unnamed blank rows before the first or after the last number
    are the edge of a generous selection, and are left out.
    """
    cells = list(zip(*(col for _name, col in src.columns)))
    numbered = [i for i, row in enumerate(cells) if any(_num(v) is not None for v in row)]
    if not numbered:
        raise ChartError("heatmap source range has no numeric data")
    n_cols = len(src.columns)
    labels = (_labels_or_default(workbook, host_sheet, chart, len(cells), src.header)
              if chart.labels else None)
    names = labels or src.row_names or []
    keep = [i for i in range(len(cells))
            if numbered[0] <= i <= numbered[-1] or (names and names[i])]
    rows = tuple((names[i] if names else "") or f"Row {i + 1}" for i in keep)
    if src.header:
        cols = [name for name, _col in src.columns]
    elif labels and len(keep) == n_cols:
        cols = list(rows)       # a square matrix, such as a correlation table
    else:
        cols = [f"Column {c + 1}" for c in range(n_cols)]
    return [Series(cols[c], tuple(cells[i][c] for i in keep), rows) for c in range(n_cols)]


def chart_data(workbook, host_sheet: str, chart: "ChartObject") -> Dict[str, Any]:
    """Resolve ``chart``'s ranges into render-ready data (backend-neutral).

    Every rendering backend (the stdlib SVG renderer here, the optional
    matplotlib backend in the engine layer, future exporters) draws from this
    one shaping pass, so they all show identical data. The returned dict
    always has ``kind``/``title``/``width``/``height`` plus the kind's shape:
    ``series`` (line: ``[(name, [(x, y), …])]``; box/violin/ecdf:
    ``[(name, values)]``), ``points`` (scatter), ``values`` (+ ``bins``)
    for histogram/qq, ``matrix`` + ``labels`` (heatmap), or ``categories`` +
    ``values`` (+ ``total``) for bar/waterfall.

    Cells without a number are left out, and the cells after them keep their
    own label or position. A heatmap has NaN there instead.

    Raises :class:`ChartError` for an unknown kind, a missing sheet, or a
    dead source range.
    """
    return _drawable(_shape(workbook, host_sheet, chart), chart)


def _drawable(desc: ChartDesc, chart: "ChartObject") -> Dict[str, Any]:
    out: Dict[str, Any] = {"kind": desc.kind, "title": desc.title,
                           "width": chart.width, "height": chart.height}
    for opt in _KIND_OPTIONS.get(desc.kind, ()):
        if opt in chart.options:
            out[opt] = getattr(desc, opt)

    points = []         # for each series, its (x, y) pairs that hold a number
    for s in desc.series:
        numbered = enumerate(s.values, start=1)
        placed = numbered if s.xs is None else zip(s.xs, s.values)
        points.append((s.name, [(x, n) for x, v in placed if (n := _num(v)) is not None]))
    if desc.kind == "line":
        # Row names are for the words; the drawing puts those rows at 1, 2, 3.
        named = desc.series and any(isinstance(x, str) for x in desc.series[0].xs or ())
        if named:
            points = [(s.name, [(i, n) for i, v in enumerate(s.values, start=1)
                                if (n := _num(v)) is not None]) for s in desc.series]
        placed = [(name, [p for p in pts if p[0] is not None]) for name, pts in points]
        out["series"] = [(name, pts) for name, pts in placed if pts]
    elif desc.kind in ("box", "violin", "ecdf"):
        out["series"] = [(name, [y for _x, y in pts]) for name, pts in points if pts]
    elif desc.kind == "scatter":
        out["points"] = [p for p in points[0][1] if p[0] is not None]
    elif desc.kind in ("histogram", "qq"):
        out["values"] = [y for _x, y in points[0][1]]
    elif desc.kind == "heatmap":
        cells = [[math.nan if (n := _num(v)) is None else n for v in s.values]
                 for s in desc.series]
        out["matrix"] = [list(row) for row in zip(*cells)]
        out["labels"] = list(desc.series[0].xs) if chart.labels else None
    else:
        out["categories"] = [x for x, _y in points[0][1]]
        out["values"] = [y for _x, y in points[0][1]]
    return out


# --- words -------------------------------------------------------------------

def describe_chart(workbook, host_sheet: str, chart: "ChartObject") -> Description:
    """``chart`` in words: a 40-character summary, a long text and a table.

    Reads current cell values, like :func:`render_chart`, and says how many of
    them are missing. Raises :class:`ChartError` for the same reasons.
    """
    from .science.chartsvg import chart_words

    words = chart_words(_shape(workbook, host_sheet, chart))
    if chart.kind in ("bar", "waterfall"):
        # These draw one value column. Say so when the source holds more.
        src = _Source(_load_grid(workbook, host_sheet, chart.source))
        extra = len(src.used()) - 1
        if src.row_names and extra > 0:
            drawn = src.heading(0) or "the first value column"
            note = (f"Only {drawn} is drawn. {extra} more value "
                    f"column{'s are' if extra > 1 else ' is'} left out.")
            words = Description(words.summary, f"{words.long}\n{note}", words.table)
    return words


# --- rendering -------------------------------------------------------------

def render_chart(workbook, host_sheet: str, chart: "ChartObject") -> str:
    """Render ``chart`` against current cell values; returns SVG text.

    Pure and uncached: call again after a recalc for a fresh picture. Raises
    :class:`ChartError` for an unknown kind, a missing sheet, or a dead/empty
    source range — callers that must never fail (a paint loop) catch it and
    draw their own placeholder.
    """
    from .science import chartsvg

    desc = _shape(workbook, host_sheet, chart)
    data = _drawable(desc, chart)
    kind = data["kind"]
    kw: Dict[str, Any] = {"title": data["title"],
                          "width": data["width"], "height": data["height"],
                          "description": desc}
    if kind == "line":
        return chartsvg.line_svg(data["series"], **kw)
    if kind in ("box", "violin", "ecdf"):
        return getattr(chartsvg, f"{kind}_svg")(data["series"], **kw)
    if kind == "scatter":
        return chartsvg.scatter_svg(data["points"], **kw)
    if kind == "histogram":
        return chartsvg.histogram_svg(data["values"],
                                      bins=desc.bins, **kw)
    if kind == "qq":
        return chartsvg.qq_svg(data["values"], **kw)
    if kind == "heatmap":
        return chartsvg.heatmap_svg(data["matrix"], data["labels"], **kw)
    if kind == "waterfall":
        return chartsvg.waterfall_svg(data["categories"], data["values"],
                                      total=desc.total, **kw)
    return chartsvg.bar_svg(data["categories"], data["values"], **kw)
