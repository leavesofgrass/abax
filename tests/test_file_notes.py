"""Notes about a file reach the user: the window says and lists them, and so
does a conversion."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")
openpyxl = pytest.importorskip("openpyxl")

from openpyxl.comments import Comment  # noqa: E402
from speech_rig import listen  # noqa: E402

from abax.engine import convert  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent, QThread  # noqa: E402
from abax.gui.mixin_io import FileNotesDialog  # noqa: E402
from abax.settings import Settings  # noqa: E402

LINK = "1 link was not loaded, its text was, at Data!A1"
COMMENT = "1 comment was not loaded, at Data!A2"


@pytest.fixture()
def book(tmp_path):
    """An .xlsx with two things abax cannot carry."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws["A1"] = "site"
    ws["A1"].hyperlink = "https://example.org"
    ws["A2"].comment = Comment("look", "someone")
    path = tmp_path / "book.xlsx"
    wb.save(path)
    return path


@pytest.fixture()
def win():
    from abax.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(Settings())
    window.heard = listen(window)
    yield window
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _finish(window) -> None:
    app = QApplication.instance()
    for _ in range(1000):
        if not window._io_busy:
            break
        app.processEvents()
        QThread.msleep(10)
    app.processEvents()
    assert not window._io_busy, "I/O did not finish in time"


def _lists(window) -> list[list[str]]:
    """The rows of each notes dialog that is open."""
    return [[d._list.item(i).text() for i in range(d._list.count())]
            for d in window.findChildren(FileNotesDialog) if d.isVisible()]


def _close_lists(window) -> None:
    for dialog in window.findChildren(FileNotesDialog):
        dialog.reject()


def _open(window, path) -> None:
    window.open_document(str(path))
    _finish(window)


def test_opening_says_the_count_first_and_lists_the_notes(win, book):
    win.show()
    _open(win, book)
    assert win.heard.words[-1] == "2 notes about this file, opened book.xlsx"
    assert _lists(win) == [[LINK, COMMENT]]
    dialog = win.findChild(FileNotesDialog)
    assert dialog.windowTitle() == "2 notes about this file"
    assert dialog._list.accessibleName() == "File notes"
    assert dialog._list.currentRow() == 0
    assert win._table.isEnabled(), "the list must not hold up the end of the load"


def test_a_file_with_nothing_lost_says_only_that(win, tmp_path):
    path = tmp_path / "plain.csv"
    path.write_text("1,2\n", encoding="utf-8")
    _open(win, path)
    assert win.heard.words[-1] == "opened plain.csv"
    assert _lists(win) == []
    win.show_file_notes()
    assert win.heard.words[-1] == "no notes about this file"
    assert _lists(win) == []


def test_saving_reports_its_own_notes_and_lists_them_once(win, tmp_path):
    win._doc.workbook.sheet.cell_comments[(1, 1)] = "look"
    for listed in ([["1 comment was not saved, at Sheet1!B2"]], []):
        win.save_document(str(tmp_path / "out.xlsx"))
        _finish(win)
        assert win.heard.words[-1] == "1 note about this file, saved out.xlsx"
        assert _lists(win) == listed
        _close_lists(win)
    win.show_file_notes()              # they can still be asked for
    assert _lists(win) == [["1 comment was not saved, at Sheet1!B2"]]


def test_a_clean_save_ends_the_notes_of_the_load(win, book, tmp_path):
    _open(win, book)
    _close_lists(win)
    win.save_document(str(tmp_path / "out.abax"))
    _finish(win)
    assert win.heard.words[-1] == "saved out.abax"
    assert win._doc.warnings == []


def test_an_opened_excel_file_can_be_saved_again(win, book):
    _open(win, book)
    _close_lists(win)
    win._doc.workbook.sheet.set_cell(4, 0, "added")
    win.save_document()
    _finish(win)
    assert win.heard.words[-1] == "saved book.xlsx"
    assert openpyxl.load_workbook(book).active["A5"].value == "added"


def test_opening_the_same_file_again_lists_its_notes_again(win, book):
    for _ in range(2):
        _open(win, book)
        assert _lists(win) == [[LINK, COMMENT]]
        _close_lists(win)


def test_a_canceled_table_picker_is_the_last_thing_read(win, monkeypatch):
    from abax.gui import _qtcompat

    monkeypatch.setattr(_qtcompat.QInputDialog, "getItem",
                        staticmethod(lambda *a: ("people", False)))
    win._begin_progress("connecting to database...")
    win._db_pick_table("postgresql://host/db", ["people"])
    win.heard.clear()
    win.read_status()
    assert win.heard.words == ["canceled, nothing imported"]


# --- convert ---------------------------------------------------------------


def test_a_conversion_hands_back_the_notes_of_both_halves(book, tmp_path, monkeypatch):
    from abax.engine import excel_io

    monkeypatch.setattr(excel_io, "_MAX_TEXT", 3)       # so that "site" is cut
    notes: list[str] = []
    assert convert.convert_file(str(book), str(tmp_path / "out.xlsx"), notes) == "tabular"
    assert notes == [LINK, COMMENT, "1 text was cut to 3 characters, at Data!A1"]


def test_a_batch_names_the_files_that_lost_something(book, tmp_path):
    plain = tmp_path / "plain.csv"
    plain.write_text("1\n", encoding="utf-8")
    missing = str(tmp_path / "missing.csv")
    notes: dict[str, list[str]] = {}
    results = convert.batch_convert(
        [str(book), str(plain), missing], str(tmp_path), ".json", notes)
    assert [error is None for _src, _dst, error in results] == [True, True, False]
    assert notes == {str(book): [LINK, COMMENT]}
