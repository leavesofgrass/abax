"""Optional packages that do not support this Python are not offered.

pymc has no release for Python 3.15, so ``pip install abax[all]`` failed there.
Three places must agree: the marker in pyproject.toml, the installer
(:mod:`abax.autodeps`) and the feature chooser. The Python version is patched,
so both sides of the limit are checked on every machine.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from abax import autodeps

_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def installs(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(autodeps, "_MARKER_DIR", str(tmp_path))
    monkeypatch.setattr(autodeps, "_INSTALL_FN", lambda pip, **kw: calls.append(pip) or True)
    monkeypatch.setattr(autodeps, "_attempted_session", set())
    monkeypatch.setattr(autodeps, "_enabled_override", True)
    monkeypatch.setattr(autodeps, "installed", lambda mod: False)
    monkeypatch.delenv("ABAX_NO_AUTOINSTALL", raising=False)
    return calls


def _on(monkeypatch, *version):
    monkeypatch.setattr(autodeps, "_python", lambda: version)


def test_bayes_is_not_installed_on_python_3_15(installs, monkeypatch, tmp_path):
    _on(monkeypatch, 3, 15)
    assert autodeps.ensure_feature("bayes", background=False, force=True) == []
    assert installs == []
    # No marker either: after a move to a supported Python it must still be tried.
    assert not (tmp_path / "pymc.attempted").exists()


def test_bayes_is_still_installed_on_python_3_14(installs, monkeypatch):
    _on(monkeypatch, 3, 14)
    assert autodeps.ensure_feature("bayes", background=False) == ["pymc"]
    assert installs == ["pymc"]


def test_the_full_set_skips_only_pymc_on_python_3_15(installs, monkeypatch):
    _on(monkeypatch, 3, 15)
    got = autodeps.prefetch_all(background=False)
    assert set(got) == {pip for pip, _ in autodeps.ALL} - {"pymc"}


def test_feature_limit_names_the_newest_python_that_works(monkeypatch):
    _on(monkeypatch, 3, 15)
    assert autodeps.newest_python("bayes") == "3.14"
    assert autodeps.newest_python("excel") is None
    _on(monkeypatch, 3, 14)
    assert autodeps.newest_python("bayes") is None


def test_pyproject_marker_and_installer_limit_agree():
    data = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    major, minor = autodeps.FIRST_UNSUPPORTED_PYTHON["pymc"]
    assert data["project"]["optional-dependencies"]["bayes"] == [
        f"pymc; python_version < '{major}.{minor}'"]


def test_windows_curses_is_not_asked_for_on_python_3_15():
    """windows-curses has wheels up to Python 3.14 and no source release.

    Without the limit, ``pip install abax[tui]`` (and so ``thin`` and ``all``)
    fails on Windows with Python 3.15. The Textual view needs no curses.
    """
    data = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    tui = data["project"]["optional-dependencies"]["tui"]
    curses = [dep for dep in tui if dep.startswith("windows-curses")]
    assert curses == ["windows-curses; sys_platform == 'win32' and python_version < '3.15'"]
    assert "textual" in tui


# --- the reports ------------------------------------------------------------


def test_reason_lines_name_the_package_and_the_python(monkeypatch):
    _on(monkeypatch, 3, 15)
    assert autodeps.unsupported_notes() == ["Needs Python 3.14 or older: pymc"]
    _on(monkeypatch, 3, 14)
    assert autodeps.unsupported_notes() == []


def _deps_report(monkeypatch):
    from abax import diagnostics
    from abax.core import pandoc, ptyterm

    monkeypatch.setattr(pandoc, "available", lambda: False)
    monkeypatch.setattr(ptyterm, "pty_available", lambda: False)
    return diagnostics.format_deps().splitlines()


def test_dependency_report_says_why_pymc_is_absent(installs, monkeypatch):
    _on(monkeypatch, 3, 15)
    lines = _deps_report(monkeypatch)
    assert "  Needs Python 3.14 or older: pymc" in lines
    _on(monkeypatch, 3, 14)
    assert not [ln for ln in _deps_report(monkeypatch) if "Needs Python" in ln]


def test_deps_command_says_why_pymc_is_skipped(installs, monkeypatch, capsys):
    from abax import app

    _on(monkeypatch, 3, 15)
    assert app._cmd_deps() == 0
    out = capsys.readouterr().out.splitlines()
    assert "Needs Python 3.14 or older: pymc" in out
    assert "pymc" not in installs

    _on(monkeypatch, 3, 14)
    assert app._cmd_deps() == 0
    assert "Needs Python" not in capsys.readouterr().out


# --- the chooser ------------------------------------------------------------


@pytest.fixture()
def chooser(installs):
    pytest.importorskip("abax.gui._qtcompat")
    from abax.gui._qtcompat import QApplication, QWidget
    from abax.gui.dialogs.deps_dialog import DependencyChooser
    from abax.settings import Settings

    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    owner._settings = Settings()
    yield lambda: DependencyChooser(owner)
    owner.deleteLater()
    del app


def test_chooser_says_why_bayes_is_unavailable(chooser, installs, monkeypatch):
    _on(monkeypatch, 3, 15)
    dlg = chooser()
    box = dlg._boxes["bayes"]
    assert not box.isEnabled()
    assert not box.isChecked()
    # Key fact first, so it is what a 40-cell Braille line shows.
    assert box.text().startswith("Needs Python 3.14 or older")

    dlg._apply_preset("all")
    assert "bayes" not in dlg.selected()
    assert "science" in dlg.selected()


def test_chooser_offers_bayes_on_python_3_14(chooser, monkeypatch):
    _on(monkeypatch, 3, 14)
    dlg = chooser()
    assert dlg._boxes["bayes"].isEnabled()
    dlg._apply_preset("all")
    assert "bayes" in dlg.selected()
