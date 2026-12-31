"""Function grapher — HP-48 flavored, painted with QPainter (no matplotlib).

Plot a math expression of ``x`` over a range, or plot the selected cells of the
grid in one of several ways. Backed by :mod:`abax.core.graphing`.

Every plot says its result in words. The canvas takes the focus and carries the
same summary, and "Chart data" (or Enter on the canvas) opens the description
and the numbers behind it.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import NamedTuple

from .chart_data_dialog import open_chart_data
from .._qtcompat import (
    QColor,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPainter,
    QPainterPath,
    QPen,
    QPointF,
    QPushButton,
    QRectF,
    Qt,
    QVBoxLayout,
    QWidget,
)
from ..announce import ERROR, RESULT, Kind, announcer_for
from ..chart_access import make_described, set_description
from ...core.graphing import GraphError, sample
from ...core.reference import index_to_col
from ...core.science.chartdesc import Axis, Description, Series, Table, from_series
from ...core.science.chartsvg import chart_words

_TEXT = "#cdd1d7"           # readable on the dark canvas
_DOT = (136, 192, 208)
_SHAPES = ("circle", "square", "triangle", "diamond", "cross")


class Dot(NamedTuple):
    """One scatter point. Shape or size repeats whatever the color says."""

    x: float
    y: float
    color: tuple = _DOT
    radius: float = 4.0
    shape: str = "circle"


def _dot_path(shape: str, x: float, y: float, r: float) -> QPainterPath:
    path = QPainterPath()
    if shape == "circle":
        path.addEllipse(QPointF(x, y), r, r)
        return path
    w = r / 3
    corners = {
        "square": ((-r, -r), (r, -r), (r, r), (-r, r)),
        "triangle": ((0, -r), (r, r), (-r, r)),
        "diamond": ((0, -r), (r, 0), (0, r), (-r, 0)),
        "cross": ((-w, -r), (w, -r), (w, -w), (r, -w), (r, w), (w, w),
                  (w, r), (-w, r), (-w, w), (-r, w), (-r, -w), (-w, -w)),
    }[shape]
    path.moveTo(x + corners[0][0], y + corners[0][1])
    for dx, dy in corners[1:]:
        path.lineTo(x + dx, y + dy)
    path.closeSubpath()
    return path


class _Canvas(QWidget):
    """The picture, with a name and a description that follow it."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.words: Description | None = None   # what the picture shows
        self.points: list = []
        self.heatmap: list | None = None   # frames x bins (e.g. spectrogram dB)
        self.scatter: list | None = None   # [Dot, ...]
        self.scatter_label: str = ""
        self.scatter_line: tuple | None = None   # (slope, intercept) overlay
        self.scatter_labels: list = []      # [(x, y, text), ...] drawn beside points
        self.roc: tuple | None = None       # (fpr_list, tpr_list, auc_value)
        self.bars: tuple | None = None      # (edges, counts) for a histogram
        self.setMinimumSize(480, 320)
        make_described(self, "Graph")

    def describe(self, name: str, words: Description) -> None:
        self.words = words
        self.setAccessibleName(name)
        set_description(self, words.summary)

    def _clear_modes(self) -> None:
        self.points = []
        self.heatmap = None
        self.scatter = None
        self.scatter_line = None
        self.scatter_labels = []
        self.roc = None
        self.bars = None

    def set_bars(self, edges, counts, label: str = "") -> None:
        """Histogram bars: ``edges`` are bin boundaries, ``counts`` the bar heights."""
        self._clear_modes()
        self.bars = (edges, counts)
        self.scatter_label = label
        self.update()

    def _paint_bars(self, p, w, h) -> None:
        edges, counts = self.bars
        if not counts:
            return
        pad = 30
        cmax = max(counts) or 1
        n = len(counts)
        bw = (w - 2 * pad) / n
        p.setPen(QPen(QColor("#3b4252"), 1))
        p.drawLine(pad, h - pad, w - pad, h - pad)
        for i, c in enumerate(counts):
            bh = (c / cmax) * (h - 2 * pad)
            x = pad + i * bw
            p.fillRect(int(x + 1), int(h - pad - bh), int(max(1, bw - 2)), int(bh),
                       QColor("#88c0d0"))
        p.setPen(QColor(_TEXT))
        p.drawText(pad, pad - 10, self.scatter_label)
        p.drawText(pad, h - 8, f"{edges[0]:g}")
        p.drawText(int(w - pad - 44), h - 8, f"{edges[-1]:g}")

    def set_points(self, points) -> None:
        self._clear_modes()
        self.points = [(x, y) for x, y in points if y is not None]
        self.update()

    def set_heatmap(self, frames) -> None:
        """``frames`` is a list of frames (x = time), each a list of bin values (y = freq)."""
        self._clear_modes()
        self.heatmap = frames
        self.update()

    def set_scatter(self, dots, label: str = "", line=None, labels=()) -> None:
        """``line`` is an optional ``(slope, intercept)`` regression line to
        overlay, ``labels`` are ``(x, y, text)`` to write on the plot."""
        self._clear_modes()
        self.scatter = dots
        self.scatter_label = label
        self.scatter_line = line
        self.scatter_labels = list(labels)
        self.update()

    def set_roc(self, fpr, tpr, auc_value: float) -> None:
        self._clear_modes()
        self.roc = (fpr, tpr, auc_value)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt override)
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor("#11131a"))
            self._paint_plot(p, self.width(), self.height())
            if self.hasFocus():
                p.setPen(QPen(self.palette().highlight().color(), 2.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        finally:
            p.end()

    def _paint_plot(self, p, w, h) -> None:
        if self.heatmap is not None:
            self._paint_heatmap(p, w, h)
            return
        if self.scatter is not None:
            self._paint_scatter(p, w, h)
            return
        if self.roc is not None:
            self._paint_roc(p, w, h)
            return
        if self.bars is not None:
            self._paint_bars(p, w, h)
            return
        if not self.points:
            return
        xs = [x for x, _ in self.points]
        ys = [y for _, y in self.points]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        if xmax == xmin:
            xmax += 1
        if ymax == ymin:
            ymax += 1
        pad = 28

        def sx(x):
            return pad + (x - xmin) / (xmax - xmin) * (w - 2 * pad)

        def sy(y):
            return h - pad - (y - ymin) / (ymax - ymin) * (h - 2 * pad)

        # axes
        p.setPen(QPen(QColor("#3b4252"), 1))
        if ymin <= 0 <= ymax:
            p.drawLine(int(pad), int(sy(0)), int(w - pad), int(sy(0)))
        if xmin <= 0 <= xmax:
            p.drawLine(int(sx(0)), int(pad), int(sx(0)), int(h - pad))
        self._paint_ranges(p, h, xmin, xmax, ymin, ymax)
        # curve
        p.setPen(QPen(QColor("#88c0d0"), 2))
        last = None
        for x, y in self.points:
            px, py = sx(x), sy(y)
            if last is not None:
                p.drawLine(int(last[0]), int(last[1]), int(px), int(py))
            last = (px, py)

    def _paint_ranges(self, p, h, xmin, xmax, ymin, ymax, lead: str = "") -> None:
        p.setPen(QPen(QColor(_TEXT), 1))
        p.drawText(4, h - 6, f"{lead}x from {xmin:g} to {xmax:g}, "
                             f"y from {ymin:g} to {ymax:g}")

    def _paint_roc(self, p, w, h) -> None:
        fpr, tpr, auc_value = self.roc
        pad = 36

        def sx(x):
            return pad + x * (w - 2 * pad)

        def sy(y):
            return h - pad - y * (h - 2 * pad)

        # unit axes + chance diagonal
        p.setPen(QPen(QColor("#3b4252"), 1))
        p.drawLine(int(sx(0)), int(sy(0)), int(sx(1)), int(sy(0)))
        p.drawLine(int(sx(0)), int(sy(0)), int(sx(0)), int(sy(1)))
        p.setPen(QPen(QColor("#4c566a"), 1, Qt.PenStyle.DashLine))
        p.drawLine(int(sx(0)), int(sy(0)), int(sx(1)), int(sy(1)))
        # ROC curve
        p.setPen(QPen(QColor("#a3be8c"), 2))
        last = None
        for x, y in zip(fpr, tpr):
            px, py = sx(x), sy(y)
            if last is not None:
                p.drawLine(int(last[0]), int(last[1]), int(px), int(py))
            last = (px, py)
        p.setPen(QPen(QColor(_TEXT), 1))
        p.drawText(int(sx(0.4)), int(sy(0.08)), f"Area under the curve {auc_value:.3f}")
        p.drawText(4, h - 6, "Across: false positive rate. Up: true positive rate.")

    def _paint_scatter(self, p, w, h) -> None:
        dots = self.scatter
        if not dots:
            return
        xs = [d.x for d in dots]
        ys = [d.y for d in dots]
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        if xmax == xmin:
            xmax += 1
        if ymax == ymin:
            ymax += 1
        pad = 30

        def sx(x):
            return pad + (x - xmin) / (xmax - xmin) * (w - 2 * pad)

        def sy(y):
            return h - pad - (y - ymin) / (ymax - ymin) * (h - 2 * pad)

        p.setPen(QPen(QColor("#3b4252"), 1))
        p.drawLine(int(pad), int(h - pad), int(w - pad), int(h - pad))
        p.drawLine(int(pad), int(pad), int(pad), int(h - pad))
        p.setPen(QPen(QColor(_TEXT), 1))    # an edge, so dark dots show too
        for d in dots:
            p.setBrush(QColor(*d.color))
            p.drawPath(_dot_path(d.shape, sx(d.x), sy(d.y), d.radius))
        if self.scatter_line is not None:   # OLS fit overlay
            slope, intercept = self.scatter_line
            p.setPen(QPen(QColor("#ebcb8b"), 2))
            p.drawLine(QPointF(sx(xmin), sy(slope * xmin + intercept)),
                       QPointF(sx(xmax), sy(slope * xmax + intercept)))
        p.setPen(QPen(QColor(_TEXT), 1))
        for x, y, text in self.scatter_labels:
            p.drawText(QPointF(min(sx(x) + 8, w - 70), max(14, sy(y) - 8)), text)
        lead = f"{self.scatter_label}. " if self.scatter_label else ""
        self._paint_ranges(p, h, xmin, xmax, ymin, ymax, lead)

    def _paint_heatmap(self, p, w, h) -> None:
        from ...core.format.colormap import colorize

        frames = self.heatmap
        if not frames or not frames[0]:
            return
        nx, ny = len(frames), len(frames[0])
        flat = [v for fr in frames for v in fr]
        vmin, vmax = min(flat), max(flat)
        pad = 28
        cw = (w - 2 * pad) / nx
        ch = (h - 2 * pad) / ny
        for xi, frame in enumerate(frames):
            px = pad + xi * cw
            for yi, val in enumerate(frame):
                r, g, b = colorize(val, vmin, vmax, "viridis")
                # flip y so low frequency sits at the bottom
                py = pad + (ny - 1 - yi) * ch
                p.fillRect(int(px), int(py), int(cw + 1), int(ch + 1), QColor(r, g, b))
        p.setPen(QPen(QColor(_TEXT), 1))
        p.drawText(4, h - 6, f"Time runs right, frequency runs up. Dark {vmin:.0f} dB, "
                             f"light {vmax:.0f} dB")


def _is_number(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


class GraphDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        self.setWindowTitle("Graph")
        self.resize(560, 460)
        self.setModal(False)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self._expr = QLineEdit("sin(x)", self)
        self._xmin = QLineEdit("-6.28", self)
        self._xmax = QLineEdit("6.28", self)
        self._k = QLineEdit("3", self)
        self._k.setToolTip("How many clusters the cluster scatter finds")
        for text, field, name, width in (
                ("y =", self._expr, "Function of x", 0),
                ("x from", self._xmin, "Lowest x", 70),
                ("to", self._xmax, "Highest x", 70)):
            self._add_field(row, text, field, name, width)

        def buttons(into, specs) -> None:
            for text, tip, slot in specs:
                button = QPushButton(text, self)
                button.setToolTip(tip)
                button.clicked.connect(slot)
                into.addWidget(button)

        buttons(row, (
            ("Plot", "Graph the function", self._plot_expr),
            ("Plot selection", "Line plot of the selected column", self._plot_selection),
            ("Spectrum (FFT)", "FFT magnitude spectrum of the selected column",
             self._plot_spectrum),
            ("Spectrogram", "STFT spectrogram heatmap of the selected column",
             self._plot_spectrogram)))
        layout.addLayout(row)

        row2 = QHBoxLayout()
        buttons(row2, (
            ("Scatter", "Scatter of 2 selected columns. A third sets point size and color",
             self._plot_scatter_cols),
            ("PCA scatter", "The first 2 principal components of the selected cells",
             self._plot_pca_scatter),
            ("Cluster scatter", "k-means on the selected cells, one shape per cluster",
             self._plot_cluster_scatter),
            ("ROC curve", "ROC from 2 columns: true label (0 or 1), then score",
             self._plot_roc),
            ("Histogram", "Distribution of the selected column", self._plot_histogram),
            ("Regression", "Scatter 2 columns (x, y) with the least-squares fit line",
             self._plot_regression)))
        self._add_field(row2, "Clusters:", self._k, "Number of clusters", 40)
        row2.addStretch(1)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Save as SVG:", self))
        buttons(row3, (
            ("Box", "Saves a box plot of each selected column", self._plot_box),
            ("Violin", "Saves a violin plot of each selected column", self._plot_violin),
            ("Q-Q", "Saves a normal Q-Q plot of the selected column", self._plot_qq),
            ("ECDF", "Saves a cumulative plot of each selected column", self._plot_ecdf),
            ("Heatmap", "Saves a heatmap of the selected cells", self._plot_heatmap)))
        row3.addStretch(1)
        layout.addLayout(row3)

        self._canvas = _Canvas(self)
        layout.addWidget(self._canvas)
        row4 = QHBoxLayout()
        self._status = QLabel("", self)
        self._status.setWordWrap(True)
        row4.addWidget(self._status, 1)
        buttons(row4, (("Chart data", "The graph in words and numbers",
                        self._open_data),))
        layout.addLayout(row4)

        for field in (self._expr, self._xmin, self._xmax):
            field.returnPressed.connect(self._plot_expr)
        self._k.returnPressed.connect(self._plot_cluster_scatter)
        self._plot_expr(speak=False)

    def _add_field(self, row, text: str, field, name: str, width: int) -> None:
        label = QLabel(text, self)
        label.setBuddy(field)
        field.setAccessibleName(name)
        if width:
            field.setMaximumWidth(width)
        row.addWidget(label)
        row.addWidget(field)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        """Enter acts on the control in focus, never on the default button."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            focused = self.focusWidget()
            if isinstance(focused, QLineEdit):      # it has plotted already
                event.accept()
                return
            if focused is self._canvas:
                self._open_data()
                event.accept()
                return
        super().keyPressEvent(event)

    # --- words ---------------------------------------------------------------

    def _say(self, text: str, kind: Kind = RESULT) -> None:
        announcer_for(self._win).say(text, kind, source=self, show=self._status.setText)

    def _error(self, text) -> None:
        self._say(f"Error: {text}", ERROR)

    def _shown(self, name: str, words: Description, speak: bool = True) -> None:
        """The canvas has a new picture: describe it and say what it shows."""
        self._canvas.describe(name, words)
        if speak:
            self._say(words.summary)
        else:
            self._status.setText(words.summary)

    def _open_data(self) -> None:
        canvas = self._canvas
        if canvas.words is None:
            self._error("nothing is plotted yet")
            return
        open_chart_data(self._win, canvas.accessibleName(), canvas.words, self)

    # --- reading the selection -----------------------------------------------

    def _column(self, offset: int = 0) -> str:
        return f"Column {index_to_col(self._win._selected_bounds()[1] + offset)}"

    def _read_selection_series(self) -> list[float]:
        """The numbers of the first selected column."""
        r1, c1, r2, _c2 = self._win._selected_bounds()
        sheet = self._win._doc.workbook.sheet
        values = (sheet.get_value(r, c1) for r in range(r1, r2 + 1))
        return [float(v) for v in values if _is_number(v)]

    def _read_matrix(self, columns: int | None = None) -> tuple[list[list[float]], str]:
        """The selected cells, and a note about those with no number.

        Such a cell counts as 0, which moves the plot, so the note goes into
        the description. No numbers at all give no rows.
        """
        r1, c1, r2, c2 = self._win._selected_bounds()
        if columns is not None:
            c2 = min(c2, c1 + columns - 1)
        sheet = self._win._doc.workbook.sheet
        cells = [[sheet.get_value(r, c) for c in range(c1, c2 + 1)]
                 for r in range(r1, r2 + 1)]
        zeros = sum(not _is_number(v) for row in cells for v in row)
        if zeros == sum(map(len, cells)):
            return [], ""
        note = (f"{_count(zeros, 'cell without a number is', 'cells without a number are')}"
                " read as 0.") if zeros else ""
        return [[float(v) if _is_number(v) else 0.0 for v in row] for row in cells], note

    def _read_column_series(self) -> list[tuple[str, list[float]]]:
        """Selected columns as ``[(name, values)]`` (one series per column)."""
        r1, c1, r2, c2 = self._win._selected_bounds()
        sheet = self._win._doc.workbook.sheet
        series: list[tuple[str, list[float]]] = []
        for c in range(c1, c2 + 1):
            values = (sheet.get_value(r, c) for r in range(r1, r2 + 1))
            col = [float(v) for v in values if _is_number(v)]
            if col:
                series.append((f"Column {index_to_col(c)}", col))
        return series

    # --- plots ---------------------------------------------------------------

    def _plot_expr(self, _checked: bool = False, *, speak: bool = True) -> None:
        try:
            xmin, xmax = float(self._xmin.text()), float(self._xmax.text())
        except ValueError:
            xmin = xmax = math.nan
        if not (math.isfinite(xmin) and math.isfinite(xmax)):
            self._error("the range of x needs two numbers")
            return
        try:
            pts = sample(self._expr.text(), xmin, xmax, 240)
        except (GraphError, ValueError) as exc:
            self._error(exc)
            return
        if all(y is None for _x, y in pts):
            self._error("the function has no values in this range")
            return
        self._canvas.set_points(pts)
        name = f"Graph of {self._expr.text().strip()}"
        words = chart_words(from_series([("y", pts)], title=name, x_axis=Axis("x")))
        self._shown(name, words, speak)

    def _plot_selection(self) -> None:
        r1, c1, r2, _c2 = self._win._selected_bounds()
        sheet = self._win._doc.workbook.sheet
        values = [sheet.get_value(r, c1) for r in range(r1, r2 + 1)]
        pts = [(float(i), float(v)) for i, v in enumerate(values) if _is_number(v)]
        if not pts:
            self._error("the selection has no numbers")
            return
        self._canvas.set_points(pts)
        column = self._column()
        name = f"Plot of {column}"
        self._shown(name, chart_words(from_series([(column, values)], title=name)))

    def _plot_histogram(self) -> None:
        data = self._read_selection_series()
        if len(data) < 2:
            self._error("select at least 2 numbers")
            return
        nbins = max(5, min(40, int(math.sqrt(len(data))) + 1))
        column = self._column()
        name = f"Histogram of {column}"
        words = chart_words(from_series([(column, data)], kind="histogram",
                                        title=name, bins=nbins))
        bins = words.table.rows             # draw the same bins the table lists
        self._canvas.set_bars([low for low, _high, _n in bins] + [bins[-1][1]],
                              [n for _low, _high, n in bins],
                              f"{name}, {len(data)} values, {nbins} bins")
        self._shown(name, words)

    def _plot_spectrum(self) -> None:
        from ...core.science.fft import FFTError, rfft_magnitude

        data = self._read_selection_series()
        if len(data) < 2:
            self._error("select at least 2 numbers")
            return
        try:
            # sample_rate = len(data) -> x-axis is the cycle/bin index (peak = harmonic #)
            freqs, mags = rfft_magnitude(data, float(len(data)))
        except FFTError as exc:
            self._error(exc)
            return
        pts = list(zip(freqs, mags))
        self._canvas.set_points(pts)
        name = f"Spectrum of {self._column()}"
        words = chart_words(from_series([("Magnitude", pts)], title=name,
                                        x_axis=Axis("Cycle")))
        first, second = sorted(pts, key=lambda pt: -pt[1])[:2]
        self._shown(name, Description(
            f"Strongest at {first[0]:g} cycles, then at {second[0]:g}",
            words.long, words.table))

    def _plot_spectrogram(self) -> None:
        from ...core.science.spectral import SpectralError, spectrogram

        data = self._read_selection_series()
        frame = 64 if len(data) >= 128 else max(8, len(data) // 4)
        if len(data) < 16:
            self._error("select at least 16 numbers")
            return
        try:
            times, freqs, power_db = spectrogram(data, frame_size=frame, sample_rate=1.0)
        except SpectralError as exc:
            self._error(exc)
            return
        self._canvas.set_heatmap(power_db)
        name = f"Spectrogram of {self._column()}"
        rows = tuple(f"{f:.4g}" for f in freqs)
        self._shown(name, chart_words(from_series(
            [Series(f"From sample {int(t) + 1}", tuple(mags), rows)
             for t, mags in zip(times, power_db)],
            kind="heatmap", title=f"{name}, in decibels",
            y_axis=Axis("Cycles per sample"))))

    def _plot_scatter_cols(self) -> None:
        from ...core.format.colormap import colorize

        m, note = self._read_matrix(3)
        if len(m) < 2 or len(m[0]) < 2:
            self._error("select 2 rows and 2 columns or more")
            return
        x_name, y_name = self._column(), self._column(1)
        name = f"Scatter of {y_name} against {x_name}"
        words = chart_words(from_series([(y_name, [(r[0], r[1]) for r in m])],
                                        kind="scatter", title=name, x_axis=Axis(x_name)))
        long, table, label = [words.long, note], words.table, ""
        if len(m[0]) > 2:
            third = [r[2] for r in m]
            lo, hi = min(third), max(third)
            dots = [Dot(r[0], r[1], colorize(r[2], lo, hi, "viridis"),
                        3.0 + 6.0 * ((r[2] - lo) / (hi - lo) if hi > lo else 0.0))
                    for r in m]
            label = f"Size and color show {self._column(2)}"
            long.append(f"{label}.")
            table = Table((*table.headers, self._column(2)),
                          tuple((*row, v) for row, v in zip(table.rows, third)))
        else:
            dots = [Dot(r[0], r[1]) for r in m]
        self._canvas.set_scatter(dots, label)
        self._shown(name, Description(words.summary, _lines(*long), table))

    def _plot_regression(self) -> None:
        """Scatter 2 columns (x, y) and overlay the least-squares fit line."""
        m, note = self._read_matrix(2)
        if len(m) < 2 or len(m[0]) < 2:
            self._error("select 2 columns, x then y")
            return
        xs = [r[0] for r in m]
        ys = [r[1] for r in m]
        n = len(xs)
        sx_, sy_ = sum(xs), sum(ys)
        sxx = sum(x * x for x in xs)
        sxy = sum(x * y for x, y in zip(xs, ys))
        denom = n * sxx - sx_ * sx_
        if denom == 0:
            self._error("every x is the same, so no line fits")
            return
        slope = (n * sxy - sx_ * sy_) / denom
        intercept = (sy_ - slope * sx_) / n
        # r squared
        ybar = sy_ / n
        ss_tot = sum((y - ybar) ** 2 for y in ys) or 1.0
        ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
        r2 = 1 - ss_res / ss_tot
        x_name, y_name = self._column(), self._column(1)
        name = f"Regression of {y_name} on {x_name}"
        words = chart_words(from_series([(y_name, list(zip(xs, ys)))], kind="scatter",
                                        title=name, x_axis=Axis(x_name)))
        sign = "minus" if intercept < 0 else "plus"
        fit = f"Fit line: y is {slope:.4g} times x {sign} {abs(intercept):.4g}."
        table = Table((*words.table.headers, "Fitted"),
                      tuple((*row, slope * x + intercept)
                            for row, x in zip(words.table.rows, xs)))
        summary = f"Slope {slope:.4g}, r squared {r2:.4f}"
        self._canvas.set_scatter([Dot(x, y) for x, y in zip(xs, ys)], summary,
                                 line=(slope, intercept))
        self._shown(name, Description(summary, _lines(words.long, fit, note), table))

    def _plot_pca_scatter(self) -> None:
        from ...core.science import ml

        m, note = self._read_matrix()
        if len(m) < 2 or len(m[0]) < 2:
            self._error("select 2 rows and 2 columns or more")
            return
        try:
            _comps, ratio, transformed = ml.pca(m, 2)
        except ml.MLError as exc:
            self._error(exc)
            return
        pts = [(t[0], t[1] if len(t) > 1 else 0.0) for t in transformed]
        summary = f"PCA, {sum(ratio[:2]) * 100:.0f} percent of variance shown"
        name = "PCA scatter of the selection"
        words = chart_words(from_series([("Component 2", pts)], kind="scatter",
                                        title=name, x_axis=Axis("Component 1")))
        shares = " ".join(f"Component {i} holds {r * 100:.0f} percent of the variance."
                          for i, r in enumerate(ratio[:2], 1))
        self._canvas.set_scatter([Dot(x, y) for x, y in pts], summary)
        self._shown(name, Description(summary, _lines(words.long, shares, note), words.table))

    def _plot_cluster_scatter(self) -> None:
        from ...core.format.colormap import colorize
        from ...core.science import cluster, ml

        m, note = self._read_matrix()
        if len(m) < 2:
            self._error("select 2 rows of numbers or more")
            return
        try:
            k = max(1, int(float(self._k.text())))
        except (ValueError, OverflowError):
            self._error("the number of clusters is not a number")
            return
        try:
            labels, _cent, _inertia = cluster.kmeans(m, k, seed=0)
        except (cluster.ClusterError, ValueError) as exc:
            self._error(exc)
            return
        # 2-D coords for display: first 2 features, or PCA-project when >2 features
        axes = (self._column(), self._column(1))
        if len(m[0]) >= 3:
            try:
                _c, _r, found = ml.pca(m, 2)
                coords = [(t[0], t[1] if len(t) > 1 else 0.0) for t in found]
                axes = ("Component 1", "Component 2")
            except ml.MLError:
                coords = [(row[0], row[1]) for row in m]
        elif len(m[0]) == 2:
            coords = [(row[0], row[1]) for row in m]
        else:
            coords = [(row[0], 0.0) for row in m]
            axes = (axes[0], "Always 0")
        groups = {c: [pt for pt, label in zip(coords, labels) if label == c]
                  for c in sorted(set(labels))}
        dots = [Dot(x, y, colorize(c, 0, max(1, k - 1), "viridis"),
                    shape=_SHAPES[c % len(_SHAPES)])
                for (x, y), c in zip(coords, labels)]
        middles = [(sum(x for x, _ in g) / len(g), sum(y for _, y in g) / len(g),
                    f"Cluster {c + 1}") for c, g in groups.items()]
        name = "Cluster scatter of the selection"
        words = chart_words(from_series(
            [(f"Cluster {c + 1}", g) for c, g in groups.items()], kind="scatter",
            title=name, x_axis=Axis(axes[0]), y_axis=Axis(axes[1])))
        sizes = " ".join(f"Cluster {c + 1} has {_count(len(g), 'point', 'points')}."
                         for c, g in groups.items())
        self._canvas.set_scatter(dots, "One shape per cluster", labels=middles)
        self._shown(name, Description(
            f"{_count(len(groups), 'cluster', 'clusters')}, {len(m)} points",
            _lines(words.long, sizes, note), words.table))

    def _plot_roc(self) -> None:
        from ...core.science import metrics

        m, note = self._read_matrix(2)
        if len(m) < 2 or len(m[0]) < 2:
            self._error("select 2 columns, label then score")
            return
        try:
            fpr, tpr, _thr = metrics.roc_curve([r[0] for r in m], [r[1] for r in m])
            area = metrics.auc(fpr, tpr)
        except metrics.MetricsError as exc:
            self._error(exc)
            return
        self._canvas.set_roc(fpr, tpr, area)
        name = "ROC curve of the selection"
        words = chart_words(from_series([("True positive rate", list(zip(fpr, tpr)))],
                                        title=name, x_axis=Axis("False positive rate")))
        self._shown(name, Description(f"Area under the curve {area:.3f}",
                                      _lines(words.long, note), words.table))

    # --- distribution charts (pure-stdlib SVG, saved to disk) ---------------

    def _save_svg(self, svg: str, default_name: str, what: str) -> None:
        """Prompt for a path, write ``svg`` and say so, with ``what`` it holds."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Export chart as SVG", default_name, "SVG image (*.svg)")
        if not path:
            return
        try:
            Path(path).write_text(svg, encoding="utf-8")
        except OSError as exc:
            self._error(f"not saved. {exc.strerror or 'The file cannot be written'}")
            return
        self._say(f"Saved {Path(path).name}, {what}")

    def _save_columns(self, draw, title: str, default_name: str) -> None:
        series = self._read_column_series()
        if not series:
            self._error("select a column of numbers")
            return
        self._save_svg(draw(series, title=title), default_name, f"{len(series)} series")

    def _plot_box(self) -> None:
        from ...core.science import chartsvg

        self._save_columns(chartsvg.box_svg, "Box-and-whisker", "box.svg")

    def _plot_violin(self) -> None:
        from ...core.science import chartsvg

        self._save_columns(chartsvg.violin_svg, "Violin (KDE)", "violin.svg")

    def _plot_ecdf(self) -> None:
        from ...core.science import chartsvg

        self._save_columns(chartsvg.ecdf_svg, "Empirical CDF", "ecdf.svg")

    def _plot_qq(self) -> None:
        from ...core.science import chartsvg

        data = self._read_selection_series()
        if len(data) < 2:
            self._error("select at least 2 numbers")
            return
        self._save_svg(chartsvg.qq_svg(data, title="Normal Q-Q"), "qq.svg",
                       f"{len(data)} values")

    def _plot_heatmap(self) -> None:
        from ...core.science import chartsvg

        m, note = self._read_matrix()
        if not m:
            self._error("the selection has no numbers")
            return
        what = f"{len(m)} by {len(m[0])} cells"
        self._save_svg(chartsvg.heatmap_svg(m, title="Heatmap"), "heatmap.svg",
                       f"{what}. {note}" if note else what)


def _lines(*parts: str) -> str:
    return "\n".join(part for part in parts if part)
