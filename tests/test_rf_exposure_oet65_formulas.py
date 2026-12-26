"""EXEMPTSAR and MODEDUTY, and the reflection default the formulas keep."""

from __future__ import annotations

import math

import pytest

from abax.core.completion import signature
from abax.core.errors import CellError
from abax.core.funcmeta import category_key
from abax.core.science import rf_exposure as X
from abax.core.workbook import Workbook


def _val(formula):
    s = Workbook().sheets[0]
    s.set("A1", formula)
    return s.get("A1")


def _is_err(v, code):
    return isinstance(v, CellError) and str(v) == code


def test_exemptsar_formula():
    assert _val("=EXEMPTSAR(1e9,0.02)") == pytest.approx(0.060)     # Hz and metres in, W out
    assert _val("=EXEMPTSAR(1296e6,0.3)") == pytest.approx(2.64384)
    assert _is_err(_val("=EXEMPTSAR(146e6,0.1)"), "#NUM!")
    assert _is_err(_val("=EXEMPTSAR(1296e6,1)"), "#NUM!")
    assert _is_err(_val("=EXEMPTSAR(1296e6)"), "#VALUE!")


def test_modeduty_formula():
    assert _val('=MODEDUTY("ssb")') == 0.2
    assert _val('=MODEDUTY("SSB processed")') == 0.5
    assert _val('=AVGPOWER(100,MODEDUTY("cw"),50%)') == pytest.approx(20.0)
    assert _is_err(_val('=MODEDUTY("ft8")'), "#VALUE!")
    assert _is_err(_val("=MODEDUTY()"), "#VALUE!")
    assert _is_err(_val("=MODEDUTY(#REF!)"), "#REF!")


def test_new_functions_are_described():
    assert signature("EXEMPTSAR") == "EXEMPTSAR(freq_hz, distance_m)"
    assert signature("MODEDUTY") == "MODEDUTY(mode)"
    for name in ("EXEMPTSAR", "MODEDUTY"):
        assert category_key(name) == "rf"


def test_formula_defaults_stay_free_space():
    """Saved workbooks keep their results: the formulas' default is still 1."""
    assert _val("=PWRDENSITY(100,1)") == pytest.approx(100 / (4 * math.pi) / 10)
    assert _val("=MPEDIST(100,146e6)") == pytest.approx(
        X.compliance_distance(100.0, 146.0, "uncontrolled", 1.0))
