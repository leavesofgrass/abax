"""abax's settings: what they are, and how they are kept in ``settings.toml``.

The file holds only what differs from the defaults. A save changes the lines of
the settings that changed and keeps every other byte, so comments and settings
this version does not know stay. A damaged file is copied and never written
over; what went wrong comes back as sentences for the front ends to show.

:mod:`abax.settingsfile` does the reading and writing of TOML.
"""

from __future__ import annotations

import copy
import json
import math
import os
from dataclasses import dataclass, field, fields
from pathlib import Path

from . import _runtime as rt
from . import settingsfile
from .settingsfile import REMOVE

SCHEMA_VERSION = 12

# Accepted values, the default first. A value outside the list (from a newer
# abax, or a hand edit) behaves as the default.
VIM_START_MODES = ("insert", "normal")
ANNOUNCE_LEVELS = ("all", "errors", "none")
CODE_ISOLATION_LEVELS = ("off", "restricted", "isolated", "strict")
CALC_STYLES = ("image", "vector")
CHART_BACKENDS = ("auto", "svg", "matplotlib")

#: The first lines of a new file. Written once, and the user's from then on.
HEADER = ("# abax settings. Only values that differ from the defaults are stored.\n"
          "# Remove a line to return to the default. Unknown settings are kept.\n")


def _migrate_settings(data: dict) -> dict:
    v = data.get("schema_version", 0)
    if v < 1:
        # v0 -> v1: renamed 'color_scheme' to 'theme'
        if "color_scheme" in data and "theme" not in data:
            data["theme"] = data.pop("color_scheme")
        data["schema_version"] = 1
    if v < 2:
        # v1 -> v2: the boolean 'sandbox_strict' became the tri-state
        # 'code_isolation' (off / isolated / strict).
        if "sandbox_strict" in data and "code_isolation" not in data:
            data["code_isolation"] = "strict" if data.get("sandbox_strict") else "isolated"
        data.pop("sandbox_strict", None)
        data["schema_version"] = 2
    if v < 3:
        # v2 -> v3: the autosave timer became configurable
        # ('autosave_enabled' + 'autosave_interval' seconds). Older files simply
        # take the defaults (on, 30s).
        data["schema_version"] = 3
    if v < 4:
        # v3 -> v4: dropped two never-read fields ('column_width' and the
        # obsolete 'faceplate_repo'). Strip them so they don't linger on re-save.
        data.pop("column_width", None)
        data.pop("faceplate_repo", None)
        data["schema_version"] = 4
    if v < 5:
        # v4 -> v5: new defaulted fields for iterative calc (calc_iterative /
        # calc_max_iterations / calc_max_change), accessibility (high_contrast /
        # speak_on_move / tui_screen_reader), and plugin consent (plugins_enabled).
        # All default off/safe, so older files simply take the defaults.
        data["schema_version"] = 5
    if v < 6:
        # v5 -> v6: new consent field 'live_data_enabled' gating the network
        # live-data formulas (REST/WEBSOCKET). Defaults off, so a workbook loaded
        # from disk never opens a connection until the user opts in.
        data["schema_version"] = 6
    if v < 7:
        # v6 -> v7: new consent field 'external_refs_enabled' gating the
        # closed-workbook external references (=[Book.abax]Sheet1!A1). Defaults
        # off, so an opened workbook never reads other files on its own.
        data["schema_version"] = 7
    if v < 8:
        # v7 -> v8: new 'windowed_store_capacity' (0 = off). Bounds resident
        # cells per sheet by spilling the rest to a temp file — for very large
        # data imports. Additive/default-off, so nothing changes for existing users.
        data["schema_version"] = 8
    if v < 9:
        # v8 -> v9: new 'chart_backend' ("auto" | "svg" | "matplotlib") choosing
        # how embedded charts render in the GUI. Additive/defaulted ("auto"), so
        # older files simply take the default.
        data["schema_version"] = 9
    if v < 10:
        # v9 -> v10: the default dark theme 'obsidian' was renamed 'galaxy'
        # (purple on black) in both the GUI and the TUI. Remap any saved
        # selection so existing settings keep resolving to a real theme.
        for _k in ("theme", "tui_theme"):
            if data.get(_k) == "obsidian":
                data[_k] = "galaxy"
        data["schema_version"] = 10
    if v < 11:
        # v10 -> v11: new 'vim_start_mode' (the grid mode at launch) and
        # 'announce_level' (how much is spoken through the screen reader).
        # Additive. 'vim_mode' keeps its value but no longer means "letters are
        # commands from the first key": everyone, vim users included, starts in
        # Insert, which is the default. 'high_contrast' is kept as it is;
        # startup_theme() says what it means at launch.
        data["schema_version"] = 11
    if v < 12:
        # v11 -> v12: the default became 'onyx' (light gray on black). A saved
        # 'galaxy' moves with it, once, in both front ends; it stays a choice.
        for _k in ("theme", "tui_theme"):
            if data.get(_k) == "galaxy":
                data[_k] = "onyx"
        data["schema_version"] = 12
    return data


def startup_theme(settings) -> str:
    """The theme name to launch with.

    ``high_contrast`` wins over ``theme`` and leaves it alone, so turning the
    setting off brings the user's own theme back.
    """
    return "high_contrast" if settings.high_contrast else settings.theme


@dataclass
class Settings:
    theme: str = "onyx"
    vim_mode: bool = True
    tui_theme: str = "onyx"
    zoom: float = 1.0
    dyslexic_font: bool = False
    calc_model: str = ""
    calc_style: str = "image"
    calc_degrees: bool = False
    last_sheet: int = 0
    last_cell: str = ""
    code_consent: bool = False
    # How code execution (console / scripts / macros) is isolated:
    # "off" = in-process, no worker, no limits (fastest, full access, no
    # crash isolation); "isolated" = out-of-process worker + resource limits
    # (default); "strict" = also OS-confine filesystem + network (Phase 3).
    code_isolation: str = "isolated"
    faceplate_assets_dir: str = ""
    show_toolbar: bool = True
    # Periodic autosave of the settings: whether it runs, and how often.
    autosave_enabled: bool = True
    autosave_interval: int = 30  # seconds
    recent_files: list = field(default_factory=list)
    window_geometry: dict = field(default_factory=dict)
    fm_buttons: list = field(default_factory=list)
    auto_install: bool = True
    deps_prompted: bool = False
    # Iterative calculation: resolve circular references by capped fixed-point
    # iteration instead of surfacing #CIRC! (off by default, like Excel).
    calc_iterative: bool = False
    calc_max_iterations: int = 100
    calc_max_change: float = 0.001
    # Accessibility.
    high_contrast: bool = False
    speak_on_move: bool = False       # TTS the active cell on cursor move (GUI/TUI)
    tui_screen_reader: bool = False    # single-line, reader-friendly TUI rendering
    # Whether third-party UDF/format plugins (entry_points) may load (consent).
    plugins_enabled: bool = False
    # Whether network live-data formulas (REST/WEBSOCKET) may open connections
    # (consent). Off by default so a loaded workbook cannot phone home on open.
    live_data_enabled: bool = False
    # Whether closed-workbook external references (=[Book.abax]Sheet1!A1) may
    # read other workbook files (consent). Off by default so an opened file
    # cannot pull in other files on its own.
    external_refs_enabled: bool = False
    # Windowed cell store: >0 keeps at most that many cells resident per
    # sheet (rest spilled to a private temp file); 0 (the default) = AUTO —
    # only sheets with >= 100k populated cells are windowed, at the store's
    # default 50k capacity, so small workbooks are untouched; -1 = never.
    # A memory/latency trade-off that matters for very large *data* imports
    # (lots of literal cells). See docs/configuration.md.
    windowed_store_capacity: int = 0
    # How embedded charts render in the GUI: "auto" = matplotlib when
    # installed, else the built-in stdlib SVG renderer; "svg" = always the
    # built-in renderer; "matplotlib" = matplotlib, falling back to SVG
    # (with a status hint) when it is not installed.
    chart_backend: str = "auto"
    # The grid mode at launch when vim_mode is on; see VIM_START_MODES.
    # "insert" = typing edits the cell until Escape; "normal" = letters are
    # vim commands until i.
    vim_start_mode: str = "insert"
    # How much is announced through the screen reader; see ANNOUNCE_LEVELS.
    # "all" = everything; "errors" = errors and mode changes; "none" = nothing.
    announce_level: str = "all"
    schema_version: int = SCHEMA_VERSION


# --- where each setting is in the file ---------------------------------------


@dataclass(frozen=True)
class Place:
    """One setting's place in the file, and what it may hold."""

    section: str                # "" is the top of the file
    key: str
    kind: str                   # bool, int, float, text, texts, buttons, window
    allowed: tuple = ()

    @property
    def path(self) -> tuple:
        return (*self.section.split("."), self.key) if self.section else (self.key,)


TABLE = {
    "theme": Place("display", "theme", "text"),
    "vim_mode": Place("keyboard", "vim_mode", "bool"),
    "tui_theme": Place("display", "terminal_theme", "text"),
    "zoom": Place("display", "zoom", "float"),
    "dyslexic_font": Place("display", "dyslexic_font", "bool"),
    "calc_model": Place("calculator", "model", "text"),
    "calc_style": Place("calculator", "style", "text", CALC_STYLES),
    "calc_degrees": Place("calculator", "degrees", "bool"),
    "last_sheet": Place("session", "last_sheet", "int"),
    "last_cell": Place("session", "last_cell", "text"),
    "code_consent": Place("code", "consent", "bool"),
    "code_isolation": Place("code", "isolation", "text", CODE_ISOLATION_LEVELS),
    "faceplate_assets_dir": Place("calculator", "faceplate_assets_dir", "text"),
    "show_toolbar": Place("gui", "toolbar", "bool"),
    "autosave_enabled": Place("autosave", "enabled", "bool"),
    "autosave_interval": Place("autosave", "interval_secs", "int"),
    "recent_files": Place("session", "recent_files", "texts"),
    "window_geometry": Place("gui", "window", "window"),
    "fm_buttons": Place("file_manager", "buttons", "buttons"),
    "auto_install": Place("dependencies", "auto_install", "bool"),
    "deps_prompted": Place("dependencies", "prompted", "bool"),
    "calc_iterative": Place("calculation", "iterative", "bool"),
    "calc_max_iterations": Place("calculation", "max_iterations", "int"),
    "calc_max_change": Place("calculation", "max_change", "float"),
    "high_contrast": Place("display", "high_contrast", "bool"),
    "speak_on_move": Place("accessibility", "speak_on_move", "bool"),
    "tui_screen_reader": Place("accessibility", "terminal_screen_reader", "bool"),
    "plugins_enabled": Place("features", "plugins", "bool"),
    "live_data_enabled": Place("features", "live_data", "bool"),
    "external_refs_enabled": Place("features", "external_refs", "bool"),
    "windowed_store_capacity": Place("features", "windowed_store_capacity", "int"),
    "chart_backend": Place("display", "chart_backend", "text", CHART_BACKENDS),
    "vim_start_mode": Place("keyboard", "vim_start_mode", "text", VIM_START_MODES),
    "announce_level": Place("accessibility", "announce_level", "text", ANNOUNCE_LEVELS),
    "schema_version": Place("", "schema_version", "int"),
}

_NAMES = {place.path: name for name, place in TABLE.items()}
_SECTIONS = {place.path[:-1] for place in TABLE.values()}
_WINDOW_KEYS = ("x", "y", "w", "h")
_VERSION = ((), "schema_version")       # its place, as ``settingsfile.edit`` names it


@dataclass
class Report:
    """What a load has to say. ``blocked`` means that nothing will be saved."""

    errors: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    blocked: bool = False


# --- checking values ---------------------------------------------------------

_WRONG = object()
_WANTED = {"bool": "true or false", "int": "a whole number", "float": "a number",
           "text": "text in quotes"}


_LONGEST_SHOWN = 40


def _shown(value) -> str:
    if value is None:
        return "null"                          # settings.json may hold one
    try:
        text = settingsfile.format_value(value)
    except (ValueError, RecursionError):       # a date, say, or lists in lists
        try:
            text = str(value)
        except (ValueError, RecursionError):
            text = "a value too long to show"
    return text if len(text) <= _LONGEST_SHOWN else f"{text[:_LONGEST_SHOWN]}..."


def _can_be_written(text) -> bool:
    """False for a file name whose bytes are not text, which Linux allows."""
    try:
        str(text).encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _entries(number: int) -> str:
    return f"{number} {'entry' if number == 1 else 'entries'}"


def _check_plain(where: str, kind: str, value, say):
    """``value`` as the kind it must be, or ``_WRONG`` after saying so."""
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "bool" and isinstance(value, bool):
        return value
    if kind == "int" and number and isinstance(value, int):
        return value
    if kind == "float" and number:
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:                  # a whole number past any decimal
            pass
    if kind == "text" and isinstance(value, str):
        return value
    say(f"{where} needs {_WANTED[kind]}, not {_shown(value)}.")
    return _WRONG


def _check_buttons(where: str, value, say):
    if not isinstance(value, list):
        say(f"{where} needs a list of label and command.")
        return _WRONG
    good = [{key: part for key, part in entry.items()
             if isinstance(part, (str, int, float))}
            for entry in value
            if isinstance(entry, dict) and isinstance(entry.get("label"), str)
            and isinstance(entry.get("command"), str)]
    if left := len(value) - len(good):
        say(f"{where}: {_entries(left)} left out.")
    return good


def _check(name: str, value, say):
    place = TABLE[name]
    where = settingsfile.dotted(place.path)
    if place.kind == "buttons":
        return _check_buttons(where, value, say)
    if place.kind == "texts":
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            say(f"{where} needs a list of text.")
            return _WRONG
        good = [item for item in value if _can_be_written(item)]
        if left := len(value) - len(good):
            say(f"{where}: {_entries(left)} left out.")
        return good
    if place.kind == "window":
        if not isinstance(value, dict):
            say(f"{where} needs x, y, w and h.")
            return _WRONG
        sides = {key: _check_plain(f"{where}.{key}", "int", value[key], say)
                 for key in _WINDOW_KEYS if key in value}
        return {key: side for key, side in sides.items() if side is not _WRONG}
    value = _check_plain(where, place.kind, value, say)
    if value is _WRONG or not place.allowed or value in place.allowed:
        return value
    # The chart code reads its setting in any case, with any spaces around it.
    if name == "chart_backend" and value.strip().lower() in place.allowed:
        return value
    *most, last = place.allowed
    say(f"{where} cannot be {_shown(value)}: use {', '.join(most)} or {last}.")
    return _WRONG


def _build(flat: dict, say) -> Settings:
    """A Settings from values by attribute name; a wrong one keeps its default."""
    good = {name: _check(name, flat[name], say)
            for name in TABLE if name in flat and name != "schema_version"}
    return Settings(schema_version=SCHEMA_VERSION, **{
        name: value for name, value in good.items() if value is not _WRONG})


def _flatten(values: dict) -> "tuple[dict, list[str]]":
    """The file's values by attribute name, and the names of the unknown ones."""
    flat: dict = {}
    unknown: list[str] = []

    def walk(table: dict, section: tuple) -> None:
        for key, value in table.items():
            path = (*section, key)
            name = _NAMES.get(path)
            if name is not None:
                flat[name] = value
                if name == "window_geometry" and isinstance(value, dict):
                    unknown.extend(settingsfile.dotted((*path, other))
                                   for other in value if other not in _WINDOW_KEYS)
            elif isinstance(value, dict) and (value or path in _SECTIONS):
                walk(value, path)
            else:
                unknown.append(settingsfile.dotted(path))

    walk(values, ())
    return flat, unknown


# --- what changed ------------------------------------------------------------


def _values(settings) -> dict:
    return {item.name: copy.deepcopy(getattr(settings, item.name)) for item in fields(Settings)
            if item.name != "schema_version"}


def _remember(settings, like: "Settings | None" = None) -> None:
    """Note what the file says, so a save writes only what differs from it.

    The note is on the object, not one per file: two windows on one file each
    save their own changes. It is not a field, so equality does not see it.
    """
    settings._saved = _values(settings if like is None else like)


def _remember_all_but(settings, refused) -> None:
    """Note what the file says after a save that could not change ``refused``.

    Those keep the note they had, or none, so the next save tries them again.
    """
    before = getattr(settings, "_saved", None) or {}
    _remember(settings)
    saved = settings._saved
    for section, key in refused:
        name = _NAMES.get((*section, key))
        if name is not None:
            saved.pop(name, None)
            if name in before:
                saved[name] = before[name]
            continue
        name = _NAMES[section]                 # one number of the window's place
        was = (before[name] or {}).get(key) if name in before else _NOT_KNOWN
        saved[name] = {**(saved[name] or {}), key: was}


_NOT_KNOWN = object()      # noted for a value that differs from whatever it is now


def _changes(settings, saved: "dict | None") -> dict:
    """What a save must do: a place in the file, and its new value or ``REMOVE``.

    ``saved`` is the note of what the file says. With none, as for a Settings
    built in code or a file that is gone, all of it counts as changed.
    """
    defaults = Settings()
    changes: dict = {}
    for name, now in _values(settings).items():
        place = TABLE[name]
        known = saved is not None and name in saved
        if known and saved[name] == now:
            continue
        if place.kind == "window":
            now, before = now or {}, (saved[name] or {}) if known else {}
            for key in _WINDOW_KEYS:
                if not known or now.get(key) != before.get(key):
                    changes[place.path, key] = now.get(key, REMOVE)
            continue
        if now is None or now == getattr(defaults, name):
            now = REMOVE
        elif place.kind == "float":
            now = float(now)
        changes[place.path[:-1], place.key] = now
    return changes


# --- the file ----------------------------------------------------------------


def settings_path() -> Path:
    """Where the settings are, or will be. The one place that names the file.

    Windows has had two settings folders, with and without ``platformdirs``, so
    both are looked in. An old ``settings.json`` picks the folder its TOML file
    goes in.
    """
    folders = [Path(folder) for folder in rt.config_dir_candidates()]
    for name in ("settings.toml", "settings.json"):
        for folder in folders:
            if os.path.exists(folder / name):
                return folder / "settings.toml"
    return folders[0] / "settings.toml"


#: Files that must not be saved to: the resolved path, then why, and the
#: sentence a save answers with. Why is damaged, unreadable or not_converted.
_blocks: dict = {}


def _resolved(path) -> str:
    return os.path.normcase(os.path.realpath(path))


def _block(path, reason: str, sentence: str) -> None:
    _blocks[_resolved(path)] = (reason, sentence)


def _fresh_text() -> str:
    return f"{HEADER}\n" + settingsfile.dumps({"schema_version": SCHEMA_VERSION})


# --- loading -----------------------------------------------------------------

#: Upgrades from version 13 on, by the version they lead to. Each changes the
#: values by attribute name in place. Older steps are for settings.json only.
_TOML_STEPS: dict = {}


def _problem(path: Path, found) -> str:
    """The first sentence about a file that cannot be used."""
    if found.status == "unreadable":
        return f"Settings not read: {path.name} could not be opened."
    if found.reason == settingsfile.NOT_UTF8:
        return f"Settings damaged: {path.name} is {found.reason}."
    line = f"line {found.line} of " if found.line else ""
    return f"Settings damaged: {line}{path.name}."


def _copy_sentence(path: Path) -> str:
    kept, _reason = settingsfile.keep_copy(path)
    return f"A copy is kept as {kept.name}." if kept else "No copy could be made."


def _from_toml(values: dict, name: str, report: Report) -> Settings:
    flat, unknown = _flatten(values)
    version = flat.get("schema_version", SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int):
        _check("schema_version", version, report.errors.append)
        version = SCHEMA_VERSION
    before = None
    if version < SCHEMA_VERSION:
        before = _build(flat, lambda _sentence: None)
        flat = copy.deepcopy(flat)
        for step in range(max(version, 12) + 1, SCHEMA_VERSION + 1):
            if step in _TOML_STEPS:
                _TOML_STEPS[step](flat)
    settings = _build(flat, report.errors.append)
    _remember(settings, before)
    if version > SCHEMA_VERSION:
        settings.schema_version = version
        report.notes.append(f"{name} is from a newer abax. "
                            "Settings this version does not know are kept.")
    if unknown:
        report.notes.append(f"Unknown settings kept: {', '.join(unknown)}.")
    return settings


def _load_toml(path: Path, start_over: str) -> "tuple[Settings, Report]":
    _blocks.pop(_resolved(path), None)
    found, report = settingsfile.read(path), Report()
    if found.status == "ok":
        return _from_toml(found.values, path.name, report), report
    if found.status == "damaged":
        report.errors.append(
            f"{_problem(path, found)} {_copy_sentence(path)} Defaults are in use and "
            f"changes are not saved. To start over, use {start_over}.")
        _block(path, "damaged", f"Settings not saved: {path.name} is damaged.")
    elif found.status == "unreadable":
        report.errors.append(f"{_problem(path, found)} "
                             "Defaults are in use and changes are not saved.")
        _block(path, "unreadable", f"Settings not saved: {path.name} could not be opened.")
    report.blocked = bool(report.errors)
    settings = Settings()
    _remember(settings)
    return settings, report


def load_settings_report(path=None, start_over: str = "Start fresh settings"
                         ) -> "tuple[Settings, Report]":
    """The settings, and what there is to say about them. Never raises.

    With no path it is the user's own file, and an old ``settings.json`` is
    converted. A path is always TOML and nothing is converted. ``start_over`` is
    what the caller's screen calls the command that replaces a damaged file.
    """
    if path is not None:
        return _load_toml(Path(path), start_over)
    target = settings_path()
    source = target.with_name("settings.json")
    # Read, not only looked for: a file that is there is never converted over.
    if os.path.exists(source) and settingsfile.read(target).status == "missing":
        return convert_json(source, target)
    return _load_toml(target, start_over)


def load_settings(path=None) -> Settings:
    """``load_settings_report`` without the report."""
    return load_settings_report(path)[0]


def read_json(path: Path) -> "tuple[str, dict | None]":
    """A settings.json as one of: ok, unreadable, damaged, version."""
    try:
        with open(path, "rb") as file:
            data = file.read()
    except OSError:
        return "unreadable", None
    try:
        values = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return "damaged", None
    if not isinstance(values, dict):
        return "damaged", None
    version = values.get("schema_version", 0)
    if isinstance(version, bool) or not isinstance(version, int):
        return "version", None
    return "ok", _migrate_settings(values)


def convert_json(json_path, toml_path) -> "tuple[Settings, Report]":
    """Write the settings of a settings.json as TOML, and return them.

    The JSON file is only read: abax 0.1.21 still runs from it. The new file is
    read back and compared before it gets its name.
    """
    json_path, toml_path = Path(json_path), Path(toml_path)
    _blocks.pop(_resolved(toml_path), None)
    old, new, report = json_path.name, toml_path.name, Report()
    status, flat = read_json(json_path)
    settings = _build(flat or {}, report.errors.append)
    _remember(settings)
    if status == "ok":
        tree: dict = {}
        for (section, key), value in _changes(settings, None).items():
            if value is not REMOVE:
                table = tree
                for part in section:
                    table = table.setdefault(part, {})
                table[key] = value

        def reads_back(path) -> bool:
            found, check = settingsfile.read(path), Report()
            return (found.status == "ok"
                    and _from_toml(found.values, new, check) == settings
                    and check == Report())

        try:
            text = f"{HEADER}\n" + settingsfile.dumps({"schema_version": SCHEMA_VERSION, **tree})
            os.makedirs(toml_path.parent, exist_ok=True)
            settingsfile.write_atomic(toml_path, text, check=reads_back)
            report.notes.append(f"Settings are now in {new}.")
        except (settingsfile.CheckFailed, OSError, ValueError):
            report.errors.insert(0, f"Settings not converted: {new} could not be checked. "
                                    f"Still using {old}; changes are not saved.")
            report.blocked = True
            _block(toml_path, "not_converted", f"Settings not saved: {old} was not converted.")
    elif status == "unreadable":
        report.errors.append(f"Settings not read: {old} could not be opened. "
                             "Defaults are in use and changes are not saved.")
        report.blocked = True
        _block(toml_path, "unreadable", f"Settings not saved: {old} could not be opened.")
    elif status == "damaged":
        report.errors.append(f"Settings damaged: {old}. {_copy_sentence(json_path)} "
                             "Defaults are in use.")
    else:
        report.errors.append(f"{old} has a version abax cannot read. Defaults are in use.")
    return settings, report


def peek_settings(path=None) -> "tuple[Settings, list[str]]":
    """The settings and their problems, for looking only.

    Writes, copies, converts and blocks nothing.
    """
    target = settings_path() if path is None else Path(path)
    source, report = target.with_name("settings.json"), Report()
    found = settingsfile.read(target)
    if path is None and found.status == "missing" and os.path.exists(source):
        status, flat = read_json(source)
        if status != "ok":
            report.errors.append({
                "unreadable": f"Settings not read: {source.name} could not be opened.",
                "damaged": f"Settings damaged: {source.name}.",
                "version": f"{source.name} has a version abax cannot read."}[status])
        return _build(flat or {}, report.errors.append), report.errors
    if found.status in ("damaged", "unreadable"):
        report.errors.append(_problem(target, found))
    return _from_toml(found.values, target.name, report), report.errors


# --- saving ------------------------------------------------------------------


def _leave_out_names(changes: dict) -> "list[str]":
    """Take file names that cannot be written out of ``changes``, and say so."""
    place = TABLE["recent_files"]
    where = place.path[:-1], place.key
    names = changes.get(where)
    if not isinstance(names, list):
        return []
    good = [name for name in names if _can_be_written(name)]
    left = len(names) - len(good)
    if not left:
        return []
    changes[where] = good or REMOVE
    return [f"Settings not saved in full: {left} recent file name{'s' * (left > 1)} "
            "cannot be written."]


def _edit(text: str, changes: dict) -> "tuple[str, dict]":
    """``text`` with the changes it allows, and why it refused each of the others."""
    try:
        return settingsfile.edit(text, changes), {}
    except settingsfile.EditRefused:
        refused = {}
    for place, value in changes.items():
        try:
            text = settingsfile.edit(text, {place: value})
        except settingsfile.EditRefused as exc:
            refused[place] = str(exc)
    return text, refused


def save_settings(settings, path=None) -> "list[str]":
    """Save what changed since the load. Never raises.

    Returns the problems as sentences to show: none when it worked, or when
    there was nothing to save. One line that cannot be changed, or one file name
    that cannot be written, does not stop the rest.
    """
    target = settings_path() if path is None else Path(path)
    failed = f"Settings not saved: {target.name}"
    try:
        changes = _changes(settings, getattr(settings, "_saved", None))
        if not changes:
            return []
        if block := _blocks.get(_resolved(target)):
            return [block[1]]
        found = settingsfile.read(target)
        if found.status == "damaged":
            settingsfile.keep_copy(target)
            _block(target, "damaged", f"{failed} is damaged.")
            return [f"{failed} is damaged."]
        if found.status == "unreadable":
            return [f"{failed} could not be opened."]
        if found.status == "missing":          # it has nothing yet, so it gets it all
            text, changes = _fresh_text(), _changes(settings, None)
        problems = _leave_out_names(changes)
        if found.status == "ok":
            text = found.text
            version = found.values.get("schema_version", 0)
            if isinstance(version, int) and not isinstance(version, bool) \
                    and version < SCHEMA_VERSION:
                changes = {_VERSION: SCHEMA_VERSION, **changes}
        new, refused = _edit(text, changes)
        if changes.keys() <= {*refused, _VERSION}:
            new = text                         # nothing but the version: leave it alone
        if new != found.text or found.status == "missing":
            os.makedirs(target.parent, exist_ok=True)
            settingsfile.write_atomic(target, new)
        _remember_all_but(settings, refused)
        for why in refused.values():           # the first is enough to act on
            return [f"{failed} has a line abax cannot change safely. {why}", *problems]
        return problems
    except OSError:
        return [f"{failed} could not be written."]
    except (ValueError, TypeError, RecursionError):
        return ["Settings not saved: a value holds text that cannot be written."]


def start_fresh(settings, path=None, keep_session: bool = True) -> "tuple[bool, str]":
    """Replace a damaged settings file with a new one. Says what it did.

    Returns whether all is well, and the sentence to show. With ``keep_session``
    the next save writes what this session has changed from the defaults;
    without it, only what is changed from now on.
    """
    target = settings_path() if path is None else Path(path)
    reason, _sentence = _blocks.get(_resolved(target), (None, ""))
    if reason == "unreadable":
        return False, "Settings file cannot be opened. Nothing was changed."
    if reason == "not_converted":
        return False, "Settings were not converted. Nothing was changed."
    if reason is not None and settingsfile.read(target).status == "ok":
        reason = None                          # repaired by hand since: leave it be
        del _blocks[_resolved(target)]
    if reason is None:
        return True, "Settings are fine. Nothing to do."
    kept, _why = settingsfile.keep_copy(target)
    if kept is None and not os.path.exists(target):
        kept = next(iter(reversed(settingsfile.copies(target))), None)
    if kept is None:
        return False, "Settings not started fresh: no copy could be made."
    try:
        settingsfile.write_atomic(target, _fresh_text())
    except OSError:
        return False, f"Settings not started fresh: {target.name} could not be written."
    del _blocks[_resolved(target)]
    if settings is not None:
        _remember(settings, Settings() if keep_session else None)
    return True, f"Settings started fresh. The damaged file is kept as {kept.name}."
