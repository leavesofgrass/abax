"""settings.json becomes settings.toml once, and what each front end then says."""

from __future__ import annotations

import json
import tomllib

import pytest

from abax import settings as settings_module
from abax import settingsfile
from abax.settings import (
    SCHEMA_VERSION,
    Settings,
    convert_json,
    load_settings,
    load_settings_report,
    peek_settings,
    save_settings,
)

MOVED = "Settings are now in settings.toml."

#: What 0.1.21 writes for somebody who changed nothing.
OLD_DEFAULTS = {
    "theme": "galaxy", "vim_mode": True, "tui_theme": "galaxy", "zoom": 1.0,
    "dyslexic_font": False, "calc_model": "", "calc_style": "image", "calc_degrees": False,
    "last_sheet": 0, "last_cell": "", "code_consent": False, "code_isolation": "isolated",
    "faceplate_assets_dir": "", "show_toolbar": True, "autosave_enabled": True,
    "autosave_interval": 30, "recent_files": [], "window_geometry": {}, "fm_buttons": [],
    "auto_install": True, "deps_prompted": False, "calc_iterative": False,
    "calc_max_iterations": 100, "calc_max_change": 0.001, "high_contrast": False,
    "speak_on_move": False, "tui_screen_reader": False, "plugins_enabled": False,
    "live_data_enabled": False, "external_refs_enabled": False, "windowed_store_capacity": 0,
    "chart_backend": "auto", "vim_start_mode": "insert", "announce_level": "all",
    "schema_version": 11,
}


@pytest.fixture()
def folder(abax_user_dirs):
    return abax_user_dirs["CONFIG_DIR"]


def _json(folder, **changes):
    data = json.dumps({**OLD_DEFAULTS, **changes}, ensure_ascii=False).encode("utf-8")
    (folder / "settings.json").write_bytes(data)
    return data


def _toml(folder):
    return tomllib.loads((folder / "settings.toml").read_bytes().decode("utf-8"))


def test_untouched_settings_become_onyx(folder):
    before = _json(folder)
    settings, report = load_settings_report()
    assert settings == Settings() and settings.theme == settings.tui_theme == "onyx"
    assert (report.errors, report.notes, report.blocked) == ([], [MOVED], False)
    assert _toml(folder) == {"schema_version": SCHEMA_VERSION}
    assert (folder / "settings.json").read_bytes() == before
    assert load_settings_report() == (Settings(), settings_module.Report())   # only once


def test_another_theme_is_kept_and_written(folder):
    _json(folder, theme="nord", tui_theme="hacker", recent_files=["r\u00e9sum\u00e9.abax"],
          window_geometry={"x": 1, "y": 2, "w": 3, "h": 4}, zoom=2,
          fm_buttons=[{"label": "L", "command": "c", "confirm": False, "capture": True}])
    settings = load_settings()
    assert (settings.theme, settings.tui_theme) == ("nord", "hacker")
    assert _toml(folder) == {
        "schema_version": SCHEMA_VERSION,
        "display": {"theme": "nord", "terminal_theme": "hacker", "zoom": 2.0},
        "gui": {"window": {"x": 1, "y": 2, "w": 3, "h": 4}},
        "session": {"recent_files": ["r\u00e9sum\u00e9.abax"]},
        "file_manager": {"buttons": [
            {"label": "L", "command": "c", "confirm": False, "capture": True}]}}
    assert load_settings() == settings


def test_galaxy_chosen_after_the_move_stays(folder):
    _json(folder)
    settings = load_settings()
    settings.theme = "galaxy"
    save_settings(settings)
    assert load_settings().theme == "galaxy"


def test_an_old_file_runs_every_step(folder):
    (folder / "settings.json").write_text(json.dumps(
        {"color_scheme": "obsidian", "sandbox_strict": True, "column_width": 80}),
        encoding="utf-8-sig")
    assert load_settings() == Settings(theme="onyx", code_isolation="strict")


def test_a_wrong_value_is_named_as_in_the_new_file(folder):
    _json(folder, zoom="big", vim_mode=None, theme="nord", unheard_of=1)
    settings, report = load_settings_report()
    assert settings == Settings(theme="nord")
    assert report.errors == ["keyboard.vim_mode needs true or false, not null.",
                             'display.zoom needs a number, not "big".']
    assert report.notes == [MOVED]
    assert _toml(folder) == {"schema_version": SCHEMA_VERSION, "display": {"theme": "nord"}}


@pytest.mark.parametrize("names, said", [
    (["\udc80", "good.abax"], "1 entry"), (["\udc80", "\udcff", "good.abax"], "2 entries")])
def test_a_file_name_that_is_not_text_does_not_stop_the_conversion(folder, names, said):
    before = json.dumps({"schema_version": 11, "theme": "nord", "recent_files": names}).encode()
    (folder / "settings.json").write_bytes(before)
    settings, report = load_settings_report()
    assert settings == load_settings() == Settings(theme="nord", recent_files=["good.abax"])
    assert report.errors == [f"session.recent_files: {said} left out."]
    assert report.notes == [MOVED] and not report.blocked
    assert (folder / "settings.json").read_bytes() == before


def test_a_toml_that_is_there_is_never_converted_over(folder, monkeypatch):
    """Windows can hide a file for a moment while another program replaces it."""
    _json(folder, theme="dracula")
    save_settings(Settings(theme="nord"), folder / "settings.toml")
    real = settings_module.os.path.exists
    monkeypatch.setattr(settings_module.os.path, "exists",
                        lambda path: real(path) and not str(path).endswith(".toml"))
    assert load_settings().theme == "nord"
    assert _toml(folder)["display"] == {"theme": "nord"}


@pytest.mark.parametrize("data", [b"", b"{ not", b"[1]", b"null", b'{"theme": "\xf8"}'])
def test_a_damaged_json_is_copied_and_saving_goes_on(folder, data):
    (folder / "settings.json").write_bytes(data)
    settings, report = load_settings_report()
    assert settings == Settings() and not report.blocked
    assert report.errors == ["Settings damaged: settings.json. A copy is kept as "
                             "settings.json.bad. Defaults are in use."]
    assert (folder / "settings.json.bad").read_bytes() == data
    assert not (folder / "settings.toml").exists()
    settings.zoom = 2.0
    assert save_settings(settings) == []
    assert load_settings_report() == (Settings(zoom=2.0), settings_module.Report())
    assert (folder / "settings.json").read_bytes() == data


@pytest.mark.parametrize("version", ["11", 9.5, None, True])
def test_a_version_abax_cannot_read(folder, version):
    before = _json(folder, schema_version=version, theme="nord")
    settings, report = load_settings_report()
    assert settings == Settings() and not report.blocked
    assert report.errors == [
        "settings.json has a version abax cannot read. Defaults are in use."]
    assert [p.name for p in folder.iterdir()] == ["settings.json"]
    assert (folder / "settings.json").read_bytes() == before


def test_a_json_that_cannot_be_opened(folder, monkeypatch):
    _json(folder)

    def refuse(*_a, **_k):
        raise PermissionError("in use")

    monkeypatch.setattr(settings_module, "open", refuse, raising=False)
    settings, report = load_settings_report()
    assert settings == Settings() and report.blocked
    assert report.errors == ["Settings not read: settings.json could not be opened. "
                             "Defaults are in use and changes are not saved."]
    settings.zoom = 2.0
    assert save_settings(settings) == ["Settings not saved: settings.json could not be opened."]
    assert [p.name for p in folder.iterdir()] == ["settings.json"]


NOT_CONVERTED = ("Settings not converted: settings.toml could not be checked. "
                 "Still using settings.json; changes are not saved.")


def _wrong_text(patch):
    real = settingsfile.write_atomic
    patch.setattr(settingsfile, "write_atomic", lambda path, text, check=None:
                  real(path, text.replace("nord", "nort"), check=check))


def _no_disk(patch):
    def full(*_a):
        raise OSError("disk full")

    patch.setattr(settingsfile.os, "replace", full)


@pytest.mark.parametrize("fault", [_wrong_text, _no_disk])
def test_a_conversion_that_fails_changes_nothing(folder, monkeypatch, fault):
    before = _json(folder, theme="nord")
    fault(monkeypatch)
    settings, report = load_settings_report()
    assert settings == Settings(theme="nord") and report.blocked
    assert report.errors == [NOT_CONVERTED] and report.notes == []
    settings.zoom = 2.0
    assert save_settings(settings) == ["Settings not saved: settings.json was not converted."]
    assert [p.name for p in folder.iterdir()] == ["settings.json"]
    assert (folder / "settings.json").read_bytes() == before


def test_the_toml_goes_beside_the_json(tmp_path, monkeypatch):
    import abax._runtime as rt

    other = tmp_path / "other"
    other.mkdir()
    _json(other, theme="nord")
    monkeypatch.setattr(rt, "config_dir_candidates", lambda: [tmp_path / "config", other])
    assert load_settings().theme == "nord"
    assert _toml(other)["display"] == {"theme": "nord"}
    assert not (tmp_path / "config").exists()


def test_convert_json_takes_both_paths(tmp_path):
    source, target = tmp_path / "old.json", tmp_path / "new.toml"
    source.write_text(json.dumps({"schema_version": 11, "theme": "nord"}), encoding="utf-8")
    settings, _report = convert_json(source, target)
    assert settings.theme == load_settings(target).theme == "nord"


def test_an_explicit_path_never_converts(folder):
    _json(folder, theme="nord")
    assert load_settings(folder / "settings.toml") == Settings()
    assert not (folder / "settings.toml").exists()


def test_peek_reads_the_json_and_leaves_it(folder):
    _json(folder, theme="nord", code_isolation="strict")
    settings, problems = peek_settings()
    assert (settings.theme, settings.code_isolation, problems) == ("nord", "strict", [])
    assert [p.name for p in folder.iterdir()] == ["settings.json"]


# --- the terminal ------------------------------------------------------------


@pytest.fixture()
def session(monkeypatch):
    from abax import autodeps
    from abax.tui.session import build_session

    monkeypatch.setattr(autodeps, "set_enabled", lambda _on: None)
    return build_session


DAMAGED = b"[display]\nzoom = = 2\n"


def test_the_terminal_says_what_happened(folder, session):
    _json(folder)
    assert session().message == MOVED
    assert session().message == ""


def test_the_terminal_keeps_the_init_error_after_it(folder, session, monkeypatch):
    from abax import userconfig

    config = userconfig.load_user_config()
    config.errors.append("NameError: x\nmore")
    monkeypatch.setattr(userconfig, "load_user_config", lambda: config)
    _json(folder)
    assert session().message == f"{MOVED} init.py: NameError: x"
    assert session().message == "init.py: NameError: x"


def test_a_damaged_file_stops_the_first_run_writes(folder, session):
    (folder / "settings.toml").write_bytes(DAMAGED)
    message = session().message
    assert message.startswith(
        "Settings damaged: line 2 of settings.toml. A copy is kept as settings.toml.bad. "
        "Defaults are in use and changes are not saved. To start over, use :settings-fresh.")
    assert (folder / "settings.toml").read_bytes() == DAMAGED


def test_the_terminal_command(folder, session):
    from abax.tui.commands import COMMAND_NAMES
    from abax.tui.editor import HELP_ENTRIES

    (folder / "settings.toml").write_bytes(DAMAGED)
    editor = session()

    def run():
        editor.command_buf = ":settings-fresh"
        editor.run_command()

    run()
    assert editor.message == ("Settings started fresh. "
                              "The damaged file is kept as settings.toml.bad.")
    assert _toml(folder) == {"schema_version": SCHEMA_VERSION}
    run()
    assert editor.message == "Settings are fine. Nothing to do."
    assert "settings-fresh" in COMMAND_NAMES
    assert any(":settings-fresh" in entry[0] for entry in HELP_ENTRIES)
