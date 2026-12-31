"""Dual-pane file manager — a Worker / Directory Opus-style browser.

Two independent panes side by side; operations act on the *active* pane's
selection with the *other* pane as the target (the classic two-pane workflow).
A toolbar offers copy/move/delete/new-folder/rename/refresh, one-click
zip/tar.gz creation and extraction, and recursive find; a second row holds the
configurable command buttons (:mod:`abax.core.fmbuttons`). All the heavy lifting
is the pure-stdlib core (:mod:`abax.core.fileops` / ``archive`` / ``filesearch``),
so this file is just wiring and Qt.
"""

from __future__ import annotations

import os
import time

from .._qtcompat import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    Qt,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from ..announce import ERROR, RESULT, Kind, announcer_for
from ...core import archive, filesearch, fmbuttons
from ...core import fileops as F
from ...engine import archives as _archives


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


# File extensions abax can open as a spreadsheet (mirrors the Open dialog filter);
# used to offer the openable members when opening a file from inside an archive.
_OPENABLE_EXTS = frozenset({
    ".csv", ".tsv", ".tab", ".xlsx", ".xlsm", ".ods", ".xml", ".json", ".abax",
    ".md", ".markdown", ".ipynb", ".r", ".rdata", ".parquet", ".pq", ".feather",
    ".ft",
})


class _Pane(QWidget):
    """One directory view: address bar, an Up button, and a file table.

    ``side`` ("Left" or "Right") is in every name, to tell the two panes apart;
    ``say(text, kind)`` shows and speaks a message.
    """

    def __init__(self, start_dir: str, on_active, side: str, say) -> None:
        super().__init__()
        self._dir = os.path.abspath(start_dir)
        self._on_active = on_active
        self._say = say
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)

        bar = QHBoxLayout()
        self._up = QPushButton("Up", self)
        self._up.setAccessibleName(f"Up, {side.lower()} pane")
        self._up.clicked.connect(self.go_up)
        self._address = QLineEdit(self._dir, self)
        self._address.setAccessibleName(f"{side} folder")
        self._address.returnPressed.connect(self._address_entered)
        bar.addWidget(self._up)
        bar.addWidget(self._address, 1)
        layout.addLayout(bar)

        self._table = QTableWidget(0, 3, self)
        self._table.setAccessibleName(f"{side} files")
        self._table.setHorizontalHeaderLabels(["Name", "Size", "Modified"])
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection)
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.cellDoubleClicked.connect(self._activated)
        self._table.itemSelectionChanged.connect(lambda: self._on_active(self))
        layout.addWidget(self._table, 1)
        self.refresh()

    # --- state ----------------------------------------------------------
    def current_dir(self) -> str:
        return self._dir

    def selected_paths(self) -> list[str]:
        rows = sorted({i.row() for i in self._table.selectedItems()})
        out = []
        for r in rows:
            item = self._table.item(r, 0)
            if item is not None:
                out.append(item.data(Qt.ItemDataRole.UserRole))
        return out

    def set_dir(self, path: str) -> None:
        asked, path = path, os.path.abspath(path)
        if not os.path.isdir(path):
            self._say(f"No such folder: {asked}", ERROR)
            return
        self._dir = path
        self._address.setText(path)
        self.refresh()
        self._on_active(self)
        self._say(f"{os.path.basename(path) or path}, "
                  f"{_count(self._table.rowCount(), 'item')}", RESULT)

    def go_up(self) -> None:
        self.set_dir(os.path.dirname(self._dir.rstrip(os.sep)) or self._dir)

    def select_names(self, names) -> None:
        """Test/programmatic helper: select rows by entry name."""
        wanted = set(names)
        self._table.clearSelection()
        for r in range(self._table.rowCount()):
            item = self._table.item(r, 0)
            if item is not None and os.path.basename(
                    item.data(Qt.ItemDataRole.UserRole)) in wanted:
                # set each cell selected (selectRow would *replace* the selection
                # in extended-selection mode, dropping earlier rows)
                for c in range(self._table.columnCount()):
                    cell = self._table.item(r, c)
                    if cell is not None:
                        cell.setSelected(True)

    def select_all(self) -> None:
        self._table.selectAll()

    def invert_selection(self) -> None:
        selected = {i.row() for i in self._table.selectedItems()}
        self._table.clearSelection()
        for r in range(self._table.rowCount()):
            if r not in selected:
                for c in range(self._table.columnCount()):
                    cell = self._table.item(r, c)
                    if cell is not None:
                        cell.setSelected(True)

    def refresh(self) -> None:
        try:
            entries = F.list_dir(self._dir)
        except OSError as exc:
            QMessageBox.warning(self, "File manager", str(exc))
            return
        self._table.setRowCount(len(entries))
        for r, e in enumerate(entries):
            name = QTableWidgetItem(e.name + (", folder" if e.is_dir else ""))
            name.setData(Qt.ItemDataRole.UserRole, e.path)
            size = QTableWidgetItem("folder" if e.is_dir else F.human_size(e.size))
            mod = QTableWidgetItem(time.strftime("%Y-%m-%d %H:%M",
                                                 time.localtime(e.mtime)))
            self._table.setItem(r, 0, name)
            self._table.setItem(r, 1, size)
            self._table.setItem(r, 2, mod)

    # --- interaction ----------------------------------------------------
    def _address_entered(self) -> None:
        self.set_dir(self._address.text())

    def _activated(self, row: int, _col: int) -> None:
        item = self._table.item(row, 0)
        if item is None:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        if os.path.isdir(path):
            self.set_dir(path)


class FileManagerDialog(QDialog):
    def __init__(self, window=None, start_dir: str | None = None) -> None:
        super().__init__(window)
        self.setWindowTitle("File manager")
        self.resize(900, 540)
        self._win = window
        start = start_dir or os.getcwd()

        root = QVBoxLayout(self)
        root.addLayout(self._build_toolbars())

        self.left = _Pane(start, self._set_active, "Left", self._set_status)
        self.right = _Pane(start, self._set_active, "Right", self._set_status)
        split = QSplitter(Qt.Orientation.Horizontal, self)
        split.addWidget(self.left)
        split.addWidget(self.right)
        split.setSizes([450, 450])
        root.addWidget(split, 1)

        self._active = self.left
        root.addWidget(self._build_command_buttons())
        self._output = QPlainTextEdit(self)
        self._output.setAccessibleName("Command output")
        self._output.setReadOnly(True)
        self._output.setMaximumHeight(110)
        self._output.setPlaceholderText("Command output")
        root.addWidget(self._output)
        self._status = QLabel("", self)
        root.addWidget(self._status)

    # --- layout ---------------------------------------------------------
    def _build_toolbars(self):
        """Worker-style two-row button bank (plus a utilities row).

        Row 1 mirrors Worker's primary keys (Home, F3-View … F8-Delete); row 2
        its secondary bank (root, select-all/invert, start-program, duplicate,
        reload, find, dir-size). The F-keys are live shortcuts on the buttons."""
        self._buttons_by_label = {}
        col = QVBoxLayout()
        col.addLayout(self._button_row((
            ("Home", self._go_home, None),
            ("F3 View", self._view, "F3"),
            ("F4 Edit", self._edit, "F4"),
            ("F5 Copy", self._copy, "F5"),
            ("F6 Move", self._move, "F6"),
            ("F7 New folder", self._new_folder, "F7"),
            ("F8 Delete", self._delete, "F8"),
        )))
        col.addLayout(self._button_row((
            ("Root", self._go_root, None),
            ("Select all", self._select_all, None),
            ("Invert selection", self._invert_selection, None),
            ("Start program", self._start_program, None),
            ("Duplicate", self._duplicate, None),
            ("Reload", self._reload, "F2"),
            ("Find file", self._find, None),
            ("Folder size", self._dirsize, None),
        )))
        col.addLayout(self._button_row((
            ("Rename", self._rename, None),
            ("Convert", self._convert, None),
            ("Zip", lambda: self._archive(".zip"), None),
            ("Tar.gz", lambda: self._archive(".tar.gz"), None),
            ("7z", lambda: self._archive(".7z"), None),
            ("Extract", self._extract, None),
            ("Open in archive", self._open_in_archive, None),
        )))
        return col

    def _button_row(self, specs):
        bar = QHBoxLayout()
        for label, slot, shortcut in specs:
            btn = QPushButton(label, self)
            btn.clicked.connect(slot)
            if shortcut:
                btn.setShortcut(shortcut)
                name = label.removeprefix(shortcut).strip()
                target = " to the other pane" if shortcut in ("F5", "F6") else ""
                btn.setToolTip(f"{name}{target}, {shortcut}")
            bar.addWidget(btn)
            self._buttons_by_label[label] = btn
        bar.addStretch(1)
        return bar

    def _build_command_buttons(self):
        self._cmd_row = QWidget(self)
        self._cmd_layout = QHBoxLayout(self._cmd_row)
        self._cmd_layout.setContentsMargins(0, 0, 0, 0)
        self._reload_command_buttons()
        return self._cmd_row

    def _user_buttons(self) -> list[fmbuttons.Button]:
        raw = getattr(getattr(self._win, "_settings", None), "fm_buttons", []) or []
        out = []
        for data in raw:
            try:
                out.append(fmbuttons.Button.from_dict(data))
            except (KeyError, TypeError):
                continue
        return out

    def _reload_command_buttons(self) -> None:
        while self._cmd_layout.count():
            item = self._cmd_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._cmd_layout.addWidget(QLabel("Commands:", self))
        self._buttons = fmbuttons.default_buttons() + self._user_buttons()
        for b in self._buttons:
            btn = QPushButton(b.label, self)
            btn.setToolTip(b.command)
            btn.clicked.connect(lambda _=False, bb=b: self._run_button(bb))
            self._cmd_layout.addWidget(btn)
        add = QPushButton("Add button...", self)
        add.setToolTip("Add a custom command button")
        add.clicked.connect(self._add_button)
        self._cmd_layout.addWidget(add)
        self._cmd_layout.addStretch(1)

    def _add_button(self) -> None:
        label, ok = QInputDialog.getText(self, "Add command button", "Button label:")
        if not ok or not label.strip():
            return
        command, ok2 = QInputDialog.getText(
            self, "Add command button",
            "Command (placeholders: {dir} {path} {name} {sel} {dest}):")
        if not ok2 or not command.strip():
            return
        settings = getattr(self._win, "_settings", None)
        if settings is not None:
            settings.fm_buttons = list(getattr(settings, "fm_buttons", []) or []) + [
                {"label": label.strip(), "command": command.strip()}]
            self._persist_settings()
        self._reload_command_buttons()
        self._set_status(f"Button '{label.strip()}' added")

    def _persist_settings(self) -> None:
        settings = getattr(self._win, "_settings", None)
        if settings is None:
            return
        try:
            from .. import _runtime as rt
            from ...settings import save_settings
            save_settings(settings, rt.CONFIG_DIR / "settings.json")
        except Exception:
            pass

    # --- helpers --------------------------------------------------------
    def _set_active(self, pane: _Pane) -> None:
        self._active = pane

    def _other(self, pane: _Pane) -> _Pane:
        return self.right if pane is self.left else self.left

    def refresh_both(self) -> None:
        self.left.refresh()
        self.right.refresh()

    def _reload(self) -> None:
        self.refresh_both()
        self._set_status("Both panes reloaded")

    def _set_status(self, msg: str, kind: Kind = RESULT) -> None:
        announcer_for(self._win).say(msg, kind, source=self,
                                     show=self._status.setText)

    def _selection_to(self, verb: str) -> list[str]:
        """The active pane's selection; when it is empty, says so."""
        sel = self._active.selected_paths()
        if not sel:
            self._set_status(f"Nothing selected to {verb}", ERROR)
        return sel

    def _report(self, verb: str, res: F.OpResult) -> None:
        """Say what a batch did, a failure first."""
        if res.failed:
            self._set_status(f"{len(res.failed)} failed, "
                             f"{verb.lower()} {len(res.done)}", ERROR)
        else:
            self._set_status(f"{verb} {len(res.done)}")

    def _context(self) -> fmbuttons.Context:
        return fmbuttons.Context(
            directory=self._active.current_dir(),
            selection=self._active.selected_paths(),
            dest_dir=self._other(self._active).current_dir())

    # --- navigation / selection (Worker rows) ---------------------------
    def _go_home(self) -> None:
        self._active.set_dir(os.path.expanduser("~"))

    def _go_root(self) -> None:
        drive = os.path.splitdrive(self._active.current_dir())[0]
        self._active.set_dir(drive + os.sep if drive else os.sep)

    def _select_all(self) -> None:
        self._active.select_all()
        self._say_selected()

    def _invert_selection(self) -> None:
        self._active.invert_selection()
        self._say_selected()

    def _say_selected(self) -> None:
        self._set_status(f"{len(self._active.selected_paths())} selected")

    def _duplicate(self) -> None:
        """Copy the active selection back into the SAME pane (Worker 'Duplicate');
        name conflicts auto-rename via fileops.unique_path."""
        sel = self._selection_to("duplicate")
        if not sel:
            return
        res = F.copy_paths(sel, self._active.current_dir())
        self._active.refresh()
        self._report("Duplicated", res)

    def _dirsize(self) -> None:
        """Recursive size of the selection (or the active directory if nothing is
        selected)."""
        targets = self._active.selected_paths() or [self._active.current_dir()]
        total = sum(F.tree_size(p) for p in targets)
        self._set_status(
            f"{F.human_size(total)} in {_count(len(targets), 'item')}, "
            f"{total:,} bytes")

    def _start_program(self) -> None:
        """Run a program/command in the active directory (Worker 'Start prog').

        Placeholders {dir}/{path}/{name}/{sel}/{dest} are expanded via the same
        fmbuttons machinery as the command buttons, so quoting/joins are shared."""
        command, ok = QInputDialog.getText(
            self, "Start program",
            "Command (placeholders: {dir} {path} {name} {sel} {dest}):")
        if not ok or not command.strip():
            return
        self._run_button(fmbuttons.Button(label="start", command=command.strip()))

    def _view(self) -> None:
        self._open_file_editor(read_only=True)

    def _edit(self) -> None:
        self._open_file_editor(read_only=False)

    def _open_file_editor(self, *, read_only: bool) -> None:
        verb = "view" if read_only else "edit"
        sel = self._selection_to(verb)
        if not sel:
            return
        path = sel[0]
        if os.path.isdir(path):
            self._set_status(f"A folder, choose a file to {verb}", ERROR)
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read(1_000_000)
        except OSError as exc:
            QMessageBox.warning(self, "Open file", str(exc))
            return

        dlg = QDialog(self)
        dlg.setWindowTitle(("View: " if read_only else "Edit: ") + os.path.basename(path))
        dlg.resize(760, 520)
        lay = QVBoxLayout(dlg)
        editor = QPlainTextEdit(dlg)
        editor.setAccessibleName(f"Text of {os.path.basename(path)}")
        editor.setPlainText(text)
        editor.setReadOnly(read_only)
        lay.addWidget(editor, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        if not read_only:
            save = QPushButton("Save", dlg)

            def do_save():
                try:
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(editor.toPlainText())
                except OSError as exc:
                    QMessageBox.warning(dlg, "Save", str(exc))
                    return
                self._active.refresh()
                self._set_status(f"Saved {os.path.basename(path)}")
                dlg.accept()

            save.clicked.connect(do_save)
            row.addWidget(save)
        close = QPushButton("Close", dlg)
        close.clicked.connect(dlg.accept)
        row.addWidget(close)
        lay.addLayout(row)
        dlg.exec()

    # --- operations -----------------------------------------------------
    def _copy(self) -> None:
        sel = self._selection_to("copy")
        if not sel:
            return
        res = F.copy_paths(sel, self._other(self._active).current_dir())
        self.refresh_both()
        self._report("Copied", res)

    def _move(self) -> None:
        sel = self._selection_to("move")
        if not sel:
            return
        res = F.move_paths(sel, self._other(self._active).current_dir())
        self.refresh_both()
        self._report("Moved", res)

    def _delete(self) -> None:
        paths = self._selection_to("delete")
        if not paths:
            return
        if QMessageBox.question(self, "Delete",
                                f"Delete {_count(len(paths), 'item')}?") \
                != QMessageBox.StandardButton.Yes:
            return
        res = F.delete_paths(paths)
        self.refresh_both()
        self._report("Deleted", res)

    def _new_folder(self) -> None:
        name, ok = QInputDialog.getText(self, "New folder", "Name:")
        if ok and name:
            try:
                F.make_dir(self._active.current_dir(), name)
            except OSError as exc:
                QMessageBox.warning(self, "New folder", str(exc))
            else:
                self._set_status(f"Folder {name} created")
            self._active.refresh()

    def _rename(self) -> None:
        sel = self._selection_to("rename")
        if not sel:
            return
        old = os.path.basename(sel[0])
        name, ok = QInputDialog.getText(self, "Rename", "New name:", text=old)
        if ok and name and name != old:
            try:
                F.rename_path(sel[0], name)
            except OSError as exc:
                QMessageBox.warning(self, "Rename", str(exc))
            else:
                self._set_status(f"Renamed to {name}")
            self._active.refresh()

    def _convert(self) -> None:
        """Open the batch file-conversion dialog, pre-filled with the selection."""
        sel = [p for p in self._active.selected_paths() if not os.path.isdir(p)]
        self._win.show_convert(sel)

    def _archive(self, ext: str) -> None:
        sel = self._selection_to("archive")
        if not sel:
            return
        default = os.path.join(self._active.current_dir(), "archive" + ext)
        dest, _ = QFileDialog.getSaveFileName(self, "Create archive", default)
        if not dest:
            return
        try:
            _archives.create_archive(sel, dest)
        except (OSError, archive.ArchiveError) as exc:
            QMessageBox.warning(self, "Archive", str(exc))
            return
        self.refresh_both()
        self._set_status(f"Created {os.path.basename(dest)}")

    def _extract(self) -> None:
        sel = self._selection_to("extract")
        if not sel:
            return
        dest = self._other(self._active).current_dir()
        try:
            names = _archives.extract_archive(sel[0], dest)
        except (OSError, archive.ArchiveError) as exc:
            QMessageBox.warning(self, "Extract", str(exc))
            return
        self.refresh_both()
        self._set_status(f"Extracted {_count(len(names), 'item')} to {dest}")

    def _open_in_archive(self) -> None:
        """List the members of the selected archive and open a supported one
        (extracted to a temp file) as a spreadsheet in the main window."""
        sel = self._selection_to("open in archive")
        if not sel:
            return
        path = sel[0]
        if os.path.isdir(path):
            self._set_status("A folder, choose a zip, tar.gz or 7z file", ERROR)
            return
        try:
            if not _archives.is_archive(path):
                self._set_status("Not a readable archive. A 7z file needs the "
                                 "sevenzip extra", ERROR)
                return
            names = _archives.list_archive(path)
        except (OSError, archive.ArchiveError) as exc:
            QMessageBox.warning(self, "Open in archive", str(exc))
            return
        openable = [n for n in names if os.path.splitext(n)[1].lower() in _OPENABLE_EXTS]
        if not openable:
            QMessageBox.information(
                self, "Open in archive",
                "This archive has no files abax can open as a spreadsheet "
                "(CSV, Excel, Parquet, ODS, JSON, .abax and others).")
            return
        member, ok = QInputDialog.getItem(
            self, "Open in archive", f"File inside {os.path.basename(path)}:",
            openable, 0, False)
        if not ok or not member:
            return
        try:
            tmp = _archives.extract_member_to_temp(path, member)
        except (OSError, archive.ArchiveError) as exc:
            QMessageBox.warning(self, "Open in archive", str(exc))
            return
        opener = getattr(self._win, "open_document", None)
        if opener is None:
            self._set_status(f"Extracted {member} to {tmp}")
            return
        opener(tmp)
        self._set_status(f"Opened {member} from {os.path.basename(path)}")

    def _find(self) -> None:
        pattern, ok = QInputDialog.getText(
            self, "Find", "Name pattern (e.g. *.py):", text="*")
        if not ok or not pattern:
            return
        contains, ok2 = QInputDialog.getText(
            self, "Find", "Containing text (optional):")
        kw = {"name_glob": pattern}
        if ok2 and contains:
            kw["contains"] = contains
        hits = filesearch.search(self._active.current_dir(), **kw)
        self._show_results(hits)

    def _show_results(self, hits) -> None:
        from .._qtcompat import QListWidget

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Find results, {len(hits)} found")
        dlg.resize(700, 400)
        lay = QVBoxLayout(dlg)
        lst = QListWidget(dlg)
        lst.setAccessibleName("Find results")
        for m in hits:
            label = m.path + (f":{m.line_no}: {m.line.strip()}" if m.line_no else "")
            lst.addItem(label)
        lay.addWidget(lst)

        def jump():
            row = lst.currentRow()
            if 0 <= row < len(hits):
                folder = os.path.dirname(hits[row].path)
                self._active.set_dir(folder)
                self._active.select_names([os.path.basename(hits[row].path)])
                dlg.accept()

        lst.itemDoubleClicked.connect(jump)
        dlg.exec()

    def _run_button(self, button: fmbuttons.Button) -> None:
        if button.confirm and QMessageBox.question(
                self, button.label, f"Run: {button.command}?") \
                != QMessageBox.StandardButton.Yes:
            return
        res = fmbuttons.run_button(button, self._context(), timeout=60)
        self.refresh_both()
        out = (res.stdout or res.stderr or "").rstrip()
        # Non-modal: command output goes to the output pane, not a blocking popup.
        self._output.appendPlainText(f"$ {res.command}")
        if out:
            self._output.appendPlainText(out[:8000])
        if res.returncode:
            self._set_status(f"{button.label} failed, exit {res.returncode}", ERROR)
        else:
            self._set_status(f"{button.label} finished")
