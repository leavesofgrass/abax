"""``Document.warnings``: notes that loaders and savers leave for the user."""

from __future__ import annotations

import pytest

from abax.core.workbook import Workbook
from abax.engine import document as docmod
from abax.engine.document import Document


@pytest.fixture
def noisy_excel(monkeypatch):
    """An Excel backend that leaves a note on load and on save."""
    def load(path):
        wb = Workbook()
        wb.io_warnings = ["2 pictures were not loaded"]
        return wb

    def save(wb, path):
        wb.io_warnings.append("1 comment was not saved")

    monkeypatch.setattr(docmod.excel_io, "load_xlsx", load)
    monkeypatch.setattr(docmod.excel_io, "save_xlsx", save)


def test_a_new_document_has_no_warnings():
    doc = Document()
    assert doc.warnings == []
    doc.warnings.append("mine")
    assert Document().warnings == []


def test_open_collects_what_the_loader_left(noisy_excel):
    assert Document.open("a.xlsx").warnings == ["2 pictures were not loaded"]


def test_a_workbook_loaded_elsewhere_brings_its_notes(noisy_excel):
    # The GUI loads in a worker, then wraps the workbook itself.
    wb = Document.open("a.xlsx").workbook
    assert Document(wb).warnings == ["2 pictures were not loaded"]


def test_save_replaces_the_list(noisy_excel):
    doc = Document.open("a.xlsx")
    for _ in range(2):  # a second save must not repeat the first one's note
        doc.save("b.xlsx")
        assert doc.warnings == ["1 comment was not saved"]


def test_a_quiet_save_clears_the_list(noisy_excel, tmp_path):
    doc = Document.open("a.xlsx")
    doc.save(tmp_path / "b.abax")
    assert doc.warnings == []


def test_a_failed_save_keeps_the_list(noisy_excel, tmp_path):
    doc = Document.open("a.xlsx")
    with pytest.raises(ValueError):
        doc.save(tmp_path / "b.nope")
    assert doc.warnings == ["2 pictures were not loaded"]


def test_notes_are_not_written_to_the_file(noisy_excel, tmp_path):
    doc = Document.open("a.xlsx")
    out = tmp_path / "b.abax"
    doc.save(out)
    assert "pictures" not in out.read_text(encoding="utf-8")
    assert Document.open(out).warnings == []
