"""Excel (.xlsx) import/export via openpyxl — optional, with a clear fallback.

If openpyxl is not installed, the loader/saver raise a descriptive
``RuntimeError`` telling the user how to enable it. This keeps the core engine
free of any hard third-party dependency (see docs/architecture.md).

Beyond raw cell text, both directions carry the fidelity model the native
envelope persists (schema v2 + formatting): per-cell number formats, visual
styles (bold/italic/underline, alignment, text/fill colours), borders, column
widths, row heights, frozen panes, merged regions, and conditional-formatting
rules. Embedded charts whose kind has a native Excel counterpart (line, bar,
scatter) become real Excel charts and come back as ChartObjects. Everything
degrades gracefully — a workbook with no styling round-trips exactly as
before, and foreign .xlsx features abax has no model for are left behind
rather than erroring.

Nothing is left behind in silence: each kind of thing a load or a save drops or
changes becomes one line in ``workbook.io_warnings``, which ``Document`` hands on
as its ``warnings``.
"""

from __future__ import annotations

import datetime
import logging
import math
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from . import extloaders  # noqa: F401 - registers the external-workbook loader
from ..core import chartobj
from ..core.cells import Cell
from ..core.format.cellstyle import CellStyle
from ..core.format.condformat import CondRule, CondStyle, parse_css
from ..core.reference import col_to_index, index_to_col, parse_a1, parse_range, to_a1
from ..core.sheet import Sheet, _is_array_candidate
from ..core.workbook import Workbook

try:
    import openpyxl  # type: ignore
    from openpyxl.cell.rich_text import CellRichText  # type: ignore
    from openpyxl.chart import (  # type: ignore
        BarChart,
        LineChart,
        Reference,
        ScatterChart,
        Series,
    )
    from openpyxl.formatting.rule import ColorScaleRule, Rule  # type: ignore
    from openpyxl.styles import (  # type: ignore
        Alignment,
        Border,
        Font,
        PatternFill,
        Side,
    )
    from openpyxl.styles.differential import DifferentialStyle  # type: ignore
    from openpyxl.worksheet.formula import (  # type: ignore
        ArrayFormula,
        DataTableFormula,
    )

    HAS_OPENPYXL = True
except ImportError:  # pragma: no cover - exercised only without the dep
    openpyxl = None
    HAS_OPENPYXL = False

_log = logging.getLogger(__name__)

_FALLBACK_MSG = (
    "Excel import/export requires 'openpyxl'. Install it with:\n"
    "    pip install openpyxl\n"
    "or install abax's excel extra:  pip install abax[excel]"
)


class _Notes:
    """What a load or a save left behind: a count of each kind, and the first place.

    ``add("comment", "not loaded", "Sheet1!B2")`` three times becomes the line
    "3 comments were not loaded, first at Sheet1!B2".
    """

    def __init__(self) -> None:
        self._found: dict[tuple[str, str], list] = {}

    def add(self, noun: str, outcome: str, place: str = "", count: int = 1) -> None:
        if count > 0:
            entry = self._found.setdefault((noun, outcome), [0, place])
            entry[0] += count

    def lines(self) -> list[str]:
        out = []
        for (noun, outcome), (count, place) in self._found.items():
            if count == 1:
                line = f"1 {noun} was {outcome}"
            else:
                line = f"{count} {noun}s were {outcome}"
            if place:
                line += f", {'at' if count == 1 else 'first at'} {place}"
            out.append(line)
        return out


def load_xlsx(path: str | Path) -> Workbook:
    if not HAS_OPENPYXL:
        raise RuntimeError(_FALLBACK_MSG)
    path = Path(path)
    # data_only=False keeps formulas as text so abax re-evaluates them itself.
    # rich_text=True only so that text in mixed styles can be told and counted.
    wb_x = openpyxl.load_workbook(path, data_only=False, rich_text=True)
    notes = _Notes()
    sheets = []
    for ws in wb_x.worksheets:
        sheet = Sheet(ws.title)
        sheet.set_cells_bulk(_read_cells(ws, notes))
        _read_fidelity(ws, sheet, notes)
        _note_sheet_features(ws, notes)
        sheets.append(sheet)
    # from_sheets, so that the workbook has its names and tables like any other:
    # without them it could be neither saved from the window nor undone.
    wb = Workbook.from_sheets(sheets or [Sheet()])
    # Charts last: their data references may span sheets, so every sheet must
    # already exist (and be linked) before any chart is rebuilt.
    for ws, sheet in zip(wb_x.worksheets, wb.sheets):
        _read_charts(ws, sheet, wb, notes)
    _note_workbook_features(wb_x, notes)
    _note_package(path, wb, len(wb_x.chartsheets), notes)
    wb.io_warnings = notes.lines()
    return wb


def _read_cells(ws, notes: _Notes):
    """Yield ``(row, col, raw text)`` for every cell of ``ws`` that has content."""
    spilled: set = set()        # cells an array formula fills by itself in abax
    for row in ws.iter_rows():
        for cell in row:
            if cell.comment is not None:
                notes.add("comment", "not loaded", _place(ws, cell))
            if cell.hyperlink is not None:
                notes.add("link", "not loaded, its text was", _place(ws, cell))
            value = cell.value
            if value is None or cell.coordinate in spilled:
                continue
            if isinstance(value, ArrayFormula):
                value = _read_array_formula(ws, cell, spilled, notes)
            elif isinstance(value, DataTableFormula):
                notes.add("data table formula", "not loaded", _place(ws, cell))
                continue
            elif isinstance(value, _DATES):
                notes.add("date or time", "loaded as text", _place(ws, cell))
            elif isinstance(value, CellRichText):
                notes.add("cell with mixed text style", "loaded in one style",
                          _place(ws, cell))
            raw = str(value)     # openpyxl returns formulas as "=..."
            if cell.data_type == "f" and "_xlfn." in raw:
                # Excel marks a function newer than the file format this way.
                notes.add("newer Excel formula", "loaded but may not work",
                          _place(ws, cell))
            if cell.data_type == "s":
                # Excel keeps text as text; abax reads a cell by what it says.
                if raw.startswith("="):
                    notes.add("text cell", "loaded as a formula", _place(ws, cell))
                elif raw and not isinstance(Cell(raw).literal(), str):
                    notes.add("text cell", "loaded as a number or true/false",
                              _place(ws, cell))
            yield cell.row - 1, cell.column - 1, raw


_DATES = (datetime.date, datetime.time, datetime.timedelta)   # a datetime is a date


def _place(ws, cell) -> str:
    return f"{ws.title}!{cell.coordinate}"


def _read_array_formula(ws, cell, spilled: set, notes: _Notes) -> str:
    """An Excel array formula as plain formula text.

    abax spills it from its first cell, so the results Excel stored in the rest
    of its range are left out: they would block the spill. When abax would not
    spill it, those results stay, as plain values.
    """
    text = str(cell.value.text or "")
    text = text if text.startswith("=") else "=" + text
    notes.add("array formula", "loaded as a plain formula", _place(ws, cell))
    first, _, last = str(cell.value.ref or "").partition(":")
    if last and last != first:
        covered = {c.coordinate for row in ws[f"{first}:{last}"] for c in row}
        covered.discard(cell.coordinate)
        if _is_array_candidate(text.upper()):
            spilled |= covered
        else:
            notes.add("array formula result", "loaded as a plain value",
                      _place(ws, cell), len(covered))
    return text


def _note_sheet_features(ws, notes: _Notes) -> None:
    """Note what a worksheet has besides cells, layout and charts."""
    here = ws.title
    if ws.sheet_state != "visible":
        notes.add("hidden sheet", "shown", here)
    for table in ws.tables.values():
        notes.add("Excel table", "loaded as plain cells", f"{here}!{table.ref}")
    for rule in ws.data_validations.dataValidation:
        notes.add("data validation rule", "not loaded", f"{here}!{rule.sqref}")
    if ws.auto_filter.ref:
        notes.add("filter", "not loaded", f"{here}!{ws.auto_filter.ref}")
    if ws.protection.sheet:
        notes.add("sheet lock", "not loaded", here)
    if (ws.print_area or ws.print_title_rows or ws.print_title_cols
            or _has_page_layout(ws)):
        notes.add("print setting", "not loaded", here)
    if ws.sheet_properties.tabColor is not None:
        notes.add("sheet tab color", "not loaded", here)
    notes.add("pivot table", "loaded as plain cells", here,
              len(getattr(ws, "_pivots", ())))
    notes.add("defined name", "not loaded", here, len(ws.defined_names))


def _has_page_layout(ws) -> bool:
    """True when ``ws`` has a header, a footer, a page break or a set orientation."""
    for name in ("oddHeader", "oddFooter", "evenHeader", "evenFooter",
                 "firstHeader", "firstFooter"):
        part = getattr(ws, name, None)
        if part is not None and any(
                getattr(getattr(part, side, None), "text", None)
                for side in ("left", "center", "right")):
            return True
    if any(len(getattr(ws, name, None) or ()) for name in ("row_breaks", "col_breaks")):
        return True
    return ws.page_setup.orientation == "landscape"      # portrait is the default


def _note_workbook_features(wb_x, notes: _Notes) -> None:
    security = getattr(wb_x, "security", None)
    if security is not None and (security.lockStructure or security.lockWindows):
        notes.add("workbook lock", "not loaded")
    names =[n for n in wb_x.defined_names if not n.startswith("_xlnm.")]
    notes.add("defined name", "not loaded", names[0] if names else "", len(names))
    notes.add("link to another workbook", "not loaded", "",
              len(getattr(wb_x, "_external_links", ())))
    for sheet in wb_x.chartsheets:
        notes.add("chart sheet", "not loaded", sheet.title)


_DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_GRAPHIC_DATA = "{http://schemas.openxmlformats.org/drawingml/2006/main}graphicData"


def _drawn(node):
    """Every element of a drawing once: a Fallback repeats what stands beside it."""
    if node.tag != _FALLBACK:
        yield node
        for child in node:
            yield from _drawn(child)


def _count_in(stream, *wanted: bytes) -> list[int]:
    """How often each of ``wanted`` occurs in ``stream``, read a piece at a time."""
    counts = [0] * len(wanted)
    keep = max(map(len, wanted)) - 1
    tail = b""
    while chunk := stream.read(1 << 20):
        data = tail + chunk
        for i, word in enumerate(wanted):
            # What fits in the tail alone was counted in the round before.
            counts[i] += data.count(word) - tail.count(word)
        tail = data[-keep:]
    return counts


def _note_package(path: Path, wb: Workbook, chart_sheets: int, notes: _Notes) -> None:
    """Note what openpyxl drops without a word, by looking in the file itself."""
    charts = 0
    try:
        with zipfile.ZipFile(path) as package:
            for name in package.namelist():
                if name.startswith("xl/drawings/") and name.endswith(".xml"):
                    for node in _drawn(ElementTree.fromstring(package.read(name))):
                        if node.tag == _DRAWING + "pic":
                            notes.add("picture", "not loaded")
                        elif node.tag in (_DRAWING + "sp", _DRAWING + "cxnSp"):
                            notes.add("drawn shape", "not loaded")
                        elif node.tag == _GRAPHIC_DATA:
                            charts += "chart" in node.get("uri", "")
                elif name.startswith("xl/worksheets/") and name.endswith(".xml"):
                    with package.open(name) as stream:
                        sparks, checks, formats, bars = _count_in(
                            stream, b"<x14:sparkline>", b"<x14:dataValidation ",
                            b"<x14:cfRule ", b'<x14:cfRule type="dataBar"')
                    notes.add("sparkline", "not loaded", "", sparks)
                    notes.add("data validation rule", "not loaded", "", checks)
                    # A data bar is an ordinary rule too, and counted there.
                    notes.add(*_COND_LOST, "", formats - bars)
                elif name == "xl/vbaProject.bin":
                    notes.add("macro project", "not loaded")
    except Exception:  # noqa: BLE001 - openpyxl has read the file: keep the load
        _log.debug("the parts of %s could not be listed", path.name, exc_info=True)
    loaded = sum(len(sheet.charts) for sheet in wb.sheets)
    notes.add(*_CHART_LOST, "", charts - chart_sheets - loaded)


_COND_LOST = ("conditional format", "not loaded")
_CHART_LOST = ("chart", "not loaded")


def save_xlsx(wb: Workbook, path: str | Path, *, values: bool = False) -> None:
    """Write a workbook to .xlsx.

    ``values=False`` (default) writes raw cell text, so formulas survive the
    round-trip into Excel. ``values=True`` writes computed values instead.
    Either way the sheet's formatting fidelity (number formats, styles,
    borders, layout, merges, conditional formats) and its line/bar/scatter
    embedded charts are carried along. What cannot be is noted in
    ``wb.io_warnings``, once the file is written.
    """
    if not HAS_OPENPYXL:
        raise RuntimeError(_FALLBACK_MSG)
    path = Path(path)
    wb_x = openpyxl.Workbook()
    # Remove the default sheet openpyxl creates; we add our own.
    default = wb_x.active
    wb_x.remove(default)
    ws_by_name: dict = {}
    notes = _Notes()
    renamed = []
    for sheet in wb.sheets:
        ws = wb_x.create_sheet(title=sheet.name[:31])  # Excel caps title at 31
        ws_by_name[sheet.name] = ws
        if ws.title != sheet.name:
            renamed.append(f"sheet renamed to {ws.title}, formulas still say {sheet.name}")
        n_rows, n_cols = sheet.used_bounds()
        for r in range(n_rows):
            for c in range(n_cols):
                cell = sheet.get_cell(r, c)
                if cell is None:
                    continue
                if values:
                    val = sheet.get_value(r, c)
                    ws.cell(row=r + 1, column=c + 1, value=_coerce(val))
                else:
                    val = _excel_raw(cell)
                    if isinstance(val, float) and not math.isfinite(val):
                        # openpyxl writes an empty cell for these, without a word.
                        val = cell.raw
                        notes.add("number", "saved as text, Excel has no such number",
                                  f"{sheet.name}!{to_a1(r, c)}")
                    ws.cell(row=r + 1, column=c + 1, value=val)
                if isinstance(val, str) and len(val) > _MAX_TEXT:
                    notes.add("text", f"cut to {_MAX_TEXT} characters",
                              f"{sheet.name}!{to_a1(r, c)}")
        _write_fidelity(ws, sheet, notes)
        _note_unsaved(sheet, notes)
    # Charts last: a chart may source a sheet created after its own.
    for sheet in wb.sheets:
        if sheet.charts:
            _write_charts(ws_by_name[sheet.name], sheet, wb, ws_by_name, notes)
    if not wb_x.worksheets:
        wb_x.create_sheet(title="Sheet1")
    wb_x.save(path)
    for noun, attr in (("defined name", "names"), ("table", "tables"),
                       ("project", "projects"), ("data connection", "connections")):
        notes.add(noun, "not saved", "", len(getattr(wb, attr, ())))
    if path.suffix.lower() == ".xlsm":
        renamed.append("no macros in this .xlsm, Excel may refuse it, use .xlsx")
    wb.io_warnings = [*getattr(wb, "io_warnings", ()), *renamed, *notes.lines()]


_MAX_TEXT = 32767     # openpyxl cuts longer text at Excel's limit, without a word


def _note_unsaved(sheet: Sheet, notes: _Notes) -> None:
    """Note what an abax sheet has that this module does not write."""
    if sheet.cell_comments:
        first = min(sheet.cell_comments)
        notes.add("comment", "not saved", f"{sheet.name}!{to_a1(*first)}",
                  len(sheet.cell_comments))
    if sheet.validations:
        r1, c1, _r2, _c2, _rule = sheet.validations[0]
        notes.add("data validation rule", "not saved", f"{sheet.name}!{to_a1(r1, c1)}",
                  len(sheet.validations))


def _excel_raw(cell) -> object:
    """Convert a abax raw cell to a value openpyxl will write faithfully."""
    if cell.is_formula:
        return cell.raw  # already begins with '='
    return cell.literal()


def _coerce(val: object) -> object:
    from ..core.errors import CellError

    if isinstance(val, CellError):
        return str(val)
    return val


# --- formatting fidelity ----------------------------------------------------
#
# Everything below maps the sheet's fidelity model (the same fields the native
# envelope persists — see Workbook.to_envelope) onto openpyxl's, in both
# directions. Each feature is independent and sparse: an unstyled workbook
# writes none of it, and unmappable foreign styling is skipped, never fatal.

# abax number-format specs (core.format.cellformat) <-> Excel format codes.
_SPEC_TO_NUMFMT = {
    "general": "General",
    "int": "0",
    "comma": "#,##0.00",
    "currency": "$#,##0.00",
    "percent": "0.00%",
    "sci": "0.000E+00",  # abax's sci displays 3 decimals (f"{v:.3e}")
    "text": "@",
}

# Same shape cellformat's _FIXED accepts: "fixed2" or "fixed:2".
_FIXED_SPEC = re.compile(r"^fixed:?(\d+)$")
_FIXED_CODE = re.compile(r"^0\.(0+)$")


def _spec_to_numfmt(spec: str) -> "str | None":
    """abax format spec -> Excel number-format code (None = leave General)."""
    spec = (spec or "").lower()
    if spec in _SPEC_TO_NUMFMT:
        return _SPEC_TO_NUMFMT[spec]
    m = _FIXED_SPEC.match(spec)
    if m:
        n = int(m.group(1))
        return "0." + "0" * n if n else "0"
    return None


def _numfmt_to_spec(code: str) -> "str | None":
    """Excel number-format code -> abax spec, best effort.

    Exact inverses of :data:`_SPEC_TO_NUMFMT` come first, then heuristics for
    foreign codes (a ``$`` means currency, a ``%`` percent, …). Codes with no
    abax counterpart (dates, custom masks) return None and display as general.
    """
    if not code or code.lower() == "general":
        return None
    if code == "@":
        return "text"
    if "$" in code or "[$" in code:
        return "currency"
    if "%" in code:
        return "percent"
    up = code.upper()
    if "E+" in up or "E-" in up:
        return "sci"
    if "#,##" in code:
        return "comma"
    m = _FIXED_CODE.match(code)
    if m:
        return f"fixed{len(m.group(1))}"
    if code == "0":
        return "int"
    return None


def _argb(hex_color: str) -> str:
    """``'#rrggbb'`` -> ``'FFRRGGBB'`` (the opaque-ARGB form openpyxl uses)."""
    return "FF" + hex_color.lstrip("#").upper()


def _hex_of(color) -> str:
    """openpyxl Color -> ``'#rrggbb'``, or ``''`` when it isn't plain RGB.

    Theme/indexed colours and fully transparent ARGB (alpha ``00``) come back
    empty — abax's model only holds concrete RGB values.
    """
    if color is None or getattr(color, "type", None) != "rgb":
        return ""
    rgb = color.rgb
    if not isinstance(rgb, str) or len(rgb) not in (6, 8):
        return ""
    if len(rgb) == 8 and rgb[:2] == "00":
        return ""
    return "#" + rgb[-6:].lower()


# --- cell styles (CellStyle <-> Font/Alignment/PatternFill) -----------------


def _apply_style(cell, st: CellStyle) -> None:
    """Stamp a :class:`CellStyle` onto an openpyxl cell (empty style = no-op)."""
    if st.bold or st.italic or st.underline or st.text_color:
        cell.font = Font(
            bold=st.bold or None,
            italic=st.italic or None,
            underline="single" if st.underline else None,
            color=_argb(st.text_color) if st.text_color else None)
    if st.align:
        cell.alignment = Alignment(horizontal=st.align)
    if st.bg_color:
        cell.fill = PatternFill(fill_type="solid", start_color=_argb(st.bg_color))


def _read_style(cell) -> "CellStyle | None":
    """The :class:`CellStyle` equivalent of an openpyxl cell's styling, or None."""
    kw: dict = {}
    font = cell.font
    if font.bold:
        kw["bold"] = True
    if font.italic:
        kw["italic"] = True
    if font.underline and font.underline != "none":
        kw["underline"] = True
    text = _hex_of(font.color)
    if text:
        kw["text_color"] = text
    horiz = cell.alignment.horizontal
    if horiz in ("left", "center", "right"):
        kw["align"] = horiz
    fill = cell.fill
    if fill.patternType == "solid":
        bg = _hex_of(fill.start_color)
        if bg:
            kw["bg_color"] = bg
    return CellStyle(**kw) if kw else None


def _style_losses(cell, default_font) -> list[str]:
    """What :func:`_read_style` and :func:`_read_border` leave out, in words."""
    lost = []
    font = cell.font
    if ((font.name and font.name != default_font.name)
            or (font.sz and font.sz != default_font.sz)
            or font.strike or font.vertAlign or font.underline not in _PLAIN_LINES):
        lost.append("loaded without part of its font")
    fill = cell.fill
    pattern = getattr(fill, "patternType", "gradient")
    # Theme color 1 is the ordinary text color, which a cell without one shows.
    plain_text = font.color is None or _hex_of(font.color) or (
        font.color.type == "theme" and font.color.theme == 1) or (
        font.color.type == "indexed" and font.color.indexed in (8, 64))
    if not plain_text or (pattern not in (None, "none")
                          and not (pattern == "solid" and _hex_of(fill.start_color))):
        lost.append("loaded without a color or pattern")
    al = cell.alignment
    if (al.horizontal not in (None, "general", "left", "center", "right")
            or al.vertical not in (None, "bottom") or al.wrap_text
            or al.text_rotation or al.shrink_to_fit or al.indent):
        lost.append("loaded without wrapping or part of its alignment")
    sides = [getattr(cell.border, e, None) for e in (*_EDGES, "diagonal")]
    if any(s is not None and s.style and (s.style not in _ABAX_SIDES or n == len(_EDGES))
           for n, s in enumerate(sides)):
        lost.append("loaded with a simpler border")
    return lost


_PLAIN_LINES = (None, "none", "single")


# --- borders -----------------------------------------------------------------

_EDGES = ("top", "bottom", "left", "right")

# abax's three border weights are valid openpyxl side styles verbatim; foreign
# styles fold to the nearest weight on import.
_ABAX_SIDES = ("thin", "medium", "thick")
_SIDE_TO_ABAX = {
    "hair": "thin", "thin": "thin", "dotted": "thin", "dashed": "thin",
    "dashDot": "thin", "dashDotDot": "thin",
    "medium": "medium", "mediumDashed": "medium", "mediumDashDot": "medium",
    "mediumDashDotDot": "medium", "slantDashDot": "medium", "double": "medium",
    "thick": "thick",
}


def _write_border(edges: dict) -> "Border | None":
    sides = {e: Side(style=s) for e, s in edges.items()
             if e in _EDGES and s in _ABAX_SIDES}
    return Border(**sides) if sides else None


def _read_border(border) -> dict:
    edges = {}
    for e in _EDGES:
        style = getattr(getattr(border, e, None), "style", None)
        if style is not None:
            edges[e] = _SIDE_TO_ABAX.get(style, "thin")
    return edges


# --- layout units ------------------------------------------------------------
#
# abax stores column widths and row heights in *pixels* (Qt view geometry).
# Excel's units differ per axis:
#   - column width is in characters of the default font's max digit width
#     (Calibri 11 ≈ 7 px at 96 DPI) with ~5 px of cell padding, so
#     chars = (px - 5) / 7 and px = chars * 7 + 5;
#   - row height is in points, so pt = px * 72/96 = px * 0.75.
# Both conversions invert exactly after round(), so a round-trip returns the
# original pixel value.

_COL_PAD_PX = 5
_COL_CHAR_PX = 7.0
_ROW_PT_PER_PX = 0.75


def _col_px_to_chars(px: int) -> float:
    return max((px - _COL_PAD_PX) / _COL_CHAR_PX, 0.0)


def _col_chars_to_px(chars: float) -> int:
    return round(chars * _COL_CHAR_PX + _COL_PAD_PX)


def _row_px_to_pt(px: int) -> float:
    return px * _ROW_PT_PER_PX


def _row_pt_to_px(pt: float) -> int:
    return round(pt / _ROW_PT_PER_PX)


# --- conditional formatting ---------------------------------------------------

_CELLIS_OPS = {
    ">": "greaterThan", "<": "lessThan",
    ">=": "greaterThanOrEqual", "<=": "lessThanOrEqual",
    "==": "equal", "!=": "notEqual", "between": "between",
}
_OPS_CELLIS = {v: k for k, v in _CELLIS_OPS.items()}

_TEXT_KINDS = {
    "contains": "containsText",
    "beginswith": "beginsWith",
    "endswith": "endsWith",
}
_KINDS_TEXT = {v: k for k, v in _TEXT_KINDS.items()}


def _cf_operand(v) -> str:
    """A CondRule threshold as a cellIs formula operand (text gets quoted)."""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    try:
        float(s)
        return s  # numeric-looking text passes through bare
    except ValueError:
        return '"' + s.replace('"', '""') + '"'


def _cf_parse_operand(s):
    """Inverse of :func:`_cf_operand`: unquote text, re-type numbers."""
    if s is None:
        return None
    s = str(s)
    if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
        return s[1:-1].replace('""', '"')
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return s


def _is_constant(operand) -> bool:
    """Is this cellIs operand a number, true/false or quoted text, not a formula?"""
    text = str(operand)
    return (text.startswith('"') or text.upper() in ("TRUE", "FALSE")
            or not isinstance(_cf_parse_operand(text), str))


def _write_dxf(rule: CondRule) -> "DifferentialStyle | None":
    """The differential style a matched rule applies (mirrors condformat)."""
    if rule.css:
        st = parse_css(rule.css)
    else:
        st = CondStyle(fill=(rule.color or "").lower() or None)
    fill = font = None
    if st.fill:
        fill = PatternFill(fill_type="solid", start_color=_argb(st.fill))
    if st.text or st.bold or st.italic or st.underline:
        font = Font(
            bold=st.bold or None,
            italic=st.italic or None,
            underline="single" if st.underline else None,
            color=_argb(st.text) if st.text else None)
    if fill is None and font is None:
        return None
    return DifferentialStyle(fill=fill, font=font)


def _read_dxf(dxf) -> "tuple[str, str]":
    """A loaded differential style as CondRule fields: ``(color, css)``.

    A plain solid fill maps to the rule's ``color``; anything richer (text
    colour / emphasis) becomes a ``css`` declaration, the same vocabulary
    ``condformat.parse_css`` understands.
    """
    if dxf is None:
        return "", ""
    fill = ""
    if dxf.fill is not None:
        fill = _hex_of(dxf.fill.fgColor) or _hex_of(dxf.fill.bgColor)
    text = ""
    bold = italic = underline = False
    font = dxf.font
    if font is not None:
        bold = bool(font.b)
        italic = bool(font.i)
        underline = bool(font.u) and font.u != "none"
        text = _hex_of(font.color)
    if not (text or bold or italic or underline):
        return fill, ""
    parts = []
    if fill:
        parts.append(f"background: {fill}")
    if text:
        parts.append(f"color: {text}")
    if bold:
        parts.append("font-weight: bold")
    if italic:
        parts.append("font-style: italic")
    if underline:
        parts.append("text-decoration: underline")
    return "", "; ".join(parts)


def _write_cond_rule(rule: CondRule):
    """One CondRule -> ``(sqref, openpyxl Rule | None)``.

    None means the kind has no .xlsx counterpart (``regex``) — the rule is
    skipped, never fatal. Colour-scale rules carry their gradient in the rule
    itself; every other kind carries a differential style.
    """
    r1, c1, r2, c2 = parse_range(rule.range)
    sqref = f"{to_a1(r1, c1)}:{to_a1(r2, c2)}"
    anchor = to_a1(r1, c1)  # relative top-left, the cell text formulas test
    kind = rule.kind
    dxf = _write_dxf(rule)
    if kind in _CELLIS_OPS:
        formula = [_cf_operand(rule.value)]
        if kind == "between":
            formula.append(_cf_operand(rule.value2))
        return sqref, Rule(type="cellIs", operator=_CELLIS_OPS[kind],
                           formula=formula, dxf=dxf)
    if kind == "colorscale":
        return sqref, ColorScaleRule(
            start_type="min", start_color=_argb(str(rule.value)),
            end_type="max", end_color=_argb(str(rule.value2)))
    if kind == "colorscale3":
        return sqref, ColorScaleRule(
            start_type="min", start_color=_argb(str(rule.value)),
            mid_type="percentile", mid_value=50, mid_color=_argb(str(rule.color)),
            end_type="max", end_color=_argb(str(rule.value2)))
    if kind in _TEXT_KINDS:
        text = str(rule.value)
        esc = text.replace('"', '""')
        if kind == "contains":
            f = f'NOT(ISERROR(SEARCH("{esc}",{anchor})))'
        elif kind == "beginswith":
            f = f'LEFT({anchor},{len(text)})="{esc}"'
        else:
            f = f'RIGHT({anchor},{len(text)})="{esc}"'
        t = _TEXT_KINDS[kind]
        return sqref, Rule(type=t, operator=t, text=text, formula=[f], dxf=dxf)
    if kind == "blank":
        return sqref, Rule(type="containsBlanks",
                           formula=[f"LEN(TRIM({anchor}))=0"], dxf=dxf)
    if kind == "notblank":
        return sqref, Rule(type="notContainsBlanks",
                           formula=[f"LEN(TRIM({anchor}))>0"], dxf=dxf)
    if kind in ("above_avg", "below_avg"):
        return sqref, Rule(type="aboveAverage", dxf=dxf,
                           aboveAverage=None if kind == "above_avg" else False)
    if kind in ("top_n", "bottom_n", "top_pct", "bottom_pct"):
        try:
            rank = int(float(str(rule.value)))  # Excel ranks are integers
        except (TypeError, ValueError):
            return sqref, None
        return sqref, Rule(type="top10", rank=rank, dxf=dxf,
                           percent=True if kind.endswith("_pct") else None,
                           bottom=True if kind.startswith("bottom") else None)
    if kind == "duplicate":
        return sqref, Rule(type="duplicateValues", dxf=dxf)
    if kind == "unique":
        return sqref, Rule(type="uniqueValues", dxf=dxf)
    return sqref, None  # regex & future kinds: no .xlsx counterpart


def _read_cond_rule(rng: str, xr) -> "CondRule | None":
    """One openpyxl rule over one range -> CondRule (None = unmappable type)."""
    t = xr.type
    color, css = _read_dxf(xr.dxf)
    kw: dict = {"css": css} if css else {}
    if color:
        kw["color"] = color
    if t == "cellIs" and xr.operator in _OPS_CELLIS:
        if not all(map(_is_constant, xr.formula)):
            return None  # compares with a cell: as text it would never match
        vals = [_cf_parse_operand(f) for f in xr.formula]
        return CondRule(range=rng, kind=_OPS_CELLIS[xr.operator],
                        value=vals[0] if vals else None,
                        value2=vals[1] if len(vals) > 1 else None, **kw)
    if t == "colorScale" and xr.colorScale is not None:
        colors = [_hex_of(c) for c in xr.colorScale.color]
        if len(colors) == 2 and all(colors):
            return CondRule(range=rng, kind="colorscale",
                            value=colors[0], value2=colors[1])
        if len(colors) == 3 and all(colors):
            return CondRule(range=rng, kind="colorscale3",
                            value=colors[0], value2=colors[2], color=colors[1])
        return None
    if t in _KINDS_TEXT:
        return CondRule(range=rng, kind=_KINDS_TEXT[t], value=xr.text, **kw)
    if t == "containsBlanks":
        return CondRule(range=rng, kind="blank", **kw)
    if t == "notContainsBlanks":
        return CondRule(range=rng, kind="notblank", **kw)
    if t == "aboveAverage":
        kind = "above_avg" if xr.aboveAverage in (None, True) else "below_avg"
        return CondRule(range=rng, kind=kind, **kw)
    if t == "top10":
        kind = (("bottom" if xr.bottom else "top")
                + ("_pct" if xr.percent else "_n"))
        return CondRule(range=rng, kind=kind, value=int(xr.rank or 10), **kw)
    if t == "duplicateValues":
        return CondRule(range=rng, kind="duplicate", **kw)
    if t == "uniqueValues":
        return CondRule(range=rng, kind="unique", **kw)
    return None  # dataBar, iconSet, expression, … — no abax counterpart


# --- whole-sheet fidelity, both directions ------------------------------------


def _write_fidelity(ws, sheet: Sheet, notes: _Notes) -> None:
    """Copy a sheet's formatting fidelity onto an openpyxl worksheet.

    Runs after the cell values are written; every feature is sparse, so an
    unstyled sheet writes nothing. Merges come last so per-cell styling always
    targets regular cells, never MergedCell proxies.
    """
    for (r, c), spec in sheet.cell_formats.items():
        code = _spec_to_numfmt(spec)
        if code is not None:
            ws.cell(row=r + 1, column=c + 1).number_format = code
        elif spec:
            notes.add("number format", "not saved", f"{sheet.name}!{to_a1(r, c)}")
    for (r, c), st in sheet.cell_styles.items():
        _apply_style(ws.cell(row=r + 1, column=c + 1), st)
    for (r, c), edges in sheet.cell_borders.items():
        border = _write_border(edges)
        if border is not None:
            ws.cell(row=r + 1, column=c + 1).border = border
    for c, px in sheet.col_widths.items():
        if px > 0:
            ws.column_dimensions[index_to_col(c)].width = _col_px_to_chars(px)
    for r, px in sheet.row_heights.items():
        if px > 0:
            ws.row_dimensions[r + 1].height = _row_px_to_pt(px)
    for (r1, c1, r2, c2) in sheet.merges:
        ws.merge_cells(start_row=r1 + 1, start_column=c1 + 1,
                       end_row=r2 + 1, end_column=c2 + 1)
    if sheet.frozen_rows or sheet.frozen_cols:
        # freeze_panes names the first *unfrozen* cell, e.g. 1 row + 0 cols = A2.
        ws.freeze_panes = to_a1(sheet.frozen_rows, sheet.frozen_cols)
    for rule in sheet.cond_rules:
        try:
            sqref, xrule = _write_cond_rule(rule)
        except Exception:  # a malformed rule is noted, never fatal
            _log.debug("conditional format %r was not saved", rule, exc_info=True)
            xrule = None
        if xrule is not None:
            ws.conditional_formatting.add(sqref, xrule)
        else:
            notes.add("conditional format", "not saved", f"{sheet.name}!{rule.range}")


def _note_cell_style(ws, cell, spec: "str | None", losses: dict, notes: _Notes) -> None:
    """Note the number format and the styling of ``cell`` that abax cannot hold.

    ``losses`` keeps the answer for each style already seen: cells share a few.
    """
    code = cell.number_format or "General"
    if cell.value is not None and not isinstance(cell.value, _DATES):
        if spec is None and code.lower() != "general":
            notes.add("number format", "not loaded", _place(ws, cell))
        elif spec is not None and _spec_to_numfmt(spec) != code:
            notes.add("number format", "changed to the nearest one", _place(ws, cell))
    style = cell.style_id
    if style not in losses:
        losses[style] = _style_losses(cell, ws.parent._fonts[0])
    for outcome in losses[style]:
        notes.add("cell", outcome, _place(ws, cell))


def _note_hidden(ws, dim, noun: str, count: int, notes: _Notes) -> None:
    place = f"{ws.title}!{dim.index}"
    if dim.hidden:
        notes.add(f"hidden {noun}", "shown", place, count)
    if dim.outlineLevel:
        notes.add(f"grouped {noun}", "ungrouped", place, count)


def _read_fidelity(ws, sheet: Sheet, notes: _Notes) -> None:
    """Copy an openpyxl worksheet's formatting into the sheet's fidelity model."""
    losses: dict = {}
    for row in ws.iter_rows():
        for cell in row:
            if not cell.has_style:
                continue
            key = (cell.row - 1, cell.column - 1)
            spec = _numfmt_to_spec(cell.number_format)
            if spec is not None:
                sheet.cell_formats[key] = spec
            st = _read_style(cell)
            if st is not None:
                sheet.cell_styles[key] = st
            edges = _read_border(cell.border)
            if edges:
                sheet.cell_borders[key] = edges
            _note_cell_style(ws, cell, spec, losses, notes)
    for key, dim in ws.column_dimensions.items():
        _note_hidden(ws, dim, "column", (dim.max or 1) - (dim.min or 1) + 1, notes)
        if not dim.width or dim.width <= 0:
            continue
        px = _col_chars_to_px(dim.width)
        # A <col> entry can span several columns (min..max, 1-based).
        lo, hi = dim.min, dim.max
        if lo is None or hi is None:
            lo = hi = col_to_index(key) + 1
        for cx in range(lo, hi + 1):
            sheet.col_widths[cx - 1] = px
    for idx, dim in ws.row_dimensions.items():
        _note_hidden(ws, dim, "row", 1, notes)
        if dim.height and dim.height > 0:
            sheet.row_heights[int(idx) - 1] = _row_pt_to_px(dim.height)
    fp = ws.freeze_panes
    if fp and str(fp) != "A1":
        r, c = parse_a1(str(fp))
        sheet.frozen_rows, sheet.frozen_cols = r, c
    sheet.merges = [
        (rng.min_row - 1, rng.min_col - 1, rng.max_row - 1, rng.max_col - 1)
        for rng in ws.merged_cells.ranges]
    rules = []
    for cf in ws.conditional_formatting:
        for rng in str(cf.sqref).split():
            for xr in cf.rules:
                try:
                    rule = _read_cond_rule(rng, xr)
                except Exception:  # a foreign rule shape is noted, never fatal
                    _log.debug("conditional format on %s was not loaded", rng,
                               exc_info=True)
                    rule = None
                if rule is None:
                    notes.add(*_COND_LOST, f"{ws.title}!{rng}")
                    continue
                rules.append(rule)
                if xr.dxf is not None and not any(_read_dxf(xr.dxf)):
                    notes.add("conditional format", "loaded without its color",
                              f"{ws.title}!{rng}")
    sheet.cond_rules = rules


# --- embedded charts -----------------------------------------------------------
#
# ChartObjects whose kind has a native Excel counterpart (line, bar, scatter)
# become real openpyxl charts, and native charts of those types come back as
# ChartObjects. Both directions follow chart_data's column pairing
# (core/chartobj.py) so Excel draws the same series abax renders. Kinds Excel
# can't express through openpyxl (histogram, box, violin, qq, ecdf, heatmap,
# waterfall) are skipped cleanly on export — the cell data still lands, the
# picture survives only in the native envelope — and foreign chart types abax
# has no model for (pie, area, 3-D, …) are ignored on import.

# openpyxl chart sizes are centimetres; anchors carry EMU. abax stores pixels
# (96 DPI): px * 2.54/96 cm, and 1 px = 9525 EMU (914400 EMU/inch ÷ 96), so a
# px → cm → EMU → px trip inverts exactly after round().
_CM_PER_PX = 2.54 / 96.0
_EMU_PER_PX = 9525


def _px_to_cm(px: int) -> float:
    return px * _CM_PER_PX


def _emu_to_px(emu: int) -> int:
    return round(emu / _EMU_PER_PX)


def _title_text(title) -> str:
    """The plain text of an openpyxl chart Title (may span rich-text runs)."""
    rich = getattr(getattr(title, "tx", None), "rich", None)
    if rich is None:
        return ""
    return "".join(r.t for p in (rich.p or [])
                   for r in (getattr(p, "r", None) or []) if r.t)


def _ref_box(src) -> "tuple[str, int, int, int, int] | None":
    """A series data source -> its ``(sheet, r1, c1, r2, c2)`` box, or None.

    ``src`` is any openpyxl holder with a ``numRef``/``strRef`` formula —
    series values, categories, scatter x-values, or a from-data series title.
    Coordinates come back zero-based and normalized; a literal (non-reference)
    source returns None.
    """
    if src is None:
        return None
    ref = getattr(src, "numRef", None) or getattr(src, "strRef", None)
    body = (getattr(ref, "f", "") or "").strip()
    if not body:
        return None
    sheet = ""
    if "!" in body:
        sheet, body = body.rsplit("!", 1)
        sheet = sheet.strip().strip("'").replace("''", "'")
    body = body.replace("$", "")
    a, _, b = body.partition(":")
    try:
        r1, c1 = parse_a1(a)
        r2, c2 = parse_a1(b) if b else (r1, c1)
    except Exception:
        _log.debug("chart reference %r cannot be read", body, exc_info=True)
        return None
    return (sheet, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2))


def _range_str(sheet_name: str, r1: int, c1: int, r2: int, c2: int,
               host_name: str) -> str:
    """A box as a ChartObject range: bare on the host sheet, qualified off it."""
    body = f"{to_a1(r1, c1)}:{to_a1(r2, c2)}"
    if sheet_name and sheet_name != host_name:
        return f"{sheet_name}!{body}"
    return body


def _anchor_cell(anchor) -> "tuple[int, int]":
    """An openpyxl drawing anchor -> abax's zero-based ``(row, col)``."""
    frm = getattr(anchor, "_from", None)
    if frm is not None:
        return int(frm.row), int(frm.col)
    try:
        return parse_a1(str(anchor))  # unsaved charts anchor as "E5" strings
    except Exception:
        _log.debug("chart position %r cannot be read", anchor, exc_info=True)
        return (0, 0)


def _anchor_size(anchor) -> "tuple[int, int]":
    """An anchor's extent in pixels; abax's defaults when it names none.

    One-cell anchors (what abax writes, and what ``ws.add_chart(c, "E5")``
    produces) carry an EMU extent; two-cell anchors size by cell span instead,
    so those fall back to ChartObject's default 480x320.
    """
    ext = getattr(anchor, "ext", None)
    cx = getattr(ext, "cx", 0) or 0
    cy = getattr(ext, "cy", 0) or 0
    if cx and cy:
        return _emu_to_px(cx), _emu_to_px(cy)
    return 480, 320


def _write_chart(chart, wb: Workbook, host: Sheet, ws_by_name: dict):
    """One ChartObject -> an openpyxl chart ready to anchor (None = no map).

    The Reference layout mirrors ``chart_data``'s pairing: a line chart's
    columns are its series (the first column becoming the x/category axis
    under ``first_col_x``), a bar chart with a leading text column uses it as
    the category axis with the next column as values, and a scatter pairs the
    first column (x) with the second (y). When the source's first row is a
    header it feeds the series titles rather than the data.
    """
    if chart.kind not in ("line", "bar", "scatter"):
        return None
    src_sheet, a, b = chartobj._split_range(chart.source, host.name)
    ws_src = ws_by_name.get(src_sheet)
    if ws_src is None:
        return None
    grid = chartobj._load_grid(wb, host.name, chart.source)  # ChartError -> skip
    header = chartobj._has_header(grid)
    r1, c1 = parse_a1(a)
    r2, c2 = parse_a1(b)
    if r2 < r1:
        r1, r2 = r2, r1
    if c2 < c1:
        c1, c2 = c2, c1
    body_r1 = r1 + 1 if header else r1

    def ref(cc1: int, cc2: int, rr1: int = r1) -> "Reference":
        return Reference(ws_src, min_col=cc1 + 1, min_row=rr1 + 1,
                         max_col=cc2 + 1, max_row=r2 + 1)

    if chart.kind == "scatter":
        if c2 == c1:
            return None  # chart_data pairs column 1 (x) with column 2 (y)
        x = ScatterChart()
        x.scatterStyle = "marker"  # abax scatters are point clouds
        x.series.append(Series(ref(c1 + 1, c1 + 1), xvalues=ref(c1, c1, body_r1),
                               title_from_data=header))
    elif chart.kind == "line":
        x = LineChart()
        if chart.options.get("first_col_x") and c2 > c1:
            x.add_data(ref(c1 + 1, c2), titles_from_data=header)
            x.set_categories(ref(c1, c1, body_r1))
        else:
            x.add_data(ref(c1, c2), titles_from_data=header)
    else:  # bar
        x = BarChart()
        body = grid[1:] if header else grid
        first_col_text = (body and c2 > c1 and all(
            chartobj._num(row[0]) is None and row[0] not in (None, "")
            for row in body if row))
        if first_col_text:
            x.add_data(ref(c1 + 1, c1 + 1), titles_from_data=header)
            x.set_categories(ref(c1, c1, body_r1))
        else:
            x.add_data(ref(c1, c2), titles_from_data=header)
            if chart.labels:  # an explicit labels range is the category axis
                ls, la, lb = chartobj._split_range(chart.labels, host.name)
                ws_lab = ws_by_name.get(ls)
                if ws_lab is not None:
                    lr1, lc1 = parse_a1(la)
                    lr2, lc2 = parse_a1(lb)
                    x.set_categories(Reference(
                        ws_lab,
                        min_col=min(lc1, lc2) + 1, min_row=min(lr1, lr2) + 1,
                        max_col=max(lc1, lc2) + 1, max_row=max(lr1, lr2) + 1))
    if chart.title:
        x.title = chart.title
    x.width = _px_to_cm(chart.width)
    x.height = _px_to_cm(chart.height)
    return x


def _read_chart(xchart, host: Sheet, wb: Workbook):
    """One openpyxl chart -> ChartObject (None = no abax counterpart).

    The source range is rebuilt as the bounding box of the series' value
    references (plus scatter x-values and from-data title cells, so a header
    row rejoins its data). A category reference hugging the box's left edge is
    folded in — that's where chart-with-label-column layouts keep it — turning
    back into ``first_col_x`` for a line chart when the column is numeric; a
    detached one becomes the chart's ``labels`` range.
    """
    if isinstance(xchart, LineChart):
        kind = "line"
    elif isinstance(xchart, BarChart):
        kind = "bar"
    elif isinstance(xchart, ScatterChart):
        kind = "scatter"
    else:
        return None
    boxes, cats = [], []
    for s in xchart.series:
        for src in (s.val, s.yVal, s.xVal, s.tx):
            box = _ref_box(src)
            if box is not None:
                boxes.append(box)
        box = _ref_box(s.cat)
        if box is not None:
            cats.append(box)
    if not boxes:
        return None
    src_sheet = boxes[0][0]
    boxes = [bx for bx in boxes if bx[0] == src_sheet]
    r1 = min(bx[1] for bx in boxes)
    c1 = min(bx[2] for bx in boxes)
    r2 = max(bx[3] for bx in boxes)
    c2 = max(bx[4] for bx in boxes)
    labels = ""
    options: dict = {}
    cb = cats[0] if cats else None
    if cb is not None:
        if cb[0] == src_sheet and cb[4] == c1 - 1 and cb[1] >= r1 and cb[3] <= r2:
            c1 = cb[2]
            if kind == "line" and _looks_numeric(wb, src_sheet, cb[1], cb[2]):
                options["first_col_x"] = True
        else:
            labels = _range_str(cb[0], cb[1], cb[2], cb[3], cb[4], host.name)
    width, height = _anchor_size(xchart.anchor)
    return chartobj.ChartObject(
        id="", kind=kind,
        source=_range_str(src_sheet, r1, c1, r2, c2, host.name),
        title=_title_text(xchart.title), labels=labels,
        anchor=_anchor_cell(xchart.anchor), width=width, height=height,
        options=options)


def _looks_numeric(wb: Workbook, sheet_name: str, r: int, c: int) -> bool:
    """Does the first body cell of a folded-in category column hold a number?

    Numeric x categories mean the chart plotted true x/y pairs (abax's
    ``first_col_x``); text categories are plain 1..n lines with axis labels.
    """
    sheet = wb.get_sheet(sheet_name)
    return sheet is not None and chartobj._num(sheet.get_raw(r, c)) is not None


def _write_charts(ws, sheet: Sheet, wb: Workbook, ws_by_name: dict,
                  notes: _Notes) -> None:
    """Emit the sheet's embedded charts that map to native Excel chart types.

    Mirrors the cond-format policy: anything unmappable — a kind with no Excel
    counterpart, a dead range, a missing source sheet — is noted, never fatal;
    the cell data always lands.
    """
    for chart in sheet.charts:
        try:
            xchart = _write_chart(chart, wb, sheet, ws_by_name)
        except Exception:
            _log.debug("chart %s was not saved", chart.id, exc_info=True)
            xchart = None
        place = f"{sheet.name}!{to_a1(*chart.anchor)}"
        if xchart is None:
            notes.add("chart", "not saved", place)
            continue
        ws.add_chart(xchart, to_a1(*chart.anchor))
        if any(getattr(chart, name) for name in chartobj._AXIS_FIELDS):
            notes.add("chart", "saved without its axis names", place)


def _read_charts(ws, sheet: Sheet, wb: Workbook, notes: _Notes) -> None:
    """Rebuild ChartObjects from a worksheet's native charts (mapped types)."""
    for xchart in getattr(ws, "_charts", ()):
        try:
            chart = _read_chart(xchart, sheet, wb)
        except Exception:  # _note_package counts the charts that are missing
            _log.debug("a chart on %s was not loaded", ws.title, exc_info=True)
            continue
        if chart is not None:
            chart.id = chartobj.new_chart_id(sheet.charts)
            sheet.charts.append(chart)
            if xchart.x_axis.title or xchart.y_axis.title:
                notes.add("chart", "loaded without its axis titles",
                          f"{ws.title}!{to_a1(*chart.anchor)}")
