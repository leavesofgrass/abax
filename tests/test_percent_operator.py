"""The ``%`` operator: postfix percent, beside abax's older binary modulo.

``50%`` is 0.5, as in Excel and gnumeric. ``10%3`` is a syntax error in both,
and has always been modulo in abax, so it stays modulo: ``%`` is modulo only
when the next token can start an operand, and percent everywhere else.
"""

from __future__ import annotations

import pytest

from abax.core import ast_nodes as A
from abax.core.errors import CellError
from abax.core.parser import parse
from abax.core.r1c1 import formula_a1_to_r1c1, formula_r1c1_to_a1
from abax.core.structure import adjust_formula
from abax.core.translate import shift_formula
from abax.core.workbook import Workbook


def _val(formula, at="D1", **cells):
    s = Workbook().sheets[0]
    for ref, raw in cells.items():
        s.set(ref, raw)
    s.set(at, formula)
    return s.get(at)


# --- modulo: these passed before postfix percent existed and must not change ---

@pytest.mark.parametrize("formula, want", [
    ("=10%3", 1.0),
    ("=10 % 3", 1.0),
    ("=-10%3", 2.0),                 # the sign binds first: (-10) mod 3
    ("=2^10%3", 1.0),                # the power binds first: 1024 mod 3
    ("=2*7%4", 2.0),                 # left to right with * and /
    ("=10%(1+2)", 1.0),
    ("=A1%B1", 1.0),
    ("=A1%SUM(B1,1)", 2.0),
    ("=SUM(A1%B1,1)", 2.0),
])
def test_modulo_keeps_its_meaning(formula, want):
    assert _val(formula, A1="10", B1="3") == want


def test_modulo_by_zero_is_still_div0():
    assert str(_val("=10%0")) == "#DIV/0!"


def test_modulo_still_broadcasts():
    assert _val("=SUM(A1:A3%2)", A1="1", A2="2", A3="3") == 2.0


# --- postfix percent ----------------------------------------------------------

@pytest.mark.parametrize("formula, want", [
    ("=50%", 0.5),
    ("=50 %", 0.5),
    ("=A1%", 0.1),
    ("=$A$1%", 0.1),
    ("=50%%", 0.005),
    ("=-50%", -0.5),
    ("=2^50%", 2 ** 0.5),            # percent binds tighter than ^
    ("=50%^2", 0.25),
    ("=-50%^2", 0.25),               # as -2^2 is 4 in abax, Excel and gnumeric
    ("=(1+1)%", 0.02),
    ("=SUM(A1,1)%", 0.11),
    ("=SUM(50%,25%)", 0.75),
    ("=ROUND(12.6%,2)", 0.13),
    ("=IF(TRUE,5%,1)", 0.05),
    ("=200*10%", 20.0),
    ("=10%*200", 20.0),
    ("=10%/2", 0.05),
    ("=100+10%", 100.1),
    ("=TRUE%", 0.01),
    ("=C9%", 0.0),                   # blank cell
    ('="50"%', 0.5),                 # numeric text, as for the other operators
    ("=LET(r,8%,r*100)", 8.0),
    ("=LAMBDA(x,x%)(50)", 0.5),
    ("=SUM({50%,25%})", 0.75),
    ("=SUM(A1:B1%)", 0.13),
])
def test_postfix_percent(formula, want):
    assert _val(formula, A1="10", B1="3") == pytest.approx(want)


def test_a_sign_after_percent_adds_or_subtracts():
    """Excel and gnumeric agree here. abax used to read these as modulo of a
    signed number (10 mod -3 = -2), which no other spreadsheet does."""
    assert _val("=10%-3") == pytest.approx(-2.9)
    assert _val("=10%+3") == pytest.approx(3.1)


def test_percent_then_modulo():
    assert _val("=50%%3") == pytest.approx(0.5)       # (50%) mod 3
    assert _val("=10%3%") == pytest.approx(10 % 0.03)  # 10 mod (3%)


def test_percent_with_comparison_and_text():
    assert _val("=10%=0.1") is True
    assert _val("=50%<1") is True
    assert _val('=50%&" off"') == "0.5 off"


@pytest.mark.parametrize("formula, code", [
    ("=#REF!%", "#REF!"),
    ("=#DIV/0!%", "#DIV/0!"),
    ("=(1/0)%", "#DIV/0!"),
    ('="abc"%', "#VALUE!"),
])
def test_percent_passes_errors_through(formula, code):
    v = _val(formula)
    assert isinstance(v, CellError) and str(v) == code


def test_a_leading_percent_is_not_a_formula():
    assert isinstance(_val("=%5"), CellError)
    assert isinstance(_val("=%"), CellError)


def test_percent_applies_after_implicit_intersection():
    v = _val("=@A1:A3%", at="B2", A1="10", A2="20", A3="30")
    assert v == pytest.approx(0.2)


def test_percent_spills_over_a_range():
    s = Workbook().sheets[0]
    for ref, raw in (("A1", "10"), ("A2", "x"), ("A3", "30")):
        s.set(ref, raw)
    s.set("C1", "=A1:A3%")
    assert s.get("C1") == pytest.approx(0.1)
    assert str(s.get("C2")) == "#VALUE!"
    assert s.get("C3") == pytest.approx(0.3)


def test_percent_cell_recalculates():
    s = Workbook().sheets[0]
    s.set("A1", "10")
    s.set("B1", "=A1%")
    assert s.get("B1") == pytest.approx(0.1)
    s.set("A1", "40")
    assert s.get("B1") == pytest.approx(0.4)


def test_parse_tree():
    assert parse("50%") == A.Unary("%", A.Number(50.0))
    assert parse("10%3") == A.Binary("%", A.Number(10.0), A.Number(3.0))
    assert parse("-A1%") == A.Unary("-", A.Unary("%", A.Ref("A1")))


# --- formula rewriting keeps the sign -------------------------------------------

REWRITES = [
    # formula, after one row is inserted at the top or the formula moves down one
    ("=A1%", "=A2%"),
    ("=A1%%", "=A2%%"),
    ("=-A1%", "=-A2%"),
    ("=2^A1%", "=2^A2%"),
    ("=(A1+B1)%", "=(A2+B2)%"),
    ("=SUM(A1%,B1:B3%)", "=SUM(A2%,B2:B4%)"),
    ("=A1%*B1", "=A2%*B2"),
    ("=A1%-B1", "=A2%-B2"),
    ("=A1%B1", "=A2%B2"),            # modulo
    ('=A1%&"%"', '=A2%&"%"'),
]


@pytest.mark.parametrize("raw, moved", REWRITES)
def test_structure_edit_keeps_percent(raw, moved):
    assert adjust_formula(raw, "Sheet1", "Sheet1", "row", 0, 1) == moved


@pytest.mark.parametrize("raw, moved", REWRITES)
def test_translate_keeps_percent(raw, moved):
    assert shift_formula(raw, 1, 0) == moved


@pytest.mark.parametrize("raw", [raw for raw, _ in REWRITES])
def test_r1c1_round_trip_keeps_percent(raw):
    there = formula_a1_to_r1c1(raw, 4, 4)
    assert there.count("%") == raw.count("%")
    assert formula_r1c1_to_a1(there, 4, 4) == raw


@pytest.mark.parametrize("raw", [raw for raw, _ in REWRITES if '"' not in raw])
def test_rewriting_keeps_the_parse(raw):
    """A rewrite drops spaces; that must not turn percent into modulo."""
    spaced = raw.replace("%", " % ")
    assert parse(shift_formula(spaced, 1, 0)[1:]) == parse(shift_formula(raw, 1, 0)[1:])
