"""The external-workbook loader is registered by the engine, not fetched by core.

Each case is about what importing a module does, so each runs in a fresh
interpreter.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import abax

_READ = """
import sys, time
sys.path.insert(0, sys.argv[1])
{first}
from abax.core.errors import is_error
from abax.core.externref import HUB
HUB.set_base_dir(sys.argv[2])
HUB.set_enabled(True)
end = time.monotonic() + 20
value = HUB.lookup("data.csv", "", 0, 0)
while str(value) == "#N/A" and time.monotonic() < end:
    time.sleep(0.01)
    value = HUB.lookup("data.csv", "", 0, 0)
print(value)
print(sorted(m for m in sys.modules if m.startswith("abax.engine")) != [])
"""


def _child(first: str, tmp_path) -> list[str]:
    (tmp_path / "data.csv").write_text("7\n", encoding="utf-8")
    env = {**os.environ, "APPDATA": str(tmp_path), "LOCALAPPDATA": str(tmp_path),
           "WIN_PD_OVERRIDE_APPDATA": str(tmp_path),
           "WIN_PD_OVERRIDE_LOCAL_APPDATA": str(tmp_path),
           "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path),
           "XDG_DATA_HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path),
           "XDG_STATE_HOME": str(tmp_path)}
    root = str(Path(abax.__file__).parent.parent)
    done = subprocess.run(
        [sys.executable, "-B", "-c", _READ.format(first=first), root, str(tmp_path)],
        capture_output=True, encoding="utf-8", env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


@pytest.mark.parametrize("first", [
    "from abax.engine.document import Document",
    "from abax.engine import extloaders",
    "import abax.api",
])
def test_whatever_opens_a_document_brings_the_loader(first, tmp_path):
    assert _child(first, tmp_path) == ["7", "True"]


def test_core_alone_refuses_and_does_not_load_the_engine(tmp_path):
    # .csv is not a format core knows, and core goes looking for nobody.
    assert _child("", tmp_path) == ["#REF!", "False"]
