"""Undo-history panel — a timeline of undoable/redoable actions.

Lists past actions (oldest at top) -> a current-state marker -> future (redo)
actions. Enter, Space or a click on a past action reverts to *before* it
(undoing it and everything after); on a future action it redoes up to and
including it. Reads labels from :meth:`Document.undo_history`.
"""

from __future__ import annotations

from .._qtcompat import QDialog, QLabel, QListWidget, Qt, QVBoxLayout

_JUMP_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)


class _HistoryList(QListWidget):
    """The list, with Enter and Space doing what a click does."""

    def __init__(self, parent, on_jump) -> None:
        super().__init__(parent)
        self._on_jump = on_jump

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in _JUMP_KEYS and self.currentItem() is not None:
            self._on_jump(self.currentItem())
            event.accept()
            return
        super().keyPressEvent(event)


class UndoHistoryDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        self._actions: list = []        # parallel to list rows: ("undo"|"redo", times) | None
        self.setWindowTitle("Undo history")
        self.resize(260, 380)
        self.setModal(False)
        layout = QVBoxLayout(self)
        self._list = _HistoryList(self, self._on_click)
        self._list.setAccessibleName("Undo history")
        self._list.setAccessibleDescription(
            "Press Enter on an entry to jump there.")
        self._list.itemClicked.connect(self._on_click)
        layout.addWidget(self._list)
        self._hint = QLabel("Press Enter on an entry to jump there.", self)
        layout.addWidget(self._hint)

    def refresh(self) -> None:
        self._list.blockSignals(True)
        self._list.clear()
        self._actions = []
        undo_labels, redo_labels = self._win._doc.undo_history()
        n = len(undo_labels)
        if not undo_labels and not redo_labels:
            self._list.addItem("(nothing to undo yet)")
            self._actions.append(None)
        for i, lab in enumerate(undo_labels):       # oldest -> newest
            self._list.addItem(f"Undo: {lab or 'edit'}")
            self._actions.append(("undo", n - i))   # undo (n-i) times -> before this action
        self._list.addItem("Current state")
        self._actions.append(None)
        for j, lab in enumerate(redo_labels):       # next-to-redo first
            self._list.addItem(f"Redo: {lab or 'edit'}")
            self._actions.append(("redo", j + 1))
        self._list.blockSignals(False)

    def _on_click(self, item) -> None:
        row = self._list.row(item)
        if not (0 <= row < len(self._actions)) or self._actions[row] is None:
            return
        kind, times = self._actions[row]
        if kind == "undo":
            self._win.jump_undo(times)
        else:
            self._win.jump_redo(times)
