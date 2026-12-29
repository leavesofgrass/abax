"""Charts described in words: a summary, a long description and a data table.

A chart is a picture; this module says what the picture shows, for a screen
reader or a Braille display. Pure stdlib, and independent of any renderer.

Build a :class:`ChartDesc` with one of three builders, then call
:func:`describe`:

* :func:`from_chart_data` takes the dict from ``chartobj.chart_data``;
* :func:`from_rows` takes a grid of cell values;
* :func:`from_series` takes ``[(name, values)]`` or ``[(name, [(x, y), ...])]``.

:func:`describe` returns a :class:`Description`:

* ``summary``: one line, key fact first, aimed at a 40-cell Braille display;
* ``long``: one plain fact per line;
* ``table``: headers and rows holding only floats, ints, text and ``None``, so
  it can go straight to a table view, a CSV writer or ``json.dumps``.

Trend is the least-squares slope. Outliers follow the 1.5 IQR rule with the
same quartiles and fences as ``chartsvg.box_svg``. Missing values (blank, None,
NaN) and values that are not finite numbers are counted and said, never dropped
in silence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from typing import Any, Iterable, Optional, Sequence

from .stats import quantile

__all__ = ["SUMMARY_CELLS", "Axis", "ChartDesc", "Description", "Series", "Table",
           "Trend", "describe", "from_chart_data", "from_rows", "from_series",
           "outliers", "trend"]

SUMMARY_CELLS = 40      # the Braille line a summary is aimed at
_MAX_SERIES = 12        # series put into words; the table always has them all
_MAX_OUTLIERS = 5       # outliers named one by one, per series
_MIN_FIT = 0.1          # below this r squared, a slope is not called a trend

# kind -> (family, name in a sentence, one item, several items)
_KINDS = {
    "line": ("trend", "line chart", "line", "lines"),
    "scatter": ("trend", "scatter plot", "scatter", "series"),
    "sparkline": ("trend", "sparkline", "sparkline", "sparklines"),
    "bar": ("category", "bar chart", "bar", "bars"),
    "treemap": ("category", "treemap", "item", "items"),
    "sunburst": ("category", "sunburst chart", "item", "items"),
    "histogram": ("distribution", "histogram", "value", "values"),
    "box": ("distribution", "box plot", "value", "values"),
    "violin": ("distribution", "violin plot", "value", "values"),
    "qq": ("distribution", "normal Q-Q plot", "value", "values"),
    "ecdf": ("distribution", "cumulative plot", "value", "values"),
    "heatmap": ("grid", "heatmap", "cell", "cells"),
    "waterfall": ("steps", "waterfall", "step", "steps"),
}


# --- the model ---------------------------------------------------------------

@dataclass(frozen=True)
class Axis:
    """What an axis measures. Both parts are optional."""

    label: str = ""
    unit: str = ""


@dataclass(frozen=True)
class Series:
    """One named series. ``values`` keep whatever the cells held.

    ``xs`` holds a number or a label for each value; ``None`` means the values
    simply sit at positions 1, 2, 3 and so on.
    """

    name: str
    values: tuple
    xs: Optional[tuple] = None

    def __post_init__(self) -> None:
        if self.xs is not None and len(self.xs) != len(self.values):
            raise ValueError(f"series {self.name!r} has {len(self.values)} values "
                             f"but {len(self.xs)} x values")


@dataclass(frozen=True)
class ChartDesc:
    """Everything :func:`describe` needs to know about one chart.

    A heatmap has one series per column, with the row names as ``xs``.
    ``bins`` matters to a histogram and ``total`` to a waterfall.
    """

    kind: str
    title: str = ""
    series: tuple = ()
    x_axis: Axis = Axis()
    y_axis: Axis = Axis()
    bins: int = 10
    total: bool = True


@dataclass(frozen=True)
class Table:
    headers: tuple
    rows: tuple


@dataclass(frozen=True)
class Description:
    summary: str
    long: str
    table: Table


@dataclass(frozen=True)
class Trend:
    """``word`` is rising, falling, flat or no clear trend; ``fit`` is r squared."""

    word: str
    slope: float
    fit: float


# --- values ------------------------------------------------------------------

def _number(v: Any) -> Optional[float]:
    """A finite float, or None. Reads text the way ``chartobj`` does."""
    if v is None or isinstance(v, bool):
        return None
    try:
        if isinstance(v, str):
            f = float(v.replace(",", ""))
        elif isinstance(v, Real):
            f = float(v)
        else:
            return None
    except (ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def _is_missing(v: Any) -> bool:
    return (v is None or (isinstance(v, str) and not v.strip())
            or (isinstance(v, float) and math.isnan(v)))


def _cell(v: Any) -> Any:
    """A table cell: a finite number, None when missing, else its own text."""
    f = _number(v)
    if f is not None:
        return f
    if _is_missing(v):
        return None
    try:
        return str(v)
    except ValueError:      # an int past Python's digit limit
        return "too large"


def _finite(v: float) -> Optional[float]:
    return v if math.isfinite(v) else None


def _text(v: float, extra: int = 0) -> str:
    """A number as it should be heard: short, with no plus sign or padding.

    ``extra`` adds that many digits, for telling two close values apart.
    """
    if not math.isfinite(v):
        return "out of range"
    if v == 0:
        return "0"
    size = abs(v)
    if size >= 1e15 or size < 1e-3:
        mantissa, exponent = f"{v:.{3 + extra}e}".split("e")
        return f"{mantissa.rstrip('0').rstrip('.')}e{int(exponent)}"
    for scale, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if size >= scale:
            return f"{v / scale:.{4 + extra}g} {word}"
    if size >= 1000:
        whole = f"{v:,.{extra}f}" if size >= 10000 else f"{v:.{extra}f}"
        return whole.rstrip("0").rstrip(".") if extra else whole
    return f"{v:.{4 + extra}g}"


_MAX_EXTRA_DIGITS = 8


def _pair(a: float, b: float) -> tuple:
    """Two numbers in words. Different values gain digits until they read
    differently, so "low 100,000, high 100,000" is never said of a range."""
    for extra in range(_MAX_EXTRA_DIGITS + 1):
        texts = _text(a, extra), _text(b, extra)
        if a == b or texts[0] != texts[1]:
            break
    return texts


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


# --- statistics --------------------------------------------------------------

def _all_equal(values: Sequence[float]) -> bool:
    """True when the values differ by nothing more than float rounding."""
    return math.isclose(min(values), max(values), rel_tol=1e-12)


def trend(xs: Sequence[float], ys: Sequence[float]) -> Optional[Trend]:
    """Least-squares trend of finite ``ys`` over ``xs``.

    ``None`` when no line can be fitted: fewer than two points, or one x only.
    """
    n = len(ys)
    if n < 2 or _all_equal(xs):
        return None
    if _all_equal(ys):
        return Trend("flat", 0.0, 1.0)
    # Scaled to magnitude 1, so that huge or tiny data cannot overflow.
    x_scale, y_scale = max(map(abs, xs)), max(map(abs, ys))
    u = [x / x_scale for x in xs]
    w = [y / y_scale for y in ys]
    u_mean, w_mean = math.fsum(u) / n, math.fsum(w) / n
    sxx = math.fsum((a - u_mean) ** 2 for a in u)
    syy = math.fsum((b - w_mean) ** 2 for b in w)
    sxy = math.fsum((a - u_mean) * (b - w_mean) for a, b in zip(u, w))
    if sxx == 0 or syy == 0:
        return None
    slope = sxy / sxx
    fit = min(1.0, slope * sxy / syy)
    if fit < _MIN_FIT:
        word = "no clear trend"
    else:
        word = "rising" if slope > 0 else "falling"
    return Trend(word, slope * (y_scale / x_scale), fit)


def outliers(values: Sequence[float]) -> list:
    """Indexes of the values beyond 1.5 IQR of the quartiles."""
    if len(values) < 2 or _all_equal(values):
        return []
    scale = max(map(abs, values))
    scaled = [v / scale for v in values]
    q1, q3 = quantile(scaled, 0.25), quantile(scaled, 0.75)
    # The slack keeps float rounding from turning equal values into outliers.
    reach = 1.5 * (q3 - q1) + 1e-12
    return [i for i, v in enumerate(scaled) if v < q1 - reach or v > q3 + reach]


# --- one series, read once ---------------------------------------------------

class _Points:
    """The plottable points of a series, and a count of everything else."""

    def __init__(self, series: Series, index: int, x_name: str) -> None:
        self.name = series.name.strip() or f"Series {index + 1}"
        self.x_name = x_name or "x"
        xs = series.xs
        self.numeric_x = (
            xs is not None and any(not isinstance(x, str) and _number(x) is not None
                                   for x in xs)
            and all(_is_missing(x) or (not isinstance(x, str) and _number(x) is not None)
                    for x in xs))
        self.positions = xs is None
        self.xs: list = []
        self.ys: list = []
        self.places: list = []
        self.missing = self.unusable = self.no_x = 0
        for i, v in enumerate(series.values):
            y = _number(v)
            if y is None:
                if _is_missing(v):
                    self.missing += 1
                else:
                    self.unusable += 1
                continue
            x: Any = i + 1
            place = f"position {i + 1}"
            if self.numeric_x:
                x = _number(xs[i])
                if x is None:
                    self.no_x += 1
                    continue
                place = f"{self.x_name} {_text(x)}"
            elif xs is not None and not _is_missing(xs[i]):
                place = str(xs[i]).strip()
            self.xs.append(float(x))
            self.ys.append(y)
            self.places.append(place)
        self.trend = trend(self.xs, self.ys)
        self.outliers = outliers(self.ys)
        self.flat = bool(self.ys) and _all_equal(self.ys)
        self.low = min(range(len(self.ys)), key=self.ys.__getitem__, default=0)
        self.high = max(range(len(self.ys)), key=self.ys.__getitem__, default=0)

    @property
    def word(self) -> str:
        return self.trend.word if self.trend else "no clear trend"


def _named(name: str, v: float) -> str:
    """``East 90``, but ``90 at 2020`` so two numbers never run together."""
    return f"{_text(v)} at {name}" if name[-1:].isdigit() else f"{name} {_text(v)}"


# --- the summary -------------------------------------------------------------

def _pick(*candidates: str) -> str:
    """The first candidate that fits the Braille line, else the shortest."""
    return next((c for c in candidates if len(c) <= SUMMARY_CELLS),
                min(candidates, key=len))


def _extend(text: str, *extras: str) -> str:
    """Append each extra fact that still fits."""
    for extra in extras:
        if extra and len(text) + 2 + len(extra) <= SUMMARY_CELLS:
            text += f", {extra}"
    return text


def _low_high(ys: Sequence[float], unit: str) -> tuple:
    """The value range in words, with its unit and then without."""
    if _all_equal(ys):
        base = f"all {_text(ys[0])}"
    else:
        low, high = _pair(min(ys), max(ys))
        base = f"low {low}, high {high}"
    return (f"{base} {unit}", base) if unit else (base,)


def _summary(chart: ChartDesc, pts: list) -> str:
    family, name, one, many = _kind(chart.kind)
    full = [p for p in pts if p.ys]
    ys = [y for p in full for y in p.ys]
    if not ys:
        return _pick(f"No data, {name}", "No data")
    ranges = _low_high(ys, chart.y_axis.unit.strip())
    n_out = sum(len(p.outliers) for p in full)
    out = _count(n_out, "outlier", "outliers") if n_out else ""

    if family == "steps":
        steps = _count(len(ys), one, many)
        return _pick(f"Waterfall, {steps}, ends at {_text(_running(ys)[-1])}",
                     f"Waterfall, {steps}")
    if family == "grid":
        size = f"{max(len(s.values) for s in chart.series)} by {len(chart.series)} heatmap"
        return _pick(*(f"{size}, {r}" for r in ranges), size)
    if family == "category":
        return _category_summary(full, ys, ranges, name, one, many)
    if len(ys) == 1:
        noun = "value" if family == "distribution" else "point"
        return _pick(f"One {noun}, {_text(ys[0])}, {name}", f"One {noun}, {_text(ys[0])}")
    if family == "distribution":
        if len(pts) > 1:
            lead = f"{_capital(name)}, {len(pts)} series"
            medians = [(quantile(p.ys, 0.5), p.name) for p in full]
            best = max(medians, key=lambda m: m[0])
            return _pick(f"{lead}, highest median {_named(best[1], best[0])}",
                         *(f"{lead}, {r}" for r in ranges), lead)
        lead = _capital(name)
        if _all_equal(ys):
            return _extend(_pick(*(f"{lead}, {r}" for r in ranges)),
                           _count(len(ys), one, many))
        lead += f", median {_text(quantile(ys, 0.5))}"
        return _extend(_pick(*(f"{lead}, {r}" for r in ranges), lead),
                       out, _count(len(ys), one, many))

    # Trend charts.
    if len(pts) > 1:
        lead = f"{len(pts)} {many}"
        words = [p.word if p.ys else "empty" for p in pts]
        counts = [f"{words.count(w)} {said}" for w, said in (
            ("rising", "rising"), ("falling", "falling"), ("flat", "flat"),
            ("no clear trend", "unclear"), ("empty", "empty")) if w in words]
        return _pick(", ".join([lead, *counts]), *(f"{lead}, {r}" for r in ranges), lead)
    word = full[0].word
    lead = f"No clear trend, {one}" if word == "no clear trend" else f"{_capital(word)} {one}"
    return _extend(_pick(*(f"{lead}, {r}" for r in ranges), lead),
                   out, _count(len(ys), "point", "points"))


def _category_summary(full: list, ys: list, ranges: tuple, name: str,
                      one: str, many: str) -> str:
    if len(full) > 1:
        lead = f"{_capital(name)}, {len(full)} series"
        return _pick(*(f"{lead}, {r}" for r in ranges), lead)
    p = full[0]
    lead = _count(len(ys), one, many)
    if len(ys) == 1:
        return _pick(f"{lead}, {_named(p.places[0], ys[0])}", f"{lead}, {_text(ys[0])}")
    if p.flat:
        return _pick(*(f"{lead}, {r}" for r in ranges), lead)
    high = f"{lead}, highest {_named(p.places[p.high], p.ys[p.high])}"
    low = f"lowest {_named(p.places[p.low], p.ys[p.low])}"
    return _pick(f"{high}, {low}", high, *(f"{lead}, {r}" for r in ranges), lead)


# --- the long description ----------------------------------------------------

def _long(chart: ChartDesc, pts: list) -> str:
    family, name, one, many = _kind(chart.kind)
    lines = []
    title = chart.title.strip()
    if title:
        lines.append(title if title[-1] in ".!?" else f"{title}.")
    total = sum(len(p.ys) for p in pts)
    if not total:
        lines.append(f"{_capital(name)}.")
    elif family == "grid":
        rows = max(len(s.values) for s in chart.series)
        lines.append(f"Heatmap, {_count(rows, 'row', 'rows')}, "
                     f"{_count(len(pts), 'column', 'columns')}.")
    else:
        if family == "trend":
            one, many = "point", "points"
        lines.append(f"{_capital(name)}, {len(pts)} series, {_count(total, one, many)}"
                     f"{' in all' if len(pts) > 1 else ''}.")
    for side, axis in (("X", chart.x_axis), ("Y", chart.y_axis)):
        parts = [t for t in (axis.label.strip(),
                             f"in {axis.unit.strip()}" if axis.unit.strip() else "") if t]
        if parts:
            lines.append(f"{side} axis: {', '.join(parts)}.")

    if not total:
        lines.append("No data to plot.")
    elif family == "grid":
        lines += _grid_lines(pts)
    else:
        tell = {"trend": _trend_lines, "category": _category_lines,
                "distribution": _distribution_lines, "steps": _step_lines}[family]
        for p in pts[:_MAX_SERIES]:
            lines += tell(p) if p.ys else [f"{p.name}: no data."]
        more = len(pts) - _MAX_SERIES
        if more > 0:
            lines.append(f"{more} more series {'is' if more == 1 else 'are'} in the table.")

    for n, one_text, many_text in (
            (sum(p.missing for p in pts), "value is missing", "values are missing"),
            (sum(p.unusable for p in pts), "value is not a finite number",
             "values are not finite numbers"),
            (sum(p.no_x for p in pts), "point has no x value", "points have no x value")):
        if n:
            lines.append(f"{_count(n, one_text, many_text)}.")
    return "\n".join(lines)


def _trend_words(p: _Points) -> str:
    if p.trend is None or p.word in ("flat", "no clear trend"):
        return p.word
    step = f"for each 1 of {p.x_name}" if p.numeric_x else "per step"
    return f"{p.word}, about {_text(abs(p.trend.slope))} {step}"


def _low_high_line(p: _Points) -> str:
    low, high = _pair(p.ys[p.low], p.ys[p.high])
    return f"Low {low} at {p.places[p.low]}, high {high} at {p.places[p.high]}."


def _outlier_lines(p: _Points, with_place: bool = True) -> list:
    if not p.outliers:
        return []
    named = [_text(p.ys[i]) + (f" at {p.places[i]}" if with_place else "")
             for i in p.outliers[:_MAX_OUTLIERS]]
    more = len(p.outliers) - len(named)
    if more:
        named.append(f"and {more} more")
    return [f"{_count(len(p.outliers), 'outlier', 'outliers')}: {', '.join(named)}."]


def _trend_lines(p: _Points) -> list:
    if len(p.ys) == 1:
        return [f"{p.name}: one point, {_text(p.ys[0])} at {p.places[0]}."]
    if p.flat:
        return [f"{p.name}: flat, all {_text(p.ys[0])}."]
    lines = [f"{p.name}: {_trend_words(p)}."]
    if p.trend is not None:
        lines.append(f"The trend line fits {p.trend.fit * 100:.0f} percent of the variation.")
    lines.append(_low_high_line(p))
    # "Starts" and "ends" mean something only when x runs one way.
    if all(a < b for a, b in zip(p.xs, p.xs[1:])):
        first, last = _pair(p.ys[0], p.ys[-1])
        lines.append(f"Starts at {first}, ends at {last}.")
    return lines + _outlier_lines(p)


def _category_lines(p: _Points) -> list:
    if len(p.ys) == 1:
        return [f"{p.name}: {_text(p.ys[0])} at {p.places[0]}."]
    if p.flat:
        return [f"{p.name}: all {_text(p.ys[0])}."]
    lines = [f"{p.name}: average {_text(_mean(p.ys))}.", _low_high_line(p)]
    if len(p.ys) > 2:
        lines.append(f"From first to last: {_trend_words(p)}.")
    return lines + _outlier_lines(p)


def _distribution_lines(p: _Points) -> list:
    count = _count(len(p.ys), "value", "values")
    if p.flat:
        return [f"{p.name}: {count}, all {_text(p.ys[0])}."]
    q1, median, q3 = (quantile(p.ys, q) for q in (0.25, 0.5, 0.75))
    q1_text, q3_text = _pair(q1, q3)
    low, high = _pair(p.ys[p.low], p.ys[p.high])
    return [f"{p.name}: {count}, median {_text(median)}.",
            f"The middle half runs from {q1_text} to {q3_text}.",
            f"Low {low}, high {high}.",
            *_outlier_lines(p, with_place=False)]


def _step_lines(p: _Points) -> list:
    lines = [f"{p.name}: ends at {_text(_running(p.ys)[-1])}."]
    if p.ys[p.high] > 0:
        lines.append(f"Largest rise {_text(p.ys[p.high])} at {p.places[p.high]}.")
    if p.ys[p.low] < 0:
        lines.append(f"Largest fall {_text(-p.ys[p.low])} at {p.places[p.low]}.")
    return lines


def _grid_lines(pts: list) -> list:
    cells = [(y, place, p.name) for p in pts for y, place in zip(p.ys, p.places)]
    low = min(cells, key=lambda c: c[0])
    high = max(cells, key=lambda c: c[0])
    if _all_equal([c[0] for c in cells]):
        return [f"All cells are {_text(low[0])}."]
    low_text, high_text = _pair(low[0], high[0])
    return [f"High {high_text} in {high[1]}, {high[2]}.",
            f"Low {low_text} in {low[1]}, {low[2]}."]


def _mean(ys: Sequence[float]) -> float:
    scale = max(map(abs, ys)) or 1.0
    return math.fsum(y / scale for y in ys) / len(ys) * scale


def _running(changes: Iterable[float]) -> list:
    out, total = [], 0.0
    for change in changes:
        total += change
        out.append(total)
    return out


# --- the table ---------------------------------------------------------------

def _header(axis: Axis, fallback: str) -> str:
    label, unit = axis.label.strip() or fallback, axis.unit.strip()
    return f"{label} ({unit})" if unit else label


def _table(chart: ChartDesc, pts: list) -> Table:
    family = _kind(chart.kind)[0]
    if family == "distribution":
        if chart.kind.strip().lower() == "histogram" and len(pts) == 1:
            return _bin_table(pts[0].ys, chart.bins)
        return _quartile_table(pts)
    if family == "steps" and len(chart.series) == 1:
        return _step_table(chart, chart.series[0])
    if family == "grid":
        # A grid's rows run down the side: their name is the Y axis label.
        rows = ChartDesc(chart.kind, chart.title, chart.series,
                         Axis(chart.y_axis.label), chart.y_axis, chart.bins, chart.total)
        return _data_table(rows, pts, "Row")
    return _data_table(chart, pts, "")


def _x_cells(s: Series) -> list:
    if s.xs is None:
        return list(range(1, len(s.values) + 1))
    # Labels stay text even when they look like numbers.
    return [x if isinstance(x, str) else _cell(x) for x in s.xs]


def _data_table(chart: ChartDesc, pts: list, x_name: str) -> Table:
    columns = [_x_cells(s) for s in chart.series]
    longest = max(columns, key=len, default=[])
    if not x_name:
        if any(p.numeric_x for p in pts):
            x_name = "X"
        else:
            x_name = "Position" if all(p.positions for p in pts) else "Category"
    x_header = _header(chart.x_axis, x_name)
    if all(col == longest[:len(col)] for col in columns):
        unit = Axis(unit=chart.y_axis.unit)
        return Table(
            (x_header, *(_header(unit, p.name) for p in pts)),
            tuple((x, *(_cell(s.values[i]) if i < len(s.values) else None
                        for s in chart.series))
                  for i, x in enumerate(longest)))
    return Table(("Series", x_header, _header(chart.y_axis, "Y")),
                 tuple((p.name, x, _cell(v))
                       for p, s, col in zip(pts, chart.series, columns)
                       for x, v in zip(col, s.values)))


def _bin_table(ys: Sequence[float], bins: int) -> Table:
    """The same equal-width bins that ``chartsvg.histogram_svg`` draws."""
    headers = ("From", "To", "Count")
    if not ys:
        return Table(headers, ())
    # Shrink only data so wide that its range would overflow.
    k = 1.0 if math.isfinite(max(ys) - min(ys)) else 4.0
    vals = [y / k for y in ys]
    lo, hi = min(vals), max(vals)
    if lo == hi:
        half = abs(lo) * 0.5 or 1.0
        lo, hi = lo - half, hi + half
    span = hi - lo
    counts = [0] * bins
    for v in vals:
        counts[min(bins - 1, int((v - lo) / span * bins))] += 1
    edges = [(lo + span * i / bins) * k for i in range(bins)] + [hi * k]
    return Table(headers, tuple((_finite(edges[i]), _finite(edges[i + 1]), c)
                                for i, c in enumerate(counts)))


def _quartile_table(pts: list) -> Table:
    rows = []
    for p in pts:
        five = ([quantile(p.ys, q) for q in (0.0, 0.25, 0.5, 0.75, 1.0)]
                if p.ys else [None] * 5)
        rows.append((p.name, len(p.ys), *five, len(p.outliers)))
    return Table(("Series", "Count", "Lowest", "Lower quartile", "Median",
                  "Upper quartile", "Highest", "Outliers"), tuple(rows))


def _step_table(chart: ChartDesc, s: Series) -> Table:
    running = _running(_number(v) or 0.0 for v in s.values)
    rows = [(x, _cell(v), _finite(r)) for x, v, r in zip(_x_cells(s), s.values, running)]
    if chart.total and rows:
        rows.append(("Total", None, _finite(running[-1])))
    return Table((_header(chart.x_axis, "Step"),
                  _header(Axis(unit=chart.y_axis.unit), "Change"), "Running total"),
                 tuple(rows))


# --- describing --------------------------------------------------------------

def _kind(kind: str) -> tuple:
    """Family and names for ``kind``; an unknown kind reads as a trend chart."""
    key = kind.strip().lower()
    return _KINDS.get(key) or ("trend", f"{key} chart".strip(), key or "chart", "series")


def describe(chart: ChartDesc) -> Description:
    """Put ``chart`` into words and a table. Never raises on odd data."""
    x_name = chart.x_axis.label.strip()
    pts = [_Points(s, i, x_name) for i, s in enumerate(chart.series)]
    return Description(_summary(chart, pts), _long(chart, pts), _table(chart, pts))


# --- builders ----------------------------------------------------------------

def _bins(value: Any) -> int:
    n = _number(value)
    return 10 if n is None else max(1, int(n))


def _is_pair(v: Any) -> bool:
    return isinstance(v, (tuple, list)) and len(v) == 2


def from_series(series: Iterable, *, kind: str = "line", title: str = "",
                x_axis: Axis = Axis(), y_axis: Axis = Axis(),
                bins: Any = 10, total: bool = True) -> ChartDesc:
    """From ``[(name, values)]``; each value may instead be an ``(x, y)`` pair."""
    built = []
    for item in series:
        if not isinstance(item, Series):
            name, values = item
            values = tuple(values)
            if values and all(map(_is_pair, values)):
                item = Series(str(name), tuple(y for _x, y in values),
                              tuple(x for x, _y in values))
            else:
                item = Series(str(name), values)
        built.append(item)
    return ChartDesc(kind, title, tuple(built), x_axis, y_axis, _bins(bins), bool(total))


def from_rows(rows: Iterable[Sequence], *, kind: str = "bar", title: str = "",
              x_axis: Axis = Axis(), y_axis: Axis = Axis(),
              first_col_x: Optional[bool] = None,
              bins: Any = 10, total: bool = True) -> ChartDesc:
    """From a grid of cell values, one series per column.

    A first row with text and no numbers is a header. ``first_col_x`` says
    whether the first of several columns holds the x values or labels; left at
    ``None``, it does when it holds text, and always for a scatter plot.
    """
    grid = [list(row) for row in rows]
    header: list = []
    if len(grid) > 1:
        texts = [v for v in grid[0] if not _is_missing(v)]
        if texts and all(_number(v) is None for v in texts):
            header, grid = grid[0], grid[1:]
    width = max(map(len, grid), default=0)
    columns = [tuple(row[c] if c < len(row) else None for row in grid)
               for c in range(width)]
    names = [str(header[c]) if c < len(header) and not _is_missing(header[c]) else ""
             for c in range(width)]
    if first_col_x is None:
        first_col_x = kind.strip().lower() == "scatter" or any(
            _number(v) is None and not _is_missing(v) for v in (columns or [()])[0])
    xs = None
    if first_col_x and width > 1:
        xs = columns.pop(0)
        label = names.pop(0)
        if not x_axis.label.strip():
            x_axis = Axis(label, x_axis.unit)
    return ChartDesc(kind, title, tuple(Series(n, c, xs) for n, c in zip(names, columns)),
                     x_axis, y_axis, _bins(bins), bool(total))


def from_chart_data(data: dict, *, x_axis: Axis = Axis(),
                    y_axis: Axis = Axis()) -> ChartDesc:
    """From the dict that ``chartobj.chart_data`` returns.

    Raises ValueError when the dict holds none of that function's data shapes.
    """
    kind = str(data.get("kind", ""))
    options = {"kind": kind, "title": str(data.get("title") or ""),
               "x_axis": x_axis, "y_axis": y_axis,
               "bins": data.get("bins", 10), "total": data.get("total", True)}
    if "matrix" in data:
        return from_series(_matrix_series(data["matrix"], data.get("labels")), **options)
    if "categories" in data:
        values = tuple(data.get("values", ()))
        cats = tuple(map(str, data["categories"]))[:len(values)]
        cats += ("",) * (len(values) - len(cats))
        return from_series([Series("", values, cats)], **options)
    if "points" in data:
        return from_series([("", data["points"])], **options)
    if "series" in data:
        chart = from_series(data["series"], **options)
        # Untold x values arrive numbered from 1; those are plain positions.
        plain = tuple(
            Series(s.name, s.values)
            if s.xs is not None and list(s.xs) == list(range(1, len(s.values) + 1)) else s
            for s in chart.series)
        return ChartDesc(chart.kind, chart.title, plain, x_axis, y_axis,
                         chart.bins, chart.total)
    if "values" in data:
        return from_series([("", data["values"])], **options)
    raise ValueError(f"no chart data to describe for kind {kind!r}")


def _matrix_series(matrix: Sequence[Sequence], labels: Optional[Sequence]) -> list:
    """One series per heatmap column, with the row names as x."""
    names = [str(v) for v in labels or ()]
    n_rows, n_cols = len(matrix), max(map(len, matrix), default=0)
    rows = names if len(names) == n_rows else [f"Row {i + 1}" for i in range(n_rows)]
    cols = names if len(names) == n_cols else [f"Column {i + 1}" for i in range(n_cols)]
    return [Series(cols[c], tuple(r[c] if c < len(r) else None for r in matrix),
                   tuple(rows))
            for c in range(n_cols)]
