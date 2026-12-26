"""SUMPRODUCT takes computed arrays, not only plain ranges.

A computed argument (``A1:A3%``, ``A1:A3/100``, ``(A1:A3>15)*A1:A3``, an array
literal) reaches the function as a list of rows. It used to be dropped, so the
result was the sum of whatever plain ranges were left, or 0 with none: a wrong
number, with no error to warn of it.
"""

from __future__ import annotations

import pytest

from abax.core.workbook import Workbook


def _value(formula: str):
    sheet = Workbook().sheets[0]
    cells = {"A1": "10", "A2": "20", "A3": "30", "B1": "1", "C1": "2", "D1": "3"}
    for ref, text in cells.items():
        sheet.set(ref, text)
    sheet.set("F1", formula)
    return sheet.get("F1")


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        # Percent weights: 0.1*10 + 0.2*20 + 0.3*30.
        ("=SUMPRODUCT(A1:A3%,A1:A3)", 14.0),
        ("=SUMPRODUCT(A1:A3/100,A1:A3)", 14.0),
        ("=SUMPRODUCT(-A1:A3,A1:A3)", -1400.0),
        # One computed argument and nothing else.
        ("=SUMPRODUCT(A1:A3*A1:A3)", 1400.0),
        # The conditional-sum idiom: only 20 and 30 are over 15.
        ("=SUMPRODUCT((A1:A3>15)*A1:A3)", 50.0),
        # Array literals, as a column and as a row.
        ("=SUMPRODUCT({1;2;3},A1:A3)", 140.0),
        ("=SUMPRODUCT({1,2,3},B1:D1)", 14.0),
        ("=SUMPRODUCT(B1:D1*2,B1:D1)", 28.0),
    ],
)
def test_computed_array_arguments_are_used(formula, expected):
    assert _value(formula) == pytest.approx(expected)


def test_plain_ranges_are_unchanged():
    assert _value("=SUMPRODUCT(A1:A3,A1:A3)") == 1400.0


def test_computed_array_of_another_length_is_a_value_error():
    assert str(_value("=SUMPRODUCT(A1:A2*2,A1:A3)")) == "#VALUE!"
