"""The ONLY place binding-specific (PySide6 / PyQt6) code lives.

Prefers **PySide6** (LGPL) and falls back to PyQt6, re-exporting a normalized
surface so the rest of the GUI never branches on the binding. ``pyqtSignal`` is
aliased to PySide's ``Signal`` under PySide6. Set ``ABAX_QT_BINDING=PyQt6`` to
force PyQt6 (e.g. for testing); the default order is PySide6 then PyQt6.

Every Qt name any GUI module needs is imported here and re-exported — no other
module may ``import PySide6``/``PyQt6`` directly, so the app runs unchanged on
either binding.
"""

from __future__ import annotations

import os

BINDING: str

_FORCE = os.environ.get("ABAX_QT_BINDING", "")

try:
    if _FORCE == "PyQt6":
        raise ImportError("ABAX_QT_BINDING=PyQt6")
    from PySide6.QtCore import (
        QAbstractTableModel,
        QByteArray,
        QEvent,
        QItemSelection,
        QItemSelectionModel,
        QMimeData,
        QModelIndex,
        QObject,
        QPoint,
        QPointF,
        QRect,
        QRectF,
        QSize,
        QStringListModel,
        Qt,
        QThread,
        QTimer,
    )
    from PySide6.QtCore import Signal as pyqtSignal  # type: ignore
    from PySide6.QtGui import (
        QAction,
        QActionGroup,
        QBrush,
        QColor,
        QDrag,
        QFocusEvent,
        QFont,
        QFontDatabase,
        QFontMetricsF,
        QGuiApplication,
        QIcon,
        QImage,
        QKeyEvent,
        QKeySequence,
        QLinearGradient,
        QMouseEvent,
        QPageSize,
        QPainter,
        QPainterPath,
        QPdfWriter,
        QPen,
        QPixmap,
        QShortcut,
        QTextDocument,
    )
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from PySide6.QtWidgets import (
        QAbstractItemDelegate,
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QCompleter,
        QDialog,
        QDialogButtonBox,
        QDockWidget,
        QDoubleSpinBox,
        QFileDialog,
        QFormLayout,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QProgressBar,
        QProgressDialog,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QSplitter,
        QStatusBar,
        QStyledItemDelegate,
        QTabBar,
        QTableView,
        QTableWidget,
        QTableWidgetItem,
        QTableWidgetSelectionRange,
        QTabWidget,
        QToolButton,
        QToolTip,
        QVBoxLayout,
        QWidget,
    )

    BINDING = "PySide6"
except ImportError:  # pragma: no cover - depends on which binding is installed
    from PyQt6.QtCore import (
        QAbstractTableModel,
        QByteArray,
        QEvent,
        QItemSelection,
        QItemSelectionModel,
        QMimeData,
        QModelIndex,
        QObject,
        QPoint,
        QPointF,
        QRect,
        QRectF,
        QSize,
        QStringListModel,
        Qt,
        QThread,
        QTimer,
        pyqtSignal,  # type: ignore
    )
    from PyQt6.QtGui import (
        QAction,
        QActionGroup,
        QBrush,
        QColor,
        QDrag,
        QFocusEvent,
        QFont,
        QFontDatabase,
        QFontMetricsF,
        QGuiApplication,
        QIcon,
        QImage,
        QKeyEvent,
        QKeySequence,
        QLinearGradient,
        QMouseEvent,
        QPageSize,
        QPainter,
        QPainterPath,
        QPdfWriter,
        QPen,
        QPixmap,
        QShortcut,
        QTextDocument,
    )
    from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
    from PyQt6.QtWidgets import (
        QAbstractItemDelegate,
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QCompleter,
        QDialog,
        QDialogButtonBox,
        QDockWidget,
        QDoubleSpinBox,
        QFileDialog,
        QFormLayout,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QProgressBar,
        QProgressDialog,
        QPushButton,
        QRadioButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QSplitter,
        QStatusBar,
        QStyledItemDelegate,
        QTabBar,
        QTableView,
        QTableWidget,
        QTableWidgetItem,
        QTableWidgetSelectionRange,
        QTabWidget,
        QToolButton,
        QToolTip,
        QVBoxLayout,
        QWidget,
    )

    BINDING = "PyQt6"

# QtSvgWidgets is optional (shipped in PySide6-Essentials / PyQt6, but a thin or
# unusual build may lack it). A live SVG preview degrades to export-only when
# ``QSvgWidget`` is None, so callers must treat it as possibly-absent.
try:
    if BINDING == "PySide6":
        from PySide6.QtSvgWidgets import QSvgWidget
    else:
        from PyQt6.QtSvgWidgets import QSvgWidget
except Exception:  # noqa: BLE001 — optional widget; absence is handled by callers
    QSvgWidget = None  # type: ignore

# QSvgRenderer (QtSvg) paints SVG onto an arbitrary QPainter — the in-cell
# SPARKLINE renderer. Same optionality contract as QSvgWidget: None when the
# module is absent, and callers (the grid delegate) fall back to the unicode
# text form of the sparkline.
try:
    if BINDING == "PySide6":
        from PySide6.QtSvg import QSvgRenderer
    else:
        from PyQt6.QtSvg import QSvgRenderer
except Exception:  # noqa: BLE001 — optional; absence is handled by callers
    QSvgRenderer = None  # type: ignore

# QDesktopServices/QUrl (opening a folder/URL in the OS handler) are always
# present in a normal binding, but keep the import defensive so a stripped build
# can't break module load — callers fall back to os.startfile.
try:
    if BINDING == "PySide6":
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
    else:
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
except Exception:  # noqa: BLE001
    QUrl = None  # type: ignore
    QDesktopServices = None  # type: ignore

# QAccessible / QAccessibleEvent let a custom-painted widget (a chart canvas)
# tell assistive technology that its description changed. Defensive for the same
# reason as above; callers treat ``None`` as "no notification available".
try:
    if BINDING == "PySide6":
        from PySide6.QtGui import QAccessible, QAccessibleEvent
    else:
        from PyQt6.QtGui import QAccessible, QAccessibleEvent
except Exception:  # noqa: BLE001
    QAccessible = None  # type: ignore
    QAccessibleEvent = None  # type: ignore

# QAccessibleAnnouncementEvent (Qt 6.8 and later) asks a screen reader to speak
# a message that is not the focused control. PyQt6 binds no accessibility
# classes, so there it is None and post_announcement() quietly returns False.
try:
    if BINDING == "PySide6":
        from PySide6.QtGui import QAccessibleAnnouncementEvent
    else:
        from PyQt6.QtGui import QAccessibleAnnouncementEvent
except Exception:  # noqa: BLE001
    QAccessibleAnnouncementEvent = None  # type: ignore

#: Whether this binding can ask a screen reader to speak a message.
ANNOUNCE_SUPPORTED: bool = (
    QAccessibleAnnouncementEvent is not None
    and hasattr(QAccessible, "AnnouncementPoliteness"))


def post_announcement(obj, text: str, assertive: bool = False) -> bool:
    """Ask assistive technology to speak ``text`` on behalf of ``obj``.

    ``assertive`` interrupts current speech; otherwise the message waits its
    turn. Returns True when the request was handed to Qt, which does not prove
    a screen reader was listening. Returns False, and never raises, when the
    binding cannot do it, ``obj`` is None or already deleted, or there are no
    words to speak.

    GUI code goes through ``abax.gui.announce``, which decides what is worth
    speaking; this function is only the binding-specific last step.
    """
    if QAccessible is None or QAccessibleAnnouncementEvent is None:
        return False
    if obj is None or not text.strip():
        return False
    try:
        level = QAccessible.AnnouncementPoliteness
        event = QAccessibleAnnouncementEvent(obj, text)
        event.setPoliteness(level.Assertive if assertive else level.Polite)
        QAccessible.updateAccessibility(event)
    except Exception:  # noqa: BLE001 — speech must never break the action it reports
        return False
    return True


__all__ = [
    "BINDING",
    "ANNOUNCE_SUPPORTED",
    "post_announcement",
    "QAccessible",
    "QAccessibleAnnouncementEvent",
    "QAccessibleEvent",
    "QSvgWidget",
    "QSvgRenderer",
    "QByteArray",
    "QDesktopServices",
    "QUrl",
    "QAbstractTableModel",
    "QEvent",
    "QItemSelection",
    "QItemSelectionModel",
    "QMimeData",
    "QModelIndex",
    "QObject",
    "QPoint",
    "QPointF",
    "QRect",
    "QRectF",
    "QSize",
    "Qt",
    "QStringListModel",
    "QThread",
    "QTimer",
    "pyqtSignal",
    "QAction",
    "QActionGroup",
    "QBrush",
    "QColor",
    "QDrag",
    "QFocusEvent",
    "QFont",
    "QFontDatabase",
    "QFontMetricsF",
    "QGuiApplication",
    "QIcon",
    "QImage",
    "QKeyEvent",
    "QKeySequence",
    "QLinearGradient",
    "QMouseEvent",
    "QPageSize",
    "QPainter",
    "QPainterPath",
    "QPdfWriter",
    "QPen",
    "QPixmap",
    "QPrintDialog",
    "QPrinter",
    "QShortcut",
    "QTextDocument",
    "QAbstractItemDelegate",
    "QAbstractItemView",
    "QSplitter",
    "QApplication",
    "QCheckBox",
    "QColorDialog",
    "QComboBox",
    "QCompleter",
    "QDialog",
    "QDialogButtonBox",
    "QDockWidget",
    "QDoubleSpinBox",
    "QFileDialog",
    "QFormLayout",
    "QFrame",
    "QGridLayout",
    "QGroupBox",
    "QHBoxLayout",
    "QHeaderView",
    "QInputDialog",
    "QLabel",
    "QLineEdit",
    "QListWidget",
    "QMainWindow",
    "QMenu",
    "QMessageBox",
    "QPlainTextEdit",
    "QProgressBar",
    "QProgressDialog",
    "QPushButton",
    "QRadioButton",
    "QScrollArea",
    "QSizePolicy",
    "QSpinBox",
    "QSplitter",
    "QStatusBar",
    "QStyledItemDelegate",
    "QTabBar",
    "QTableView",
    "QTableWidget",
    "QTableWidgetItem",
    "QTableWidgetSelectionRange",
    "QTabWidget",
    "QToolButton",
    "QToolTip",
    "QVBoxLayout",
    "QWidget",
]
