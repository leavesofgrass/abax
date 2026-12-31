"""More of what an .xlsx load or save cannot carry, each with its note."""

from __future__ import annotations

import pytest

openpyxl = pytest.importorskip("openpyxl")

from openpyxl.workbook.protection import WorkbookProtection  # noqa: E402
from openpyxl.worksheet.pagebreak import Break  # noqa: E402

from abax.core.workbook import Workbook  # noqa: E402
from abax.engine.document import Document  # noqa: E402

PRINT = "1 print setting was not loaded, at Data"


def _header(ws):
    ws.oddHeader.center.text = "Quarterly"


def _footer(ws):
    ws.oddFooter.left.text = "Page 1"


def _landscape(ws):
    ws.page_setup.orientation = "landscape"


def _page_break(ws):
    ws.row_breaks.append(Break(id=2))


def _tab_color(ws):
    ws.sheet_properties.tabColor = "FF8800"


def _workbook_lock(ws):
    ws.parent.security = WorkbookProtection(lockStructure=True)


def _newer_function(ws):
    ws["B1"] = "=_xlfn.XLOOKUP(1,A1:A3,A1:A3)"
    ws["B2"] = "=_xlfn.CONCAT(A1,A2)"


LOADS = {
    "header": (_header, PRINT),
    "footer": (_footer, PRINT),
    "landscape": (_landscape, PRINT),
    "page break": (_page_break, PRINT),
    "tab color": (_tab_color, "1 sheet tab color was not loaded, at Data"),
    "workbook lock": (_workbook_lock, "1 workbook lock was not loaded"),
    "newer function": (_newer_function,
                       "2 newer Excel formulas were loaded but may not work, "
                       "first at Data!B1"),
}


@pytest.mark.parametrize("change, note", LOADS.values(), ids=LOADS)
def test_what_a_load_leaves_behind_is_noted(tmp_path, change, note):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    for row in range(1, 4):
        ws.cell(row, 1, row)
    change(ws)
    path = tmp_path / "in.xlsx"
    wb.save(path)
    assert Document.open(path).warnings == [note]


@pytest.mark.parametrize("text", ["inf", "-inf", "nan"])
def test_a_number_excel_cannot_hold_is_saved_as_text_and_noted(tmp_path, text):
    wb = Workbook()
    wb.sheet.set_cell(0, 0, "1")
    wb.sheet.set_cell(0, 1, text)
    doc = Document(wb, None)
    path = tmp_path / "out.xlsx"
    doc.save(path)
    assert doc.warnings == [
        "1 number was saved as text, Excel has no such number, at Sheet1!B1"]
    assert openpyxl.load_workbook(path).active["B1"].value == text


def test_plain_numbers_are_saved_without_a_note(tmp_path):
    wb = Workbook()
    for col, text in enumerate(("1", "2.5", "-3", "1e5", "word")):
        wb.sheet.set_cell(0, col, text)
    doc = Document(wb, None)
    doc.save(tmp_path / "out.xlsx")
    assert doc.warnings == []
