"""A function pack that breaks is recorded, logged and shown by ``abax doctor``.

The packs register when ``abax.core.functions`` is first imported, so a broken
one is staged in a fresh interpreter: this process has already imported them.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import abax
from abax import doctor
from abax.core import functions

_CHILD = """
import json, sys
sys.path.insert(0, sys.argv[1])
broken = sys.argv[2]
sys.modules[broken] = None          # importing it now raises ImportError
from abax.core import functions
from abax import doctor
items = dict(doctor.collect_report().sections)["Function packs"]
print(json.dumps({
    "failures": functions.PACK_FAILURES,
    "sum": "SUM" in functions.FUNCTIONS,
    "log": callable(functions.FUNCTIONS["LOG"]),
    "lines": [item.line() for item in items],
    "problems": [item.name for item in items if item.problem],
}))
"""


def _import_with_broken(module: str, tmp_path) -> tuple[dict, str]:
    env = {**os.environ, "APPDATA": str(tmp_path), "LOCALAPPDATA": str(tmp_path),
           "WIN_PD_OVERRIDE_APPDATA": str(tmp_path),
           "WIN_PD_OVERRIDE_LOCAL_APPDATA": str(tmp_path),
           "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path),
           "XDG_DATA_HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path),
           "XDG_STATE_HOME": str(tmp_path)}
    root = str(Path(abax.__file__).parent.parent)
    done = subprocess.run([sys.executable, "-B", "-c", _CHILD, root, module],
                          capture_output=True, encoding="utf-8", env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout), done.stderr


# One of each kind: from the list, from core.science, and a context pack.
@pytest.mark.parametrize("module, pack", [
    ("abax.core.regex_fns", "regex_fns"),
    ("abax.core.science.hamlog", "hamlog"),
    ("abax.core.reffuncs", "reffuncs"),
])
def test_a_broken_pack_is_recorded_logged_and_reported(module, pack, tmp_path):
    child, stderr = _import_with_broken(module, tmp_path)
    assert list(child["failures"]) == [pack]
    assert child["sum"] and child["log"], "the other functions must still be there"
    assert f"function pack {pack} did not load" in stderr
    assert child["problems"] == [pack]
    assert any(line.startswith(f"problem: {pack}, did not load") for line in child["lines"])


def test_every_pack_loads_here():
    assert functions.PACK_FAILURES == {}
    assert {"math_fns", "livearray", "hamlog", "reffuncs", "lambda_fns"} <= set(
        functions.FUNCTION_PACKS)


def test_doctor_counts_the_packs():
    items = dict(doctor.collect_report().sections)["Function packs"]
    count = len(functions.FUNCTION_PACKS)
    assert [item.line() for item in items] == [f"ok: function packs, all {count} loaded"]


def test_a_failed_pack_makes_doctor_fail(monkeypatch):
    monkeypatch.setitem(functions.PACK_FAILURES, "regex_fns", "ImportError: gone")
    report = doctor.collect_report()
    assert "regex_fns" in report.problems
