"""``abax doctor`` — an aggregated environment health report.

A read-only diagnostic that answers "why isn't X working here?" in one shot:
which abax this is (version, and whether it's a frozen binary, a zipapp or an
installed package), the Python/platform it's running on, which optional
dependencies are present
(and what each falls back to without them), the code-isolation level and which
OS sandbox confinement is selected/available, the runtime directories and
whether each is writable, and whether ``settings.toml`` parses.

The one hard rule: **it must never crash.** Every probe is wrapped, and the
sandbox escape probe runs against a throwaway temp dir (never the user's real
scratch). A broken confinement, a missing directory, or a corrupt settings
file each surfaces as a report line, not a traceback. :func:`run_doctor`
returns an exit code — ``0`` when everything checked out, non-zero when a
probe found a problem worth a human's attention — so scripts and CI can gate
on it.

Each probe adds :class:`Item` rows to its section; the text and ``--json``
output are both written from those rows, so they cannot disagree. To add a
section, write a probe that takes ``add`` and list it in ``_SECTIONS``.

Nothing here imports Qt / Textual / curses, so it stays a fast path.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import _runtime as rt

_log = logging.getLogger(__name__)

# Exit codes: 0 = healthy, non-zero = a probe reported a problem. Kept small and
# additive so a caller can still distinguish "ran but degraded" from a crash.
OK = 0
PROBLEM = 1


@dataclass
class Item:
    """One line of the report.

    ``status`` is a word: ``ok``, ``missing``, ``problem``, ``warning``, or
    ``info`` for a plain fact. ``problem`` makes the exit code non-zero; a
    missing optional package is not one, a missing folder is.
    """

    name: str
    status: str = "info"
    detail: str = ""
    problem: bool = False

    def line(self) -> str:
        if self.status == "info":
            return f"{self.name}: {self.detail}"
        return f"{self.status}: {self.name}" + (f", {self.detail}" if self.detail else "")


@dataclass
class Report:
    """Every section's items, in order."""

    sections: list[tuple[str, list[Item]]] = field(default_factory=list)

    def _names(self, wanted: Callable[[Item], bool]) -> list[str]:
        return [i.name for _title, items in self.sections for i in items if wanted(i)]

    @property
    def problems(self) -> list[str]:
        return self._names(lambda i: i.problem)

    @property
    def warnings(self) -> list[str]:
        return self._names(lambda i: i.status == "warning" and not i.problem)

    def summary(self) -> str:
        """The one line that says whether anything needs attention, and what."""
        parts = []
        for word, names in (("problem", self.problems), ("warning", self.warnings)):
            if names:
                plural = "" if len(names) == 1 else "s"
                parts.append(f"{len(names)} {word}{plural}: {', '.join(names)}.")
        return "Summary: " + (" ".join(parts) or "ok. No problems found.")

    def to_dict(self) -> dict:
        return {
            "summary": self.summary(),
            "ok": not self.problems,
            "problems": self.problems,
            "warnings": self.warnings,
            "sections": [
                {"title": title,
                 "items": [{"name": i.name, "status": i.status, "detail": i.detail,
                            "problem": i.problem} for i in items]}
                for title, items in self.sections
            ],
        }

    def to_text(self) -> str:
        lines = [self.summary(), "abax doctor: environment health report"]
        for title, items in self.sections:
            lines += ["", title, *(f"  {i.line()}" for i in items)]
        return "\n".join(lines)


# What a probe is given to report with: ``add(name, status, detail, problem)``.
Add = Callable[..., None]


def _build_kind() -> str:
    """How this abax is running: frozen binary, zipapp, or an installed package.

    Reported because the three are debugged differently — a frozen bundle can't
    gain modules at runtime, and a zipapp has no writable package directory —
    and a bug report rarely says which one is in play.
    """
    if getattr(sys, "frozen", False):
        return "frozen binary (PyInstaller)"
    try:
        if ".pyz" in str(Path(__file__).resolve()).lower():
            return "zipapp (abax.pyz)"
    except Exception:
        _log.debug("the package location cannot be read", exc_info=True)
    return "installed package"


def _abax_build(add: Add) -> None:
    """Which abax this is — the first question any bug report has to answer.

    Deliberately the opening section: the report was shipped for months without
    the product version anywhere in it, so "attach your doctor output" could not
    establish which release a user was on.
    """
    try:
        from . import __version__
        add("version", detail=__version__)
    except Exception:
        # A version that can't be read is itself worth seeing in a bug report.
        _log.debug("the version cannot be read", exc_info=True)
        add("version", detail="(unknown)")
    add("build", detail=_build_kind())
    add("location", detail=Path(__file__).resolve().parent)


def _python_and_platform(add: Add) -> None:
    """Python version + interpreter + OS/arch."""
    try:
        add("python", detail=f"{platform.python_version()} "
                             f"({platform.python_implementation()})")
    except Exception:
        _log.debug("platform.python_version failed", exc_info=True)
        add("python", detail=sys.version.split()[0])
    add("executable", detail=sys.executable or "(unknown)")
    try:
        add("platform", detail=platform.platform())
    except Exception:
        _log.debug("platform.platform failed", exc_info=True)
        add("platform", detail=sys.platform)
    add("machine", detail=platform.machine() or "(unknown)")


def _dependency_matrix(add: Add) -> None:
    """The optional-dependency matrix, reusing :mod:`abax.diagnostics`.

    A missing optional package is not a problem: each has a fallback.
    """
    try:
        from .diagnostics import OPTIONAL_DEPENDENCIES

        rows = [(name, bool(info.get("available")), info.get("fallback", "n/a"))
                for name, info in OPTIONAL_DEPENDENCIES.items()]
    except Exception as exc:  # noqa: BLE001 - never let the report die here
        add("optional packages", "warning", f"could not read dependency matrix: {exc!r}")
        return
    present = sum(available for _name, available, _fallback in rows)
    add("present", detail=f"{present} of {len(rows)} (run 'abax deps' to fetch the rest)")
    for name, available, fallback in rows:
        if available:
            add(name, "ok")
        else:
            add(name, "missing", f"fallback: {fallback}")


def _function_packs(add: Add) -> None:
    """Whether every pack of worksheet functions loaded.

    The packs need nothing outside Python, so one that failed is a broken
    install: its functions all show ``#NAME?``.
    """
    from .core.functions import FUNCTION_PACKS, PACK_FAILURES

    for pack, reason in PACK_FAILURES.items():
        add(pack, "problem", f"did not load, its functions are missing. {reason}",
            problem=True)
    if not PACK_FAILURES:
        add("function packs", "ok", f"all {len(FUNCTION_PACKS)} loaded")


def _read_isolation_level() -> str:
    """The active ``code_isolation`` level from settings, defaulting to the same
    ``"isolated"`` the app uses when the setting is absent or unreadable."""
    try:
        from .settings import peek_settings

        return peek_settings()[0].code_isolation
    except Exception:
        _log.debug("the isolation level cannot be read", exc_info=True)
        return "isolated"


def _sandbox_selftest(confinement) -> str:
    """Run the filesystem-escape probe against a *throwaway* temp dir.

    Returns a short human verdict. Never raises: an unavailable confinement, a
    self-test that reports an escape, or an unexpected error all map to a line.
    We deliberately skip the network half (:func:`sandbox.selftest`'s
    ``check_network``) because we are *not* confined here — an unconfined doctor
    process would always 'escape', which says nothing about the strategy.
    """
    try:
        from . import sandbox

        # A temp dir the current (unconfined) process owns. The escape probe
        # writes *outside* this dir; under no confinement that write succeeds,
        # which is expected and merely confirms the probe machinery works.
        with tempfile.TemporaryDirectory(prefix="abax-doctor-") as scratch:
            escaped = sandbox._can_write_outside(scratch)
        if escaped is None:
            return "filesystem writes are already restricted in this process"
        return "ok, this process is unconfined, as expected for a report"
    except Exception as exc:  # noqa: BLE001
        return f"probe unavailable: {exc!r}"


def _code_isolation(add: Add) -> None:
    """Active isolation level + which OS confinement is selected/available."""
    level = _read_isolation_level()
    _labels = {
        "off": "in-process, no worker, no limits, not a security boundary",
        "isolated": "out-of-process worker and resource limits, crash isolation",
        "strict": "out-of-process worker and OS confinement, fail-closed boundary",
    }
    add("level", detail=f"{level} ({_labels.get(level, 'unknown level')})")

    confinement = None
    available = False
    try:
        from . import sandbox

        confinement = sandbox.select_confinement()
    except Exception as exc:  # noqa: BLE001
        add("confinement", "warning", f"selection failed: {exc!r}")

    if confinement is not None:
        try:
            name = getattr(confinement, "name", "?")
            available = bool(confinement.available())
        except Exception as exc:  # noqa: BLE001
            add("confinement", "warning", f"probe error: {exc!r}")
        else:
            add("confinement",
                detail=f"{name} ({'available' if available else 'not available'})")
        try:
            add("confinement detail", detail=confinement.describe())
        except Exception:
            _log.debug("the confinement cannot describe itself", exc_info=True)

    # Strict mode with nothing to confine it means no code runs at all: a real,
    # actionable problem.
    if level == "strict" and not available:
        add("strict isolation", "problem",
            "no OS confinement is available here, so code will refuse to run",
            problem=True)

    add("self-test", detail=_sandbox_selftest(confinement))


def _runtime_dirs() -> "list[tuple[str, Path]]":
    """The runtime directories to probe, in report order.

    Uses whichever of config/data/cache/state/log/exchange ``_runtime`` actually
    exposes (it defines CONFIG/DATA/CACHE/LOG/EXCHANGE today; a future STATE_DIR
    is picked up automatically), so the report never invents a path.
    """
    wanted = (
        ("config", "CONFIG_DIR"),
        ("data", "DATA_DIR"),
        ("cache", "CACHE_DIR"),
        ("state", "STATE_DIR"),
        ("log", "LOG_DIR"),
        ("exchange", "EXCHANGE_DIR"),
    )
    dirs: list[tuple[str, Path]] = []
    for label, attr in wanted:
        path = getattr(rt, attr, None)
        if path is not None:
            dirs.append((label, Path(path)))
    return dirs


def _probe_writable(path: Path) -> str:
    """Classify *path*: missing / not-a-dir / writable / read-only.

    Probes by actually creating and deleting a temp file inside the dir (the
    only portable truth on Windows, where ``os.access(..., W_OK)`` lies). Never
    raises; a surprising error is reported as text.
    """
    try:
        if not path.exists():
            return "missing, will be created on next launch"
        if not path.is_dir():
            return "not a folder"
    except OSError as exc:
        return f"cannot be checked, {exc.__class__.__name__}"
    try:
        # ``tempfile`` picks a unique name and cleans up, so concurrent doctors
        # don't collide and nothing is left behind.
        fd, probe = tempfile.mkstemp(prefix=".abax-doctor-", dir=str(path))
        os.close(fd)
        os.remove(probe)
        return "writable"
    except OSError as exc:
        return f"not writable, {exc.__class__.__name__}"
    except Exception as exc:  # noqa: BLE001
        return f"probe error, {exc!r}"


def _runtime_directories(add: Add) -> None:
    """Report each runtime dir + whether it is writable (if not, a problem)."""
    dirs = _runtime_dirs()
    if not dirs:
        add("folders", detail="none exposed by abax._runtime")
    for label, path in dirs:
        state = _probe_writable(path)
        if state == "writable":
            add(f"{label} folder", "ok", f"writable, {path}")
        else:
            status = "missing" if state.startswith("missing") else "problem"
            detail = state.removeprefix("missing, ")
            add(f"{label} folder", status, f"{detail}, {path}", problem=True)


def _settings_health(add: Add) -> None:
    """Whether ``settings.toml`` exists and parses. A file that exists but cannot
    be read is a problem; an absent one is fine, since the defaults need no file.

    Only looks: a ``settings.json`` from an older abax is left for the next start
    to convert, and a damaged file for it to copy."""
    from . import settingsfile
    from .settings import peek_settings, read_json, settings_path

    path = settings_path()
    old = path.with_name("settings.json")
    found = settingsfile.read(path)
    use_old = found.status == "missing" and old.exists()
    add("file", detail=old if use_old else path)
    kept = [item.name for file in (path, old) for item in settingsfile.copies(file)]
    if kept:
        add("damaged copies", detail=", ".join(kept))

    def bad(detail: str) -> None:
        add("settings", "problem", detail, problem=True)

    if use_old:
        status, _values = read_json(old)
        if status == "ok":
            return add("settings", "ok",
                       "settings.json found; it will be converted at the next start.")
        return bad({
            "damaged": "settings.json is damaged. abax will keep a copy and use "
                       "defaults at the next start.",
            "unreadable": "settings.json could not be opened.",
            "version": "settings.json has a version abax cannot read."}[status])
    if found.status == "missing":
        return add("settings", "ok", "absent, defaults are in use")
    settings, problems = peek_settings()
    if found.status != "ok":
        return bad(problems[0])
    if problems:
        count = ("1 setting at its default" if len(problems) == 1
                 else f"{len(problems)} settings at their default")
        return add("settings", "warning",
                   f"{path.name} reads, with {count}: {' '.join(problems)}")
    add("settings", "ok",
        f"parses, theme={settings.theme}, isolation={settings.code_isolation}")


# Title, probe, and whether the probe itself breaking counts as a problem.
_SECTIONS: tuple[tuple[str, Callable[[Add], None], bool], ...] = (
    ("abax", _abax_build, False),
    ("Python & platform", _python_and_platform, False),
    ("Optional dependencies", _dependency_matrix, False),
    ("Function packs", _function_packs, True),
    ("Code isolation & sandbox", _code_isolation, False),
    ("Runtime directories", _runtime_directories, True),
    ("Settings", _settings_health, True),
)


def collect_report() -> Report:
    """Run every probe. Each is guarded, so one failure cannot end the report."""
    report = Report()
    for title, probe, matters in _SECTIONS:
        items: list[Item] = []

        def add(name: str, status: str = "info", detail: object = "",
                problem: bool = False, _items: list[Item] = items) -> None:
            _items.append(Item(name, status, " ".join(str(detail).split()), problem))

        try:
            probe(add)
        except Exception as exc:  # noqa: BLE001
            add(f"{title} probe", "problem" if matters else "warning",
                f"failed: {exc!r}", problem=matters)
        report.sections.append((title, items))
    return report


def run_doctor(stream=None, *, json_output: bool = False) -> int:
    """Print an aggregated environment health report to *stream*.

    *stream* defaults to :data:`sys.stdout`; ``json_output`` writes the same
    report as JSON. Returns ``0`` when every probe was happy, or a non-zero exit
    code when one reported a problem (an unwritable runtime directory, an
    unparseable ``settings.toml``, a function pack that did not load, or strict
    isolation selected with no confinement available). Never raises: each section is independently guarded,
    so even a wholly broken environment yields a report rather than a traceback.
    """
    if stream is None:
        stream = sys.stdout
    report = collect_report()
    text = json.dumps(report.to_dict(), indent=2) if json_output else report.to_text()
    for line in text.split("\n"):
        try:
            stream.write(line + "\n")
        except Exception:  # a closed pipe or an odd encoding costs a line, not the report
            _log.debug("a report line could not be written", exc_info=True)
    return PROBLEM if report.problems else OK


if __name__ == "__main__":  # pragma: no cover - manual invocation convenience
    raise SystemExit(run_doctor())
