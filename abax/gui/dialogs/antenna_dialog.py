"""Antenna pattern viewer — a QPainter polar plot of the analytic patterns from
:mod:`abax.core.science.antenna` (Phase A), with directivity / beamwidth readout.

Pick a half-wave or full-wave dipole, or a uniform linear array (set N, element
spacing in wavelengths, and progressive phase). The E-plane pattern is drawn with
the antenna axis vertical (nulls top/bottom for a dipole). The plot has a bearing
cursor on the arrow keys; bearing 0 is along the antenna's axis.
"""

from __future__ import annotations

import math
from pathlib import Path

from ._held_key import say_after_key, settle_timer
from .._qtcompat import (
    QColor,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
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
from ..announce import ERROR, RESULT, announcer_for
from ..chart_access import make_described, set_description


def _signed(value: float) -> str:
    """One decimal, with a minus a screen reader cannot skip."""
    text = f"{abs(value):.1f}"
    return f"minus {text}" if value < 0 and float(text) else text


class PolarPlot(QWidget):
    """Polar plot of ``[(angle, value 0..1)]``, with a bearing cursor.

    The arrow keys move the cursor and speak the bearing and the gain there;
    the description gives the peak, the front-to-back ratio when the caller has
    one, and the keys. The first sample is at the top, angles run clockwise.
    """

    #: Degrees moved by Left and Right. Up and Down move one sample.
    STEP = 5
    KEYS = ("Left and Right arrows move 5 degrees, Up and Down 1, "
            "Home goes to 0, End to the last, P to the peak.")
    #: Levels this far below the peak are called a null.
    NULL_DB = -40.0

    def __init__(self, parent=None, window=None) -> None:
        super().__init__(parent)
        self._win = window
        self.setMinimumSize(300, 300)
        make_described(self, "Antenna pattern plot")
        self._samples: list = []
        self._levels: list[float] = []
        self._peak_dbi: float | None = None
        self._word = "Bearing"
        self._cursor = 0
        self._settled = settle_timer(self, self._say_reading)
        set_description(self, "No pattern to show.")

    def set_samples(self, samples: list, *, decibels: bool = False,
                    floor_db: float = -40.0, peak_dbi: float | None = None,
                    front_to_back_db: float | None = None,
                    word: str = "Bearing", note: str = "") -> None:
        """Plot ``samples`` and put the cursor on the peak.

        ``decibels`` says the values are dB mapped from ``floor_db``..0 onto
        0..1 (the modeler's cuts) and not linear field strength. ``peak_dbi``
        is the gain at the peak; without it levels are read relative to the
        peak. ``word`` names the angle ("Bearing", or "Angle" for an elevation
        cut), and ``note`` is added to the description.
        """
        self._samples = list(samples)
        top = max((v for _, v in self._samples), default=0.0)

        def level(v: float) -> float:
            if v <= 0.0 or top <= 0.0:
                return -math.inf
            if decibels:
                return (v - top) * -floor_db
            return 20.0 * math.log10(v / top)

        self._levels = [level(v) for _, v in self._samples]
        self._peak_dbi = peak_dbi if peak_dbi is None or math.isfinite(peak_dbi) else None
        self._word = word
        self._cursor = self._peak_index()
        set_description(self, self._describe(front_to_back_db, note))
        self.update()

    # --- in words -------------------------------------------------------------

    def _last(self) -> int:
        """The last bearing to stop on: a closing sample at 360 repeats 0."""
        n = len(self._samples)
        closed = n > 1 and math.isclose(
            self._samples[-1][0] - self._samples[0][0], 2.0 * math.pi)
        return n - 2 if closed else n - 1

    def _peak_index(self) -> int:
        # Rounded, so noise in the last digits cannot move an even pattern's peak.
        stops = range(self._last() + 1)
        return max(stops, key=lambda i: round(self._levels[i], 6), default=0)

    def _degrees(self, i: int) -> str:
        return f"{round(math.degrees(self._samples[i][0]), 1):g}"

    def _gain(self, i: int) -> str:
        level = self._levels[i]
        if level <= self.NULL_DB:
            return "null, 40 dB or more down"
        if self._peak_dbi is not None:
            return f"gain {_signed(self._peak_dbi + level)} dBi"
        return f"{abs(level):.1f} dB below the peak" if level <= -0.05 else "the peak"

    def reading(self) -> str:
        """What the cursor is on, for example ``Bearing 90, gain 5.2 dBi``."""
        if not self._samples:
            return "No pattern to show"
        return f"{self._word} {self._degrees(self._cursor)}, {self._gain(self._cursor)}"

    def _half_power_degrees(self) -> float:
        """How much of the circle is at half power or more, all lobes together."""
        above = [level - 10.0 * math.log10(0.5) for level in
                 (max(v, 2 * self.NULL_DB) for v in self._levels[:self._last() + 1])]
        total = 0.0
        for a, b in zip(above, above[1:] + above[:1]):
            if a >= 0.0 and b >= 0.0:
                total += 1.0
            elif a >= 0.0 or b >= 0.0:              # an edge: where it crosses
                total += max(a, b) / abs(a - b)
        return 360.0 * total / len(above)

    def _describe(self, front_to_back_db: float | None, note: str) -> str:
        stops = range(self._last() + 1)
        if not self._samples or max(self._levels) == -math.inf:
            return "No pattern to show."
        peak = self._peak_index()
        where = f"at {self._word.lower()} {self._degrees(peak)}"
        parts = [f"Peak gain {_signed(self._peak_dbi)} dBi {where}."
                 if self._peak_dbi is not None else f"Peak {where}."]
        if front_to_back_db is not None:
            parts.append(f"Front-to-back {_signed(front_to_back_db)} dB."
                         if math.isfinite(front_to_back_db)
                         else "Front-to-back: nothing to the rear.")
        weak = min(stops, key=lambda i: round(self._levels[i], 6))
        down = -self._levels[weak]
        if down < 0.05:
            parts.append("The same all the way around.")
        else:
            much = "40 dB or more" if down >= -self.NULL_DB else f"{down:.1f} dB"
            parts.append(f"Weakest at {self._word.lower()} {self._degrees(weak)}, "
                         f"{much} down.")
            parts.append(f"Within 3 dB of the peak over "
                         f"{self._half_power_degrees():.0f} degrees in total.")
        if note:
            parts.append(note)
        parts.append(self.KEYS)
        return " ".join(parts)

    # --- the bearing cursor ---------------------------------------------------

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        key, keys = event.key(), Qt.Key
        plain = not event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                         | Qt.KeyboardModifier.AltModifier)
        if not (plain and self._samples):
            super().keyPressEvent(event)
            return
        stops = self._last() + 1
        wide = max(1, round(stops * self.STEP / 360.0))
        moves = {keys.Key_Right: wide, keys.Key_Left: -wide,
                 keys.Key_Up: 1, keys.Key_Down: -1}
        places = {keys.Key_Home: 0, keys.Key_End: stops - 1, keys.Key_P: self._peak_index()}
        if key in moves:
            self._cursor = (self._cursor + moves[key]) % stops
        elif key in places:
            self._cursor = places[key]
        else:
            super().keyPressEvent(event)
            return
        event.accept()
        self.update()
        say_after_key(self._settled, event, self._say_reading)

    def _say_reading(self) -> None:
        announcer_for(self._win).say(self.reading(), RESULT, source=self,
                                     show=lambda _text: self.update())

    # --- the picture ----------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        radius = min(w, h) / 2.0 - 16.0
        cx, cy = w / 2.0, h / 2.0
        grid = self.palette().windowText().color()

        faint = QColor(grid)
        faint.setAlpha(90)
        p.setPen(QPen(faint, 1.0))
        for frac in (0.25, 0.5, 0.75, 1.0):
            p.drawEllipse(QPointF(cx, cy), radius * frac, radius * frac)
        for deg in range(0, 360, 30):
            a = math.radians(deg)
            p.drawLine(QPointF(cx, cy),
                       QPointF(cx + radius * math.sin(a), cy - radius * math.cos(a)))

        if self._samples:
            p.setPen(QPen(self.palette().highlight().color(), 2.0))
            path = QPainterPath()
            for i, (th, mag) in enumerate(self._samples):
                x = cx + mag * radius * math.sin(th)
                y = cy - mag * radius * math.cos(th)
                (path.moveTo if i == 0 else path.lineTo)(QPointF(x, y))
            path.closeSubpath()
            p.drawPath(path)
        if self.hasFocus():
            if self._samples:                       # the bearing cursor, and its words
                th = self._samples[self._cursor][0]
                pen = QPen(grid, 1.5)
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawLine(QPointF(cx, cy), QPointF(cx + radius * math.sin(th),
                                                    cy - radius * math.cos(th)))
                p.drawText(QPointF(6, h - 6), self.reading())
            p.setPen(QPen(self.palette().highlight().color(), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(1, 1, w - 2, h - 2))
        p.end()


class AntennaDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        self.setWindowTitle("Antenna pattern")
        self.resize(580, 440)
        self._build()
        self._plot()

    def _build(self) -> None:
        outer = QHBoxLayout(self)
        self._plotw = PolarPlot(self, window=self._win)
        outer.addWidget(self._plotw, 1)

        side = QVBoxLayout()
        form = QFormLayout()
        self._kind = QComboBox(self)
        self._kind.addItems(["Half-wave dipole", "Full-wave dipole", "Linear array"])
        self._kind.currentIndexChanged.connect(self._plot)
        self._n = QLineEdit("4", self)
        self._spacing = QLineEdit("0.5", self)
        self._phase = QLineEdit("0", self)
        self._freq = QLineEdit("300", self)         # MHz, only used for NEC export
        # Re-plot live as the values change (Enter or focus-out), not just on Plot.
        for edit in (self._n, self._spacing, self._phase):
            edit.editingFinished.connect(self._plot)
            edit.returnPressed.connect(self._plot)
        form.addRow("Pattern:", self._kind)
        form.addRow("Array elements:", self._n)
        form.addRow("Spacing (wavelengths):", self._spacing)
        form.addRow("Phase (degrees):", self._phase)
        form.addRow("Frequency (MHz, for NEC):", self._freq)
        side.addLayout(form)
        btn = QPushButton("Plot", self)
        btn.clicked.connect(self._plot_pressed)
        side.addWidget(btn)

        exports = QHBoxLayout()
        svg_btn = QPushButton("Export SVG...", self)
        svg_btn.clicked.connect(self._export_svg)
        nec_btn = QPushButton("Export NEC...", self)
        nec_btn.clicked.connect(self._export_nec)
        exports.addWidget(svg_btn)
        exports.addWidget(nec_btn)
        side.addLayout(exports)

        self._readout = QLabel(self)
        self._readout.setWordWrap(True)
        side.addWidget(self._readout, 1)
        outer.addLayout(side)

    def field_fn(self):
        """The selected pattern's field function (UI-free; testable)."""
        from ...core.science import antenna

        i = self._kind.currentIndex()
        if i == 0:
            return antenna.half_wave_dipole()
        if i == 1:
            return antenna.full_wave_dipole()
        n = max(1, int(float(self._n.text())))
        return antenna.linear_array(n, float(self._spacing.text()), float(self._phase.text()))

    def _plot(self) -> bool:
        """Draw the pattern and write the readout; False if a value is not a number."""
        from ...core.science import antenna

        try:
            f = self.field_fn()
        except (ValueError, OverflowError):
            self._readout.setText("Array elements, spacing and phase must be numbers.")
            return False
        samples = antenna.pattern_samples(f, count=361)
        gain = antenna.gain_dbi(f)
        self._plotw.set_samples(
            samples, peak_dbi=gain, front_to_back_db=self._front_to_back(samples),
            note="Bearing 0 is along the antenna's axis.")
        self._readout.setText(
            f"Directivity: {gain:.2f} dBi\n"
            f"Half-power beamwidth: {antenna.half_power_beamwidth(f):.1f} degrees")
        return True

    def _plot_pressed(self) -> None:
        """The Plot button: the same, and say what came of it."""
        ok = self._plot()
        announcer_for(self._win).say(
            self._readout.text().replace("\n", ", "), RESULT if ok else ERROR,
            source=self, show=lambda _text: None)      # the readout shows it

    def _front_to_back(self, samples: list) -> float | None:
        """Along the axis, for an array; None where front and back are alike."""
        if self._kind.currentIndex() != 2:
            return None
        ends = samples[0][1], samples[len(samples) // 2][1]
        front, back = max(ends), min(ends)
        if front < max(v for _, v in samples) * math.sqrt(0.5):
            return None                             # the main beam is not off an end
        if back <= 0.0:
            return math.inf
        ratio = 20.0 * math.log10(front / back)
        return ratio if ratio >= 0.05 else None

    def nec_geometry(self, segments: int = 10):
        """``(wires, feeds)`` in wavelengths for the current antenna, for a NEC deck.

        Dipoles are one z-directed wire; a linear array is N half-wave dipoles along
        x with the progressive phase carried as complex feed voltages. UI-free."""
        i = self._kind.currentIndex()
        seg = max(2, segments + (segments & 1))          # even -> node at center
        center = seg // 2

        def dipole(length: float, x: float = 0.0):
            half = length / 2.0
            dz = length / seg
            return [(x, 0.0, -half + k * dz) for k in range(seg + 1)]

        if i == 0:
            return [dipole(0.5)], [(0, center, 1.0)]
        if i == 1:
            return [dipole(1.0)], [(0, center, 1.0)]
        n = max(1, int(float(self._n.text())))
        spacing = float(self._spacing.text())
        phase = math.radians(float(self._phase.text()))
        wires = [dipole(0.5, x=m * spacing) for m in range(n)]
        feeds = [(m, center, complex(math.cos(m * phase), math.sin(m * phase)))
                 for m in range(n)]
        return wires, feeds

    def _export_svg(self) -> None:
        from ...core.science import antenna

        try:
            samples = antenna.pattern_samples(self.field_fn(), count=361)
        except ValueError:
            QMessageBox.warning(self, "Export SVG", "Fix the array values first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export pattern as SVG", "antenna.svg", "SVG image (*.svg)")
        if not path:
            return
        svg = antenna.polar_svg(samples, title=self._kind.currentText())
        try:
            Path(path).write_text(svg, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Export SVG", str(exc))
            return
        self._readout.setText(self._readout.text() + f"\nSaved SVG: {Path(path).name}")
        self._win._set_status(f"Saved SVG: {Path(path).name}", RESULT)

    def _export_nec(self) -> None:
        from ...core.science import nec

        try:
            wires, feeds = self.nec_geometry()
            freq = float(self._freq.text())
            if freq <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Export NEC",
                                "Array values and a positive frequency are required.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export NEC deck", "antenna.nec", "NEC decks (*.nec)")
        if not path:
            return
        deck = nec.to_nec(wires, feeds, freq, comment=f"abax {self._kind.currentText()}")
        try:
            Path(path).write_text(deck, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Export NEC", str(exc))
            return
        self._readout.setText(self._readout.text() + f"\nSaved NEC: {Path(path).name}")
        self._win._set_status(f"Saved NEC: {Path(path).name}", RESULT)
