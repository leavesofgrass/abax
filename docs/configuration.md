# Configuration

abax is configured through a single settings file in TOML, a handful of environment variables, and a set of platform-correct runtime directories that hold its config, data, cache, and logs. Almost nothing needs configuring to get started — the defaults are sensible and every optional feature degrades gracefully when its dependency is absent — but this page documents every knob: where settings live, what each field does, the environment variables, the theme presets, the on-demand OpenDyslexic font, and pandoc detection for equation rendering.

## Settings file

Settings are stored as TOML in `settings.toml`, in abax's config directory (see [Runtime directories](#runtime-directories) below). The GUI and the TUI load it at startup and write it back when you change a setting.

- The file holds only the settings that differ from the defaults. A new file may hold little more than the version number.
- A save changes only the lines of the settings that changed. Your comments, and settings this version of abax does not know, are kept.
- A value of the wrong kind is reported, and the default is used for that setting. Its line stays in the file, and is reported at each start, until you correct or remove it, or choose a value other than the default.
- If the file is missing, abax uses the defaults. Removing a line returns that setting to its default.

The settings schema is versioned, and an older file is upgraded when it is read.

To find the file, run `abax --deps` and look for the config directory. On Windows abax also looks for an existing settings file in both `%LOCALAPPDATA%\abax` and `%APPDATA%\abax`.

### Example file

```toml
# abax settings. Only values that differ from the defaults are stored.
# Remove a line to return to the default. Unknown settings are kept.

schema_version = 12

[display]
theme = "galaxy"
zoom = 1.25

[keyboard]
vim_mode = false

[accessibility]
announce_level = "errors"

[autosave]
interval_secs = 60

[file_manager]
buttons = [{label = "Git status", command = "git status"}]
```

Write a list, such as `buttons` or `recent_files`, on one line. abax reads a value that runs over several lines, but cannot change it. It says so, and saves your other changes.

### Settings fields

The headings below are the sections of the file. `schema_version` sits at the top, above the first section. abax manages it; the current value is `12`.

#### Section `[display]`

| Name | Default | Meaning |
|------|---------|---------|
| `theme` | `"onyx"` | GUI theme preset (see [Themes](#themes)). |
| `terminal_theme` | `"onyx"` | TUI color theme. |
| `zoom` | `1.0` | GUI zoom factor. |
| `dyslexic_font` | `false` | Use the OpenDyslexic font across the GUI (see [OpenDyslexic font](#opendyslexic-font)). |
| `high_contrast` | `false` | High-contrast mode. The window uses the `high_contrast` theme, and your saved `theme` is kept for when you turn this off. |
| `chart_backend` | `"auto"` | How embedded charts (**Insert → Embedded chart (on sheet)…**) render in the GUI: `auto` = matplotlib when it is installed, else the built-in pure-stdlib SVG renderer; `svg` = always the built-in renderer; `matplotlib` = matplotlib, falling back to SVG (with a status-bar hint) when it isn't installed. Both backends draw the same data. Set it from **Preferences → Appearance → Embedded charts**. |

#### Section `[keyboard]`

| Name | Default | Meaning |
|------|---------|---------|
| `vim_mode` | `true` | Vim-style keys. In the window this adds Normal and Visual modes to the ordinary Insert mode. `Esc` goes to Normal and `i` returns to Insert. |
| `vim_start_mode` | `"insert"` | The mode the window starts in when `vim_mode` is on: `insert` (typing edits the cell) or `normal` (letters are commands). Read at launch. |

#### Section `[accessibility]`

| Name | Default | Meaning |
|------|---------|---------|
| `announce_level` | `"all"` | How much the window announces to a screen reader: `all`, `errors` (errors and mode changes only) or `none`. *Read status* works at every level. |
| `speak_on_move` | `false` | Speak the active cell aloud on cursor move (GUI and TUI); needs the `tts` extra. |
| `terminal_screen_reader` | `false` | Single-line, reader-friendly TUI rendering for screen readers. |

#### Section `[calculator]`

| Name | Default | Meaning |
|------|---------|---------|
| `model` | `""` | Last-used calculator model key (for example `16c`, `15c`, `ti83`, `alg`); restored on launch. Empty = default (HP-16C). |
| `style` | `"image"` | Last-used HP faceplate style (`image` or `vector`). |
| `degrees` | `false` | Calculator Deg/Rad mode, restored on launch. |
| `faceplate_assets_dir` | `""` | Folder of calculator faceplate artwork (see [Faceplate assets](#faceplate-assets)). |

#### Section `[calculation]`

| Name | Default | Meaning |
|------|---------|---------|
| `iterative` | `false` | Resolve circular references by capped fixed-point iteration instead of surfacing `#CIRC!` (off by default, like Excel). |
| `max_iterations` | `100` | Maximum iterations for iterative calculation (when `iterative` is on). |
| `max_change` | `0.001` | Convergence tolerance: iteration stops once the largest cell change falls below this. |

#### Section `[code]`

| Name | Default | Meaning |
|------|---------|---------|
| `consent` | `false` | Whether you've consented to run untrusted code (console, terminal, scripts, macros). Set back to `false` to be prompted again. |
| `isolation` | `"isolated"` | How code execution is isolated: `off` (in-process, no worker or limits), `restricted` (the out-of-process, resource-limited worker **plus** an AST allowlist applied to your code that blocks OS, filesystem and network access. It is a language-level block, not an OS boundary; it sits between `off` and `isolated` in the cycle; the optional `restricted` extra adds RestrictedPython compile-time guards), `isolated` (out-of-process worker and resource limits), or `strict` (also OS-confine filesystem and network). Cycle it from the command palette; see [Macros & scripting](macros-and-scripting.md). |

#### Section `[features]`

| Name | Default | Meaning |
|------|---------|---------|
| `plugins` | `false` | Whether third-party UDF/format plugins (entry points) may load. Off by default, since loading runs third-party code with full privileges. |
| `live_data` | `false` | Whether the `REST`/`WEBSOCKET` live-data formulas may open network connections. Off by default so a workbook opened from disk can never phone home; enable via **Tools → Enable live data** or TUI `:live on`. URLs are limited to http/https/ws/wss. |
| `external_refs` | `false` | Whether closed-workbook external references (`=[Book.abax]Sheet1!A1`) may read other workbook files. Off by default so an opened file never pulls in others on its own; enable via **Tools → Enable external references** or TUI `:extern on`. Paths resolve relative to the open workbook's folder; only `.abax`/`.json` load. |
| `windowed_store_capacity` | `0` | Bounds resident cells **per sheet**, spilling the rest to a private temp file. Three-way: **`0` (default) = Auto** — when a file is opened, only sheets with **≥ 100,000 populated cells** are windowed (at 50,000 resident cells), so small workbooks are untouched; **a positive value** windows *every* sheet at that capacity; **`-1` = never**. A **memory ↔ latency trade-off** that matters for very large data imports (lots of literal cells — ~48% steady-state saving measured on a 125k-cell sheet); formula-heavy sheets see little benefit (the value cache and key index stay resident). Dependency chains evaluate correctly at **any** capacity (up to ~10,000 cells deep — the engine's recursion headroom, independent of this setting). Opening a native `.abax`/`.json` file applies the policy **during the load**: cells stream straight into the windowed store (spilling past-capacity cells as they arrive), so a huge file never materializes fully in memory first — peak usage tracks the parsed file plus the resident window instead of the whole workbook (measured on a 150k-cell file: below even a plain un-windowed load, where the old load-then-migrate path briefly exceeded it). Other formats (CSV, Excel, …) still load into the plain store and then migrate, and changing the capacity on an already-open workbook re-homes its cells likewise — those paths briefly cost extra memory (~1.5× while cells move); the savings are the steady state after it. Undo/redo restore snapshots under the same policy, so a windowed workbook stays on the bounded store across a Ctrl+Z instead of rehydrating into RAM. Set it from **Preferences → System → Performance** (or by hand in `settings.toml`). |

#### Section `[gui]`

| Name | Default | Meaning |
|------|---------|---------|
| `toolbar` | `true` | Show the GUI toolbar. |
| `window` | none | Saved GUI window position and size: `x`, `y`, `w` and `h`. |

#### Section `[autosave]`

| Name | Default | Meaning |
|------|---------|---------|
| `enabled` | `true` | Whether the GUI periodically saves the settings. |
| `interval_secs` | `30` | Seconds between those saves (when enabled). More than a day counts as a day. |

#### Section `[session]`

| Name | Default | Meaning |
|------|---------|---------|
| `last_sheet` | `0` | Active sheet index, restored on launch. |
| `last_cell` | `""` | Cursor cell (A1), restored on launch. |
| `recent_files` | `[]` | Recently opened file paths. |

#### Section `[file_manager]`

| Name | Default | Meaning |
|------|---------|---------|
| `buttons` | `[]` | Your custom file-manager command buttons. Each has a `label` and a `command`; see [File manager](file-manager.md). |

#### Section `[dependencies]`

| Name | Default | Meaning |
|------|---------|---------|
| `auto_install` | `true` | Auto-install optional dependencies (and show the first-run chooser); see [Auto-install](#auto-install). Set `false` to opt out. |
| `prompted` | `false` | Whether the first-run optional-feature chooser has been shown. Set back to `false` to be asked again. |

### Editing the file

You can edit `settings.toml` by hand while abax is closed, but you rarely need to. The **Preferences** dialog (Edit → Preferences…, `Ctrl+,`) is the central place for the common settings, grouped into **Appearance** (GUI and TUI theme, font, zoom, toolbar, vim keys), **Accessibility** (high contrast, speaking the active cell, announcements, the screen-reader TUI), **Calculator** (default model, faceplate style, angle mode, faceplate folder), and **System** (autosave, code-execution consent and isolation, optional-dependency install). Changes made there are saved and applied without a manual edit.

### A damaged settings file

If `settings.toml` is damaged, abax says so and names the line when it can. A file that is not UTF-8 text counts as damaged too. abax keeps a copy as `settings.toml.bad`. It then uses the defaults and does not save over your file, so your changes are not saved until you act.

You have two choices:

- Repair the file by hand, then start abax again.
- Run **Start fresh settings** from the command palette in the window, or `:settings-fresh` in the terminal. The damaged file is kept as a copy, and a new settings file takes its place.

In the window, what you changed since starting is saved into the new file. In the terminal, only what you change afterward is saved.

If the file cannot be opened at all, abax uses the defaults, saves nothing and leaves the file alone.

`abax doctor` checks the settings file, warns about values of the wrong kind, and lists the damaged copies. It only looks; it changes nothing.

### Moving from `settings.json`

abax 0.1.21 and earlier kept settings in `settings.json`. The first time a newer abax starts and finds `settings.json` but no `settings.toml`, it writes `settings.toml` from it, in the same folder, and tells you.

- `settings.json` is left as it was. abax does not change or remove it.
- A saved theme of `galaxy`, the old default, becomes `onyx` during this conversion, in the window and the terminal. You can choose Galaxy again afterward, and it stays.
- If `settings.json` is damaged, abax keeps a copy as `settings.json.bad` and uses the defaults.
- If the new file cannot be checked after writing, abax keeps using `settings.json` and saves no changes.

### Going back to 0.1.21

abax 0.1.21 still starts from `settings.json`. It does not read `settings.toml`, so it does not see changes made after the conversion.

The newer abax reads `settings.toml` from then on, so it does not see changes made in 0.1.21 either. To convert `settings.json` again, move `settings.toml` somewhere else before starting the newer abax.

## Startup script (`init.py`)

For power users, abax runs an optional Python script at `CONFIG_DIR/init.py`
(e.g. `~/.config/abax/init.py`) when the GUI or TUI starts. It's your own
trusted config — like a `.vimrc` or `.pythonrc`, executed with your privileges —
and it receives an `abax` facade for **rebinding keys**, **adding macro-menu
entries**, and **registering custom formula functions**:

```python
# ~/.config/abax/init.py

def to_top(ed):
    ed.row = 0
    ed._reclamp()

# Rebind a key (rebinds override the built-in bindings). Works in every TUI
# mode: "normal", "insert", "command", "rpn", "visual", "browser".
abax.bind_key("normal", "K", to_top, desc="jump to top")
abax.bind_key("insert", "ctrl+w", lambda ed: ed.delete_word(), desc="del word")

# Register a named entry for the macro menu / palette.
abax.register_macro_menu("Uppercase cell", lambda ed: ed.sheet.set_cell(
    ed.row, ed.col, ed.sheet.get_raw(ed.row, ed.col).upper()))

# Register a custom formula function — usable in cells as =DOUBLE(A1).
def double(args):
    return (args[0] or 0) * 2
abax.register_function("DOUBLE", double)
# kind="lazy" receives unevaluated argument nodes (control-flow functions);
# kind="context" receives (arg_nodes, ctx) like ROW/OFFSET. A user function
# may deliberately shadow a built-in of the same name.
```

Bare keys are matched as the literal keystroke, so case matters (`"K"` ≠ `"k"`).
Modifier chords are **normalized**, so `"Ctrl+S"`, `"ctrl+s"` and `"C-s"` all
name the same binding. Rebinds fire in whichever `mode` you registered them for
(the six modes above); in `insert` and `command` mode only non-printable chords
like `ctrl+w` are intercepted, so ordinary typing is never captured. Run
`:map` in the TUI to list all your rebinds, or `:map <mode>` for one mode.

The `action` is called with the editor. A broken `init.py` never blocks
startup — the error is captured and surfaced in the status line, and abax
carries on with its defaults. This is **not** the sandboxed code-execution path
(console/macros); it is your own config, trusted by design.

## Runtime directories

abax never hardcodes paths. It resolves four OS-appropriate directories at startup and creates them if needed. When the `platformdirs` package (from the `fast-io` extra) is installed it uses that; otherwise a built-in fallback mirrors the same logic.

| Directory | Holds |
|-----------|-------|
| **CONFIG** | `settings.toml`, the `macros/` folder for auto-discovered macros. |
| **DATA** | Persistent application data — an `exchange/` subfolder for the generic JSON interchange format, and `crash.log` (a stack dump written on a native / Qt crash). |
| **CACHE** | Downloaded assets — the OpenDyslexic font (`fonts/`). |
| **LOG** | Log files. |

Typical locations per platform:

| Platform | CONFIG | DATA | CACHE | LOG |
|----------|--------|------|-------|-----|
| Windows | `%LOCALAPPDATA%\abax` (`%APPDATA%\abax` without `platformdirs`) | `%LOCALAPPDATA%\abax` | `%LOCALAPPDATA%\abax\Cache` | `%LOCALAPPDATA%\abax\Logs` |
| macOS | `~/Library/Application Support/abax` | same as config | `~/Library/Caches/abax` | `~/Library/Logs/abax` |
| Linux | `$XDG_CONFIG_HOME/abax` (`~/.config/abax`) | `$XDG_DATA_HOME/abax` (`~/.local/share/abax`) | `$XDG_CACHE_HOME/abax` (`~/.cache/abax`) | `…/abax/logs` |

To see the exact paths on your machine, run:

```bash
abax --deps
```

It prints the config, data, cache, and log directories at the bottom of the report (see [cli.md](cli.md)).

## Environment variables

### `ABAX_QT_BINDING`

Forces which Qt binding the GUI uses. abax prefers **PySide6** (LGPL) and falls back to **PyQt6**; no GUI code branches on the binding, so the app runs identically on either. Set this to override the default order:

```bash
ABAX_QT_BINDING=PyQt6 abax gui
```

Only `PyQt6` is treated specially: setting it forces the PyQt6 path even when PySide6 is installed. Any other value (or leaving it unset) keeps the default PySide6-then-PyQt6 order. This is mainly useful for testing both bindings. See [getting-started.md](getting-started.md) for installing each one.

### `ABAX_FACEPLATE_DIR`

Points at a **faceplate-assets root** — a directory that holds per-model subfolders of calculator faceplate artwork used by the GUI's photographic faceplate for the built-in RPN calculator. Each model subfolder must contain a `background.png` and at least one `.kml` layout file.

```bash
# Point at a local checkout's voyager assets
export ABAX_FACEPLATE_DIR=/path/to/qrpn-voyager/qrpn/assets/voyager
abax gui
```

See [Faceplate assets](#faceplate-assets) for the full resolution order. abax **bundles no artwork** and never copies these files — it only reads them in place.

### `PANDOC`

Points at a pandoc executable for rich equation rendering. See [Pandoc](#pandoc-for-equations) below.

### `ABAX_NO_AUTOINSTALL`

Set to any non-empty value to disable optional-dependency installs entirely — the first-run chooser won't appear and abax won't run `pip` (equivalent to `auto_install = false` under `[dependencies]` in `settings.toml`). See [Auto-install](#auto-install).

## Auto-install

abax's core is pure stdlib and every heavier capability is an *optional* package with a graceful fallback — **abax installs nothing on its own.** On **first GUI launch** it shows a **chooser** that explains each optional feature group; **nothing is selected by default** — you pick only what you want. Two presets make choosing a whole set one click: **Thin** (the lean everyday conveniences) and **All** (everything abax can use). Your selection is fetched in a background daemon thread (best-effort, non-blocking) and the fact that you were asked is remembered (`prompted` under `[dependencies]`), so the chooser doesn't reappear on its own. In the TUI/headless there's no dialog: a one-time notice points you at `abax deps` (install everything) or `pip install abax[…]` (specific extras).

- **Best-effort and non-blocking.** Startup and the UI never wait on `pip`. If pip is unavailable, you're offline, or a build fails, abax silently keeps using its pure-Python fallbacks.
- **Once per machine.** A marker file per package (under the cache directory's `autodeps/` folder) means a slow or failing install is not retried on every launch.
- **Opt in, and revocable.** Nothing installs unless you choose it. `auto_install = false` under `[dependencies]` (Preferences → System) or `ABAX_NO_AUTOINSTALL=1` disables installs entirely.
- The **Qt GUI binding** (PySide6/PyQt6) is *not* auto-installed — you need it to launch the GUI in the first place, so install it explicitly with `pip install abax[gui]`.

Add more any time: **Tools → Install optional features** or **Preferences → System → Manage optional features…** re-open the chooser; `abax deps` installs everything from the command line, synchronously; and `abax --deps` reports the install state and how many optional packages are present.

## Themes

The GUI ships thirteen theme presets in `abax/gui/theming.py`; the TUI has its own set in `abax/tui/themes.py`. Set `theme` (GUI) or `terminal_theme` (TUI) under `[display]` in `settings.toml`, or switch from within the app. An unknown name falls back to the default, `onyx`.

GUI presets:

| Preset | Style |
|--------|-------|
| `onyx` | Default dark theme (light gray on black). |
| `galaxy` | Dark theme (purple on black). |
| `light` | Light theme. |
| `high_contrast` | High-contrast theme. |
| `nord` | Nord palette. |
| `dark_one` | Atom One Dark style. |
| `solarized` | Solarized. |
| `crt_green` | Green phosphor CRT. |
| `crt_amber` | Amber phosphor CRT. |
| `dracula` | Dracula palette. |
| `tokyo_night` | Tokyo Night palette. |
| `gruvbox_dark` | Gruvbox Dark palette. |
| `monokai` | Monokai palette. |

TUI themes: `onyx` (the default), `galaxy`, `mono`, `hacker`, `phosphor`, `solarized`, `nord`, `dark_one`, `crt_green` and `crt_amber`.

The GUI renders any preset through a token-based stylesheet, and the GUI theming module can also import themes from an Obsidian CSS snippet or a Zed JSON theme. The TUI maps each theme to the nearest terminal colors (256 colors, or 8).

## OpenDyslexic font

abax can use the **OpenDyslexic** typeface (SIL OFL 1.1), a free, openly licensed font designed to ease reading for people with dyslexia. When enabled it applies **across the UI** — menus and dialogs, the grid cells, and the Python console / terminal — while the calculator's LCD and the painted faceplates keep their own display fonts. The binaries are **not bundled**: when you enable the dyslexic font (`dyslexic_font` under `[display]`, toggled in the GUI), abax downloads the Regular and Bold `.otf` files from the upstream GitHub repository (pinned to a fixed commit) into its cache directory (`CACHE/fonts/`) on first use.

The fetch is best-effort and offline-safe — any network or file error is logged and swallowed, so toggling the font on without a connection simply leaves it unavailable rather than raising an error. Once cached, the font is reused with no further network access.

## Faceplate assets

The GUI's built-in RPN calculator can render a photographic faceplate (background image + key overlays + a `.kml` layout per calculator model). abax distributes **none** of this artwork; it reads asset files you supply. A faceplate is considered usable when its model folder contains a `background.png` and at least one `*.kml` layout file.

abax looks for a model's assets in this order and uses the first usable match:

1. The `faceplate_assets_dir` setting under `[calculator]`, if set (the assets-root folder).
2. The `ABAX_FACEPLATE_DIR` environment variable (also an assets-root folder).
3. A local `qrpn-voyager/` or `qv/` checkout found beside the working directory, its parent, or the abax source tree — assets are expected under `qrpn/assets/voyager/<model>/`. Contributors who keep that checkout handy get the artwork with no configuration.

Both `faceplate_assets_dir` and `ABAX_FACEPLATE_DIR` should point at the **assets root** (the directory that holds the per-model subfolders), for example a local qrpn-voyager checkout's `qrpn/assets/voyager`.

## Pandoc for equations

abax can render LaTeX math to MathML for its equation feature. It prefers a real **pandoc** binary and resolves one in this order:

1. The `PANDOC` environment variable, if it names an executable on the `PATH`.
2. A `pandoc` executable on the `PATH`.
3. A pandoc binary managed by the `pypandoc` package, if installed.

If none is found, abax can bootstrap one on demand by `pip install`-ing the `pypandoc_binary` wheel (which bundles the executable) and then exposing its path through the `PANDOC` environment variable. The whole process is graceful: with no network or no pip it simply reports pandoc as unavailable and falls back to a built-in subset MathML renderer — it never raises.

To point abax at a specific pandoc:

```bash
export PANDOC=/usr/local/bin/pandoc
abax gui
```

`abax --deps` reports whether pandoc is available and what the fallback is.

## See also

- [getting-started.md](getting-started.md) — install and first-run walkthrough.
- [cli.md](cli.md) — command-line reference (including `--deps`).
- [gui-guide.md](gui-guide.md) — GUI menus, palette, and shortcuts.
- [index.md](index.md) — documentation home.
