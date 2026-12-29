"""What an .xlsx load or save drops or changes becomes a note, in words.

Each case makes a file holding one thing abax cannot carry and checks the one
line about it. The plain cases check the reverse: nothing lost, nothing said.
"""

from __future__ import annotations

import datetime
import zipfile

import pytest

openpyxl = pytest.importorskip("openpyxl")

from openpyxl.cell.rich_text import CellRichText, TextBlock  # noqa: E402
from openpyxl.cell.text import InlineFont  # noqa: E402
from openpyxl.chart import BarChart, PieChart, Reference  # noqa: E402
from openpyxl.comments import Comment  # noqa: E402
from openpyxl.formatting.rule import CellIsRule, DataBarRule, FormulaRule  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.styles.colors import Color  # noqa: E402
from openpyxl.workbook.defined_name import DefinedName  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402
from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula  # noqa: E402
from openpyxl.worksheet.table import Table  # noqa: E402

from abax.core.chartobj import CHART_KINDS, ChartObject  # noqa: E402
from abax.core.format.cellstyle import CellStyle  # noqa: E402
from abax.core.format.condformat import CondRule  # noqa: E402
from abax.core.workbook import Workbook  # noqa: E402
from abax.engine.document import Document  # noqa: E402


@pytest.fixture()
def load(tmp_path):
    """``load(change)``: the Document opened from a file that ``change(ws)`` altered."""
    def run(change, extra=None):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Data"
        for row in range(1, 4):
            ws.cell(row, 1, row)
        change(ws)
        path = tmp_path / "in.xlsx"
        wb.save(path)
        if extra:
            with zipfile.ZipFile(path, "a") as package:
                for name, body in extra.items():
                    package.writestr(name, body)
        return Document.open(path)
    return run


def _bar(ws, cls=BarChart):
    chart = cls()
    chart.add_data(Reference(ws, min_col=1, min_row=1, max_row=3))
    return chart


def _set(ws, ref, value=5, **attrs):
    ws[ref] = value
    for name, attr in attrs.items():
        setattr(ws[ref], name, attr)


def _hide(ws):
    ws.column_dimensions.group("C", "D", hidden=False)
    for row in (7, 8):
        ws.row_dimensions[row].hidden = True


def _comments(ws):
    for ref in ("B2", "B3", "D9"):
        ws[ref].comment = Comment("look", "someone")


def _titled(ws):
    chart = _bar(ws)
    chart.y_axis.title = "Sales"
    ws.add_chart(chart, "E5")


LOADS = {
    "comments": (_comments, "3 comments were not loaded, first at Data!B2"),
    "link": (lambda ws: _set(ws, "B1", "site", hyperlink="https://example.org"),
             "1 link was not loaded, its text was, at Data!B1"),
    "date": (lambda ws: _set(ws, "B1", datetime.date(2024, 5, 1)),
             "1 date or time was loaded as text, at Data!B1"),
    "mixed": (lambda ws: _set(ws, "B1", CellRichText(
                  "a", TextBlock(InlineFont(b=True), "b"))),
              "1 cell with mixed text style was loaded in one style, at Data!B1"),
    "text number": (lambda ws: _set(ws, "B1", "007"),
                    "1 text cell was loaded as a number or true/false, at Data!B1"),
    "text formula": (lambda ws: _set(ws, "B1", "=1+1", data_type="s"),
                     "1 text cell was loaded as a formula, at Data!B1"),
    "data table": (lambda ws: _set(ws, "B1", DataTableFormula("B1:B3", r1="A1")),
                   "1 data table formula was not loaded, at Data!B1"),
    "format lost": (lambda ws: _set(ws, "B1", number_format="# ?/?"),
                    "1 number format was not loaded, at Data!B1"),
    "format changed": (lambda ws: _set(ws, "B1", number_format="#,##0"),
                       "1 number format was changed to the nearest one, at Data!B1"),
    "font": (lambda ws: _set(ws, "B1", font=Font(name="Georgia", sz=20)),
             "1 cell was loaded without part of its font, at Data!B1"),
    "theme color": (lambda ws: _set(ws, "B1", font=Font(color=Color(theme=4))),
                    "1 cell was loaded without a color or pattern, at Data!B1"),
    "pattern": (lambda ws: _set(ws, "B1", fill=PatternFill("lightGrid")),
                "1 cell was loaded without a color or pattern, at Data!B1"),
    "wrap": (lambda ws: _set(ws, "B1", alignment=Alignment(wrap_text=True)),
             "1 cell was loaded without wrapping or part of its alignment, at Data!B1"),
    "border": (lambda ws: _set(ws, "B1", border=Border(top=Side(style="double"))),
               "1 cell was loaded with a simpler border, at Data!B1"),
    "hidden": (_hide, "2 grouped columns were ungrouped, first at Data!C",
               "2 hidden rows were shown, first at Data!7"),
    "table": (lambda ws: (_set(ws, "A1", "Head"), ws.add_table(Table(
                  displayName="Sales", ref="A1:A3"))),
              "1 Excel table was loaded as plain cells, at Data!A1:A3"),
    "validation": (lambda ws: ws.add_data_validation(DataValidation(
                       "list", formula1='"a,b"', sqref="B1:B9")),
                   "1 data validation rule was not loaded, at Data!B1:B9"),
    "filter": (lambda ws: setattr(ws.auto_filter, "ref", "A1:A3"),
               "1 filter was not loaded, at Data!A1:A3"),
    "lock": (lambda ws: setattr(ws.protection, "sheet", True),
             "1 sheet lock was not loaded, at Data"),
    "print": (lambda ws: setattr(ws, "print_area", "A1:A3"),
              "1 print setting was not loaded, at Data"),
    "name": (lambda ws: ws.parent.defined_names.add(DefinedName(
                 "rate", attr_text="Data!$A$1")),
             "1 defined name was not loaded, at rate"),
    "chart sheet": (lambda ws: ws.parent.create_chartsheet("Graph").add_chart(_bar(ws)),
                    "1 chart sheet was not loaded, at Graph"),
    "pie": (lambda ws: ws.add_chart(_bar(ws, PieChart), "E5"), "1 chart was not loaded"),
    "axis title": (_titled, "1 chart was loaded without its axis titles, at Data!E5"),
    "data bar": (lambda ws: ws.conditional_formatting.add("A1:A3", DataBarRule(
                     "min", None, "max", None, color="FF0000FF")),
                 "1 conditional format was not loaded, at Data!A1:A3"),
    "formula rule": (lambda ws: ws.conditional_formatting.add("A1:A3", FormulaRule(
                         ["$A1>2"], fill=PatternFill(bgColor="FFFF0000"))),
                     "1 conditional format was not loaded, at Data!A1:A3"),
    "rule against a cell": (lambda ws: ws.conditional_formatting.add("A1:A3", CellIsRule(
                                "greaterThan", ["$B$1"],
                                fill=PatternFill(bgColor="FFFF0000"))),
                            "1 conditional format was not loaded, at Data!A1:A3"),
    "rule color": (lambda ws: ws.conditional_formatting.add("A1:A3", CellIsRule(
                       "greaterThan", ["2"], font=Font(color=Color(theme=4)))),
                   "1 conditional format was loaded without its color, at Data!A1:A3"),
}


@pytest.mark.parametrize("case", LOADS)
def test_what_a_load_leaves_behind_is_noted(load, case):
    change, *notes = LOADS[case]
    assert load(change).warnings == notes


def test_a_hidden_sheet_is_noted(load):
    def change(ws):
        ws.parent.create_sheet("Secret").sheet_state = "hidden"
    assert load(change).warnings == [
        "1 hidden sheet was shown, at Secret"]


def test_an_array_formula_spills_and_is_noted(load):
    def change(ws):
        ws["B1"] = ArrayFormula("B1:B3", "=A1:A3*2")
        ws["B2"], ws["B3"] = 4, 6          # the results Excel stores beside it
    doc = load(change)
    sheet = doc.workbook.sheet
    assert sheet.get_raw(0, 1) == "=A1:A3*2"
    assert [sheet.get_value(r, 1) for r in range(3)] == [2, 4, 6]
    assert doc.warnings == ["1 array formula was loaded as a plain formula, at Data!B1"]


def test_array_results_abax_would_not_spill_stay_as_values(load):
    def change(ws):
        ws["B1"] = ArrayFormula("B1:B2", "=SUM(A1:A3)")
        ws["B2"] = 6
    doc = load(change)
    assert [doc.workbook.sheet.get_value(r, 1) for r in range(2)] == [6, 6]
    assert doc.warnings == [
        "1 array formula was loaded as a plain formula, at Data!B1",
        "1 array formula result was loaded as a plain value, at Data!B1"]


_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def test_what_openpyxl_drops_in_silence_is_noted(load):
    drawing = (f'<x:wsDr xmlns:x="{_XDR}" xmlns:mc="{_MC}"><x:pic/><x:pic/><x:sp/>'
               "<mc:AlternateContent><mc:Choice><x:cxnSp/></mc:Choice>"
               "<mc:Fallback><x:pic/></mc:Fallback></mc:AlternateContent></x:wsDr>")
    # A second piece of the file, so that the markers are met across a read.
    sheet = "<a>" + " " * (2 ** 20 - 10) + (
        "<x14:sparkline></x14:sparkline>" * 2 + '<x14:dataValidation type="list"/>'
        '<x14:cfRule type="dataBar"/><x14:cfRule type="expression"/></a>')
    doc = load(lambda ws: None, {
        "xl/drawings/drawing9.xml": drawing, "xl/vbaProject.bin": b"x",
        "xl/worksheets/sheet9.xml": sheet})
    assert sorted(doc.warnings) == [
        "1 conditional format was not loaded", "1 data validation rule was not loaded",
        "1 macro project was not loaded", "2 drawn shapes were not loaded",
        "2 pictures were not loaded",
        "2 sparklines were not loaded"]


def test_a_broken_drawing_does_not_stop_the_load(load, caplog):
    with caplog.at_level("DEBUG", logger="abax.engine.excel_io"):
        doc = load(lambda ws: None, {"xl/drawings/drawing9.xml": "<broken"})
    assert doc.workbook.sheet.get_value(2, 0) == 3
    assert "could not be listed" in caplog.text


# --- save ------------------------------------------------------------------


def _full(sheet) -> None:
    """Everything the .xlsx format can take from abax."""
    for r in range(3):
        sheet.set_cell(r, 0, str(r + 1))
    sheet.set_cell(3, 0, "=SUM(A1:A3)")
    sheet.set_cell(4, 0, "word")
    sheet.cell_formats = {(0, 0): "comma", (1, 0): "fixed2", (2, 0): "general"}
    sheet.cell_styles = {(0, 0): CellStyle(bold=True, underline=True, align="center",
                                           text_color="#112233", bg_color="#ddeeff")}
    sheet.cell_borders = {(0, 0): {"top": "thin", "left": "thick"}}
    sheet.set_col_width(0, 120)
    sheet.set_frozen(1, 0)
    sheet.merges = [(6, 0, 7, 1)]
    sheet.cond_rules = [CondRule(range="A1:A3", kind=">", value=2, color="#ff0000"),
                        CondRule(range="A1:A3", kind="==", value="word", color="#ff0000"),
                        CondRule(range="A1:A3", kind="colorscale", value="#ffffff",
                                 value2="#ff0000")]
    sheet.charts = [ChartObject(id="chart1", kind="bar", source="A1:A3", title="T")]


def test_nothing_lost_nothing_said(tmp_path):
    wb = Workbook()
    _full(wb.sheet)
    doc = Document(wb, None)
    doc.save(tmp_path / "full.xlsx")
    assert doc.warnings == []
    assert Document.open(tmp_path / "full.xlsx").warnings == []


def _long(sheet):
    sheet.set_cell(0, 1, "x" * 40000)


SAVES = {
    "comments": (lambda s: s.cell_comments.update({(3, 1): "b", (1, 1): "a"}),
                 "2 comments were not saved, first at Sheet1!B2"),
    "validation": (lambda s: s.validations.append((0, 1, 2, 1, None)),
                   "1 data validation rule was not saved, at Sheet1!B1"),
    "format": (lambda s: s.cell_formats.update({(0, 1): "roman"}),
               "1 number format was not saved, at Sheet1!B1"),
    "regex": (lambda s: s.cond_rules.append(CondRule(range="A1:A3", kind="regex", value="x")),
              "1 conditional format was not saved, at Sheet1!A1:A3"),
    "bad rule": (lambda s: s.cond_rules.append(CondRule(range="nowhere", kind=">", value=1)),
                 "1 conditional format was not saved, at Sheet1!nowhere"),
    "chart source": (lambda s: s.charts.append(ChartObject(id="c", kind="bar", source="")),
                     "1 chart was not saved, at Sheet1!A1"),
    "axis names": (lambda s: s.charts.append(ChartObject(
                       id="c", kind="bar", source="A1:A3", anchor=(4, 4), y_unit="mm")),
                   "1 chart was saved without its axis names, at Sheet1!E5"),
    "long text": (_long, "1 text was cut to 32767 characters, at Sheet1!B1"),
    "name": (lambda s: s.workbook.names.define("rate", "A1"),
             "1 defined name was not saved"),
}


@pytest.mark.parametrize("change, note", SAVES.values(), ids=SAVES)
def test_what_a_save_leaves_behind_is_noted(tmp_path, change, note):
    wb = Workbook()
    wb.sheet.set_cell(0, 0, "1")
    change(wb.sheet)
    doc = Document(wb, None)
    doc.save(tmp_path / "out.xlsx")
    assert doc.warnings == [note]


def test_charts_excel_cannot_draw_are_counted(tmp_path):
    doc = Document(Workbook(), None)
    sheet = doc.workbook.sheet
    sheet.set_cell(0, 0, "1")
    kinds = [k for k in CHART_KINDS if k not in ("line", "bar", "scatter")]
    sheet.charts = [ChartObject(id=k, kind=k, source="A1:A2") for k in kinds]
    doc.save(tmp_path / "out.xlsx")
    assert doc.warnings == [f"{len(kinds)} charts were not saved, first at Sheet1!A1"]


def test_a_shortened_sheet_name_is_noted(tmp_path):
    doc = Document(Workbook(), None)
    doc.workbook.sheet.name = "A name that is far longer than Excel allows"
    doc.save(tmp_path / "out.xlsx")
    assert doc.warnings == ["sheet renamed to A name that is far longer than , "
                            "formulas still say A name that is far longer than Excel allows"]


def test_an_xlsm_without_macros_is_noted(tmp_path):
    doc = Document(Workbook(), None)
    doc.save(tmp_path / "out.xlsm")
    assert doc.warnings == ["no macros in this .xlsm, Excel may refuse it, use .xlsx"]


def test_a_save_that_fails_notes_nothing(tmp_path):
    doc = Document(Workbook(), None)
    doc.workbook.sheet.cell_comments[(0, 0)] = "a"
    with pytest.raises(OSError):
        doc.save(tmp_path / "missing" / "out.xlsx")
    assert doc.warnings == []
