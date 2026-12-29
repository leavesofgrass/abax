"""The Smith chart by ear: keys step along the match, one element at a time."""

from __future__ import annotations

import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.science import rf  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent, Qt  # noqa: E402
from abax.gui.dialogs.smith_dialog import SmithDialog  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

Key = Qt.Key
STEP = re.compile(r"(.+), ([\d.]+) (plus|minus) j([\d.]+) ohms, VSWR ([\d.]+) to 1")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    _win = MainWindow(Settings())
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _heard(text):
    m = STEP.fullmatch(text)
    assert m, text
    x = float(m[4]) * (1 if m[3] == "plus" else -1)
    return m[1], complex(float(m[2]), x), float(m[5])


def _load(dialog, r, x):
    dialog._r.setText(str(r))
    dialog._x.setText(str(x))
    dialog._plot()


@pytest.mark.parametrize("r, x", [(75, 25), (30, -20), (200, 0), (10, 40)])
def test_each_step_says_the_element_the_impedance_and_the_vswr(win, r, x):
    heard = listen(win)
    dialog = SmithDialog(win)
    _load(dialog, r, x)
    freq = float(dialog._freq.text()) * 1e6
    for i, sol in enumerate(rf.l_match_complex(complex(r, x), 50.0, freq)):
        dialog._solution.setCurrentIndex(i + 1)
        heard.clear()
        press(dialog._chart, Key.Key_Home)
        press(dialog._chart, Key.Key_Right)
        press(dialog._chart, Key.Key_Right)
        said = [_heard(t) for t in heard.words]

        load = complex(r, x)
        if sol["topology"] == "shunt-at-load":
            middle = 1 / (1 / load + 1j * sol["shunt_b"])
            order = ["Shunt", "Series"]
        else:
            middle = load + 1j * sol["series_x"]
            order = ["Series", "Shunt"]
        assert [name.split()[0] for name, _, _ in said] == ["Load", *order]
        for (name, z, vswr), want in zip(said, (load, middle, 50 + 0j)):
            assert z == pytest.approx(want, abs=0.08), name
            assert vswr == pytest.approx(rf.vswr_from_gamma(abs(
                rf.reflection_coefficient(want, 50.0))), abs=0.006), name
        for name, _, _ in said[1:]:
            assert re.search(r" (inductor|capacitor) [\d.e-]+ (nH|uH|pF|nF)$", name), name


def test_the_keys_stop_at_both_ends(win):
    heard = listen(win)
    dialog = SmithDialog(win)
    chart = dialog._chart
    press(chart, Key.Key_Left)                    # already at the load
    assert heard.words[-1] == "Load, 75 plus j25 ohms, VSWR 1.77 to 1"
    press(chart, Key.Key_End)
    assert heard.words[-1].endswith(", 50 plus j0 ohms, VSWR 1.00 to 1")
    last = heard.words[-1]
    press(chart, Key.Key_Down)
    assert heard.words[-1] == last
    press(chart, Key.Key_Up)
    assert heard.words[-1] != last
    n = len(heard)
    press(chart, Key.Key_X, "x")
    assert len(heard) == n


def test_the_description_gives_start_end_and_steps(win):
    dialog = SmithDialog(win)
    text = dialog._chart.accessibleDescription()
    assert "Starts at 75 plus j25 ohms, ends at 50 plus j0 ohms, 2 steps." in text
    assert "arrows step along it" in text
    dialog._solution.setCurrentIndex(0)
    text = dialog._chart.accessibleDescription()
    assert "steps." not in text and "No match path drawn." in text


def test_a_single_element_match_has_one_step(win):
    heard = listen(win)
    dialog = SmithDialog(win)
    _load(dialog, 50, 30)                         # only a series capacitor is needed
    texts = []
    for i in range(1, dialog._solution.count()):
        dialog._solution.setCurrentIndex(i)
        texts.append(dialog._chart.accessibleDescription())
    one = next(i for i, t in enumerate(texts, 1) if "1 step." in t)
    dialog._solution.setCurrentIndex(one)
    heard.clear()
    press(dialog._chart, Key.Key_Right)
    press(dialog._chart, Key.Key_End)
    assert heard.words[0] == heard.words[1]
    assert heard.words[0].startswith("Series capacitor ")


def test_with_no_path_the_load_is_still_read(win):
    heard = listen(win)
    dialog = SmithDialog(win)
    _load(dialog, 50, 0)
    press(dialog._chart, Key.Key_Right)
    assert heard.words == ["Load, 50 plus j0 ohms, VSWR 1.00 to 1"]
    _load(dialog, 0, 20)                          # nothing absorbs power
    press(dialog._chart, Key.Key_Home)
    assert heard.words[-1] == "Load, 0 plus j20 ohms, VSWR infinite"


@pytest.mark.parametrize("level", ["errors", "none"])
def test_a_quiet_level_keeps_the_steps_quiet(win, level):
    win._settings.announce_level = level
    heard = listen(win)
    press(SmithDialog(win)._chart, Key.Key_Right)
    assert heard == []


def test_the_plot_button_says_the_result(win):
    heard = listen(win)
    dialog = SmithDialog(win)
    assert heard == []
    dialog._plot_pressed()
    assert heard.words == ["VSWR 1.77 to 1, 2 matches found"]
    dialog._r.setText("abc")
    dialog._plot_pressed()
    assert len(heard) == 2 and heard[-1][1] and "Enter numeric" in heard.words[-1]
