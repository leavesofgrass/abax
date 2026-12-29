"""The reserved CLI seams: the ``--json`` flag and the ``chart`` subcommand."""

from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

import pytest

from abax import app


@pytest.fixture
def fake_chart(monkeypatch):
    calls = []
    mod = types.ModuleType("abax.cli_chart")

    def run(argv, *, json_output=False):
        calls.append((argv, json_output))
        return 7

    mod.run = run
    monkeypatch.setitem(sys.modules, "abax.cli_chart", mod)
    return calls


@pytest.fixture
def no_chart(monkeypatch):
    # A build that left the chart module out: hide it from the import.
    monkeypatch.delitem(sys.modules, "abax.cli_chart", raising=False)

    class _Hide:
        def find_spec(self, name, path=None, target=None):
            if name == "abax.cli_chart":
                raise ModuleNotFoundError(f"No module named {name!r}", name=name)
            return None

    monkeypatch.setattr(sys, "meta_path", [_Hide(), *sys.meta_path])


def test_json_flag_is_off_by_default_and_on_the_top_parser():
    parser = app._build_parser()
    assert parser.parse_args(["doctor"]).json is False
    assert parser.parse_args(["--json", "doctor"]).json is True


def test_chart_is_a_subcommand_not_a_file():
    assert app._normalize_argv(["chart", "x.abax"]) == ["chart", "x.abax"]


def test_chart_without_its_module_says_not_available_yet(no_chart, capsys):
    assert app.main(["chart", "x.abax"]) == 3
    out = capsys.readouterr()
    assert out.out == ""
    assert out.err == "Not available yet: abax chart\n"


def test_chart_hands_over_its_arguments_untouched(fake_chart):
    # The later lane parses these itself, so app.py need not know them.
    argv = ["--table", "my book.abax", "--sheet", "Data", "-o", "out.csv",
            "--csv", "--json", "--help", "--bins=3"]
    assert app.main(["chart", *argv]) == 7
    assert fake_chart == [(argv, False)]


def test_chart_receives_the_top_level_json_flag(fake_chart):
    assert app.main(["--json", "chart", "x.abax"]) == 7
    assert fake_chart == [(["x.abax"], True)]


def test_a_broken_chart_module_is_not_reported_as_missing(monkeypatch):
    monkeypatch.delitem(sys.modules, "abax.cli_chart", raising=False)

    class _Broken:
        def find_spec(self, name, path=None, target=None):
            if name == "abax.cli_chart":
                raise ModuleNotFoundError("No module named 'zzz'", name="zzz")
            return None

    monkeypatch.setattr(sys, "meta_path", [_Broken(), *sys.meta_path])
    with pytest.raises(ModuleNotFoundError):
        app.main(["chart", "x.abax"])


def test_chart_command_is_there(capsys):
    assert app.main(["chart"]) == 2
    assert "Not available yet" not in capsys.readouterr().err


def test_chart_module_is_not_imported_by_other_commands(tmp_path):
    # A fresh process: here, app and maybe cli_chart are loaded already.
    book = tmp_path / "a.csv"
    book.write_text("1,2\n", encoding="utf-8")
    code = (
        "import sys\n"
        "from abax import app\n"
        "for argv in (['--version'], ['view', sys.argv[1]]):\n"
        "    assert app.main(argv) == 0\n"
        "    assert 'abax.cli_chart' not in sys.modules, argv\n"
        "app.main(['chart', sys.argv[1]])\n"
        "assert 'abax.cli_chart' in sys.modules\n")
    done = subprocess.run([sys.executable, "-B", "-c", code, str(book)],
                          cwd=Path(app.__file__).parents[1], capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr


def test_other_commands_still_reject_unknown_arguments(capsys):
    with pytest.raises(SystemExit) as exc:
        app.main(["doctor", "--nope"])
    assert exc.value.code == 2
    assert "unrecognized arguments: --nope" in capsys.readouterr().err
