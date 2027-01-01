# Accessibility

This page says what works with a screen reader and a keyboard in the abax
desktop app, how it is tested, and what does not work yet.

**Read this first:** no one has tested this release with NVDA, JAWS or a
Braille display. The behavior below is what the code and its automated tests
do. It is not a report of what you will hear or feel.

## Use the default Qt binding

abax draws its window with Qt, through one of two Python bindings.

- **PySide6 is the default.** `pip install "abax[gui]"` installs it.
- **PyQt6 has reduced accessibility.** `pip install "abax[gui-pyqt]"` installs
  it. PyQt6 does not provide the Qt accessibility classes that abax uses to
  ask a screen reader to speak. So no announcements are made: not results, not
  errors, not mode changes, and not "Read status".

When announcements are not available, the status bar says
`Announcements need PySide6` at startup.

abax picks PySide6 when both are installed. Setting the environment variable
`ABAX_QT_BINDING=PyQt6` forces PyQt6. Announcements also need Qt 6.8 or later.
abax has not been tried with a screen reader on either binding.

## Control names

Every dialog and every project view gives its controls spoken names. An
automated audit checks this, and no file is listed as unfinished. The audit
cannot say whether a name is a good one. See
[What is tested](#what-is-tested-and-how).

Some project views are visual only. See [Project views](#project-views).

## Announcements

abax shows messages in the status bar. It also asks the screen reader to speak
many of them.

- **Results** (something finished or changed) wait for current speech.
- **Progress** messages wait too, and are spoken at most once every two
  seconds.
- **Errors and mode changes** interrupt current speech.
- **Echoes**, such as the address of the cell you moved to, are shown and not
  spoken. The screen reader already names the cell.

The same words twice in a row, within a second and a half, are spoken once.
Errors and mode changes are never dropped this way.

Choose how much is spoken in *Edit, Preferences, Accessibility,
Announcements*:

- **All messages** (the default).
- **Errors and mode changes only**.
- **None**.

This setting never changes what is shown.

## Error messages

In the main window, an error message starts with `Error:`, then the fact. Not
every dialog uses that word yet. Some show a warning box instead.

A mistyped cell or range is refused, and nothing is run. The warning reads
`Not a cell: X` or `Not a range: X`, where `X` is what you typed. This covers
the matrix, signal, statistics, ML and pivot dialogs. The ODE solver says
`Not a cell: X` for its output cell.

The numerical solver and the ODE solver say it in words when they divide by
zero or the numbers grow too large.

## Read status

Press `Ctrl+Shift+R`, or choose *Help, Read status*, to hear the last error or
result again. It is also shown again in the status bar. If there is no error or
result yet, you hear the last message.

"Read status" speaks at every announcement level, because you asked. Mode
names and focus area names do not replace what it reads. We have not checked
whether NVDA or JAWS use this key for something else.

## Modes and vim keys

The grid starts in **Insert** mode, where typing edits the cell. Vim keys are
on by default, and add two more modes.

- Press `Escape` in the grid to enter **Normal** mode. Letters are commands.
- Press `i` in Normal to go back to Insert.
- Press `v` in Normal to enter **Visual** mode. Movement extends the selection.
  Press `v` or `Escape` to return to Normal.

Each change is announced: "Insert mode", "Normal mode" or "Visual mode". The
status bar also shows the mode in words. In Visual mode, the new range is
announced, for example "A1 to A3, 3 cells".

Opening and closing a cell editor is not announced as a mode. The screen reader
names the editor, or the cell, as focus moves.

To start in Normal mode, set *Edit, Preferences, Appearance, Mode at start*. It
takes effect at the next launch. In Normal, abax says so once, when the window
first becomes active.

To turn vim keys off, choose *View, Toggle vim mode*. The grid then stays in
Insert mode. See the [GUI guide](gui-guide.md#keyboard-modes-and-vim-keys) for
all the keys.

## Moving around the window

`F6` moves to the next area and `Shift+F6` to the previous one. The order is:

1. The cell grid.
2. The formula bar.
3. The name box.
4. Each open docked panel that can take focus.

The name of the area is announced. The calculator is a separate window, so `F6`
does not stop at it.

The formula bar saves only when you press `Enter`. If you leave it with `F6` or
`Tab`, abax says "Formula kept, not entered". The text stays in the bar, so you
can go back and press `Enter`. It is lost if you move to another cell.

## Command palette

Press `Ctrl+Shift+P`, or `:` in Normal mode. Type part of a command name. After
you stop typing, the number of matches and the chosen command are announced.
The up and down arrows announce the command and its place, such as "2 of 5".
`Enter` runs it and `Escape` closes the palette.

"Read status", "Next area", "Previous area" and "Toggle vim mode" are all in
the palette.

## Cells

A cell is named by its address and value. Its description adds, when they
apply:

- the formula;
- "has comment";
- the conditional formats that match, such as "format: greater than 100".

A color scale also says where the value falls: lowest, highest, or a percent.

## High contrast

Turn on *Edit, Preferences, Accessibility, High-contrast mode*. It applies at
once, and abax says "High contrast on". It uses the High contrast theme without
forgetting your own theme. Turn it off to get your theme back.

While it is on, choosing another theme saves your choice but does not show it,
and abax says so.

## Color

abax aims never to use color as the only signal, and it does not meet that aim
everywhere.

Where words or shapes are also given:

- The saved state and the mode are words in the status bar.
- Conditional format matches are in the cell's description.
- New color scales run from blue through near-white to orange.
- Charts in the built-in SVG style add dashes and markers to their colors.

Where color is still the only signal **on screen** is listed under
[Known gaps](#known-gaps).

## Charts in the window

An embedded chart can take keyboard focus. It is named after its title, or its
kind and range. Its description is the chart's one-line summary.

- Choose *Insert, Next chart*, or run "Next chart" from the command palette.
  It scrolls to the chart and says its name and number, such as "chart 1 of 2".
- `Enter` or `F2` opens the chart data.
- `Ctrl` with an arrow key moves the chart one cell.
- `Tab`, `Shift+Tab` or `Escape` returns to the grid.

Clicking a chart with the mouse also moves focus from the grid to the chart.

The chart data window has a summary, a description and a table. Its buttons are
**Copy description**, **Data to new sheet** and **Save CSV**. **Data to new
sheet** can be undone in one step.

The grapher and the business chart dialog have a **Chart data** button that
opens the same window.

## File notes

When an Excel file loses or changes something on open or save, abax says how
many notes there are and lists them. To read the list again, choose *File, File
notes*, or run "File notes..." from the command palette. See
[File formats](file-formats.md#notes-about-what-is-lost).

## Project views

These work from the keyboard:

- **Kanban:** the arrow keys move focus from card to card.
- **Card:** `Tab` reaches the cards.
- **Calendar:** the arrow keys move from day to day.
- **Resources:** `Enter` on a workload cell speaks its tasks. A cell over
  capacity says "over capacity".

`Enter` on a Kanban card, a card or a calendar day does not open anything in the
project panel yet. Read and edit tasks in the project's sheet.

The **Gantt**, **Timeline** and **Roadmap** charts are visual only. Their
descriptions say so.

## Charts in words

The command `abax chart` reads the charts in a saved workbook as text. It does
not need the window.

```text
abax chart report.abax
abax chart report.abax --chart 1 --table
abax chart report.abax --chart 1 --csv
abax chart report.abax --json
```

- With one chart, it prints a short summary and a longer description.
- With several, it lists them with their summaries. Pick one with `--chart`,
  by number, id or title.
- `--table` prints the chart's data as text. `--csv` prints it as CSV.
- `--json` prints all of this for every chart, or for the one you picked.

The exit code is 0 when done, 1 when the file has no charts, and 2 on an error.

Charts drawn by the built-in SVG renderer also carry a title and a description
inside the SVG file.

## Antenna plots, Smith chart and circuit graphs

These drawings can take keyboard focus and have a description in words.

On an **antenna pattern** plot:

- `Left` and `Right` move 5 degrees. `Up` and `Down` move 1.
- `Home` goes to the start and `End` to the last bearing.
- `P` goes to the peak.

Each stop is announced, for example "Bearing 90, gain 5.2 dBi". The numbers
depend on the pattern. If you hold a key down, only the stop where you let go
is spoken.

On the **Smith chart**, the arrow keys step along the chosen matching network.
`Home` and `End` go to its ends. Each step says the impedance and the VSWR.

The circuit calculator and RF exposure graphs take focus and describe their
data.

## Calculators

- Finished results and errors are announced. Digits are not.
- `Space` reads the display. So does the **Read display** button.
- Type digits and operators on your keyboard. The focused calculator's
  description says which keys it takes.
- The painted keys also exist as named buttons that a screen reader can find
  and press. `Tab` skips them.

See [Calculators](calculators.md).

## What is tested, and how

Automated tests run Qt without a screen (the `offscreen` platform). They check:

- which messages abax **asks** to have spoken, and at which level;
- keyboard modes, focus areas and the palette;
- words for cells, plots and calculators;
- contrast of the High contrast theme, and that focus can be seen in it.

A **naming audit** (`tests/test_gui_radio_accessibility.py`) builds the dialogs
and panels and fails when a control has no name that Qt would report. A file
not finished yet would be listed in `tests/a11y_pending.txt`. The list is
empty.

What these tests cannot show:

- that a screen reader speaks, or what it says;
- what a Braille display shows;
- whether a name is a good one;
- controls that appear only after there is data or a choice.

No one has tested this release with NVDA, JAWS or a Braille display. Screen
readers on macOS and Linux have not been tried either, and neither has a real
PyQt6 window.

## Known gaps

### Screens and drawings you cannot read

- The **painted terminal** screen is not read aloud.
- The **Gantt** and **Timeline** views are pictures. The keyboard cannot read or
  change their tasks yet.
- The **Roadmap** view is a picture too. Its arrow keys only scroll.

### Keyboard

- In the **file manager**, a folder or a Find result opens only by
  double-click. To change folders from the keyboard, type the path in the
  pane's address field.
- In the **project panel**, `Enter` on a card or a calendar day opens nothing
  yet.

### Color only

- **Resource workload** cells that are near capacity, but not over it, differ
  only by color.
- **Gantt** and **Roadmap** critical tasks on screen differ only by color.
- **Conditional fills** are color only for a reader who looks at the screen.
  The words are in the cell's description.
- **Waterfall charts** drawn with matplotlib use green and red. Choose the
  built-in SVG renderer in *Preferences, Appearance, Embedded charts*.

### Speech

- Not every dialog message starts with `Error:`.
- Some status messages are longer than a 40-cell Braille line.

### Calculator keys

Many HP keys, and some TI keys, have no typing equivalent. Reaching them
without a mouse needs your screen reader's object navigation.

## Other front ends

The terminal views have a reader setting. See
[Accessibility in the GUI guide](gui-guide.md#accessibility).
