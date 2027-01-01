"""What a typed graph or ODE expression may hold, checked before it is evaluated.

``eval`` with empty builtins is not a boundary: ``().__class__`` walks out of
it. The check refuses the expression in words, and none of it runs.
"""

from __future__ import annotations

import logging
import os

import pytest

from abax.core import graphing
from abax.core.graphing import GraphError, compile_expr, sample

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REFUSED = [
    ("().__class__.__bases__[0].__subclasses__()",
     "not allowed: calling anything but a function name"),
    ("(1).__class__", "not allowed: a dot after a name or value"),
    ("x if x > 0 else 0", "not allowed: an if"),
    ("x > 0", "not allowed: a comparison"),
    ("x and 1", "not allowed: and, or, not"),
    ("not x", "not allowed: and, or, not"),
    ("[1, 2][0]", "not allowed: square brackets"),
    ("max(*[1, 2])", "not allowed: a star before a value"),
    ("(lambda: 1)()", "not allowed: calling anything but a function name"),
    ("sin(1)(2)", "not allowed: calling anything but a function name"),
    ("[y for y in (1,)]", "not allowed: a loop"),
    ("round(x, ndigits=1)", "not allowed: a named argument, ndigits"),
    ("'text'", "not allowed: text"),
    ("f'{x}'", "not allowed: text"),
    ("1j", "not allowed: 1j"),
    ("True", "not allowed: True"),
    ("(x := 3)", "not allowed: a name being set"),
    ("x << 2", "not allowed: this operator, use + - * / ^"),
    ("~1", "not allowed: this operator, use + - * / ^"),
    ("sin", "sin needs a value, as in sin(x)"),
    ("pi(2)", "pi is not a function"),
    ("x(2)", "x is not a function"),
    ("foobar(2)", "unknown name: foobar"),
    ("__import__", "unknown name: __import__"),
]


@pytest.mark.parametrize("expr, words", REFUSED)
def test_anything_but_arithmetic_is_refused_in_words(expr, words):
    with pytest.raises(GraphError) as caught:
        compile_expr(expr)
    assert str(caught.value) == words


def test_a_refused_expression_never_runs(monkeypatch):
    ran = []
    monkeypatch.setitem(graphing._SAFE_NAMES, "sin", lambda v: ran.append(v) or 0.0)
    with pytest.raises(GraphError):
        compile_expr("sin(x).real")
    assert ran == []
    compile_expr("sin(x)")
    assert ran == [0.0]


@pytest.mark.parametrize("expr, at_2", [
    ("x^2 + 3*x - 1", 9), ("-x // 1 % 3", 1), ("+1.5e1", 15), ("max(x, 3, pi)", 3.141592653589793),
    ("round(x / 3, 2)", 0.67), ("logBASE(8, x)", 3), ("factorial(3)", 6), ("fPart(2.5)", 0.5),
])
def test_arithmetic_and_every_listed_function_still_work(expr, at_2):
    assert compile_expr(expr)(2) == pytest.approx(at_2)


def test_every_allowed_name_passes_the_check():
    for name, value in graphing._SAFE_NAMES.items():
        if name.startswith("_"):
            continue                    # a helper the check adds; nobody can type it
        graphing.checked_code(f"{name}(x)" if callable(value) else name, ("x",))


@pytest.mark.parametrize("expr", ["1 +", "x\0", "(" * 500 + "x" + ")" * 500,
                                  "x" + "+x" * 100_000])
def test_what_cannot_be_parsed_is_a_graph_error(expr):
    with pytest.raises(GraphError):
        compile_expr(expr)


def test_undefined_points_leave_a_debug_line(caplog):
    with caplog.at_level(logging.DEBUG, logger="abax.core.graphing"):
        sample("sqrt(x)", -2, 2, 5)
    assert "2 of 5 points are undefined" in caplog.text


# --- the ODE dialog --------------------------------------------------------


@pytest.fixture(scope="module")
def ode():
    pytest.importorskip("abax.gui._qtcompat")
    from abax.gui.dialogs import ode_dialog

    return ode_dialog


def test_the_ode_dialog_uses_the_same_check(ode):
    assert ode._compile2("t - y^2")(5.0, 2.0) == 1.0
    for expr, words in (("y.real", "not allowed: a dot after a name or value"),
                        ("x + t", "unknown name: x")):
        with pytest.raises(GraphError) as caught:
            ode._compile2(expr)
        assert str(caught.value) == words


@pytest.fixture()
def dialog(ode, monkeypatch):
    from speech_rig import listen

    from abax.gui._qtcompat import QApplication, QEvent
    from abax.gui.main_window import MainWindow
    from abax.settings import Settings

    app = QApplication.instance() or QApplication([])
    win = MainWindow(Settings())
    dlg = ode.ODEDialog(win)
    dlg.heard = listen(win)
    dlg.warned = []
    monkeypatch.setattr(ode.QMessageBox, "warning",
                        staticmethod(lambda _w, _t, text: dlg.warned.append(text)))
    dlg.sheet = win._doc.workbook.sheet
    yield dlg
    win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def test_a_bad_output_cell_is_refused_and_nothing_is_overwritten(dialog):
    dialog.sheet.set_cell(0, 3, "keep")            # D1, where it used to write instead
    dialog._out.setText("nowhere")
    dialog._apply()
    assert dialog.warned == ["Not a cell: nowhere"]
    assert dialog.sheet.get_raw(0, 3) == "keep"


def test_a_solution_is_spoken(dialog):
    dialog._out.setText("B2")
    dialog._apply()
    assert dialog.warned == []
    assert dialog.sheet.get_raw(1, 2) == "1"
    assert dialog.heard.words == ["101 points solved, at B2, rk4"]


@pytest.mark.parametrize("expr", ["10^400", "exp(y)*exp(700)"])
def test_a_value_too_large_is_refused_in_words(dialog, expr):
    dialog._expr.setText(expr)
    dialog._out.setText("B2")
    dialog._apply()                                 # must not raise
    assert dialog.warned == ["The numbers grow too large to compute."]
    assert dialog.sheet.get_raw(1, 1) == ""
    assert dialog.heard.words == []


def test_a_division_by_zero_while_solving_is_refused_in_words(dialog):
    dialog._expr.setText("1/(t - 1)")
    dialog._t1.setText("2")
    dialog._n.setText("2")                          # a step lands on t = 1
    dialog._method.setCurrentText("euler")
    dialog._out.setText("B2")
    dialog._apply()
    assert dialog.warned == ["Division by zero while solving."]
    assert dialog.sheet.get_raw(1, 1) == ""


def test_a_root_undefined_at_zero_can_still_be_solved(dialog):
    dialog._expr.setText("(t - 1)^0.5")             # not a real number at the probe
    dialog._t0.setText("2")
    dialog._t1.setText("3")
    dialog._out.setText("B2")
    dialog._apply()
    assert dialog.warned == []
    assert dialog.heard.words == ["101 points solved, at B2, rk4"]


def test_a_wrong_kind_of_value_while_solving_is_refused_in_words(dialog):
    dialog._expr.setText("factorial(1/y)")          # passes the probe, then fails
    dialog._out.setText("B2")
    dialog._apply()                                 # must not raise
    assert len(dialog.warned) == 1
    assert dialog.warned[0].startswith("Bad expression: ")
    assert dialog.sheet.get_raw(1, 1) == ""


@pytest.mark.parametrize("method", ["euler", "rk4"])
def test_a_solution_that_runs_to_infinity_is_not_written(dialog, method):
    dialog._expr.setText("y*y")
    dialog._t1.setText("50")
    dialog._method.setCurrentText(method)
    dialog._out.setText("B2")
    dialog._apply()
    assert dialog.warned == ["The numbers grow too large to compute."]
    assert dialog.sheet.get_raw(1, 1) == ""
    assert dialog.heard.words == []


def test_a_derivative_undefined_at_zero_can_still_be_solved(dialog):
    dialog._expr.setText("1/y")                     # the probe at (0, 0) divides by zero
    dialog._out.setText("B2")
    dialog._apply()
    assert dialog.warned == []
    assert dialog.heard.words == ["101 points solved, at B2, rk4"]
