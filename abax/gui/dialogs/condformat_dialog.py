"""Add-a-conditional-format dialog — appends a CondRule to the active sheet.

Colors are picked with the native color dialog; the rule is applied immediately
and persists with the workbook. The form reshapes itself to the chosen rule —
only the fields a rule actually uses are shown, with a one-line description — so
the many rule kinds stay approachable.
"""

from __future__ import annotations

from .._qtcompat import (
    QColor,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
)
from ..announce import ERROR, RESULT, announcer_for
from ..grid.grid_model import rule_words
from ...core.errors import FormulaError
from ...core.format.condformat import CondRule
from ...core.reference import parse_range, to_a1

# (internal kind, human label) — grouped: comparisons, text, presence, ranking,
# then color scales. currentData() carries the internal kind.
_KINDS: list[tuple[str, str]] = [
    (">", "Greater than"),
    ("<", "Less than"),
    (">=", "Greater than or equal to"),
    ("<=", "Less than or equal to"),
    ("==", "Equal to"),
    ("!=", "Not equal to"),
    ("between", "Between"),
    ("contains", "Text contains"),
    ("beginswith", "Text begins with"),
    ("endswith", "Text ends with"),
    ("regex", "Matches regex"),
    ("blank", "Is blank"),
    ("notblank", "Is not blank"),
    ("duplicate", "Duplicate values"),
    ("unique", "Unique values"),
    ("above_avg", "Above average"),
    ("below_avg", "Below average"),
    ("top_n", "Top N items"),
    ("bottom_n", "Bottom N items"),
    ("top_pct", "Top N percent"),
    ("bottom_pct", "Bottom N percent"),
    ("colorscale", "2-color scale"),
    ("colorscale3", "3-color scale"),
]

# The label + placeholder for the first value field, per kind (kinds absent here
# take no value: blank/notblank, duplicate/unique, above/below average, scales).
_VALUE: dict[str, tuple[str, str]] = {
    ">": ("Value", "e.g. 100"),
    "<": ("Value", "e.g. 100"),
    ">=": ("Value", "e.g. 100"),
    "<=": ("Value", "e.g. 100"),
    "==": ("Value", "number or text"),
    "!=": ("Value", "number or text"),
    "between": ("Low value", "e.g. 10"),
    "contains": ("Text", "substring to find"),
    "beginswith": ("Text", "prefix"),
    "endswith": ("Text", "suffix"),
    "regex": ("Pattern", r"regex, e.g. ^\d{3}-\d{4}$  ((?i) for case-insensitive)"),
    "top_n": ("How many", "e.g. 10"),
    "bottom_n": ("How many", "e.g. 10"),
    "top_pct": ("Percent", "e.g. 25"),
    "bottom_pct": ("Percent", "e.g. 25"),
}
_VALUE2_KINDS = {"between"}          # also needs a second value ("High value")
_SCALE_KINDS = {"colorscale", "colorscale3"}

_HELP: dict[str, str] = {
    "between": "Highlights cells whose number is between the low and high values (inclusive).",
    "contains": "Highlights cells whose text contains this substring (case-insensitive).",
    "beginswith": "Highlights cells whose text starts with this prefix (case-insensitive).",
    "endswith": "Highlights cells whose text ends with this suffix (case-insensitive).",
    "regex": "Highlights cells whose text matches this regular expression "
             "(case-sensitive; prefix with (?i) for case-insensitive).",
    "blank": "Highlights empty cells.",
    "notblank": "Highlights cells that have any value.",
    "duplicate": "Highlights values that appear more than once in the range.",
    "unique": "Highlights values that appear exactly once in the range.",
    "above_avg": "Highlights numbers above the range's average.",
    "below_avg": "Highlights numbers below the range's average.",
    "top_n": "Highlights the N largest numbers (ties at the cut-off are included).",
    "bottom_n": "Highlights the N smallest numbers (ties at the cut-off are included).",
    "top_pct": "Highlights the top N percent of numbers by value.",
    "bottom_pct": "Highlights the bottom N percent of numbers by value.",
    "colorscale": "Shades cells on a gradient from the lowest value's color to the highest's.",
    "colorscale3": "Shades cells from the lowest value's color, through the middle color, to the highest's.",
}


# The colors a new rule starts with. A scale runs from blue through near-white
# to orange, which stay apart for people who cannot tell red from green. A saved
# rule carries its own colors, so these never touch one.
_FILL = "#a6e3a1"
_SCALE_LOW, _SCALE_MIDDLE, _SCALE_HIGH = "#6ea8fe", "#f7f7f7", "#fd9a3c"

_HUES = ((15, "red"), (45, "orange"), (70, "yellow"), (165, "green"), (195, "teal"),
         (255, "blue"), (290, "purple"), (345, "pink"), (360, "red"))


def color_words(hexc: str) -> str:
    """A color's plain name, such as ``light green``, for a button's label."""
    color = QColor(hexc)
    light = color.lightness()
    if light >= 253:
        return "white"
    if light <= 12:
        return "black"
    if color.hsvSaturation() < 25:
        return ("near white" if light > 235 else "light gray" if light > 170
                else "gray" if light > 85 else "dark gray")
    name = next(word for limit, word in _HUES if color.hue() < limit)
    if name == "orange" and light < 100:
        return "brown"
    return ("light " if light > 190 else "dark " if light < 80 else "") + name


class CondFormatDialog(QDialog):
    def __init__(self, window) -> None:
        super().__init__(window)
        self._win = window
        self._color = _FILL             # solid fill / scale low end
        self._color2 = _SCALE_HIGH      # scale high end
        self._color3 = _SCALE_MIDDLE    # 3-color scale's middle
        self.setWindowTitle("Conditional format")
        self._build()
        self._on_kind()

    def _build(self) -> None:
        form = QFormLayout(self)
        self._range = QLineEdit(self._default_range(), self)
        self._range.setAccessibleName("Range")

        self._kind = QComboBox(self)
        self._kind.setAccessibleName("Condition")
        for key, label in _KINDS:
            self._kind.addItem(label, key)
        self._kind.currentIndexChanged.connect(self._on_kind)

        self._value = QLineEdit(self)
        self._value2 = QLineEdit(self)
        self._value_label = QLabel("Value:", self)
        self._value2_label = QLabel("High value:", self)
        self._value2.setAccessibleName("High value")

        self._color_btn = QPushButton(self)
        self._color2_btn = QPushButton(self)
        self._color3_btn = QPushButton(self)
        self._color_label = QLabel("Fill color:", self)
        self._color2_label = QLabel("Highest color:", self)
        self._color3_label = QLabel("Middle color:", self)
        self._color_btn.clicked.connect(lambda: self._pick("_color"))
        self._color2_btn.clicked.connect(lambda: self._pick("_color2"))
        self._color3_btn.clicked.connect(lambda: self._pick("_color3"))

        # Optional CSS: overrides the plain fill with a full style (text color,
        # bold/italic/underline, background) when the rule matches.
        self._css = QLineEdit(self)
        self._css.setPlaceholderText("optional, e.g. color: white; background: #c00; font-weight: bold")
        self._css_label = QLabel("Style (CSS):", self)
        self._css.setAccessibleName("Style, CSS, optional")

        self._help = QLabel(self)
        self._help.setWordWrap(True)

        form.addRow("Range:", self._range)
        form.addRow("Condition:", self._kind)
        form.addRow(self._value_label, self._value)
        form.addRow(self._value2_label, self._value2)
        form.addRow(self._color_label, self._color_btn)
        form.addRow(self._color2_label, self._color2_btn)
        form.addRow(self._color3_label, self._color3_btn)
        form.addRow(self._css_label, self._css)
        form.addRow("", self._help)
        self._form = form

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    # --- reshape the form for the chosen kind -----------------------------

    def _on_kind(self) -> None:
        kind = self._kind.currentData()
        # First value field
        if kind in _VALUE:
            label, placeholder = _VALUE[kind]
            self._value_label.setText(f"{label}:")
            self._value.setAccessibleName(label)
            self._value.setPlaceholderText(placeholder)
            self._row_visible(self._value_label, self._value, True)
        else:
            self._row_visible(self._value_label, self._value, False)
        # Second value field (between only)
        self._row_visible(self._value2_label, self._value2, kind in _VALUE2_KINDS)
        # Colors. The first button is a fill or a scale's low end; each has its
        # own starting color, swapped only while nobody has picked another.
        if kind in _SCALE_KINDS:
            if self._color == _FILL:
                self._color = _SCALE_LOW
            self._color_label.setText("Lowest color:")
            self._row_visible(self._color2_label, self._color2_btn, True)
            self._row_visible(self._color3_label, self._color3_btn, kind == "colorscale3")
        else:
            if self._color == _SCALE_LOW:
                self._color = _FILL
            self._color_label.setText("Fill color:")
            self._row_visible(self._color2_label, self._color2_btn, False)
            self._row_visible(self._color3_label, self._color3_btn, False)
        self._paint_all()
        # CSS styling applies to any match-based rule, not to the color scales.
        self._row_visible(self._css_label, self._css, kind not in _SCALE_KINDS)
        self._help.setText(_HELP.get(kind, ""))
        self._kind.setAccessibleDescription(_HELP.get(kind, ""))

    @staticmethod
    def _row_visible(label, field, visible: bool) -> None:
        label.setVisible(visible)
        field.setVisible(visible)

    # --- helpers ----------------------------------------------------------

    def _default_range(self) -> str:
        r1, c1, r2, c2 = self._win._selected_bounds()
        return f"{to_a1(r1, c1)}:{to_a1(r2, c2)}"

    def _pick(self, attr: str) -> None:
        col = QColorDialog.getColor(QColor(getattr(self, attr)), self)
        if col.isValid():
            setattr(self, attr, col.name())
            self._paint_all()

    def _paint_all(self) -> None:
        for label, btn, hexc in ((self._color_label, self._color_btn, self._color),
                                 (self._color2_label, self._color2_btn, self._color2),
                                 (self._color3_label, self._color3_btn, self._color3)):
            words = color_words(hexc)
            ink = "#111" if QColor(hexc).lightness() > 110 else "#fff"
            btn.setText(f"{words} {hexc}")
            btn.setAccessibleName(f"{label.text().rstrip(':')}, {words}")
            btn.setStyleSheet(f"background-color: {hexc}; color: {ink};")

    def _accept(self) -> None:
        kind = self._kind.currentData()
        cells = self._range.text().strip() or self._default_range()
        try:
            parse_range(cells)
        except FormulaError:
            # A range that cannot be read would fail on every repaint of the grid.
            announcer_for(self._win).say(f"Not a range: {cells}", ERROR, source=self,
                                         show=self._help.setText)
            self._range.setFocus()
            return
        css = ""
        if kind in _SCALE_KINDS:
            value = self._color            # scale low end
            value2 = self._color2          # scale high end
            color = self._color3 if kind == "colorscale3" else self._color
        else:
            value = self._value.text().strip() or None if kind in _VALUE else None
            value2 = self._value2.text().strip() or None if kind in _VALUE2_KINDS else None
            # A rule with no value matches nothing, and would be named "None".
            for needed, got, field, words in (
                    (kind in _VALUE, value, self._value, "No value entered"),
                    (kind in _VALUE2_KINDS, value2, self._value2,
                     "No second value entered")):
                if needed and got is None:
                    announcer_for(self._win).say(words, ERROR, source=self,
                                                 show=self._help.setText)
                    field.setFocus()
                    return
            color = self._color
            css = self._css.text().strip()
        rule = CondRule(
            range=cells,
            kind=kind,
            value=value,
            value2=value2,
            color=color,
            css=css,
        )
        self._win._doc.workbook.sheet.cond_rules.append(rule)
        self._win._doc.mark_dirty()
        self._win.refresh_table()
        self._win._set_status(f"Format added: {rule_words(rule)}", RESULT)
        self.accept()
