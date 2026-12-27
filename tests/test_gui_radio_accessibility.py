"""Every dialog and panel exposes a name for every control, and every
custom-painted chart is reachable by keyboard and described in words.

This began as a check of the Radio menu and now covers the whole GUI. The
audit finds the dialogs itself; ``a11y_surfaces.py`` holds the exceptions, and
``a11y_pending.txt`` the files that are not finished. A pending file is still
built and audited, and its gaps are reported as expected failures.

The name checked is the one Qt's accessibility layer reports — what a screen
reader announces — so a form field named by its buddy label passes, while a
field with only placeholder text fails (placeholders are not reliably
announced). Widgets internal to a combo box or spin box are named through
their parent and are skipped.

Combo boxes need care: on Linux and macOS Qt reports a combo box's accessible
*name* as its current value (labels travel as relations there), so the Qt name
is never empty and proves nothing. On Windows the name is the explicit
accessible name or the buddy label, and is empty without one. So a combo box
passes only with an explicit name or a buddy label, which is what Windows
screen readers need, and this test catches a missing one on every platform.

What it cannot see: controls that appear only once there is data or a choice
is made, and whether a name is a *good* one.
"""

from __future__ import annotations

import ast
import importlib
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("abax.gui._qtcompat")

import abax.gui  # noqa: E402
from abax.gui._qtcompat import (  # noqa: E402
    QAccessible,
    QApplication,
    QComboBox,
    QDialog,
    QEvent,
    QLabel,
    QLineEdit,
    Qt,
    QWidget,
)
from abax.settings import Settings  # noqa: E402
from tests.a11y_surfaces import BUILDERS, NOT_BUILT, PART_OF, pending  # noqa: E402

pytestmark = pytest.mark.skipif(
    QAccessible is None, reason="this Qt binding has no accessibility classes")

GUI = Path(abax.gui.__file__).parent
PENDING = pending()

#: Finished before the audit covered everything, and never pending again.
RADIO_DIALOGS = {
    "RFDialog", "SmithDialog", "CircuitDialog", "ExposureDialog",
    "AntennaDialog", "AntennaModelerDialog", "RfReferenceDialog",
    "HamLogDialog", "SatelliteDialog",
}


def _widget_classes() -> dict[str, list[tuple[str, bool]]]:
    """``{file: [(class, is a dialog or dock)]}`` for every widget in abax/gui."""
    found: dict[str, list[tuple[str, bool]]] = {}
    for path in sorted(GUI.rglob("*.py")):
        name = path.relative_to(GUI).as_posix()
        module = importlib.import_module("abax.gui." + name[:-3].replace("/", "."))
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            cls = getattr(module, node.name) if isinstance(node, ast.ClassDef) else None
            if cls is not None and issubclass(cls, QWidget):
                top = cls.__name__ in BUILDERS or any(
                    base.__name__ in ("QDialog", "QDockWidget") for base in cls.__mro__)
                found.setdefault(name, []).append((cls.__name__, top))
    return found


CLASSES = _widget_classes()
SURFACES = [(file, cls) for file, classes in CLASSES.items() if file not in NOT_BUILT
            for cls, top in classes if top]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def win(app):
    from abax.gui.main_window import MainWindow

    _win = MainWindow(Settings())
    yield _win
    _win.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


# --- the rules -------------------------------------------------------------


def _internal(w, surface) -> bool:
    p = w.parent()
    while p is not None and p is not surface:
        if p.inherits("QComboBox") or p.inherits("QAbstractSpinBox"):
            return True
        p = p.parent()
    return False


def _paints_itself(w) -> bool:
    return any("paintEvent" in vars(cls) for cls in type(w).__mro__
               if cls.__module__.startswith("abax"))


def audit(surface) -> list[str]:
    """What a screen reader user would miss in ``surface``, in words."""
    buddies = [lbl.buddy() for lbl in surface.findChildren(QLabel)
               if lbl.buddy() is not None]

    def named(w) -> bool:
        if w.accessibleName().strip() or any(b is w for b in buddies):
            return True
        if w.inherits("QComboBox"):
            return False              # the Qt name is the current value on Unix
        iface = QAccessible.queryAccessibleInterface(w)
        return bool(iface and (iface.text(QAccessible.Text.Name) or "").strip())

    problems = []
    for w in [surface, *surface.findChildren(QWidget)]:
        what = type(w).__name__ + (f" {w.objectName()}" if w.objectName() else "")
        focusable = w.focusPolicy() != Qt.FocusPolicy.NoFocus
        if _paints_itself(w):
            if not focusable:
                problems.append(f"{what}: chart not reachable by keyboard")
            if not w.accessibleName():
                problems.append(f"{what}: chart has no name")
            if not w.accessibleDescription():
                problems.append(f"{what}: chart not described")
        elif (w is not surface and focusable and w.isEnabled()
              and not _internal(w, surface) and not named(w)):
            problems.append(f"{what}: no name")
    return problems


# --- the audit -------------------------------------------------------------


@pytest.mark.parametrize("file, name", SURFACES, ids=[cls for _, cls in SURFACES])
def test_surface_is_accessible(win, file, name):
    cls = getattr(importlib.import_module(
        "abax.gui." + file[:-3].replace("/", ".")), name)
    surface = BUILDERS.get(name, lambda c, w: c(w))(cls, win)
    problems = audit(surface)
    if problems and file in PENDING:
        pytest.xfail(f"{file} is pending: {len(problems)} to fix: {problems}")
    assert not problems, f"{file}, {name}: {problems}"


def test_every_widget_file_is_accounted_for():
    built = {file for file, _ in SURFACES}
    missing = set(CLASSES) - built - set(PART_OF) - set(NOT_BUILT)
    assert not missing, f"add these to tests/a11y_surfaces.py: {sorted(missing)}"


def test_the_lists_name_real_things():
    classes = {cls for found in CLASSES.values() for cls, _ in found}
    assert set(BUILDERS) <= classes
    assert set(PART_OF.values()) <= {cls for _, cls in SURFACES}
    assert set(PART_OF) | set(NOT_BUILT) | PENDING <= set(CLASSES)
    assert all(NOT_BUILT.values())             # every exception says why


def test_the_radio_dialogs_stay_finished():
    where = {cls: file for file, cls in SURFACES}
    assert RADIO_DIALOGS <= set(where)
    assert not {where[cls] for cls in RADIO_DIALOGS} & PENDING


# --- the audit can fail ----------------------------------------------------


class _Painted(QWidget):
    __module__ = "abax.gui.example"

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt override)
        pass


def test_the_audit_catches_each_kind_of_gap(win):
    dialog = QDialog(win)
    field = QLineEdit(dialog)
    field.setPlaceholderText("Name")           # not a name
    combo = QComboBox(dialog)
    combo.addItem("Line")                      # the value is not a name either
    chart = _Painted(dialog)
    assert audit(dialog) == [
        "QLineEdit: no name", "QComboBox: no name",
        "_Painted: chart not reachable by keyboard",
        "_Painted: chart has no name", "_Painted: chart not described"]

    label = QLabel("&Name:", dialog)
    label.setBuddy(field)
    combo.setAccessibleName("Chart kind")
    chart.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    chart.setAccessibleName("Trend chart")
    chart.setAccessibleDescription("Rising, 3 to 9")
    assert audit(dialog) == []
