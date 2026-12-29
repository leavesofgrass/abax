"""Smith chart — plot a load impedance, its constant-VSWR circle, and the path
of each L-network that matches it.

Enter a load Z = R + jX on a system impedance Z0 and a frequency. The dialog
plots the load's reflection coefficient Γ with its constant-VSWR circle, reports
Γ (rectangular and polar), VSWR, return loss and mismatch loss, and lists every
lossless L-network that brings the *complex* load to Z0 — including the load's
reactance, which the previous version ignored. Choose a solution to draw its
path: a series element moves along a constant-resistance circle, a shunt
element along a constant-conductance circle, ending at the chart center.

Accessibility: the chart is keyboard-focusable, labeled, and carries a written
description of everything drawn (updated on every change, and announced to
assistive technology); the arrow keys step along the match, one element at a
time, speaking the element, the impedance and the VSWR; the readout is a read-only text area a screen reader
can move through line by line. Colors come from the theme palette, and every
mark on the chart is also labeled in text.
"""

from __future__ import annotations

import math

from ._held_key import say_after_key, settle_timer
from .._qtcompat import (
    QBrush,
    QColor,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPainter,
    QPainterPath,
    QPen,
    QPlainTextEdit,
    QPointF,
    QPushButton,
    QRectF,
    Qt,
    QVBoxLayout,
    QWidget,
)
from ..announce import ERROR, RESULT, announcer_for
from ..chart_access import make_described, set_description
from ...core.science import rf

_R_CIRCLES = (0.2, 0.5, 1.0, 2.0, 5.0)
_X_ARCS = (0.2, 0.5, 1.0, 2.0, 5.0)


def fmt_component(c: dict) -> str:
    """An L-network element as text (``L = 38.98 nH`` / ``C = 0.923 pF``)."""
    if c["type"] == "L":
        hy = c["henrys"]
        return f"L = {hy * 1e9:.4g} nH" if hy < 1e-6 else f"L = {hy * 1e6:.4g} µH"
    if c["type"] == "C":
        fa = c["farads"]
        return f"C = {fa * 1e12:.4g} pF" if fa < 1e-9 else f"C = {fa * 1e9:.4g} nF"
    return "none"


def describe_solution(i: int, sol: dict) -> str:
    """One matching network in words, source-side element last."""
    if sol["topology"] == "none":
        return "Already matched: no network needed"
    for one, other in (("series", "shunt"), ("shunt", "series")):
        if sol[other]["type"] == "none":
            return f"{i}: {one} {fmt_component(sol[one])} at the load"
    if sol["topology"] == "shunt-at-load":
        return (f"{i}: shunt {fmt_component(sol['shunt'])} across the load, then series "
                f"{fmt_component(sol['series'])} toward the source")
    return (f"{i}: series {fmt_component(sol['series'])} at the load, then shunt "
            f"{fmt_component(sol['shunt'])} toward the source")


def _number(value: float) -> str:
    """One decimal, or two figures when that would round a small value away."""
    if abs(value) < 1e-6:
        return "0"
    return f"{round(value, 1):g}" if abs(value) >= 1.0 else f"{value:.2g}"


def say_impedance(z: complex) -> str:
    """``75 plus j25 ohms``."""
    size = _number(abs(z.imag))
    sign = "minus" if z.imag < 0 and size != "0" else "plus"
    return f"{_number(z.real)} {sign} j{size} ohms"


def say_vswr(z: complex, z0: float) -> str:
    vswr = rf.vswr_from_gamma(abs(rf.reflection_coefficient(z, z0)))
    return f"VSWR {vswr:.2f} to 1" if vswr < 1e6 else "VSWR infinite"


def match_stops(zl: complex, sol: dict) -> list[tuple[str, complex]]:
    """The load, then each element added on the way to Z0, with the impedance
    reached: ``[("Load", z), ("Shunt inductor 512 nH", z), ...]``."""
    order = (("shunt", "series") if sol["topology"] == "shunt-at-load"
             else ("series", "shunt"))
    stops, z = [("Load", zl)], zl
    for place in order:
        part = sol[place]
        if part["type"] == "none":
            continue
        if place == "series":
            z = z + 1j * sol["series_x"]
        else:
            z = 1.0 / (1.0 / z + 1j * sol["shunt_b"])
        word = "inductor" if part["type"] == "L" else "capacitor"
        value = fmt_component(part).split(" = ")[1].replace("µ", "u")
        stops.append((f"{place.capitalize()} {word} {value}", z))
    return stops


def analyse(r: float, x: float, z0: float, freq_hz: float) -> dict:
    """Everything the dialog shows, UI-free: Γ, VSWR, losses, match solutions,
    their paths, and the chart description."""
    zl = complex(r, x)
    g = rf.reflection_coefficient(zl, z0)
    mag = abs(g)
    ang = math.degrees(math.atan2(g.imag, g.real))
    vswr = rf.vswr_from_gamma(mag)
    rl = rf.return_loss_db(mag)
    ml = rf.mismatch_loss_db(mag)
    try:
        sols = rf.l_match_complex(zl, z0, freq_hz)
        match_error = ""
    except ValueError as exc:
        sols, match_error = [], str(exc)
    paths = [rf.match_path(zl, s, z0) for s in sols]
    vswr_txt = "infinite" if math.isinf(vswr) else f"{vswr:.2f}:1"
    rl_txt = "infinite (matched)" if math.isinf(rl) else f"{rl:.2f} dB"
    lines = [
        f"Load Z = {r:g} {'+' if x >= 0 else '−'} j{abs(x):g} Ω on Z0 = {z0:g} Ω "
        f"(normalized {r / z0:.3g} {'+' if x >= 0 else '−'} j{abs(x) / z0:.3g})",
        f"Γ = {g.real:.4f} {'+' if g.imag >= 0 else '−'} j{abs(g.imag):.4f}",
        f"|Γ| = {mag:.4f} at {ang:.1f}°",
        f"VSWR = {vswr_txt}",
        f"Return loss = {rl_txt}",
        f"Mismatch loss = {ml:.3f} dB",
        "",
        f"L-network matches at {freq_hz / 1e6:g} MHz:",
    ]
    lines += ([f"  {describe_solution(i, s)}" for i, s in enumerate(sols, 1)]
              or [f"  (none: {match_error or 'no lossless L-network exists'})"])
    where = ("the center (matched)" if mag < 1e-9 else
             f"{mag:.2f} of the way from the center to the edge, at {ang:.0f} degrees, in the "
             f"{'upper (inductive)' if g.imag > 0 else 'lower (capacitive)' if g.imag < 0 else 'resistive'} "
             "half")
    desc = (f"Smith chart for a load of {r:g} {'plus' if x >= 0 else 'minus'} j{abs(x):g} "
            f"ohms on {z0:g} ohms. The load point is {where}. "
            f"The dashed constant-VSWR circle through it marks VSWR {vswr_txt}; "
            f"return loss {rl_txt}.")
    return {"gamma": g, "vswr": vswr, "solutions": sols, "paths": paths,
            "load": zl, "z0": z0, "stops": [match_stops(zl, s) for s in sols],
            "lines": lines, "description": desc}


class SmithChart(QWidget):
    """A focusable Smith-chart canvas: grid, load point, constant-VSWR circle,
    and an optional match path, all labeled in text. The arrow keys step
    along the path."""

    def __init__(self, parent=None, window=None) -> None:
        super().__init__(parent)
        self._win = window
        self.setMinimumSize(300, 300)
        make_described(self, "Smith chart")
        self._stops: list[tuple[str, complex]] = []
        self._z0 = 50.0
        self._cursor = 0
        self._settled = settle_timer(self, self._say_reading)
        self._load: complex | None = None
        self._vswr_label = ""
        self._path: list[complex] = []
        self._path_label = ""

    def set_state(self, gamma: complex | None, vswr_label: str = "",
                  path: list[complex] | None = None, path_label: str = "",
                  stops: list[tuple[str, complex]] | None = None,
                  z0: float = 50.0) -> None:
        self._load = gamma
        self._vswr_label = vswr_label
        self._path = list(path or [])
        self._path_label = path_label
        self._stops = list(stops or [])
        self._z0 = z0
        self._cursor = 0
        self.update()

    def reading(self) -> str:
        """The step the cursor is on: element, impedance, VSWR."""
        if not self._stops:
            return "Nothing plotted"
        name, z = self._stops[self._cursor]
        return f"{name}, {say_impedance(z)}, {say_vswr(z, self._z0)}"

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        keys = Qt.Key
        last = max(0, len(self._stops) - 1)
        places = {keys.Key_Right: self._cursor + 1, keys.Key_Down: self._cursor + 1,
                  keys.Key_Left: self._cursor - 1, keys.Key_Up: self._cursor - 1,
                  keys.Key_Home: 0, keys.Key_End: last}
        if event.key() not in places or event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            super().keyPressEvent(event)
            return
        event.accept()
        self._cursor = min(last, max(0, places[event.key()]))
        self.update()
        say_after_key(self._settled, event, self._say_reading)

    def _say_reading(self) -> None:
        announcer_for(self._win).say(self.reading(), RESULT, source=self,
                                     show=lambda _text: self.update())

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        ink = pal.windowText().color()
        accent = pal.highlight().color()
        w, h = self.width(), self.height()
        radius = min(w, h) / 2.0 - 16.0
        cx, cy = w / 2.0, h / 2.0

        def xy(g: complex) -> QPointF:
            return QPointF(cx + g.real * radius, cy - g.imag * radius)

        unit = QPainterPath()
        unit.addEllipse(QPointF(cx, cy), radius, radius)
        faint = QColor(ink)
        faint.setAlpha(70)
        p.save()
        p.setClipPath(unit)
        p.setPen(QPen(faint, 1.0))
        for r in _R_CIRCLES:                       # constant-resistance circles
            rad = radius / (r + 1.0)
            p.drawEllipse(QPointF(cx + (r / (r + 1.0)) * radius, cy), rad, rad)
        for x in _X_ARCS:                          # constant-reactance arcs (±)
            rad = radius / x
            p.drawEllipse(QPointF(cx + radius, cy - (1.0 / x) * radius), rad, rad)
            p.drawEllipse(QPointF(cx + radius, cy + (1.0 / x) * radius), rad, rad)
        p.restore()
        p.setPen(QPen(ink, 1.4))
        p.drawPath(unit)
        p.drawLine(QPointF(cx - radius, cy), QPointF(cx + radius, cy))

        # center = matched to Z0
        p.setBrush(QBrush(ink))
        p.drawEllipse(QPointF(cx, cy), 2.5, 2.5)
        p.drawText(QPointF(cx + 5, cy + 14), "Z0")

        if self._load is not None:
            mag = abs(self._load)
            if 0.0 < mag < 1.0:                     # constant-VSWR circle (dashed = threshold-like)
                pen = QPen(ink, 1.0)
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), mag * radius, mag * radius)
                p.drawText(QPointF(cx - 30, cy - mag * radius - 4), self._vswr_label)
            if len(self._path) > 1:                 # the chosen match path
                path = QPainterPath()
                path.moveTo(xy(self._path[0]))
                for g in self._path[1:]:
                    path.lineTo(xy(g))
                p.setPen(QPen(accent, 2.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
                mid = self._path[len(self._path) // 2]
                p.setBrush(QBrush(accent))
                p.setPen(QPen(pal.window().color(), 2.0))
                p.drawEllipse(xy(mid), 3.5, 3.5)
                p.setPen(QPen(ink, 1.0))
                p.drawText(xy(mid) + QPointF(6, -6), self._path_label)
            pt = xy(self._load)                      # load point: marker + surface ring + label
            p.setPen(QPen(pal.window().color(), 2.0))
            p.setBrush(QBrush(accent))
            p.drawEllipse(pt, 5.0, 5.0)
            p.setPen(QPen(ink, 1.0))
            p.drawText(pt + QPointF(8, -8), "Load")

        if self.hasFocus():
            if self._stops:                         # the step cursor, and its words
                z = self._stops[self._cursor][1]
                p.setPen(QPen(ink, 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(xy(rf.reflection_coefficient(z, self._z0)), 8.0, 8.0)
                p.drawText(QPointF(6, h - 6), self.reading())
            p.setPen(QPen(accent, 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(1, 1, w - 2, h - 2))
        p.end()


class SmithDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        self.setWindowTitle("Smith chart")
        self.setAccessibleName("Smith chart")
        self.resize(760, 480)
        self._result: dict | None = None
        self._build()
        self._plot()

    def _build(self) -> None:
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        self._chart = SmithChart(self, window=self._win)
        left.addWidget(self._chart, 1)
        self._summary = QLabel(self)
        self._summary.setWordWrap(True)
        self._summary.setAccessibleName("Smith chart summary")
        self._summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                              | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        left.addWidget(self._summary)
        outer.addLayout(left, 3)

        side = QVBoxLayout()
        form = QFormLayout()
        self._r = QLineEdit("75", self)
        self._x = QLineEdit("25", self)
        self._z0 = QLineEdit("50", self)
        self._freq = QLineEdit("14.2", self)
        for le, label, name in ((self._r, "Load &R (ohms):", "Load resistance in ohms"),
                                (self._x, "Load &X (ohms):",
                                 "Load reactance in ohms, positive inductive"),
                                (self._z0, "&Z0 (ohms):", "System impedance in ohms"),
                                (self._freq, "&Frequency (MHz):", "Frequency in megahertz")):
            le.setAccessibleName(name)
            le.returnPressed.connect(self._plot)
            form.addRow(label, le)
        side.addLayout(form)
        btn = QPushButton("&Plot && match", self)
        btn.clicked.connect(self._plot_pressed)
        side.addWidget(btn)
        self._solution = QComboBox(self)
        self._solution.setAccessibleName("Matching network to draw")
        self._solution.currentIndexChanged.connect(self._draw_solution)
        pick = QLabel("&Draw match:", self)
        pick.setBuddy(self._solution)
        side.addWidget(pick)
        side.addWidget(self._solution)
        self._readout = QPlainTextEdit(self)
        self._readout.setReadOnly(True)
        self._readout.setAccessibleName("Smith chart results")
        side.addWidget(self._readout, 1)
        outer.addLayout(side, 2)

    def gamma(self) -> complex:
        """Reflection coefficient Γ for the current inputs (UI-free; testable)."""
        z0 = float(self._z0.text())
        zl = complex(float(self._r.text()), float(self._x.text()))
        return rf.reflection_coefficient(zl, z0)

    def _plot_pressed(self) -> None:
        """The Plot button: plot, and say what came of it."""
        if not self._plot():
            text, kind = self._summary.text(), ERROR
        else:
            res, kind = self._result, RESULT
            found = sum(s["topology"] != "none" for s in res["solutions"])
            text = say_vswr(res["load"], res["z0"]) + ", " + (
                "already matched" if res["solutions"] and not found
                else "no match found" if not found
                else f"{found} match{'es' if found > 1 else ''} found")
        announcer_for(self._win).say(text, kind, source=self, show=lambda _text: None)

    def _plot(self) -> bool:
        """Work out and draw the load; False if a field is not a usable number."""
        try:
            r, x, z0 = float(self._r.text()), float(self._x.text()), float(self._z0.text())
            freq = float(self._freq.text()) * 1e6
            res = analyse(r, x, z0, freq)
        except (ValueError, ZeroDivisionError, OverflowError) as exc:
            msg = f"Enter numeric R, X, Z0 and frequency ({exc})."
            self._result = None                     # the old load is no longer shown
            self._readout.setPlainText(msg)
            self._summary.setText(msg)
            self._chart.set_state(None)
            set_description(self._chart, msg)
            return False
        self._result = res
        self._readout.setPlainText("\n".join(res["lines"]))
        self._solution.blockSignals(True)
        self._solution.clear()
        self._solution.addItem("None")
        for i, s in enumerate(res["solutions"], 1):
            if s["topology"] != "none":
                self._solution.addItem(describe_solution(i, s))
        self._solution.setCurrentIndex(1 if self._solution.count() > 1 else 0)
        self._solution.blockSignals(False)
        self._draw_solution()
        return True

    def _draw_solution(self) -> None:
        res = self._result
        if res is None:
            return
        idx = self._solution.currentIndex() - 1
        vswr = res["vswr"]
        vswr_label = "" if math.isinf(vswr) else f"VSWR {vswr:.2f}:1"
        desc = res["description"]
        if 0 <= idx < len(res["paths"]):
            sol_text = self._solution.currentText()
            stops = res["stops"][idx]
            self._chart.set_state(res["gamma"], vswr_label, res["paths"][idx],
                                  f"match {idx + 1}", stops, res["z0"])
            detail = sol_text.split(": ", 1)[-1]
            count = len(stops) - 1
            desc += (f" Drawn in the accent color: the path of match {idx + 1} "
                     f"({detail}). Starts at {say_impedance(stops[0][1])}, ends at "
                     f"{say_impedance(stops[-1][1])}, {count} step{'s' * (count != 1)}. "
                     "Left and Right arrows step along it, Home and End go to its ends.")
        else:
            self._chart.set_state(res["gamma"], vswr_label,
                                  stops=[("Load", res["load"])], z0=res["z0"])
            desc += " No match path drawn."
        self._summary.setText(desc)
        set_description(self._chart, desc)
