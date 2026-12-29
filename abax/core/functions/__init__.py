"""Built-in spreadsheet functions — the two registries.

* :data:`FUNCTIONS` — eager functions; each receives a list of evaluated args
  (a range arrives as a :class:`RangeValue`; aggregates flatten via
  :func:`_flatten`).
* :data:`LAZY_FUNCTIONS` — control-flow (IF/IFERROR/IFS/SWITCH/CHOOSE); each
  receives ``(arg_nodes, ev)`` so untaken branches never run.

Implementations live in :mod:`.helpers`, :mod:`.builtins` and :mod:`.rf`;
this module assembles the registries. User macros extend FUNCTIONS at runtime.
"""

# ruff: noqa: F405  (names come from the `import *` lines below)
from __future__ import annotations

import importlib
import logging
import math
from contextlib import contextmanager
from typing import Any, Callable

from .builtins import *  # noqa: F403
from .helpers import *  # noqa: F403
from .rf import *  # noqa: F403

_logger = logging.getLogger(__name__)

# --- registries ------------------------------------------------------------

FUNCTIONS: dict[str, Callable[[list], Any]] = {
    # aggregate
    "SUM": _sum, "SUMSQ": _sumsq, "AVERAGE": _average, "AVG": _average,
    "COUNT": _count, "COUNTA": _counta, "COUNTBLANK": _countblank,
    "MIN": _min, "MAX": _max, "MEDIAN": _median, "MODE": _mode, "PRODUCT": _product,
    "STDEV": _stdev, "STDEVP": _stdevp, "VAR": _var, "VARP": _varp,
    "GEOMEAN": _geomean, "HARMEAN": _harmean,
    "PERCENTILE": _percentile, "QUARTILE": _quartile,
    "CORREL": _correl, "COVAR": _covar,
    "SLOPE": _slope, "INTERCEPT": _intercept, "RSQ": _rsq, "FORECAST": _forecast,
    # complex numbers
    "COMPLEX": _complex_build, "IMSUM": _c_variadic("im_sum"),
    "IMPRODUCT": _c_variadic("im_product"), "IMSUB": _c_binary("im_sub"),
    "IMDIV": _c_binary("im_div"), "IMABS": _c_unary("im_abs"),
    "IMREAL": _c_unary("im_real"), "IMAGINARY": _c_unary("im_imaginary"),
    "IMCONJUGATE": _c_unary("im_conjugate"), "IMARGUMENT": _c_unary("im_argument"),
    "IMSQRT": _c_unary("im_sqrt"), "IMEXP": _c_unary("im_exp"), "IMLN": _c_unary("im_ln"),
    "IMSIN": _c_unary("im_sin"), "IMCOS": _c_unary("im_cos"), "IMPOWER": _impower,
    # matrix (scalar)
    "MDETERM": _mdeterm,
    # units
    "CONVERT": _convert,
    # signal / data
    "INTERP": _interp, "RMS": _rms,
    # statistics
    "SKEW": _skew, "KURT": _kurt, "TTEST": _ttest,
    "NORMSDIST": _normsdist, "NORMSINV": _normsinv,
    # distribution functions (normal / t / F / chi-square) + confidence interval
    "NORMDIST": _normdist, "NORMINV": _norminv,
    "TDIST": _tdist, "TINV": _tinv,
    "FDIST": _fdist, "FINV": _finv,
    "CHIDIST": _chidist, "CHIINV": _chiinv,
    "CONFIDENCE": _confidence,
    "LARGE": _large, "SMALL": _small, "RANK": _rank,
    "SUMPRODUCT": _sumproduct,
    # conditional aggregate
    "SUMIF": _sumif, "COUNTIF": _countif, "AVERAGEIF": _averageif,
    # math
    "ROUND": _round, "ROUNDUP": _roundup, "ROUNDDOWN": _rounddown,
    "CEILING": _ceiling, "FLOOR": _floor, "TRUNC": _trunc, "INT": _int,
    "ABS": _abs, "SIGN": _sign, "SQRT": _sqrt, "POWER": _power,
    "EXP": _exp, "LN": _ln, "LOG": _log, "LOG10": _log10, "MOD": _mod,
    "GCD": _gcd, "LCM": _lcm, "FACT": _fact, "PI": _pi,
    "RAND": _rand, "RANDBETWEEN": _randbetween,
    "SIN": _trig(math.sin), "COS": _trig(math.cos), "TAN": _trig(math.tan),
    "ASIN": _trig(math.asin), "ACOS": _trig(math.acos), "ATAN": _trig(math.atan),
    "ATAN2": _atan2, "DEGREES": _trig(math.degrees), "RADIANS": _trig(math.radians),
    # lookup
    "VLOOKUP": _vlookup, "HLOOKUP": _hlookup, "MATCH": _match, "INDEX": _index,
    # text
    "CONCAT": _concat, "CONCATENATE": _concat, "LEN": _len,
    "LEFT": _left, "RIGHT": _right, "MID": _mid,
    "UPPER": _upper, "LOWER": _lower, "PROPER": _proper, "TRIM": _trim,
    "FIND": _find, "SEARCH": _search, "REPLACE": _replace, "SUBSTITUTE": _substitute,
    "REPT": _rept, "EXACT": _exact, "CHAR": _char, "CODE": _code,
    "TEXT": _text_fn, "VALUE": _value, "T": _t,
    # date/time
    "NOW": _now, "TODAY": _today, "DATE": _date,
    "YEAR": _date_part(lambda d: d.year), "MONTH": _date_part(lambda d: d.month),
    "DAY": _date_part(lambda d: d.day), "HOUR": _date_part(lambda d: d.hour),
    "MINUTE": _date_part(lambda d: d.minute), "SECOND": _date_part(lambda d: d.second),
    "WEEKDAY": _weekday, "DATEDIF": _datedif, "EDATE": _edate, "DAYS": _days,
    # logical / info
    "AND": _and, "OR": _or, "XOR": _xor, "NOT": _not, "TRUE": _true, "FALSE": _false,
    "NA": _na, "ISBLANK": _isblank, "ISNUMBER": _isnumber, "ISTEXT": _istext,
    "ISLOGICAL": _islogical, "ISERROR": _iserror, "ISOMITTED": _isomitted,
}

LAZY_FUNCTIONS: dict[str, Callable] = {
    "IF": _lazy_if,
    "IFERROR": _lazy_iferror,
    "IFNA": _lazy_ifna,
    "IFS": _lazy_ifs,
    "SWITCH": _lazy_switch,
    "CHOOSE": _lazy_choose,
}



FUNCTIONS.update({
    "DBM2W": _rf_numeric("dbm_to_w", (_R,)),
    "W2DBM": _rf_numeric("w_to_dbm", (_R,)),
    "DBW2W": _rf_numeric("dbw_to_w", (_R,)),
    "W2DBW": _rf_numeric("w_to_dbw", (_R,)),
    "DB2RATIO": _rf_numeric("db_to_ratio", (_R,)),
    "RATIO2DB": _rf_numeric("ratio_to_db", (_R,)),
    "DBADD": _rf_numeric("db_add", (_R, _R)),
    "DBUV2DBM": _rf_numeric("dbuv_to_dbm", (_R, 50.0)),
    "SUNIT2DBM": _rf_numeric("s_unit_to_dbm", (_R,)),
    "NOISEFLOOR": _rf_numeric("noise_floor_dbm", (_R, 290.0)),
    "NF2NT": _rf_numeric("nf_to_noise_temp", (_R, 290.0)),
    "NT2NF": _rf_numeric("noise_temp_to_nf", (_R, 290.0)),
    "WAVELENGTH": _rf_numeric("wavelength", (_R, 1.0)),
    "WL2FREQ": _rf_numeric("freq_from_wavelength", (_R, 1.0)),
    "DIPOLELEN": _rf_numeric("dipole_length", (_R, 0.95)),
    "MONOPOLELEN": _rf_numeric("monopole_length", (_R, 0.95)),
    "XL": _rf_numeric("reactance_inductive", (_R, _R)),
    "XC": _rf_numeric("reactance_capacitive", (_R, _R)),
    "RESFREQ": _rf_numeric("resonant_freq", (_R, _R)),
    # these five also take Excel complex strings ("75+25j") for reactive loads
    "VSWR": _rf_complexable("vswr_from_z", (_R, 50.0)),
    "VSWRG": _rf_complexable("vswr_from_gamma", (_R,)),
    "REFLCOEF": _rf_complexable("reflection_coefficient", (_R, 50.0)),
    "RETURNLOSS": _rf_complexable("return_loss_db", (_R,)),
    "MISMATCHLOSS": _rf_complexable("mismatch_loss_db", (_R,)),
    "VSWR2GAMMA": _rf_numeric("vswr_to_gamma", (_R,)),
    "Z0COAX": _rf_numeric("z0_coax", (_R, _R, 1.0)),
    "VELFACTOR": _rf_numeric("velocity_factor", (_R,)),
    "FSPL": _rf_numeric("fspl_db", (_R, _R)),
    "FRIIS": _rf_numeric("friis_rx_dbm", (_R, _R, _R, _R, _R)),
    "EIRP": _rf_numeric("eirp_dbm", (_R, _R, 0.0)),
    "FRESNEL": _rf_numeric("fresnel_radius", (_R, _R, _R, 1)),
    "RADIOHORIZON": _rf_numeric("radio_horizon_km", (_R, 0.0)),
    "SKINDEPTH": _rf_numeric("skin_depth", (_R, 5.8e7, 1.0)),
    "DBI2DBD": _rf_numeric("dbi_to_dbd", (_R,)),
    "DBD2DBI": _rf_numeric("dbd_to_dbi", (_R,)),
    "GRIDSQUARE": _rf_gridsquare,
    "GRIDLAT": _rf_grid_component(0),
    "GRIDLON": _rf_grid_component(1),
    "GRIDDIST": _rf_grid_pair("grid_distance_km"),
    "GRIDBEARING": _rf_grid_pair("grid_bearing_deg"),
    "HAMBAND": _rf_hamband,
    "DXCC": _rf_dxcc,
    "CTCSSTONE": _rf_ctcss_tone,
    "NEARESTCTCSS": _rf_nearest_ctcss,
    "DIPOLER": _ant_z_component("r"),
    "DIPOLEX": _ant_z_component("x"),
    "RADRESIST": _ant_radres,
    "RESONANTLEN": _ant_resonant,
})

# Additional radio math (resonance, Q/BW, inductor design, matching, antennas,
# Doppler) — backed by core.science.rf_math.
FUNCTIONS.update({
    "CFROMXC": _rfm_numeric("capacitance_from_reactance", (_R, _R)),
    "LFROMXL": _rfm_numeric("inductance_from_reactance", (_R, _R)),
    "RESONANTC": _rfm_numeric("resonant_capacitance", (_R, _R)),
    "RESONANTL": _rfm_numeric("resonant_inductance", (_R, _R)),
    "QBW": _rfm_numeric("q_from_bandwidth", (_R, _R)),
    "BWQ": _rfm_numeric("bandwidth_from_q", (_R, _R)),
    "AIRCOILL": _rfm_numeric("air_core_inductance", (_R, _R, _R)),
    "AIRCOILN": _rfm_numeric("air_core_turns", (_R, _R, _R)),
    "TOROIDL": _rfm_numeric("toroid_inductance", (_R, _R)),
    "TOROIDN": _rfm_numeric("toroid_turns", (_R, _R)),
    "QWMATCH": _rfm_numeric("quarter_wave_z0", (_R, _R)),
    "SWRPWR": _rfm_numeric("swr_from_power", (_R, _R)),
    "LOOPLEN": _rfm_numeric("loop_length", (_R,)),
    "DISHGAIN": _rfm_numeric("parabolic_gain_dbi", (_R, _R, 0.55)),
    "DISHBW": _rfm_numeric("parabolic_beamwidth_deg", (_R, _R)),
    "DOPPLER": _rfm_numeric("doppler_shift_hz", (_R, _R)),
    # transmission line
    "ZINLINER": _txline_z_component("r"),
    "ZINLINEX": _txline_z_component("x"),
    "LINELOSS": _rfm_numeric("line_loss_db", (_R, _R, _R)),
})

# Circuit fundamentals (Ohm's law, series/parallel, time constants, complex
# impedance, power) — backed by core.science.circuits. Impedance arguments take
# an Excel complex string ("75+25j") or separate R, X numbers; complex results
# come back as complex strings (IMREAL / IMAGINARY / IMABS read them).
FUNCTIONS.update({
    "OHMV": _sci_numeric("circuits", "ohm_voltage", (_R, _R)),
    "OHMI": _sci_numeric("circuits", "ohm_current", (_R, _R)),
    "OHMR": _sci_numeric("circuits", "ohm_resistance", (_R, _R)),
    "POWERVI": _sci_numeric("circuits", "power_vi", (_R, _R)),
    "POWERIR": _sci_numeric("circuits", "power_ir", (_R, _R)),
    "POWERVR": _sci_numeric("circuits", "power_vr", (_R, _R)),
    "RSERIES": _circ_combine("series_sum"),
    "LSERIES": _circ_combine("series_sum"),
    "CPARALLEL": _circ_combine("series_sum"),
    "RPARALLEL": _circ_combine("reciprocal_sum"),
    "LPARALLEL": _circ_combine("reciprocal_sum"),
    "CSERIES": _circ_combine("reciprocal_sum"),
    "TAURC": _sci_numeric("circuits", "tau_rc", (_R, _R)),
    "TAURL": _sci_numeric("circuits", "tau_rl", (_R, _R)),
    "TCCHARGE": _sci_numeric("circuits", "charge_fraction", (_R, _R)),
    "TCDECAY": _sci_numeric("circuits", "decay_fraction", (_R, _R)),
    "TCTIME": _sci_numeric("circuits", "time_to_fraction", (_R, _R)),
    "ZSERIESRLC": _circ_complex("series_rlc_impedance", 4),
    "ZPARALLELRLC": _circ_complex("parallel_rlc_impedance", 4),
    "ZMAG": _z_real("abs"),
    "PHASEANGLE": _z_real("phase_angle_deg"),
    "POWERFACTOR": _z_real("power_factor"),
    "ADMITTANCE": _circ_admittance,
    "CONDUCTANCE": _z_real("conductance"),
    "SUSCEPTANCE": _z_real("susceptance"),
    "POLAR2RECT": _circ_complex("polar_to_rect", 2),
    "REALPOWER": _sci_numeric("circuits", "real_power", (_R, _R, _R)),
    "REACTIVEPOWER": _sci_numeric("circuits", "reactive_power", (_R, _R, _R)),
    "APPARENTPOWER": _sci_numeric("circuits", "apparent_power", (_R, _R)),
    "QSERIES": _sci_numeric("circuits", "q_series", (_R, _R)),
    "QPARALLEL": _sci_numeric("circuits", "q_parallel", (_R, _R)),
})

# Radio-system math (ERP/EIRP chains, link margin, op-amps, FM, necessary
# bandwidth, ADC, sideband edges, lines & stubs, receiver IMD) — backed by
# core.science.radio_calc.
FUNCTIONS.update({
    "ERPW": _rc_power_chain,
    "EIRPW": _rc_power_chain,
    "RXLEVEL": _sci_numeric("radio_calc", "received_level_dbm", (_R, _R, _R, _R, 0.0)),
    "LINKMARGIN": _sci_numeric("radio_calc", "link_margin_db", (_R, _R, 0.0)),
    "BWNOISEDB": _sci_numeric("radio_calc", "noise_bandwidth_change_db", (_R, _R)),
    "OPAMPINV": _sci_numeric("radio_calc", "opamp_inverting_gain", (_R, _R)),
    "OPAMPNONINV": _sci_numeric("radio_calc", "opamp_noninverting_gain", (_R, _R)),
    "MODINDEX": _sci_numeric("radio_calc", "modulation_index", (_R, _R)),
    "DEVRATIO": _sci_numeric("radio_calc", "modulation_index", (_R, _R)),
    "CARSONBW": _sci_numeric("radio_calc", "carson_bandwidth", (_R, _R)),
    "CWBW": _sci_numeric("radio_calc", "cw_bandwidth", (_R, 5.0)),
    "FSKBW": _sci_numeric("radio_calc", "fsk_bandwidth", (_R, _R, 1.2)),
    "ADCBITS": _sci_numeric("radio_calc", "adc_bits", (_R, _R)),
    "ADCLEVELS": _sci_numeric("radio_calc", "adc_levels", (_R,)),
    "ADCLSB": _sci_numeric("radio_calc", "adc_lsb", (_R, _R)),
    "ADCSNR": _sci_numeric("radio_calc", "adc_ideal_snr_db", (_R,)),
    "NYQUIST": _sci_numeric("radio_calc", "nyquist_rate", (_R,)),
    "USBMAXFREQ": _sci_numeric("radio_calc", "usb_max_carrier", (_R, 3000.0)),
    "LSBMINFREQ": _sci_numeric("radio_calc", "lsb_min_carrier", (_R, 3000.0)),
    "LINELEN": _sci_numeric("radio_calc", "line_length", (_R, _R, 1.0)),
    "ELECDEG": _sci_numeric("radio_calc", "electrical_length_deg", (_R, _R, 1.0)),
    "STUBX": _rc_flagged("stub_reactance", 2, False),
    "ANTEFF": _sci_numeric("radio_calc", "antenna_efficiency", (_R, _R)),
    "IMD3LO": _rc_imd3(0),
    "IMD3HI": _rc_imd3(1),
    "IP3": _sci_numeric("radio_calc", "third_order_intercept_dbm", (_R, _R)),
    "SFDR": _sci_numeric("radio_calc", "sfdr_db", (_R, _R)),
    "IMAGEFREQ": _rc_flagged("image_frequency", 2, True),
})

# RF exposure (47 CFR 1.1310 MPE/SAR limits, 1.1307(b)(3) exemption) — backed
# by core.science.rf_exposure. Frequencies in Hz; power density in mW/cm².
_U = "uncontrolled"
FUNCTIONS.update({
    "MPELIMIT": _rx_call("mpe_power_density", (("num", _R), ("tier", _U)), hz_arg=0),
    "MPEEFIELD": _rx_call("mpe_limits", (("num", _R), ("tier", _U)), hz_arg=0,
                          pick="e_field", none_is_na=True),
    "MPEHFIELD": _rx_call("mpe_limits", (("num", _R), ("tier", _U)), hz_arg=0,
                          pick="h_field", none_is_na=True),
    "PWRDENSITY": _rx_call("power_density", (("num", _R), ("num", _R), ("num", 1.0))),
    "MPEDIST": _rx_call("compliance_distance",
                        (("num", _R), ("num", _R), ("tier", _U), ("num", 1.0)), hz_arg=1),
    "MPEPERCENT": _rx_call("percent_of_mpe", (("num", _R), ("num", _R), ("tier", _U)),
                           hz_arg=1),
    "AVGPOWER": _rx_call("average_power", (("num", _R), ("num", 1.0), ("num", 1.0))),
    "EXEMPTERP": _rx_call("exemption_threshold_erp", (("num", _R), ("num", _R)), hz_arg=0),
    "EXEMPTMINDIST": _rx_call("exemption_min_distance", (("num", _R),), hz_arg=0),
    "EXEMPTSAR": _rx_call("sar_exemption_threshold", (("num", _R), ("num", _R)), hz_arg=0,
                          doc="EXEMPTSAR(freq_hz, distance_m)"),
    "MODEDUTY": _rx_call("duty_factor", (("mode", _R),), doc="MODEDUTY(mode)"),
    "SARLIMIT": _rx_call("sar_limit", (("tier", _U), ("sarkind", "whole_body"))),
    "SAR": _rx_call("sar", (("num", _R), ("num", _R), ("num", _R))),
})

# Modern array functions (UNIQUE/SORT/FILTER/SEQUENCE/TRANSPOSE/VSTACK/TAKE/…)
# live in their own module and register themselves here. They return arrays that
# *spill* when they are a cell's top-level result (see abax.core.spill and the
# spill engine on Sheet) and compose inside aggregates via _flatten.
from .. import arrayfuncs as _arrayfuncs  # noqa: E402

_arrayfuncs.register(FUNCTIONS)

# Excel/Gnumeric-parity function packs — each a pure-stdlib core module that
# registers its own names (math/trig/info, statistics + distributions, text +
# date/time, financial, engineering + database). A pack that breaks costs its own
# functions, never the engine: _loading records the failure and moves on.

#: Every pack abax tried to load, and ``{pack: reason}`` for those that failed.
#: ``abax doctor`` reports both.
FUNCTION_PACKS: list[str] = []
PACK_FAILURES: dict[str, str] = {}


@contextmanager
def _loading(pack: str):
    """Import and register one pack inside this, so a failure is kept and logged."""
    FUNCTION_PACKS.append(pack)
    try:
        yield
    except Exception as exc:  # noqa: BLE001 — a broken pack must not kill the engine
        PACK_FAILURES[pack] = f"{type(exc).__name__}: {exc}"
        _logger.warning("function pack %s did not load: %s", pack, PACK_FAILURES[pack])
        _logger.debug("function pack %s", pack, exc_info=True)


for _pack in ("math_fns", "stats_dist", "text_datetime_fns", "finance_fns",
              "finance_bonds", "engineering_fns", "gnumeric_fns", "gnumeric_math",
              "gnumeric_stats", "excel_modern", "dist_dotted", "regex_fns",
              "livefuncs", "sparkcell", "livearray"):
    with _loading(_pack):
        importlib.import_module(f"abax.core.{_pack}").register(FUNCTIONS)

# The amateur-radio logging pack lives under core.science (ISDUPE / QSOPOINTS).
with _loading("hamlog"):
    from ..science import hamlog as _hamlog  # noqa: E402
    _hamlog.register(FUNCTIONS)

# Modern dotted aliases (Excel 2010+) for functions that already exist under their
# legacy name with an identical signature — point both names at the same callable.
for _dotted, _canon in {
    "STDEV.S": "STDEV", "STDEV.P": "STDEVP", "VAR.S": "VAR", "VAR.P": "VARP",
    "MODE.SNGL": "MODE", "PERCENTILE.INC": "PERCENTILE", "QUARTILE.INC": "QUARTILE",
    "COVARIANCE.P": "COVAR", "NORM.DIST": "NORMDIST", "NORM.INV": "NORMINV",
    "NORM.S.INV": "NORMSINV", "CONFIDENCE.NORM": "CONFIDENCE",
    "CHISQ.DIST.RT": "CHIDIST", "CHISQ.INV.RT": "CHIINV",
    "F.DIST.RT": "FDIST", "F.INV.RT": "FINV",
    "FORECAST.LINEAR": "FORECAST", "SKEW.P": "SKEWP",
    "GAMMALN.PRECISE": "GAMMALN",
}.items():
    if _canon in FUNCTIONS:
        FUNCTIONS[_dotted] = FUNCTIONS[_canon]

# Context/reference functions (ROW, COLUMN, OFFSET, INDIRECT, ...) use a third
# calling convention: they receive the raw argument AST plus an EvalContext (the
# calling cell + resolver), so they can see references rather than values.
CONTEXT_FUNCTIONS: dict = {}
with _loading("reffuncs"):
    from .. import reffuncs as _reffuncs  # noqa: E402
    _reffuncs.register(CONTEXT_FUNCTIONS)

# LET / LAMBDA and the functional array helpers (MAP/REDUCE/SCAN/BYROW/BYCOL/
# MAKEARRAY) also use the context convention — they evaluate sub-expressions
# under name bindings carried on the EvalContext.
with _loading("lambda_fns"):
    from .. import lambda_fns as _lambda_fns  # noqa: E402
    _lambda_fns.register(CONTEXT_FUNCTIONS)
