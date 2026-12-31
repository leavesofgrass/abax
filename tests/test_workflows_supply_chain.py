"""What the workflows may run, and what they may publish.

A tag such as ``v5`` can be moved to other code after it was reviewed; a commit
hash cannot. So every action is named by its full hash, and the release jobs
keep the conditions that stop a manual run from publishing.

These read the workflows as text, for the reason in ``test_ci_config.py``: the
``dev`` extra has no YAML parser, and a test that skipped would guard nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
_NAMES = sorted(p.name for p in _WORKFLOWS.iterdir() if p.suffix in (".yml", ".yaml"))

_USES = re.compile(r"""^\s*(?:-\s*)?["']?uses["']?\s*:""")
_PINNED = re.compile(
    r"^\s*(?:- )?uses: [\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$")


def _text(name: str) -> str:
    return (_WORKFLOWS / name).read_text(encoding="utf-8")


def _uses_lines(text: str) -> "list[str]":
    return [line for line in text.splitlines() if _USES.match(line)]


def _unpinned(text: str) -> "list[str]":
    return [line.strip() for line in _uses_lines(text) if not _PINNED.match(line)]


def _jobs(text: str) -> "dict[str, str]":
    """Job id -> that job's own lines, without comment lines."""
    body = text.split("\njobs:\n")[1]
    body = "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("#"))
    parts = re.split(r"(?m)^  ([A-Za-z][\w-]*):\s*$", body)
    return dict(zip(parts[1::2], parts[2::2]))


def _condition(job: str) -> str:
    """A job's own ``if``, on one line; empty when it has none."""
    found = re.search(r"(?m)^    if: (?:>-\n((?:      .*\n)+)|(.*)$)", job)
    return " ".join((found.group(1) or found.group(2)).split()) if found else ""


def _top_permissions(text: str) -> "list[str]":
    head = text.split("\njobs:\n")[0]
    found = re.search(r"(?m)^permissions:\n((?:  .*\n?)+)", head)
    return [ln.strip() for ln in found.group(1).splitlines()] if found else []


def _permissions(job: str) -> "set[str]":
    found = re.search(r"(?m)^    permissions:\n((?:      .*\n?)+)", job)
    lines = found.group(1).splitlines() if found else []
    return {ln.split("#")[0].strip() for ln in lines}


# ── Pinned actions ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", _NAMES)
def test_every_action_is_pinned_by_commit_hash(name):
    text = _text(name)
    assert _uses_lines(text), f"{name}: no uses line was found"
    assert _unpinned(text) == [], f"{name}: pin these by hash, with the tag after it"


_HASH = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize("line", [
    "      - uses: actions/checkout@v5",
    "        uses: pypa/gh-action-pypi-publish@release/v1",
    "      - uses: actions/checkout@main # v5.1.0",
    f"      - uses: actions/checkout@{_HASH[:7]} # v5.1.0",
    f"      - uses: actions/checkout@{_HASH[:39]} # v5.1.0",
    f"      - uses: actions/checkout@{_HASH}",
    f"      - 'uses': actions/checkout@{_HASH[:7]}",
    "      - uses: docker://alpine:3",
])
def test_the_pin_check_catches_a_loose_reference(line):
    assert _unpinned(f"    steps:\n{line}\n") == [line.strip()]


def test_the_pin_check_accepts_a_pinned_reference():
    good = (f"      - uses: actions/checkout@{_HASH} # v5.1.0\n"
            f"        uses: owner/repo/sub@{_HASH} # v1.2.3\n")
    assert len(_uses_lines(good)) == 2
    assert _unpinned(good) == []


def test_one_action_has_one_hash_everywhere():
    seen: "dict[str, set[str]]" = {}
    for name in _NAMES:
        for line in _uses_lines(_text(name)):
            action, ref = line.split("uses:")[1].strip().split("@", 1)
            seen.setdefault(action, set()).add(ref)
    assert {a: refs for a, refs in seen.items() if len(refs) > 1} == {}


# ── Permissions ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", _NAMES)
def test_every_workflow_starts_read_only(name):
    assert _top_permissions(_text(name)) == ["contents: read"]


def test_only_the_deploy_job_can_write_pages():
    jobs = _jobs(_text("docs.yml"))
    assert _permissions(jobs["build"]) == set()
    assert _permissions(jobs["deploy"]) == {"pages: write", "id-token: write"}


def test_each_publishing_job_has_only_what_it_needs():
    jobs = _jobs(_text("release.yml"))
    assert _permissions(jobs["pypi"]) == {"id-token: write"}
    assert _permissions(jobs["release"]) == {
        "contents: write", "id-token: write", "attestations: write"}


# ── Publishing ───────────────────────────────────────────────────────────────

_ON_A_TAG = "startsWith(github.ref, 'refs/tags/v')"


def test_pypi_publishes_only_on_a_version_tag():
    job = _jobs(_text("release.yml"))["pypi"]
    assert "pypa/gh-action-pypi-publish@" in job
    assert _condition(job) == _ON_A_TAG


def test_the_github_release_is_made_only_on_a_version_tag():
    job = _jobs(_text("release.yml"))["release"]
    assert "softprops/action-gh-release@" in job
    condition = _condition(job)
    assert condition.startswith(_ON_A_TAG + " && ")
    assert "||" not in condition


def test_nothing_else_publishes():
    publishers = ("pypa/gh-action-pypi-publish@", "softprops/action-gh-release@",
                  "twine upload", "gh release")
    found = {(name, job) for name in _NAMES
             for job, body in _jobs(_text(name)).items()
             if any(p in body for p in publishers)}
    assert found == {("release.yml", "pypi"), ("release.yml", "release")}


def test_a_release_starts_only_from_a_version_tag_or_by_hand():
    head = _text("release.yml").split("\npermissions:\n")[0]
    trigger = head.split("\non:\n")[1]
    trigger = [ln for ln in trigger.splitlines() if ln and not ln.startswith("#")]
    assert trigger == ["  push:", '    tags: ["v*"]', "  workflow_dispatch:"]


# ── Provenance and SBOMs ─────────────────────────────────────────────────────

def test_assets_are_attested_before_they_are_published():
    job = _jobs(_text("release.yml"))["release"]
    download = job.index("actions/download-artifact@")
    attest = job.index("actions/attest-build-provenance@")
    publish = job.index("softprops/action-gh-release@")
    assert download < attest < publish
    # The same files: what is published is what was attested.
    assert "subject-path: artifacts/**/*\n" in job
    assert "files: artifacts/**/*\n" in job


def _uploads(job: str) -> "dict[str, str]":
    """Artifact name -> uploaded path."""
    return dict(re.findall(
        r"upload-artifact@.*\n\s+with:\n\s+name: (\S+)\n\s+path: (\S+)", job))


@pytest.mark.parametrize("job, bundle", [
    ("wheel", "wheel"),
    ("pyz", "pyz"),
    ("appimage", "appimage"),
    ("windows-binary", "windows-binary"),
    ("macos-binary", "macos-binary-arm64"),
])
def test_each_bundle_has_its_own_sbom_artifact(job, bundle):
    body = _jobs(_text("release.yml"))[job]
    uploads = _uploads(body)
    assert set(uploads) == {bundle, f"sbom-{bundle}"}
    assert uploads[f"sbom-{bundle}"] == "sbom/*.cdx.json"
    # An SBOM inside the wheel artifact would be sent to PyPI and refused.
    assert not uploads[bundle].startswith("sbom")
    assert '"cyclonedx-bom==$SBOM_TOOL_VERSION"' in body


def test_the_sbom_tool_is_pinned_and_stays_out_of_the_package():
    head = _text("release.yml").split("\njobs:\n")[0]
    assert re.search(r'(?m)^  SBOM_TOOL_VERSION: "\d+\.\d+\.\d+"$', head)
    pyproject = (_WORKFLOWS.parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert "cyclonedx" not in pyproject


# ── The type check ───────────────────────────────────────────────────────────

def test_the_type_check_reports_and_does_not_block():
    jobs = _jobs(_text("ci.yml"))
    assert re.search(r"(?m)^    continue-on-error: true$", jobs["types"])
    assert re.search(r'pip install "mypy==\d+\.\d+\.\d+"', jobs["types"])
    assert re.search(r"-m mypy .*abax/core$", jobs["types"], re.MULTILINE)
    others = {job for job, body in jobs.items() if "continue-on-error" in body}
    assert others == {"types"}
