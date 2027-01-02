"""abax's settings in settings.toml: what is written, kept, refused and said."""

from __future__ import annotations

import dataclasses
import os
import re
import tomllib

import pytest

import abax._runtime as rt
from abax import settings as settings_module
from abax import settingsfile
from abax.settings import (
    HEADER,
    SCHEMA_VERSION,
    TABLE,
    Settings,
    load_settings,
    load_settings_report,
    peek_settings,
    save_settings,
    settings_path,
    start_fresh,
)

FRESH = f"{HEADER}\nschema_version = {SCHEMA_VERSION}\n"

#: Every setting, moved off its default to a value it may have.
CHANGED = {
    "theme": "nord", "vim_mode": False, "tui_theme": "hacker", "zoom": 1.25,
    "dyslexic_font": True, "calc_model": "16c", "calc_style": "vector",
    "calc_degrees": True, "last_sheet": 2, "last_cell": "B7", "code_consent": True,
    "code_isolation": "restricted", "faceplate_assets_dir": "C:\\faces\\new",
    "show_toolbar": False, "autosave_enabled": False, "autosave_interval": 5,
    "recent_files": ["C:\\temp\\r\u00e9sum\u00e9.abax", '/home/a "b"/\U0001f426.abax'],
    "window_geometry": {"x": -4, "y": 5, "w": 800, "h": 600},
    "fm_buttons": [{"label": "Zip", "command": "zip {file}", "confirm": True,
                    "capture": False}, {"label": "List", "command": 'dir "%d"'}],
    "auto_install": False, "deps_prompted": True, "calc_iterative": True,
    "calc_max_iterations": 7, "calc_max_change": 1e-9, "high_contrast": True,
    "speak_on_move": True, "tui_screen_reader": True, "plugins_enabled": True,
    "live_data_enabled": True, "external_refs_enabled": True,
    "windowed_store_capacity": -1, "chart_backend": "svg",
    "vim_start_mode": "normal", "announce_level": "errors",
}


@pytest.fixture()
def path(tmp_path):
    return tmp_path / "settings.toml"


def _write(path, text):
    path.write_bytes(text.encode("utf-8"))
    return path


def _values(path):
    return tomllib.loads(path.read_bytes().decode("utf-8"))


# --- the table ---------------------------------------------------------------


def test_every_setting_has_one_place_in_the_file():
    fields = [field.name for field in dataclasses.fields(Settings)]
    assert sorted(TABLE) == sorted(fields)
    places = [(place.section, place.key) for place in TABLE.values()]
    assert len(set(places)) == len(places)
    assert set(CHANGED) == set(fields) - {"schema_version"}


def test_the_names_in_the_file(path):
    save_settings(Settings(**CHANGED), path)
    got = {(section, key) for section, keys in _values(path).items()
           if isinstance(keys, dict) for key in keys}
    assert got == {tuple(name.split(".")) for name in """
        display.theme display.terminal_theme display.zoom display.high_contrast
        display.dyslexic_font display.chart_backend gui.toolbar gui.window
        keyboard.vim_mode keyboard.vim_start_mode accessibility.announce_level
        accessibility.speak_on_move accessibility.terminal_screen_reader
        calculator.model calculator.style calculator.degrees
        calculator.faceplate_assets_dir calculation.iterative
        calculation.max_iterations calculation.max_change code.consent
        code.isolation autosave.enabled autosave.interval_secs features.plugins
        features.live_data features.external_refs features.windowed_store_capacity
        dependencies.auto_install dependencies.prompted session.last_sheet
        session.last_cell session.recent_files file_manager.buttons""".split()}
    assert _values(path)["gui"]["window"] == CHANGED["window_geometry"]


# --- a round trip ------------------------------------------------------------


def test_every_value_comes_back(path):
    assert save_settings(Settings(**CHANGED), path) == []
    loaded, report = load_settings_report(path)
    assert loaded == Settings(**CHANGED)
    assert (report.errors, report.notes, report.blocked) == ([], [], False)


@pytest.mark.parametrize("name", CHANGED)
def test_one_changed_value_is_the_only_one_written(path, name):
    save_settings(Settings(**{name: CHANGED[name]}), path)
    sections = {key: value for key, value in _values(path).items() if key != "schema_version"}
    assert list(sections) == [TABLE[name].section]
    assert list(sections[TABLE[name].section]) == [TABLE[name].key]
    assert load_settings(path) == Settings(**{name: CHANGED[name]})


def test_defaults_are_not_written(path):
    assert save_settings(Settings(), path) == []
    assert path.read_bytes() == FRESH.encode("ascii")
    assert HEADER == ("# abax settings. Only values that differ from the defaults are stored.\n"
                      "# Remove a line to return to the default. Unknown settings are kept.\n")


def test_going_back_to_the_default_removes_the_line(path):
    save_settings(Settings(theme="nord", zoom=2.0), path)
    settings = load_settings(path)
    settings.theme = Settings().theme
    save_settings(settings, path)
    assert _values(path)["display"] == {"zoom": 2.0}


def test_a_whole_number_is_a_decimal_where_one_is_wanted(path):
    settings, report = load_settings_report(_write(path, "[display]\nzoom = 2\n"))
    assert settings.zoom == 2.0 and isinstance(settings.zoom, float) and not report.errors


# --- saving ------------------------------------------------------------------


def test_two_windows_keep_each_others_changes(path):
    save_settings(Settings(theme="nord"), path)
    one, two = load_settings(path), load_settings(path)
    one.zoom = 1.5
    two.vim_mode = False
    assert save_settings(one, path) == save_settings(two, path) == []
    assert load_settings(path) == Settings(theme="nord", zoom=1.5, vim_mode=False)


def test_nothing_changed_writes_nothing(path, monkeypatch):
    save_settings(Settings(theme="nord"), path)
    settings = load_settings(path)
    os.utime(path, (1, 1))
    monkeypatch.setattr(settingsfile, "write_atomic", None)
    assert save_settings(settings, path) == []
    assert path.stat().st_mtime == 1


def test_a_list_changed_in_place_is_seen(path):
    settings = load_settings(path)
    settings.recent_files.append("a.abax")
    settings.window_geometry["x"] = 9
    save_settings(settings, path)
    loaded = load_settings(path)
    assert loaded.recent_files == ["a.abax"] and loaded.window_geometry == {"x": 9}


COMMENTED = """\
# mine
schema_version = 12

[display]
zoom = 1.5   # easier to read
font_size = 12

[extra]   # from another program
thing = "x"
"""


def test_comments_and_unknown_settings_survive(path):
    _write(path, COMMENTED)
    settings = load_settings(path)
    settings.zoom = 2.0
    assert save_settings(settings, path) == []
    assert path.read_bytes().decode() == COMMENTED.replace("1.5", "2.0")


def test_a_settings_object_built_in_code_makes_the_file_agree(path):
    _write(path, COMMENTED)
    save_settings(Settings(theme="nord"), path)
    assert load_settings(path) == Settings(theme="nord")
    text = path.read_text(encoding="utf-8")
    assert "font_size = 12" in text and "# from another program" in text


def test_a_value_changed_saved_and_changed_back(path):
    save_settings(Settings(zoom=1.5), path)
    settings = load_settings(path)
    settings.zoom = 2.0
    save_settings(settings, path)
    settings.zoom = 1.5
    save_settings(settings, path)
    assert load_settings(path).zoom == 1.5


def test_a_file_that_is_gone_is_written_whole(path):
    """Not only what changed since the load: the file has nothing of the rest."""
    save_settings(Settings(theme="nord", recent_files=["a", "b"],
                           window_geometry={"x": 1, "y": 2}), path)
    settings = load_settings(path)
    path.replace(path.with_name("moved-away"))
    settings.zoom = 2.0
    assert save_settings(settings, path) == []
    assert load_settings(path) == settings == Settings(
        theme="nord", recent_files=["a", "b"], window_geometry={"x": 1, "y": 2}, zoom=2.0)


REFUSED = "Settings not saved: settings.toml has a line abax cannot change safely. "


@pytest.mark.parametrize("text, name", [
    ("[session]\nrecent_files = [\n  'a',\n  'b',\n]\n", "session.recent_files"),
    ("[[file_manager.buttons]]\nlabel = 'L'\ncommand = 'c'\n", "file_manager.buttons")],
    ids=["recent-over-lines", "buttons-as-tables"])
@pytest.mark.parametrize("loaded", [True, False])
def test_one_line_that_cannot_change_does_not_stop_the_others(path, text, name, loaded):
    _write(path, text)
    settings = load_settings(path) if loaded else Settings()
    settings.recent_files = ["new"]
    settings.fm_buttons = [{"label": "N", "command": "n"}]
    settings.theme = "nord"
    for _ in range(2):                         # it is tried, and said, again
        (sentence,) = save_settings(settings, path)
        assert sentence.startswith(f"{REFUSED}{name} ")
        assert load_settings(path).theme == "nord"
        assert text in path.read_bytes().decode()
    _write(path, "")                           # once the line is out of the way
    assert save_settings(settings, path) == []
    assert name.split(".")[1] in path.read_text(encoding="utf-8")


def test_a_refused_window_number_is_the_only_one_tried_again(path):
    _write(path, "[gui.window]\nx = \"\"\"\n1\"\"\"\ny = 2\n")
    settings = load_settings(path)
    settings.window_geometry = {"x": 5, "y": 6}
    assert save_settings(settings, path)[0].startswith(f"{REFUSED}gui.window.x ")
    assert load_settings(path).window_geometry == {"y": 6}
    settings.window_geometry = {"x": 5, "y": 2}        # back to what the load found
    assert save_settings(settings, path)[0].startswith(REFUSED)
    assert load_settings(path).window_geometry == {"y": 2}


def test_a_line_that_cannot_be_changed_safely(path):
    text = "[session]\nrecent_files = [\n  'a',\n]\n"
    settings = load_settings(_write(path, text))
    settings.recent_files.append("b")
    (sentence,) = save_settings(settings, path)
    assert sentence.startswith(
        "Settings not saved: settings.toml has a line abax cannot change safely. "
        "session.recent_files ")
    assert path.read_bytes().decode() == text


def test_a_failed_write_says_so_and_can_be_tried_again(path, monkeypatch):
    save_settings(Settings(theme="nord"), path)
    before = path.read_bytes()
    settings = load_settings(path)
    settings.zoom = 2.0
    with monkeypatch.context() as patch:
        def busy(*_a):
            raise PermissionError("in use")

        patch.setattr(settingsfile.os, "replace", busy)
        patch.setattr(settingsfile.time, "sleep", lambda _s: None)
        assert save_settings(settings, path) == [
            "Settings not saved: settings.toml could not be written."]
    assert path.read_bytes() == before
    assert save_settings(settings, path) == []
    assert load_settings(path).zoom == 2.0


def test_text_that_cannot_be_written(path):
    settings = load_settings(path)
    settings.last_cell = "\udc80"
    assert save_settings(settings, path) == [
        "Settings not saved: a value holds text that cannot be written."]
    assert not path.exists()


@pytest.mark.parametrize("names, said", [
    (["/home/a/\udc80.abax"], "1 recent file name"),
    (["\udc80", "good.abax", "\udcff"], "2 recent file names")])
def test_a_file_name_that_is_not_text_is_left_out_alone(path, names, said):
    settings = load_settings(path)
    settings.recent_files = list(names)
    settings.theme = "nord"
    assert save_settings(settings, path) == [
        f"Settings not saved in full: {said} cannot be written."]
    assert load_settings(path) == Settings(
        theme="nord", recent_files=[name for name in names if name == "good.abax"])
    assert settings.recent_files == names


def test_a_file_locked_only_at_save_time_is_left_alone(path, monkeypatch):
    save_settings(Settings(theme="nord"), path)
    before = path.read_bytes()
    settings = load_settings(path)
    settings.zoom = 2.0
    with monkeypatch.context() as patch:
        def refuse(name, mode="r", **kwargs):
            if "w" in mode:
                return open(name, mode, **kwargs)
            raise PermissionError("in use")

        patch.setattr(settingsfile, "open", refuse, raising=False)
        patch.setattr(settingsfile.time, "sleep", lambda _s: None)
        said = save_settings(settings, path)
    assert said == ["Settings not saved: settings.toml could not be opened."]
    assert path.read_bytes() == before
    assert save_settings(settings, path) == []
    assert load_settings(path) == Settings(theme="nord", zoom=2.0)


def test_a_file_damaged_since_the_load(path):
    save_settings(Settings(theme="nord"), path)
    settings = load_settings(path)
    _write(path, "[display\n")
    settings.zoom = 2.0
    said = ["Settings not saved: settings.toml is damaged."]
    assert save_settings(settings, path) == said
    assert path.read_bytes() == b"[display\n"
    assert path.with_name("settings.toml.bad").read_bytes() == b"[display\n"
    assert save_settings(settings, path) == said


# --- a damaged file ----------------------------------------------------------

DAMAGED = "[display]\ntheme = 'nord'\nzoom = = 2\n"
STARTED = ("Settings started fresh. "
           "The damaged file is kept as settings.toml.bad.")


def test_a_damaged_file_is_copied_and_never_touched(path, tmp_path):
    _write(path, DAMAGED)
    for _ in range(2):                         # the second load makes no new copy
        settings, report = load_settings_report(path)
        assert report.errors == [
            "Settings damaged: line 3 of settings.toml. A copy is kept as settings.toml.bad. "
            "Defaults are in use and changes are not saved. "
            "To start over, use Start fresh settings."]
        assert report.blocked and settings == Settings()
        settings.zoom = 2.0
        assert save_settings(settings, path) == ["Settings not saved: settings.toml is damaged."]
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == {
        "settings.toml": DAMAGED.encode(), "settings.toml.bad": DAMAGED.encode()}


def test_damage_without_a_line_number_or_a_copy(path, monkeypatch):
    _write(path, 'a = "never closed')
    monkeypatch.setattr(settingsfile, "keep_copy", lambda _p: (None, "disk full"))
    _settings, report = load_settings_report(path)
    assert report.errors[0].startswith(
        "Settings damaged: settings.toml. No copy could be made. Defaults are in use")


@pytest.mark.parametrize("number", ["1" * 5000, "0x" + "f" * 6000], ids=["digits", "hex"])
def test_a_number_without_end_never_stops_the_start(path, number):
    before = _write(path, f"[display]\nzoom = {number}\n").read_bytes()
    settings, report = load_settings_report(path)
    assert settings == Settings() and report.blocked
    assert report.errors == [
        "Settings damaged: settings.toml. A copy is kept as settings.toml.bad. "
        "Defaults are in use and changes are not saved. "
        "To start over, use Start fresh settings."]
    assert path.with_name("settings.toml.bad").read_bytes() == before
    assert peek_settings(path) == (Settings(), ["Settings damaged: settings.toml."])


def test_sections_too_deep_to_walk_never_stop_the_start(path):
    """tomllib reads them; walking or copying them afterwards would run out of depth."""
    for depth in (300, 480, 700, 900, 1000, 1200, 1500, 2000, 3000):
        _write(path, f"[{'.'.join('a' * depth)}]\nb = 1\n")
        settings, _report = load_settings_report(path)
        assert settings == Settings()
        settings.theme = "nord"
        save_settings(settings, path)
        peek_settings(path)


@pytest.mark.parametrize("value", [
    "[" * 300 + "]" * 300, "2024-01-02", "{a = 1}", "99999999999999999999"],
    ids=["deep", "date", "table", "big"])
def test_an_odd_value_never_stops_the_start(path, value):
    _write(path, f"[session]\nlast_cell = {value}\n")
    settings, report = load_settings_report(path)
    assert settings == Settings() and not report.blocked and len(report.errors) == 1
    settings.theme = "nord"
    assert save_settings(settings, path) == [] and load_settings(path).theme == "nord"


def test_a_long_wrong_value_is_cut_short(path):
    _write(path, f"[display]\nzoom = '{'x' * 60}'\ntheme = {'7' * 40}\n")
    assert load_settings_report(path)[1].errors == [
        f"display.theme needs text in quotes, not {'7' * 40}.",
        f"display.zoom needs a number, not \"{'x' * 39}...."]


def test_a_file_that_is_not_utf8_is_damaged(path):
    data = "[display]\ntheme = 'caf\u00e9'\n".encode("latin-1")
    path.write_bytes(data)
    settings, report = load_settings_report(path)
    assert report.blocked and report.errors == [
        "Settings damaged: settings.toml is not UTF-8 text. A copy is kept as "
        "settings.toml.bad. Defaults are in use and changes are not saved. "
        "To start over, use Start fresh settings."]
    settings.zoom = 2.0
    assert save_settings(settings, path) == ["Settings not saved: settings.toml is damaged."]
    assert path.read_bytes() == data
    assert start_fresh(settings, path) == (True, STARTED)
    assert path.with_name("settings.toml.bad").read_bytes() == data
    assert save_settings(settings, path) == [] and load_settings(path).zoom == 2.0


def test_a_repaired_file_saves_again(path):
    load_settings(_write(path, DAMAGED))
    settings = load_settings(_write(path, "[display]\ntheme = 'nord'\n"))
    settings.zoom = 2.0
    assert save_settings(settings, path) == []


def test_an_unreadable_file_is_left_alone(path, tmp_path, monkeypatch):
    save_settings(Settings(theme="nord"), path)
    before = path.read_bytes()

    def refuse(*_a, **_k):
        raise PermissionError("in use")

    monkeypatch.setattr(settingsfile, "open", refuse, raising=False)
    monkeypatch.setattr(settingsfile.time, "sleep", lambda _s: None)
    settings, report = load_settings_report(path)
    assert report.errors == ["Settings not read: settings.toml could not be opened. "
                             "Defaults are in use and changes are not saved."]
    settings.zoom = 2.0
    assert save_settings(settings, path) == [
        "Settings not saved: settings.toml could not be opened."]
    assert [p.name for p in tmp_path.iterdir()] == ["settings.toml"]
    assert path.read_bytes() == before


# --- starting fresh ----------------------------------------------------------


@pytest.mark.parametrize("keep", [True, False])
def test_start_fresh_lifts_the_block_and_keeps_the_copy(path, keep):
    settings = load_settings(_write(path, DAMAGED))
    settings.zoom = 2.0
    assert start_fresh(settings, path, keep_session=keep) == (True, STARTED)
    assert path.read_bytes() == FRESH.encode()
    assert path.with_name("settings.toml.bad").read_bytes() == DAMAGED.encode()
    assert save_settings(settings, path) == []
    assert load_settings(path).zoom == (2.0 if keep else 1.0)


def test_start_fresh_without_a_copy_does_nothing(path, monkeypatch):
    settings = load_settings(_write(path, DAMAGED))
    settings.zoom = 2.0
    monkeypatch.setattr(settingsfile, "keep_copy", lambda _p: (None, "disk full"))
    assert start_fresh(settings, path) == (
        False, "Settings not started fresh: no copy could be made.")
    assert path.read_bytes() == DAMAGED.encode() and save_settings(settings, path)


def test_start_fresh_leaves_a_file_repaired_by_hand(path):
    settings = load_settings(_write(path, DAMAGED))
    settings.zoom = 2.0
    _write(path, COMMENTED)
    assert start_fresh(settings, path) == (True, "Settings are fine. Nothing to do.")
    assert path.read_bytes().decode() == COMMENTED
    assert save_settings(settings, path) == []
    assert path.read_bytes().decode() == COMMENTED.replace("1.5", "2.0")


@pytest.mark.parametrize("reason, said", [
    (None, (True, "Settings are fine. Nothing to do.")),
    ("unreadable", (False, "Settings file cannot be opened. Nothing was changed.")),
    ("not_converted", (False, "Settings were not converted. Nothing was changed.")),
])
def test_start_fresh_when_nothing_is_damaged(path, reason, said):
    _write(path, COMMENTED)
    settings = load_settings(path)
    if reason:
        settings_module._block(path, reason, "")
    assert start_fresh(settings, path) == said
    assert path.read_bytes().decode() == COMMENTED


# --- one wrong value ---------------------------------------------------------


@pytest.mark.parametrize("name, value, said", [
    ("zoom", '"big"', 'display.zoom needs a number, not "big".'),
    ("zoom", "true", "display.zoom needs a number, not true."),
    ("zoom", "nan", "display.zoom needs a number, not nan."),
    ("zoom", "inf", "display.zoom needs a number, not inf."),
    ("vim_mode", "3", "keyboard.vim_mode needs true or false, not 3."),
    ("last_sheet", "1.5", "session.last_sheet needs a whole number, not 1.5."),
    ("last_sheet", "false", "session.last_sheet needs a whole number, not false."),
    ("theme", "4", "display.theme needs text in quotes, not 4."),
    ("vim_start_mode", '"fast"',
     'keyboard.vim_start_mode cannot be "fast": use insert or normal.'),
    ("announce_level", '"some"',
     'accessibility.announce_level cannot be "some": use all, errors or none.'),
    ("code_isolation", '"x"',
     'code.isolation cannot be "x": use off, restricted, isolated or strict.'),
    ("calc_style", '"x"', 'calculator.style cannot be "x": use image or vector.'),
    ("chart_backend", '"x"',
     'display.chart_backend cannot be "x": use auto, svg or matplotlib.'),
    ("recent_files", '["a", 1]', "session.recent_files needs a list of text."),
    ("recent_files", '"a"', "session.recent_files needs a list of text."),
    ("fm_buttons", '"a"', "file_manager.buttons needs a list of label and command."),
])
def test_a_wrong_value_takes_its_default_alone(path, name, value, said):
    place = TABLE[name]
    other = "zoom" if name != "zoom" else "last_sheet"
    line = f"{place.key} = {value}"
    _write(path, f"[{place.section}]\n{line}\n\n[calculator]\nmodel = '16c'\n"
           if place.section != "calculator" else
           f"[calculator]\n{line}\nmodel = '16c'\n")
    settings, report = load_settings_report(path)
    assert report.errors == [said] and not report.blocked
    assert settings == Settings(calc_model="16c")
    setattr(settings, other, 2)
    assert save_settings(settings, path) == []
    assert line in path.read_text(encoding="utf-8").splitlines()
    setattr(settings, name, CHANGED[name])
    save_settings(settings, path)
    assert load_settings_report(path)[1].errors == []


def test_each_window_number_stands_alone(path):
    _write(path, '[gui.window]\nx = "a"\ny = 5\ndepth = 3\n')
    settings, report = load_settings_report(path)
    assert settings.window_geometry == {"y": 5}
    assert report.errors == ['gui.window.x needs a whole number, not "a".']
    assert report.notes == ["Unknown settings kept: gui.window.depth."]
    settings.window_geometry = {"x": 1}
    save_settings(settings, path)
    assert _values(path)["gui"]["window"] == {"x": 1, "depth": 3}


def test_a_bad_button_is_left_out_and_the_others_stay(path):
    _write(path, '[file_manager]\nbuttons = [{label = "A", command = "a", mine = 3}, 4, '
                 '{label = "B"}, {label = "C", command = "c"}]\n')
    settings, report = load_settings_report(path)
    assert settings.fm_buttons == [{"label": "A", "command": "a", "mine": 3},
                                   {"label": "C", "command": "c"}]
    assert report.errors == ["file_manager.buttons: 2 entries left out."]
    _write(path, '[file_manager]\nbuttons = [{label = "B"}]\n')
    assert load_settings_report(path)[1].errors == ["file_manager.buttons: 1 entry left out."]


def test_an_unknown_theme_is_kept(path):
    _write(path, "[display]\ntheme = 'mine'\nterminal_theme = 'my own'\n")
    settings, report = load_settings_report(path)
    assert (settings.theme, settings.tui_theme) == ("mine", "my own") and not report.errors


def test_unknown_settings_are_named_once(path):
    _write(path, "loose = 1\n" + COMMENTED)
    _settings, report = load_settings_report(path)
    assert report.errors == []
    assert report.notes == ["Unknown settings kept: loose, display.font_size, extra.thing."]


def test_a_section_that_is_not_one(path):
    settings, report = load_settings_report(_write(path, "display = 4\n"))
    assert settings == Settings() and report.notes == ["Unknown settings kept: display."]


# --- versions ----------------------------------------------------------------


def test_a_newer_file_keeps_its_version(path):
    _write(path, "schema_version = 99\n\n[display]\ntheme = 'galaxy'\n")
    settings, report = load_settings_report(path)
    assert report.notes == ["settings.toml is from a newer abax. "
                            "Settings this version does not know are kept."]
    assert settings.theme == "galaxy"
    settings.zoom = 2.0
    save_settings(settings, path)
    assert _values(path) == {"schema_version": 99, "display": {"theme": "galaxy", "zoom": 2.0}}


@pytest.mark.parametrize("line, errors", [
    ("", []),
    ('schema_version = "12"',
     ['schema_version needs a whole number, not "12".']),
])
def test_a_file_without_a_usable_version_is_current(path, line, errors):
    settings, report = load_settings_report(_write(path, f"{line}\n[display]\ntheme = 'galaxy'\n"))
    assert settings == Settings(theme="galaxy") and report.errors == errors
    settings.zoom = 2.0
    save_settings(settings, path)
    assert ("schema_version" in _values(path)) and _values(path)["schema_version"] in (
        SCHEMA_VERSION, "12")


def test_a_later_step_runs_on_an_older_file(path, monkeypatch):
    """The place for step 13, which does not exist yet."""
    def step(flat):
        flat["theme"] = "dracula"

    monkeypatch.setattr(settings_module, "SCHEMA_VERSION", 13)
    monkeypatch.setattr(settings_module, "_TOML_STEPS", {13: step})
    settings = load_settings(_write(path, "schema_version = 12\n\n[display]\ntheme = 'nord'\n"))
    assert (settings.theme, settings.schema_version) == ("dracula", 13)
    save_settings(settings, path)
    assert _values(path) == {"schema_version": 13, "display": {"theme": "dracula"}}


# --- where the file is -------------------------------------------------------


def test_no_path_means_the_settings_folder(abax_user_dirs):
    path = abax_user_dirs["CONFIG_DIR"] / "settings.toml"
    assert settings_path() == path and not path.exists()
    assert load_settings_report() == (Settings(), settings_module.Report())
    save_settings(Settings(theme="nord"))
    assert load_settings().theme == "nord" and path.exists()


def test_the_other_folder_is_looked_in(tmp_path, monkeypatch):
    first, second = tmp_path / "first", tmp_path / "second"
    monkeypatch.setattr(rt, "config_dir_candidates", lambda: [first, second])
    assert settings_path() == first / "settings.toml"
    for folder, name, found in ((second, "settings.json", second), (first, "settings.json", first),
                                (second, "settings.toml", second),
                                (first, "settings.toml", first)):
        folder.mkdir(exist_ok=True)
        (folder / name).write_text("{}" if name.endswith("json") else "", encoding="utf-8")
        assert settings_path() == found / "settings.toml"


def test_the_candidate_folders(monkeypatch, tmp_path):
    """The real function, which the suite's fixture replaces."""
    import importlib.util
    import sys

    # Without platformdirs every folder comes from these, so none is a real one.
    monkeypatch.setitem(sys.modules, "platformdirs", None)
    for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                 "XDG_CACHE_HOME", "HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / name))
    spec = importlib.util.spec_from_file_location("abax._runtime_copy", rt.__file__)
    copy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copy)
    for system in ("win32", "linux"):
        monkeypatch.setattr(copy.sys, "platform", system)
        monkeypatch.setattr(copy, "CONFIG_DIR", tmp_path / "LOCALAPPDATA" / "abax")
        other = [tmp_path / "APPDATA" / "abax"] if system == "win32" else []
        assert copy.config_dir_candidates() == [tmp_path / "LOCALAPPDATA" / "abax", *other]


# --- looking without writing -------------------------------------------------


def test_peek_writes_nothing(path, tmp_path):
    assert peek_settings(path) == (Settings(), [])
    _write(path, DAMAGED)
    settings, problems = peek_settings(path)
    assert settings == Settings() and problems == ["Settings damaged: line 3 of settings.toml."]
    assert [p.name for p in tmp_path.iterdir()] == ["settings.toml"]
    assert settings_module._blocks == {}


def test_nothing_in_abax_names_the_old_file():
    """One function names the file; the doctor and the conversion know the old one."""
    root = settings_module.Path(settings_module.__file__).parent
    named = {path.name for path in root.rglob("*.py")
             if re.search(r"settings\.json", path.read_text(encoding="utf-8"))}
    assert named <= {"settings.py", "doctor.py"}
