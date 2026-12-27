"""Settings struct + JSON persistence (msgspec when available, stdlib fallback).

Behaves identically with either backend, per the spec. Schema versioning uses
lazy migration: migrate on read, write back so later reads are free.
"""

from __future__ import annotations

from pathlib import Path

from ._runtime import _HAS_MSGSPEC, read_text_utf8, write_text_utf8

SCHEMA_VERSION = 11

# Accepted values, the default first. A value outside the list (from a newer
# abax, or a hand edit) behaves as the default.
VIM_START_MODES = ("insert", "normal")
ANNOUNCE_LEVELS = ("all", "errors", "none")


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
    return data


def startup_theme(settings) -> str:
    """The theme name to launch with.

    ``high_contrast`` wins over ``theme`` and leaves it alone, so turning the
    setting off brings the user's own theme back.
    """
    return "high_contrast" if settings.high_contrast else settings.theme


if _HAS_MSGSPEC:
    import msgspec

    class Settings(msgspec.Struct, kw_only=True):
        theme: str = "galaxy"
        vim_mode: bool = True
        tui_theme: str = "galaxy"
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
        # Periodic autosave of settings.json: whether it runs, and how often.
        autosave_enabled: bool = True
        autosave_interval: int = 30  # seconds
        recent_files: list = []
        window_geometry: dict = {}
        fm_buttons: list = []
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

    _encoder = msgspec.json.Encoder()
    _decoder = msgspec.json.Decoder(Settings)

    def load_settings(path: Path) -> Settings:
        try:
            raw = Path(path).read_bytes()
        except Exception:
            return Settings()
        # A UTF-8 BOM is not valid JSON, so an editor that adds one (VS Code's
        # "UTF-8 with BOM", PowerShell 5.1 redirection) would otherwise send the
        # decode straight to the except below and silently reset the user's
        # settings. The stdlib branch handles this via the utf-8-sig codec; the
        # two back ends read the same file and must agree.
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        try:
            # Decode to a dict first so schema migrations (field renames /
            # value remaps, e.g. obsidian -> galaxy) run before the struct is
            # built; unknown/removed keys are ignored by the struct conversion.
            data = msgspec.json.decode(raw)
            if isinstance(data, dict):
                return msgspec.convert(_migrate_settings(data), Settings)
            return _decoder.decode(raw)
        except Exception:
            return Settings()

    def save_settings(s: "Settings", path: Path) -> None:
        Path(path).write_bytes(_encoder.encode(s))

else:
    import json
    from dataclasses import asdict, dataclass, field

    @dataclass
    class Settings:  # type: ignore[no-redef]
        theme: str = "galaxy"
        vim_mode: bool = True
        tui_theme: str = "galaxy"
        zoom: float = 1.0
        dyslexic_font: bool = False
        calc_model: str = ""
        calc_style: str = "image"
        calc_degrees: bool = False
        last_sheet: int = 0
        last_cell: str = ""
        code_consent: bool = False
        # See the msgspec branch above for the meaning of code_isolation.
        code_isolation: str = "isolated"
        faceplate_assets_dir: str = ""
        show_toolbar: bool = True
        # Periodic autosave of settings.json: whether it runs, and how often.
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
        # See the msgspec branch above for the meaning of the next three.
        chart_backend: str = "auto"
        vim_start_mode: str = "insert"
        announce_level: str = "all"
        schema_version: int = SCHEMA_VERSION

    # settings.json is UTF-8, always — never the platform locale. The two back
    # ends write the same file to the same path and users do swap between them
    # (msgspec ships in the 'thin'/'all' extras; a bare install and the portable
    # abax.pyz run this branch), and msgspec's JSON is UTF-8 with non-ASCII left
    # raw. Reading that back through, say, cp1252 corrupts every accented theme
    # name and recent-file path *without raising* — and load_settings keeps the
    # mangled value because it is still structurally valid. So: explicit here.
    #
    # The write side keeps json.dumps' ensure_ascii=True default, so this branch
    # still emits pure ASCII (ø) where msgspec emits raw UTF-8. That is a
    # deliberate divergence, not an oversight: byte-identical files are not
    # achievable anyway (msgspec's encoder is compact, this one indents), while
    # an ASCII-only file is decoded correctly by *every* reader — including the
    # locale-dependent loader in already-released abax builds, which a user can
    # still land on by downgrading or reaching for an older abax.pyz. Mutual
    # readability is the contract; the encoding= on read is what delivers it.
    #
    # Read as utf-8-sig, write as utf-8 — via _runtime's read_text_utf8 /
    # write_text_utf8 rather than a pair of constants spelled out here. The -sig
    # codec strips a UTF-8 BOM when one is present and is plain utf-8 when it is
    # not, so a settings.json saved by an editor that adds a BOM (VS Code's
    # "UTF-8 with BOM", PowerShell 5.1 redirection) still loads instead of
    # silently resetting to defaults. We never write one. The msgspec branch
    # strips the same three bytes for the same reason — the two back ends
    # diverging on encoding is what caused this bug in the first place, so they
    # do not get to diverge on the BOM either.
    #
    # This module is where the drift happened, so this module does not get to
    # keep its own copy of the answer. _runtime owns the spelling now; it is
    # dependency-free (imported unconditionally at the top of this file, so the
    # no-msgspec fallback here still needs nothing but the stdlib), and reusing
    # it is what keeps the ~40 hand-written call sites from disagreeing again.

    def load_settings(path: Path) -> "Settings":
        try:
            data = json.loads(read_text_utf8(path))
            data = _migrate_settings(data)
            return Settings(
                **{k: v for k, v in data.items() if k in Settings.__dataclass_fields__}
            )
        except Exception:
            return Settings()

    def save_settings(s: "Settings", path: Path) -> None:
        write_text_utf8(path, json.dumps(asdict(s), indent=2))
