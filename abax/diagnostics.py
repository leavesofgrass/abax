"""Optional-dependency registry and ``--deps`` output.

Single source of truth for which optional packages are present and what
abax falls back to without them. Printed by ``abax --deps`` (a fast path
that must never create a venv).
"""

from __future__ import annotations

import importlib.util as _ilu

from . import _runtime as rt


def _has(module: str) -> bool:
    """True if *module* is importable (without importing it)."""
    try:
        return _ilu.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


OPTIONAL_DEPENDENCIES = {
    "msgspec": {
        "available": rt._HAS_MSGSPEC,
        "fallback": "stdlib json (slower, no schema validation)",
        "purpose": "fast settings/state serialization",
    },
    "platformdirs": {
        "available": rt._HAS_PLATFORMDIRS,
        "fallback": "stdlib path logic",
        "purpose": "cross-platform config/data/cache directories",
    },
    "openpyxl": {
        "available": rt._HAS_OPENPYXL,
        "fallback": "CSV / native JSON only (no .xlsx import/export)",
        "purpose": "Excel import and export",
    },
    "py7zr": {
        "available": _has("py7zr"),
        "fallback": "zip / tar archives only (no .7z create/extract/open)",
        "purpose": "7-Zip (.7z) archives in the file manager",
    },
    "matplotlib": {
        "available": _has("matplotlib"),
        "fallback": "built-in pure-SVG chart renderer",
        "purpose": "matplotlib rendering backend for embedded charts",
    },
    "Qt (PySide6/PyQt6)": {
        "available": rt._HAS_QT,
        "fallback": "TUI / CLI only",
        "purpose": "desktop GUI (PySide6 preferred; PyQt6 also works)",
    },
    "textual": {
        "available": rt._HAS_TEXTUAL,
        "fallback": "curses TUI",
        "purpose": "rich async TUI",
    },
    "numpy": {
        "available": _has("numpy"),
        "fallback": "pure-Python core engines (np absent from the console)",
        "purpose": "fast arrays / linear algebra in the Python console",
    },
    "pandas": {
        "available": _has("pandas"),
        "fallback": "stdlib + core engines (no DataFrames in the console)",
        "purpose": "DataFrames & data wrangling (sheet_to_df / df_to_sheet)",
    },
    "scipy": {
        "available": _has("scipy"),
        "fallback": "abax core stats engines",
        "purpose": "scientific computing — scipy.stats / optimize / signal",
    },
    "statsmodels": {
        "available": _has("statsmodels"),
        "fallback": "abax core regression only",
        "purpose": "regression, GLM, ANOVA, time series, biostatistics",
    },
    "scikit-learn": {
        "available": _has("sklearn"),
        "fallback": "abax core ML engines (ml/trees/cluster/gmm)",
        "purpose": "machine learning toolkit (sklearn)",
    },
    "lifelines": {
        "available": _has("lifelines"),
        "fallback": "no survival analysis",
        "purpose": "survival analysis / Kaplan–Meier / Cox (biostatistics)",
    },
    "pingouin": {
        "available": _has("pingouin"),
        "fallback": "scipy.stats / statsmodels",
        "purpose": "clean statistics API with effect sizes & power",
    },
    "scikit-survival": {
        "available": _has("sksurv"),
        "fallback": "lifelines",
        "purpose": "ML-based survival analysis (random survival forests, etc.)",
    },
    "pymc": {
        "available": _has("pymc"),
        "fallback": "no probabilistic programming",
        "purpose": "Bayesian / probabilistic programming (MCMC)",
    },
    "h5py": {
        "available": _has("h5py"),
        "fallback": "no .h5 / .hdf5 import",
        "purpose": "HDF5 (.h5/.hdf5) dataset import",
    },
    "PyNEC": {
        "available": _has("PyNEC"),
        "fallback": "built-in method-of-moments antenna solver",
        "purpose": "reference-grade NEC antenna field solving",
    },
    "pyreadstat": {
        "available": _has("pyreadstat"),
        "fallback": "no Stata (.dta) / SPSS (.sav) import",
        "purpose": "read Stata / SPSS statistical data files",
    },
    "psycopg": {
        "available": _has("psycopg"),
        "fallback": "no PostgreSQL database import (pymysql still covers MySQL)",
        "purpose": "read tables from a live PostgreSQL database (DB-API 2.0)",
    },
    "pymysql": {
        "available": _has("pymysql"),
        "fallback": "no MySQL database import (psycopg still covers PostgreSQL)",
        "purpose": "read tables from a live MySQL database (DB-API 2.0)",
    },
    "sgp4": {
        "available": _has("sgp4"),
        "fallback": "no satellite pass prediction",
        "purpose": "SGP4/TLE satellite orbit propagation for pass prediction",
    },
    "pyttsx3": {
        "available": _has("pyttsx3"),
        "fallback": "no spoken feedback (accessibility)",
        "purpose": "offline text-to-speech for the speak-on-move accessibility option",
    },
    "RestrictedPython": {
        "available": _has("RestrictedPython"),
        "fallback": "the 'restricted' isolation tier falls back to a plain in-process run",
        "purpose": "AST-allowlisted execution for the 'restricted' code-isolation tier",
    },
}


def format_deps() -> str:
    """The ``--deps`` report: the counts first, then one line per dependency."""
    rows = [(name, bool(info["available"]), info["fallback"])
            for name, info in OPTIONAL_DEPENDENCIES.items()]
    # External tool (not a Python package): pandoc for LaTeX → MathML equations.
    try:
        from .core import pandoc as _pandoc

        has_pandoc = _pandoc.available()
    except Exception:
        has_pandoc = False
    rows.append(("pandoc", has_pandoc, "built-in subset MathML"))
    # True PTY terminal: pywinpty (Windows) / os.openpty (POSIX) + pyte.
    try:
        from .core.ptyterm import pty_available

        has_pty = pty_available()
    except Exception:
        has_pty = False
    rows.append(("PTY (pyte), true terminal", has_pty, "line-oriented terminal"))

    present = sum(ok for _name, ok, _fallback in rows)
    lines = [f"abax optional dependencies: {present} ok, {len(rows) - present} missing "
             f"(Python {rt.PY_VERSION.major}.{rt.PY_VERSION.minor})", ""]
    lines.extend(f"  ok: {name}" if ok else f"  missing: {name}, fallback: {fallback}"
                 for name, ok, fallback in rows)
    lines.append("")
    try:
        from . import autodeps

        present = sum(1 for _pip, mod in autodeps.ALL if autodeps.installed(mod))
        on = "on" if autodeps.enabled() else "off"
        lines.append(f"  auto-install: {on}  ({present}/{len(autodeps.ALL)} optional "
                     "packages present; run 'abax deps' to fetch the rest)")
        # 'abax deps' never fetches these, so say why the count stays short.
        lines.extend(f"  {note}" for note in autodeps.unsupported_notes())
    except Exception:
        pass
    lines.append("")
    lines.append(f"  config: {rt.CONFIG_DIR}")
    lines.append(f"  data:   {rt.DATA_DIR}")
    lines.append(f"  cache:  {rt.CACHE_DIR}")
    lines.append(f"  log:    {rt.LOG_DIR}")
    return "\n".join(lines)
