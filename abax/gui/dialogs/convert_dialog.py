"""Batch file-conversion dialog — convert many files to another format at once.

Tabular files (CSV/Excel/ODS/Parquet/JSON/Markdown tables) go through abax's
workbook engine; document formats (Markdown ↔ Word/HTML/RST/LaTeX/EPUB/PDF/…)
go through **pandoc** when it's installed. See :mod:`abax.engine.convert`.
"""

from __future__ import annotations

import os

from .._qtcompat import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)
from ..announce import ERROR, RESULT, Kind, announcer_for


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


class ConvertDialog(QDialog):
    """Pick files + a target format; convert them all, reporting each result."""

    def __init__(self, window, paths: "list[str] | None" = None) -> None:
        super().__init__(window)
        self._win = window
        self.setWindowTitle("Convert files")
        self.resize(560, 460)
        self._build()
        for p in paths or []:
            if os.path.isfile(p):
                self._files.addItem(p)
        self._sync_out_dir()

    def _build(self) -> None:
        from ...engine.convert import DOC_TARGETS, TABULAR_TARGETS, pandoc_available

        outer = QVBoxLayout(self)

        outer.addWidget(QLabel("Files to convert:", self))
        self._files = QListWidget(self)
        self._files.setAccessibleName("Files to convert")
        self._files.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        outer.addWidget(self._files, 1)

        row = QHBoxLayout()
        add = QPushButton("Add files...", self)
        add.clicked.connect(self._add_files)
        rm = QPushButton("Remove", self)
        rm.setAccessibleName("Remove selected files")
        rm.clicked.connect(self._remove_selected)
        clear = QPushButton("Clear", self)
        clear.setAccessibleName("Clear the file list")
        clear.clicked.connect(self._clear_files)
        row.addWidget(add)
        row.addWidget(rm)
        row.addWidget(clear)
        row.addStretch(1)
        outer.addLayout(row)

        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Convert to:", self))
        self._fmt = QComboBox(self)
        self._fmt.setAccessibleName("Convert to")
        for label, ext in TABULAR_TARGETS:
            self._fmt.addItem(label, ext)
        self._fmt.insertSeparator(self._fmt.count())
        for label, ext in DOC_TARGETS:
            self._fmt.addItem(label, ext)
        fmt_row.addWidget(self._fmt, 1)
        outer.addLayout(fmt_row)

        dir_row = QHBoxLayout()
        dir_row.addWidget(QLabel("Output folder:", self))
        self._out_dir = QLineEdit(self)
        self._out_dir.setAccessibleName("Output folder")
        browse = QPushButton("Browse...", self)
        browse.setAccessibleName("Browse for the output folder")
        browse.clicked.connect(self._pick_out_dir)
        dir_row.addWidget(self._out_dir, 1)
        dir_row.addWidget(browse)
        outer.addLayout(dir_row)

        note = QLabel(
            "Tabular files (CSV, Excel, ODS, Parquet, JSON, Markdown tables) use "
            "the built-in engine. Document formats (Word, HTML, RST, LaTeX, EPUB, "
            "PDF and others) need pandoc. "
            + ("Pandoc is available." if pandoc_available()
               else "Pandoc is not installed: get it from the Tools menu, "
                    "Install optional features."),
            self)
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(mid); font-size: 11px;")
        outer.addWidget(note)

        self._log = QPlainTextEdit(self)
        self._log.setAccessibleName("Conversion results")
        self._log.setReadOnly(True)
        self._log.setPlaceholderText("Results appear here after converting.")
        outer.addWidget(self._log, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self._convert_btn = QPushButton("Convert", self)
        self._convert_btn.setDefault(True)
        self._convert_btn.clicked.connect(self._do_convert)
        close = QPushButton("Close", self)
        close.clicked.connect(self.accept)
        btn_row.addWidget(self._convert_btn)
        btn_row.addWidget(close)
        outer.addLayout(btn_row)

    # -- helpers -----------------------------------------------------------

    def _say(self, text: str, kind: Kind = RESULT, show=None) -> None:
        """Show ``text`` (in the main window unless ``show`` is given) and speak it."""
        announcer_for(self._win).say(text, kind, source=self, show=show)

    def _paths(self) -> list[str]:
        return [self._files.item(i).text() for i in range(self._files.count())]

    def _sync_out_dir(self) -> None:
        if self._out_dir.text().strip():
            return
        paths = self._paths()
        base = os.path.dirname(paths[0]) if paths else os.path.expanduser("~")
        self._out_dir.setText(base)

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Add files to convert")
        for f in files:
            if f and f not in self._paths():
                self._files.addItem(f)
        self._sync_out_dir()
        if files:
            self._say(f"{_count(self._files.count(), 'file')} to convert")

    def _remove_selected(self) -> None:
        chosen = self._files.selectedItems()
        if not chosen:
            self._say("No file selected", ERROR)
            return
        for item in chosen:
            self._files.takeItem(self._files.row(item))
        self._say(f"Removed {len(chosen)}, {self._files.count()} left")

    def _clear_files(self) -> None:
        self._files.clear()
        self._say("File list cleared")

    def _pick_out_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Output folder", self._out_dir.text())
        if d:
            self._out_dir.setText(d)

    def _do_convert(self) -> None:
        from ...engine.convert import batch_convert

        paths = self._paths()
        if not paths:
            self._say("No files to convert, add some first", ERROR,
                      self._log.setPlainText)
            return
        out_dir = self._out_dir.text().strip() or os.path.dirname(paths[0])
        if not os.path.isdir(out_dir):
            self._say(f"No such output folder: {out_dir}", ERROR,
                      self._log.setPlainText)
            return
        out_ext = self._fmt.currentData()

        notes: dict[str, list[str]] = {}       # what each file lost on the way
        results = batch_convert(paths, out_dir, out_ext, notes)
        failed = sum(1 for _s, _d, err in results if err is not None)
        lines = []
        for src, dst, err in results:
            name = os.path.basename(src)
            if err is None:
                lines.append(f"Converted: {name} to {os.path.basename(dst)}")
            else:
                lines.append(f"Failed: {name}, {err}")
            lines += [f"Note: {note}" for note in notes.get(src, ())]
        self._log.setPlainText("\n".join(lines))
        # What went wrong or was lost comes first; the list above has the details.
        said = [f"{failed} failed"] if failed else []
        if notes:
            said.append(_count(sum(map(len, notes.values())), "note"))
        said.append(f"converted {len(results) - failed} of "
                    f"{_count(len(results), 'file')} to {out_dir}")
        text = ", ".join(said)
        self._say(text[0].upper() + text[1:], ERROR if failed else RESULT)
        if hasattr(self._win, "_file_manager") and self._win._file_manager is not None:
            try:
                self._win._file_manager.refresh_both()
            except Exception:  # noqa: BLE001 — refresh is best-effort
                pass
