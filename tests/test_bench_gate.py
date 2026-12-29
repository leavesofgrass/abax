"""The benchmark gate can fail: made-up numbers in, exit code 1 out.

Nothing is timed. ``measure`` and the baseline are replaced by numbers written
here, so the committed baseline is neither used nor touched.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bench_gate.py"

BASE = {"cold_cells_per_sec": 1000.0, "warm_cells_per_sec": 2000.0,
        "mem_bytes_per_cell": 100.0}


@pytest.fixture()
def gate(monkeypatch, tmp_path):
    """``run(**changed)``: the exit code when these numbers differ from the baseline."""
    monkeypatch.syspath_prepend(str(_SCRIPT.parent))   # undoes the script's own additions
    spec = importlib.util.spec_from_file_location("bench_gate_under_test", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    size = {"rows": 2, "cols": 3, "cells": 6, "repeat": 1}
    baseline = tmp_path / "baseline.json"
    module.write_baseline({**size, **BASE}, baseline)
    load = module.load_baseline
    monkeypatch.setattr(module, "load_baseline", lambda: load(baseline))

    def run(*argv, **changed):
        monkeypatch.setattr(module, "measure", lambda *a: {**size, **BASE, **changed})
        return module.main(list(argv))

    run.baseline = baseline
    return run


def test_the_same_numbers_pass(gate, capsys):
    assert gate() == 0
    assert "RESULT: PASS" in capsys.readouterr().out


@pytest.mark.parametrize("metric, just_inside, just_outside", [
    ("cold_cells_per_sec", 701.0, 699.0),        # 30 percent slower is the limit
    ("warm_cells_per_sec", 1401.0, 1399.0),
    ("mem_bytes_per_cell", 129.0, 131.0),        # memory fails by growing
])
def test_each_metric_can_fail_the_gate(gate, capsys, metric, just_inside, just_outside):
    assert gate(**{metric: just_inside}) == 0
    assert "REGRESSED" not in capsys.readouterr().out
    assert gate(**{metric: just_outside}) == 1
    out = capsys.readouterr().out
    assert out.count("REGRESSED") == 1
    assert "RESULT: FAIL" in out


def test_getting_better_never_fails(gate):
    assert gate(cold_cells_per_sec=9e9, warm_cells_per_sec=9e9, mem_bytes_per_cell=1.0) == 0


def test_the_threshold_moves_the_limit(gate):
    assert gate("--threshold", "0.1", cold_cells_per_sec=850.0) == 1
    assert gate("--threshold", "0.2", cold_cells_per_sec=850.0) == 0


def test_a_missing_baseline_is_not_a_pass(gate):
    gate.baseline.unlink()
    assert gate() == 2
