"""``abax chart``: a workbook's charts as words, a table, CSV and JSON."""

from __future__ import annotations

import csv
import io
import json

import pytest

from abax import app
from abax.core.chartobj import ChartObject, describe_chart
from abax.core.workbook import Workbook


def _save(path, charts, *, second=()):
    wb = Workbook()
    rows = [["Month", "Sales"], ["Jan", "3"], ["Feb", ""], ["Mar", "7.5"]]
    for r, row in enumerate(rows):
        for c, raw in enumerate(row):
            wb.sheet.set_cell(r, c, raw)
    wb.sheet.charts.extend(charts)
    if second:
        wb.add_sheet("Other").charts.extend(second)
    path.write_text(json.dumps(wb.to_envelope()), encoding="utf-8")
    return str(path), wb


def _line(**kw):
    return ChartObject(id="chart1", kind="line", source="A1:B4", title="Trend", **kw)


def _bar(**kw):
    return ChartObject(**{"id": "chart2", "kind": "bar", "source": "A1:B4",
                          "title": "By month", **kw})


@pytest.fixture
def one(tmp_path):
    return _save(tmp_path / "one.abax", [_line()])


@pytest.fixture
def two(tmp_path):
    return _save(tmp_path / "two.abax", [_line()],
                 second=[_bar(source="Sheet1!A1:B4")])[0]


def _run(capsys, *argv):
    code = app.main(list(argv))
    out = capsys.readouterr()
    assert "Traceback" not in out.err
    return code, out.out, out.err


def _refused(capsys, *argv):
    code, out, err = _run(capsys, *argv)
    assert code == 2 and out == ""
    lines = err.splitlines()
    assert len(lines) == 1 and lines[0].startswith("Error: "), err
    return lines[0]


# --- the four forms ---------------------------------------------------------

def test_describe_puts_the_summary_first(one, capsys):
    path, wb = one
    code, out, err = _run(capsys, "chart", path)
    d = describe_chart(wb, "Sheet1", wb.sheet.charts[0])
    assert (code, err) == (0, "")
    assert out == f"{d.summary}\n{d.long}\n"
    assert "1 value is missing." in out


def test_table_has_real_headers(one, capsys):
    code, out, _err = _run(capsys, "chart", one[0], "--table")
    assert code == 0
    assert out.splitlines() == ["Month | Sales", "Jan   | 3", "Feb   | blank", "Mar   | 7.5"]


def test_all_four_forms_come_from_the_same_data(one, capsys):
    path, _wb = one
    text = _run(capsys, "chart", path)[1]
    table = _run(capsys, "chart", path, "--table")[1]
    rows = list(csv.reader(io.StringIO(_run(capsys, "chart", path, "--csv")[1])))
    [entry] = json.loads(_run(capsys, "chart", path, "--json")[1])["charts"]

    assert text == f"{entry['summary']}\n{entry['description']}\n"
    assert rows == [["Month", "Sales"], ["Jan", "3"], ["Feb", ""], ["Mar", "7.5"]]
    assert rows[0] == entry["table"]["headers"]
    assert entry["table"]["rows"] == [["Jan", 3.0], ["Feb", None], ["Mar", 7.5]]
    cells = [[c.strip() for c in ln.split("|")] for ln in table.splitlines()]
    assert [[c.replace("blank", "") for c in r] for r in cells] == rows
    assert {k: entry[k] for k in ("number", "id", "title", "sheet", "kind", "source")} == {
        "number": 1, "id": "chart1", "title": "Trend", "sheet": "Sheet1", "kind": "line",
        "source": "A1:B4"}


def test_json_works_before_and_after_the_command(one, capsys):
    before = _run(capsys, "--json", "chart", one[0])
    after = _run(capsys, "chart", "--json", one[0])
    json.loads(before[1])
    assert before == after


# --- several charts ---------------------------------------------------------

def test_several_charts_are_listed(two, capsys):
    code, out, _err = _run(capsys, "chart", two)
    assert code == 0
    assert out.splitlines() == [
        "2 charts. Pick one with --chart.",
        "1: Trend, sheet Sheet1",
        "Rising line, low 3, high 7.5, 2 points",
        "2: By month, sheet Other",
        "2 bars, highest Mar 7.5, lowest Jan 3",
    ]


@pytest.mark.parametrize("pick", ["2", "chart2", "BY MONTH"])
def test_a_chart_is_picked_by_number_id_or_title(two, capsys, pick):
    code, out, _err = _run(capsys, "chart", two, "--chart", pick)
    assert code == 0
    assert out.startswith("2 bars, highest Mar 7.5, lowest Jan 3\nBy month.\n")
    data = json.loads(_run(capsys, "chart", two, "--chart", pick, "--json")[1])
    assert [c["number"] for c in data["charts"]] == [2]


def test_json_holds_every_chart(two, capsys):
    data = json.loads(_run(capsys, "chart", two, "--json")[1])
    assert [c["title"] for c in data["charts"]] == ["Trend", "By month"]


@pytest.mark.parametrize("form", ["--table", "--csv"])
def test_one_table_at_a_time(two, capsys, form):
    assert _refused(capsys, "chart", two, form) == \
        "Error: 2 charts here, pick one with --chart"
    assert _run(capsys, "chart", two, form, "--chart", "1")[0] == 0


def test_a_wrong_or_shared_name_is_refused(tmp_path, two, capsys):
    assert _refused(capsys, "chart", two, "--chart", "9") == "Error: no chart 9 here, 2 charts"
    path, _wb = _save(tmp_path / "same.abax", [_line()], second=[_line()])
    assert _refused(capsys, "chart", path, "--chart", "trend") == \
        "Error: 2 charts are called trend, use a number"


# --- nothing to describe, and mistakes --------------------------------------

def test_a_file_without_charts_says_so(tmp_path, capsys):
    path, _wb = _save(tmp_path / "none.abax", [])
    assert _run(capsys, "chart", path) == (1, "No charts in this file.\n", "")
    code, out, _err = _run(capsys, "chart", path, "--json")
    assert (code, json.loads(out)) == (1, {"charts": []})
    # Words must not land in a file meant to hold CSV.
    assert _run(capsys, "chart", path, "--csv") == (1, "", "No charts in this file.\n")


def test_a_file_that_will_not_open_is_one_plain_line(tmp_path, capsys):
    gone = tmp_path / "gone.abax"
    assert _refused(capsys, "chart", str(gone)) == f"Error: file not found: {gone}"
    bad = tmp_path / "bad.abax"
    bad.write_bytes(b"\xff\xfe\x00 not a workbook")
    assert str(bad) in _refused(capsys, "chart", str(bad))
    assert str(tmp_path) in _refused(capsys, "chart", str(tmp_path))


@pytest.mark.parametrize("extra", [["--nope"], ["--csv", "--table"], ["--csv", "--json"],
                                   ["--chart"], ["second.abax"], ["--tab"]])
def test_bad_options_are_refused(one, capsys, extra):
    _refused(capsys, "chart", one[0], *extra)


def test_no_file_is_refused(capsys):
    _refused(capsys, "chart")


def test_top_json_with_csv_is_refused(one, capsys):
    _refused(capsys, "--json", "chart", one[0], "--csv")


def test_a_broken_chart_does_not_hide_the_others(tmp_path, capsys):
    path, _wb = _save(tmp_path / "b.abax", [_line(), _bar(source="Gone!A1:A2")])
    code, out, _err = _run(capsys, "chart", path)
    assert code == 2
    assert out.splitlines()[-1] == "Cannot be read: chart source sheet 'Gone' does not exist"
    assert "Rising line" in out
    assert "sheet 'Gone' does not exist" in _refused(capsys, "chart", path, "--chart", "2")
    code, out, _err = _run(capsys, "chart", path, "--json")
    good, bad = json.loads(out)["charts"]
    assert code == 2 and good["error"] is None and "Gone" in bad["error"]


def test_line_breaks_in_a_cell_do_not_fake_a_row(tmp_path, capsys):
    path, wb = _save(tmp_path / "n.abax", [_line()])
    wb.sheet.set_cell(1, 0, "Jan\nFeb | 9")
    (tmp_path / "n.abax").write_text(json.dumps(wb.to_envelope()), encoding="utf-8")
    assert len(_run(capsys, "chart", path, "--table")[1].splitlines()) == 4


def test_help_exits_cleanly(capsys):
    with pytest.raises(SystemExit) as exc:
        app.main(["chart", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--table" in out and "--chart" in out
