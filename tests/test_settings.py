"""Settings: defaults, a file as a whole, and the upgrade steps.

How the TOML file is read, written and repaired is in ``test_settings_toml.py``;
moving from the old settings.json is in ``test_settings_convert.py``.
"""

from __future__ import annotations

import dataclasses
import json

import pytest

import abax._runtime as rt
from abax.settings import (
    ANNOUNCE_LEVELS,
    SCHEMA_VERSION,
    VIM_START_MODES,
    Settings,
    _migrate_settings,
    convert_json,
    load_settings,
    save_settings,
    startup_theme,
)


def _convert(tmp_path, data):
    """The settings that the old file ``data`` (an object, or bytes) becomes."""
    path = tmp_path / "settings.json"
    path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode("ascii"))
    return convert_json(path, tmp_path / "settings.toml")[0]


# --- defaults --------------------------------------------------------------


def test_defaults_are_the_safe_baseline():
    s = Settings()
    # Every capability that reaches out (code, plugins, network, other files)
    # is off until the user consents.
    assert s.code_consent is False
    assert s.plugins_enabled is False
    assert s.live_data_enabled is False
    assert s.external_refs_enabled is False
    assert s.code_isolation == "isolated"   # worker + limits, not in-process
    # Everyday defaults.
    assert s.theme == "onyx" and s.tui_theme == "onyx"
    assert s.vim_mode is True and s.show_toolbar is True
    assert s.zoom == 1.0
    assert s.autosave_enabled is True and s.autosave_interval == 30
    assert s.calc_iterative is False       # circular refs surface as #CIRC!
    assert s.windowed_store_capacity == 0  # AUTO
    assert s.chart_backend == "auto"
    assert s.vim_start_mode == "insert"    # typing edits until Escape is pressed
    assert s.announce_level == "all"
    assert s.schema_version == SCHEMA_VERSION


def test_mutable_defaults_are_not_shared_between_instances():
    a, b = Settings(), Settings()
    a.recent_files.append("book.abax")
    a.window_geometry["x"] = 10
    a.fm_buttons.append({"label": "Zip"})
    assert b.recent_files == [] and b.window_geometry == {} and b.fm_buttons == []
    assert Settings().recent_files == []


# --- save / load round-trip ------------------------------------------------


def test_round_trip_preserves_order_and_numeric_types(tmp_path):
    s = Settings()
    s.recent_files = ["b.abax", "a.abax", "b.abax"]  # order and dupes are the user's
    s.window_geometry = {"x": -10, "y": 20, "w": 800, "h": 600}
    s.zoom = 1.25
    s.calc_max_change = 1e-9
    path = tmp_path / "settings.toml"
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.recent_files == ["b.abax", "a.abax", "b.abax"]
    assert loaded.window_geometry == {"x": -10, "y": 20, "w": 800, "h": 600}
    assert loaded.zoom == 1.25 and loaded.calc_max_change == 1e-9


def test_paths_may_be_plain_strings(tmp_path):
    path = tmp_path / "settings.toml"
    s = Settings()
    s.last_cell = "AA42"
    save_settings(s, str(path))
    assert load_settings(str(path)).last_cell == "AA42"


def test_a_settings_built_in_code_replaces_what_the_file_says(tmp_path):
    path = tmp_path / "settings.toml"
    fat = Settings()
    fat.recent_files = [f"book{i}.abax" for i in range(50)]
    save_settings(fat, path)
    save_settings(Settings(), path)
    assert load_settings(path).recent_files == []


_NA_THEME = "nørd"
_NA_CELL = "Ω1"
_NA_FILES = [
    "C:/Users/José/Documents/budsjett-år.abax",   # accented path — the real case
    "D:/データ/図表.abax",
    "/home/Йван/score-𝄞.abax",
]


def _assert_non_ascii_intact(loaded):
    # Codepoints, not just equality: mojibake ("nÃ¸rd") is still a perfectly
    # ordinary str, and the ordinals say *how* it broke.
    assert [ord(c) for c in loaded.theme] == [ord(c) for c in _NA_THEME]
    assert loaded.last_cell == _NA_CELL
    assert loaded.recent_files == _NA_FILES


def test_non_ascii_values_survive_a_round_trip(tmp_path):
    """The file is UTF-8 whatever the platform's own encoding is."""
    path = tmp_path / "settings.toml"
    save_settings(Settings(theme=_NA_THEME, last_cell=_NA_CELL,
                           recent_files=list(_NA_FILES)), path)
    assert "nørd".encode() in path.read_bytes()
    _assert_non_ascii_intact(load_settings(path))


def test_save_makes_missing_parent_dirs(tmp_path):
    path = tmp_path / "new" / "deep" / "settings.toml"
    assert save_settings(Settings(theme="nord"), path) == []
    assert load_settings(path).theme == "nord"


def test_a_folder_that_cannot_be_made_is_reported(tmp_path):
    (tmp_path / "file").write_text("", encoding="utf-8")
    assert save_settings(Settings(theme="nord"), tmp_path / "file" / "settings.toml") == [
        "Settings not saved: settings.toml could not be written."]


# --- missing / malformed input ---------------------------------------------


def test_missing_file_yields_defaults(tmp_path):
    assert load_settings(tmp_path / "never-written.toml") == Settings()


@pytest.mark.parametrize(
    "blob",
    [
        b"",                       # empty file (interrupted write)
        b"   \n",                  # whitespace only
        b"[display",               # truncated header
        b'theme = "nord',          # unterminated
        b"null",                   # a word alone
        b'{"theme": "nord"}',      # JSON under the new name
        b"\x00\x01\x02",           # binary garbage
        b'theme = "n\xf8rd"',      # cp1252-encoded: not valid UTF-8
        b"\xff\xfe[\x00d\x00]\x00",   # UTF-16LE with a BOM
    ],
    ids=["empty", "blank", "truncated", "unterminated", "word", "json", "binary",
         "cp1252", "utf16"],
)
def test_malformed_file_yields_defaults(tmp_path, blob):
    path = tmp_path / "settings.toml"
    path.write_bytes(blob)
    assert load_settings(path) == Settings()


def test_unreadable_path_yields_defaults(tmp_path):
    # A directory where a file was expected: read fails, defaults stand in.
    assert load_settings(tmp_path) == Settings()


def test_partial_file_fills_the_rest_with_defaults(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text('display.theme = "nord"\nautosave = {interval_secs = 5}\n',
                    encoding="utf-8")
    assert load_settings(path) == Settings(theme="nord", autosave_interval=5)


def test_unknown_keys_do_not_reach_the_object(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text('from_the_future = {deep = [1]}\n[display]\ntheme = "nord"\n',
                    encoding="utf-8")
    loaded = load_settings(path)
    assert loaded == Settings(theme="nord")
    assert not hasattr(loaded, "from_the_future")


def test_newer_schema_version_is_left_alone(tmp_path):
    # Downgrading abax must not silently rewrite a file a newer build owns.
    path = tmp_path / "settings.toml"
    path.write_text(f'schema_version = {SCHEMA_VERSION + 5}\n[display]\ntheme = "galaxy"\n',
                    encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.schema_version == SCHEMA_VERSION + 5
    assert loaded.theme == "galaxy"     # no step runs above the current version


# --- schema migration ------------------------------------------------------


@pytest.mark.parametrize("version", list(range(SCHEMA_VERSION + 1)))
def test_any_known_version_chains_to_current(version):
    assert _migrate_settings({"schema_version": version})["schema_version"] == SCHEMA_VERSION


def test_versionless_file_is_treated_as_v0():
    migrated = _migrate_settings({"color_scheme": "nord", "sandbox_strict": True})
    assert migrated["schema_version"] == SCHEMA_VERSION
    assert migrated["theme"] == "nord"            # v0 -> v1 rename ran
    assert migrated["code_isolation"] == "strict"  # v1 -> v2 rename ran
    assert "color_scheme" not in migrated and "sandbox_strict" not in migrated


def test_v0_theme_rename_does_not_clobber_an_existing_theme():
    migrated = _migrate_settings({"color_scheme": "nord", "theme": "dracula"})
    assert migrated["theme"] == "dracula"
    assert "color_scheme" in migrated  # left as a stray key; dropped on load


@pytest.mark.parametrize(
    "strict,expected", [(True, "strict"), (False, "isolated")],
)
def test_v1_sandbox_bool_becomes_tri_state_isolation(strict, expected):
    migrated = _migrate_settings({"schema_version": 1, "sandbox_strict": strict})
    assert migrated["code_isolation"] == expected
    assert "sandbox_strict" not in migrated   # always dropped, never re-saved


def test_v1_migration_defers_to_an_explicit_isolation_choice():
    migrated = _migrate_settings({"schema_version": 1, "sandbox_strict": True,
                                  "code_isolation": "off"})
    assert migrated["code_isolation"] == "off"
    assert "sandbox_strict" not in migrated


def test_v3_migration_strips_retired_fields():
    migrated = _migrate_settings({"schema_version": 3, "column_width": 80,
                                  "faceplate_repo": "https://example.invalid/repo",
                                  "theme": "nord"})
    assert "column_width" not in migrated and "faceplate_repo" not in migrated
    assert migrated["theme"] == "nord"


def test_v9_obsidian_theme_ends_as_onyx_in_both_front_ends():
    # v10 made it galaxy, and v12 makes galaxy onyx.
    migrated = _migrate_settings({"schema_version": 9, "theme": "obsidian",
                                  "tui_theme": "obsidian"})
    assert migrated["theme"] == "onyx" and migrated["tui_theme"] == "onyx"
    # Only those names are remapped.
    kept = _migrate_settings({"schema_version": 9, "theme": "nord", "tui_theme": "light"})
    assert kept["theme"] == "nord" and kept["tui_theme"] == "light"


@pytest.mark.parametrize("name", ["theme", "tui_theme"])
def test_v11_galaxy_becomes_onyx_once(name):
    other = {"theme": "tui_theme", "tui_theme": "theme"}[name]
    migrated = _migrate_settings({"schema_version": 11, name: "galaxy", other: "nord"})
    assert (migrated[name], migrated[other]) == ("onyx", "nord")
    # Chosen again after the switch, it stays.
    assert _migrate_settings({"schema_version": 12, name: "galaxy"})[name] == "galaxy"


def test_the_release_lands_in_one_schema_step():
    # Everything 0.1.22 changes arrives together, so a second bump is a mistake.
    assert SCHEMA_VERSION == 12
    assert {"vim_start_mode", "announce_level"} <= {f.name for f in dataclasses.fields(Settings)}
    assert VIM_START_MODES[0] == Settings().vim_start_mode
    assert ANNOUNCE_LEVELS[0] == Settings().announce_level


@pytest.mark.parametrize("vim", [True, False])
def test_v10_users_keep_their_vim_choice_and_start_in_insert(tmp_path, vim):
    loaded = _convert(tmp_path, {"schema_version": 10, "vim_mode": vim,
                                 "theme": "nord", "high_contrast": True})
    assert loaded.schema_version == 12
    assert loaded.vim_mode is vim
    assert loaded.vim_start_mode == "insert"
    assert loaded.announce_level == "all"
    # The high-contrast choice is kept, and so is the theme under it.
    assert loaded.high_contrast is True and loaded.theme == "nord"


@pytest.mark.parametrize("on, expected", [(False, "nord"), (True, "high_contrast")])
def test_high_contrast_picks_the_startup_theme_without_losing_the_other(on, expected):
    s = Settings(theme="nord", high_contrast=on)
    assert startup_theme(s) == expected
    assert s.theme == "nord"               # still there when it is turned off


def test_startup_theme_is_a_theme_the_gui_has():
    from abax.gui.theming import PRESETS

    assert startup_theme(Settings(high_contrast=True)) in PRESETS


def test_migration_only_runs_steps_newer_than_the_file(tmp_path):
    # A v2 file that somehow still carries the v0 key does *not* get the rename
    # replayed — the key is stale and is simply dropped when the object is built.
    migrated = _migrate_settings({"schema_version": 2, "color_scheme": "nord"})
    assert "theme" not in migrated
    assert _convert(tmp_path, {"schema_version": 2, "color_scheme": "nord"}).theme == "onyx"


def test_migration_is_idempotent():
    once = _migrate_settings({"color_scheme": "obsidian", "sandbox_strict": False,
                              "column_width": 80, "vim_mode": False})
    twice = _migrate_settings(dict(once))
    assert twice == once
    assert once["theme"] == "onyx" and once["code_isolation"] == "isolated"
    assert once["vim_mode"] is False


@pytest.mark.parametrize("encode", [
    lambda data: json.dumps(data, indent=2).encode("ascii"),
    lambda data: json.dumps(data, ensure_ascii=False).encode("utf-8"),
    lambda data: b"\xef\xbb\xbf" + json.dumps(data, ensure_ascii=False).encode("utf-8"),
], ids=["escaped", "raw utf-8", "byte-order mark"])
def test_an_old_file_converts_in_every_shape_it_was_written_in(tmp_path, encode):
    # abax wrote escapes without msgspec and raw UTF-8 with it; editors add a BOM.
    loaded = _convert(tmp_path, encode({
        "schema_version": 5, "theme": _NA_THEME, "last_cell": _NA_CELL,
        "recent_files": _NA_FILES, "column_width": 80}))
    _assert_non_ascii_intact(loaded)
    assert loaded.schema_version == SCHEMA_VERSION
    _assert_non_ascii_intact(load_settings(tmp_path / "settings.toml"))


def test_config_dir_is_redirected_away_from_the_real_profile(abax_user_dirs):
    # The autouse conftest fixture is what keeps this whole module (and anything
    # it triggers) out of %APPDATA%/abax; persist through it the way abax does.
    path = abax_user_dirs["CONFIG_DIR"] / "settings.toml"
    assert rt.config_dir_candidates() == [path.parent] and not path.exists()
    save_settings(Settings(theme="nord"))
    assert path.exists()
    assert load_settings().theme == "nord"
