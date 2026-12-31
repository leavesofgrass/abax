"""A failed SBOM never blocks a release.

The SBOM steps install a tool from PyPI inside the jobs that build the wheel,
the zipapp and the AppImage. If one failed, its job failed, and the GitHub
release and the PyPI upload waited on that job.
"""

from __future__ import annotations

from pathlib import Path

RELEASE = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml"


def _lines() -> list[str]:
    return RELEASE.read_text(encoding="utf-8").splitlines()


def test_every_sbom_step_may_fail_without_failing_its_job():
    lines = _lines()
    steps = [i for i, line in enumerate(lines)
             if line.strip() == "- name: List the contents (SBOM)"]
    assert len(steps) == 5
    for i in steps:
        assert lines[i + 1].strip() == "continue-on-error: true", lines[i + 1]


def test_a_missing_sbom_file_is_a_warning_not_an_error():
    lines = _lines()
    uploads = [i for i, line in enumerate(lines)
               if line.strip() == "path: sbom/*.cdx.json"]
    assert len(uploads) == 5
    for i in uploads:
        assert lines[i + 1].strip() == "if-no-files-found: warn", lines[i + 1]
