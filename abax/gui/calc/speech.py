"""What the calculators say, in words.

The faceplates are painted, so a screen reader finds nothing on them. This
module gives each one the same three things:

* **results, not key presses.** A finished calculation is announced through
  the window's announcer (:func:`say_result`, :func:`say_error`); digits are
  silent.
* **a key that reads the display.** Space on any faceplate, or the panel's
  "Read display" button (:func:`read_display`). The user asked, so it speaks
  at every announcement level.
* **key names in words.** :func:`words_for` turns a legend such as ``√x`` or
  ``GSB`` into words, and :class:`KeyButtons` puts a real button, invisible
  and named, over each painted key.

The words on a faceplate itself never change while it has focus: a screen
reader speaks a focused control's description each time it changes, which
would read out every digit.
"""

from __future__ import annotations

import re

from .._qtcompat import QColor, QPen, QPushButton, Qt
from ..announce import ERROR, MODE, RESULT, announcer_for

__all__ = ["KeyButtons", "clean", "is_read_key", "paint_focus", "read_display",
           "say_error", "say_mode", "say_result", "spoken_message", "spoken_number",
           "spoken_text", "window_of", "words_for"]

# Legends and menu items whose spoken form is not the legend itself.
_WORDS = {
    # arithmetic, on every model
    "divide": "Divided by", "multiply": "Times", "subtract": "Minus", "add": "Plus",
    "decimal": "Point", "backspace": "Backspace", "ENTER": "Enter",
    "÷": "Divided by", "/": "Divided by", "×": "Times", "*": "Times",
    "−": "Minus", "-": "Minus", "+": "Plus", ".": "Point", "=": "Equals",
    "(": "Open parenthesis", ")": "Close parenthesis", ",": "Comma",
    "{": "Open brace", "}": "Close brace", "[": "Open bracket", "]": "Close bracket",
    "(-)": "Negative", "^": "To the power", "%": "Percent",
    "sqrt": "Square root", "√": "Square root", "x^2": "X squared", "x²": "X squared",
    "y^x": "Y to the X", "1/x": "One over X", "x⁻¹": "One over X",
    "10^x": "Ten to the X", "10ˣ": "Ten to the X", "e^x": "E to the X", "eˣ": "E to the X",
    "x!": "Factorial", "n!": "Factorial", "!": "Factorial",
    "pi": "Pi", "π": "Pi", "ABS": "Absolute value", "INT": "Integer part",
    "INTG": "Integer part", "FRAC": "Fraction part", "RND": "Round", "RMD": "Remainder",
    "RAN#": "Random number", "CHS": "Change sign", "EEX": "Times ten to the",
    "EE": "Times ten to the",
    # functions
    "SIN": "Sine", "COS": "Cosine", "TAN": "Tangent",
    "sin": "Sine", "cos": "Cosine", "tan": "Tangent",
    "SIN-1": "Inverse sine", "COS-1": "Inverse cosine", "TAN-1": "Inverse tangent",
    "SIN⁻¹": "Inverse sine", "COS⁻¹": "Inverse cosine", "TAN⁻¹": "Inverse tangent",
    "HYP": "Hyperbolic", "HYP-1": "Inverse hyperbolic",
    "LN": "Natural log", "ln": "Natural log", "LOG": "Log base ten", "log": "Log base ten",
    "Py,x": "Permutations", "Cy,x": "Combinations",
    "SOLVE": "Solve", "INTEGRATE": "Integrate", "MATRIX": "Matrix", "DIM": "Dimension",
    "RESULT": "Result matrix",
    # stack and registers
    "STO": "Store", "RCL": "Recall", "STO→": "Store", "LSTx": "Last X",
    "Rdn": "Roll down", "Rup": "Roll up", "I": "Index register", "(i)": "Indirect index",
    "x<>y": "Exchange X and Y", "x<>I": "Exchange X and index",
    "x<>(i)": "Exchange X and indirect index", "x<>": "Exchange X and register",
    "Re<>Im": "Exchange real and imaginary",
    "CLx": "Clear X", "CLR PREFIX CLx": "Clear X", "CL FIN": "Clear finance registers",
    "CL PREFIX": "Clear prefix", "CLR PRGM": "Clear program", "CL PRGM": "Clear program",
    "CL REG": "Clear registers", "CLR REG": "Clear registers", "CL Sigma": "Clear statistics",
    "MEM": "Memory", "STATUS": "Status", "WINDOW": "Window",
    # tests and program keys
    "x<=y": "X at most Y", "x>y": "X greater than Y", "x=y": "X equals Y",
    "x/=y": "X not equal to Y", "x=0": "X equals zero", "x/=0": "X not zero",
    "x<0": "X less than zero", "x>0": "X greater than zero", "TEST": "Test",
    "LBL": "Label", "GTO": "Go to", "GSB": "Go to subroutine", "RTN": "Return",
    "SST": "Single step", "BST": "Back step", "R/S": "Run or stop", "P/R": "Program or run",
    "PSE": "Pause", "DSE": "Decrement, skip if at most", "ISG": "Increment, skip if greater",
    "DSZ": "Decrement, skip if zero", "ISZ": "Increment, skip if zero",
    "SF": "Set flag", "CF": "Clear flag", "F?": "Test flag", "USER": "User keys",
    "ON": "On", "OFF": "Off",
    # shift keys, angle and number formats
    "f": "Gold shift f", "g": "Blue shift g", "2nd": "Second shift", "ALPHA": "Alpha",
    "A-LOCK": "Alpha lock", "FIX": "Fixed point", "SCI": "Scientific", "ENG": "Engineering",
    "FLOAT": "Floating point", "DEG": "Degrees", "RAD": "Radians", "GRD": "Grads",
    "->R": "To rectangular", "->P": "To polar", "->H": "To decimal hours",
    "->H.MS": "To hours minutes seconds", "->DEG": "To degrees", "->RAD": "To radians",
    # statistics
    "Sigma+": "Add data point", "Sigma-": "Remove data point", "mean": "Mean",
    "std dev": "Standard deviation", "weighted avg": "Weighted average",
    "L.R.": "Linear regression", "lin est,r": "Linear estimate and correlation",
    "lin est x": "Linear estimate of X", "lin est y": "Linear estimate of Y",
    # finance
    "n": "Number of periods", "i": "Interest rate", "PV": "Present value",
    "PMT": "Payment", "FV": "Future value", "AMORT": "Amortize",
    "12x": "Twelve times", "12div": "Divide by twelve", "NPV": "Net present value",
    "IRR": "Internal rate of return", "CF0": "First cash flow", "CFj": "Next cash flow",
    "Nj": "Cash flow count", "%T": "Percent of total", "Delta%": "Percent change",
    "DEPR SL": "Straight line depreciation", "DEPR SOYD": "Sum of years depreciation",
    "DEPR DB": "Declining balance depreciation", "BOND PRICE sqrt": "Bond price",
    "BOND YTM": "Bond yield", "DATE": "Date", "DeltaDYS": "Days between dates",
    "D.MY": "Day month year", "M.DY": "Month day year",
    "BEG": "Payments at beginning", "END": "Payments at end",
    # programmer
    "HEX": "Hex", "DEC": "Decimal", "OCT": "Octal", "BIN": "Binary",
    "SHOW HEX": "Show hex", "SHOW DEC": "Show decimal", "SHOW OCT": "Show octal",
    "SHOW BIN": "Show binary", "SL": "Shift left", "SR": "Shift right",
    "ASR": "Arithmetic shift right", "LJ": "Left justify", "RL": "Rotate left",
    "RR": "Rotate right", "RLn": "Rotate left N", "RRn": "Rotate right N",
    "RLC": "Rotate left through carry", "RRC": "Rotate right through carry",
    "RLCn": "Rotate left N through carry", "RRCn": "Rotate right N through carry",
    "MASKL": "Mask left", "MASKR": "Mask right", "#B": "Count bits",
    "SB": "Set bit", "CB": "Clear bit", "B?": "Test bit", "AND": "And", "OR": "Or",
    "XOR": "Exclusive or", "NOT": "Not", "WSIZE": "Word size",
    "1's comp": "Ones complement", "2's comp": "Twos complement", "UNSIGN": "Unsigned",
    "dbl mult": "Double multiply", "DBL div": "Double divide", "DBLR": "Double remainder",
    "disp <": "Display left part", "disp >": "Display right part",
    # TI keys
    "Y=": "Y equals", "STAT PLOT": "Stat plot", "RANGE": "Range", "TBLSET": "Table setup",
    "ZOOM": "Zoom", "FORMAT": "Format", "TRACE": "Trace", "CALC": "Calculate",
    "GRAPH": "Graph", "TABLE": "Table", "MODE": "Mode", "QUIT": "Quit", "DEL": "Delete",
    "INS": "Insert", "▲": "Up", "▼": "Down", "◄": "Left", "►": "Right",
    "X,T,θ,n": "Variable X", "LINK": "Link", "STAT": "Statistics", "LIST": "List",
    "MATH": "Math", "APPS": "Applications", "APPLICATIONS": "Applications",
    "PRGM": "Program", "VARS": "Variables", "CLEAR": "Clear", "ANS": "Last answer",
    "Ans": "Last answer", "ENTRY": "Last entry", "NUM": "Number", "CPX": "Complex",
    "PRB": "Probability", "EDIT": "Edit", "TESTS": "Tests", "θ": "Theta", '"': "Quote",
    " ": "Space", ":": "Colon",
    # TI menu items
    "▶Frac": "To fraction", "▶Dec": "To decimal", "³": "Cubed", "³√(": "Cube root",
    "ˣ√": "X root", "fMin(": "Function minimum", "fMax(": "Function maximum",
    "nDeriv(": "Numeric derivative", "fnInt(": "Function integral", "Σ(": "Sum",
    "logBASE(": "Log to a base", "abs(": "Absolute value", "round(": "Round",
    "iPart(": "Integer part", "fPart(": "Fraction part", "int(": "Integer",
    "min(": "Minimum", "max(": "Maximum", "lcm(": "Least common multiple",
    "gcd(": "Greatest common divisor", "remainder(": "Remainder", "conj(": "Conjugate",
    "real(": "Real part", "imag(": "Imaginary part", "angle(": "Angle",
    "▶Rect": "To rectangular", "▶Polar": "To polar", "rand": "Random number",
    "nPr": "Permutations", "nCr": "Combinations", "randInt(": "Random integer",
    "randNorm(": "Random normal", "randBin(": "Random binomial",
    "SortA(": "Sort ascending", "SortD(": "Sort descending", "ClrList": "Clear list",
    "SetUpEditor": "Set up editor", "LinReg(ax+b)": "Linear regression, A X plus B",
    "LinReg(a+bx)": "Linear regression, A plus B X", "QuadReg": "Quadratic regression",
    "CubicReg": "Cubic regression", "QuartReg": "Quartic regression",
    "LnReg": "Logarithmic regression", "ExpReg": "Exponential regression",
    "PwrReg": "Power regression", "SinReg": "Sine regression",
    # the algebraic calculator's own commands
    "M+": "Add to memory", "MR": "Recall memory", "MC": "Clear memory",
    "e": "Constant E",
}

_BASES = {"h": "hex", "o": "octal", "b": "binary", "d": "decimal"}
_NUMBER = re.compile(r"([+-]?)([\d.]+)(?:[eE]([+-]?)(\d+))?")
_EXPONENT = re.compile(r"(?<=[\d.])[eE]([+-]?)(\d+)")
_OPERATORS = {
    "->": "store in", "**": "to the power", "*": "times", "/": "divided by",
    "+": "plus", "-": "minus", "^": "to the power", "%": "modulo", "(": "open",
    ")": "close", ",": "comma", "!": "factorial", "=": "equals", '"': "quote",
    ":": "colon",
}
_OPERATOR = re.compile("|".join(re.escape(op) for op in
                                sorted(_OPERATORS, key=len, reverse=True)))


def words_for(legend: str) -> str:
    """The spoken name of a key legend or menu item."""
    return _WORDS.get(legend) or legend.replace("…", "").replace("(", "")


def spoken_number(text: str) -> str:
    """``text`` with its minus sign, exponent and base letter as words."""
    text = text.strip()
    head, _, base = text.rpartition(" ")
    if head and base in _BASES:
        return f"{spoken_number(head)} {_BASES[base]}"
    m = _NUMBER.fullmatch(text)
    if m is None:
        return f"minus {text[1:]}" if text.startswith("-") else text
    said = ("minus " if m[1] == "-" else "") + m[2]
    if m[4]:
        said += " E " + ("minus " if m[3] == "-" else "") + str(int(m[4]))
    return said


def spoken_text(expression: str) -> str:
    """An expression as typed, its operators in words."""
    text = _EXPONENT.sub(
        lambda m: " E " + ("- " if m[1] == "-" else "") + str(int(m[2])), expression)
    text = text.replace("sqrt", " square root ").replace("log10", " log ")
    text = _OPERATOR.sub(lambda m: f" {_OPERATORS[m[0]]} ", text)
    return " ".join(text.split())


def clean(message: str) -> str:
    """A core message without the dashes a Braille display would show."""
    return message.replace(" — ", ", ").replace("—", ", ")


# What a keypad says a key cannot do, and the same in fewer words.
_REASONS = {
    "not implemented": "Not available",
    "needs program/solver memory (use the console)": "Console only",
}


def spoken_message(message: str) -> str:
    """A keypad message with its key legend in words, and the news first.

    ``x<=y: not implemented`` becomes ``Not available: X at most Y``: the raw
    legend is noise on a Braille display, and the reader knows which key was
    pressed before knowing what went wrong.
    """
    legend, _, reason = message.partition(": ")
    if reason in _REASONS:
        return f"{_REASONS[reason]}: {words_for(legend)}"
    return clean(message)


def window_of(widget):
    """The main window behind ``widget``, or None when there is none."""
    w = widget
    while w is not None:
        owner = getattr(w, "_window", None)
        if owner is not None:
            return owner
        if hasattr(w, "_settings"):
            return w
        w = w.parent()
    return None


def _say(widget, text: str, kind) -> None:
    announcer_for(window_of(widget)).say(text, kind, source=widget)


def say_result(widget, text: str) -> None:
    _say(widget, text, RESULT)


def say_error(widget, text: str) -> None:
    _say(widget, text, ERROR)


def say_mode(widget, text: str) -> None:
    _say(widget, text, MODE)


def read_display(face) -> None:
    """Speak what ``face`` shows now, whatever the announcement level."""
    announcer_for(window_of(face)).read_status(face.display_words(), source=face)


def is_read_key(event) -> bool:
    return event.key() == Qt.Key.Key_Space


def paint_focus(painter, widget) -> None:
    """Outline a painted faceplate that has the keyboard."""
    if widget.hasFocus():
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#6ea8fe"), 2))
        painter.drawRect(widget.rect().adjusted(1, 1, -2, -2))


class KeyButtons:
    """One real, named, invisible button over each painted key.

    A screen reader can find and press them; the mouse goes through them to
    the picture, and Tab skips them. ``keys`` yields ``(name, description,
    press)`` for each key, in the order of the rectangles later given to
    :meth:`place`.
    """

    def __init__(self, face, keys) -> None:
        self._buttons = []
        for name, description, press in keys:
            b = QPushButton(face)
            b.setFlat(True)
            b.setStyleSheet("background: transparent; border: none;"
                            " padding: 0; margin: 0; min-width: 0; min-height: 0;")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            b.setAccessibleName(name)
            b.setAccessibleDescription(description)
            b.clicked.connect(lambda _=False, act=press: act())
            self._buttons.append(b)

    def place(self, rects) -> None:
        for button, rect in zip(self._buttons, rects):
            button.setGeometry(rect)

    def discard(self) -> None:
        """Take the buttons away, before a new model's are made."""
        for button in self._buttons:
            button.hide()
            button.setParent(None)
            button.deleteLater()
        self._buttons = []
