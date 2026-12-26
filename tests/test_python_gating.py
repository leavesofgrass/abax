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
