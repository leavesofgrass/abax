"""Formula dependency viewer — the current cell's precedents or dependents.

Reads the window's current cell and lists its dependency tree, computed by
:mod:`abax.core.deptrace`, one cell to a line: ``B1 5, level 2``. The level
stands in for the lines of a drawn tree, which a screen reader or a Braille
display turns into noise. Toggle the **direction** (Precedents = what the cell
reads; Dependents = what reads it), set the **depth**, and Refresh to recompute
against wherever the cursor now is.

A cell with none says so in its first line. Nothing here mutates the workbook.
"""

from __future__ import annotations

from .._qtcompat import (
    QComboBox,
    QDialog,
    QFont,
    QFontDatabase,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from ..announce import ECHO, RESULT, Kind, announcer_for
from ...core import deptrace
from ...core.reference import to_a1

_DIRECTIONS = ("Precedents", "Dependents")


def _lines(node, level: int = 0) -> list[str]:
    """``node`` and all below it, parents first, each with its level in words."""
    text = f"{node.a1} {node.raw}".rstrip()
    if node.cyclic:
        text += ", cycle"
    if level:
        text += f", level {level}"
    return [text] + [line for child in node.children
                     for line in _lines(child, level + 1)]


class DepTraceDialog(QDialog):
    """Show the current cell's precedent / dependent tree."""

    def __init__(self, window) -> None:
        super().__init__(window if isinstance(window, QWidget) else None)
        self._win = window
        self.setWindowTitle("Dependency trace")
        self.resize(560, 460)
        self._build()
        self._show(ECHO)

    # ------------------------------------------------------------------ #
    def _build(self) -> None:
        root = QVBoxLayout(self)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Direction", self))
        self._direction = QComboBox(self)
        self._direction.setAccessibleName("Direction")
        self._direction.addItems(list(_DIRECTIONS))
        self._direction.currentIndexChanged.connect(lambda _=0: self.refresh())
        bar.addWidget(self._direction)

        bar.addWidget(QLabel("Depth", self))
        self._depth = QSpinBox(self)
        self._depth.setAccessibleName("Depth, levels to follow")
        self._depth.setRange(1, 16)
        self._depth.setValue(8)
        self._depth.valueChanged.connect(lambda _=0: self.refresh())
        bar.addWidget(self._depth)

        refresh = QPushButton("Refresh", self)
        refresh.clicked.connect(self.refresh)
        bar.addWidget(refresh)
        bar.addStretch(1)
        root.addLayout(bar)

        self._view = QPlainTextEdit(self)
        self._view.setAccessibleName("Dependency list")
        self._view.setReadOnly(True)
        self._view.setFont(self._mono_font())
        self._view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        root.addWidget(self._view, 1)

        self._status = QLabel("", self)
        root.addWidget(self._status)

    @staticmethod
    def _mono_font() -> QFont:
        try:
            font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        except Exception:  # pragma: no cover - defensive across bindings
            font = QFont("monospace")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFixedPitch(True)
        return font

    # ------------------------------------------------------------------ #
    def _current_cell(self) -> tuple[int, int]:
        table = self._win._table
        row = max(0, table.currentRow())
        col = max(0, table.currentColumn())
        return row, col

    def trace_text(self, direction: str, depth: int) -> str:
        """Return the trace for the current cell, a line each — Qt-free logic path.

        ``direction`` is ``"Precedents"`` or ``"Dependents"``. Never raises; a
        blank or non-formula cell yields ``A1 has no precedents`` (or
        dependents), then the cell itself.
        """
        row, col = self._current_cell()
        sheet = self._win._doc.workbook.sheet
        try:
            if direction == "Dependents":
                node = deptrace.trace_dependents(sheet, row, col, max_depth=depth)
            else:
                node = deptrace.trace_precedents(sheet, row, col, max_depth=depth)
        except Exception:  # pragma: no cover - never crash on a bad cell
            return f"Trace of {to_a1(row, col)} failed"

        lines = _lines(node)
        if not node.children:
            lines.insert(0, f"{node.a1} has no {direction.lower()}")
        return "\n".join(lines)

    def refresh(self) -> None:
        self._show(RESULT)

    def _show(self, kind: Kind) -> None:
        direction = self._direction.currentText()
        row, col = self._current_cell()
        text = self.trace_text(direction, self._depth.value())
        self._view.setPlainText(text)
        first, *rest = text.splitlines()
        if " has no " in first or first.endswith(" failed"):
            said = first
        else:
            count = f"{len(rest)} line{'' if len(rest) == 1 else 's'}"
            said = f"{direction} of {to_a1(row, col)}, {count}"
        announcer_for(self._win).say(said, kind, source=self,
                                     show=self._status.setText)
