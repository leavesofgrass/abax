"""Missing values become empty cells, whichever marker the library used.

pandas has several spellings of "no value here": ``None``, ``float('nan')``,
``NaT`` and ``pd.NA``. pandas 3 made its string dtype the default, so a missing
string that used to reach ``df_to_sheet`` as ``None`` now arrives as NaN, and
the literal text ``nan`` landed in the sheet.

The first half needs no pandas: it uses stand-ins with the same comparison
behaviour, so the defect is red on every machine. The second half runs the real
thing where pandas is installed (CI's ``science`` job).
"""

from __future__ import annotations

import pytest

from abax.core.console_ns import build_namespace
from abax.core.workbook import Workbook
from abax.engine import statfiles


class NAType:
    """Behaves like ``pd.NA``: comparisons give NA, and NA has no truth value."""

    def __eq__(self, other):
        return self

    def __ne__(self, other):
        return self

    __hash__ = object.__hash__

    def __bool__(self):
        raise TypeError("boolean value of NA is ambiguous")

    def __str__(self):
        return "<NA>"


class _FakeFrame:
    """The three things ``df_to_sheet`` asks of a DataFrame."""

    def __init__(self, columns, rows):
        self.columns = columns
        self.iloc = rows

    def __len__(self):
        return len(self.iloc)


MISSING = [
    pytest.param(None, id="None"),
    pytest.param(float("nan"), id="nan"),
    pytest.param(NAType(), id="NA"),
]


@pytest.mark.parametrize("marker", MISSING)
def test_df_to_sheet_writes_an_empty_cell_for_a_missing_value(marker):
    wb = Workbook()
    ns = build_namespace(wb)
    ns["df_to_sheet"](_FakeFrame(["name", "n"], [["Ann", 1], [marker, 2]]))
    assert wb.sheet.get_raw(1, 0) == "Ann"
    assert wb.sheet.get_raw(2, 0) == ""
    assert wb.sheet.get_raw(2, 1) == "2"


def test_a_signaling_decimal_nan_is_missing_not_a_crash():
    # Comparing it with anything raises InvalidOperation, an ArithmeticError.
    from decimal import Decimal

    from abax.core.console_ns import is_missing

    assert is_missing(Decimal("sNaN")) is True
    assert is_missing(Decimal("NaN")) is True
    assert is_missing(Decimal("0")) is False

    wb = Workbook()
    ns = build_namespace(wb)
    ns["df_to_sheet"](_FakeFrame(["v", "n"], [[Decimal("sNaN"), 1], [Decimal("2.5"), 2]]))
    assert wb.sheet.get_raw(1, 0) == ""
    assert wb.sheet.get_raw(2, 0) == "2.5"
    assert wb.sheet.get_raw(2, 1) == "2"


def test_df_to_sheet_keeps_values_that_only_look_missing():
    wb = Workbook()
    ns = build_namespace(wb)
    ns["df_to_sheet"](_FakeFrame(["v"], [[0], [False], ["nan"], [""]]))
    assert [wb.sheet.get_raw(r, 0) for r in range(1, 5)] == ["0", "False", "nan", ""]


@pytest.mark.parametrize("marker", MISSING)
def test_statfiles_renders_a_missing_value_as_empty_text(marker):
    assert statfiles._stringify(marker) == ""


# --- the real library -------------------------------------------------------


def test_df_to_sheet_with_a_missing_string_in_a_real_frame():
    pd = pytest.importorskip("pandas")
    wb = Workbook()
    ns = build_namespace(wb)
    # No dtype given: object with None on pandas 2, str with NaN on pandas 3.
    ns["df_to_sheet"](pd.DataFrame({"name": ["Ann", None, "Cy"]}))
    assert [wb.sheet.get_raw(r, 0) for r in range(4)] == ["name", "Ann", "", "Cy"]


def test_df_to_sheet_with_every_pandas_missing_marker():
    pd = pytest.importorskip("pandas")
    wb = Workbook()
    ns = build_namespace(wb)
    ns["df_to_sheet"](pd.DataFrame({
        "s": pd.array(["a", None], dtype="string"),
        "i": pd.array([1, None], dtype="Int64"),
        "t": pd.to_datetime(["2026-01-02", None]),
        "f": [1.5, float("nan")],
    }))
    assert [wb.sheet.get_raw(2, c) for c in range(4)] == ["", "", "", ""]
    assert wb.sheet.get_raw(1, 0) == "a"
    assert wb.sheet.get_raw(1, 1) == "1"


def test_statfiles_renders_real_pandas_markers_as_empty_text():
    pd = pytest.importorskip("pandas")
    assert statfiles._stringify(pd.NA) == ""
    assert statfiles._stringify(pd.NaT) == ""
