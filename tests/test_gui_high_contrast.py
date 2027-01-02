"""The High contrast theme: when it is used, and that focus can be seen in it.

"Can be seen" is measured. A control is drawn without the focus and with it,
and enough pixels must have changed by at least 3 to 1 in contrast, the WCAG
2.2 measure for a focus indicator. White turning yellow does not count.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.gui._qtcompat import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QEvent,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from abax.gui.announce import Announcer  # noqa: E402
from abax.gui.dialogs.theme_dialog import ThemeDialog  # noqa: E402
from abax.gui.theming import HIGH_CONTRAST, _read_qss, theme_for  # noqa: E402
from abax.settings import Settings, load_settings, save_settings  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def make(app):
    from abax.gui.main_window import MainWindow

    windows = []

    def _make(**settings):
        win = MainWindow(Settings(**settings))
        win.posted = []
        win._announcer = Announcer(
            win, post=lambda _source, text, _now: win.posted.append(text) or True)
        windows.append(win)
        return win

    yield _make
    for win in windows:
        win.hide()
        win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    app.setStyleSheet("")


# --- which theme is used ---------------------------------------------------


@pytest.mark.parametrize("on, shown", [(True, "high_contrast"), (False, "nord")])
def test_the_setting_picks_the_theme_at_startup(make, app, on, shown):
    win = make(theme="nord", high_contrast=on)
    assert win._theme is theme_for(shown)
    assert ("High-contrast theme" in app.styleSheet()) is on
    assert win._sb_theme.text() == shown
    assert win._settings.theme == "nord"


def test_the_saved_theme_survives_and_comes_back(make, tmp_path):
    win = make(theme="nord", high_contrast=True)
    path = tmp_path / "settings.toml"
    save_settings(win._settings, path)
    loaded = load_settings(path)
    assert (loaded.theme, loaded.high_contrast) == ("nord", True)
    win._settings.high_contrast = False
    win.apply_current_theme()
    assert win._theme is theme_for("nord")


def test_a_theme_chosen_under_high_contrast_is_saved_and_says_so(make):
    win = make(theme="nord", high_contrast=True)
    win.set_theme("dracula")
    assert win._settings.theme == "dracula"
    assert win._theme is HIGH_CONTRAST
    assert win.posted == ["dracula saved, high contrast is on"]


# --- the theme dialog ------------------------------------------------------


def test_the_theme_list_is_named_and_previews(make):
    win = make(theme="nord")
    dialog = ThemeDialog(win)
    assert dialog._list.accessibleName() == "Theme"
    dialog._list.setCurrentRow(dialog._names.index("dracula"))
    assert win._theme is theme_for("dracula")


@pytest.mark.parametrize("on", [False, True])
def test_the_theme_dialog_says_when_nothing_will_show(make, on):
    dialog = ThemeDialog(make(high_contrast=on))
    assert ("High contrast is on" in dialog._list.accessibleDescription()) is on


def test_escape_puts_the_theme_back_as_cancel_does(make):
    win = make(theme="nord")
    dialog = ThemeDialog(win)
    dialog._list.setCurrentRow(dialog._names.index("dracula"))
    dialog.reject()                            # what QDialog does on Escape
    assert win._settings.theme == "nord"
    assert win._theme is theme_for("nord")


# --- contrast --------------------------------------------------------------


def _luminance(red, green, blue):
    def linear(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)


def _ratio(one, two):
    low, high = sorted((_luminance(*one), _luminance(*two)))
    return (high + 0.05) / (low + 0.05)


def _rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


@pytest.mark.parametrize("back", ["bg_primary", "bg_secondary", "bg_tertiary"])
@pytest.mark.parametrize("front", ["fg_primary", "fg_secondary", "accent",
                                   "success", "warning", "error"])
def test_every_color_pair_is_seven_to_one(front, back):
    assert _ratio(_rgb(getattr(HIGH_CONTRAST, front)),
                  _rgb(getattr(HIGH_CONTRAST, back))) >= 7


def test_good_and_bad_are_not_green_and_red():
    """Blue and orange: the blue channel alone tells them apart."""
    good, bad = _rgb(HIGH_CONTRAST.success), _rgb(HIGH_CONTRAST.error)
    assert good[2] > good[0] and bad[0] > bad[2]


@pytest.fixture()
def holder(app):
    """A window wearing the theme by itself, so no other test sees it."""
    top = QWidget()
    top.setStyleSheet(_read_qss("high_contrast").format(**HIGH_CONTRAST.tokens()))
    QVBoxLayout(top)
    yield top
    top.hide()
    top.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _show(app, holder, *widgets):
    for widget in widgets:
        holder.layout().addWidget(widget)
    holder.show()
    holder.activateWindow()
    app.processEvents()


def _picture(app, widget):
    app.processEvents()
    return widget.grab().toImage()


def _pixels(image):
    for y in range(image.height()):
        for x in range(image.width()):
            color = image.pixelColor(x, y)
            yield color.red(), color.green(), color.blue()


def _changed(before, after):
    """How many pixels changed by 3 to 1 or more."""
    assert before.size() == after.size(), "focus moved the layout"
    cache = {}
    count = 0
    for pair in zip(_pixels(before), _pixels(after)):
        if pair[0] != pair[1]:
            if pair not in cache:
                cache[pair] = _ratio(*pair) >= 3
            count += cache[pair]
    return count


def _tabs(parent):
    tabs = QTabBar(parent)
    tabs.addTab("Sheet1")
    tabs.addTab("Sheet2")
    return tabs


def _list(parent):
    box = QListWidget(parent)
    box.addItems(["one", "two"])
    return box


def _table(parent):
    table = QTableWidget(3, 3, parent)
    table.setCurrentCell(0, 0)
    return table


@pytest.mark.parametrize("build", [
    QLineEdit, QSpinBox, QComboBox, QPlainTextEdit,
    lambda parent: QPushButton("Go", parent),
    lambda parent: QCheckBox("Go", parent),
    lambda parent: QRadioButton("Go", parent),
    _tabs, _list, _table,
], ids=["field", "number", "choice", "text", "button", "checkbox", "radio",
        "tabs", "list", "table"])
def test_focus_can_be_seen(app, holder, build):
    other, widget = QPushButton("Other", holder), build(holder)
    _show(app, holder, other, widget)
    other.setFocus()
    before = _picture(app, widget)
    widget.setFocus()
    assert widget.hasFocus()
    after = _picture(app, widget)
    # An outline two pixels thick around the part that has the focus.
    part = widget.tabRect(0) if isinstance(widget, QTabBar) else widget.rect()
    assert _changed(before, after) >= 2 * 2 * (part.width() + part.height()) * 0.9


@pytest.mark.parametrize("kind", [QCheckBox, QRadioButton])
def test_a_tick_box_can_be_seen_and_so_can_its_tick(app, holder, kind):
    other, box = QPushButton("Other", holder), kind(holder)      # no text
    _show(app, holder, other, box)
    other.setFocus()
    empty = _picture(app, box)
    back = _rgb(HIGH_CONTRAST.bg_primary)
    assert sum(_ratio(back, color) >= 3 for color in _pixels(empty)) >= 60
    box.setChecked(True)
    assert _changed(empty, _picture(app, box)) >= 80


def test_the_current_cell_differs_from_the_other_selected_ones(app, holder):
    table = _table(holder)
    _show(app, holder, table)
    table.selectAll()
    table.setFocus()
    current = _picture(app, table.viewport()).copy(table.visualItemRect(_item(table, 0, 0)))
    other = _picture(app, table.viewport()).copy(table.visualItemRect(_item(table, 1, 1)))
    assert _changed(other, current) >= 2 * 2 * (current.width() + current.height()) * 0.8


def _item(table, row, col):
    if table.item(row, col) is None:
        table.setItem(row, col, QTableWidgetItem(""))
    return table.item(row, col)


def test_every_grid_row_has_a_dark_background(make, app):
    win = make(high_contrast=True)
    win.show()
    table = win._table
    table.setCurrentCell(5, 5)
    picture = _picture(app, table.viewport())
    for row in range(4):
        rect = table.visualRect(table.model().index(row, 0))
        color = picture.pixelColor(rect.left() + 5, rect.center().y())
        assert _ratio((255, 255, 255), (color.red(), color.green(), color.blue())) >= 7


def test_the_tab_text_can_be_read_in_every_state(app, holder):
    """The window gives each tab its own text color; the theme has to win."""
    from abax.gui._qtcompat import QColor

    tabs = _tabs(holder)
    tabs.setTabTextColor(0, QColor("#a3d977"))
    _show(app, holder, tabs)
    tabs.setFocus()
    picture = _picture(app, tabs).copy(tabs.tabRect(0))
    colors = set(_pixels(picture))
    assert _rgb(HIGH_CONTRAST.accent) in colors
    assert _rgb("#a3d977") not in colors
