"""SAR-based exemption threshold, OET-65 duty factors and ground reflection.

The threshold is 47 CFR § 1.1307(b)(3)(i)(B); the duty factors are Table 2 of
OET Bulletin 65 Supplement B, and the 2.56 reflection factor is from its
Section 2. Expected numbers below are worked by hand from those formulas, not
read back from the code.
"""

from __future__ import annotations

import math

import pytest

from abax.core.science import rf_exposure as X

# --- the SAR-based threshold ------------------------------------------------------

@pytest.mark.parametrize("f_mhz, watts", [
    (300.0, 0.612),                  # 2040 * 0.3 mW
    (902.0, 1.84008),                # 2040 * 0.902 mW
    (1296.0, 2.64384),
    (1500.0, 3.06),                  # both rows give 3060 mW here
    (2400.0, 3.06), (6000.0, 3.06),
])
def test_threshold_at_20_cm_and_beyond(f_mhz, watts):
    for d in (0.20, 0.30, 0.40):
        assert X.sar_exemption_threshold(f_mhz, d) == pytest.approx(watts)


def test_threshold_inside_20_cm():
    # 1 GHz: 2040 mW at 20 cm, x = log10(2040 * 1 / 60) = log10(34) = 1.531479;
    # at 2 cm (a tenth of 20 cm) the factor is 10 ** -x = 1 / 34, so 60 mW.
    assert X.sar_exemption_threshold(1000.0, 0.02) == pytest.approx(0.060)
    # 4 GHz: 3060 mW, sqrt(4) = 2, so 10 ** x = 102 and 2 cm gives 30 mW.
    assert X.sar_exemption_threshold(4000.0, 0.02) == pytest.approx(0.030)
    # 10 cm at 1 GHz: 2040 / 2 ** 1.531479 mW
    assert X.sar_exemption_threshold(1000.0, 0.10) == pytest.approx(
        2.040 / 2 ** math.log10(34.0))


def test_threshold_rises_with_distance():
    ds = [0.005, 0.01, 0.02, 0.05, 0.1, 0.19, 0.2]
    vals = [X.sar_exemption_threshold(1296.0, d) for d in ds]
    assert vals == sorted(vals) and vals[0] < vals[-1]


@pytest.mark.parametrize("f_mhz, d", [
    (299.9, 0.1), (6000.1, 0.1),     # outside 0.3 to 6 GHz
    (1296.0, 0.0049), (1296.0, 0.401), (1296.0, 0.0), (1296.0, -1.0),
])
def test_threshold_refuses_outside_its_range(f_mhz, d):
    with pytest.raises(ValueError):
        X.sar_exemption_threshold(f_mhz, d)


# --- duty factors -------------------------------------------------------------------

@pytest.mark.parametrize("mode, want", [
    ("ssb", 0.20), ("ssb_processed", 0.50), ("fm", 1.0), ("rtty", 1.0),
    ("fsk", 1.0), ("afsk", 1.0), ("cw", 0.40), ("carrier", 1.0),
    ("am", 1.0),                     # no AM row; its carrier is continuous
    ("SSB processed", 0.50), (" Cw ", 0.40), ("SSB-Processed", 0.50),
])
def test_duty_factor(mode, want):
    assert X.duty_factor(mode) == want


@pytest.mark.parametrize("mode", ["ft8", "", "sideband please"])
def test_unlisted_mode_is_refused(mode):
    """FT8 is not in the FCC's table, so abax does not make up a number."""
    with pytest.raises(ValueError):
        X.duty_factor(mode)


def test_duty_modes_are_ready_for_a_list():
    keys = [k for k, _, _ in X.DUTY_MODES]
    assert len(keys) == len(set(keys)) == 7
    for key, label, factor in X.DUTY_MODES:
        assert X.duty_factor(key) == factor
        assert label.isascii() and len(label) <= 40


# --- ground reflection ----------------------------------------------------------------

def test_oet65_reflection_factor():
    assert X.OET65_REFLECTION == pytest.approx(1.6 ** 2)
    assert X.FULL_REFLECTION == 4.0


def test_station_defaults_to_the_oet65_factor():
    ev = X.evaluate_station(f_mhz=146.0, power_w=50.0, distance_m=3.0)
    assert ev["reflection"] == pytest.approx(2.56)
    assert ev["density"] == pytest.approx(X.power_density(50.0, 3.0, 2.56))
    free = X.evaluate_station(f_mhz=146.0, power_w=50.0, reflection=1.0, distance_m=3.0)
    assert ev["density"] == pytest.approx(2.56 * free["density"])


# --- the station chain reports the second exemption path -----------------------------------

def test_station_reports_the_sar_exemption():
    # 23 cm, 10 cm away: threshold 2.64384 W scaled down; 50 mW passes, 5 W fails
    low = X.evaluate_station(f_mhz=1296.0, power_w=0.05, gain_dbi=2.15, distance_m=0.10)
    assert low["sar_threshold_w"] == pytest.approx(X.sar_exemption_threshold(1296.0, 0.10))
    assert low["sar_exempt"] is True
    high = X.evaluate_station(f_mhz=1296.0, power_w=5.0, gain_dbi=2.15, distance_m=0.10)
    assert high["sar_exempt"] is False


def test_sar_exemption_uses_the_greater_of_power_and_erp():
    thr = X.sar_exemption_threshold(1296.0, 0.40)      # 2.64 W
    # 3 W into a lossy line: ERP is far below the threshold, the power is not
    lossy = X.evaluate_station(f_mhz=1296.0, power_w=3.0, feedline_loss_db=10.0,
                               distance_m=0.40)
    assert lossy["erp_w"] < thr < 3.0
    assert lossy["sar_exempt"] is False
    # 1 W into 10 dBi: the power is below the threshold, the ERP is not
    beam = X.evaluate_station(f_mhz=1296.0, power_w=1.0, gain_dbi=10.0, distance_m=0.40)
    assert beam["erp_w"] > thr
    assert beam["sar_exempt"] is False


def test_sar_exemption_is_none_where_it_does_not_apply():
    for f, d in ((146.0, 0.1), (1296.0, 1.0)):
        ev = X.evaluate_station(f_mhz=f, power_w=1.0, distance_m=d)
        assert ev["sar_threshold_w"] is None and ev["sar_exempt"] is None
