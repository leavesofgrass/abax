"""Output sent to a file or a pipe never fails on a character.

A terminal takes any character. A file or a pipe gets the platform's own
encoding, which on Windows is a code page that lacks most of the world's
letters, and in the plain C locale is ASCII. These tests run the real command
in a child process with UTF-8 mode off, the way a user's shell would.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from abax.core.chartobj import ChartObject
from abax.core.workbook import Workbook

ROOT = Path(__file__).resolve().parents[1]
SALES = "\u58f2\u4e0a"          # "sales" in Japanese: in no Western code page


def _abax(cwd, *argv):
    env = dict(os.environ)
    env.pop("PYTHONIOENCODING", None)
    env.update(PYTHONUTF8="0", PYTHONCOERCECLOCALE="0", LC_ALL="C", LANG="C",
               PYTHONPATH=str(ROOT))
    done = subprocess.run([sys.executable, "-m", "abax", *argv], cwd=cwd, env=env,
                          capture_output=True, timeout=120, check=False)
    assert b"Traceback" not in done.stderr, done.stderr.decode("utf-8", "replace")
    return done.returncode, done.stdout.decode("utf-8")


def _book(tmp_path):
    wb = Workbook()
    for r, row in enumerate([["Month", SALES], ["Jan", "3"], ["Feb", "7"]]):
        for c, raw in enumerate(row):
            wb.sheet.set_cell(r, c, raw)
    wb.sheet.charts.append(
        ChartObject(id="chart1", kind="bar", source="A1:B3", title=SALES))
    path = tmp_path / "book.abax"
    path.write_text(json.dumps(wb.to_envelope()), encoding="utf-8")
    return path.name


def test_view_writes_any_character_to_a_pipe(tmp_path):
    code, out = _abax(tmp_path, "view", _book(tmp_path))
    assert code == 0 and SALES in out


def test_chart_writes_any_character_to_a_pipe(tmp_path):
    name = _book(tmp_path)
    for form in ((), ("--table",), ("--csv",), ("--json",)):
        code, out = _abax(tmp_path, "chart", name, *form)
        assert code == 0, form
        assert SALES in (json.loads(out)["charts"][0]["title"] if form == ("--json",)
                         else out), form
