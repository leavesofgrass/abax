"""A typed expression cannot end the program or hang it.

A power of a negative number gives a complex result, and a power of powers
gives a number with millions of digits. Both are turned into the errors the
callers already treat as "undefined here".
"""

from __future__ import annotations

import pytest

from abax.core import graphing
from abax.core.graphing import GraphError, checked_code, compile_expr, sample


@pytest.mark.parametrize("expr", ["x^0.5", "x^(1/3)", "(0-1)^0.5 + x", "pow(x, 0.5)"])
def test_a_root_of_a_negative_number_is_undefined_not_a_crash(expr):
    points = sample(expr, -10.0, 10.0, 21)
    assert len(points) == 21
    assert points[0][1] is None                  # x = -10: no real value
    assert all(y is None or isinstance(y, float) for _x, y in points)


def test_a_complex_result_is_a_value_error():
    with pytest.raises(ValueError, match="not a real number"):
        compile_expr("x^0.5")(-4.0)


def test_real_powers_are_unchanged():
    assert compile_expr("x^0.5")(4.0) == pytest.approx(2.0)
    assert compile_expr("2^10")(0.0) == 1024
    assert compile_expr("(0-2)^3")(0.0) == -8
    assert compile_expr("2^(0-1)")(0.0) == pytest.approx(0.5)
    assert compile_expr("x^2")(-3.0) == pytest.approx(9.0)


@pytest.mark.parametrize("expr", ["2^5000", "factorial(20000)", "comb(40000, 20000)",
                                  "perm(40000, 20000)",
                                  # These four ran for minutes before the bound.
                                  "9^9^9", "x^9^9^9 + 9^9^9", "9^9^7*x", "factorial(9^9)"])
def test_a_number_too_large_to_plot_is_an_overflow(expr):
    with pytest.raises(OverflowError):
        compile_expr(expr)(0.0)


def test_a_number_too_large_is_undefined_in_a_sample():
    assert all(y is None for _x, y in sample("2^5000", 0.0, 1.0, 5))


def test_rounding_to_a_huge_digit_count_is_refused_not_a_hang():
    with pytest.raises(OverflowError):
        compile_expr("round(5, -10000000) + x")(0.0)
    with pytest.raises(OverflowError):
        compile_expr("round(x, 10^9)")(0.5)


def test_ordinary_rounding_is_unchanged():
    assert compile_expr("round(x)")(2.6) == 3
    assert compile_expr("round(x, 2)")(2.345678) == round(2.345678, 2)
    assert compile_expr("round(x, -1)")(1234.0) == 1230.0


def test_the_bound_helper_cannot_be_typed():
    for name in graphing._SAFE_NAMES:
        if name.startswith("_"):
            with pytest.raises(GraphError, match="unknown name"):
                checked_code(f"{name}(2, 3)", ("x",))
