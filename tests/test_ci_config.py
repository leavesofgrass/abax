"""Facts about packaging and CI that nothing else would notice losing.

A workflow that drops its time limit, or a release that stops waiting for the
tests, still looks green. These read the files as text: the ``dev`` extra has no
YAML parser, and a test that skipped in CI would guard nothing.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_WORKFLOWS = _ROOT / ".github" / "workflows"


def _text(name: str) -> str:
    return (_WORKFLOWS / name).read_text(encoding="utf-8")


def _head(name: str) -> str:
    """The workflow above ``jobs:``."""
    return _text(name).split("\njobs:\n")[0]


def _jobs(name: str) -> "dict[str, str]":
    """Job id -> that job's own lines."""
    body = _text(name).split("\njobs:\n")[1]
    parts = re.split(r"(?m)^  ([A-Za-z][\w-]*):\s*$", body)
    return dict(zip(parts[1::2], parts[2::2]))


@pytest.fixture(scope="module")
def pyproject():
    return tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_job_splitter_sees_the_real_jobs():
    assert {"check", "science", "coverage", "bench"} <= set(_jobs("ci.yml"))
    assert {"wheel", "release", "pypi"} <= set(_jobs("release.yml"))


@pytest.mark.parametrize("name", sorted(p.name for p in _WORKFLOWS.glob("*.yml")))
def test_every_job_has_a_time_limit(name):
    unlimited = [job for job, body in _jobs(name).items()
                 if not re.search(r"(?m)^    timeout-minutes: \d+\s*$", body)]
    assert unlimited == [], f"{name}: no timeout-minutes on {unlimited}"


def test_every_test_has_a_time_limit(pyproject):
    options = pyproject["tool"]["pytest"]["ini_options"]
    assert options["timeout"] == 300


def test_the_matrix_and_the_classifiers_name_the_same_pythons(pyproject):
    row = re.search(r"(?m)^        python: \[(.*)\]", _jobs("ci.yml")["check"]).group(1)
    tested = set(re.findall(r'"([\d.]+)"', row))
    prefix = "Programming Language :: Python :: "
    declared = {c.removeprefix(prefix) for c in pyproject["project"]["classifiers"]
                if c.startswith(prefix + "3.")}
    assert "3.15" in tested
    assert declared == tested


def test_ci_also_runs_weekly_and_by_hand():
    head = _head("ci.yml")
    assert re.search(r"(?m)^  schedule:\n    - cron: ", head)
    assert re.search(r"(?m)^  workflow_dispatch:", head)


def test_the_release_token_is_read_only_except_where_needed():
    head = _head("release.yml")
    assert re.search(r"(?m)^permissions:\n  contents: read$", head)
    assert "write" not in head.split("\npermissions:\n")[1]
    writers = {job for job, body in _jobs("release.yml").items()
               if re.search(r"(?m)^      [\w-]+: write\b", body)}
    assert writers == {"release", "pypi"}


def test_publishing_waits_for_ci():
    jobs = _jobs("release.yml")
    for job in ("release", "pypi"):
        needs = re.search(r"(?m)^    needs: \[(.*)\]", jobs[job]).group(1)
        assert "ci-passed" in needs, job
    # `release` has its own `if` with !cancelled(), which switches off the
    # implicit "every needed job succeeded" check, so it must ask by name.
    assert "needs.ci-passed.result == 'success'" in jobs["release"]
    assert "github.sha" in jobs["ci-passed"]


def test_dependabot_covers_actions_and_pip_weekly():
    text = (_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.findall(r"package-ecosystem: (\S+)", text) == ["github-actions", "pip"]
    assert re.findall(r"interval: (\S+)", text) == ["weekly", "weekly"]


def test_lint_covers_the_whole_repository():
    text = (_ROOT / "justfile").read_text(encoding="utf-8")
    assert re.search(r"(?m)^lint:\n    \{\{python\}\} -m ruff check \.$", text)
