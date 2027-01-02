# Changelog

All notable changes to abax are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/), and the project aims to follow
[Semantic Versioning](https://semver.org/).

> **Note:** This project was renamed from `qcell` to `abax` in version 0.1.2
> (out of respect for an existing open-source project already using the `qcell`
> name on GitHub). Historical entries below use the old name.

## [Unreleased]

## [0.1.22] — 2027-01-02

A maintenance release: settings in TOML, a new default theme, and one file
manager fix.

### Added

- **Onyx theme**, now the default in the window and the terminal: light gray on
  black. Galaxy stays as a choice.
- **Start fresh settings** (command palette) and `:settings-fresh` (terminal)
  replace a damaged settings file with a new one and keep a copy of the old one.

### Changed

- **Settings are now kept in `settings.toml`**, in sections, with only the values
  that differ from the defaults. Your comments, and settings abax does not know,
  are kept when it saves.
  - On Windows the file is in `%LOCALAPPDATA%\abax`, or `%APPDATA%\abax` without
    the optional `platformdirs` package. Other systems use the same folder as
    before.
  - At the first start, abax writes the new file from `settings.json` and says
    so. `settings.json` is left as it was.
  - abax 0.1.21 still starts from `settings.json`. It will not see changes made
    after the conversion.
- A saved Galaxy theme becomes Onyx once, during the conversion. Choose Galaxy
  again and it stays.

### Fixed

- A damaged settings file is no longer silently replaced by the defaults. abax
  keeps a copy, says what is wrong, and does not save over the file.
- A button added in the file manager is saved at once.
- Two open windows no longer undo each other's settings changes.
- Preferences lists all four code isolation levels. A saved "restricted" was
  turned off when you chose OK.
- A very large autosave interval no longer stops the window from opening.

## [0.1.21] — 2026-12-31

### Added

- **Circuit fundamentals and radio-system formula functions** (59 new, in the
  *Radio & RF* category).
  - Circuits:
    - Ohm's law and power
    - series and parallel R, L and C
    - RC/RL time constants and the charge/decay fractions
    - series and parallel RLC impedance
    - phase angle, admittance and conductance/susceptance
    - power factor, and true, reactive and apparent power
    - circuit Q
  - Radio systems:
    - ERP/EIRP through a chain of gains and losses
    - received level and link margin
    - noise change with bandwidth
    - op-amp gain
    - FM modulation index, deviation ratio and Carson bandwidth
    - CW and FSK necessary bandwidth, from 47 CFR § 2.202
    - ADC bits, levels, step size and ideal SNR, plus the Nyquist rate
    - sideband band-edge limits
    - physical and electrical line length, and stub reactance
    - antenna efficiency
    - IMD3 products, IP3, SFDR, and the image frequency
  - Impedance arguments take an Excel complex string (`"75+25j"`) or separate
    R, X numbers. Complex results are complex strings that `IMREAL`,
    `IMAGINARY` and `IMABS` read. Backed by the new pure-stdlib
    `core.science.circuits` and `core.science.radio_calc` modules.
- **Amateur Extra worked examples** (`docs/examples/radio/extra-class-formulas`).
  - Covers every calculation question in the 2024–2028 Element 4 pool: 45
    questions, each worked as one formula and checked against the answer key.
  - The example exits non-zero if any answer drifts, so the docs test suite
    enforces it.
- **Circuit calculator** (*Tools → Radio*), with four tabs:
  - Ohm's law: enter any two of E, I, R and P.
  - RC/RL time constant, with a charge/discharge graph.
  - Series/parallel RLC resonance, with a response graph marking f0 and the
    −3 dB bandwidth.
  - Impedance.

  Fields accept engineering notation (`50u`, `40 pF`, `3.5 MHz`). Each graph
  is keyboard-focusable and comes with a written summary that is also the
  chart's screen-reader description. The description is re-announced when the
  numbers change. The same data is shown as a table, and *Data to new sheet*
  copies it into a worksheet.
- **RF exposure estimates** (47 CFR § 1.1310 and § 1.1307(b)(3)).
  - 13 formula functions, which bring the total to 714:
    - `MPELIMIT`, `MPEEFIELD`, `MPEHFIELD`: MPE limits for both tiers
    - `PWRDENSITY`: far-field power density
    - `MPEDIST`: compliance distance
    - `MPEPERCENT`: percent of the limit, for the 5 % multi-transmitter rule
    - `AVGPOWER`: time-averaged power
    - `EXEMPTERP`, `EXEMPTMINDIST`: the exemption threshold and λ/2π
    - `SARLIMIT`, `SAR`: SAR limits and SAR = σE²/ρ
    - `EXEMPTSAR(freq_hz, distance_m)`: the SAR-based exemption threshold in
      watts, from 0.3 to 6 GHz and 0.5 to 40 cm
    - `MODEDUTY(mode)`: the OET-65 Supplement B duty factor for a mode, to use
      with `AVGPOWER`. A mode the table does not list is refused.
  - *Tools → Radio → RF exposure estimate (MPE)* evaluates a whole station.
    It has an accessible density-versus-distance graph with both limits and
    compliance distances marked, states results in words, and says plainly
    that it is an estimate.
  - Only rules verified from primary text are built in. The tests check that
    the § 1.1307 exemption table matches the ×4 model.
  - `PWRDENSITY` and `MPEDIST` default to free space (×1). OET-65's factor for
    realistic ground is 2.56, which you can pass as the reflection factor.
  - The dialog offers free space (×1), full in-phase reflection (×4) or a
    factor you enter, and you enter the duty cycle. Its exemption row uses the
    ERP table, not the SAR-based threshold.
  - ICNIRP levels are left out, and documented as such.
- **Smith chart matches complex loads.**
  - `rf.l_match_complex` finds every lossless L-network, in both topologies,
    for a load R + jX. Each solution is verified numerically.
  - `rf.match_path` traces each network's path across the chart.
  - The Smith chart dialog lists all solutions, draws the chosen path along
    its constant-R and constant-G circles, and shows the constant-VSWR circle
    and mismatch loss.
- `VSWR`, `REFLCOEF`, `RETURNLOSS`, `MISMATCHLOSS` and `VSWRG` accept Excel
  complex strings (`=VSWR("75+25j")`). Numeric use is unchanged.
- **Accessible SVG export** (`core.science.svgaccess.make_accessible`). The
  Smith chart, antenna pattern and I/Q constellation SVGs now carry
  `role="img"`, `<title>` and a generated `<desc>`.
- **Screen-reader coverage across the Radio menu.**
  - The Smith chart and antenna pattern plots are keyboard-focusable, with a
    visible focus ring and a live description.
  - Previously unnamed controls now have names: the RF toolkit results, the
    RF reference filter and tables, the activation-log ruleset, fields and
    table, and the satellite TLE box and passes table.
  - A new test checks every Radio dialog through Qt's accessibility layer.
- `core.science.engnum` — parse and format engineering-notation values.
- The Qt compatibility layer now exports `QAccessible` / `QAccessibleEvent`,
  so custom-painted widgets can notify assistive technology.
- **Percent in formulas:** `=50%` gives 0.5. It was a syntax error, although
  the formula reference already described it. `%` also works on cells and
  ranges (`=A1%`).
- **Python 3.15** is in the CI test matrix and the package classifiers.
  - `pymc` is not installed there, since it does not install on 3.15.
    `abax deps`, the dependency report and the feature chooser say that it
    needs Python 3.14 or older.
  - On Windows, `windows-curses` is not requested on 3.15, so the curses view
    is not available there. The Textual view is not affected.
- **A Linux check in a container** (`Dockerfile.dev`,
  `scripts/linux-check.sh`, `docs/linux-check.md`): lint, tests, the strict
  docs build and the zipapp build, run on a copy of the project.
- **Modal keys in the window.** With vim keys on there are three modes:
  Insert (typing edits the cell), Normal (letters are commands) and Visual
  (selecting). The mode is spoken when it changes.
  - *Preferences → Accessibility* chooses what is announced: all messages,
    errors and mode changes only, or none. A new setting chooses the mode
    abax starts in.
- **Spoken messages in the window.** Results, errors and progress are spoken.
  The command palette says which command is chosen, and function suggestions
  and argument hints are spoken.
- **Read status** (`Ctrl+Shift+R`, *Help* menu and command palette) says the
  last error or result again.
- **`F6` and `Shift+F6`** move between the grid, the formula bar, the name box
  and the open panels, and say which one has the focus.
- **Charts in words.** Each chart has a one-line summary, a longer description
  and a table of its values. Exported SVG charts carry the summary and the
  description.
  - `abax chart FILE` prints them, with `--table`, `--csv` and `--json`.
- **Readouts for pictures.** The antenna pattern plots have a cursor moved by
  the arrow keys that says the level at each bearing. The Smith chart steps
  along the matching path the same way.
- **The calculators speak** results, errors and mode changes. *Read display*,
  or `Space` on the faceplate, reads the display.
- **Conditional formats in words.** A screen reader hears which rules match the
  cell, such as "greater than 100".
- **Notes about a file.** When an `.xlsx` file is opened or saved, abax lists
  what is lost or changed. `abax convert` prints each note as a `Warning:`
  line.
  - *File → File notes* and the command palette open the list again.
  - The notes also cover headers, footers, landscape pages, page breaks, tab
    colors, a workbook lock and newer Excel functions. `inf` and `nan` are
    saved as text, with a note.
- **`--json`** on `abax view`, `abax doctor`, `abax diff` and `abax chart`.
- **`abax doctor` reports function packs** that did not load, and why.
- **Spoken names for the rest of the window.** Every dialog and project view
  names its controls, and results are spoken. The Gantt, Timeline and Roadmap
  charts say that they are visual only.
- **Charts on the sheet work from the keyboard.**
  - *Insert → Next chart* and the command palette go to a chart.
  - `Enter` or `F2` opens its data, as a summary, a description and a table.
    The table can go to a new sheet or a CSV file.
  - `Ctrl` with an arrow key moves the chart. `Tab`, `Shift+Tab` or `Escape`
    returns to the grid.
  - The grapher and the business chart dialog have a *Chart data* button.
- **More keyboard reach.** `Enter` or `Space` jumps in the undo history. In the
  pivot field pane, `Delete` removes a field. Kanban arrows move focus to the
  card. `Enter` on a resource workload cell speaks its tasks. In the project
  panel, `Enter` on a card or a calendar day opens nothing yet.

### Changed

- **A `+` or `-` after `%` now adds or subtracts.** `=10%-3` used to be 10
  modulo -3; it is now 0.1 minus 3. `=10%3` is still
  modulo.
- **A release is published only after CI passes** on the same commit. The
  workflow token is read-only except in the two publishing jobs.
- **CI also runs weekly and by hand**, its jobs have time limits, and a test
  that hangs is stopped after five minutes.
- **Dependabot** proposes weekly updates to the workflow actions and Python
  dependencies. `ruff` stays pinned by hand, now at 0.17.8.
- **The `science` extra no longer caps `wrapt`** below 2.4.
- **`just clean` only lists** the build output; `just clean --apply` removes
  it.
- **`just lint` checks the whole repository**, not only the package.
- **Typing always edits in Insert mode**, and vim keys no longer take letters
  there. Press `Esc` for Normal mode.
- **Chart colors avoid red and green.** SVG charts use blue, orange and grays,
  with different dash patterns for each series. New color scales run from blue
  to orange. Charts drawn with matplotlib still color a waterfall green and
  red.
- **The high-contrast setting picks the high-contrast theme** at startup. The
  saved theme is kept.
- **Command-line output is in words.** `doctor` puts its summary first, `diff`
  says "added", "removed" and "changed", errors are one `Error:` line, and
  tables have no rows of dashes.
- **Window messages are in words.** An error in the main window reads `Error:`
  and then the fact.
- **Leaving the formula bar with `F6` or `Tab` says** "Formula kept, not
  entered". The text is lost if you then move to another cell.
- **A resource cell over capacity says so in words**, not only by color.
- **The release workflow pins each action by commit hash** and attests where
  each release file was built. It lists the contents of each bundle (an SBOM);
  a failed list does not block a release. CI has a `mypy` job that reports and
  never fails the run.
- **A blank cell no longer shifts chart values.** Later values keep their own
  labels and places.
- **A first row with a blank above numbers is read as data**, not as headings.
- **Some Excel conditional formats are left out, with a note.** This includes
  rules that compare with another cell.

### Behavior changes

- **Graph, solver and ODE expressions accept arithmetic only.** Anything else,
  such as `(x>0)*x`, is refused before it runs, with the reason in words. A
  whole-number power past 4096 bits, a `factorial`, `perm` or `comb` count past
  10,000, and `round` with more than 308 digits are refused too.
- **Output to a file or a pipe is UTF-8** on Windows.
- **Clicking a chart moves focus off the grid.** Press `Escape` to go back.

### Fixed

- **The Smith chart's L-network ignored the load's reactance.** It matched
  only the resistive part, so its suggested components were wrong for any
  reactive load. It now designs for the full complex load.
- **`SUMPRODUCT` dropped computed arrays.** An argument such as `A1:A3*2` or
  `(A1:A3>15)*A1:A3` was ignored, which gave a wrong number with no error.
- **Missing values from pandas were written as the text `nan`.** With pandas 3,
  `df_to_sheet` now writes NaN, NaT and `pd.NA` as empty cells. The Stata and
  SPSS import does the same, where `pd.NA` made it fail. A signaling decimal
  NaN also counts as missing.
- **The Linux sandbox refused to run code in strict mode** wherever `bwrap`
  worked. Its private `/tmp` was writable, which the self-test counts as an
  escape. It is now read-only, and the scratch folder stays writable.
- **A workbook opened from `.xlsx` could not be saved from the window** or
  undone.
- **A mistyped cell or range could close abax** in the matrix, signal,
  statistics, ML and pivot dialogs. It is now refused in words.
- **The numerical and ODE solvers** now report a division by zero or a runaway
  value in words. The ODE solver no longer writes infinity into the sheet.
- **A graph expression could close or hang abax**, for example a root of a
  negative number or `9^9^9`.
- **Percent done was read as a fraction** in the Gantt and Timeline views and
  the exported Gantt chart. It is a percentage, 0 to 100.

## [0.1.20] — 2026-08-10

A maintenance release. One user-visible change (`abax doctor`); the rest is the
verification machinery underneath — coverage gates that actually ratchet, the
data-science and Windows-confinement halves of the suite finally running in CI,
and a cross-process defect in the Windows sandbox that the tests had been
structurally unable to see.

### Added

- **`abax doctor` now opens with the abax version** and how it was built —
  installed package, zipapp, or frozen binary — plus where the package lives.
  The report existed to be attached to bug reports and did not say which release
  it came from; the three build kinds are also debugged differently, and a report
  rarely says which is in play.
- **`CONTRIBUTING.md`** — the conventions that were previously tribal knowledge:
  the explicit-encoding rule and why it exists, how to run the suite headless,
  the requirement that a new test be able to fail, why a skipped test is the
  dangerous kind, and how to respond when a coverage ratchet asks to be raised.
- **`scripts/coverage_ratchet.py`** — the coverage gate, replacing bare
  `--fail-under` floors.
- **A written release checklist** in `CONTRIBUTING.md`. The version string lives
  in four files and the process lived nowhere; the fourth site appeared in this
  very release without anything recording that the count had grown.

### Changed

- **The coverage gates are now real ratchets.** They fail in *both* directions:
  below the floor (a regression, as before) and more than a few points above it
  (a floor nobody raised, which silently permits the regression it exists to
  catch). Calling them ratchets had not moved them — `abax/core` sat at 81
  against a measured 84 and `abax/engine` at 57 against a measured 63, i.e. a
  gate tolerating a six-point drop while reporting success. Floors are now 83
  and 62.
- **`abax[science]` no longer pulls a pre-release.** A fresh resolve selected
  `wrapt 2.4.0rc1`: formulaic declares `wrapt>=1.17.0rc1` on Python 3.13+, and
  under PEP 440 a bound naming a pre-release enables pre-releases for that
  requirement, so pip took the highest it could see. Capped at `<2.4`, which
  lands on stable 2.3.0 and changes nothing else in the resolve.
- **CI's science job installs `hdf5`, `stats-io` and `satellite` too**, opening
  the last import gates (h5py, pyreadstat, sgp4) that skipped on all 12 matrix
  cells. They had been held back on a CI download budget that did not apply:
  each is a single dependency, a few MB in total.

### Fixed

- **The Windows sandbox's cross-process rendezvous was scoped to per-user
  configuration rather than to the machine-wide resource it guards**
  ([#12](https://github.com/leavesofgrass/abax/issues/12)). Holder records are
  how separate abax processes announce "I am still relying on these ACEs" so the
  last one out is the one that removes them — but they were written under
  `DATA_DIR`. Any two processes that resolve `DATA_DIR` differently therefore
  could not see each other at all: each found an empty directory, concluded it
  was alone, and its exit sweep stripped the interpreter and package grants from
  under the other's live confined worker, which then died with
  `ModuleNotFoundError` on a module sitting right there on disk. A normal
  single-user install resolves the same `DATA_DIR` everywhere, so the protocol
  did work in the common case; what it never did was *get verified* — the tests
  plant records into whatever directory the code names, so they pin the logic
  and cannot see the rendezvous being wrong. Records now resolve from
  `_runtime.SHARED_STATE_DIR`, which every process computes identically however
  it was configured, and CI runs the Windows confinement tier under
  `pytest -n auto` — two real processes being what it takes to observe any of
  this.
- **The exit sweep ignored whether it had actually taken the ACL mutex.**
  `_acl_mutex` yields that flag and documents that "the caller must look"; the
  grant path looked and the sweep did not, so on a timeout it revoked
  unserialised, beside another process's DACL walk. Measured at 10 of 132 sweeps
  under load. It now defers, which cannot strand the grants — its record stays,
  marked retiring, and a retiring record is collectable by the next sweep that
  does hold the mutex. Relatedly, a grantor now publishes its holder record on
  entering that critical section rather than after the walk completes: it held
  the mutex for ~20 s with nothing on disk saying it was about to launch a
  confined child.
- **Five shipped files pointed at documents no clone has** — working notes under
  the gitignored `dev/`. Two were published documentation pages, so they were
  dead ends for readers: `docs/architecture.md` and `docs/macros-and-scripting.md`
  now link to the sandboxing section of the architecture guide, and the notes
  that `abax/sandbox_windows.py` and `abax/core/depgraph.py` deferred to are
  stated inline. A new test keeps shipped files from referencing gitignored
  documents again; nothing could previously catch it, since the targets resolve
  on the author's machine and `mkdocs --strict` does not check inline paths.

## [0.1.19] — 2026-08-09

### Fixed
- **Implicit text encodings, swept as a class rather than one at a time** —
  twelve call sites across nine modules left their encoding to the platform
  default, so what abax read back depended on the machine it ran on. Two had
  already shipped as bugs from that single root cause: `settings.py` reading a
  UTF-8 `settings.json` as the platform locale (issue #1, fixed in 3e40240),
  and `sandbox_windows._icacls` decoding `icacls` output as *strict* UTF-8
  (issue #5). `icacls` writes the console OEM codepage, and CI sets
  `PYTHONUTF8=1` for every job, so one non-ASCII byte in an ACL principal name
  — routine on a localised Windows install: *Administratoren*,
  *Utilisateurs*, *Администраторы* — raised `UnicodeDecodeError`, which escaped
  a handler that caught only `OSError`/`SubprocessError`. On the *revoke* path
  that is a leak, not a crash: `_revoke_container_access` aborted partway and
  left the machine-wide ALL-APPLICATION-PACKAGES grant standing on the
  interpreter prefix and every `sys.path` directory, with nothing left to
  revert it. `_icacls` now decodes the console codepage with
  `errors="replace"` (agreeing with the test helper added in 147eb6f) and its
  `except` is broad, because a teardown that raises has no second chance.
  The other ten: the OS clipboard bridge (`os_copy`/`os_paste`, which
  round-trips the user's own text in *both* directions), the `:!cmd` shell
  passthrough and its timeout path, file-manager command buttons, both pandoc
  bridges, the state journal's four reads and writes, and two bare `open()`
  calls the earlier sweep had missed.
- **`abax gui` named the wrong Qt binding when none was installed** — it said
  "PyQt6 is not installed" and pointed at `pip install abax[gui]`, which
  installs PySide6. The check behind it (`_HAS_QT`) accepts *either* binding,
  so the message described a test that was not happening, and a user following
  it literally installed the package it had not named. It now names the
  condition and offers both extras with their licences: `abax[gui]` (PySide6,
  LGPL, the default) and `abax[gui-pyqt]` (PyQt6, GPL/commercial). Two test
  modules had the same drift, gating on `PySide6` specifically while their
  bodies import through the binding-agnostic `_qtcompat` seam — so they skipped
  on a PyQt6-only install despite being perfectly runnable.
- **Documentation corrected against 0.1.18 source** — the getting-started
  guide claimed the bare-file form (`abax data.csv`) was unsupported and told
  readers to use `gui`; it has worked all along (a leading non-flag,
  non-subcommand argument is rewritten to `gui <path>`). The neighbouring
  "falls back to the TUI if Qt is missing" note is now scoped to `abax` with
  no arguments — an explicit GUI invocation reports the missing binding and
  exits 1. The extras table gained the four extras it omitted (`database`,
  `satellite`, `tts`, `restricted`, all part of `all`), lists
  `windows-curses` rather than the merely transitive `rich` for `tui`, adds
  `pyarrow` to `science`, and no longer implies `pywinpty` ships in a pip
  extra. The CLI guide's dependency-count sample and the Tools menu label
  were also stale.
- **Two confined workers in one process silently shared one AppContainer**
  (issue #10) — the profile name was `abax-sandbox-<pid>`, unique per
  *process*, on the reasoning that a process confines at most once. abax
  confines twice: the Python console (`pyconsole.py`) and the macro runner
  (`mixin_macros.py`) each build their own `ConsoleBridge`, and both confine
  when `code_isolation == "strict"`. The second `CreateAppContainerProfile`
  then answers `ALREADY_EXISTS`, which the ctypes layer handles by *deriving*
  the existing SID rather than failing — so nothing errored, the second worker
  just joined the first one's container, and two "isolated" workers were one
  jail with two tenants. The name is now unique per *confinement*
  (`abax-sandbox-<pid>-<hex>`, six random bytes), so each spawn creates and
  deletes exactly the profile it used.

  What the collision broke was *launching*, not the workers already running: a
  confined child survives deletion of its own profile (measured, with the
  delete fired 0, 5, 20, 50 and 150 ms after launch — rc=0 every time), but
  once one teardown deletes the shared name, later spawns that derive it get a
  SID with no profile behind it and fail at `CreateProcessW`. Driving four
  concurrent confined spawns from one process, 9 of 24 launches failed under
  the old name against 0 under the new one. Visible to support: a run killed
  before its teardown now leaves several short-lived
  `abax-sandbox-<pid>-<hex>` entries under `%LOCALAPPDATA%\Packages` rather
  than a single `abax-sandbox-<pid>` per process — same prefix, same cleanup,
  more of them.

  This surfaced while testing a hypothesis about an unrelated issue, and the
  profile name turned out to be only half of the two-bridges problem: both
  confinements also grant, and later revoke, ALL APPLICATION PACKAGES
  read+execute on the *same* interpreter prefix and `sys.path` directories,
  with no refcounting — so one worker's teardown can revoke the stdlib out from
  under another worker's live child. That half is filed separately as #11.

### Added
- **A shared text-encoding policy, and a sweep that enforces it**
  (`tests/test_encoding_policy.py`). `abax._runtime` — dependency-free,
  the one sanctioned cross-layer import — now owns `read_text_utf8` /
  `write_text_utf8` for the files abax writes and reads back, and
  `console_encoding()` for subprocess pipes. Those are deliberately *not* the
  same answer: a file abax round-trips with itself must be UTF-8 on both sides,
  whereas a pipe carries whatever the child emits, so forcing UTF-8 there would
  be the same bug with a friendlier default. The new tests include an AST sweep
  of the whole package that fails on any future call site leaving an encoding
  implicit, so the eighth occurrence is caught at review rather than in an issue
  report. The two behavioural tests run in child interpreters under
  `-X warn_default_encoding` and under a forced non-UTF-8 locale, because
  `PYTHONUTF8=1` makes `read_text()` default to UTF-8 anyway — a round-trip
  assertion in-process passes on CI whether or not the bug is present, which is
  exactly the trap the issue #1 fix fell into.

  The one user-visible behaviour change: a `state.json` or journal written by
  an older abax under a non-UTF-8 locale is **migrated, not discarded**. It is
  read as UTF-8, falls back once to the platform encoding if that fails, and
  the next save rewrites it as UTF-8, so it heals itself. Reading it as UTF-8
  with `errors="replace"` instead would have turned a recoverable file into a
  permanently corrupted one, since the mangled text gets written straight back.
  A strict read would have been worse still: the decode error is swallowed by
  `load()`, which loses the whole dict rather than one key, and the next flush
  overwrites the file with `{}`.
- **`fetch` and `sql` are documented** — the CLI guide claimed to cover every
  subcommand but had no section for either, while the headless-CLI example
  already pointed readers there for exactly those two. Both are now written
  up from their parsers and handlers, and the exit-code table covers them.
  Note that `fetch` leaves its downloaded temp file on disk; the guide now
  says so.
- **Dedicated tests for `settings`, `diagnostics`, `workers`, and the Windows
  sandbox** (133 tests). `sandbox_windows` was the notable gap — Linux and
  macOS each had a dedicated file, the AppContainer tier did not. Its tests
  surface subprocess stderr and exit codes, which is what made the
  long-standing "confined child exits immediately" failure diagnosable at
  last — see below.
- **Windows AppContainer confinement is now verified on every push.** The
  end-to-end tier — confined code may write its scratch dir, and may not write
  beside it or open a socket — was skipped on GitHub Actions entirely, on the
  claim that a hosted Windows runner cannot launch a confined child. An opt-in
  probe workflow tested that claim and disproved it: run twice on
  `windows-latest`, identically, all five direct-launcher tests passed in about
  four seconds. The failure is real but deterministic and narrower than
  believed — it belongs to the `ConsoleBridge` worker path, not to
  AppContainer, and only that one test stays gated (now behind its own marker,
  with the evidence in place of the claim). Five security tests had been
  suppressed by a diagnosis that was true of one code path and generalised to
  the platform.

  That last test then turned out to fail for an equally mundane reason: the
  confined worker opens `os.devnull` at startup — to keep stray prints out of
  the frame stream — and **a Windows AppContainer denies opening `nul`**. It
  died during interpreter startup before serving a frame, which the parent saw
  only as "no frame came back". `os.devnull` is still preferred, so an
  unconfined worker keeps a real file object; a confined one falls back to a
  write-only sink. With that fixed the whole tier passes on a hosted runner, the
  gate is deleted outright, and all six confinement tests run in the `check`
  matrix's four Windows cells on every push.
- **The sandbox fails closed when it cannot reach what the child needs.**
  `_grant_container_access` recorded a path only when `icacls` *succeeded* and
  the launch proceeded regardless, so a failed grant on the interpreter prefix
  produced a confined child that could not read its own stdlib and died with no
  traceback — the same silent shape as the `nul` bug above. It now refuses to
  launch, naming the path, and tears down what it already granted. The scratch
  dir, the interpreter, and whatever provides the abax package are fatal; any
  other `sys.path` entry is survivable, because that failure arrives as an
  ordinary `ModuleNotFoundError` the bridge already captures.

  A failed grant does not always mean the path is unreachable — `C:\Program
  Files` already carries an inherited `ALL APPLICATION PACKAGES:(RX)`, so a
  non-elevated abax cannot rewrite that DACL yet the child reads it fine.
  Refusing on the return code alone would have stopped machine-wide Python
  installs from sandboxing at all, so a `/findsid` probe is consulted only when
  a required grant failed, and only ever to *downgrade* a refusal. Two further
  traps caught by measurement: the shipped `abax.pyz` could not be sandboxed at
  all (the archive is a *file*, and the read-dir scan only granted directories),
  and `icacls` accepts `(OI)(CI)` flags on a leaf file, exits 0, and silently
  discards the whole ACE — only plain `(RX)` takes.

  The revoke half no longer discards its results either: it reports what it
  could not undo rather than leaving an `ALL APPLICATION PACKAGES` grant
  standing on a developer's interpreter with no record.
- **CI job covering the science extras** — the twelve-cell matrix installs
  `.[dev,thin]`, so every test gated on numpy/pandas/scipy/pyarrow/matplotlib/
  h5py/pyreadstat/sgp4 skipped silently on each push, leaving that half
  validated only at release time. One `ubuntu-latest` / Python 3.13 job now
  installs `.[dev,thin,science]` and runs the suite.

## [0.1.18] — 2026-07-17

### Added
- **Mouse support in the Textual TUI grid** — click places the cursor,
  click-drag creates a visual selection (same pathway as the `v` key, so
  `y`/`d` work on it), and the wheel scrolls the viewport three rows per
  notch without moving the cursor. Clicks during insert mode, the `:` line,
  and overlays are ignored so a stray click can never corrupt an edit. The
  curses fallback remains keyboard-only.
- **Embedded charts can be moved and resized with the mouse** — drag a chart
  overlay to reposition it (the anchor cell updates on release) and drag the
  bottom-right handle to resize (80×60 minimum). Moves and resizes are each
  a single undo step, never disturb the grid selection underneath, and
  round-trip through save/load.
- **Formula manager descriptions for all 642 functions** (was ~120) —
  one-line descriptions are now generated from the formula reference by
  `scripts/gen_funcmeta_descriptions.py` into a checked-in module;
  hand-written descriptions always take precedence. The 98 previously
  undocumented functions (66 R.* distributions, 32 compat/financial/RF)
  now have real descriptions.
- **Example one-liners in the Formula manager** — 172 curated formulas
  (e.g. `=XLOOKUP(A1, B:B, C:C, "not found")`) shown in the GUI guidance
  pane and TUI function browser, so users see how to call each function.

### Fixed
- **69 functions recategorized out of "Specialty"** — stats compat aliases
  (CHIDIST, NORM.DIST, STDEV.P, …), the IM* complex-number family, math
  rounding variants, and text converters are now in their correct families.
  Only SPARKLINE remains in Specialty.
- **`R.*` distribution functions now appear under Statistics** in the
  Formula manager (all 66 R-style distribution functions were falling
  through to Specialty).

## [0.1.17] — 2026-07-16

### Added
- **Truecolor surfaces for every Textual TUI theme** — hacker, phosphor,
  solarized, nord, dark_one, crt_green, and crt_amber now render with a themed
  background, panel bars, and cursor block (matching the GUI presets where one
  exists) instead of falling back to 256-colour foregrounds on a default
  background. Visual-selection text auto-picks dark-on-accent for bright accent
  colours so selections stay legible in every theme.

### Fixed
- **Test suite: probabilistic fatal abort (heap corruption) during Qt teardown**
  — the GUI-window disposal fixture posted `DeferredDelete` to *every* top-level
  widget, including the formula-bar completer's parentless popup; when the popup
  was destroyed before its owning window, the window's `~QCompleter` freed it a
  second time (`Fatal Python error: Aborted`, exit 0xC0000409 on Windows +
  PySide6 6.11). Disposal is now two passes — real windows first (their popups
  die with their owners), stray parentless widgets after. The 0.1.16 Tab-accept
  change made the crash likely per run by creating the popup eagerly in every
  window; validated by an A/B on the same machine (pristine: crash, patched:
  full suite green).
- **GUI: the formula-bar completer no longer creates its popup at construction**
  (defense-in-depth for the fix above) — the popup, a parentless top-level
  widget, is now created lazily on the first real completion, so windows that
  never complete a formula never own a stray top-level widget. A regression
  test asserts a fresh `FormulaCompleter` adds zero top-level widgets.

### Documentation
- The user guides now cover the 0.1.16 formula-UX features: `cli.md` documents
  the TUI's insert-mode Tab completion (prefix-then-cycle), `:` command-line
  completion, and live formula-reference highlighting; `gui-guide.md` gains
  "The Formula manager" and "Formula-editing aids" sections (Shift+F3 catalog
  with guidance, coloured reference boxes, Tab-accept completion, argument
  hints).

## [0.1.16] — 2026-07-15

### Changed
- **The default dark theme `obsidian` is renamed `galaxy`** (purple on black) in
  both the GUI and the TUI. On a truecolor terminal the Textual TUI now paints
  `galaxy` with the GUI's exact palette — a dark violet-tinted background, violet
  headers, a strong violet cursor/selection, and themed formula/status bars —
  instead of the old near-white wash; 256-colour terminals keep the indexed
  palette. Saved
  settings are migrated automatically (`theme`/`tui_theme` = `"obsidian"` remap
  to `"galaxy"`; settings schema v10). As part of this, the msgspec settings
  loader now applies schema migrations too (previously only the stdlib-JSON
  loader did).

### Added
- **Interactive formula editing, everywhere** — while a formula is being typed,
  every cell/range it references is highlighted live: coloured outline boxes on
  the GUI grid, per-reference colour tints in the Textual TUI (single accent
  tint in curses), with one stable colour per distinct reference, Excel-style.
- **Formula manager** (Insert → Function, `Shift+F3`) — the function browser
  grew into a manager: functions grouped into categories (math, statistics,
  text, date & time, lookup, dynamic arrays, financial, engineering, radio/RF,
  LET & LAMBDA, …, user-defined), a search box, and a guidance pane explaining
  what the selected function does and what its family is for. Plain-English
  descriptions for ~120 everyday functions; UDFs appear automatically. The TUI
  `:func` browser shows the same description + category.
- **Proper Tab completion** — in the GUI, Tab now accepts the highlighted
  suggestion in the formula bar and the in-cell editor (previously Enter-only).
  In the TUI, successive Tabs cycle through the candidates after the common
  prefix, and the `:` command line Tab-completes command names (and
  `:theme` names).
- **Textual terminal UI (preview)** — a richer TUI front-end built on Textual,
  sharing the exact `TuiEditor` state machine (modes, `:` commands, undo/redo)
  with the curses view. `abax tui` now launches Textual on a capable interactive
  terminal and falls back to curses over SSH / dumb terminals or with `--curses`
  (`--textual` forces it). Covers the grid with the TUI colour themes and
  conditional-format colours, vim navigation, cell editing, visual selection with
  yank/paste, insert-mode completions, the full `:` command line, and the overlay
  modes (help, function browser, `:describe`, `:tasks`/`:critpath`, RPN, plot) —
  the same keys as curses, since both views delegate into
  `TuiEditor.dispatch_normal` and the per-overlay handlers.
- **Kind-specific chart options in the Insert/Edit dialog** — histogram bins,
  waterfall total bar, and line first-column-is-X are now settable from the
  GUI; only the active kind's option rows are visible, and only non-default
  values persist into `ChartObject.options`.
- **Frozen-bundle chart smoke gate** — the Windows release smoke step now
  verifies embedded chart rendering through both backends (stdlib SVG +
  matplotlib PNG) inside the frozen interpreter, alongside exe layout, data
  path, and an offscreen GUI launch.

### Performance
- **Single-criterion `SUMIF`/`COUNTIF`/`AVERAGEIF` join the numpy accelerator** —
  they now route through the same vectorized kernels as the `-IFS` family when
  the accelerator is present, the range is large and finite-numeric, and the
  criterion is a numeric comparison; text, wildcard, and any dirty block fall
  back to the exact stdlib loop unchanged (≈1.9× on a 200k-cell `COUNTIF`).

### Fixed
- **Undo/redo keeps large workbooks on the windowed store** — `Document`
  retains the `windowed_capacity` policy from open and re-applies it on
  undo/redo, so restoring a snapshot of a 150k-cell workbook lands back on
  the bounded store instead of silently rehydrating every cell into RAM.
- **Console-bridge interrupt test no longer flakes under load** — the
  `test_interrupt_stops_a_runaway` timer now fires against a warm worker
  (not a cold first-spawn), eliminating the race where `CreateProcess` under
  load outlasted the 1.5 s timer and `interrupt()` fired into nothing.

## [0.1.15] — 2026-07-14

### Added
- **`.xlsx` import/export now round-trips formatting fidelity** — per-cell
  number formats, styles (bold/italic/underline, alignment, text/fill
  colours), borders, column widths and row heights (with documented
  pixel ↔ character/point conversions), frozen panes, and merged regions —
  in both directions, still gracefully optional on `openpyxl`.
  `docs/file-formats.md` now documents exactly what survives the round-trip.
- **`.xlsx` conditional formatting round-trips too** — comparison,
  colour-scale, text, blank, average, top/bottom-N, and duplicate/unique
  rules carry their fill or CSS styling as Excel differential styles
  (`regex` rules, which Excel lacks, are skipped on export).
- **`abax tasks FILE` CLI subcommand** — lists every project's tasks (id,
  title, status, start → due, assignee) and validates them: overdue tasks
  (done-like statuses exempt — the same detection as the portfolio health
  roll-up), missing start/due dates, and `Depends` references to unknown
  task ids. Exit code **0** = clean / **1** = problems found, so it drops
  into CI and pre-commit hooks as a project-hygiene gate; `--project NAME`
  restricts to one project.
- **`:tasks` and `:critpath` in the TUI** — read-only project-management
  commands: `:tasks` lists the active project's tasks (id, title, status,
  due) and `:critpath` shows its CPM critical path (the zero-slack chain,
  id + title per hop), both in the scrollable overlay already used by
  `:trace`/`:describe full`. No sheet writes, no checkpoints; the
  no-projects and dependency-cycle cases report on the status line instead
  of raising.
- **Embedded charts (envelope schema v3).** Sheets can now carry chart
  *objects* (`abax/core/chartobj.py`): a chart kind (line, bar, scatter,
  histogram, box, violin, Q-Q, ECDF, heatmap, waterfall), an A1 source
  range (optionally sheet-qualified), an optional labels range, a title, a
  cell anchor, a pixel size, and kind-specific options. Ranges resolve at
  **render time** through the normal evaluation path, so a recalc is all it
  takes to refresh the picture; anchors and ranges shift with row/column
  insert & delete (workbook-wide — a chart reading another sheet tracks
  that sheet's edits). Persisted in the workbook envelope as an additive
  schema **v3** per-sheet `charts` key — omitted when empty, older files
  load unchanged, and rendering goes through the pure-stdlib SVG renderers.
  A backend-neutral `chart_data()` shaping pass means every renderer draws
  identical data.
- **Matplotlib chart backend (optional `charts` extra).** The same embedded
  charts can render through matplotlib (`abax/engine/chartmpl.py`) to PNG or
  SVG — all ten kinds, drawn from the identical `chart_data()` pass, via the
  object-oriented Figure/Agg API (no pyplot, no global state, safe off the
  GUI thread). Fully optional: without matplotlib the built-in SVG renderer
  handles everything, and the new extra is registered across the stack
  (`pip install "abax[charts]"`, auto-deps, the first-run feature chooser,
  and `abax doctor`).
- **GUI: Insert → Embedded chart (on sheet)…** — create, edit, and delete
  floating charts anchored to a cell (all ten embedded kinds), drawn over
  the grid; overlays follow scrolling and row/column changes, re-render
  after every edit and recalc, and a dead range paints a placeholder
  instead of failing. Right-click a chart to edit or delete; every
  operation is a single undo step. Also in the command palette.
- **GUI: `chart_backend` setting** (Preferences → Appearance → Embedded
  charts; settings schema v9, lazy-migrated) — `auto` = matplotlib when
  installed else the built-in SVG renderer, `svg` = always built-in,
  `matplotlib` = matplotlib with SVG fallback and a status-bar hint.
- **`.xlsx` round-trips embedded line/bar/scatter charts** as native Excel
  charts (kind, source, title, anchor, and size carried both ways; kinds
  Excel can't express stay native-envelope-only and are skipped cleanly on
  export, and foreign chart types are ignored on import).
- docs: embedded-charts guide (`docs/charts.md` — the model, ten kinds and
  their data shapes, SVG + matplotlib backends, scripting) plus a tested
  runnable example (`docs/examples/charts/embedded-charts`) wired into the
  nav, examples catalog, and cross-links.

### Changed
- **Large native files now open directly into the windowed cell store.**
  When the `windowed_store_capacity` policy would window a sheet,
  `.abax`/`.json` loads build it on the bounded store from the first cell
  (spilling as cells arrive) instead of loading plain and migrating —
  eliminating the transient ~1.5× memory spike at open (peak on a
  150k-cell file now lands below even a plain un-windowed load). Other
  formats keep the migrate-after-load fallback, and re-applying the policy
  to an already-windowed sheet is now a no-op.
- The GUI forwards `windowed_store_capacity` to the background open
  worker, so windowing happens off the UI thread and the `-1` (never
  window) setting is honored at load.

## [0.1.14] — 2026-07-14

### Added
- **Project > Import tasks… writes into the sheet.** The importer no longer
  just parses and reports a count — parsed CSV / MS Project XML tasks are
  appended to the active project's sheet (first free rows below the existing
  tasks, matched to the sheet's columns by header-alias detection) as a single
  undo step; a bounded project data range grows to cover the new rows, and
  file columns absent from the sheet are ignored.
- **`abax schedule FILE` CLI subcommand** — a headless command that runs CPM on
  each project in a workbook and prints the critical path. **`--write`** goes
  further: dates proposed by `auto_schedule` are written into **empty**
  Start/Due cells (existing dates are never touched) and the workbook is saved
  in place.
- **The windowed cell store now auto-enables for large files.**
  `windowed_store_capacity` gained three-way semantics: `0` (the default) is
  **Auto** — when a file is opened, sheets with ≥ 100,000 populated cells are
  windowed at the store's default 50,000-cell capacity, so small workbooks are
  untouched and huge imports get the ~48% steady-state memory saving without
  any setting; a positive value windows every sheet at that capacity (the old
  explicit opt-in, unchanged); `-1` never windows. Applied by all three
  front-ends via a new `Workbook.apply_windowing_policy`. The Preferences
  spin-box grew a "Never" position and its hint no longer repeats the
  disproven chain-depth capacity guidance.
- **Project > OKRs… editor** — a menu entry (and "Project: OKRs…" command-palette
  action) to edit a project's objectives and key results as text, mirroring the
  Milestones editor. Non-indented lines are objectives; indented
  `name<tab>target<tab>current` lines are key results. Previously objectives
  could only be created programmatically.
- **A runnable PM example.** `docs/examples/project-management/task-tracking/`
  gained a `run.py` (previously walkthrough-only): builds a five-task sprint
  on a sheet, registers it as a project, runs CPM (printing the critical path
  and per-task slack), and writes a Markdown status report, a Gantt SVG, and
  the registered `.abax` workbook to `out/`. Pure stdlib; executed by the
  examples smoke gate like every other runner.

### Fixed
- **OKRs tab is no longer empty.** The PM view host materialized the OKRs view
  but never fed it data, so the tab always showed an empty table. `_push_data_to`
  now calls `OkrView.setObjectives(proj.objectives, tasks)` so the active
  project's objectives and key results render.
- **Four more PM tabs actually work now.** A new soak test that materializes
  ALL ten view tabs against a populated two-project workbook (the guard the
  OKR bug called for) immediately caught four more host↔view seam breaks that
  shipped in 0.1.13: the **initial tab (Kanban) never materialized** (Qt fires
  no `currentChanged` for the tab a widget starts on, so it stayed a
  placeholder until you switched away and back); **Kanban and Card** were fed
  through a `setTasks` method neither view has (they consume a
  `TaskViewModel` via `setModel` — they now get one, wired to the undo path);
  **Budget** called `budget_rollup(tasks)` / `evm(tasks)` with the wrong
  shapes (roll-up takes `(project, tasks)` pairs; EVM needs a reference date
  and the project budget); and **Resources** imported a function that does
  not exist (`aggregate_workload` → the real `workload_by_week`, spanning the
  tasks' actual date range). Every view's own unit tests passed throughout —
  the breakage lived exclusively in the integration seam, which is exactly
  what the soak test now pins.
- **Deep dependency chains no longer report a false `#CIRC!`.** A cold
  top-down read of a long running-total chain (`A2=A1+1, …`) hit the
  interpreter's default recursion limit at a chain only ~166 cells deep — on
  every cell store, not just the windowed one as previously documented — and
  the `RecursionError` surfaced as `#CIRC!` even though nothing was circular.
  The outermost formula evaluation now temporarily raises its recursion
  headroom (chains to ~10,000 cells evaluate; the limit is restored after),
  genuine cycles are still detected at depth 0–1, and the windowed store's
  capacity no longer needs to exceed the deepest chain — the configuration
  guidance saying otherwise was corrected. Verified on a 125k-cell import:
  windowed values identical to the plain store (48% steady-state memory
  saving at capacity 10k), benchmark gate flat.

## [0.1.13] — 2026-07-12

### Added
- **Project > Schedule (CPM)…** — a menu entry (and "Project: Schedule (CPM)…"
  command-palette action) that runs the critical-path scheduler on the active
  project and highlights the critical-path tasks red in the Gantt and Roadmap
  views (via their `setCritical` slots). Previously CPM was reachable only
  programmatically.
- **Live scenario delta.** The PM scenario editor now recomputes and displays
  the before/after delta (project finish date and cost, with deltas) every time
  an override is added or removed or the selected scenario changes, wiring
  `finance.scenario_delta` into the dialog's previously-empty delta area.
- **PM scenarios are now persisted.** Scenario definitions are stored on the
  `Project` object (serialized in the workbook envelope via `to_dict`/
  `from_dict`) so they survive save/load and reappear when the scenario editor
  is reopened. Both *Apply to Sheet* and *Keep as Scenario* save the list;
  *Cancel* discards edits.
- **Project management — Wave 1.** A new *Project* menu (between Sheet and
  Tools) and command-palette entries for task-based project management.
  Core engines: CPM scheduling with critical-path analysis and business-day
  awareness (`core/pm/schedule.py`), self-contained SVG renderers for Gantt,
  timeline, and calendar views (`core/pm/pmsvg.py`). Five interactive Qt
  views — **Kanban board** (drag cards between status columns), **Card /
  gallery** (responsive grid with sort/filter), **Calendar** (month grid
  with drag-to-reschedule and milestone diamonds), **Gantt chart** (draggable
  bars with dependency arrows, critical-path highlight, zoom), and
  **Timeline** (swim-lane view by assignee/project) — all hosted in a
  dockable tabbed panel with a project selector.  A project setup dialog
  detects task columns from sheet headers (case-insensitive aliases) and
  registers the project in the workbook envelope.  Every view mutation flows
  through the undo/commit path as a single undo step.
- **Project management — Wave 2.** Portfolio analytics engine
  (`core/pm/portfolio.py`) with per-project and cross-project roll-ups:
  progress (effort-weighted or unweighted), status counts, overdue/at-risk
  detection, project health (green/amber/red), portfolio KPIs, cross-project
  dependency resolution, and slip-impact analysis.  Roll-up HTML report
  renderer (`core/pm/report.py`) with `abax report FILE` CLI subcommand.
  Interactive **Dashboard** widget showing KPI tiles, per-project health
  table, and upcoming milestones.  Multi-project **Roadmap** view with
  milestone diamonds, Gantt-style task bars, cross-project dependency arrows,
  day/week/month/quarter zoom, and critical-path highlighting.  All new views
  integrated into the Project menu, command palette, and dockable view host.
- **Project management — Wave 3.** Resource capacity engine
  (`core/pm/capacity.py`) with workload aggregation, overallocation detection,
  skill matching, and rebalancing suggestions.  Financial analytics engine
  (`core/pm/finance.py`) with budget roll-up, earned-value management (EVM
  lite: PV, EV, AC, SPI, CPI, EAC), scenario modelling (`PmScenario`), and
  `scenario_delta` comparison.  Interactive **Resources** heatmap view
  (people x weeks, click-to-inspect, right-click reassign).  **Budget** view
  with budget-vs-actual progress bars, EVM KPI tiles, and forecast label.
  **OKRs** panel with objective/key-result progress table.  **Scenario
  editor** dialog for what-if task-field overrides.  All new views wired into
  the Project menu, command palette, and dockable view host (now 10 tabs).
- **Project management — Wave 4.** Task import/export engine
  (`core/pm/importer.py`) with CSV import (auto-delimiter sniffing, BOM
  handling, header-alias mapping via `detect_columns`), MS Project XML import
  (namespace-aware, predecessor extraction, ISO 8601 duration parsing), and
  CSV export with round-trip-safe headers.  Gantt/timeline SVG and PDF export
  (`core/pm/exporter.py`) with colour-key legend, multi-project stacked
  report SVG, and print-friendly HTML wrapper.  Scenario undo integration:
  `apply_scenario_to_sheet()` flows each override through `write_task`/`on_set`
  so the entire batch is a single undo step.  **Import tasks** and **Export
  Gantt SVG** menu entries added to the Project menu and command palette.
- **A tested examples tree** under `docs/examples/` — thirteen examples across
  getting-started, formulas, data, analysis, charts, scripting-and-CLI,
  project-management, and radio. Each is one folder with a README (showing the
  exact expected output)
  and a uniform `run.py`; a catalog page maps every feature area to an example
  or the relevant guide. All runnable examples are executed by a new
  `tests/test_examples.py` smoke gate so they can never silently rot, and the
  catalog is published on the docs site (nav: **Examples**).
- **A Quick start atop the README** — `pipx install "abax[all]"`, launch
  commands for GUI/TUI/CLI, a "first minute" key guide, and pointers to the
  examples and the online docs. (Also refreshed stale claims: twelve themes,
  Theme under the *View* menu.) The README was then condensed from ~390 to
  ~110 lines around that quick start: one install story, a short formula
  taste, and a linked "What's inside" overview — the feature depth now lives
  in the docs site and the examples tree, and every guide cross-links to its
  worked example.
- **Four more GUI themes** inspired by popular open-source editors — **Dracula**,
  **Tokyo Night**, **Gruvbox Dark**, and **Monokai** — under *View → Theme* (a
  dozen themes total). All are token-based, so they also drive the custom-painted
  widgets, not just standard controls.
- **Richer conditional formatting.** New rule kinds beyond the value
  comparisons and 2-colour scale: **Top N / Bottom N** items, **Top N% /
  Bottom N%**, **Above / Below average**, **Duplicate / Unique values**, **Text
  begins with / ends with**, **Matches regex** (a full regular-expression rule,
  `(?i)` for case-insensitive), and a **3-colour scale** (min → midpoint → max).
  Any match-based rule can also apply **CSS styling** — a `color` / `background`
  / `font-weight` / `font-style` / `text-decoration` declaration that sets text
  colour, bold, italic, underline, and fill together (overlapping rules layer).
  The *Conditional format…* dialog now reshapes to the chosen rule — showing
  only the fields it needs, with a one-line description — so the larger rule set
  stays easy to use. Rules still evaluate lazily per painted cell (one cached
  range scan for the range-aware kinds) and render in the TUI.
- **Batch file conversion** — *Tools → Convert files…* (and a **Convert** button
  in the file manager, pre-filled with the selection) converts many files to
  another format at once. Tabular formats (CSV/Excel/ODS/Parquet/JSON/Markdown
  tables) use the built-in engine; **documents** (Markdown ↔ Word/HTML/RST/
  LaTeX/EPUB/RTF/plain-text/PDF, even non-tabular ones) go through the optional
  **pandoc**. One bad file never stops the rest; each result is reported.
- **`abax profile <file>` CLI** — a headless formula profiler that times every
  formula cell and prints them slowest-first (`--sheet`, `--repeat`, `--limit`),
  mirroring the GUI profiler for scripts and CI.
- **Windowed cell-store control** in Preferences → System → Performance (the
  `windowed_store_capacity` setting is no longer edit-`settings.json`-only).
- **Markdown PM reports.** `report_markdown()` in `core/pm/report.py` renders
  the same roll-up as the HTML report — summary table, per-project progress /
  health / overdue sections, milestones as `- [x]` checkboxes — as plain
  Markdown. **Project → Export report…** now offers HTML and Markdown in the
  file dialog, and `abax report FILE -o status.md` picks Markdown by
  extension.
- **A comprehensive project-management guide** (`docs/project-management.md`):
  task model and header aliases, all ten views, CPM scheduling, the scenario
  workflow end-to-end, import/export, capacity, budget/EVM, and portfolio
  analytics — cross-linked from the docs index and the MkDocs nav.

### Fixed
- **Python 3.14 ctypes deprecation** — the Linux Landlock `Structure` set
  `_pack_` without an explicit `_layout_`, which 3.14 deprecates; it now
  declares `_layout_ = "ms"` (same memory layout).
- **Dashboard view crash** — opening *Project → Dashboard* raised
  `ImportError` (the view host imported `PMDashboard`; the class is
  `DashboardView`).
- **Scenario editor usability** — the dialog now opens with a starter
  scenario selected (previously the override controls silently did nothing
  until you clicked *Add*), the task picker shows `ID: Title` instead of the
  raw dataclass repr, and the *Original* column is populated from the task's
  current sheet value.

## [0.1.12] — 2026-07-11

### Added
- **100% curated Excel/Gnumeric function coverage.** The final CJK/Thai text
  functions: `ASC` / `DBCS` / `JIS` (full-width ↔ half-width conversion),
  `PHONETIC` (furigana — abax stores none, so it returns the text), and
  `BAHTTEXT` (a number as Thai baht text, e.g. `=BAHTTEXT(21)` →
  `ยี่สิบเอ็ดบาทถ้วน`). The coverage dashboard now reports 100% with no missing
  targets.
- **Opt-in windowed cell store for very large sheets.** A bounded-memory
  `WindowedCellStore` (LRU eviction, bounded per-cell AST caches) sits behind
  the existing dict store via a seam, enabled by the `windowed_store_capacity`
  setting — sheets keep only the hottest cells resident instead of the whole
  grid. Off by default; the classic in-memory store is unchanged.
- **Published documentation site.** The `docs/` tree is now built with
  MkDocs-Material and deployed to GitHub Pages, with GitHub-compatible heading
  anchors so intra-doc links resolve identically on GitHub and the site.
- **Help → Documentation (online)** opens the published docs site
  (<https://leavesofgrass.github.io/abax/>) in the default browser.

### Changed
- **CI** now also tests on Python 3.14, ratchets `abax/engine` coverage
  (floor 55) alongside `abax/core` (floor 81), adds a memory-regression
  dimension to the benchmark gate, and gates PyPI publishing to tagged
  releases only.
- **Tools menu reorganized** into logical groups — domain suites (Scientific,
  Radio), automation & scripting, security & data-access consent, utilities,
  and setup — separated by dividers, so related actions sit together.
- **Calculator faceplate widgets no longer carry the "HP" name** in their own
  labels (the vector faceplate's own `qv` mark is unchanged); the HP model
  names remain on the calculator model list, where they identify the emulated
  hardware.

## [0.1.11] — 2026-07-10

_Power-user release: the formula engine, connected data, analysis tooling, and
customization all go deeper. **Structured references (Excel Tables)**, a public
**Python automation API**, runtime **UDFs** and in-cell **`SPARKLINE`**;
authenticated live data with **`RESTTABLE`**, external **`.xlsx`/`.csv`** refs,
and a named-connection registry; **What-if** data tables + scenarios, a
**formula profiler**, deeper pivots, and per-mode key rebinding; plus
cancellable large-sheet recalc and a macOS code-signing/notarization scaffold.
**637 formula functions.**_

### Added
- **Structured references (Excel Tables)** — name a region as a table (GUI
  **Data → Format as table…**, TUI `:table NAME`; top row = headers) and
  reference it by column: `=SUM(Sales[sales])`, `Sales[@sales]` (this-row),
  `[#Headers]`/`[#Data]`/`[#All]`/`[#Totals]`, nested `[[#Data],[Col]]`, and
  column spans. Tables persist in the workbook, auto-grow when rows are
  inserted inside the data, shrink/dissolve coherently on deletes, and an
  unknown table/column degrades to `#NAME?`.
- **Public Python automation API** — `import abax; book = abax.open("b.abax")`;
  `book["Sheet1"]["A1"] = "=SUM(B1:B3)"`, scalar/range reads, `book.recalc()`,
  `book.save()`, context-manager support. Exposed lazily at the package top
  level (`import abax` stays ~3 ms). Guide: `docs/automation.md`.
- **Runtime UDFs from `init.py`** — `abax.register_function("DOUBLE", fn)`
  (plus `kind="lazy"|"context"`) registers custom formula functions on the
  trusted power-user path; both GUI and TUI apply them at startup, and the GUI
  now loads `init.py` at all (its macro-menu entries reach the macro manager).
- **In-cell `SPARKLINE(range, [type], [color])`** — line / bar / win-loss
  micro-charts. The GUI paints crisp SVG in the cell; the TUI (and any text
  context) shows the same data as a unicode block-ramp sparkline (`▁▅▃█▆`).
- **Live-data auth headers** — `=REST`/`=WEBSERVICE` can reach authenticated
  APIs via **session-only** request headers (`:auth HOST HEADER VALUE`, cleared
  with `:noauth`). Credentials live in memory only — never persisted to the
  workbook, settings, or recent-files.
- **`RESTTABLE(url, [records_path], [columns], [interval])`** — spill a JSON
  record list into a range (header row + one row per record); shares one poller
  with scalar `=REST` on the same URL.
- **External references to `.xlsx` / `.csv` / `.tsv`** — `=[Data.xlsx]Sheet1!B2`
  / `=[data.csv]!A1` now resolve (read-only, values only; an external
  spreadsheet's formulas are never evaluated).
- **Named connections** — a workbook-level registry of refreshable data sources
  (REST / SQL / web-table) storing only non-secret metadata; secrets stay
  session-only (a `secret_ref` names an in-memory credential, never serialized).
- **What-if analysis** (**Data → Analyze → What-if analysis…**) — one- and
  two-variable **data tables** (sweep an input cell, or a row × column pair, and
  tabulate a formula's result, restoring the inputs afterward) plus a **scenario
  manager** (capture named sets of input-cell values, switch between them, undo).
  Scenarios attach to the workbook and round-trip through save/load.
- **Formula profiler** (**Data → Analyze → Formula profiler…**) — time every
  formula cell and rank the slowest, to find what makes a recalc drag; draw any
  cell's **precedent / dependent dependency graph** as SVG (save it out). Same
  measurement is available programmatically via `abax.core.profile`.
- **Deeper pivots** — the drag-drop PivotTable Fields sidebar gains a **per-field
  keep-value picker** for Filters fields (defaulting to `(All)` = no restriction)
  and **true nested row fields**: two or more Row fields now split into one
  leading column each (instead of a joined label) when a Columns field is present.
- **Per-mode key rebinding** — `init.py` `abax.bind_key(mode, key, fn)` rebinds
  now fire in **every** TUI mode (normal, insert, command, rpn, visual, browser),
  not just normal; key specs are normalized (`Ctrl+S` = `ctrl+s` = `C-s`), and a
  new `:map [MODE]` command lists what is bound.
- **Cancellable, progress-reporting recalc** — a manual recalc of a large sheet
  (≥ 20 000 cells) shows a progress dialog you can **cancel** (it stops between
  cells and leaves the sheet marked dirty to finish later); the plain recalc path
  is unchanged and results are identical when a run completes. `Workbook.recalculate`
  gained optional `should_cancel=` / `progress=` callbacks for embedders.
- **macOS code-signing + notarization scaffold** — `packaging/macos/sign_and_notarize.sh`
  is wired into the release build; it codesigns (hardened runtime) and notarizes +
  staples the `.dmg`, but only when the Apple Developer secrets are set, so default
  builds stay unsigned and unchanged. (The macOS `.dmg` remains arm64-only — Apple
  Silicon is now the overwhelming majority; Intel Macs use `pip` / `abax.pyz`.)

### Changed
- **Pivot Filters default** — dropping a field into the pivot's Filters box now
  defaults to `(All)` (no restriction). Previously it silently kept only the
  first distinct value; a preset that relied on that will now show every row
  until you pick a keep-value.

## [0.1.10] — 2026-07-09

### Added
- **macOS app bundle** — a self-contained, arm64 (Apple Silicon) **`Abax.app`**
  packaged as a `.dmg`, built by a new `macos-binary` CI job (`packaging/macos/`)
  and attached to the GitHub Release alongside the Linux AppImage and Windows
  zip. Ships the full `[all]` stack (PyNEC included — it has an arm64 wheel).
  Unsigned for now: clear the Gatekeeper quarantine once with
  `xattr -dr com.apple.quarantine /Applications/Abax.app` (see
  `packaging/macos/README.md`). Intel Macs use `pip` / `abax.pyz`.
- **`WEBSERVICE(url)`** — fetch the text body of an HTTP(S) URL into a cell.
  Non-blocking and consent-gated like the live-data formulas: it loads once in
  the background (shows `#N/A` until it arrives, `#OFF!` when live data is
  disabled), and reuses the same allow-listed/off-by-default network path.
- **`FILTERXML(xml, xpath)`** — query an XML document with an ElementTree XPath
  and spill the matching node/attribute values. Pairs with `WEBSERVICE`.
- **`GETPIVOTDATA(field, pivot_anchor, [field, item]…)`** — read a value out of a
  written pivot/group-by block by its labels (abax pivots are plain cell blocks,
  so the anchor points at the pivot's top-left header cell).

### Fixed
- **GUI terminal** now exports the `$ABAX_*` selection context (`$ABAX_ACTIVE_CELL`,
  `$ABAX_SELECTION_RANGE`/`_JSON`/`_TSV`) to the shell it spawns, matching the
  TUI `:!` behaviour.

## [0.1.9] — 2026-07-09

_The "Live & Connected" release: cells that update themselves. Formulas can now
poll a **REST** endpoint or ride a **WebSocket** (`=REST(…)` / `=WEBSOCKET(…)`),
and reference cells in **other, closed workbooks** (`=[Book.abax]Sheet1!A1`) —
all loaded on background threads and refreshed without a keystroke, all
**consent-gated and off by default** so an opened file can't phone home or read
other files on its own. Plus a drag-drop **PivotTable Fields** sidebar, a
**dependency tracer**, **business charts** (waterfall / sunburst / treemap /
sparkline), a **hex viewer**, a **macro manager**, `abax diff` / `abax pipe`,
drop-to-shell selection context, an `init.py` power-user bootstrap, and a
friendlier TUI. **632 formula functions (98.4% of the curated Excel/Gnumeric
target).**_

### Added
- **Live-data formulas** — `=REST(url, [path], [interval])` polls a JSON endpoint
  and `=WEBSOCKET(url, [path])` streams JSON text frames, each keeping a cell
  live from a background thread (shared per URL, extracted with a small
  `data.tickers[0].price` JSON path). Both are volatile, so the grid recalcs when
  a source pushes a new value — a 1 s GUI timer / TUI wake picks it up without a
  keystroke. **Consent-gated and off by default** (`live_data_enabled`; **Tools →
  Enable live data**, TUI `:live on|off`) so a workbook opened from disk can never
  phone home; URL schemes are allow-listed to http/https/ws/wss. The WebSocket
  client is a dependency-free stdlib implementation of RFC 6455's read path.
- **Closed-workbook external references** — a formula can pull a cell from
  another workbook file: `=[Budget.abax]Sheet1!B4` (quote the name when it has
  spaces). The referenced workbook loads **once in the background** and is cached;
  the cell shows `#N/A` until the load finishes, then the value, with the grid
  refreshing on its own (the external sheet is always-dirty, so the same 1 s GUI
  timer / TUI wake that drives live data picks it up). **Consent-gated and off by
  default** (`external_refs_enabled`; **Tools → Enable external references**, TUI
  `:extern on|off`) so opening an untrusted workbook can never make abax read
  other files; paths resolve relative to the open workbook's folder and only
  `.abax`/`.json` load.
- **PivotTable Fields sidebar** — a drag-drop dock (**Data → Analyze → PivotTable
  fields (drag-drop)…**) mirroring Excel's field pane: drag columns into
  **Filters / Columns / Rows / Values** areas (or use the `→` buttons), choose a
  per-value aggregation, toggle grand totals / % of, watch a live preview, and
  insert the result. Backed by the pure, tested `core.pivotspec.build_pivot` over
  the existing pivot engine; supports multiple Row and Value fields.
- **TUI editing quick-wins:** `:q` now refuses when there are unsaved edits
  (`:q!` / `:Q!` force-quit; `:Q` aliases `:q`); `:w` on an untitled workbook
  writes `./untitled_workbook.abax` instead of erroring; and **PageUp / PageDown
  / Home / End** navigate the grid (page jumps + row edges), handled as curses
  key codes so they work over SSH.
- **`abax diff OLD NEW`** — a lossless, cell-level diff between two `.abax`/JSON
  workbooks (added / removed / changed cells per sheet), with `diff(1)`-style
  exit codes and colour on a TTY.
- **Formula dependency tracer** — TUI `:trace` (and `:trace deps [N]`) renders
  the precedents (or dependents) of the current cell as a scrollable ASCII tree;
  the GUI has the same under **View → Formula dependency trace…**.
- **`~/.config/abax/init.py`** — a power-user bootstrap: rebind TUI keys and add
  macro-menu entries via `abax.bind_key(mode, key, action)` /
  `abax.register_macro_menu(name, action)`. A broken init.py is reported, never
  fatal. Normal-mode rebinds override the built-in keys.
- **Business charts** — **waterfall / sunburst / treemap / sparkline** as pure
  SVG (no matplotlib; `core.science.chartsvg`), surfaced in the GUI under
  **Insert → Business chart…** with a live preview and Save-SVG.
- **Hex viewer** — a streaming offset / hex / ASCII inspector (`core.hexview`,
  bounded seek/read windows so files larger than RAM browse cleanly), in the GUI
  under **Tools → Hex viewer…**.
- **Macro manager** (**Tools → Manage macros…**) — one panel to view, run, and
  load macros (including `init.py` macro-menu entries), plus Open-macros-folder.
- **`abax pipe TARGET FILE`** — stream stdin into a workbook range and save,
  e.g. `abax pipe Sheet1!A1 book.abax < data.csv` (tab/comma auto-detected,
  `--tsv`/`--csv` to force).
- **Drop-to-shell context** — the TUI `:!` shell command now exports the current
  cell as `$ABAX_ACTIVE_CELL`, `$ABAX_SELECTION_RANGE`, `$ABAX_SELECTION_JSON`,
  and `$ABAX_SELECTION_TSV`, so shell one-liners can see what's selected.

## [0.1.8] — 2026-07-06

_The "Batteries Included" release: ready-to-run downloads for people without
Python — a **portable Linux AppImage** and a **self-contained Windows build**,
both of the full `abax[all]` — plus the calculator's program panel surfaced in
the UI, the `HYPERLINK`/`ENCODEURL` web pair, and a friendlier, sturdier TUI.
**630 formula functions (98.4% of the curated Excel/Gnumeric target).**_

### Added
- **Calculator program memory is now in the UI.** The keystroke-program panel
  (record / ▶ Run / Step / Reset PC — HP `LBL`/`GTO`/`GSB`/`RTN` program mode,
  shipped in 0.1.7 but not yet reachable) now opens beside the faceplate via a
  **Program ▸** toggle on the calculator (HP models only; it re-points itself
  when you switch models) and a **"Calculator program memory (record / run)…"**
  command-palette entry.
- **Formula:** `HYPERLINK(link, [friendly_name])` (a link's display value —
  abax cells aren't clickable) and `ENCODEURL(text)` (strict RFC 3986
  percent-encoding of a URL component, UTF-8 first, matching Excel).
  **630 functions**, 98.4% of the curated Excel/Gnumeric target.
- **Linux AppImage** of `abax[all]` (built in `manylinux_2_28` via Docker —
  `packaging/appimage/`), produced by CI and attached to every GitHub Release
  automatically; the PyPI publish step is idempotent (`skip-existing`).
- **Self-contained Windows build** (`packaging/windows/`, PyInstaller): three
  executables sharing one bundle — `abax.exe` (console: the full CLI + GUI),
  `abaxw.exe` (windowed GUI), and `abax-worker.exe` (the isolated
  code-execution worker, spawned hidden) — with Python and the whole optional
  stack included (PySide6, numpy/pandas/scipy/scikit-learn, pymc, HDF5,
  Parquet, SQL drivers, SGP4, TTS, …; PyNEC excluded — no Windows wheel — the
  built-in MoM solver covers it). Frozen-app guards keep the sandboxed console
  worker working (`abax-worker.exe` / a `--run-console-worker` escape hatch)
  and force-disable runtime auto-install (a bundle can't gain modules).
- **TUI editing is friendlier.** **Enter** now edits like Excel — from
  navigation it starts editing the current cell; while editing it commits and
  drops to the cell below — alongside the vim `i`/`a` keys. `Esc` cancels an
  edit (keeps the old value).

### Fixed
- **TUI: Backspace works over SSH.** Deleting a mistake mid-entry did nothing
  from a PowerShell → Linux SSH session because curses delivered the key as
  `KEY_BACKSPACE` (263), which the editor didn't recognize; all Backspace
  encodings (0x08 / 0x7f / 263) are now handled in every input mode.
- **TUI: a bad formula can no longer bomb the session.** The draw loop contains
  any rendering or keystroke error as a one-line status message instead of
  crashing out of curses — one typo never takes down the sheet, and it stays
  editable.
- **Windows binary: the frozen GUI/terminal now work** — the QSS themes and
  `winpty` helper executables are bundled (the GUI flash-crashed and the PTY
  terminal showed only a block cursor without them); the calculator's image
  faceplate resolves a folder pointed anywhere at/above the assets root and no
  longer duplicates on a model/style switch when artwork is absent.

## [0.1.7] — 2026-07-04

_The "Fidelity & Access" release: a workbook now **remembers how it looks** —
merged cells, cell borders, column widths / row heights, and frozen panes all
round-trip through the file — and abax reaches **more people and more of the
hobby**. New this cycle: **iterative calculation** for deliberate circular
references, an **accessibility layer** (spoken cell moves, a high-contrast theme,
and a TUI screen-reader mode), an opt-in **RestrictedPython isolation tier** and
**consent-gated plugins**, HP-style **calculator program memory**, and a deeper
amateur-radio toolkit — **SGP4 satellite-pass prediction**, **POTA/SOTA & contest
logging**, and **multi-wire antenna junctions with a ground-reflection model**.
**628 formula functions (97.9% of the curated Excel/Gnumeric target)**._

### Added
- **Workbook visual fidelity — merges, borders, and frozen panes now persist.**
  Merge a selection (Format → Merge cells) and the anchor's value spans the block;
  set **cell borders** (Format → Borders…, per-edge style); freeze header rows /
  columns; and set explicit **column widths / row heights**. All four are stored in
  the workbook envelope (schema v2, additive — older files load unchanged) and are
  preserved across insert/delete of rows and columns. The GUI restores the view
  layout (widths, heights, frozen panes) on open.
- **Iterative calculation** (Preferences → Calculator; `F9`): opt in to resolving
  **deliberate circular references** by fixed-point iteration with a configurable
  **max-iterations** cap and **max-change** convergence tolerance. Off by default,
  so a genuine mistake still reports `#CIRC!`; when enabled, `F9` sweeps the
  formula cells until the largest change falls under the tolerance (or the cap is
  hit), reporting the iteration count and whether it converged.
- **Accessibility.** A **speak-on-move** option announces the active cell's
  reference, value, and edit state through the platform's native speech engine
  (optional `tts` extra — `pyttsx3`, no network; a silent no-op when absent); a
  **high-contrast** theme; and a **TUI screen-reader mode** that replaces the grid
  with a single-line, linearized read-out of the current cell for terminal
  screen readers. All three are persisted settings on the Preferences
  accessibility tab.
- **Calculator program memory** (RPN keypads): record and run **HP-style keystroke
  programs** — `LBL` / `GTO` / `GSB` / `RTN` and the `x≤y` / `x=0` conditional
  tests, previously inert, now drive a real program runner against the existing RPN
  engine, mirroring the HP-15C's program mode. A program panel lets you enter,
  step, and run programs.
- **Satellite pass prediction (SGP4)** (Tools → Radio → Satellite passes…): given a
  two-line element set (TLE) and an observer, predict rise / culmination / set
  times, azimuths, and maximum elevation over a time window. Propagation uses the
  optional `satellite` extra (`sgp4`); look-angles are stdlib.
- **POTA / SOTA & contest logging** — duplicate detection (per-band-per-mode, with
  callsign normalization), point / multiplier tallying, and activation summaries,
  surfaced both as spreadsheet functions (`ISDUPE`, `QSOPOINTS`, …) and an
  **Activation log** dialog (Tools → Radio).
- **Antenna modeling depth:** the built-in Method-of-Moments solver now handles
  **multi-wire junctions** (wires meeting at a shared point enforce current
  continuity), and an **image-plane ground-reflection model** turns the free-space
  elevation cut into a real **take-off pattern** for a given installation height and
  ground type — surfaced as a ground option in the Antenna Modeler.
- **RestrictedPython isolation tier.** Code isolation gains a **`restricted`** level
  between `off` and `isolated`: an AST-allowlisted executor (optional `restricted`
  extra) that blocks OS/filesystem/network access in-process, for when a full OS
  sandbox isn't available. Cycle it from the palette or set it in Tools → Code
  isolation / Preferences.
- **Third-party plugins** (opt-in): abax can load UDFs and file-format
  importers/exporters advertised by installed packages via `importlib.metadata`
  entry points (`abax.udfs`, `abax.formats`). **Off by default** and gated on an
  explicit `plugins_enabled` consent setting — loading a plugin runs third-party
  code with your privileges, so discovery (listing what's advertised) is always
  safe, but importing requires consent.
- **TUI `:pivot`** (`:pivot <range> <index> <column> <value> [agg]`): pivot /
  group-by a table into the sheet from the terminal UI, plus a scrollable
  **`:describe full`** descriptive-statistics overlay.

### Changed
- **Workbook envelope schema v1 → v2** to carry the new view-fidelity fields
  (merges, borders, widths/heights, frozen panes). Additive and migrated in place;
  files written by older abax load with no change, and the new keys are omitted when
  unused so a plain grid's file is byte-for-byte as before.
- **Settings schema v4 → v5** adds the iterative-calculation, accessibility, and
  plugin-consent fields (all defaulting off), migrated on load.


databases, web tables, REST/JSON) and headless workflows (notebook runner, `abax
doctor`), while the recalc engine finally **stays fast even when a sheet uses
dynamic arrays**. Plus a formula-library-in-the-name-manager (named LAMBDA),
Print/PDF, RF radiation-pattern read-back, and a broad polish pass — **626 formula
functions (97.9% of the curated Excel/Gnumeric target)**._

### Added
- **Drag fill-handle:** the small square at the bottom-right of the selection can
  be dragged in any direction — **down, up, right, or left** — to extend a series
  into the swept cells (dragging up/left continues the series backwards), matching
  the Excel/gnumeric gesture.
- **Name Box:** the reference box to the left of the formula bar shows the active
  cell's A1 reference and lets you jump to any cell or range — type e.g. `B12` or
  `A1:C9` and press Enter.
- **Blank-sheet hint:** an unobtrusive, theme-aware overlay on an empty sheet
  points to the key gestures (type to enter data, `=` for a formula,
  `Ctrl+Shift+P` / `F1` / `Ctrl+K`); it disappears the moment a cell is filled.
- **Paste Special** (Edit → Paste special…, `Ctrl+Alt+V`): paste **values only**
  (dropping formulas), **transpose** rows ↔ columns, and/or **skip blanks** so
  empty source cells don't overwrite the destination.
- **Connected Data — external data sources.** New importers (File menu + command
  palette): **web table** (fetch a page and import its largest HTML `<table>`, pure
  stdlib), **REST API** (pull a JSON endpoint's records — dotted records-path,
  headers/bearer), and **SQL database** (PostgreSQL / MySQL via the optional
  `database` extra — `psycopg` / `PyMySQL`; connection secrets are held in memory
  only, never persisted).
- **Headless notebook execution** — `abax notebook run FILE [-o OUT]` runs a
  Jupyter notebook against abax's own shell (no `nbclient`) and writes the executed
  outputs back into the `.ipynb`. The **kernel** now answers `do_complete` /
  `do_inspect` (Python-namespace completion, formula completion after `=`).
- **`abax doctor`** — an aggregated health report: Python/platform, the optional-
  dependency matrix, the active code-isolation level and available sandbox
  confinement, the runtime directories (and whether they're writable), and whether
  `settings.json` parses.
- **Formula:** `FVSCHEDULE` and `ISPMT`; numeric-overflow now reports `#NUM!`
  (matching Excel/gnumeric) for `FACT`/`FACTDOUBLE`/`MULTINOMIAL`/`COMBIN`/`COMBINA`/
  `PERMUT`/`PERMUTATIONA`/`POWER`/`^` instead of `#VALUE!`. **620 functions**, 96.5%
  of the curated Excel/Gnumeric target.
- **TUI parity:** a **scrolling viewport** (the cursor is no longer pinned near the
  top-left), a **persistent formula bar** showing the active cell's reference and raw
  content, and **sheet switching** (`gt` / `gT`, `:sheet <name|index>`, `:sheets`) so
  multi-tab `.xlsx`/`.ods` workbooks are navigable over SSH.
- **Print / PDF export** (File → Print, `Ctrl+P`; File → Export PDF…): render the
  active workbook to a printer or a PDF.
- **Format painter** (Format → Copy / Paste format): copy a cell's style and number
  format onto the selection in one undo step.
- **RF radiation pattern** in the Antenna Modeler (Tools → Radio): plot an
  azimuth/elevation cut of the current model (built-in Method-of-Moments, or PyNEC
  when installed) as a polar chart, and write the samples to the sheet — labelled
  **(free space)**, since without ground reflection the elevation cut is not an
  installed-height take-off pattern.
- **In-cell argument hints:** editing a formula directly in a cell now shows the same
  function signature tooltip the formula bar shows.
- **Formula-valued / named-LAMBDA defined names.** A defined name whose target starts
  with `=` holds a formula or a LAMBDA: `MYPI := =2*PI()` makes `=MYPI` evaluate the
  body, and `SQ := =LAMBDA(x, x*x)` is callable as `=SQ(A1)` — a reusable function
  library in the name manager. Cyclic names resolve to `#NAME?` (no hang); round-trips
  through the workbook file with no format change.
- **Finance:** `AMORLINC` / `AMORDEGRC` (French depreciation) and `ODDFPRICE` /
  `ODDFYIELD` / `ODDLPRICE` / `ODDLYIELD` (odd-period bonds), oracle-tested against
  Microsoft's worked examples. **626 functions**, 97.9% of the curated target.
- **TUI `:describe`** — descriptive statistics (count / mean / median / stdev / min /
  max) over a range, shown in the status line.
- **CLI:** `abax fetch <url>` prints a data URL as a table; `abax sql <db> <query>`
  runs a read-only SQL query against a SQLite database.

### Fixed
- **Number-format changes are now undoable** (a missing document checkpoint meant
  `Ctrl+Z` couldn't revert a number-format change).

### Performance
- **Incremental recalc now survives dynamic arrays (Phase B).** Previously a single
  spilling formula (`SEQUENCE`/`UNIQUE`/`SORT`/`FILTER`/…) anywhere in a workbook
  forced a full-workbook cache clear on *every* keystroke. Now only edits that
  actually interact with a spill fall back to the full clear; unrelated edits stay
  precisely scoped even when spills exist elsewhere. Sound by over-approximation and
  proven equal to a full recalc by a differential fuzz over spilling workbooks.
- **Wider numpy acceleration** (optional): multi-range `SUM`/`AVERAGE`/`MIN`/`MAX`/
  `COUNT`/`PRODUCT` and `SUMPRODUCT` over large finite-numeric ranges now use the
  numpy kernel (previously single-range only), falling back to the exact stdlib result
  for any block containing a blank, text, error, or NaN.

### Changed
- **Discoverability:** menu items now show a status-bar hint (with the shortcut)
  on hover, and the icon-only toolbar's tooltips spell out each button's keyboard
  shortcut.

### Removed
- Dropped two settings fields that were never read (`column_width` and the
  obsolete `faceplate_repo`); a schema migration (v3 → v4) strips them from
  existing `settings.json` files on next load. No user-facing change.

## [0.1.5] — 2026-07-02

_A UI refinement release: a centralized Preferences hub, a fully theme-aware and
HiDPI-crisp icon set, mouse/discoverability improvements, and — importantly —
optional features are now truly opt-in._

### Added
- **Centralized Preferences** (Edit → Preferences, `Ctrl+,`): every persistent
  setting in one tabbed dialog — **Appearance** (GUI + TUI theme, OpenDyslexic
  font, zoom, toolbar, vim keys), **Calculator** (default model, faceplate style,
  angle mode, faceplate folder), **System** (autosave, code isolation, optional
  dependencies). Includes a **code-execution consent** control — grant or **revoke**
  the permission that gates the console / terminal / scripts / macros (enabling it
  confirms first), previously only settable by hand-editing `settings.json` — and a
  **Manage optional features…** button.
- **Mouse & discoverability:** File → **Open Recent** (the tracked recent-files list
  was never surfaced); **double-click a column/row border to autofit**; **Autofit**
  entries and click-to-select in the header right-click menus; **Select All**
  (`Ctrl+A`); a **Command palette** entry in Help; header tooltips advertising the
  right-click menus; and a startup status-bar hint (`Ctrl+Shift+P` / `F1` / `Ctrl+K`).
- **Icons:** directional structure glyphs (insert row above/below, column
  left/right), the previously-blank **cut** and **conditional-format** icons, and
  distinct ascending/descending **sort** icons.
- **Native-crash logging:** on a fatal signal (segfault, access violation) that
  bypasses the Python excepthook, `faulthandler` now dumps a stack to
  `DATA_DIR/crash.log`.

### Changed
- **Optional features are now opt-in.** The first-run chooser selects **nothing** by
  default (it used to default to "All"); the presets (Thin / All) are one click and
  neither is nudged as "recommended"; the base is complete on its own. Reachable any
  time from Tools → Install optional features or Preferences → System. Docs updated
  throughout — abax never installs anything unprompted.
- **Icons are theme-aware and HiDPI-crisp.** Glyphs tint from the active abax theme
  (not the OS palette) and **re-tint live** when the theme changes; rendering is
  device-pixel-ratio aware and painter-scaled to size. Plus a redraw/polish pass
  (grid → 2×2 lattice, bolder insert/delete marks, redrawn pivot / stats / histogram
  / command-palette glyphs, a consolidated accent vocabulary, box-fit and crispness
  cleanups).
- **About dialog** now notes the name's origin — Ancient Greek _ábax_ (ἄβαξ), a
  reckoning tablet and the root of _abacus_.

### Fixed
- **Theme / number-format / macros menus crashed when chosen by mouse.** Loop-built
  menu actions bound `QAction.triggered`'s `checked` bool into their captured
  variable (e.g. `set_theme(False)`), which then crashed. The bool is now absorbed.
- Right-clicking a column/row header targeted the previous selection instead of the
  clicked header.
- The toolbar's View-menu checkmark could go stale when the toolbar was toggled from
  Preferences; a dyslexic-font **Cancel** could revert against a state that never
  applied (e.g. offline).
- Changelog release links point at the renamed GitHub repository (`/abax`).

## [0.1.4.1] — 2026-07-02

_Patch: a crash in CSV **streaming** on Python 3.11/3.12, caught by the new CI
matrix on its first run._

### Fixed
- **CSV streaming on Python 3.11 / 3.12.** `csv_stream.py` used
  `Path.read_text(newline="")`, but the `newline=` keyword on `read_text()` only
  exists on Python 3.13+ — so streaming a CSV raised `TypeError` on 3.11/3.12.
  Now uses `Path.open(newline="")`, which works on every supported Python.
  (Regular, non-streaming CSV loading was unaffected.)
- **CI / tests:** the multi-OS × multi-Python CI matrix went green — the justfile
  interpreter is now overridable (`JUST_PYTHON`) so a runner's `py` launcher can't
  pick a Python without the dev deps; the macOS `RLIMIT_AS` sandbox tests are
  restricted to Linux (macOS doesn't enforce it); and the Windows strict-
  AppContainer e2e test is skipped on hosted runners (verified on real Windows).

## [0.1.4] — 2026-07-02

_A large feature release: incremental recalculation, deeper formula & `LAMBDA`
support, a broad data-science / RF / calculator / TUI wave, new import formats,
and quality tooling (CI matrix, benchmark + coverage gates)._

### Added
- **Nonparametric & rank statistics** (`core/science/nonparam.py`, pure stdlib):
  Mann-Whitney U, Wilcoxon signed-rank, Kruskal-Wallis H, Spearman ρ and
  Kendall τ-b — each with a two-sided p-value and tie handling, oracle-tested
  against known values. Exposed as `nonparam` in the Python console. Fills a
  real gap: parametric tests were strong but rank tests needed scipy.
- **Distribution charts** in the pure-stdlib SVG grapher
  (`core/science/chartsvg.py`): **box-and-whisker**, **violin** (Gaussian KDE),
  **normal Q-Q**, **ECDF**, and a **correlation heatmap** (viridis) — the four
  distribution views an analyst reaches for first, plus a heatmap. Offered from
  the Graph dialog; works in the cold-start `.pyz` and TUI SVG export.
- **REGEX text functions** — `REGEXTEST`, `REGEXEXTRACT` (first / all-spilling /
  capture-group modes), `REGEXREPLACE` (`core/regex_fns.py`, Python `re`,
  cached compile, `re.error` → `#VALUE!`). Registry: **584 → 587**.
- **Antenna Modeler dialog** (*Tools → Radio → Antenna modeler*) — a GUI over
  the built-in Method-of-Moments solver (`core/science/wire_mom.py`): define a
  dipole or Yagi and read gain (dBi), front-to-back (dB), feed-point impedance,
  and a polar radiation pattern. Surfaces a solver that was built and tested but
  previously reachable only from the console (sanity: ½λ dipole ≈ 2.15 dBi/85 Ω,
  3-element Yagi ≈ 7.6 dBi, F/B ≈ 25 dB).
- **ADIF logbook** — `.adi`/`.adif` files open and save as sheets (*Tools →
  Radio → Open logbook (ADIF)*), with best-effort `CALL → DXCC` entity
  enrichment on open. The ADIF engine existed but was console-only.
- **HP-15C statistics registers** — Σ+/Σ-/mean/std-dev/L.R. (linear regression)/
  lin-est,r now work on the 15C float RPN engine (they were unimplemented
  `_PROGRAM_KEYS`), reusing the HP-12C's proven accumulator pattern.
- **Transmission-line RF functions** — `ZINLINER`/`ZINLINEX` (real/imag of a
  lossless line's input impedance, mirroring the `DIPOLER`/`DIPOLEX` pair) and
  `LINELOSS` (matched line loss, dB), backed by `rf_math.zin_line` /
  `line_loss_db` plus a `stub_match_short` helper. Oracle-tested on the classic
  λ/4 impedance inversion and λ/2 repeat. Registry: **587 → 590**.
- **HP-15C `SOLVE` and `∫`** — immediate-mode root-finding (hybrid
  secant/bisection with automatic bracketing) and adaptive-Simpson integration
  on the Voyager engine, backed by new pure-stdlib `core/science/numeric.py`
  routines (root of x²−2 → √2, ∫₀^π sin → 2, all to 1e-6).
- **TI calculator STAT** — an L1–L6 list store with **1-Var Stats** (mean, Σx,
  Σx², sample/population sd, five-number summary), **2-Var Stats**, and
  **LinReg(ax+b)** (slope, intercept, r, r²), reusing the `core/science` stats
  and regression helpers.
- **Preferences dialog** (*Edit → Preferences…*, `Ctrl+,`) — a tabbed panel for
  theme, dyslexic font, default zoom, autosave (now on/off + interval, no longer
  hardcoded at 30 s), and the code-isolation level. Persists to `settings.json`
  via the existing loader (schema bumped to v3; older files take the defaults);
  appearance applies live.
- **Cell comments / notes** — attach a note to any cell (right-click →
  *Insert/Edit/Delete comment*). Commented cells show a small marker and expose
  the note as a tooltip; comments are metadata (not formula inputs), shift with
  row/column insert-delete, and round-trip in the `.abax` envelope. Undo/redo
  covers them.
- **Stata / SPSS import** — open `.dta`, `.sav` (plus `.zsav`/`.por`) straight
  into the grid via the optional **`pyreadstat`** package (`pip install
  abax[stats-io]`, in the full-fat set). Variable names become the header row;
  without the package the rest of the app is unaffected and the reader shows a
  clear install hint — the engine-layer adapter pattern used for `.7z`/Parquet.
- **Goal Seek** (*Data → Analyze → Goal seek…*) — find the input value that drives
  a formula cell to a target, by root-finding on `core/science/numeric.solve_root`
  (the same solver behind the HP-15C `SOLVE`). Restores the cell unchanged if no
  solution is found.
- **Descriptive Statistics** (*Data → Analyze → Descriptive Statistics…*) — a
  one-click summary of a range (count, sum, mean, median, mode, min, Q1, Q3, max,
  range, sample/population variance & sd, skewness, kurtosis), shown in a table or
  written to a new sheet. Pure-stdlib `core/science/descriptive.py`.
- **Curve fitting** (*Data → Analyze → Curve fit…*) — least-squares **linear /
  polynomial(n) / exponential / power** fits over an X/Y selection, reporting the
  coefficients and R² and optionally writing a fitted-values column. Pure stdlib
  (own Gaussian elimination, no numpy) in `core/science/curvefit.py`.
- **Smith chart** (*Tools → Radio → Smith chart → SVG…*) — a pure-stdlib SVG
  Smith chart (`core/science/smithsvg.py`): constant-R/X circles, each load
  plotted at its reflection coefficient Γ, and an optional constant-VSWR circle.
- **Direct `LAMBDA` calls** — `=LAMBDA(x, x*x)(5)` → 25 now works: a `LAMBDA(...)`
  (or any expression that yields a lambda) can be applied inline, and calls
  chain (`=LAMBDA(a,LAMBDA(b,a+b))(3)(4)` → 7). A new `Call` AST node + a parser
  postfix layer; ordinary `SUM(A1:A3)` calls are unchanged.
- **Cluster-count selection** — for the clustering tools, an **elbow** curve and
  **silhouette** sweep (k-means) plus **BIC/AIC** model selection (GMM) suggest
  how many clusters to use; surfaced in the ML dialog and the console.
- **Optional `LAMBDA` parameters + `ISOMITTED`** — a `LAMBDA` may now be called
  with fewer args than declared; the trailing params are *omitted*, and
  `ISOMITTED(param)` tests for that, enabling default-argument patterns like
  `=LAMBDA(a,b, IF(ISOMITTED(b), a, a+b))`. Registry: **590 → 591**.
- **HDF5 import** — open `.h5`/`.hdf5` files via the optional **`h5py`** package
  (`pip install abax[hdf5]`, in the full-fat set): each tabular dataset loads
  into its own sheet. Graceful fallback when the package is absent — the same
  engine-adapter pattern as the Stata/SPSS and Parquet readers.
- **7-Zip (`.7z`) archives in the file manager** — a **7z** button compresses the
  selection, **Extract** handles `.7z`, and **Open in archive** lists a
  `.zip`/`.tar`/`.7z`'s contents and opens a supported member (CSV, Excel,
  Parquet, ODS, `.abax`, …) straight into the grid. Needs the optional **`py7zr`**
  package (`pip install abax[sevenzip]`, in the `thin`/`all` sets); without it
  `.zip`/`.tar` still work and the 7z actions show an install hint. Engine-layer
  adapter (`engine/archive7z.py`) behind a unified facade; extraction keeps the
  zip-slip guard.

### Changed
- **Faster `used_bounds()`** — the sheet extent (used on every grid refresh,
  export, and TUI render) is now tracked incrementally instead of re-scanned:
  ~0.4 µs/call on a 10,000-cell sheet, independent of size.
- A generated **function-coverage dashboard** (`scripts/function_coverage.py` →
  `docs/function-coverage.md`) reports formula parity vs. the common Excel /
  Gnumeric set (currently ~96%).
- **Manual / automatic calculation mode** (*Data → Calculation: auto/manual*).
  In manual mode an edit updates only the edited cell and defers all dependent
  recalculation until **F9** (`Shift+F9` for the active sheet) — the escape hatch
  for very large sheets. Switching back to auto flushes the pending edits.
- **Grid screen-reader accessibility** — the grid now exposes accessible
  text/description for every cell (its A1 address + value, and the formula when
  present) and for row/column headers, so a screen reader can drive it.
- **Recalculation is now incremental.** Editing a cell used to clear *every*
  sheet's value cache, so the next repaint re-evaluated the whole workbook. A new
  reverse-dependents index (`core/depgraph.py`) inverts a formula's precedents,
  so an edit invalidates only the cells that can actually be affected — the
  edited cell and the transitive closure that reaches it (cross-sheet edges
  included). On a 3,000-cell sheet, an edit-plus-repaint drops from ~340 ms to
  ~18 ms (~19×). Soundness is by over-approximation: volatiles (`NOW`/`RAND`…),
  dynamic refs (`INDIRECT`/`OFFSET`), defined-name references, unknown macros,
  and any workbook that currently spills fall back to the exact previous
  blanket-clear, so no stale value is ever served (proved by a differential
  fuzz test vs. full recalc). Set `ABAX_INCREMENTAL=0` to restore the old path.
- **`IFERROR` / `IFNA` are now array-aware.** They catch errors **element-wise**
  over a spilled array (like the array-aware `IF`), so
  `=IFERROR(A1:A100/B1:B100, 0)` guards a whole column — previously per-cell
  errors inside a spill survived uncaught.
- **TUI: undo/redo, a help overlay, and range plots.** Destructive TUI actions
  now checkpoint, so `u` / `Ctrl-R` (and `:undo`/`:redo`) work; `?` / `:help`
  opens a scrollable list of every key and command; and `:plot A1:A50 [B1:B50]`
  graphs a sheet range (the expression form still works).
- **TUI visual selection mode.** `v` selects a cell range (`V` whole rows),
  movement keys / arrows extend it from the anchor, and the status line shows a
  live **sum / count / average** of the selection; `y` yanks it, `d`/`x` clear it
  under an undo checkpoint, `Esc` cancels.
- **Pivot tables go deeper.** `pivot_table` gained **grand-total margins**
  (recomputed from the pooled raw cells, so a mean/median margin is the true
  aggregate — not a mean of means), **multiple value fields** with per-field
  aggregators, and **percent-of-total** (grand / row / column). The pivot dialog
  exposes margins and % of total; all new parameters are optional, so existing
  calls are unchanged.

## [0.1.3] — 2026-07-01

### Added
- **Code execution is isolated at a level you choose** — a new
  **`code_isolation`** setting (palette: *Cycle code isolation (off / isolated /
  strict)*) with three levels:
  - **off** — run the console / scripts / macros **in-process**, no worker and
    no limits (fastest, full access, no crash isolation).
  - **isolated** *(default)* — the out-of-process, resource-limited worker
    (crash + resource isolation, not a security boundary).
  - **strict** — **Phases 3 & 4: a real, opt-in OS boundary**. The worker runs
    inside the platform's OS sandbox — a **Windows AppContainer**, **Linux
    bubblewrap**, or **macOS sandbox-exec** — with **no network** and filesystem
    writes confined to a private scratch dir. It is **fail-closed**: after the
    sandbox is applied the worker runs a live escape self-test (tries to write
    outside scratch and open a socket) and *refuses to run code* if either
    succeeds, and refuses if no OS confinement is available on the platform — so
    strict mode is a genuine boundary or nothing, never a pretense. The Windows
    AppContainer path is verified end-to-end (worker runs; user code is denied
    home-writes and network; ACL grants + profile reverted on teardown). When no
    OS sandbox is available, the **Phase 4** AST-allowlist executor
    (`restricted.py`) offers *labelled hardening* (not a security boundary)
    against accidental harm. Also settable via `ABAX_SANDBOX_STRICT=1`.
- **Code-execution sandbox — Phases 1 & 2** (see
  [Code execution & sandboxing](docs/architecture.md)). The
  GUI's **script runner and command macros now run out-of-process** in the same
  isolated worker as the Python console (`console_worker.py` grew `exec` /
  `script` / `macro` ops; `ConsoleBridge` grew `execute_script`/`execute_macro`),
  so a crash, hang, or runaway there is contained and can't take down abax — the
  in-process `exec()` gap is closed. The worker is now **resource-limited**
  (`abax/proclimits.py`): a Windows **Job Object** (process-memory / CPU-time /
  active-process caps + kill-on-job-close) or POSIX **`rlimit`s**
  (`RLIMIT_AS`/`_CPU`/`_FSIZE`/`_NPROC`), plus a wall-clock **watchdog timeout**
  in the bridge — an allocation bomb, fork bomb, or infinite loop is killed by
  the OS instead of wedging the machine. Caps are tunable via `ABAX_WORKER_MEM_MB`
  / `_CPU_S` / `_FSIZE_MB` / `_PROCS` / `_NPROC` (generous defaults). This is
  **crash and resource isolation, not a security boundary** — the worker still
  runs with your privileges; OS filesystem/network confinement (strict mode) is
  the planned Phase 3. The consent prompt and docs are updated to say so plainly.
- **Array constants.** Inline literal arrays with braces — `={1,2,3}` (a row),
  `={1;2;3}` (a column), `={1,2;3,4}` (a block). They spill and compose like any
  array: `=SORT({3,1,2})`, `=SUM({1,2,3,4})`, `={1,2,3}*10`.
- **`IF` broadcasts over an array condition.** `=IF(A1:A9>0,"+","−")` spills a
  result per row and `=SUM(IF(A1:A9>0,A1:A9,0))` works directly — the classic
  array-formula idiom without Ctrl+Shift+Enter.
- **Matrix functions that spill** — `MMULT` (product), `MINVERSE` (inverse, or
  `#NUM!` when singular), `MUNIT(n)` (identity), backed by the existing
  `core/science/matrix` solver. They compose too: `=SUM(MMULT(A1:B2,D1:E2))`.
- **Array arithmetic & broadcasting.** Operators now apply element-wise across
  array operands and spill the result: `=A1:A3*2`, `=10+A1:A3`, `=A1:A3>9` and
  even outer products like `=A1:C1*E1:E2` (a row × a column) all work. Shapes
  broadcast numpy-style (a dimension must match or be 1); incompatible shapes
  give `#VALUE!`. A knock-on benefit: `=FILTER(A1:A9, A1:A9>100)` now works,
  because the comparison yields a boolean array.
- **Spill-range reference `A1#`.** `A1#` refers to the whole array that spilled
  from anchor `A1` — `=SUM(A1#)` totals a dynamic spill, `=A1#` mirrors it, and
  the reference tracks the source as it grows or shrinks. A `#` on a non-spilling
  cell gives `#REF!`.
- **Implicit-intersection operator `@`.** `=@A1:A10` returns the single value
  from the range aligned with the calling cell's row/column; `=@SEQUENCE(5)`
  forces a function's first value (opt out of spilling).
- **TI calculator letter variables + ALPHA entry.** The TI-83/84's `STO>` and
  full **ALPHA** keypad now work: press ALPHA then a key to type its green letter
  (A–Z, θ; ALPHA twice = A-LOCK), so `5` `STO>` `ALPHA` `A` stores `5→A` and `A`
  recalls it in later expressions (unset variables read as `0`). A physical letter
  key types the variable too. The remaining TI subsystem keys (STAT PLOT, PRGM,
  CALC, …) report a clear one-line note.
- **Dynamic-array spill.** A formula whose result is an array now *spills* across
  the neighbouring cells: the formula lives in the top-left **anchor** and the
  remaining values fill the range below/right of it. Blocked spills surface as
  **`#SPILL!`** (a non-empty or already-claimed target cell) and an empty result
  (e.g. `FILTER` with no matches) as **`#CALC!`**. Only the anchor's source
  formula is stored — spilled cells are never persisted, so the `.abax` envelope
  round-trips a single `=SEQUENCE(3)` and re-spills on load. The spill map is a
  lazy, memoized pass on the `Sheet` (candidate formulas only, so sheets with no
  array formulas pay nothing) that recomputes on edit and propagates to
  dependents. The GUI paints a dashed blue spill outline; the TUI tints the
  range. `SORT`/`UNIQUE`/`SEQUENCE`/`FILTER`/`TRANSPOSE` and the reshaping family
  now work standalone, not only nested inside an aggregate.
- **14 dynamic-array reshaping functions** (`core/arrayfuncs.py`): **TRANSPOSE**,
  **VSTACK**/**HSTACK**, **TAKE**/**DROP**, **CHOOSEROWS**/**CHOOSECOLS**,
  **SORTBY**, **TOROW**/**TOCOL**, **EXPAND**, **WRAPROWS**/**WRAPCOLS**, and
  **RANDARRAY**. `SEQUENCE(rows, cols)` now returns a 2-D block that spills.
- **Wave H — Gnumeric-parity functions** (~100 new functions across three
  pure-stdlib packs, each oracle-tested; the registry grew 419 → 519):
  - **The R.\* distribution family** (`core/gnumeric_fns.py`): density /
    cumulative / quantile (`R.D…`/`R.P…`/`R.Q…`) for the normal, log-normal,
    exponential, gamma, beta, Weibull, chi-square, Student-t, F, uniform, Cauchy,
    **Gumbel, Laplace, logistic, skew-normal, Rayleigh and Pareto** continuous
    distributions, plus binomial, Poisson, geometric, negative-binomial and
    hypergeometric discrete ones (with quantiles). Built on the existing
    incomplete-gamma/beta backbone.
  - **Special math & number theory** (`core/gnumeric_math.py`): `BETA`,
    `BETALN`, `POCHHAMMER`, `GD` (Gudermannian), and Gnumeric's number-theory
    pack — `ITHPRIME`, `ISPRIME`, `NT_PI` (prime counting), `NT_D` (divisor
    count), `NT_SIGMA` (divisor sum), `NT_PHI` (Euler totient) and `NT_MU` (Möbius).
  - **More statistics** (`core/gnumeric_stats.py`): the `…A` variants
    (`MAXA`/`MINA`/`VARA`/`VARPA`/`STDEVA`/`STDEVPA`), the *exclusive* percentile
    family (`PERCENTILE.EXC`/`QUARTILE.EXC`/`PERCENTRANK.EXC`), `SKEWP`, `KURTP`,
    `COVARIANCE.S`, `RANGE`, `PROB`, and the array-returning (now-spilling)
    `FREQUENCY`, `MODE.MULT`, `TREND`,
    `GROWTH`, `LINEST` and `LOGEST`. `LINEST`/`LOGEST` do **multiple** regression
    (several predictor columns), returning coefficients in Excel's right-to-left
    order; `TREND`/`GROWTH` are single-predictor.
- **Wave I — modern-Excel completeness** (two more oracle-tested pure-stdlib
  packs; the registry grew 519 → 562 eager, **575 names** in all):
  - **Everyday modern Excel** (`core/excel_modern.py`): **`TEXTSPLIT`** (spills
    a row/grid; multi-delimiter, `ignore_empty`, case-insensitive mode, pad
    value), `ARRAYTOTEXT`/`VALUETOTEXT`, **`XMATCH`** (exact / next-smaller /
    next-larger / wildcard; forward or reverse) and the classic **`LOOKUP`**
    (vector + array forms), `CEILING.MATH`/`FLOOR.MATH`, the workhorse
    **`SUBTOTAL`** (1–11 / 101–111) and **`AGGREGATE`** (1–19 with the
    ignore-errors options), `WORKDAY.INTL`/`NETWORKDAYS.INTL` (weekend numbers
    or a `"0000011"` mask), and the complex tail `IMTAN`/`IMCOT`/`IMSEC`/
    `IMCSC`/`IMSINH`/`IMCOSH`/`IMTANH`/`IMSECH`/`IMCSCH`/`IMLOG2`/`IMLOG10`.
  - **The dotted distribution family** (`core/dist_dotted.py`): the left-tail /
    density halves the legacy right-tail names lacked — `NORM.S.DIST`,
    `T.DIST`/`T.DIST.RT`/`T.DIST.2T`, `T.INV`/`T.INV.2T`, `CHISQ.DIST`/
    `CHISQ.INV`, `F.DIST`/`F.INV`, `CONFIDENCE.T` — plus real hypothesis tests:
    **`T.TEST`** (1/2 tails; paired, pooled or Welch), **`Z.TEST`**,
    **`F.TEST`** and **`CHISQ.TEST`** (with the `ZTEST`/`FTEST`/`CHITEST`
    legacy aliases), and the `FORECAST.LINEAR`/`SKEW.P`/`GAMMALN.PRECISE`
    dotted aliases.
  - **The info half of the context family** (`core/reffuncs.py`; 575 → **581
    names**): **`ISREF`**, **`ISFORMULA`**, **`FORMULATEXT`**, **`SHEET`**,
    **`SHEETS`** and **`CELL`** (`address`/`row`/`col`/`contents`/`type`/
    `filename`). These see the raw *reference* and the calling cell, so
    `EvalContext` gained two optional hooks the `Sheet` provides: a raw
    cell-source lookup (backing `ISFORMULA`/`FORMULATEXT`/`CELL`) and a
    sheet-index/count lookup (backing `SHEET`/`SHEETS`).
- **Wave D tail — bond & security financial functions**
  (`core/finance_bonds.py`; 22 new, → **584 eager / 603 names**), each pinned
  to the worked examples in the Excel documentation: the coupon-schedule
  family **`COUPPCD`/`COUPNCD`/`COUPNUM`/`COUPDAYBS`/`COUPDAYS`/`COUPDAYSNC`**
  (walking back from maturity with the end-of-month rule, day-count bases
  0–4), coupon-bond **`PRICE`**/**`YIELD`** (yield inverts price by bisection)
  and **`DURATION`**/**`MDURATION`**, the discounted-security family
  **`DISC`**/**`PRICEDISC`**/**`YIELDDISC`**/**`INTRATE`**/**`RECEIVED`**,
  interest-at-maturity **`ACCRINT`**/**`ACCRINTM`**/**`PRICEMAT`**/
  **`YIELDMAT`**, and the Treasury-bill trio **`TBILLEQ`** (including the
  long-bill semiannual-compounding form)/**`TBILLPRICE`**/**`TBILLYIELD`**.
  The odd-period functions (ODDF*/ODDL*) remain out of scope.
- **`LET`, `LAMBDA` and the functional helpers** (`core/lambda_fns.py`; →
  **611 names**) — modern Excel's named bindings and first-class functions:
  - **`LET(name, value, …, calculation)`** — sequential bindings (later values
    see earlier names, scopes nest and shadow); a LET whose calculation is an
    array *spills*. Powered by an `env` on `EvalContext` that the evaluator's
    `Name` branch consults before erroring — nested scopes are chained child
    contexts, so there is no AST rewriting.
  - **`LAMBDA(params…, body)`** — a first-class function value that closes
    over its defining scope. Used by passing it to a helper or by naming it
    via LET and *calling the name*: `=LET(f, LAMBDA(x, x*x), f(5))` → `25`
    (an unknown function name that matches a bound lambda invokes it). An
    un-applied lambda in a cell shows **`#CALC!`**, like Excel.
  - **`MAP` / `REDUCE` / `SCAN` / `BYROW` / `BYCOL` / `MAKEARRAY`** — the
    functional array helpers; MAP/SCAN/BYROW/BYCOL/MAKEARRAY spill and all
    compose inside aggregates (`=SUM(MAP(A1:A3, LAMBDA(x, x*x)))`).
  - Limitations (documented): no direct-call syntax `=LAMBDA(…)(args)`,
    binding names must not look like cell references (Excel's restriction
    too), and workbook-defined names take precedence over LET names.
- **HP-16C: the immediate bit/word keys are implemented** (were stubs) — `MASKL`,
  `MASKR`, `#B` (bit count), `ABS`, `ASR`, `RMD`, `1's`/`2's` complement, `SB`/
  `CB`/`B?` (set/clear/test bit) and `RLn`/`RRn`. Programming-mode keys (GTO/GSB/
  LBL/…) now report *"programming-mode key (no program memory)"* rather than a
  bare "not implemented".
- **HP-15C: hyperbolic, combinatorics and gradians** — `HYP`/`HYP-1` prefixes
  (sinh/cosh/tanh and inverses), `Cy,x`/`Py,x` (combinations/permutations) and
  the `GRD` angle mode now work; solver/matrix/program keys report a clear
  "needs program/solver memory" message.

### Changed
- **TUI: arrow keys navigate the sheet** alongside the vim keys `h`/`j`/`k`/`l`
  (and drive the function/file browser lists), so you don't have to use vi
  bindings to move around.
- **Code-isolation level is a menu item.** *Tools → Code isolation (sandbox)*
  offers **Off / Isolated / Strict** as checkable options (reflecting the
  current `code_isolation` setting), so the sandbox level is set from the UI
  rather than by editing settings or only via the command palette.
- **The Radio (RF/amateur-radio) menu moved under *Tools*** as a submenu, alongside
  *Scientific*, rather than a top-level menu.
- **The Help → About dialog is more concise** — a short capability summary
  instead of the previous multi-paragraph blurb.
- **The curses TUI works on Windows out of the box.** The `tui` extra now pulls
  in `windows-curses` (via a `sys_platform == 'win32'` marker, so it's a no-op on
  Linux/macOS), so `pip install abax[tui]` then `abax tui` just works — no more
  "curses is unavailable" notice.
- **Faster parallel test runs.** `pytest-xdist` and `pytest-timeout` are in the
  `dev` extra; `just test-fast` runs the whole suite across all cores
  (`pytest -n auto`) — the ~40-minute single-threaded suite finishes in a few
  minutes. (Made reliable by the GUI-window disposal fix below.)
- **Bulk load no longer double-scans cells.** `Sheet.set_cells_bulk` detects
  array-formula anchors inside its existing loop instead of a second full pass,
  restoring CSV/Parquet load speed after the spill engine landed (see
  [`benchmarks/rescout.md`](benchmarks/rescout.md)).

### Fixed
- **GUI tests now dispose their windows.** The `test_gui_*` fixtures built a
  `MainWindow` per test but never tore it down, so a long-lived process
  accumulated live windows until a later test that restyled the whole widget tree
  (the zoom test's repeated global `setStyleSheet`) crawled or segfaulted Qt — a
  pre-existing offscreen-Qt fragility (it reproduces on 0.1.2). The fixtures now
  yield-and-delete their window, and a conftest autouse pass sweeps up any strays,
  so the whole suite runs green in one process again and `just test-fast` is back
  to a plain `pytest -n auto`.

## [0.1.2] — 2026-07-01

### Changed
- **First-run optional-features chooser is truly one-shot.** Dismissing it via the
  window's close button or Esc (not just the Install / Skip buttons) now also marks
  it seen, so it never auto-opens again — matching the code-consent / terminal gate.
  It stays reachable on demand via *Tools → Install optional features*.
- **RF reference panel sends values to the grid** (like the calculator) — the bands
  / CTCSS dialog is now non-modal, and double-clicking a value (or selecting it and
  pressing "Send to cell") writes it into the current grid cell(s) as one undoable
  edit, so you can drop a band edge, wavelength, or PL tone straight into a sheet.
- **PyNEC (reference-grade NEC antenna solver) is now part of the full-fat set.**
  A new `nec` extra (`pip install abax[nec]`) and, since it's included in `all`, the
  background auto-installer now fetches **PyNEC** on a default install — but it stays
  out of `thin`. PyNEC is a compiled C++/SWIG extension without wheels on every
  platform, so the best-effort install can fail silently; abax then keeps using its
  built-in method-of-moments solver. `abax --deps` reports its status.
- **Renamed the project from `qcell` to `abax`.** The Python package
  (`qcell/` → `abax/`), all imports and CLI entry points (`abax`, `abax-kernel`),
  the environment-variable prefix (`QCELL_*` → `ABAX_*`), and the native file
  extension (`.qcell` → `.abax`) all change accordingly.
- **Tokenizer: function names with interior digits now parse** — a name like
  `DEC2BIN`/`BIN2DEC` was mis-lexed (`DEC2` as a cell reference, then `BIN`), because
  the ref pattern matched a letters-then-digits prefix even when more name characters
  followed. Ref-like tokens now require that no name character follows, so
  digit-infix function names tokenize whole (cell refs like `A1`/`Sheet1!A1` and
  trailing-digit names like `LOG10`/`ATAN2` are unchanged).
- **Menu reorganization** — with the RF/ham suite now sizeable, all of it moves out
  of *Tools → Scientific* into a **dedicated top-level `Radio` menu** (RF toolkit,
  Smith chart, antenna pattern, RF reference, I/Q → SVG, PyNEC solver); *Scientific*
  keeps the general-math tools (matrix, solver, signal, ODE, ML). Charting is
  consolidated under *Insert* (chart/graph + export-SVG, previously duplicated in
  *Data → Analyze*), *Data → Analyze* is now purely data-science (stats, SQL,
  profile, pandas, recode, pivot, goal-seek), the HTML-report export moves to *File*
  and workbook-compare to *Data*. Command palette and shortcuts are unchanged.
- **File manager: Worker-style button bank** — the dual-pane manager's toolbar is
  reorganized into Worker's two banks plus a utilities row. Row 1: **Home**, **F3
  View**, **F4 Edit**, **F5 Copy**, **F6 Move**, **F7 New dir**, **F8 Delete** (the
  function keys are live shortcuts); row 2: **/** (filesystem root), **All**,
  **Invert**, **Start prog**, **Duplicate**, **Reload**, **Find file**, **Dirsize**.
  New actions: view/edit a file in place, select-all / invert, duplicate into the
  same pane, run an ad-hoc program (with the `{dir}`/`{sel}`/… placeholders), and a
  recursive directory-size readout (new pure-stdlib `fileops.tree_size`).
- **Name-resolved formula ASTs are cached** — on a workbook with any defined name,
  every formula evaluation used to re-walk and rewrite its whole AST to substitute
  named ranges (on each `get_value`, defeating the parsed-AST cache), and the guard
  that gated it rebuilt a sorted list just to test emptiness. The name registry now
  carries an O(1) version counter, and each cell memoizes its name-resolved AST,
  re-resolving only when its formula text or the registry actually changes.
  Workbooks with no defined names skip the path entirely. No behaviour change.
- **`core/functions.py` split into a `functions/` package** (maintainability; no
  behaviour change) — the ~1850-line module becomes a package: the shared coercion
  toolbox (`helpers.py`), the spreadsheet-function implementations (`builtins.py`),
  the RF/ham domain functions (`rf.py`), and the two registries assembled in
  `__init__.py`. `FUNCTIONS` / `LAZY_FUNCTIONS` and the helper re-exports macros rely
  on are unchanged; a golden test pins the exact registry (201 + 6).
- **Formula-engine hot-path optimizations** — `RangeValue.flat()` memoizes its single
  materialization (a range flattened more than once in a formula — SUMPRODUCT, AND/OR,
  COUNTIF — is ~50× cheaper on the repeats); `Sheet.used_bounds()` (called on every
  grid refresh/export/render) walks the cell dict once instead of twice; and
  `CORREL`/`SLOPE`/`SUMPRODUCT` coerce each value once instead of repeatedly. No
  behaviour change.
- **Optional dependencies: a first-run chooser, then on-demand install** — a new
  `qcell/autodeps.py` installs optional packages (the data-science stack,
  Excel/Parquet I/O, the PTY terminal, Jupyter integration) in a best-effort
  background thread, attempted once per machine. On **first GUI launch** qcell shows
  a **chooser** that explains each optional feature and offers two presets —
  **Thin** (lean, ~25 MB) and **All** (everything, recommended) — plus a checkbox
  per feature, so the user decides what's fetched instead of it happening silently.
  The choice is remembered and re-openable from **Tools → Install optional
  features**. The heavy Bayesian stack (`pymc`) is now its own **`bayes`** extra
  (kept in `[all]`). Headless/TUI shows a one-time notice pointing at **`qcell
  deps`** (install everything) or `pip install qcell[…]`. Controls: the
  `auto_install` / `deps_prompted` settings and the `QCELL_NO_AUTOINSTALL`
  environment variable. The Qt GUI binding is the one thing not auto-installed (you
  need it to launch the GUI). `qcell --deps` reports the state and package count.
- **Optional numpy aggregate accelerator** — when numpy is installed, `SUM`,
  `AVERAGE`, `MIN`, `MAX`, `PRODUCT`, `SUMSQ` and `COUNT` over a large
  (≥4096-cell) range that is wholly finite-numeric are reduced with numpy's
  vectorized kernels (~3–4× faster than the Python loop). The accelerator lives in
  the engine layer (`engine/npkernel.py`) and is injected through the
  `qcell._runtime` seam, so the stdlib core never imports numpy. Any range with
  text, blanks, errors or NaN transparently falls back to the exact stdlib
  reducer, so results are unchanged — this is pure speed.
- **`mixin_document` split** (maintainability; no behaviour change) — the
  ~900-line document mixin is now two: file lifecycle (new/open/save/import, the
  background `IOWorker` plumbing, recent-files and window title) moves to a new
  `DocumentIOMixin` in `gui/mixin_io.py`, leaving `DocumentMixin` focused on the
  table↔sheet sync and cell-editing surface. The window composes both; no public
  behaviour changes.
- **Aggregate fast-path** — `SUM`, `AVERAGE`, `MIN`, `MAX`, `PRODUCT`, `MEDIAN`,
  `SUMSQ`, `COUNT` and the descriptive-stats family now walk a range **once**,
  building only the numeric list instead of materializing the full value list and
  then scanning it twice. For a large range (e.g. `SUM(A1:A100000)`) that removes
  two whole-range allocations. Behaviour is byte-for-byte identical — a property
  test pins it against the previous implementation over thousands of random inputs
  (errors, booleans, text, blanks, nested ranges), and a benchmark gate guards the
  speed.

### Added
- **Reference / context functions** — `ROW`, `COLUMN`, `ROWS`, `COLUMNS`, `OFFSET`,
  `INDIRECT` and `ADDRESS` (`core/reffuncs.py`). These need the *calling cell* and the
  raw argument **reference** (ROW(A1) is 1, not A1's value), so the evaluator gained a
  third calling convention: an `EvalContext` (the 0-based calling cell + resolver) is
  threaded through evaluation and handed to a `CONTEXT_FUNCTIONS` registry. OFFSET and
  INDIRECT return live ranges that compose inside aggregates (`SUM(OFFSET(A1,0,0,3,1))`).
- **~180 new formula functions toward Excel / Gnumeric parity** (223 → 405) across
  five pure-stdlib packs, each registered into the `functions/` package:
  - **Math / trig / info** (`core/math_fns.py`, 43): hyperbolic & reciprocal trig
    (SINH…COTH, SEC/CSC/COT), EVEN/ODD/MROUND/QUOTIENT/SQRTPI, COMBIN/COMBINA/
    PERMUT/PERMUTATIONA/MULTINOMIAL/FACTDOUBLE, SUMX2MY2/SUMX2PY2/SUMXMY2/SERIESSUM,
    ROMAN/ARABIC/BASE/DECIMAL, GAMMA/GAMMALN, and the IS*/N/TYPE/ERROR.TYPE family.
  - **Statistics & distributions** (`core/stats_dist.py`, 46): the distribution set
    (BINOM/NEGBINOM/POISSON/HYPGEOM/EXPON/GAMMA/BETA/WEIBULL/LOGNORM, dist + inverse,
    legacy and dotted names), DEVSQ/AVEDEV/AVERAGEA/TRIMMEAN/PERCENTRANK/STANDARDIZE/
    STEYX/PEARSON/FISHER, RANK.EQ/RANK.AVG, and the conditional aggregates
    **SUMIFS/COUNTIFS/AVERAGEIFS/MAXIFS/MINIFS**.
  - **Text & date/time** (`core/text_datetime_fns.py`, 19): TEXTJOIN/TEXTBEFORE/
    TEXTAFTER/CLEAN/UNICHAR/UNICODE/DOLLAR/FIXED/NUMBERVALUE; TIME/TIMEVALUE/
    DATEVALUE/EOMONTH/WORKDAY/NETWORKDAYS/WEEKNUM/ISOWEEKNUM/YEARFRAC/DAYS360.
  - **Financial** (`core/finance_fns.py`, 25): the time-value-of-money set
    (FV/PV/PMT/IPMT/PPMT/NPER/RATE), cashflow analysis (NPV/IRR/XNPV/XIRR/MIRR/
    CUMIPMT/CUMPRINC), depreciation (SLN/SYD/DB/DDB/VDB) and EFFECT/NOMINAL/
    DOLLARDE/DOLLARFR/PDURATION/RRI.
  - **Engineering & database** (`core/engineering_fns.py`, 39): base conversions
    (BIN/OCT/DEC/HEX, all 12), bitwise (BITAND/OR/XOR/LSHIFT/RSHIFT),
    DELTA/GESTEP/ERF/ERFC and Bessel (BESSELJ/Y/I/K), and the database D-functions
    (DSUM/DCOUNT/DCOUNTA/DAVERAGE/DMAX/DMIN/DGET/DPRODUCT/DSTDEV/DSTDEVP/DVAR/DVARP).
  - Plus **16 modern dotted aliases** (STDEV.S, VAR.P, NORM.DIST, PERCENTILE.INC,
    COVARIANCE.P, CHISQ.DIST.RT, …) for existing legacy-named functions.
  Each function is oracle-tested against documented Excel/LibreOffice values;
  the shared criteria engine (`core/criteria.py`) backs SUMIF/*IFS/D-functions.
- **SQL over sheets** (*Data → Analyze → SQL query*) — run SQL against the workbook:
  each sheet becomes an in-memory SQLite table (first row = headers, types inferred),
  so `SELECT` / `JOIN` / `GROUP BY` work across sheets; results view in a grid and
  drop into a new sheet. Console `sql(query)`. Pure-stdlib `core/sqlsheets.py`.
- **Column profiler** (*Data → Analyze → Profile columns*) — a per-column report
  (dtype, count, missing, unique, and numeric min/max/mean/median/std) written to a
  new sheet. Console `describe()`. Pure-stdlib `core/profile.py`.
- **SVG charts** (*Data → Analyze → Export chart as SVG*) — pure-Python line / bar /
  scatter / histogram charts with axes and legend (`core/science/chartsvg.py`);
  export the selection or use `chartsvg` in the console.
- **ADIF ham logbook** — open and save `.adi`/`.adif` amateur-radio logs
  (`core/io/adif_io.py`), so File → Open / Save As round-trip a logbook through a sheet.
- **DXCC callsign lookup** — a `DXCC(callsign)` formula function (e.g. `=DXCC("W1AW")`
  → `United States`) backed by a 378-prefix table (`core/science/dxcc.py`); handles
  portable prefixes and operational suffixes.
- **Dynamic-array functions** — `XLOOKUP`, `UNIQUE`, `SORT`, `FILTER` and `SEQUENCE`
  (pure-stdlib `core/arrayfuncs.py`). They return lists that compose inside the
  existing aggregates, so `=SUM(UNIQUE(B1:B4))`, `=COUNT(FILTER(A1:A9, B1:B9>0))` and
  `=SUM(SEQUENCE(5))` work without a spill grid.
- **Goal Seek** (*Data → Analyze → Goal seek*) — set a target cell to a chosen value
  by solving for one input cell (secant with a bracketing-bisection fallback,
  `core/goalseek.py`); the original value is restored if it can't converge.
- **I/Q constellation export** (*Scientific → I/Q constellation → SVG*) — read a
  two-column (I, Q) selection and export the constellation as an SVG, reporting
  power in dBFS. Backed by `core/science/iq.py` (constellation / eye-diagram / EVM /
  power), available in the console as `iq`.
- **Workbook compare** (*Data → Analyze → Compare workbook*) — diff the current
  workbook against another file into a new **Diff** sheet (added / removed / changed
  cells, per-sheet, with a summary). Pure-stdlib `core/wbdiff.py`, console `wbdiff`.
- **HTML report export** (*Data → Analyze → Export as HTML report*) — write the whole
  workbook to a standalone, escaped HTML document (`core/io/html_report.py`, console
  `html_report`).
- **Import from URL** (*File → Import from URL*) — download a remote data file
  (CSV, JSON, Excel, Parquet, …) and open it; the extension is guessed from the URL
  or content type and the file is loaded through the same dispatch as File → Open.
  The download and parse run off the UI thread. Pure-stdlib `core/io/urlfetch.py`,
  console `urlfetch`.
- **Radio math — 16 new RF formula functions** (`core/science/rf_math.py`):
  resonant-circuit component values (`CFROMXC`, `LFROMXL`, `RESONANTC`,
  `RESONANTL`), loaded-Q / bandwidth (`QBW`, `BWQ`), single-layer air-core inductor
  design via Wheeler (`AIRCOILL`, `AIRCOILN`), toroid design from an AL value
  (`TOROIDL`, `TOROIDN`), quarter-wave matching-transformer impedance (`QWMATCH`),
  SWR from forward/reflected power (`SWRPWR`), full-wave loop length (`LOOPLEN`),
  parabolic-dish gain and beamwidth (`DISHGAIN`, `DISHBW`), and Doppler shift
  (`DOPPLER`). SI base units, with function-browser signatures.
- **RF reference panel** (*Scientific → RF reference (bands / CTCSS)*) — a
  filterable view of the US amateur band plan (with width and mid-band wavelength)
  and the 50 EIA CTCSS tones; "Bands → new sheet" drops the band plan into the
  workbook.
- **Optional PyNEC solver** (*Scientific → Solve NEC deck (PyNEC)*) — when the
  optional `PyNEC` package is installed, solve a NEC antenna deck for reference-grade
  feed impedance (`engine/necpy.py`); the built-in method-of-moments solver continues
  to work without it.
- **Budgeting tools** (*Tools → Budget wizard*) — a guided dialog to set up and
  track expenses: enter monthly income, seed categories from the **50/30/20 rule**
  (or start blank), tweak the amounts, and *Create budget sheet*. It drops a **live
  budget worksheet** into the workbook — a Category / Budgeted / Spent / Remaining
  table where **Spent is a `SUMIF`** over an Expenses log and Remaining is
  `Budgeted − Spent`, so logging an expense updates the budget through qcell's own
  formula engine. Backed by a new pure-stdlib `core/budget.py` (model + worksheet
  builder), fully tested including an end-to-end recompute.
- **Dual-pane file manager** (*Tools → File manager*, `Ctrl+Shift+F`) — a Worker /
  Directory Opus-style browser: two independent panes where operations act on the
  active pane's selection with the other pane as the target. Copy / move / delete /
  rename / new-folder, one-click **`.zip` and `.tar.gz` creation** and safe
  extraction, and recursive **find** by name glob and file contents. A row of
  **configurable command buttons** runs shell commands with `{dir}` / `{path}` /
  `{name}` / `{sel}` / `{dest}` placeholders (Worker scripts these in Lua; qcell
  keeps it in Python). Built on new pure-stdlib core modules — `core/fileops.py`,
  `core/archive.py` (zip-slip/tar-slip-safe), `core/filesearch.py`,
  `core/fmbuttons.py` — each fully tested without a GUI.
- **Editable sheet widget (Jupyter roadmap Phase 3)** — `qcell/widget.py` exposes a
  qcell sheet as an interactive grid inside a notebook via **anywidget**:
  `sheet_widget(sheet)` renders an editable HTML table whose cell edits round-trip
  back into the live sheet and recompute formulas. The data-sync core
  (`sheet_state` / `apply_edit` / `apply_edits`) is plain, tested functions over a
  Sheet; anywidget is imported only when the widget is built, so it stays opt-in.
- **qcell as a Jupyter kernel (Jupyter roadmap Phase 2)** — a new `qcell/kernel.py`.
  Its brain, `QcellShell`, runs notebook cells in the qcell console namespace over
  a workbook and returns results already in Jupyter execute-result shape (a
  `richdisplay` mime-bundle + captured stdout), so a Sheet renders as an HTML table
  in JupyterLab. `install_kernelspec()` registers the "qcell" kernel; `python -m
  qcell.kernel` launches it. ipykernel is an **opt-in** dependency, imported only
  at launch — the default lightweight JSON console is unchanged. The shell and
  kernelspec are fully tested; the thin ZMQ glue activates with ipykernel.
- **Notebook validation (Jupyter roadmap Phase 1)** — `engine/nbvalidate.py` checks
  a notebook against the real **nbformat** schema when it's installed, and against
  focused stdlib structural checks otherwise (nbformat version, cell types, the
  4.5 per-cell `id`, code-cell `outputs`/`execution_count`). A regression test pins
  that qcell's own `.ipynb` export always validates.
- **Rich display protocol (Jupyter roadmap Phase 1)** — a new `core/richdisplay.py`
  implements the IPython display protocol (`_repr_mimebundle_` plus the per-format
  `_repr_html_` / `_repr_markdown_` / … hooks, with a `text/plain` fallback). The
  embedded Python console now echoes expression results through it, so an object
  with a rich representation prints readably instead of an opaque `repr` — a
  **Sheet shows as a Markdown table** in the console (and as HTML in Jupyter). Sheets
  gained `_repr_markdown_` for the compact console view.
- **Jupyter notebook fidelity (roadmap Phase 0)** — `.ipynb` export is now valid
  **nbformat 4.5** (per-cell `id`s) and **round-trips losslessly**: the full workbook
  envelope (formulas, multiple sheets, names, styles) rides in the notebook metadata
  and is restored on import, with a graceful markdown-table fallback for foreign
  notebooks. Sheets gained `_repr_html_` so they render as a grid in Jupyter /
  IPython / rich-display contexts. (See the Jupyter compatibility roadmap.)
- **Autocomplete & tab-completion, everywhere** — formula completion now offers the
  workbook's **defined names and sheet names** plus `TRUE`/`FALSE` (not just
  function names); the **in-cell editor** gained the same popup completion as the
  formula bar; the **TUI** completes names/sheets too; and the **Python console**
  gained **Tab completion** over its namespace, Python keywords, and builtins.
  Functions still complete with a trailing `(`; names/sheets/constants insert bare.
- **Ham-radio reference data** — a new `core/science/rf_bands.py` (US Part 97 band
  plan + the 50 standard EIA CTCSS tones) with three formula functions:
  `HAMBAND(freq_hz)` (frequency → band name, e.g. 14.1 MHz → `20m`),
  `CTCSSTONE(n)` (tone number 1–50 → Hz), and `NEARESTCTCSS(freq_hz)` (snap a
  measured tone to the nearest standard).
- **RF / ham-radio formula functions** — ~39 functions backed by a new
  `core/science/rf.py` (pure stdlib): power/level (`DBM2W`, `W2DBM`, `DBADD`,
  `DBUV2DBM`, `SUNIT2DBM`, `NOISEFLOOR`, `NF2NT`…), transmission line & matching
  (`VSWR`, `RETURNLOSS`, `REFLCOEF`, `MISMATCHLOSS`, `Z0COAX`, `VELFACTOR`), link
  budget & propagation (`FSPL`, `FRIIS`, `EIRP`, `FRESNEL`, `RADIOHORIZON`,
  `SKINDEPTH`), reactance/resonance (`XL`, `XC`, `RESFREQ`), wavelength/antenna
  (`WAVELENGTH`, `WL2FREQ`, `DIPOLELEN`, `MONOPOLELEN`, `DBI2DBD`/`DBD2DBI`), and the
  **Maidenhead grid locator** (`GRIDSQUARE`, `GRIDLAT`/`GRIDLON`, `GRIDDIST`,
  `GRIDBEARING`). SI units, with arg-hint signatures; documented in
  [`docs/rf-toolkit.md`](docs/rf-toolkit.md).
- **RF toolkit dialog** (*Tools → Scientific → RF toolkit*) — a mode-switching form
  for **link budget**, **coax line**, **antenna dimensions**, and **L-network
  matching**, with results shown in both metric and imperial where it helps
  (antenna lengths in m and ft).
- **Smith chart** (*Tools → Scientific → Smith chart*) — a QPainter Smith chart that
  plots a load impedance and its reflection coefficient, reports VSWR / return loss,
  and computes the two L-network matching solutions.
- **NEC `.nec` antenna-deck I/O** — `core/science/nec.py` reads and writes NEC2
  decks (GW/GE/EX/FR cards, comments; unknown cards noted and skipped), scaling
  the metre geometry to wavelengths via the frequency card, and solves them with
  the built-in MoM. Round-trips losslessly and reproduces the direct solver, so
  qcell can exchange wire-antenna models with NEC tools (4nec2, EZNEC, xnec2c).
  Available in the console as `nec`.
- **General 3-D multi-wire MoM (antenna Phase C)** — `core/science/wire_mom.py`
  generalizes the dipole solver to arbitrary polyline wires in 3-D: bent wires,
  V / inverted-V antennas, and multi-element parasitic arrays (Yagi-Uda). Adds the
  segment-tangent dot product to the vector-potential term and a midpoint-rule
  far-field (`radiation_vector`, `far_field_intensity`, `front_to_back_db`).
  Validated: it reproduces the dedicated dipole solver to 1e-4, gives the correct
  figure-8 dipole pattern, and a reflector+driven+director **Yagi beams forward at
  ~11 dB front-to-back** with a coupled driven impedance — all from first
  principles. Available in the console as `wire_mom`.
- **Thin-wire Method of Moments (antenna Phase B)** — `core/science/mom.py`: a real
  multi-segment MoM for a center-fed dipole. The current is expanded in
  piecewise-sinusoidal basis functions, the EFIE is tested Galerkin-style (kernel
  integrated by Gauss-Legendre quadrature; a stdlib complex Gaussian solver), and
  the feed impedance is read off the solved current. With a single basis it
  reproduces the induced-EMF impedance to 5 significant figures (a rigorous
  correctness check); with a finer mesh it converges to the physically-correct
  ~85 + 45j Ω of a real 0.5 λ dipole (just past resonance), in agreement with NEC.
  Available in the Python console as `mom`. The next antenna step is bent/multi-wire
  geometries and a PyNEC adapter.
- **Dipole input impedance (induced-EMF method)** — `core/science/antenna_impedance.py`
  computes the center-fed thin-wire dipole impedance in closed form (sine/cosine
  integrals), reproducing the textbook half-wave result **73.1 + j42.5 Ω** and the
  finite-radius shortening to resonance (X = 0 near 0.47–0.48 λ). Formula functions
  `DIPOLER` / `DIPOLEX` (input R / X), `RADRESIST` (radiation resistance) and
  `RESONANTLEN` (resonant length vs wire radius). This analytic model is the
  validation oracle for the multi-segment Method-of-Moments solver above.
- **Antenna pattern math (Phase A)** — `core/science/antenna.py`: analytic far-field
  patterns for centre-fed dipoles and uniform linear arrays (array factor), with
  numerically-integrated directivity/gain (dBi), half-power beamwidth, and polar
  pattern sampling — the first step toward full Method-of-Moments / NEC modeling.
- **Antenna pattern viewer** (*Tools → Scientific → Antenna pattern*) — a QPainter
  polar plot of the analytic patterns (half-/full-wave dipole, uniform linear array)
  with directivity (dBi) and half-power beamwidth readout. The plot now **re-renders
  live** as you edit N / spacing / phase (not only on the Plot button), and it can
  **export the pattern as SVG** (pure-Python `antenna.polar_svg`) or **export a NEC
  `.nec` deck** of the geometry (dipole, or an N-element dipole array with the
  progressive phase as complex feed voltages) at a chosen frequency.
- **Welch power-spectral-density estimate** — `core.science.spectral.welch_psd`
  (averaged Hann-windowed periodograms; lower-variance than a single FFT). Real
  input gives a one-sided PSD; **complex I/Q** input gives the two-sided spectrum
  sorted over −fs/2…+fs/2 — so positive and negative offsets of a quadrature radio
  signal are distinguished. Exposed in the **Signal / data tool** as *Welch PSD dB*,
  where a **two-column selection is read as I/Q** (first column I, second Q).

## [0.1.1] — 2026-06-30

### Added
- **Right-click context menu on the grid** — clipboard (cut/copy/paste, copy as
  Markdown), Insert/Delete row·column, clear, a Format submenu (bold/italic/
  underline, text/fill colour, clear styles), a Number-format submenu, conditional
  format, and a Data submenu (sort, fill series, recode/clean, open selection in
  pandas). All wired to the existing actions.
- **Searchable clipboard history** (`Ctrl+Shift+V`) — a `rofi`/`dmenu`-style palette
  over the copy history: type to fuzzy-filter, Enter pastes the entry at the cursor
  (pinned entries first). Pin/remove/clear live in **Manage clipboard…**.
- **Command palette** redesigned as a `rofi`/`dmenu`-style panel: a search box over
  a live fuzzy-filtered list, fully keyboard-driven (↑/↓, PageUp/Down, Enter, Esc).
- **Base-aware calculator send** — on the programmer (HP-16C) model, *Send to cell*
  writes the value in the current base as **bare digits** (`FF`, `377`, `1010`)
  instead of converting to decimal; decimal mode still sends a plain number.
- **OpenDyslexic now applies across the UI** — menus, dialogs, the grid cells, and
  the Python console (the calculator LCD, painted faceplates, and the terminal keep
  their own fonts).
- **Calculator choice persists** — the chosen model and faceplate style are saved
  (`calc_model` / `calc_style`) and restored on next launch.
- **Install profiles & granular extras** — new `thin` (lean desktop, no heavy data
  libraries) and `all` (everything) extras, plus `terminal`, `parquet`, and
  `science`. Documented installed-size tiers (core < 1 MB, GUI/thin ~0.22 GB,
  all ~0.9 GB; comparable on Windows and Linux).
- Guard so a *Send to cell* re-anchors and scrolls the target into view and reports
  its A1 address (keeps the write visible behind a floating calculator).

### Changed
- **Codebase reorganized into logical subpackages** (maintainability; no behaviour
  change): the flat `core/` is grouped into `core/io` (tabular adapters),
  `core/calc` (calculator engines), `core/science` (numeric/stats/ML), and
  `core/format` (cell formatting); `gui/` gains `gui/dialogs`, `gui/grid`,
  `gui/calc`, and `gui/console`; the `tui.py` monolith becomes a `tui/` package
  (capabilities / themes / commands / editor / keys / render / app). The
  spreadsheet engine and formula machinery stay at `core/` root. Heads-up for code that imports qcell internals: module paths
  moved accordingly (e.g. `qcell.core.csv_io` → `qcell.core.io.csv_io`); the public
  CLI/GUI/formula behaviour is unchanged.
- **GUI dependency is now `PySide6-Essentials`** (no QtWebEngine/Addons) — a
  GUI-only install drops from ~0.65 GB to ~0.22 GB.
- Calculator model list reordered linearly: **Algebraic → HP-12C/15C/16C →
  TI-82/83/84/84 CE** (default model unchanged: HP-16C).
- Calculator "Send to cell(s)" button/menu/palette entries → singular **"Send to
  cell"**; the About box now names the built-in calculators.
- **Help → Keyboard shortcuts** is now a searchable `rofi`/`dmenu`-style palette
  (type to filter by action or key; Enter launches the action), replacing the
  static text dump.
- The code-execution **consent prompt** is clearer: it explains the console runs in
  its own sub-process and suggests a virtual environment for stronger isolation.
- **First launch opens to a clean grid** — the calculator, Python console, and
  terminal no longer auto-open, so a first run isn't a stack of panels and the
  consent prompt only appears when you actually open the console/terminal. Open the
  full layout any time via **View → Open default workspace** (or the panels'
  shortcuts: `Ctrl+K`, `Ctrl+Shift+Y`, `` Ctrl+` ``).

### Fixed
- **Grid copy/cut/paste reliability** — the grid view now handles `Ctrl+C`/`Ctrl+X`/
  `Ctrl+V` directly, so they work even when a focused cell editor or an ambiguous
  menu shortcut would otherwise swallow them.
- **Right-click targets the clicked cell** — right-clicking a cell outside the
  current selection now moves to it (Excel/gnumeric behaviour), so context-menu
  Paste / Clear / Format act where you clicked rather than on the copy source.
- **Menu/label text mangled under OpenDyslexic** — the accessibility font has no
  glyphs for `… → › · ↑ ↓ ● ○`, so Qt fell back to a CJK font with overlapping
  metrics. All rendered GUI labels (menus, the keyboard-shortcuts palette, status
  indicators, dialogs) are now ASCII; the painted calculator faceplates keep their
  own glyphs.
- **Menus/lists pin an explicit UI font** — the theme stylesheet set a font *size*
  with no *family*, so the default (non-OpenDyslexic) chrome could fall back to a
  poorly-hinted font that renders even ASCII text with overlapping metrics. The
  chrome now requests a cross-platform sans-serif stack (Segoe UI / Helvetica Neue /
  Cantarell / DejaVu Sans / …); the monospace console/terminal are untouched, and
  the layer steps aside when OpenDyslexic is enabled.
- **Named ranges and data-validation ranges now follow row/column insert & delete.**
  Previously only cell formulas and conditional-format rules were adjusted, so a
  named range like `Vals = A1:A3` (or a validation region) kept pointing at stale
  coordinates after rows/columns shifted above it. They now shift, clamp on partial
  deletion, and drop when wholly deleted — consistent with formula references. A new
  `test_layering.py` also pins the core/engine/gui import seam after the reorg.
- **Intermittent crash when scrolling quickly** — model growth is now deferred out
  of the scrollbar signal (`QTimer.singleShot`) instead of mutating the model
  mid-scroll.
- **OpenDyslexic now reaches the grid cells** — applied via the cell font role (a
  QSS font-family on the view wasn't honored by the item delegate's painter).
- **OpenDyslexic font download 404** — the fetch URL pointed at the upstream
  `master` branch (renamed to `main`); re-pinned to an immutable commit SHA.

### Removed
- **QtWebEngine + MathJax live equation preview** — too heavy for the install size.
  The equation editor keeps its live Unicode preview and MathML output (pandoc, or
  a built-in subset converter).

### Known issues
- On some font configurations the **Help → Keyboard shortcuts** menu item can still
  render with overlapping/garbled glyphs. The shortcut labels are plain ASCII and the
  chrome pins a sans-serif font, so this looks like a platform menu-rendering quirk
  rather than a content problem; it is cosmetic — the action and the F1 shortcuts
  palette work normally. Tracked for a future release.

## [0.1.0] — 2026-06-29

Initial public release.

- A keyboard-first statistics and data-science workstation built on a scriptable
  spreadsheet: Qt desktop GUI (default), a vim-style curses/Textual TUI, and a
  headless CLI.
- ~150 formula functions (aggregate, stats, statistical distributions, lookup,
  text, date, engineering); cross-sheet references; errors-as-values.
- Wide tabular I/O — CSV/TSV, Excel, ODS, Parquet, SQLite, XML, Markdown, Jupyter,
  R, JSON Lines, and the native `.qcell` envelope.
- Built-in analysis, pivot/recode, graphing, ML tools, a pandas hand-off, RPN /
  graphing / algebraic calculators, macros + UDFs + recording, and an embedded
  Python console.
- Stdlib-only core; every heavier capability is an optional dependency with a
  graceful fallback. Licensed **GPL-3.0-or-later** (PySide6/LGPL default binding).
- Tag-driven CI builds and publishes the wheel, sdist, and `qcell.pyz` to GitHub
  Releases.

[0.1.3]: https://github.com/leavesofgrass/abax/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/leavesofgrass/abax/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/leavesofgrass/abax/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/leavesofgrass/abax/releases/tag/v0.1.0
