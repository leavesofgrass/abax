"""``just clean`` lists first, stays inside the repository, and asks for --apply.

Every test works on a temp folder it made itself. Nothing here points the
script at the real repository.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def clean():
    path = _ROOT / "scripts" / "clean.py"
    spec = importlib.util.spec_from_file_location("abax_clean_script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "repo"
    for name in ("dist", "build", "_stage", "__pycache__", ".pytest_cache", "abax.egg-info"):
        (root / name).mkdir(parents=True)
        (root / name / "made.txt").write_text("x", encoding="utf-8")
    (root / "abax.pyz").write_text("x", encoding="utf-8")
    # Must survive: source, a nested folder that shares a target's name, and
    # names that merely start like one.
    (root / "abax" / "build").mkdir(parents=True)
    (root / "abax" / "build" / "keep.py").write_text("x", encoding="utf-8")
    (root / "build-notes.md").write_text("x", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]", encoding="utf-8")
    return root


KEPT = {"abax", "build-notes.md", "pyproject.toml"}


def _names(folder):
    return {p.name for p in folder.iterdir()}


def test_the_default_is_a_dry_run(clean, repo, capsys):
    before = _names(repo)
    assert clean.main([], root=repo) == 0
    assert _names(repo) == before
    out = capsys.readouterr().out
    assert "Nothing removed" in out
    for name in before - KEPT:
        assert str(repo.resolve() / name) in out


def test_apply_removes_exactly_the_listed_targets(clean, repo):
    assert clean.main(["--apply"], root=repo) == 0
    assert _names(repo) == KEPT
    assert (repo / "abax" / "build" / "keep.py").exists()


def test_nothing_to_clean_is_a_success(clean, tmp_path, capsys):
    assert clean.main(["--apply"], root=tmp_path) == 0
    assert "Nothing to remove" in capsys.readouterr().out


def test_an_unknown_flag_removes_nothing(clean, repo):
    before = _names(repo)
    with pytest.raises(SystemExit):
        clean.main(["--force"], root=repo)
    assert _names(repo) == before


def test_a_target_outside_the_repository_stops_the_whole_run(
        clean, repo, tmp_path, monkeypatch, capsys):
    outside = tmp_path / "outside"
    outside.mkdir()
    real = clean.find_targets
    monkeypatch.setattr(clean, "find_targets", lambda root: [*real(root), outside])
    before = _names(repo)
    assert clean.main(["--apply"], root=repo) == 1
    assert outside.is_dir()
    assert _names(repo) == before, "a refused run must remove nothing at all"
    assert "Refused" in capsys.readouterr().err


def test_the_repository_itself_is_refused(clean, repo, monkeypatch):
    monkeypatch.setattr(clean, "find_targets", lambda root: [root])
    assert clean.main(["--apply"], root=repo) == 1
    assert repo.is_dir()


def test_a_link_to_another_folder_is_refused(clean, tmp_path):
    root = tmp_path / "linked"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("x", encoding="utf-8")
    try:
        os.symlink(outside, root / "build", target_is_directory=True)
    except OSError:
        pytest.skip("this account may not create links")
    assert clean.main(["--apply"], root=root) == 1
    assert (outside / "precious.txt").exists()


def test_hidden_characters_in_a_name_are_spelled_out(clean):
    assert clean.show("build" + chr(0xF03A)) == "build<U+F03A>"


def test_the_just_recipe_calls_the_script():
    text = (_ROOT / "justfile").read_text(encoding="utf-8")
    recipe = text[text.index("\nclean"):]
    assert "scripts/clean.py" in recipe
    assert "rm -rf" not in text
