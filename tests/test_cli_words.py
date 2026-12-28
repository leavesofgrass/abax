"""The command line in words: summaries first, JSON, plain errors, warnings.

Its reader may hear one line at a time or read it on a 40-cell Braille
display, so meaning is always in the words. Color only repeats it.
"""

from __future__ import annotations

import io
import json
import re

import pytest

from abax import _runtime as rt
from abax import app, diagnostics, doctor
from abax.core import abaxdiff
from abax.core.pm.projects import Project
from abax.core.workbook import Workbook
from abax.engine import document as docmod
from abax.engine.document import Document

ESC = "\x1b["
# Arrows, box drawing, dingbats (check marks), and ASCII arrows and marks.
SYMBOLS = re.compile("[\u2190-\u21ff\u2500-\u259f\u2700-\u27bf\u2026]|->|\\[OK|\\[--|---")


def _save(path, *sheets):
    """Save a workbook; each sheet is ``(name, {(row, col): raw})``."""
    wb = Workbook()
    wb.sheet.name = sheets[0][0]
    for name, _cells in sheets[1:]:
        wb.add_sheet(name)
    for sheet, (_name, cells) in zip(wb.sheets, sheets, strict=True):
        for (r, c), raw in cells.items():
            sheet.set_cell(r, c, raw)
    path.write_text(json.dumps(wb.to_envelope()), encoding="utf-8")
    return str(path)


@pytest.fixture(autouse=True)
def _no_color_settings(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)


@pytest.fixture
def books(tmp_path):
    old = _save(tmp_path / "old.abax", ("Data", {(0, 0): "3", (1, 2): "7", (2, 0): "x"}))
    new = _save(tmp_path / "new.abax", ("Data", {(0, 0): "4", (4, 1): "42", (2, 0): "x"}),
                ("Extra", {(0, 0): "hi"}))
    return old, new


@pytest.fixture
def dirs(monkeypatch, tmp_path):
    out = {}
    for attr in ("CONFIG_DIR", "DATA_DIR", "CACHE_DIR", "LOG_DIR", "EXCHANGE_DIR"):
        out[attr] = tmp_path / attr.lower()
        out[attr].mkdir()
        monkeypatch.setattr(rt, attr, out[attr], raising=False)
    return out


# --- diff -------------------------------------------------------------------


def test_diff_says_each_change_in_words_with_the_summary_first(books, capsys):
    assert app.main(["diff", *books]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "Cells: 2 added, 1 removed, 1 changed",
        "",
        "Sheet: Data",
        "added B5: 42",
        "removed C2: 7",
        "changed A1: 3 to 4",
        "",
        "Sheet: Extra (added sheet)",
        "added A1: hi",
    ]


def test_diff_keeps_one_line_per_cell(tmp_path, capsys):
    # A line break or an escape code inside a cell must not fake another line.
    old = _save(tmp_path / "a.abax", ("S", {(0, 0): "one"}))
    new = _save(tmp_path / "b.abax", ("S", {(0, 0): "x\nremoved B1: y" + ESC + "31m"}))
    app.main(["diff", old, new])
    lines = capsys.readouterr().out.splitlines()
    assert lines[3:] == [r"changed A1: one to x\nremoved B1: y\x1b[31m"]


def test_diff_names_an_empty_value():
    diff = abaxdiff.WorkbookDiff([abaxdiff.SheetDiff("S", changed={"A1": ("", "4")})])
    assert "changed A1: (empty) to 4" in abaxdiff.render_text(diff)


def test_diff_color_follows_the_shared_rule(books, capsys, monkeypatch):
    app.main(["diff", *books])  # captured output is not a terminal
    plain = capsys.readouterr().out
    assert ESC not in plain

    monkeypatch.setenv("FORCE_COLOR", "1")
    app.main(["diff", *books])
    colored = capsys.readouterr().out
    assert ESC in colored
    # Color only repeats the words: without the codes the text is the same.
    assert re.sub("\x1b\\[[0-9]*m", "", colored) == plain

    monkeypatch.setenv("NO_COLOR", "1")
    app.main(["diff", *books])
    assert capsys.readouterr().out == plain


def test_core_diff_never_reads_the_environment(monkeypatch):
    monkeypatch.setenv("FORCE_COLOR", "1")
    diff = abaxdiff.WorkbookDiff([abaxdiff.SheetDiff("S", added={"A1": "1"})])
    assert ESC not in abaxdiff.render_text(diff)


def test_diff_json_carries_the_same_facts_as_the_text(books, capsys):
    app.main(["diff", *books])
    text = capsys.readouterr().out
    assert app.main(["diff", *books, "--json"]) == 1
    data = json.loads(capsys.readouterr().out)

    lines = [f"Cells: {data['added']} added, {data['removed']} removed, "
             f"{data['changed']} changed"]
    for sheet in data["sheets"]:
        tag = {"new": " (added sheet)", "old": " (removed sheet)", None: ""}
        lines += ["", f"Sheet: {sheet['name']}{tag[sheet['only_in']]}"]
        lines += [f"added {ref}: {raw}" for ref, raw in sheet["added"].items()]
        lines += [f"removed {ref}: {raw}" for ref, raw in sheet["removed"].items()]
        lines += [f"changed {ref}: {c['old']} to {c['new']}"
                  for ref, c in sheet["changed"].items()]
    assert "\n".join(lines) + "\n" == text
    assert data["identical"] is False


def test_diff_json_of_identical_files_is_still_json(books, capsys):
    assert app.main(["--json", "diff", books[0], books[0]]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data == {"identical": True, "added": 0, "removed": 0, "changed": 0, "sheets": []}


# --- doctor -----------------------------------------------------------------


def _doctor(capsys, *argv):
    code = app.main(["doctor", *argv])
    return code, capsys.readouterr().out


def test_doctor_healthy_summary_comes_first(dirs, capsys):
    code, out = _doctor(capsys)
    assert code == 0
    assert out.splitlines()[0] == "Summary: ok. No problems found."


def test_doctor_summary_names_the_problem(dirs, capsys, monkeypatch, tmp_path):
    monkeypatch.setattr(rt, "CACHE_DIR", tmp_path / "gone")
    code, out = _doctor(capsys)
    assert code == 1
    assert out.splitlines()[0] == "Summary: 1 problem: cache folder."
    assert "missing: cache folder" in out


def test_doctor_uses_the_words_ok_and_missing(dirs, capsys, monkeypatch):
    monkeypatch.setattr(diagnostics, "OPTIONAL_DEPENDENCIES", {
        "herepkg": {"available": True, "fallback": "unused"},
        "gonepkg": {"available": False, "fallback": "slow path"},
    })
    lines = [ln.strip() for ln in _doctor(capsys)[1].splitlines()]
    assert "ok: herepkg" in lines
    assert "missing: gonepkg, fallback: slow path" in lines


def test_doctor_strict_isolation_without_confinement_is_a_problem(dirs, capsys, monkeypatch):
    from abax import sandbox

    monkeypatch.setattr(doctor, "_read_isolation_level", lambda: "strict")
    monkeypatch.setattr(sandbox, "select_confinement", sandbox._NullConfinement)
    code, out = _doctor(capsys)
    assert code == 1
    assert out.splitlines()[0] == "Summary: 1 problem: strict isolation."


def test_doctor_warning_does_not_read_as_all_clear(dirs, capsys, monkeypatch):
    from abax import sandbox

    def boom():
        raise RuntimeError("broken")

    monkeypatch.setattr(sandbox, "select_confinement", boom)
    code, out = _doctor(capsys)
    assert code == 0
    assert out.splitlines()[0] == "Summary: 1 warning: confinement."


@pytest.mark.parametrize("broken", [False, True])
def test_doctor_json_carries_the_same_facts_as_the_text(
        dirs, capsys, monkeypatch, tmp_path, broken):
    if broken:
        monkeypatch.setattr(rt, "LOG_DIR", tmp_path / "gone")
    code, text = _doctor(capsys)
    json_code, raw = _doctor(capsys, "--json")
    data = json.loads(raw)

    assert json_code == code == int(broken)
    assert data["ok"] is not broken
    assert data["problems"] == (["log folder"] if broken else [])
    assert data["summary"] == text.splitlines()[0]
    items = [(i["status"], i["name"], i["detail"])
             for s in data["sections"] for i in s["items"]]
    want = []
    for status, name, detail in items:
        assert status in {"ok", "missing", "problem", "warning", "info"}
        want.append(f"  {name}: {detail}" if status == "info"
                    else f"  {status}: {name}" + (f", {detail}" if detail else ""))
    assert [ln for ln in text.splitlines() if ln.startswith("  ")] == want


# --- view -------------------------------------------------------------------


def test_view_json_carries_the_same_cells_as_the_table(tmp_path, capsys):
    book = _save(tmp_path / "b.abax", ("Data", {(0, 0): "Item", (0, 1): "Price",
                                                (1, 0): "Tea", (1, 1): "=1+2"}))
    assert app.main(["view", book]) == 0
    header, *rows = capsys.readouterr().out.splitlines()
    assert app.main(["view", book, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)

    assert data == {"sheet": "Data", "columns": ["A", "B"],
                    "rows": [["Item", "Price"], ["Tea", "3"]]}
    assert [c.strip() for c in header.split("|")][1:] == data["columns"]
    assert [[c.strip() for c in r.split("|")][1:] for r in rows] == data["rows"]


def test_view_json_of_an_empty_sheet(tmp_path, capsys):
    book = _save(tmp_path / "b.abax", ("Data", {}))
    app.main(["view", book, "--json"])
    assert json.loads(capsys.readouterr().out) == {"sheet": "Data", "columns": [], "rows": []}


# --- the --json flag --------------------------------------------------------


@pytest.mark.parametrize("cmd", ["view", "doctor", "diff"])
def test_json_works_before_and_after_the_command(cmd, books, dirs, capsys):
    files = {"view": books[:1], "doctor": (), "diff": books}[cmd]
    app.main(["--json", cmd, *files])
    before = capsys.readouterr().out
    app.main([cmd, *files, "--json"])
    after = capsys.readouterr().out
    json.loads(before)
    assert before == after


@pytest.mark.parametrize("argv", [["view", "f"], ["doctor"], ["diff", "a", "b"]])
def test_a_subcommand_does_not_reset_the_top_json_flag(argv):
    parser = app._build_parser()
    assert parser.parse_args(["--json", *argv]).json is True
    assert parser.parse_args([*argv, "--json"]).json is True
    assert parser.parse_args(argv).json is False


# --- failures to open -------------------------------------------------------

OPENERS = [
    ["view", "FILE"], ["get", "FILE", "A1"], ["convert", "FILE", "out.csv"],
    ["diff", "FILE", "FILE"], ["profile", "FILE"], ["tasks", "FILE"],
    ["schedule", "FILE"], ["report", "FILE"], ["pipe", "A1", "FILE"],
    ["macro", "run", "m", "FILE"], ["sql", "FILE", "select 1 from t"],
    ["notebook", "run", "FILE"],
]


def _fails(argv, path, capsys):
    code = app.main([str(path) if a == "FILE" else a for a in argv])
    out = capsys.readouterr()
    assert code not in (0, None)
    assert out.out == ""
    assert "Traceback" not in out.err
    lines = out.err.splitlines()
    assert len(lines) == 1, lines
    assert lines[0].startswith("Error: ")
    return lines[0]


@pytest.mark.parametrize("argv", OPENERS, ids=lambda a: a[0])
def test_a_missing_file_is_one_plain_line(argv, tmp_path, capsys):
    path = tmp_path / "gone.abax"
    assert _fails(argv, path, capsys) == f"Error: file not found: {path}"
    assert not path.exists()  # sqlite would create it


@pytest.mark.parametrize("argv", OPENERS, ids=lambda a: a[0])
def test_a_file_in_the_wrong_format_is_one_plain_line(argv, tmp_path, capsys):
    path = tmp_path / "bad.abax"
    path.write_bytes(b"\xff\xfe\x00 not a workbook \x80\n\n")
    assert str(path) in _fails(argv, path, capsys)


@pytest.mark.parametrize("argv", OPENERS, ids=lambda a: a[0])
def test_a_folder_is_one_plain_line(argv, tmp_path, capsys):
    path = tmp_path / "folder.abax"
    path.mkdir()
    assert _fails(argv, path, capsys) == f"Error: this is a folder: {path}"


def test_an_unreadable_file_is_one_plain_line(tmp_path, capsys, monkeypatch):
    def refuse(path, **_kw):
        raise PermissionError(13, "Permission denied", str(path))

    path = tmp_path / "locked.abax"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(docmod.exchange_io, "load_json", refuse)
    assert _fails(["view", "FILE"], path, capsys) == f"Error: no permission to read: {path}"


def test_an_unknown_file_type_is_one_plain_line(tmp_path, capsys):
    path = tmp_path / "a.nope"
    path.write_text("x", encoding="utf-8")
    assert "unsupported file type" in _fails(["view", "FILE"], path, capsys)


# --- convert ----------------------------------------------------------------


@pytest.fixture
def noisy_excel(monkeypatch):
    def load(path):
        wb = Workbook()
        wb.io_warnings = ["2 pictures were not loaded"]
        return wb

    def save(wb, path):
        wb.io_warnings.append("1 comment\nwas not saved")

    monkeypatch.setattr(docmod.excel_io, "load_xlsx", load)
    monkeypatch.setattr(docmod.excel_io, "save_xlsx", save)


@pytest.fixture
def xlsx(tmp_path):
    path = tmp_path / "a.xlsx"
    path.write_bytes(b"")  # the loader is a stand-in; only the name matters
    return str(path)


def test_convert_prints_warnings_from_the_open_and_the_save(noisy_excel, xlsx, tmp_path, capsys):
    assert app.main(["convert", xlsx, str(tmp_path / "b.xlsx")]) == 0
    out = capsys.readouterr()
    assert out.err.splitlines() == ["Warning: 2 pictures were not loaded",
                                    "Warning: 1 comment was not saved"]
    assert "Warning" not in out.out


def test_convert_prints_open_warnings_even_when_the_save_fails(
        noisy_excel, xlsx, tmp_path, capsys):
    assert app.main(["convert", xlsx, str(tmp_path / "b.nope")]) == 3
    first, second = capsys.readouterr().err.splitlines()
    assert first == "Warning: 2 pictures were not loaded"
    assert second.startswith("Error: cannot save ")


# --- no symbols -------------------------------------------------------------


def test_no_command_prints_arrows_marks_or_rules(books, dirs, tmp_path, capsys):
    wb = Workbook()
    rows = [["ID", "Title", "Depends", "Effort", "Start", "Due"],
            ["T1", "Design", "", "8", "2026-07-01", "2026-07-02"],
            ["T2", "Build", "T1", "8", "", ""]]
    for r, row in enumerate(rows):
        for c, raw in enumerate(row):
            wb.sheet.set_cell(r, c, raw)
    wb.sheet.set_cell(9, 0, "=SUM(" + "+".join(["1"] * 60) + ")")  # long enough to be cut
    wb.projects.add(Project(name="Alpha", sheet="Sheet1", header_row=0,
                            first_data_row=1, last_data_row=2, first_col=0, last_col=5))
    book = str(tmp_path / "pm.json")
    Document(wb).save(book)

    for argv in (["view", book], ["profile", book], ["schedule", book], ["tasks", book],
                 ["convert", book, str(tmp_path / "pm.csv")], ["diff", *books],
                 ["doctor"], ["--deps"]):
        app.main(argv)
        out = capsys.readouterr().out
        assert out.strip(), argv
        assert not SYMBOLS.search(out), (argv, SYMBOLS.search(out))


def test_help_is_free_of_symbols():
    parser = app._build_parser()
    assert not SYMBOLS.search(parser.format_help().replace("--", ""))
    for sub in parser._subparsers._group_actions[0].choices.values():
        assert not re.search("[\u2190-\u27bf\u2014\u2026]", sub.format_help())


def test_doctor_still_accepts_a_stream(dirs):
    buf = io.StringIO()
    assert doctor.run_doctor(buf) == 0
    assert buf.getvalue().startswith("Summary: ok")
