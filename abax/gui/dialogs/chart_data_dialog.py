"""The words and numbers behind a chart: a summary, a description and a table.

A chart is a picture; this dialog is the same chart for someone reading by ear
or in Braille. It takes the :class:`~abax.core.science.chartdesc.Description`
the chart was described with, so it shows the chart as it was when opened.
The table can be put on a new sheet or saved as CSV.

Open it with :func:`open_chart_data`.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .._qtcompat import (
    QAbstractTableModel,
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QModelIndex,
    QPlainTextEdit,
    QPushButton,
    Qt,
    QTableView,
    QVBoxLayout,
)
from ..announce import ERROR, RESULT, Kind, announcer_for
from ...core.cells import Cell
from ...core.science.chartdesc import Description, Table

__all__ = ["ChartDataDialog", "open_chart_data"]

_NOTHING = Description("No data", "There is no chart to describe.", Table((), ()))
_NO_PARENT = QModelIndex()


def _whole(v) -> bool:
    return isinstance(v, float) and v.is_integer() and abs(v) < 1e15


def shown(v) -> str:
    """A table value as it is read: short, and empty when there is none."""
    if v is None:
        return ""
    if _whole(v):
        return str(int(v))
    return f"{v:.10g}" if isinstance(v, float) else str(v)


def exact(v) -> str:
    """A table value as it is saved, with every digit."""
    if v is None:
        return ""
    if _whole(v):
        return str(int(v))
    return repr(v) if isinstance(v, float) else str(v)


def _cell_input(v) -> str:
    """What to type in a cell to get ``v``. Text never turns into a formula."""
    text = exact(v)
    # A label such as 007, TRUE or 1e5 is text in the chart; typed bare it would
    # become a number or true/false on the sheet.
    reads_as_other = isinstance(v, str) and text and not isinstance(
        Cell(text).literal(), str)
    if text.startswith("=") or reads_as_other:
        quoted = text.replace('"', '""')
        return f'="{quoted}"'
    return text


class _TableModel(QAbstractTableModel):
    """A chart's table. The first column also names the rows."""

    def __init__(self, table: Table, parent) -> None:
        super().__init__(parent)
        self._table = table

    def rowCount(self, parent=_NO_PARENT) -> int:  # noqa: N802 (Qt override)
        return 0 if parent.isValid() else len(self._table.rows)

    def columnCount(self, parent=_NO_PARENT) -> int:  # noqa: N802 (Qt override)
        return 0 if parent.isValid() else len(self._table.headers)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return shown(self._table.rows[index.row()][index.column()])
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return shown(self._table.rows[index.row()][index.column()]) or "blank"
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return str(self._table.headers[section])
        return shown(self._table.rows[section][0]) or f"Row {section + 1}"


class ChartDataDialog(QDialog):
    """One chart in words and numbers. ``name`` says which chart it is."""

    def __init__(self, window, name: str = "Chart", words: Description = _NOTHING,
                 parent=None) -> None:
        super().__init__(parent if parent is not None else window)
        self._win = window
        self._words = words
        self.setWindowTitle(f"{name}, chart data")
        self.resize(560, 480)
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)

        # A read-only field, not a label, so that it can be reached and read
        # one character at a time. It comes first, so it is read on opening.
        self._summary = QLineEdit(self._words.summary, self)
        self._summary.setReadOnly(True)
        self._summary.setCursorPosition(0)
        self._long = QPlainTextEdit(self._words.long, self)
        self._long.setReadOnly(True)
        self._long.setTabChangesFocus(True)
        self._table = QTableView(self)
        self._table.setModel(_TableModel(self._words.table, self))
        self._table.setTabKeyNavigation(False)      # Tab leaves the table
        self._table.resizeColumnsToContents()
        self._table.setCurrentIndex(self._table.model().index(0, 0))
        for text, widget, name, stretch in (
                ("&Summary:", self._summary, "Summary", 0),
                ("D&escription:", self._long, "Description", 1),
                ("&Table:", self._table, "Chart data table", 2)):
            label = QLabel(text, self)
            label.setBuddy(widget)
            widget.setAccessibleName(name)
            root.addWidget(label)
            root.addWidget(widget, stretch)

        self._status = QLabel("", self)
        self._status.setWordWrap(True)
        root.addWidget(self._status)

        bar = QHBoxLayout()
        for text, slot in (("&Copy description", self._copy),
                           ("&Data to new sheet", self._to_sheet),
                           ("Save CS&V", self._save_csv)):
            button = QPushButton(text, self)
            button.clicked.connect(slot)
            bar.addWidget(button)
        bar.addStretch(1)
        close = QPushButton("Close", self)
        close.setDefault(True)          # Enter in the summary closes, no more
        close.clicked.connect(self.accept)
        bar.addWidget(close)
        root.addLayout(bar)

    # --- actions --------------------------------------------------------------

    def _say(self, text: str, kind: Kind) -> None:
        announcer_for(self._win).say(text, kind, source=self, show=self._status.setText)

    def _copy(self) -> None:
        QApplication.clipboard().setText(f"{self._words.summary}\n{self._words.long}")
        self._say("Description copied", RESULT)

    def _has_data(self) -> bool:
        if self._words.table.rows:
            return True
        self._say("Error: this chart has no data", ERROR)
        return False

    def _to_sheet(self) -> None:
        """Put the table on a new sheet and go to it. One undo step."""
        if not self._has_data():
            return
        win, table = self._win, self._words.table
        name = win._unique_sheet_name("Chart data")
        win._doc.checkpoint("chart data to new sheet")
        workbook = win._doc.workbook
        sheet = workbook.add_sheet(name)
        sheet.set_cells_bulk([(r, c, _cell_input(v))
                              for r, row in enumerate((table.headers, *table.rows))
                              for c, v in enumerate(row)])
        workbook.active = workbook.sheets.index(sheet)
        win._doc.mark_dirty()
        win.refresh_table()
        win._update_title()
        win._refresh_undo_history()
        self._say(f"Data is on new sheet {name}", RESULT)

    def _save_csv(self) -> None:
        if not self._has_data():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save chart data", "chart-data.csv", "CSV file (*.csv)")
        if not path:
            return
        table = self._words.table
        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                csv.writer(fh).writerows(
                    [exact(v) for v in row] for row in (table.headers, *table.rows))
        except OSError as exc:
            self._say(f"Error: not saved. {exc.strerror or 'The file cannot be written'}",
                      ERROR)
            return
        self._say(f"Saved {Path(path).name}", RESULT)


def open_chart_data(window, name: str, words: Description, parent=None) -> ChartDataDialog:
    """Show the chart data over ``parent`` (default ``window``); returns at once.

    It does not wait for the dialog to close: a chart on the grid may be
    deleted while the dialog is open, and must not be in the middle of
    handling a key when that happens.
    """
    dialog = ChartDataDialog(window, name, words, parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.open()
    return dialog
