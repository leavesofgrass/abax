"""The exposure dialog agrees with the core, and says its result."""

from __future__ import annotations

import inspect
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

from abax.core.science import rf_exposure as X  # noqa: E402
from abax.gui._qtcompat import QApplication, QComboBox, QEvent, QLabel  # noqa: E402
from abax.gui.dialogs.exposure_dialog import (  # noqa: E402
    DISCLAIMER,
    REFLECTION_CHOICES,
    ExposureDialog,
    compute_exposure,
)
from abax.settings import Settings  # noqa: E402
from tests.speech_rig import listen  # noqa: E402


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


def test_the_dialog_starts_where_the_core_does(win):
    defaults = {name: p.default for name, p in
                inspect.signature(X.evaluate_station).parameters.items()}
    dialog = ExposureDialog(win)
    assert dialog.reflection() == defaults["reflection"] == 2.56
    assert float(dialog.duty.text()) / 100 == defaults["duty_cycle"]
    assert float(dialog.tx.text()) / 100 == defaults["tx_fraction"]
    offered = {factor for _, factor in REFLECTION_CHOICES}
    assert offered == {1.0, X.OET65_REFLECTION, X.FULL_REFLECTION, None}


def test_every_mode_fills_in_the_core_duty_factor(win):
    dialog = ExposureDialog(win)
    assert dialog.mode.count() == len(X.DUTY_MODES) + 1
    for key, label, _ in X.DUTY_MODES:
        i = dialog.mode.findData(key)
        assert label in dialog.mode.itemText(i)
        dialog.mode.setCurrentIndex(i)
        assert float(dialog.duty.text()) / 100 == X.duty_factor(key)
        want = X.average_power(100, X.duty_factor(key)) * 10 ** -0.1
        assert f"{want:.4g} W" in dialog.panel.results.toPlainText()


def test_typing_a_duty_cycle_leaves_the_mode_list(win):
    dialog = ExposureDialog(win)
    dialog.mode.setCurrentIndex(dialog.mode.findData("cw"))
    dialog.duty.textEdited.emit("33")
    assert dialog.mode.currentData() is None
    dialog.duty.setText("33")
    dialog.mode.setCurrentIndex(0)
    assert dialog.duty.text() == "33"


def test_the_note_no_longer_denies_the_mode_list(win):
    assert "does not preset" not in DISCLAIMER
    assert "Supplement B" in DISCLAIMER and "Estimate only" in DISCLAIMER
    dialog = ExposureDialog(win)
    assert not any("metre" in lbl.text() for lbl in dialog.findChildren(QLabel))
    assert "in meters" in dialog.panel.plot.accessibleDescription()
    assert all(c.accessibleName() for c in dialog.findChildren(QComboBox))


def test_compute_says_the_verdict_once(win):
    heard = listen(win)
    dialog = ExposureDialog(win)
    dialog.refl.setCurrentIndex(0)
    dialog.refl.setCurrentIndex(1)
    assert heard == []                         # moving through a list says nothing extra
    dialog.panel.compute_btn.click()
    ev = compute_exposure({
        "freq_mhz": "14.2", "power_w": "100", "loss_db": "1", "gain_dbi": "2.15",
        "duty_pct": "100", "tx_pct": "100", "reflection": 2.56, "distance_m": "10"})["eval"]
    assert max(ev["percent"].values()) < 100
    assert heard == [(
        f"Below both limits at 10 m. Met beyond {ev['compliance_m']['uncontrolled']:.2f} m "
        f"uncontrolled, {ev['compliance_m']['controlled']:.2f} m controlled.", False)]

    dialog.dist.setText("0.9")                 # between the two distances
    dialog.panel.compute_btn.click()
    assert heard.words[-1].startswith("Above the uncontrolled limit at 0.9 m.")
    dialog.dist.setText("0.1")
    dialog.panel.compute_btn.click()
    assert heard.words[-1].startswith("Above both limits at 0.1 m.")
    dialog.f.setText("0.1375")
    dialog.panel.compute_btn.click()
    assert heard[-1][1] and heard.words[-1].startswith("Could not compute")


def test_the_near_exemption_is_shown_where_it_applies():
    raw = {"freq_mhz": "446", "power_w": "0.1", "loss_db": "0", "gain_dbi": "2.15",
           "duty_pct": "50", "tx_pct": "100", "reflection": 2.56, "distance_m": "0.2"}
    res = compute_exposure(raw)
    row = dict(res["rows"])["SAR-based exemption"]
    assert f"{res['eval']['sar_threshold_w']:.4g} W" in row and "exempt" in row
    assert "SAR-based exemption" not in dict(
        compute_exposure({**raw, "distance_m": "10"})["rows"])
