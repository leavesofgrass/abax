"""Standalone Cartesian SVG chart generators — pure stdlib.

Each public function is a pure function that returns a complete ``<svg …>…</svg>``
string: a bordered plot area, X and Y axes with tick marks plus numeric tick
labels, an optional title, and (for :func:`line_svg`) a legend. Colours are hex,
all inserted text is escaped. Companion to :mod:`abax.core.science.antenna`'s
``polar_svg`` — same standalone, exportable style, but Cartesian.

Every chart can be read without seeing it. The root ``<svg>`` carries the
40-character summary as its title and the long description from
:mod:`abax.core.science.chartdesc`. Each function describes its own data, or
takes ``description``, a :class:`~abax.core.science.chartdesc.ChartDesc` that
knows more (axis labels, units, values missing from the source).

Color is never the only signal: overlaid series also differ by dash pattern,
and past six series by marker shape.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace

from .chartdesc import Axis, ChartDesc, Description, _text, describe, from_chart_data
from .svgaccess import make_accessible

# Blue, orange and dark gray first, then a second shade of each. No red and no
# green, so the common kinds of color blindness still tell neighbors apart.
_PALETTE = ("#1565c0", "#c96a00", "#424242", "#4a90d9", "#8a4b00", "#7a7a7a")
_DASHES = ("", "8,4", "2,3", "10,3,2,3", "16,5", "5,2,1,2,1,2")
_MARKERS = ("", "circle", "square", "triangle", "diamond", "cross")
_MAX_MARKS = 12         # markers drawn along one series
_TICKS = 5

# What XML 1.0 cannot hold, even escaped.
_NOT_XML = re.compile(r"[^\t\n\r\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]")


def _svg_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def finish_svg(parts: list, summary: str, long: str) -> str:
    """Close the root element and give it its spoken title and description."""
    svg, summary, long = (_NOT_XML.sub("", t)
                          for t in ("\n".join([*parts, "</svg>"]), summary, long))
    return make_accessible(svg, " ".join(summary.split()), long)


def chart_words(chart: ChartDesc) -> Description:
    """:func:`describe`, with the right unit on the values.

    Along the Y axis of a histogram, a cumulative plot or a heatmap run counts
    or rows, not the values, so its unit must not be read out after a value.
    The first two have the values along X.
    """
    d = describe(chart)
    kind = chart.kind.strip().lower()
    if kind not in ("histogram", "ecdf", "heatmap"):
        return d
    unit = "" if kind == "heatmap" else chart.x_axis.unit
    values = describe(replace(chart, y_axis=Axis(chart.y_axis.label, unit)))
    return Description(values.summary, d.long, values.table)


def _finish(parts: list, chart: ChartDesc, *more: str) -> str:
    """:func:`finish_svg` with ``chart`` in words, plus any ``more`` lines."""
    d = chart_words(chart)
    return finish_svg(parts, d.summary, "\n".join([d.long, *more]))


def _ink(color: str) -> str:
    """Black or white, whichever is readable on ``color``."""
    lum = 0.0
    for i, weight in ((1, 0.2126), (3, 0.7152), (5, 0.0722)):
        c = int(color[i:i + 2], 16) / 255
        lum += weight * (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return "white" if 1.05 / (lum + 0.05) >= 4.5 else "black"


def _stroke(i: int) -> str:
    """The stroke attributes of series ``i``: its color and its dashes."""
    dash = _DASHES[i % len(_DASHES)]
    return (f'stroke="{_PALETTE[i % len(_PALETTE)]}"'
            + (f' stroke-dasharray="{dash}"' if dash else ""))


def _marker_path(shape: str, x: float, y: float, r: float = 4.0) -> str:
    if shape == "circle":
        return (f"M{x - r:.2f} {y:.2f} a{r} {r} 0 1 0 {2 * r} 0 "
                f"a{r} {r} 0 1 0 {-2 * r} 0 Z")
    w = r / 3
    corners = {
        "square": ((-r, -r), (r, -r), (r, r), (-r, r)),
        "triangle": ((0, -r), (r, r), (-r, r)),
        "diamond": ((0, -r - 1), (r + 1, 0), (0, r + 1), (-r - 1, 0)),
        "cross": ((-w, -r), (w, -r), (w, -w), (r, -w), (r, w), (w, w),
                  (w, r), (-w, r), (-w, w), (-r, w), (-r, -w), (-w, -w)),
    }[shape]
    return "M" + " L".join(f"{x + dx:.2f} {y + dy:.2f}" for dx, dy in corners) + " Z"


def _curve(parts: list, i: int, d: str, points: list) -> None:
    """Draw series ``i`` as path ``d``, with its marker along ``points``."""
    parts.append(f'<path d="{d}" fill="none" {_stroke(i)} stroke-width="2" '
                 f'data-series="{i}"/>')
    shape = _MARKERS[i // len(_DASHES) % len(_MARKERS)]
    if shape:
        step = math.ceil(len(points) / _MAX_MARKS)
        marks = " ".join(_marker_path(shape, x, y) for x, y in points[::step])
        parts.append(f'<path d="{marks}" fill="{_PALETTE[i % len(_PALETTE)]}" '
                     f'data-series="{i}" data-marker="{shape}"/>')


def _fmt(v: float) -> str:
    """Compact numeric label (drops a trailing ``.0``)."""
    if v == 0:
        return "0"
    if abs(v) >= 1000 or abs(v) < 1e-3:
        s = f"{v:.3g}"
    else:
        s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s


def _nice_range(lo: float, hi: float) -> tuple[float, float]:
    """Pad a degenerate range so axes always have extent."""
    if not math.isfinite(lo) or not math.isfinite(hi):
        return 0.0, 1.0
    if lo == hi:
        pad = abs(lo) * 0.5 or 1.0
        return lo - pad, hi + pad
    return lo, hi


def _ticks(lo: float, hi: float, n: int = _TICKS) -> list:
    if n < 2:
        n = 2
    return [lo + (hi - lo) * i / (n - 1) for i in range(n)]


def _axis_text(axis: Axis) -> str:
    label, unit = axis.label.strip(), axis.unit.strip()
    return f"{label} ({unit})" if label and unit else label or unit


def _frame(width, height, margin_l, margin_r, margin_t, margin_b, title, chart):
    """Return (parts, plot geometry) with background, border and title drawn,
    and the names of ``chart``'s axes when it has any."""
    px0 = margin_l
    py0 = margin_t
    pw = width - margin_l - margin_r
    ph = height - margin_t - margin_b
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
        f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{ph:.1f}" '
        'fill="none" stroke="#333333" stroke-width="1"/>',
    ]
    if title:
        parts.append(
            f'<text x="{width / 2.0:.1f}" y="16" text-anchor="middle" '
            f'font-family="sans-serif" font-size="13" '
            f'font-weight="bold">{_svg_escape(title)}</text>')
    x_text, y_text = _axis_text(chart.x_axis), _axis_text(chart.y_axis)
    if x_text:
        parts.append(
            f'<text x="{px0 + pw / 2.0:.1f}" y="{height - 3}" text-anchor="middle" '
            f'font-family="sans-serif" font-size="10" '
            f'fill="#333333">{_svg_escape(x_text)}</text>')
    if y_text:
        mid = py0 + ph / 2.0
        parts.append(
            f'<text x="9" y="{mid:.1f}" transform="rotate(-90 9 {mid:.1f})" '
            f'text-anchor="middle" font-family="sans-serif" font-size="10" '
            f'fill="#333333">{_svg_escape(y_text)}</text>')
    return parts, (px0, py0, pw, ph)


def _axes(parts, geom, xlo, xhi, ylo, yhi, x_labels=None):
    """Draw X and Y axis tick marks plus numeric labels.

    ``x_labels`` (optional) overrides the numeric X tick labels with category
    strings placed at evenly-spaced positions across the plot.
    """
    px0, py0, pw, ph = geom
    py1 = py0 + ph
    px1 = px0 + pw

    # Y axis: horizontal ticks with numeric labels on the left.
    for ty in _ticks(ylo, yhi):
        frac = 0.0 if yhi == ylo else (ty - ylo) / (yhi - ylo)
        y = py1 - frac * ph
        parts.append(f'<line x1="{px0 - 4:.1f}" y1="{y:.1f}" x2="{px0:.1f}" '
                     f'y2="{y:.1f}" stroke="#333333" stroke-width="1"/>')
        parts.append(
            f'<text x="{px0 - 6:.1f}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-family="sans-serif" font-size="10" '
            f'fill="#333333">{_svg_escape(_fmt(ty))}</text>')

    # X axis: vertical ticks with labels underneath.
    if x_labels is not None:
        n = len(x_labels)
        for i, lab in enumerate(x_labels):
            x = px0 + pw * (i + 0.5) / n if n else px0
            parts.append(f'<line x1="{x:.1f}" y1="{py1:.1f}" x2="{x:.1f}" '
                         f'y2="{py1 + 4:.1f}" stroke="#333333" stroke-width="1"/>')
            parts.append(
                f'<text x="{x:.1f}" y="{py1 + 15:.1f}" text-anchor="middle" '
                f'font-family="sans-serif" font-size="10" '
                f'fill="#333333">{_svg_escape(str(lab))}</text>')
    else:
        for tx in _ticks(xlo, xhi):
            frac = 0.0 if xhi == xlo else (tx - xlo) / (xhi - xlo)
            x = px0 + frac * pw
            parts.append(f'<line x1="{x:.1f}" y1="{py1:.1f}" x2="{x:.1f}" '
                         f'y2="{py1 + 4:.1f}" stroke="#333333" stroke-width="1"/>')
            parts.append(
                f'<text x="{x:.1f}" y="{py1 + 15:.1f}" text-anchor="middle" '
                f'font-family="sans-serif" font-size="10" '
                f'fill="#333333">{_svg_escape(_fmt(tx))}</text>')
    return px0, py0, pw, ph, px1, py1


def _legend(parts, geom, names):
    """Draw a small legend (line sample + name) in the top-right of the plot."""
    px0, py0, pw, ph = geom
    x = px0 + pw - 8
    y = py0 + 12
    for i, name in enumerate(map(str, names)):
        # Right-anchored text with a sample of the series' own line to its left.
        parts.append(
            f'<text x="{x:.1f}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-family="sans-serif" font-size="10" '
            f'fill="#333333">{_svg_escape(name)}</text>')
        x1 = max(px0 + 2, x - 6 * len(name) - 36)
        parts.append(f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x1 + 30:.1f}" '
                     f'y2="{y:.1f}" {_stroke(i)} stroke-width="2" data-legend="{i}"/>')
        shape = _MARKERS[i // len(_DASHES) % len(_MARKERS)]
        if shape:
            parts.append(f'<path d="{_marker_path(shape, x1 + 15, y)}" '
                         f'fill="{_PALETTE[i % len(_PALETTE)]}" data-legend="{i}"/>')
        y += 14
    return parts


def line_svg(series, *, title: str = "", width: int = 480, height: int = 320,
             description: ChartDesc | None = None) -> str:
    """Overlaid line chart of one or more named series (pure stdlib SVG).

    ``series`` is ``[(name, points)]`` where ``points`` is ``[(x, y), …]``. Each
    series has its own colour and dash pattern, with a matching legend entry.
    """
    if description is None:
        description = from_chart_data({"kind": "line", "title": title, "series": series})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 30
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    xs = [x for _n, pts in series for x, _y in pts]
    ys = [y for _n, pts in series for _x, y in pts]
    if xs and ys:
        xlo, xhi = _nice_range(min(xs), max(xs))
        ylo, yhi = _nice_range(min(ys), max(ys))
    else:
        xlo, xhi, ylo, yhi = 0.0, 1.0, 0.0, 1.0
    _axes(parts, geom, xlo, xhi, ylo, yhi)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sx(x):
        return px0 if xhi == xlo else px0 + (x - xlo) / (xhi - xlo) * pw

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    for i, (_name, pts) in enumerate(series):
        if pts:
            at = [(sx(x), sy(y)) for x, y in pts]
            d = " ".join(f'{"M" if j == 0 else "L"}{x:.2f} {y:.2f}'
                         for j, (x, y) in enumerate(at))
            _curve(parts, i, d, at)
    _legend(parts, geom, [name for name, _pts in series])

    return _finish(parts, description)


def bar_svg(categories, values, *, title: str = "", width: int = 480,
            height: int = 320, description: ChartDesc | None = None) -> str:
    """Vertical bar chart; ``categories`` label the X axis, ``values`` the bar heights."""
    if description is None:
        description = from_chart_data({"kind": "bar", "title": title,
                                       "categories": categories, "values": values})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 32
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    n = len(categories)
    vals = list(values)
    if vals:
        ylo = min(0.0, min(vals))
        yhi = max(0.0, max(vals))
        ylo, yhi = _nice_range(ylo, yhi)
    else:
        ylo, yhi = 0.0, 1.0
    _axes(parts, geom, 0.0, max(1, n), ylo, yhi, x_labels=categories)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    y_zero = sy(0.0)
    if n:
        slot = pw / n
        bw = slot * 0.6
        for i, v in enumerate(vals):
            cx = px0 + slot * (i + 0.5)
            yv = sy(v)
            top = min(yv, y_zero)
            bh = abs(yv - y_zero)
            parts.append(f'<rect x="{cx - bw / 2.0:.2f}" y="{top:.2f}" '
                         f'width="{bw:.2f}" height="{bh:.2f}" '
                         f'fill="{_PALETTE[0]}" stroke="#0d3c78" stroke-width="1"/>')

    return _finish(parts, description)


def scatter_svg(points, *, title: str = "", width: int = 480,
                height: int = 320, description: ChartDesc | None = None) -> str:
    """Scatter plot of ``[(x, y), …]`` drawn as small circles."""
    if description is None:
        description = from_chart_data({"kind": "scatter", "title": title, "points": points})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 30
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    xs = [x for x, _y in points]
    ys = [y for _x, y in points]
    if xs and ys:
        xlo, xhi = _nice_range(min(xs), max(xs))
        ylo, yhi = _nice_range(min(ys), max(ys))
    else:
        xlo, xhi, ylo, yhi = 0.0, 1.0, 0.0, 1.0
    _axes(parts, geom, xlo, xhi, ylo, yhi)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sx(x):
        return px0 if xhi == xlo else px0 + (x - xlo) / (xhi - xlo) * pw

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    for x, y in points:
        parts.append(f'<circle cx="{sx(x):.2f}" cy="{sy(y):.2f}" r="3" '
                     f'fill="{_PALETTE[0]}" fill-opacity="0.75" '
                     'stroke="#0d3c78" stroke-width="0.5"/>')

    return _finish(parts, description)


def histogram_svg(values, *, bins: int = 10, title: str = "", width: int = 480,
                  height: int = 320, description: ChartDesc | None = None) -> str:
    """Bin ``values`` into ``bins`` equal-width bins and draw the counts as bars."""
    if description is None:
        description = from_chart_data({"kind": "histogram", "title": title,
                                       "values": values, "bins": bins})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 30
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    if bins < 1:
        bins = 1
    vals = [v for v in values if math.isfinite(v)]
    counts = [0] * bins
    if vals:
        vlo, vhi = min(vals), max(vals)
        if vlo == vhi:
            span = abs(vlo) * 0.5 or 1.0
            vlo, vhi = vlo - span, vhi + span
        span = vhi - vlo
        for v in vals:
            idx = int((v - vlo) / span * bins)
            if idx >= bins:
                idx = bins - 1
            elif idx < 0:
                idx = 0
            counts[idx] += 1
        xlo, xhi = vlo, vhi
    else:
        xlo, xhi = 0.0, 1.0

    ymax = max(counts) if counts else 0
    ylo, yhi = 0.0, float(ymax) if ymax > 0 else 1.0
    _axes(parts, geom, xlo, xhi, ylo, yhi)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    slot = pw / bins
    for i, c in enumerate(counts if vals else []):
        x = px0 + slot * i
        yv = sy(c)
        parts.append(f'<rect x="{x + 0.5:.2f}" y="{yv:.2f}" '
                     f'width="{slot - 1.0:.2f}" height="{py1 - yv:.2f}" '
                     f'fill="{_PALETTE[0]}" stroke="#0d3c78" stroke-width="1"/>')

    return _finish(parts, description)


def box_svg(series, *, title: str = "", width: int = 480, height: int = 320,
            description: ChartDesc | None = None) -> str:
    """Box-and-whisker plot of one or more named series (pure stdlib SVG).

    ``series`` is ``[(name, values)]``. For each series a box spans Q1..Q3 with a
    median line; whiskers reach the most extreme values within 1.5*IQR of the box,
    and points beyond the whiskers are drawn as outlier dots.
    """
    from .stats import iqr, quantile

    if description is None:
        description = from_chart_data({"kind": "box", "title": title, "series": series})

    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 32
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    # Compute per-series summaries; skip series with no finite values.
    summaries = []
    all_y = []
    for name, values in series:
        vals = sorted(v for v in values if math.isfinite(v))
        if not vals:
            summaries.append(None)
            continue
        q1 = quantile(vals, 0.25)
        med = quantile(vals, 0.5)
        q3 = quantile(vals, 0.75)
        spread = iqr(vals)
        lo_fence = q1 - 1.5 * spread
        hi_fence = q3 + 1.5 * spread
        inliers = [v for v in vals if lo_fence <= v <= hi_fence]
        w_lo = min(inliers) if inliers else vals[0]
        w_hi = max(inliers) if inliers else vals[-1]
        outliers = [v for v in vals if v < lo_fence or v > hi_fence]
        summaries.append((q1, med, q3, w_lo, w_hi, outliers))
        all_y.extend(vals)

    n = len(series)
    if all_y:
        ylo, yhi = _nice_range(min(all_y), max(all_y))
    else:
        ylo, yhi = 0.0, 1.0
    labels = [name for name, _v in series]
    _axes(parts, geom, 0.0, max(1, n), ylo, yhi, x_labels=labels)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    if n:
        slot = pw / n
        bw = slot * 0.5
        for i, summ in enumerate(summaries):
            if summ is None:
                continue
            q1, med, q3, w_lo, w_hi, outliers = summ
            cx = px0 + slot * (i + 0.5)
            colour = _PALETTE[i % len(_PALETTE)]
            top = sy(q3)
            bot = sy(q1)
            # Box (Q1..Q3).
            parts.append(f'<rect x="{cx - bw / 2.0:.2f}" y="{top:.2f}" '
                         f'width="{bw:.2f}" height="{abs(bot - top):.2f}" '
                         f'fill="{colour}" fill-opacity="0.35" '
                         f'{_stroke(i)} stroke-width="1.5"/>')
            # Median line.
            parts.append(f'<line x1="{cx - bw / 2.0:.2f}" y1="{sy(med):.2f}" '
                         f'x2="{cx + bw / 2.0:.2f}" y2="{sy(med):.2f}" '
                         f'stroke="{colour}" stroke-width="2"/>')
            # Whiskers (vertical stem + caps).
            parts.append(f'<line x1="{cx:.2f}" y1="{top:.2f}" x2="{cx:.2f}" '
                         f'y2="{sy(w_hi):.2f}" stroke="{colour}" stroke-width="1"/>')
            parts.append(f'<line x1="{cx:.2f}" y1="{bot:.2f}" x2="{cx:.2f}" '
                         f'y2="{sy(w_lo):.2f}" stroke="{colour}" stroke-width="1"/>')
            for wy in (w_lo, w_hi):
                parts.append(f'<line x1="{cx - bw / 4.0:.2f}" y1="{sy(wy):.2f}" '
                             f'x2="{cx + bw / 4.0:.2f}" y2="{sy(wy):.2f}" '
                             f'stroke="{colour}" stroke-width="1"/>')
            # Outlier dots.
            for ov in outliers:
                parts.append(f'<circle cx="{cx:.2f}" cy="{sy(ov):.2f}" r="2.5" '
                             f'fill="none" stroke="{colour}" stroke-width="1"/>')

    return _finish(parts, description)


def _kde(vals, grid, bandwidth):
    """Gaussian KDE density evaluated at each point of ``grid`` (pure stdlib)."""
    n = len(vals)
    if n == 0 or bandwidth <= 0:
        return [0.0] * len(grid)
    inv = 1.0 / (bandwidth * math.sqrt(2.0 * math.pi))
    out = []
    for g in grid:
        acc = 0.0
        for v in vals:
            u = (g - v) / bandwidth
            acc += math.exp(-0.5 * u * u)
        out.append(inv * acc / n)
    return out


def violin_svg(series, *, title: str = "", width: int = 480, height: int = 320,
               points: int = 48, description: ChartDesc | None = None) -> str:
    """Violin plot: a mirrored Gaussian-KDE density silhouette per named series.

    ``series`` is ``[(name, values)]``. Each series gets a symmetric density
    outline (a small stdlib KDE with a Silverman-rule bandwidth) drawn about its
    slot centre, with the median marked.
    """
    from .stats import quantile

    if description is None:
        description = from_chart_data({"kind": "violin", "title": title, "series": series})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 32
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    prepared = []
    all_y = []
    for name, values in series:
        vals = [v for v in values if math.isfinite(v)]
        prepared.append(vals)
        all_y.extend(vals)

    n = len(series)
    if all_y:
        ylo, yhi = _nice_range(min(all_y), max(all_y))
    else:
        ylo, yhi = 0.0, 1.0
    labels = [name for name, _v in series]
    _axes(parts, geom, 0.0, max(1, n), ylo, yhi, x_labels=labels)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    if points < 2:
        points = 2
    if n:
        slot = pw / n
        half = slot * 0.42
        for i, vals in enumerate(prepared):
            if not vals:
                continue
            cx = px0 + slot * (i + 0.5)
            colour = _PALETTE[i % len(_PALETTE)]
            m = math.fsum(vals) / len(vals)
            sd = math.sqrt(math.fsum((v - m) ** 2 for v in vals) / len(vals))
            # Silverman's rule-of-thumb bandwidth; guard degenerate spread.
            bw = 1.06 * sd * len(vals) ** (-0.2) if sd > 0 else (yhi - ylo) * 0.05
            if bw <= 0:
                bw = (yhi - ylo) * 0.05 or 1.0
            grid = [ylo + (yhi - ylo) * k / (points - 1) for k in range(points)]
            dens = _kde(vals, grid, bw)
            dmax = max(dens) or 1.0
            # Right edge going up, then left edge coming back down -> closed shape.
            pts = [(cx + half * d / dmax, sy(g)) for g, d in zip(grid, dens)]
            pts += [(cx - half * d / dmax, sy(g))
                    for g, d in zip(reversed(grid), reversed(dens))]
            d = " ".join(f'{"M" if j == 0 else "L"}{x:.2f} {y:.2f}'
                         for j, (x, y) in enumerate(pts))
            parts.append(f'<path d="{d} Z" fill="{colour}" fill-opacity="0.35" '
                         f'{_stroke(i)} stroke-width="1.5"/>')
            med = quantile(vals, 0.5)
            parts.append(f'<line x1="{cx - half * 0.4:.2f}" y1="{sy(med):.2f}" '
                         f'x2="{cx + half * 0.4:.2f}" y2="{sy(med):.2f}" '
                         f'stroke="{colour}" stroke-width="2"/>')

    return _finish(parts, description)


def qq_svg(values, *, title: str = "", width: int = 480, height: int = 320,
           description: ChartDesc | None = None) -> str:
    """Normal Q-Q plot: sample quantiles vs theoretical normal quantiles.

    Points are ``(theoretical, sample)`` using the Blom plotting position
    ``(i - 0.5) / n`` mapped through :func:`stats.normal_ppf`. A reference line
    (mean + z*stdev of the sample) is drawn for a visual normality check.
    """
    from .stats import normal_ppf

    if description is None:
        description = from_chart_data({"kind": "qq", "title": title, "values": values})

    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 30
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    vals = sorted(v for v in values if math.isfinite(v))
    n = len(vals)
    pts = []
    if n >= 1:
        m = math.fsum(vals) / n
        sd = math.sqrt(math.fsum((v - m) ** 2 for v in vals) / n) if n > 1 else 0.0
        for i, v in enumerate(vals):
            p = (i + 0.5) / n
            theo = normal_ppf(p)
            pts.append((theo, v))
    else:
        m, sd = 0.0, 0.0

    if pts:
        xs = [t for t, _s in pts]
        ys = [s for _t, s in pts]
        xlo, xhi = _nice_range(min(xs), max(xs))
        ylo, yhi = _nice_range(min(ys), max(ys))
    else:
        xlo, xhi, ylo, yhi = -1.0, 1.0, 0.0, 1.0
    _axes(parts, geom, xlo, xhi, ylo, yhi)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sx(x):
        return px0 if xhi == xlo else px0 + (x - xlo) / (xhi - xlo) * pw

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    # Reference line: sample value == mean + z * sd across the theoretical range.
    parts.append(f'<line x1="{sx(xlo):.2f}" y1="{sy(m + sd * xlo):.2f}" '
                 f'x2="{sx(xhi):.2f}" y2="{sy(m + sd * xhi):.2f}" '
                 f'stroke="{_PALETTE[1]}" stroke-width="1.5" stroke-dasharray="5,3"/>')
    for theo, v in pts:
        parts.append(f'<circle cx="{sx(theo):.2f}" cy="{sy(v):.2f}" r="3" '
                     f'fill="{_PALETTE[0]}" fill-opacity="0.75" '
                     'stroke="#0d3c78" stroke-width="0.5"/>')

    return _finish(parts, description)


def ecdf_svg(series, *, title: str = "", width: int = 480, height: int = 320,
             description: ChartDesc | None = None) -> str:
    """Empirical CDF (step function) of one or more named series.

    ``series`` is ``[(name, values)]``. Each series is drawn as a right-continuous
    step curve rising from 0 to 1, with its own colour, dash pattern and legend entry.
    """
    if description is None:
        description = from_chart_data({"kind": "ecdf", "title": title, "series": series})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 30
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    prepared = []
    all_x = []
    for name, values in series:
        vals = sorted(v for v in values if math.isfinite(v))
        prepared.append((name, vals))
        all_x.extend(vals)

    if all_x:
        xlo, xhi = _nice_range(min(all_x), max(all_x))
    else:
        xlo, xhi = 0.0, 1.0
    ylo, yhi = 0.0, 1.0
    _axes(parts, geom, xlo, xhi, ylo, yhi)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sx(x):
        return px0 if xhi == xlo else px0 + (x - xlo) / (xhi - xlo) * pw

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    for i, (_name, vals) in enumerate(prepared):
        if not vals:
            continue
        n = len(vals)
        # Build the staircase: start at y=0 on the left, step up at each value.
        d = [f'M{sx(xlo):.2f} {sy(0.0):.2f}']
        prev_y = 0.0
        steps = []
        for j, v in enumerate(vals):
            x = sx(v)
            d.append(f'L{x:.2f} {sy(prev_y):.2f}')
            y = (j + 1) / n
            d.append(f'L{x:.2f} {sy(y):.2f}')
            steps.append((x, sy(y)))
            prev_y = y
        d.append(f'L{sx(xhi):.2f} {sy(prev_y):.2f}')
        _curve(parts, i, " ".join(d), steps)
    _legend(parts, geom, [name for name, _vals in prepared])

    return _finish(parts, description)


def heatmap_svg(matrix, labels=None, *, title: str = "", width: int = 480,
                height: int = 320, description: ChartDesc | None = None) -> str:
    """Heatmap of a 2-D ``matrix`` coloured with the viridis colormap.

    ``matrix`` is a list of equal-length rows. ``labels`` (optional) name the
    rows/columns (a square correlation-style matrix); they are drawn along the
    left and bottom. A value scale (colour gradient with min/max) sits at the right.
    """
    from ..format.colormap import colorize

    rows = [list(r) for r in matrix]
    if description is None:
        description = from_chart_data({"kind": "heatmap", "title": title,
                                       "matrix": rows, "labels": labels})
    nrows = len(rows)
    ncols = len(rows[0]) if rows else 0
    flat = [v for r in rows for v in r if math.isfinite(v)]

    margin_l = 60 if labels else 30
    margin_r = 56  # room for the value scale
    margin_t = 26
    margin_b = 40 if labels else 24
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)
    px0, py0, pw, ph = geom

    if not flat or ncols == 0:
        return _finish(parts, description)

    vmin, vmax = min(flat), max(flat)
    cw = pw / ncols
    chh = ph / nrows
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            if not math.isfinite(val):
                continue
            r, g, b = colorize(val, vmin, vmax, "viridis")
            x = px0 + ci * cw
            y = py0 + ri * chh
            parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" '
                         f'width="{cw + 0.5:.2f}" height="{chh + 0.5:.2f}" '
                         f'fill="rgb({r},{g},{b})"/>')

    # Optional axis labels (row labels at left, column labels at bottom).
    if labels:
        for i, lab in enumerate(labels[:nrows]):
            y = py0 + (i + 0.5) * chh
            parts.append(
                f'<text x="{px0 - 6:.1f}" y="{y + 3:.1f}" text-anchor="end" '
                f'font-family="sans-serif" font-size="10" '
                f'fill="#333333">{_svg_escape(str(lab))}</text>')
        for i, lab in enumerate(labels[:ncols]):
            x = px0 + (i + 0.5) * cw
            parts.append(
                f'<text x="{x:.1f}" y="{py0 + ph + 14:.1f}" text-anchor="middle" '
                f'font-family="sans-serif" font-size="10" '
                f'fill="#333333">{_svg_escape(str(lab))}</text>')

    # Value scale: a vertical gradient bar with min/max labels, right of the grid.
    bar_x = px0 + pw + 12
    bar_w = 12
    steps = 32
    for s in range(steps):
        frac = s / (steps - 1) if steps > 1 else 0.0
        val = vmin + (vmax - vmin) * frac
        r, g, b = colorize(val, vmin, vmax, "viridis")
        seg_h = ph / steps
        # Top of the bar is the max value.
        y = py0 + ph - (s + 1) * seg_h
        parts.append(f'<rect x="{bar_x:.1f}" y="{y:.2f}" width="{bar_w}" '
                     f'height="{seg_h + 0.5:.2f}" fill="rgb({r},{g},{b})"/>')
    parts.append(f'<rect x="{bar_x:.1f}" y="{py0:.1f}" width="{bar_w}" '
                 f'height="{ph:.1f}" fill="none" stroke="#333333" stroke-width="0.5"/>')
    parts.append(
        f'<text x="{bar_x + bar_w + 3:.1f}" y="{py0 + 4:.1f}" text-anchor="start" '
        f'font-family="sans-serif" font-size="9" '
        f'fill="#333333">{_svg_escape(_fmt(vmax))}</text>')
    parts.append(
        f'<text x="{bar_x + bar_w + 3:.1f}" y="{py0 + ph:.1f}" text-anchor="start" '
        f'font-family="sans-serif" font-size="9" '
        f'fill="#333333">{_svg_escape(_fmt(vmin))}</text>')

    return _finish(parts, description)


# --- Business / executive charts -------------------------------------------

# Up and down colours for waterfall deltas and a neutral total.
_UP, _DOWN, _TOTAL = _PALETTE[:3]


def waterfall_svg(labels, deltas, *, total: bool = True, title: str = "",
                  width: int = 480, height: int = 320,
                  description: ChartDesc | None = None) -> str:
    """Waterfall chart: floating delta bars over a running cumulative total.

    ``labels`` names each step and ``deltas`` gives its signed change. Each bar
    says "up" or "down" where there is room, and a falling step has a dashed
    border as well as its own colour. When ``total`` is true a final bar sums
    the running total from zero to the grand total.
    """
    labs = [str(x) for x in labels]
    ds = [float(d) for d in deltas]
    n = min(len(labs), len(ds))
    labs, ds = labs[:n], ds[:n]
    if description is None:
        description = from_chart_data({"kind": "waterfall", "title": title,
                                       "categories": labs, "values": ds, "total": total})
    margin_l, margin_r, margin_t, margin_b = 46, 16, 26, 32
    parts, geom = _frame(width, height, margin_l, margin_r, margin_t, margin_b, title,
                         description)

    # Running cumulative levels: bar i spans start[i]..start[i]+ds[i].
    starts = []
    running = 0.0
    for d in ds:
        starts.append(running)
        running += d
    grand = running

    x_labels = list(labs)
    if total and n:
        x_labels = labs + ["Total"]
    ncols = len(x_labels)

    # Y range covers zero, every bar edge and the grand total.
    edges = [0.0, grand]
    for s, d in zip(starts, ds):
        edges.append(s)
        edges.append(s + d)
    if edges:
        ylo = min(edges)
        yhi = max(edges)
        ylo, yhi = _nice_range(ylo, yhi)
    else:
        ylo, yhi = 0.0, 1.0
    _axes(parts, geom, 0.0, max(1, ncols), ylo, yhi,
          x_labels=x_labels if ncols else None)

    px0, py0, pw, ph = geom
    py1 = py0 + ph

    def sy(y):
        return py1 if yhi == ylo else py1 - (y - ylo) / (yhi - ylo) * ph

    if ncols:
        slot = pw / ncols
        bw = slot * 0.6

        def say(cx, top, words, colour):
            """``words`` above a bar, or inside it when it reaches the top."""
            if 5.5 * len(words) <= slot:
                inside = top < py0 + 13
                y = top + 12 if inside else top - 3
                ink = _ink(colour) if inside else "#333333"
                parts.append(
                    f'<text x="{cx:.2f}" y="{y:.2f}" '
                    f'text-anchor="middle" font-family="sans-serif" font-size="10" '
                    f'fill="{ink}">{words}</text>')

        for i, (s, d) in enumerate(zip(starts, ds)):
            cx = px0 + slot * (i + 0.5)
            y_top = sy(s + d)
            y_bot = sy(s)
            top = min(y_top, y_bot)
            bh = abs(y_top - y_bot)
            colour = _UP if d >= 0 else _DOWN
            parts.append(f'<rect x="{cx - bw / 2.0:.2f}" y="{top:.2f}" '
                         f'width="{bw:.2f}" height="{bh:.2f}" '
                         f'fill="{colour}" stroke="black" stroke-width="1"'
                         + (' stroke-dasharray="4,2"/>' if d < 0 else "/>"))
            say(cx, top, f"up {_fmt(d)}" if d > 0 else
                f"down {_fmt(-d)}" if d < 0 else "no change", colour)
        if total:
            i = n
            cx = px0 + slot * (i + 0.5)
            y_top = sy(grand)
            y_bot = sy(0.0)
            top = min(y_top, y_bot)
            bh = abs(y_top - y_bot)
            parts.append(f'<rect x="{cx - bw / 2.0:.2f}" y="{top:.2f}" '
                         f'width="{bw:.2f}" height="{bh:.2f}" '
                         f'fill="{_TOTAL}" stroke="black" stroke-width="1"/>')
            say(cx, top, _fmt(grand), _TOTAL)

    return _finish(parts, description)


def _polar_to_xy(cx, cy, r, ang):
    """Convert a centre-relative polar coordinate (angle in radians) to (x, y)."""
    return cx + r * math.cos(ang), cy + r * math.sin(ang)


def _ring_path(cx, cy, r0, r1, a0, a1):
    """SVG path ``d`` for an annular segment (ring wedge) from r0..r1, a0..a1."""
    x0o, y0o = _polar_to_xy(cx, cy, r1, a0)
    x1o, y1o = _polar_to_xy(cx, cy, r1, a1)
    x1i, y1i = _polar_to_xy(cx, cy, r0, a1)
    x0i, y0i = _polar_to_xy(cx, cy, r0, a0)
    large = 1 if (a1 - a0) > math.pi else 0
    return (f'M{x0o:.2f} {y0o:.2f} '
            f'A{r1:.2f} {r1:.2f} 0 {large} 1 {x1o:.2f} {y1o:.2f} '
            f'L{x1i:.2f} {y1i:.2f} '
            f'A{r0:.2f} {r0:.2f} 0 {large} 0 {x0i:.2f} {y0i:.2f} Z')


def _node_value(node):
    """Effective value of a tree node: its own value or the sum of children."""
    children = node.get("children") or []
    if children:
        return sum(_node_value(c) for c in children)
    try:
        return max(0.0, float(node.get("value", 0.0)))
    except (TypeError, ValueError):
        return 0.0


def _leaves(node, parent: str = ""):
    """``(name, value)`` for each lowest part of a tree, as "a1 in a"."""
    for child in node.get("children") or []:
        name = str(child.get("name", ""))
        if child.get("children"):
            yield from _leaves(child, name)
        else:
            yield (f"{name} in {parent}" if parent else name), _node_value(child)


def sunburst_svg(tree, *, title: str = "", width: int = 360, height: int = 360,
                 max_depth: int = 6, description: ChartDesc | None = None) -> str:
    """Sunburst chart: concentric ring segments from a nested ``tree`` dict.

    ``tree`` is ``{name, value, children}``. Each depth becomes one ring; a
    parent's angular span is subdivided among its children in proportion to
    their (recursively summed) values. Pure trig — stdlib ``math`` only.
    A segment carries its name where there is room for it.
    """
    groups = []         # one line for each top part that has parts of its own
    if description is None:
        root = tree if isinstance(tree, dict) else {}
        leaves = list(_leaves(root))
        description = from_chart_data({"kind": "sunburst", "title": title,
                                       "categories": [name for name, _v in leaves],
                                       "values": [v for _name, v in leaves]})
        for child in root.get("children") or []:
            n = len(child.get("children") or [])
            if n:
                groups.append(f"{child.get('name', '')}: {_text(_node_value(child))} in all, "
                              f"{n} {'part' if n == 1 else 'parts'}.")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
    ]
    if title:
        parts.append(
            f'<text x="{width / 2.0:.1f}" y="16" text-anchor="middle" '
            f'font-family="sans-serif" font-size="13" '
            f'font-weight="bold">{_svg_escape(title)}</text>')

    cx = width / 2.0
    cy = height / 2.0 + (8 if title else 0)
    outer = min(width, height) / 2.0 - 12

    roots = tree.get("children") if isinstance(tree, dict) else None
    total = _node_value(tree) if isinstance(tree, dict) else 0.0
    if not isinstance(tree, dict) or not roots or total <= 0 or outer <= 0:
        return _finish(parts, description, *groups)

    # Depth of the deepest branch (bounded) to size the rings.
    def depth(node, d=0):
        kids = node.get("children") or []
        return max([depth(c, d + 1) for c in kids], default=d)

    nrings = min(max_depth, max(1, depth(tree)))
    ring_w = outer / nrings

    palette = _PALETTE

    def draw(node, r_index, a0, a1, colour_idx):
        if r_index >= nrings:
            return
        kids = node.get("children") or []
        span = a1 - a0
        vsum = sum(_node_value(c) for c in kids) or 1.0
        cursor = a0
        for i, child in enumerate(kids):
            frac = _node_value(child) / vsum
            ca1 = cursor + span * frac
            ci = colour_idx if r_index else i
            colour = palette[ci % len(palette)]
            r0 = ring_w * r_index
            r1 = ring_w * (r_index + 1)
            d = _ring_path(cx, cy, r0, r1, cursor, ca1)
            parts.append(f'<path d="{d}" fill="{colour}" '
                         f'stroke="white" stroke-width="1"/>')
            name = str(child.get("name", ""))
            mid_r = (r0 + r1) / 2.0
            across = 2.0 * mid_r * math.sin(min(ca1 - cursor, math.pi) / 2.0)
            if name and across >= 14 and max(ring_w, across) >= 6 * len(name):
                tx, ty = _polar_to_xy(cx, cy, mid_r, (cursor + ca1) / 2.0)
                names.append(
                    f'<text x="{tx:.2f}" y="{ty + 3:.2f}" text-anchor="middle" '
                    f'font-family="sans-serif" font-size="10" '
                    f'fill="{_ink(colour)}">{_svg_escape(name)}</text>')
            draw(child, r_index + 1, cursor, ca1, ci)
            cursor = ca1

    names: list = []    # drawn last, on top of every ring
    draw(tree, 0, -math.pi / 2.0, -math.pi / 2.0 + 2.0 * math.pi, 0)
    return _finish(parts + names, description, *groups)


def treemap_svg(items, *, title: str = "", width: int = 480, height: int = 320,
                description: ChartDesc | None = None) -> str:
    """Treemap: nested rectangles sized by value via slice-and-dice layout.

    ``items`` is ``[(name, value)]`` or ``[{"name", "value"}]``. Rectangles fill
    the plot area, alternating horizontal/vertical splits, each labelled with its
    name. Values must be non-negative; zero/negative items are dropped.
    """
    margin_t = 26 if title else 6
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="white"/>',
    ]
    if title:
        parts.append(
            f'<text x="{width / 2.0:.1f}" y="16" text-anchor="middle" '
            f'font-family="sans-serif" font-size="13" '
            f'font-weight="bold">{_svg_escape(title)}</text>')

    # Normalise items to (name, value) with positive value.
    given = [(str(it.get("name", "")), it.get("value", 0.0)) if isinstance(it, dict)
             else (str(it[0]), it[1]) for it in items or []]
    norm = []
    dropped = 0
    for name, val in given:
        try:
            val = float(val)
        except (TypeError, ValueError):
            continue
        if val > 0:
            norm.append((name, val))
        elif val <= 0:          # not true of NaN, which counts as missing
            dropped += 1
    more = []
    if description is None:
        description = from_chart_data({"kind": "treemap", "title": title,
                                       "categories": [name for name, _v in given],
                                       "values": [v for _name, v in given]})
        if dropped:
            more = [f"{dropped} {'item is' if dropped == 1 else 'items are'} "
                    "not drawn: zero or below."]

    x0, y0 = 6.0, float(margin_t)
    x1, y1 = float(width) - 6.0, float(height) - 6.0
    if not norm or x1 <= x0 or y1 <= y0:
        return _finish(parts, description, *more)

    # Largest first tends to give a nicer slice-and-dice layout.
    norm.sort(key=lambda p: p[1], reverse=True)

    def layout(entries, rx0, ry0, rx1, ry1, horizontal):
        tot = sum(v for _n, v in entries)
        if tot <= 0:
            return
        w = rx1 - rx0
        h = ry1 - ry0
        cursor = rx0 if horizontal else ry0
        for i, (name, val) in enumerate(entries):
            frac = val / tot
            if horizontal:
                seg = w * frac
                cx0, cy0, cx1, cy1 = cursor, ry0, cursor + seg, ry1
                cursor += seg
            else:
                seg = h * frac
                cx0, cy0, cx1, cy1 = rx0, cursor, rx1, cursor + seg
                cursor += seg
            colour = _PALETTE[i % len(_PALETTE)]
            parts.append(f'<rect x="{cx0:.2f}" y="{cy0:.2f}" '
                         f'width="{max(0.0, cx1 - cx0):.2f}" '
                         f'height="{max(0.0, cy1 - cy0):.2f}" '
                         f'fill="{colour}" '
                         f'stroke="white" stroke-width="1"/>')
            if (cx1 - cx0) > 24 and (cy1 - cy0) > 12:
                parts.append(
                    f'<text x="{cx0 + 4:.2f}" y="{cy0 + 13:.2f}" '
                    f'text-anchor="start" font-family="sans-serif" '
                    f'font-size="10" fill="{_ink(colour)}">{_svg_escape(name)}</text>')

    layout(norm, x0, y0, x1, y1, horizontal=(x1 - x0) >= (y1 - y0))
    return _finish(parts, description, *more)


def sparkline_svg(values, *, width: int = 120, height: int = 24,
                  marker: bool = True, description: ChartDesc | None = None) -> str:
    """Tiny inline sparkline: a min/max-normalised line small enough for a cell.

    ``values`` are plotted left-to-right, scaled to fit the box with a small
    padding. When ``marker`` is true the last point gets a highlighted dot. No
    axes, title, or frame — just the trend line.
    """
    if description is None:
        description = from_chart_data({"kind": "sparkline", "values": values})
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
    ]

    vals = [float(v) for v in values if v is not None and math.isfinite(v)]
    pad = 2.0
    n = len(vals)
    if n == 0:
        return _finish(parts, description)

    vlo, vhi = min(vals), max(vals)
    span = vhi - vlo
    ph = height - 2.0 * pad
    pw = width - 2.0 * pad

    def px(i):
        return pad if n == 1 else pad + pw * i / (n - 1)

    def py(v):
        # Flat series sits on the mid-line; else normalise to the box.
        frac = 0.5 if span == 0 else (v - vlo) / span
        return pad + ph * (1.0 - frac)

    pts = [f'{px(i):.2f},{py(v):.2f}' for i, v in enumerate(vals)]
    parts.append(f'<polyline points="{" ".join(pts)}" fill="none" '
                 f'stroke="{_PALETTE[0]}" stroke-width="1.25"/>')
    if marker:
        lx, ly = px(n - 1), py(vals[-1])
        parts.append(f'<circle cx="{lx:.2f}" cy="{ly:.2f}" r="1.75" '
                     f'fill="{_PALETTE[1]}"/>')

    return _finish(parts, description)
