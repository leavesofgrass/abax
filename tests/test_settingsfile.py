"""The settings file itself: reading, writing, and changing one line of TOML.

Nothing here knows abax's settings. ``settings_cases/`` holds files with the
values they must give, so another program can run the same folder.
"""

from __future__ import annotations

import ast
import json
import math
import os
import sys
import tomllib
from pathlib import Path

import pytest

from abax import settingsfile
from abax.settingsfile import REMOVE, CheckFailed, EditRefused, dumps, edit, read

CASES = Path(__file__).parent / "settings_cases"

ODD = {
    "windows_path": "C:\\Users\\new\\table.abax",
    "quotes": "she said \"hi\" and 'bye'",
    "line_break": "one\ntwo\r\nthree",
    "controls": "tab\t bell\x07 backspace\b feed\f delete\x7f null\x00",
    "accent": "r\u00e9sum\u00e9",
    "emoji": "\U0001f426\u200d\u2b1b",
    "separators": "a\u2028b\u0085c",
    "hash": "not # a comment",
    "empty": "",
}


@pytest.fixture()
def no_wait(monkeypatch):
    waits = []
    monkeypatch.setattr(settingsfile.time, "sleep", waits.append)
    return waits


# --- the shared cases --------------------------------------------------------


@pytest.mark.parametrize("path", sorted(CASES.glob("*.toml")), ids=lambda p: p.stem)
def test_shared_case(path):
    expected = json.loads(
        path.with_name(path.stem + ".expect.json").read_text(encoding="utf-8"))
    found = read(path)
    assert found.status == expected["status"]
    assert found.line == expected.get("line")
    assert found.values == expected.get("values", {})


def test_the_cases_folder_is_complete():
    names = {path.stem for path in CASES.glob("*.toml")}
    assert names >= {"good", "empty", "comments-only", "byte-order-mark", "damaged-line-3",
                     "not-utf8", "wrong-kind", "unknown-section", "newer-version",
                     "odd-characters", "inline-tables"}
    assert names == {path.name.removesuffix(".expect.json")
                     for path in CASES.glob("*.expect.json")}


def test_the_odd_case_holds_odd_characters():
    values = read(CASES / "odd-characters.toml").values["text"]
    assert values["path"] == "C:\\new\\table.txt"
    assert values["break"] == "one\ntwo"
    assert values["quotes"] == 'say "hi"'


# --- reading -----------------------------------------------------------------


def test_a_missing_file(tmp_path):
    found = read(tmp_path / "none.toml")
    assert (found.status, found.values, found.line) == ("missing", {}, None)


def test_a_file_that_cannot_be_opened(tmp_path, monkeypatch):
    path = tmp_path / "a.toml"
    path.write_text("a = 1\n", encoding="utf-8")

    def refuse(*_a, **_k):
        raise PermissionError("in use")

    monkeypatch.setattr(settingsfile, "open", refuse, raising=False)
    assert read(path).status == "unreadable"


def test_a_busy_file_is_read_a_moment_later(tmp_path, monkeypatch, no_wait):
    """Windows refuses a read while another program puts the new file in place."""
    path, calls = tmp_path / "a.toml", []
    path.write_bytes(b"a = 1\n")

    def busy(times):
        calls.clear()
        no_wait.clear()

        def refuse(*args, **kwargs):
            calls.append(args)
            if len(calls) <= times:
                raise PermissionError("in use")
            return open(*args, **kwargs)

        monkeypatch.setattr(settingsfile, "open", refuse, raising=False)
        return read(path).status, len(calls), list(no_wait)

    assert busy(2) == ("ok", 3, [0.1, 0.1])
    assert busy(99) == ("unreadable", 5, [0.1] * 4)


def test_text_that_is_not_utf8_is_damage(tmp_path):
    path = tmp_path / "a.toml"
    path.write_bytes("[s]\nk = 'caf\u00e9'\n".encode("latin-1"))
    found = read(path)
    assert (found.status, found.line, found.values) == ("damaged", None, {})
    assert found.reason == settingsfile.NOT_UTF8 == "not UTF-8 text"


#: Whole numbers Python will not print, so nothing could show or write them back.
ENDLESS = {"5000-digits": "1" * 5000, "long-hex": "0x" + "f" * 6000}


@pytest.mark.parametrize("number", ENDLESS.values(), ids=ENDLESS)
def test_a_number_without_end_is_damage(tmp_path, number):
    path = tmp_path / "a.toml"
    path.write_text(f"a = {number}\n", encoding="utf-8")
    found = read(path)
    assert (found.status, found.line, found.values) == ("damaged", None, {})
    with pytest.raises(EditRefused):
        edit(f"a = {number}\nb = 1\n", {((), "b"): 2})


@pytest.mark.parametrize("text", [
    "a = " + "[" * 5000 + "]" * 5000 + "\n", "a = 2024-13-45\n", "\x00" * 400],
    ids=["deep", "bad-date", "nul"])
def test_read_never_raises(tmp_path, text):
    path = tmp_path / "a.toml"
    path.write_bytes(text.encode())
    assert read(path).status == "damaged"


def test_a_folder_is_unreadable(tmp_path):
    assert read(tmp_path).status == "unreadable"


def test_damage_without_a_line_number_reports_none(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text('a = "never closed', encoding="utf-8")
    found = read(path)
    assert found.status == "damaged" and found.reason
    assert found.line is None


def test_tomllib_still_puts_the_line_in_its_message():
    with pytest.raises(tomllib.TOMLDecodeError, match=r"\(at line 2, column \d+\)"):
        tomllib.loads("a = 1\nb = = 2\n")


# --- writing -----------------------------------------------------------------


def _back(values):
    return tomllib.loads(dumps(values))


def test_odd_text_comes_back():
    assert _back({"text": ODD, **ODD}) == {"text": ODD, **ODD}


def test_every_kind_comes_back_as_its_own_kind():
    values = {"whole": 3, "minus": -1, "decimal": 1.0, "small": 1e-9, "large": 1e22,
              "yes": True, "no": False, "list": ["a", 1, 2.5, True], "none": [],
              "rows": [{"label": "L", "n": 1}, {"odd key": "v"}, {}],
              "a": {"x": 1, "b": {"y": 2, "c": {"z": 3}}}, "hollow": {}}
    back = _back(values)
    assert back == values
    assert repr(back) == repr({key: back[key] for key in back})
    assert isinstance(back["decimal"], float) and back["yes"] is True
    assert math.isinf(_back({"x": math.inf})["x"])


def test_the_layout():
    text = dumps({"b": {"k": 1}, "top": 2, "gui": {"window": {"x": 3}}, "odd key": 4})
    assert text == 'top = 2\n"odd key" = 4\n\n[b]\nk = 1\n\n[gui.window]\nx = 3\n'
    assert dumps({"s": {"odd.key": 1}, "odd.s": {"k": 1}}).count('"') == 4


def test_none_is_left_out_but_not_in_a_list():
    assert _back({"a": None, "b": 1, "c": {"d": None}}) == {"b": 1, "c": {}}
    with pytest.raises(ValueError):
        dumps({"a": ["x", None]})
    with pytest.raises(ValueError):
        dumps({"a": object()})


# --- changing one setting ----------------------------------------------------

SAMPLE = """\
# My notes
schema = 1   # first

[display]  # looks
zoom = 1.5  # bigger
# keep me
font_size = 12

[extra]
thing = "x"
"""


def test_one_change_leaves_every_other_byte():
    assert edit(SAMPLE, {(("display",), "zoom"): 2.0}) == SAMPLE.replace("1.5", "2.0")


def test_removing_takes_only_that_line():
    assert edit(SAMPLE, {(("display",), "zoom"): REMOVE}) == SAMPLE.replace(
        "zoom = 1.5  # bigger\n", "")
    assert edit(SAMPLE, {(("display",), "absent"): REMOVE}) == SAMPLE


def test_a_new_key_goes_at_the_end_of_its_section():
    assert edit(SAMPLE, {(("display",), "theme"): "dark"}) == SAMPLE.replace(
        "font_size = 12\n", 'font_size = 12\ntheme = "dark"\n')
    assert edit(SAMPLE, {((), "other"): 2}) == SAMPLE.replace(
        "schema = 1   # first\n", "schema = 1   # first\nother = 2\n")


def test_a_new_section_goes_at_the_end_of_the_file():
    changes = {(("gui", "window"), "x"): 5, (("gui", "window"), "y"): 6}
    assert edit(SAMPLE, changes) == SAMPLE + "\n[gui.window]\nx = 5\ny = 6\n"
    assert edit("a = 1", {(("s",), "k"): 1}) == "a = 1\n\n[s]\nk = 1\n"
    assert edit("", {(("s",), "k"): 1}) == "[s]\nk = 1\n"


def test_a_top_level_key_goes_above_the_first_section():
    for text in ("[s]\nk = 1\n", "# note\n\n[s]\nk = 1\n", "# about s\n[s]\nk = 1\n"):
        assert tomllib.loads(edit(text, {((), "v"): 3})) == {"v": 3, "s": {"k": 1}}


def test_a_byte_order_mark_and_crlf_are_kept():
    text = "\ufeff" + SAMPLE.replace("\n", "\r\n")
    changed = edit(text, {(("display",), "zoom"): 2.0, (("new",), "k"): "v"})
    assert changed == text.replace("1.5", "2.0") + '\r\n[new]\r\nk = "v"\r\n'
    assert edit("\ufeff[s]\nk = 1\n", {((), "v"): 1}).startswith("\ufeffv = 1\n")


def test_text_that_looks_like_toml_is_not_taken_for_it():
    text = ('note = """\n[display]\nzoom = 9\n\\""" still ""\"\"\n'
            "raw = '''\nzoom = 8 ''''\n"
            'list = [ # zoom = 7\n  "]", "#", # [display]\n]\n'
            "[display]\nzoom = 1 # = [\n'zoom2' = 'a # b' # c\n")
    changed = edit(text, {(("display",), "zoom"): 2, (("display",), "zoom2"): "z"})
    assert changed == text.replace("zoom = 1 #", "zoom = 2 #").replace("'a # b'", '"z"')


def test_a_quoted_key_is_the_same_key():
    assert edit('["s"]\n"k" = 1\n', {(("s",), "k"): 2}) == '["s"]\n"k" = 2\n'


@pytest.mark.parametrize("text, place", [
    ("[s]\nk = [\n  1,\n]\n", (("s",), "k")),
    ('[s]\nk = """a\nb"""\n', (("s",), "k")),
    ("s.k = 1\n", (("s",), "k")),
    ("s.other = 1\n", (("s",), "k")),
    ("[a]\nb.k = 1\n", (("a", "b"), "k")),
    ("s = {k = 1}\n", (("s",), "k")),
    ("s = {other = 1}\n", (("s",), "k")),
    ("s = 4\n", (("s",), "k")),
    ("[[s]]\nk = 1\n", (("s",), "k")),
    ("[[s]]\nj = 1\n[s.t]\nk = 1\n", (("s", "t"), "k")),
    ("[s.k]\nx = 1\n", (("s",), "k")),
], ids=["list-lines", "text-lines", "dotted", "dotted-section", "dotted-in-section",
        "inline", "inline-section", "not-a-section", "array", "under-array", "section"])
@pytest.mark.parametrize("value", [2, REMOVE])
def test_a_form_it_does_not_handle_is_refused(text, place, value):
    present = place[1] in text
    if value is REMOVE and not present:
        assert edit(text, {place: value}) == text
        return
    with pytest.raises(EditRefused) as refusal:
        edit(text, {place: value})
    sentence = str(refusal.value)
    assert sentence[-1] == "." and "\n" not in sentence and place[0][0] in sentence


def test_a_damaged_text_is_refused():
    with pytest.raises(EditRefused):
        edit("a = = 1\n", {((), "a"): 2})


def test_a_change_of_anything_else_is_refused(monkeypatch):
    """The check after the edit, proved by breaking the edit."""
    monkeypatch.setattr(settingsfile, "_change_one", lambda text, *_a: text + "b = 2\n")
    with pytest.raises(EditRefused):
        edit("a = 1\n", {((), "a"): 2})
    monkeypatch.setattr(settingsfile, "_change_one", lambda text, *_a: "a = 2.0\n")
    with pytest.raises(EditRefused):
        edit("a = 1\n", {((), "a"): 2})


# --- replacing the file ------------------------------------------------------


def _replace_failing(monkeypatch, times):
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(target)
        if len(calls) <= times:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(settingsfile.os, "replace", replace)
    return calls


def test_write_keeps_line_endings_as_given(tmp_path):
    path = tmp_path / "a.toml"
    settingsfile.write_atomic(path, "\ufeffa = 1\r\nb = 2\n")
    assert path.read_bytes() == b"\xef\xbb\xbfa = 1\r\nb = 2\n"
    assert [p.name for p in tmp_path.iterdir()] == ["a.toml"]


def test_a_busy_file_is_tried_again(tmp_path, monkeypatch, no_wait):
    path = tmp_path / "a.toml"
    path.write_bytes(b"old")
    calls = _replace_failing(monkeypatch, 2)
    settingsfile.write_atomic(path, "new = 1\n")
    assert path.read_bytes() == b"new = 1\n"
    assert len(calls) == 3 and no_wait == [0.1, 0.1]


def test_a_file_that_stays_busy_keeps_its_bytes(tmp_path, monkeypatch, no_wait):
    path = tmp_path / "a.toml"
    path.write_bytes(b"old")
    calls = _replace_failing(monkeypatch, 99)
    with pytest.raises(OSError):
        settingsfile.write_atomic(path, "new = 1\n")
    assert len(calls) == 5
    assert path.read_bytes() == b"old"
    assert [p.name for p in tmp_path.iterdir()] == ["a.toml"]


def test_a_failed_check_writes_nothing(tmp_path):
    path, seen = tmp_path / "a.toml", []
    with pytest.raises(CheckFailed):
        settingsfile.write_atomic(path, "a = 1\n", check=lambda p: seen.append(p.read_bytes()))
    assert seen == [b"a = 1\n"] and list(tmp_path.iterdir()) == []


def test_the_temporary_file_is_this_programs_own(tmp_path):
    path, seen = tmp_path / "a.toml", []
    settingsfile.write_atomic(path, "a = 1\n", check=lambda p: seen.append(p.name) or True)
    assert seen == [f"a.toml.{os.getpid()}.tmp"]
    assert [p.name for p in tmp_path.iterdir()] == ["a.toml"]


def test_two_programs_writing_at_once_leave_a_whole_file(tmp_path, monkeypatch):
    """The other program writes, from start to end, while this one's file is open."""
    path, others = tmp_path / "a.toml", []
    one, two = "a = 1\n", "b = '" + "x" * 50 + "'\n"

    def slow_open(name, mode="r", **kwargs):
        file = open(name, mode, **kwargs)
        if "w" in mode and not others:
            others.append(name)
            with monkeypatch.context() as patch:
                patch.setattr(settingsfile.os, "getpid", lambda: 999_999_999)
                settingsfile.write_atomic(path, two)
            others.append(path.read_bytes().decode())
        return file

    monkeypatch.setattr(settingsfile, "open", slow_open, raising=False)
    settingsfile.write_atomic(path, one)
    assert others[1] == two and path.read_bytes().decode() == one
    assert [p.name for p in tmp_path.iterdir()] == ["a.toml"]


def test_the_new_file_is_on_the_disk_before_it_takes_the_name(tmp_path, monkeypatch):
    """Without the sync a power cut can leave the name on an empty file."""
    done, sync, replace = [], os.fsync, os.replace
    monkeypatch.setattr(settingsfile.os, "fsync", lambda fd: (done.append("sync"), sync(fd)))
    monkeypatch.setattr(settingsfile.os, "replace",
                        lambda *names: (done.append("replace"), replace(*names)))
    settingsfile.write_atomic(tmp_path / "a.toml", "a = 1\n")
    assert done == ["sync", "replace"]


def test_text_that_is_not_utf8_writes_nothing(tmp_path):
    with pytest.raises(ValueError):
        settingsfile.write_atomic(tmp_path / "a.toml", "a = '\ud800'\n")
    assert list(tmp_path.iterdir()) == []


def test_a_link_stays_a_link(tmp_path):
    real, link = tmp_path / "real.toml", tmp_path / "link.toml"
    real.write_bytes(b"old")
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("this account may not make links")
    settingsfile.write_atomic(link, "a = 1\n")
    assert link.is_symlink() and real.read_bytes() == b"a = 1\n"


# --- copies of a damaged file ------------------------------------------------


def test_copies_are_numbered_and_never_doubled(tmp_path):
    path = tmp_path / "a.toml"
    for data, name in ((b"\xff1", "a.toml.bad"), (b"\xff1", "a.toml.bad"),
                       (b"2", "a.toml.bad2"), (b"3", "a.toml.bad3"),
                       (b"\xff1", "a.toml.bad")):
        path.write_bytes(data)
        copy, reason = settingsfile.keep_copy(path)
        assert (copy.name, reason) == (name, "")
        assert copy.read_bytes() == path.read_bytes() == data
    assert [p.name for p in settingsfile.copies(path)] == [
        "a.toml.bad", "a.toml.bad2", "a.toml.bad3"]


def test_a_copy_that_fails_says_why(tmp_path):
    copy, reason = settingsfile.keep_copy(tmp_path / "none.toml")
    assert copy is None and reason


# --- it can be copied into another program -----------------------------------


@pytest.mark.parametrize("name, extra", [("settingsfile.py", set()), ("settings.py", {"abax"})])
def test_only_the_standard_library_is_imported(name, extra):
    tree = ast.parse((Path(settingsfile.__file__).parent / name).read_text(encoding="utf-8"))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            roots.add("abax" if node.level else node.module.split(".")[0])
    assert roots and roots <= set(sys.stdlib_module_names) | extra
