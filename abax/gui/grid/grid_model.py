"""AbaxTableModel — a virtualized QAbstractTableModel over the active Sheet.

The model serves only what the view asks for (its viewport), so a huge sheet
costs nothing until it is scrolled into view. It never materializes a widget
per cell — that QTableWidget cost is exactly what this refactor removes.
Conditional-format fills, per-cell styles, and alignment are served lazily
through ``data()`` roles. Editing routes back through the host window's
``_commit_cell`` so undo, macro-recording, and validation are unchanged.

``DisplayRole`` is the computed value (``Sheet.display``); ``EditRole`` is the
raw text (``Sheet.get_raw``) — so the in-cell editor seeds with the *formula*,
not the computed value.
"""

from __future__ import annotations

from .._qtcompat import QAbstractTableModel, QBrush, QColor, QFont, QModelIndex, Qt
from ...core.reference import index_to_col, to_a1

# Headroom past the used range so there is always blank space to type into; the
# view virtualizes, so a generous extent is cheap. It grows on demand and never
# shrinks during a session (extra blank rows are harmless).
_MARGIN_ROWS = 200
_MARGIN_COLS = 8

_ALIGN = {
    "left": Qt.AlignmentFlag.AlignLeft,
    "center": Qt.AlignmentFlag.AlignHCenter,
    "right": Qt.AlignmentFlag.AlignRight,
}

# A shared null index for the parent= defaults (a QModelIndex is a cheap value
# type, safe to build at import; avoids a call in argument defaults).
_NO_PARENT = QModelIndex()

# Cache sentinel: a cell whose conditional-format result is "no fill" caches as
# None, so we need a distinct miss marker to know it hasn't been computed yet.
_MISS = object()


# How a conditional-format rule reads aloud; {a} and {b} are its values.
_RULE_WORDS = {
    ">": "greater than {a}", "<": "less than {a}",
    ">=": "at least {a}", "<=": "at most {a}",
    "==": "equal to {a}", "!=": "not equal to {a}",
    "between": "between {a} and {b}",
    "contains": "contains {a}", "beginswith": "begins with {a}",
    "endswith": "ends with {a}", "regex": "matches pattern {a}",
    "blank": "blank", "notblank": "not blank",
    "duplicate": "duplicate", "unique": "unique",
    "above_avg": "above average", "below_avg": "below average",
    "top_n": "top {a}", "bottom_n": "bottom {a}",
    "top_pct": "top {a} percent", "bottom_pct": "bottom {a} percent",
    "colorscale": "color scale", "colorscale3": "color scale",
}


def rule_words(rule) -> str:
    """A conditional-format rule in words, such as ``greater than 100``."""
    return _RULE_WORDS.get(rule.kind, str(rule.kind)).format(
        a=rule.value, b=rule.value2)


class AbaxTableModel(QAbstractTableModel):
    def __init__(self, window) -> None:
        super().__init__()
        self._win = window
        self._rows = 200
        self._cols = 26
        self._min_rows = 200
        self._min_cols = 26
        # Conditional formatting is evaluated lazily, per painted cell, and cached
        # for the current refresh generation — so cost scales with the viewport,
        # not with the (possibly huge) rule ranges. Cleared/rebuilt in refresh().
        self._cond_rules: list = []
        self._scale_ctx: dict = {}
        self._cf_cache: dict[tuple[int, int], str | None] = {}
        # Cached set of populated cells for Ctrl+Arrow edge-jumps; rebuilt lazily,
        # dropped on refresh() (i.e. after any mutation), so navigation doesn't
        # rescan the whole sheet on every keypress.
        self._populated: set[tuple[int, int]] | None = None

    def populated_cells(self) -> set[tuple[int, int]]:
        if self._populated is None:
            self._populated = {(r, c) for r, c, _ in self._sheet().iter_cells()}
        return self._populated

    # -- sheet access ------------------------------------------------------

    def _sheet(self):
        return self._win._doc.workbook.sheet

    # -- Qt model surface --------------------------------------------------

    def rowCount(self, parent=_NO_PARENT) -> int:  # noqa: N802 (Qt override)
        return 0 if parent.isValid() else self._rows

    def columnCount(self, parent=_NO_PARENT) -> int:  # noqa: N802 (Qt override)
        return 0 if parent.isValid() else self._cols

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        role_e = Qt.ItemDataRole
        if role in (role_e.DisplayRole, role_e.AccessibleTextRole):
            if orientation == Qt.Orientation.Horizontal:
                label = index_to_col(section)
                # A screen reader hears "column A", not a bare letter.
                return f"column {label}" if role == role_e.AccessibleTextRole else label
            label = str(section + 1)
            return f"row {label}" if role == role_e.AccessibleTextRole else label
        return None

    def flags(self, index):  # noqa: N802 (Qt override)
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsEditable)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        sheet = self._sheet()
        role_e = Qt.ItemDataRole
        if role == role_e.DisplayRole:
            return sheet.display(r, c)
        if role == role_e.EditRole:
            return sheet.get_raw(r, c)
        if role == role_e.ToolTipRole:
            # A cell comment surfaces as the cell's tooltip (None -> no tooltip).
            return sheet.get_comment(r, c)
        if role == role_e.AccessibleTextRole:
            # What a screen reader announces for the cell: its A1 address and the
            # value the sighted user sees. An empty cell reads as just its address.
            ref = to_a1(r, c)
            shown = sheet.display(r, c)
            return f"{ref} {shown}" if shown else ref
        if role == role_e.AccessibleDescriptionRole:
            # Extra spoken detail: the underlying formula (so a formula cell is
            # distinguishable from a literal by ear), whether it has a comment, and
            # which conditional formats matched, so a color is never the only sign.
            parts = []
            raw = sheet.get_raw(r, c)
            if raw.startswith("="):
                parts.append(f"formula {raw}")
            if sheet.get_comment(r, c):
                parts.append("has comment")
            matched = self._matched_words(r, c)
            if matched:
                parts.append("format: " + "; ".join(matched))
            return ", ".join(parts) if parts else None
        if role not in (role_e.BackgroundRole, role_e.ForegroundRole,
                        role_e.FontRole, role_e.TextAlignmentRole):
            return None

        # Resolve visual attributes once: conditional fill first, then an
        # explicit per-cell style overrides it (matching the old refresh path).
        fg = bg = None
        bold = italic = underline = False
        align = None
        cs = self._cond_style(r, c)
        if cs is not None:
            if cs.fill:
                bg = cs.fill
                fg = cs.text or "#111111"  # readable on a conditional fill
            elif cs.text:
                fg = cs.text
            bold, italic, underline = cs.bold, cs.italic, cs.underline
        style = sheet.cell_styles.get((r, c))
        if style is not None and not style.is_empty():
            bold, italic, underline = style.bold, style.italic, style.underline
            if style.text_color:
                fg = style.text_color
            if style.bg_color:
                bg = style.bg_color
            if style.align:
                align = style.align

        if role == role_e.BackgroundRole:
            return QBrush(QColor(bg)) if bg else None
        if role == role_e.ForegroundRole:
            return QBrush(QColor(fg)) if fg else None
        if role == role_e.FontRole:
            # The dyslexia font reaches cells via FontRole: a QSS family on the view
            # isn't honored by the item delegate's painter, so set it per cell here.
            fam = getattr(self._win, "_ui_font_family", "")
            if not (bold or italic or underline or fam):
                return None
            font = QFont(self._win._table.font())
            if fam:
                font.setFamily(fam)
            font.setBold(bold)
            font.setItalic(italic)
            font.setUnderline(underline)
            return font
        # TextAlignmentRole
        horiz = _ALIGN.get(align, Qt.AlignmentFlag.AlignLeft)
        return int(horiz | Qt.AlignmentFlag.AlignVCenter)

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):  # noqa: N802
        if role != Qt.ItemDataRole.EditRole or not index.isValid():
            return False
        return bool(self._win._commit_cell(index.row(), index.column(), str(value)))

    # -- refresh / extent --------------------------------------------------

    def _cond_style(self, r: int, c: int):
        """Conditional-format style for one cell, computed on demand + cached.

        Returns a ``CondStyle`` (fill + text color + bold/italic/underline) or
        None. Only cells the view actually paints ever hit ``style_at``, so a rule
        over a 20k-cell range costs nothing until those cells scroll into view.
        """
        rules = self._cond_rules
        if not rules:
            return None
        cache = self._cf_cache
        key = (r, c)
        hit = cache.get(key, _MISS)
        if hit is _MISS:
            from ...core.format.condformat import style_at

            hit = style_at(self._sheet(), rules, r, c, self._scale_ctx)
            cache[key] = hit
        return hit

    def _matched_words(self, r: int, c: int) -> list[str]:
        """Each conditional format that matches the cell, in words. Asked for
        only by assistive technology, one cell at a time, so not cached."""
        if not self._cond_rules:
            return []
        from ...core.format.condformat import style_at

        sheet, words = self._sheet(), []
        for rule in self._cond_rules:
            if style_at(sheet, [rule], r, c, self._scale_ctx) is None:
                continue
            text = rule_words(rule)
            if rule.kind in ("colorscale", "colorscale3"):
                low, high = self._scale_ctx[id(rule)]
                value = float(sheet.get_value(r, c))
                if low == high:
                    text += ", all values equal"
                elif value in (low, high):
                    text += ", lowest" if value == low else ", highest"
                else:
                    share = round(100.0 * (value - low) / (high - low))
                    text += f", {min(99, max(1, share))} percent"
            words.append(text)
        return words

    def refresh(self) -> None:
        """Rebuild the lazy conditional-format state + extent and repaint,
        preserving the selection.

        Emitting one ``dataChanged`` over the whole extent is O(1) — the view
        only repaints the visible viewport, never the full range — and the
        per-cell fill cache is dropped so edited values re-color correctly.
        """
        from ...core.format.condformat import scale_context

        sheet = self._sheet()
        self._cond_rules = sheet.cond_rules or []
        # Range-aware rules (color scales, top/bottom, above-average, duplicate…)
        # need a one-time range scan; scale_context skips the per-cell kinds itself,
        # so passing every rule is cheap and always correct.
        self._scale_ctx = scale_context(sheet, self._cond_rules)
        self._cf_cache = {}
        self._populated = None
        used_r, used_c = sheet.used_bounds()
        min_r = max(self._min_rows, getattr(self._win, "_grid_min_rows", self._min_rows))
        min_c = max(self._min_cols, getattr(self._win, "_grid_min_cols", self._min_cols))
        self._grow_to(max(used_r + _MARGIN_ROWS, min_r),
                      max(used_c + _MARGIN_COLS, min_c))
        if self._rows and self._cols:
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(self._rows - 1, self._cols - 1))
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self._cols - 1)
        self.headerDataChanged.emit(Qt.Orientation.Vertical, 0, self._rows - 1)
        # Keep the view's merge spans in step with the sheet — this is the one
        # repaint choke point, so a merge/unmerge, undo/redo, or sheet switch all
        # re-span here. Guarded: the model can outlive/precede its table view.
        table = getattr(self._win, "_table", None)
        apply_merges = getattr(table, "apply_merges", None)
        if apply_merges is not None:
            apply_merges()

    def ensure_extent(self, rows: int, cols: int) -> None:
        """Grow the reported extent so ``(rows-1, cols-1)`` is reachable (cheap)."""
        self._grow_to(max(self._rows, rows), max(self._cols, cols))

    def _grow_to(self, rows: int, cols: int) -> None:
        if cols > self._cols:
            self.beginInsertColumns(QModelIndex(), self._cols, cols - 1)
            self._cols = cols
            self.endInsertColumns()
        if rows > self._rows:
            self.beginInsertRows(QModelIndex(), self._rows, rows - 1)
            self._rows = rows
            self.endInsertRows()
