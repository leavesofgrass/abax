"""HP-48 style function graphing for abax (pure-stdlib, braille rendering).

Compiles a math expression in ``x`` against a restricted namespace, samples it
over a range, and renders the resulting points onto a Unicode braille canvas
(the U+2800 block, 2 dots wide by 4 dots tall per character) for the TUI. The
sampled points are also returned directly so a GUI plotter can draw them.

The braille canvas packs a (``width`` * 2) by (``height`` * 4) pixel grid into
``height`` lines of ``width`` characters. Each cell carries eight dots whose
standard numbering 1-8 maps to bits::

    1 4      0x01 0x08
    2 5  ->  0x02 0x10
    3 6      0x04 0x20
    7 8      0x40 0x80

so the left pixel column is dots 1,2,3,7 (top to bottom) and the right column
is dots 4,5,6,8; a cell renders as ``chr(0x2800 | bits)``.
"""

from __future__ import annotations

import ast
import logging
import math
from types import CodeType
from typing import Callable, Iterable

_log = logging.getLogger(__name__)

# Points are (x, y) pairs; y is None at undefined samples.
Point = tuple[float, "float | None"]


class GraphError(Exception):
    """Raised when an expression cannot be compiled or safely evaluated."""


# The largest whole number a power or a count may build, in bits. A float holds
# about 1024; past this a result cannot be plotted, and a power of powers would
# run for minutes building it.
_MAX_BITS = 4096
_MAX_COUNT = 10_000


def _pow(base, exponent):
    """``base ** exponent`` for an expression: real, and bounded in size.

    Every ``^`` in an expression is compiled to a call of this. A whole-number
    power too large to plot is an :class:`OverflowError` before it is built; a
    complex result (a root of a negative number) is a :class:`ValueError`. The
    callers already read both as "undefined here".
    """
    if (isinstance(base, int) and isinstance(exponent, int) and exponent > 0
            and abs(base) > 1 and exponent * abs(base).bit_length() > _MAX_BITS):
        raise OverflowError("number too large")
    result = base ** exponent
    if isinstance(result, complex):
        raise ValueError("not a real number")
    return result


def _counted(function: Callable[..., int]) -> Callable[..., int]:
    """``function`` (factorial, perm, comb), refusing counts too large to plot."""
    def bounded(*args):
        if any(isinstance(arg, int) and abs(arg) > _MAX_COUNT for arg in args):
            raise OverflowError("number too large")
        return function(*args)
    return bounded


# Safe names exposed to a compiled expression, in addition to its variables.
# checked_code refuses any other name before anything is evaluated.
def _round(number, digits=None):
    """``round`` with a bounded digit count: a huge one builds a huge power of ten."""
    if digits is None:
        return round(number)
    if abs(digits) > 308:                   # past what a float can hold either way
        raise OverflowError("number too large")
    return round(number, digits)


_SAFE_NAMES: dict[str, object] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "log": math.log,
    "ln": math.log,
    "log10": math.log10,
    "pow": math.pow,
    "fabs": math.fabs,
    "floor": math.floor,
    "ceil": math.ceil,
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
    "radians": math.radians,
    "degrees": math.degrees,
    "abs": abs,
    "min": min,
    "max": max,
    "round": _round,
    # TI MATH/NUM/PRB-menu functions (so pasted tokens actually evaluate)
    "trunc": math.trunc,
    "iPart": math.trunc,
    "fPart": lambda v: v - math.trunc(v),
    "int": math.floor,
    "gcd": math.gcd,
    "lcm": math.lcm,
    "remainder": lambda a, b: a - b * math.floor(a / b),
    "cbrt": getattr(math, "cbrt", lambda v: math.copysign(abs(v) ** (1.0 / 3.0), v)),
    "xroot": lambda n, v: math.copysign(abs(v) ** (1.0 / n), v),
    "logBASE": lambda v, b: math.log(v) / math.log(b),
    "factorial": _counted(math.factorial),
    "perm": _counted(math.perm),
    "comb": _counted(math.comb),
    # Not a name anyone can type: checked_code refuses a leading underscore.
    "_pow": _pow,
}

# Bit values for the eight braille dots, keyed by their standard 1-8 number.
_DOT_BITS: dict[int, int] = {
    1: 0x01,
    2: 0x02,
    3: 0x04,
    4: 0x08,
    5: 0x10,
    6: 0x20,
    7: 0x40,
    8: 0x80,
}

# Map a (col, row) within a cell (col in {0,1}, row in 0..3) to its dot bit.
_PIXEL_BITS: tuple[tuple[int, ...], ...] = (
    (_DOT_BITS[1], _DOT_BITS[4]),  # row 0
    (_DOT_BITS[2], _DOT_BITS[5]),  # row 1
    (_DOT_BITS[3], _DOT_BITS[6]),  # row 2
    (_DOT_BITS[7], _DOT_BITS[8]),  # row 3
)

_BRAILLE_BASE = 0x2800


_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
              ast.UAdd, ast.USub)

# How the refusals name the parts of Python that are not arithmetic.
_REFUSED: tuple[tuple[tuple[type, ...], str], ...] = (
    ((ast.Attribute,), "a dot after a name or value"),
    ((ast.Subscript, ast.List), "square brackets"),
    ((ast.Tuple,), "a comma outside a function"),
    ((ast.Compare,), "a comparison"),
    ((ast.BoolOp,), "and, or, not"),
    ((ast.IfExp,), "an if"),
    ((ast.JoinedStr,), "text"),
    ((ast.Starred,), "a star before a value"),
    ((ast.NamedExpr,), "a name being set"),
    ((ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp), "a loop"),
)


def _refusal(tree: ast.Expression, variables: Iterable[str]) -> str:
    """Why ``tree`` is more than arithmetic on allowed names; "" when it is not.

    An allow-list: a kind of node not named here is refused, so a later Python
    cannot add a way through.
    """
    called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.Load, ast.BinOp, *_OPERATORS)):
            continue                    # the walk reaches a BinOp's operator by itself
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return "not allowed: and, or, not"
        elif isinstance(node, (ast.operator, ast.unaryop)):
            return "not allowed: this operator, use + - * / ^"
        elif isinstance(node, ast.Constant):
            if type(node.value) not in (int, float):     # a bool is an int subclass
                text = isinstance(node.value, (str, bytes))
                return f"not allowed: {'text' if text else node.value}"
        elif isinstance(node, ast.Name):
            known = node.id in variables or (
                node.id in _SAFE_NAMES and not node.id.startswith("_"))
            function = node.id not in variables and callable(_SAFE_NAMES.get(node.id))
            if not known:
                return f"unknown name: {node.id}"
            if function and id(node) not in called:
                return f"{node.id} needs a value, as in {node.id}(x)"
            if not function and id(node) in called:
                return f"{node.id} is not a function"
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                return "not allowed: calling anything but a function name"
            if node.keywords:
                return f"not allowed: a named argument, {node.keywords[0].arg}"
        else:
            return "not allowed: " + next(
                (words for kinds, words in _REFUSED if isinstance(node, kinds)),
                "anything but arithmetic")
    return ""


class _BoundedPowers(ast.NodeTransformer):
    """Turn every ``a ** b`` into ``_pow(a, b)``, after the check has passed."""

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:  # noqa: N802 (ast's name)
        self.generic_visit(node)
        if not isinstance(node.op, ast.Pow):
            return node
        call = ast.Call(func=ast.Name(id="_pow", ctx=ast.Load()),
                        args=[node.left, node.right], keywords=[])
        return ast.copy_location(call, node)


def checked_code(expr: str, variables: Iterable[str]) -> CodeType:
    """Compile ``expr`` for ``eval``, once it is known to be only arithmetic.

    Numbers, ``variables``, the names in ``_SAFE_NAMES``, arithmetic and calls to
    the safe functions pass. A caret ``^`` is treated as ``**``. Anything else
    raises :class:`GraphError` saying what was refused, before any of it runs.
    """
    try:
        tree = ast.parse(expr.replace("^", "**"), "<expression>", "eval")
        refusal = _refusal(tree, variables)
        if not refusal:
            bounded = ast.fix_missing_locations(_BoundedPowers().visit(tree))
            return compile(bounded, "<expression>", "eval")
    except (SyntaxError, ValueError) as exc:
        raise GraphError(f"cannot compile {expr!r}: {exc}") from exc
    except (RecursionError, MemoryError) as exc:
        raise GraphError("expression too long or too deeply nested") from exc
    raise GraphError(refusal)


def compile_expr(expr: str) -> Callable[[float], float]:
    """Compile ``expr`` into a callable ``f(x) -> float``.

    :func:`checked_code` says what an expression may hold; it is evaluated with
    an empty ``__builtins__`` and only the safe math names (plus ``x``) in scope.
    Raises :class:`GraphError` if it cannot be compiled or holds anything else.
    """
    code = checked_code(expr, ("x",))

    globals_ns: dict[str, object] = {"__builtins__": {}}

    def f(x: float) -> float:
        local_ns = dict(_SAFE_NAMES)
        local_ns["x"] = x
        try:
            return eval(code, globals_ns, local_ns)  # noqa: S307 - checked_code let it through
        except (ValueError, ZeroDivisionError, OverflowError, ArithmeticError):
            raise
        except Exception as exc:  # TypeError: a wrong number of arguments
            raise GraphError(f"cannot evaluate {expr!r}: {exc}") from exc

    # Probe once so a wrong call surfaces at compile time, not first sample.
    try:
        f(0.0)
    except GraphError:
        raise
    except (ValueError, ZeroDivisionError, OverflowError, ArithmeticError) as exc:
        # A domain error at x=0 is fine; the expression itself is valid.
        _log.debug("expression is undefined at 0: %s", exc)
    return f


def sample(
    expr: str | Callable[[float], float],
    xmin: float,
    xmax: float,
    n: int = 160,
) -> list[Point]:
    """Sample ``expr`` at ``n`` evenly spaced points in ``[xmin, xmax]``.

    ``expr`` may be a string (compiled here) or an already-compiled callable.
    Each result is ``(x, y)`` where ``y`` is ``None`` at points where the
    function is undefined (it raises a math/arithmetic error).
    """
    f = compile_expr(expr) if isinstance(expr, str) else expr
    if n <= 0:
        return []
    if n == 1:
        xs = [xmin]
    else:
        step = (xmax - xmin) / (n - 1)
        xs = [xmin + step * i for i in range(n)]

    points: list[Point] = []
    for x in xs:
        try:
            y = float(f(x))
            if not math.isfinite(y):
                y = None
        except (ValueError, ZeroDivisionError, OverflowError, ArithmeticError):
            y = None                    # counted and logged below
        points.append((x, y))
    undefined = sum(y is None for _x, y in points)
    if undefined:
        _log.debug("%d of %d points are undefined", undefined, len(points))
    return points


def _finite_points(points: list[Point]) -> list[tuple[float, float]]:
    return [
        (x, y)
        for (x, y) in points
        if y is not None and math.isfinite(x) and math.isfinite(y)
    ]


def braille_plot(
    points: list[Point],
    width: int = 70,
    height: int = 22,
    *,
    xmin: float | None = None,
    xmax: float | None = None,
    ymin: float | None = None,
    ymax: float | None = None,
) -> str:
    """Render ``points`` onto a braille canvas ``height`` lines by ``width`` chars.

    ``points`` are ``(x, y)`` pairs where ``y`` may be ``None`` (undefined and
    skipped). When a bound is ``None`` it is auto-ranged from the finite points;
    the y-range is padded slightly and a flat line is given a unit span. A zero
    axis line is drawn for any axis whose value 0 falls inside the range. Points
    outside the resolved range are skipped. Returns the multi-line string.
    """
    width = max(1, int(width))
    height = max(1, int(height))
    px_w = width * 2
    px_h = height * 4

    finite = _finite_points(points)

    # Resolve x-range.
    if xmin is None or xmax is None:
        if finite:
            xs = [x for (x, _y) in finite]
            ax_min, ax_max = min(xs), max(xs)
        else:
            ax_min, ax_max = 0.0, 1.0
        rxmin = ax_min if xmin is None else xmin
        rxmax = ax_max if xmax is None else xmax
    else:
        rxmin, rxmax = xmin, xmax
    if rxmax <= rxmin:
        rxmax = rxmin + 1.0

    # Resolve y-range (pad slightly; handle a flat line).
    if ymin is None or ymax is None:
        if finite:
            ys = [y for (_x, y) in finite]
            ay_min, ay_max = min(ys), max(ys)
        else:
            ay_min, ay_max = 0.0, 1.0
        if ay_max <= ay_min:
            ay_min -= 1.0
            ay_max += 1.0
        else:
            pad = (ay_max - ay_min) * 0.05
            ay_min -= pad
            ay_max += pad
        rymin = ay_min if ymin is None else ymin
        rymax = ay_max if ymax is None else ymax
    else:
        rymin, rymax = ymin, ymax
    if rymax <= rymin:
        rymax = rymin + 1.0

    # Bit grid: one int per character cell.
    cells = [[0] * width for _ in range(height)]

    def set_pixel(px: int, py: int) -> None:
        if 0 <= px < px_w and 0 <= py < px_h:
            cell = cells[py // 4][px // 2]
            cells[py // 4][px // 2] = cell | _PIXEL_BITS[py % 4][px % 2]

    def to_px(x: float) -> int:
        frac = (x - rxmin) / (rxmax - rxmin)
        return int(round(frac * (px_w - 1)))

    def to_py(y: float) -> int:
        frac = (y - rymin) / (rymax - rymin)
        # Invert so larger y is higher on screen (smaller row).
        return int(round((1.0 - frac) * (px_h - 1)))

    # Zero axis lines (drawn first so data sits on top).
    if rymin <= 0.0 <= rymax:
        zy = to_py(0.0)
        for px in range(px_w):
            set_pixel(px, zy)
    if rxmin <= 0.0 <= rxmax:
        zx = to_px(0.0)
        for py in range(px_h):
            set_pixel(zx, py)

    # Plot the data points.
    for x, y in finite:
        if not (rxmin <= x <= rxmax and rymin <= y <= rymax):
            continue
        set_pixel(to_px(x), to_py(y))

    lines = ["".join(chr(_BRAILLE_BASE | bits) for bits in row) for row in cells]
    return "\n".join(lines)
