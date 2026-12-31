"""Clipboard history manager — review, pin, and reuse past copies.

Reads the window's `ClipboardManager`. Paste drops an entry's text into the
active cell; Copy puts it back on the system clipboard.
"""

from __future__ import annotations

from .._qtcompat import (
    QDialog,
    QHBoxLayout,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)
from ..announce import ERROR, RESULT, Kind, announcer_for


class ClipboardDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        self.setWindowTitle("Clipboard history")
        self.resize(420, 420)
        self.setModal(False)
        self._build()
        self._reload()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        self._list = QListWidget(self)
        self._list.setAccessibleName("Copied entries")
        self._list.itemDoubleClicked.connect(lambda *_: self._paste())
        layout.addWidget(self._list)

        row = QHBoxLayout()
        for label, slot in [
            ("Paste", self._paste),
            ("Copy", self._copy),
            ("Pin", self._toggle_pin),
            ("Remove", self._remove),
            ("Clear", self._clear),
        ]:
            b = QPushButton(label, self)
            b.clicked.connect(slot)
            row.addWidget(b)
        layout.addLayout(row)

    def _mgr(self):
        return self._win._clipboard

    def _say(self, text: str, kind: Kind = RESULT) -> None:
        # Through the window's status bar first, which also refreshes its
        # saved-state label; then spoken for this dialog, which is in front.
        self._win._set_status(text)
        announcer_for(self._win).say(text, kind, source=self)

    def _reload(self) -> None:
        self._list.clear()
        for e in self._mgr().entries():
            prefix = "Pinned: " if e.pinned else ""
            self._list.addItem(prefix + e.label)
        if self._list.count():
            self._list.setCurrentRow(0)

    def _current(self):
        """The chosen ``(index, entry)``; the entry is None, and said, if none is."""
        idx = self._list.currentRow()
        entry = self._mgr().get(idx)
        if entry is None:
            self._say("No entry selected", ERROR)
        return idx, entry

    def _paste(self) -> None:
        _, entry = self._current()
        if entry is None:
            return
        from ...core.fill import clip_from_tsv, paste_clip

        row = max(0, self._win._table.currentRow())
        col = max(0, self._win._table.currentColumn())
        clip = clip_from_tsv(entry.text, (row, col))
        paste_clip(self._win._doc.workbook.sheet, clip, (row, col), mode="absolute",
                   on_set=self._win._record)
        self._win._doc.mark_dirty()
        self._win.refresh_table()
        self._say("Pasted from history")

    def _copy(self) -> None:
        from .._qtcompat import QApplication

        _, entry = self._current()
        if entry is None:
            return
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(entry.text)
        self._say("Copied to system clipboard")

    def _toggle_pin(self) -> None:
        idx, entry = self._current()
        if entry is not None:
            pinned = not entry.pinned
            self._mgr().pin(idx, pinned)
            self._reload()
            self._say("Pinned" if pinned else "Unpinned")

    def _remove(self) -> None:
        idx, entry = self._current()
        if entry is not None:
            self._mgr().remove(idx)
            self._reload()
            self._say(f"Removed, {self._list.count()} left")

    def _clear(self) -> None:
        self._mgr().clear(keep_pinned=True)
        self._reload()
        self._say(f"Cleared, {self._list.count()} pinned kept")
