"""The antenna plots by ear: a bearing cursor, and a description with the peak."""

from __future__ import annotations

import math
import os
import re
import xml.etree.ElementTree as ET

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.science import antenna, smithsvg, wire_mom  # noqa: E402
from abax.gui._qtcompat import QApplication, QEvent, Qt  # noqa: E402
from abax.gui.dialogs import antenna_modeler_dialog as modeler  # noqa: E402
from abax.gui.dialogs.antenna_dialog import AntennaDialog, PolarPlot  # noqa: E402
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen, press  # noqa: E402

Key = Qt.Key
SPOKEN = re.compile(r"(Bearing|Angle) (\d+), gain (minus )?(\d+\.\d) dBi")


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


def _words(value):
    return f"minus {-value:.1f}" if value < 0 else f"{value:.1f}"


@pytest.fixture(autouse=True)
def own_solver(monkeypatch):
    """The dialog prefers PyNEC where it is installed; test abax's own solver."""
    from abax.engine import necpy

    monkeypatch.setattr(necpy, "available", lambda: False)


def _heard(text):
    """``(degrees, dBi)`` out of a spoken reading."""
    m = SPOKEN.fullmatch(text)
    assert m, text
    return int(m[2]), float(m[4]) * (-1 if m[3] else 1)


def test_arrow_keys_speak_the_bearing_and_the_gain_there(win):
    heard = listen(win)
    plot = AntennaDialog(win)._plotw
    field = antenna.half_wave_dipole()
    peak = antenna.gain_dbi(field)

    press(plot, Key.Key_Right)                  # from the peak, at 90
    press(plot, Key.Key_Up)
    press(plot, Key.Key_Left)
    press(plot, Key.Key_Down)
    press(plot, Key.Key_P)
    assert heard.words[-1] == "Bearing 90, gain 2.2 dBi" == f"Bearing 90, gain {peak:.1f} dBi"
    assert [_heard(t)[0] for t in heard.words] == [95, 96, 91, 90, 90]
    for text in heard.words:
        deg, gain = _heard(text)
        level = 20 * math.log10(field(math.radians(deg)))    # the field peaks at 1
        assert gain == pytest.approx(peak + level, abs=0.051)
    assert all(not urgent for _, urgent in heard)


def test_home_end_and_the_way_round(win):
    heard = listen(win)
    plot = AntennaDialog(win)._plotw
    press(plot, Key.Key_Home)
    assert heard.words == ["Bearing 0, null, 40 dB or more down"]
    press(plot, Key.Key_End)
    assert heard.words[-1].startswith("Bearing 359, ")
    press(plot, Key.Key_Up)
    assert heard.words[-1].startswith("Bearing 0, ")         # 360 is 0, not a stop
    press(plot, Key.Key_Left)
    assert _heard(heard.words[-1])[0] == 355


def test_other_keys_and_shortcuts_are_left_alone(win):
    heard = listen(win)
    plot = AntennaDialog(win)._plotw
    press(plot, Key.Key_X, "x")
    press(plot, Key.Key_P, "", Qt.KeyboardModifier.ControlModifier)
    assert heard == []


@pytest.mark.parametrize("level", ["errors", "none"])
def test_a_quiet_level_keeps_the_cursor_quiet(win, level):
    win._settings.announce_level = level
    heard = listen(win)
    plot = AntennaDialog(win)._plotw
    press(plot, Key.Key_Right)
    assert heard == []
    assert plot.reading().startswith("Bearing 95, ")          # moved all the same


def test_the_description_holds_the_peak_and_the_keys(win):
    dialog = AntennaDialog(win)
    plot = dialog._plotw
    text = plot.accessibleDescription()
    assert text.startswith("Peak gain 2.2 dBi at bearing 90.")
    assert "Weakest at bearing 0, 40 dB or more down." in text
    assert "Within 3 dB of the peak over 156 degrees in total." in text
    assert "arrows move 5 degrees" in text and "Front-to-back" not in text
    assert plot.focusPolicy() == Qt.FocusPolicy.StrongFocus

    dialog._kind.setCurrentIndex(2)                           # broadside array
    assert "Front-to-back" not in plot.accessibleDescription()
    # A cardioid pair: a quarter wave apart, a quarter turn of phase.
    dialog._n.setText("2")
    dialog._spacing.setText("0.25")
    dialog._phase.setText("-80")
    dialog._plot()
    af = [antenna.array_factor(a, 2, 0.25, -80) for a in (0.0, math.pi)]
    want = 20 * math.log10(af[0] / af[1])
    assert f"Front-to-back {want:.1f} dB." in plot.accessibleDescription()


def test_the_plot_button_says_the_result_once(win):
    heard = listen(win)
    dialog = AntennaDialog(win)
    assert heard == []                                        # opening says nothing
    dialog._plot_pressed()
    assert heard.words == ["Directivity: 2.15 dBi, Half-power beamwidth: 78.1 degrees"]
    dialog._kind.setCurrentIndex(2)
    dialog._n.setText("many")
    dialog._plot_pressed()
    assert heard[-1] == ("Array elements, spacing and phase must be numbers.", True)


def test_a_plot_with_no_gain_reads_levels_below_the_peak(app):
    plot = PolarPlot()
    samples = [(math.radians(d), 1.0 if d == 90 else 0.5) for d in range(361)]
    plot.set_samples(samples)
    assert plot.reading() == "Bearing 90, the peak"
    press(plot, Key.Key_Up)
    assert plot.reading() == "Bearing 91, 6.0 dB below the peak"
    plot.set_samples([])
    assert plot.reading() == "No pattern to show"
    plot.deleteLater()


# --- the modeler ----------------------------------------------------------------


def test_the_modeler_plot_agrees_with_its_readout(win):
    dialog = modeler.AntennaModelerDialog(win)
    dialog._kind.setCurrentIndex(1)                           # a Yagi, free space
    result = dialog.analyze()
    text = dialog._plotw.accessibleDescription()
    assert text.startswith(f"Peak gain {result['gain_dbi']:.1f} dBi at bearing 0.")
    assert f"Front-to-back {result['front_to_back_db']:.1f} dB." in text

    heard = listen(win)
    press(dialog._plotw, Key.Key_End)
    press(dialog._plotw, Key.Key_Up)
    assert _heard(heard.words[-1]) == (0, pytest.approx(result["gain_dbi"], abs=0.051))
    # Straight back: the peak less the front-to-back ratio.
    for _ in range(36):
        press(dialog._plotw, Key.Key_Right)
    back = result["gain_dbi"] - result["front_to_back_db"]
    assert _heard(heard.words[-1]) == (180, pytest.approx(back, abs=0.051))


def test_a_long_wire_does_not_claim_its_gain_at_the_horizon(win):
    dialog = modeler.AntennaModelerDialog(win)
    dialog._driven.setText("1.5")
    dialog._run()
    res = dialog.analyze()
    assert res["azimuth_peak_dbi"] < res["gain_dbi"] - 0.5
    assert dialog._plotw.accessibleDescription().startswith(
        f"Peak gain {_words(res['azimuth_peak_dbi'])} dBi at bearing 0.")
    assert "The same all the way around." in dialog._plotw.accessibleDescription()


def test_the_modeler_buttons_say_the_result(win):
    dialog = modeler.AntennaModelerDialog(win)
    heard = listen(win)
    dialog._run_pressed()
    assert heard.words[-1].startswith("Gain: 2.13 dBi, Zin: ")
    dialog._pattern_pressed()
    assert heard.words[-1] == (
        "Bearing 0, gain 2.1 dBi. Azimuth pattern (free space)")
    dialog._driven.setText("long")
    dialog._pattern_pressed()
    assert heard[-1][1] and "positive numbers" in heard.words[-1]


def test_a_cut_from_the_other_solver_claims_no_gain(win):
    dialog = modeler.AntennaModelerDialog(win)
    samples, _ = dialog.compute_pattern()
    dialog._pattern_source = "pynec"
    assert dialog._peak_dbi(samples) is None


def test_decibel_and_linear_cuts_read_the_same(win):
    dialog = modeler.AntennaModelerDialog(win)
    dialog._kind.setCurrentIndex(1)
    linear = dialog._plotw.accessibleDescription()
    dialog._plot_pattern()                                    # the dB-scaled cut
    assert dialog._plotw.accessibleDescription() == linear


def test_an_elevation_cut_says_angle_and_where_it_starts(win):
    dialog = modeler.AntennaModelerDialog(win)
    dialog._plane.setCurrentIndex(1)
    text = dialog._plotw.accessibleDescription()
    assert text.startswith("Peak gain 2.1 dBi at angle 90.")
    assert "Angle 0 is straight up." in text
    assert "Free space" in text
    dialog._ground.setCurrentIndex(1)
    assert "Over ground" in dialog._plotw.accessibleDescription()


def test_the_gain_over_ground_conserves_power(win):
    """A short vertical wire on perfect ground gains 3 dB over free space."""
    wires, feed = modeler.build_geometry("dipole", {"driven": 0.05})
    solved = wire_mom.solve(wires, [(0, feed, 1.0)])
    cut = wire_mom.pattern_cut(wires, solved, plane="elevation", decibels=False)
    free = modeler.cut_peak_dbi(wires, solved, cut, "elevation")
    assert free == pytest.approx(modeler.directivity_dbi(wires, solved), abs=0.02)
    assert free == pytest.approx(1.76, abs=0.05)              # 1.5 as a ratio
    # Its foot on the plane, wire and image act as one short dipole.
    ground = wire_mom.Ground("perfect")
    raised = modeler.raise_to_height(wires, 0.025)
    cut = wire_mom.pattern_cut(raised, solved, plane="elevation", decibels=False,
                               ground=ground)
    over = modeler.cut_peak_dbi(raised, solved, cut, "elevation", ground)
    assert over == pytest.approx(free + 3.01, abs=0.1)


# --- the exported pictures ------------------------------------------------------


@pytest.mark.parametrize("svg, title, words", [
    (antenna.polar_svg(antenna.pattern_samples(antenna.half_wave_dipole()), "A <dipole>"),
     "A <dipole>", "Maximum"),
    (antenna.polar_svg([]), "Antenna radiation pattern", "no data"),
    (antenna.polar_svg([], title="Bell \x07 rung"), "Bell rung", "no data"),
    (smithsvg.smith_svg([(75, 25)], 50, show_vswr=True), "Smith chart", "VSWR 1.77 to 1"),
    (smithsvg.smith_svg([], title="Empty"), "Empty", "No loads"),
])
def test_an_exported_picture_has_one_title_and_a_description(svg, title, words):
    ns = "{http://www.w3.org/2000/svg}"
    root = ET.fromstring(svg)
    assert root.tag == ns + "svg" and root.get("role") == "img"
    titles, descs = list(root.iter(ns + "title")), list(root.iter(ns + "desc"))
    assert [t.text for t in titles] == [title]
    assert len(descs) == 1 and words in descs[0].text
    assert root.get("aria-labelledby").split() == [titles[0].get("id"), descs[0].get("id")]
    assert svg.count("</svg>") == 1
