"""The cells a dialog reads from and writes to, checked in plain words.

A typing slip in a range or an output field used to raise an error nothing
caught, which closed the program. These helpers raise :class:`NotACell`, a
``ValueError``, which the dialogs already show in a warning box; and
:func:`refuses_in_words` catches the ones raised outside their own ``try``.
"""

from __future__ import annotations

import functools

from .._qtcompat import QMessageBox
from ...core.errors import FormulaError
from ...core.reference import parse_a1, parse_range


class NotACell(ValueError):
    """The text in a cell or range field names no cell."""


def output_cell(text: str) -> tuple[int, int]:
    """``"E1"`` as ``(row, col)``; :class:`NotACell` if it is no cell."""
    try:
        return parse_a1(text)
    except FormulaError:
        raise NotACell(f"Not a cell: {text.strip()}") from None


def input_range(text: str) -> tuple[int, int, int, int]:
    """``"A1:B4"`` as ``(r1, c1, r2, c2)``; :class:`NotACell` if it is no range."""
    try:
        return parse_range(text)
    except FormulaError:
        raise NotACell(f"Not a range: {text.strip()}") from None


def count(n: int, noun: str) -> str:
    """``1 row``, ``2 rows``: a number with its noun in the right form."""
    return f"{n} {noun}{'' if n == 1 else 's'}"


def refuses_in_words(title: str):
    """Decorate a dialog's slot: a bad cell or range becomes a warning box."""
    def wrap(method):
        @functools.wraps(method)
        def slot(self, *_args):
            try:
                return method(self)
            except NotACell as exc:
                QMessageBox.warning(self, title, str(exc))
                return None
        return slot
    return wrap
