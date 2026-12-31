"""Floating embedded-chart overlays on the grid + the render-backend chooser.

Each :class:`~abax.core.chartobj.ChartObject` on the *active* sheet is shown as
a small widget floating over the cell grid, top-left pinned to the chart's
anchor cell and sized ``width x height``. The overlays are children of the
table's viewport, so they ride scrolling for free once repositioned on the
scrollbars' ``valueChanged``.

Re-rendering piggybacks on the GUI's single repaint choke point: every edit,
recalc, undo/redo, and sheet switch runs ``refresh_table``, which calls the
window's ``_refresh_chart_overlays`` (ToolsMixin) → :meth:`ChartOverlayManager.
refresh`. Renders are pure and uncached (see ``core/chartobj.py``), so a
refresh is simply "render again against current cell values".

Backend policy (the ``chart_backend`` setting): ``auto`` uses matplotlib when
it is installed and the stdlib SVG renderer otherwise; ``svg`` always uses the
stdlib renderer; ``matplotlib`` prefers matplotlib and falls back to SVG with a
one-time status-bar hint. A render failure (dead range, missing sheet, unknown
kind) never crashes the grid — the overlay paints a placeholder box carrying
the error message instead.

Overlays are directly manipulable: drag one to move it (the drop snaps its
anchor to the cell under the top-left corner), drag the bottom-right corner
handle to resize (clamped to ``MIN_WIDTH×MIN_HEIGHT``). Both commit into the
chart object through the document checkpoint — a single undo step each, and
the workbook is marked dirty so the change persists through save/load. Mouse
presses on an overlay never reach the grid, so grabbing a chart cannot move
the cell selection beneath it.

By keyboard and by ear: each overlay takes the focus ("Next chart" goes there),
is named after its title, or its kind and range, and has the chart's summary as
its description. Enter or F2 opens the chart data, Ctrl with an arrow key moves
the chart one cell, and Escape goes back to the grid.
"""

from __future__ import annotations

from ._qtcompat import (
    QByteArray,
    QColor,
    QImage,
    QMenu,
    QPainter,
    QPen,
    QPixmap,
    QRect,
    QRectF,
    Qt,
    QWidget,
)
from .announce import ERROR, RESULT
from .chart_access import make_described, set_description
from .dialogs._held_key import say_after_key, settle_timer
from ..core.chartobj import ChartError, describe_chart, render_chart
from ..core.reference import to_a1
from ..core.science.chartdesc import _kind as _kind_words

# Placeholder palette (theme-neutral: readable on any grid).
_PLACEHOLDER_BG = "#f4f4f5"
_PLACEHOLDER_BORDER = "#c2410c"
_PLACEHOLDER_TEXT = "#7f1d1d"
_FRAME_COLOR = "#7a8194"

# Direct manipulation (drag-to-move / corner resize), all in pixels.
HANDLE_SIZE = 12      # hit zone of the bottom-right resize handle
MIN_WIDTH = 80        # smallest committable chart size
MIN_HEIGHT = 60

_STEPS = {
    Qt.Key.Key_Up: (-1, 0), Qt.Key.Key_Down: (1, 0),
    Qt.Key.Key_Left: (0, -1), Qt.Key.Key_Right: (0, 1),
}


def chart_name(chart) -> str:
    """What to call a chart: its title, or "Line chart of A1 to B5"."""
    title = chart.title.strip()
    if title:
        return title
    kind = _kind_words(chart.kind)[1]
    kind = kind[:1].upper() + kind[1:]
    sheet, _, cells = chart.source.strip().rpartition("!")
    if not cells:
        return f"{kind}, no data range"
    where = f"{sheet.strip(chr(39))}, " if sheet else ""
    return f"{kind} of {where}{cells.replace(':', ' to ')}"


def resolve_backend(settings) -> str:
    """The renderer (``"svg"`` or ``"matplotlib"``) for the ``chart_backend`` setting.

    ``svg`` short-circuits without touching the optional engine module; the
    other two probe ``abax.engine.chartmpl.HAS_MATPLOTLIB`` at call time (so a
    test can monkeypatch it), degrading to ``svg`` when matplotlib is absent.
    """
    pref = (getattr(settings, "chart_backend", "auto") or "auto").strip().lower()
    if pref == "svg":
        return "svg"
    from ..engine import chartmpl

    return "matplotlib" if chartmpl.HAS_MATPLOTLIB else "svg"


def _svg_to_pixmap(svg: str, width: int, height: int) -> "QPixmap | None":
    """Rasterize SVG text via QtSvg; ``None`` when QtSvg is absent or the SVG is bad."""
    from ._qtcompat import QSvgRenderer

    if QSvgRenderer is None:
        return None
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return None
    pixmap = QPixmap(max(1, int(width)), max(1, int(height)))
    pixmap.fill(Qt.GlobalColor.white)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, pixmap.width(), pixmap.height()))
    painter.end()
    return pixmap


class ChartOverlay(QWidget):
    """One floating chart. Paints its pre-rendered pixmap, or a placeholder box.

    Directly manipulable: a left-press anywhere grabs the chart (drag moves it
    live), a left-press on the bottom-right corner handle resizes it. Mouse-up
    hands the final widget geometry to the manager, which commits it into the
    :class:`~abax.core.chartobj.ChartObject` (one undo checkpoint each). Every
    press is accepted here so a click on a chart never falls through to the
    grid and re-selects the cell underneath.
    """

    def __init__(self, manager: "ChartOverlayManager", chart) -> None:
        super().__init__(manager.viewport())
        self._manager = manager
        self.chart = chart
        self.pixmap: "QPixmap | None" = None
        self.rendered = None       # last SVG text / PNG bytes (tests + debugging)
        self.backend_used = ""     # "svg" | "matplotlib" (whichever actually drew)
        self.error: "str | None" = None
        self._drag_mode: "str | None" = None    # None | "move" | "resize"
        self._press_global = None               # QPoint at mouse-down
        self._press_geometry = None             # QRect at mouse-down
        self._hover = False
        self.setMouseTracking(True)             # cursor feedback without a button
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        make_described(self, chart_name(chart))
        self._moved_in_hold = False             # the held key has its undo step
        self._moved = False                     # the last key press moved it
        self._settled = settle_timer(self, self._say_place)

    def update_render(self, chart, pixmap, rendered, backend: str,
                      error: "str | None") -> None:
        """Adopt a fresh render (the live chart object may have been rebuilt by undo)."""
        # The same SVG holds the same words. Finding them again would nearly
        # double the time each edit costs a large chart.
        same = backend == "svg" and rendered is not None and rendered == self.rendered
        self.chart = chart
        self.pixmap = pixmap
        self.rendered = rendered
        self.backend_used = backend
        self.error = error
        self.setAccessibleName(chart_name(chart))
        if not same:
            try:
                set_description(self, self._manager.words(chart).summary)
            except Exception as exc:  # noqa: BLE001 - words must not break the paint
                set_description(self, f"Error: {exc}")
        self.resize(max(1, int(chart.width)), max(1, int(chart.height)))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        try:
            rect = self.rect()
            if self.pixmap is not None:
                painter.drawPixmap(rect, self.pixmap)
                painter.setPen(QPen(QColor(_FRAME_COLOR)))
                painter.drawRect(rect.adjusted(0, 0, -1, -1))
            else:
                # Placeholder: a chart must never crash (or blank) the grid paint.
                painter.fillRect(rect, QColor(_PLACEHOLDER_BG))
                painter.setPen(QPen(QColor(_PLACEHOLDER_BORDER)))
                painter.drawRect(rect.adjusted(0, 0, -1, -1))
                painter.setPen(QPen(QColor(_PLACEHOLDER_TEXT)))
                flags = (int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignTop)
                         | int(Qt.TextFlag.TextWordWrap))
                message = self.error or "The chart is not available"
                painter.drawText(rect.adjusted(6, 4, -6, -4), flags,
                                 f"[{self.chart.id}] {message}")
            if self._hover or self._drag_mode is not None:
                # The resize affordance: a small filled square in the corner.
                painter.fillRect(self.handle_rect().adjusted(3, 3, -1, -1),
                                 QColor(_FRAME_COLOR))
            if self.hasFocus():
                painter.setPen(QPen(self.palette().highlight().color(), 2.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(rect).adjusted(1, 1, -1, -1))
        finally:
            painter.end()

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.addAction("Chart data", lambda: self._manager.show_data(self))
        menu.addAction("Edit chart…", lambda: self._manager.edit(self.chart))
        menu.addAction("Delete chart", lambda: self._manager.delete(self.chart))
        menu.exec(self.mapToGlobal(pos))

    # -- keyboard -----------------------------------------------------------

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        """The chart's own keys. Every other key stops here.

        A key left alone would go on to the grid under the chart, and type in
        a cell or move the cursor there. Menu shortcuts are not affected: Qt
        tries those first.
        """
        event.accept()
        key = event.key()
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if mods == Qt.KeyboardModifier.ControlModifier and key in _STEPS:
            if not event.isAutoRepeat():
                self._moved_in_hold = False
            self._moved = self._manager.step(
                self, *_STEPS[key], new_undo_step=not self._moved_in_hold)
            self._moved_in_hold = self._moved_in_hold or self._moved
            say_after_key(self._settled, event, self._say_place)
        elif mods != Qt.KeyboardModifier.NoModifier or event.isAutoRepeat():
            return
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            self._manager.show_data(self)
        elif key == Qt.Key.Key_Escape:
            self._manager.focus_grid()

    def focusNextPrevChild(self, _next: bool) -> bool:  # noqa: N802 (Qt override)
        """Tab and Shift+Tab leave the chart for the grid, like Escape.

        Qt hands Tab to the parent before keyPressEvent sees it, and the grid
        under the chart would move its current cell while the chart kept the
        focus.
        """
        self._manager.focus_grid()
        return True

    def _say_place(self) -> None:
        self._manager.say_place(self, self._moved)

    # -- direct manipulation (drag-to-move / corner resize) -----------------

    def handle_rect(self) -> QRect:
        """The bottom-right resize handle's hit zone, in widget coords."""
        return QRect(self.width() - HANDLE_SIZE, self.height() - HANDLE_SIZE,
                     HANDLE_SIZE, HANDLE_SIZE)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt override)
        # Swallow every press: a click on a chart must never fall through to
        # the table viewport and change the grid selection underneath.
        event.accept()
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.raise_()   # of stacked charts, the grabbed one comes to the front
        on_handle = self.handle_rect().contains(event.position().toPoint())
        self._drag_mode = "resize" if on_handle else "move"
        self._press_global = event.globalPosition().toPoint()
        self._press_geometry = self.geometry()
        self.setCursor(Qt.CursorShape.SizeFDiagCursor if on_handle
                       else Qt.CursorShape.SizeAllCursor)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt override)
        # A double-click must not fall through either (it would start a cell
        # edit under the chart); treat it as another grab.
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt override)
        event.accept()
        if self._drag_mode is None:
            # No button down (mouse tracking): pure cursor feedback.
            on_handle = self.handle_rect().contains(event.position().toPoint())
            self.setCursor(Qt.CursorShape.SizeFDiagCursor if on_handle
                           else Qt.CursorShape.SizeAllCursor)
            return
        # Deltas are in *global* coords: the widget itself moves under the
        # cursor mid-drag, so local positions would feed back into themselves.
        delta = event.globalPosition().toPoint() - self._press_global
        if self._drag_mode == "move":
            self.move(self._press_geometry.topLeft() + delta)
        else:
            self.resize(max(MIN_WIDTH, self._press_geometry.width() + delta.x()),
                        max(MIN_HEIGHT, self._press_geometry.height() + delta.y()))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt override)
        event.accept()
        if event.button() != Qt.MouseButton.LeftButton or self._drag_mode is None:
            return
        mode, self._drag_mode = self._drag_mode, None
        if self.geometry() == self._press_geometry:
            return   # a plain click: nothing moved, nothing to commit
        if mode == "move":
            self._manager.commit_move(self)
        else:
            self._manager.commit_resize(self)

    def enterEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._hover = True
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self._hover = False
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)


class ChartOverlayManager:
    """Keeps one :class:`ChartOverlay` per chart of the active sheet, in sync."""

    def __init__(self, window) -> None:
        self._win = window
        self._overlays: dict[str, ChartOverlay] = {}
        self._shown = None          # the document and sheet the overlays belong to
        self._hinted_fallback = False
        table = window._table
        # Overlays are viewport children, so following a scroll is a pure move;
        # row/column resizes (header drags, autofit, zoom) shift anchors too.
        table.verticalScrollBar().valueChanged.connect(self._reposition)
        table.horizontalScrollBar().valueChanged.connect(self._reposition)
        table.horizontalHeader().sectionResized.connect(self._reposition)
        table.verticalHeader().sectionResized.connect(self._reposition)

    # -- host plumbing ------------------------------------------------------

    def viewport(self):
        return self._win._table.viewport()

    def widgets(self) -> "list[ChartOverlay]":
        return list(self._overlays.values())

    def edit(self, chart) -> None:
        self._win.edit_embedded_chart(chart)

    def delete(self, chart) -> None:
        self._win.delete_embedded_chart(chart)

    # -- words --------------------------------------------------------------

    def words(self, chart):
        """The chart's :class:`Description`; raises :class:`ChartError`."""
        workbook = self._win._doc.workbook
        return describe_chart(workbook, workbook.sheet.name, chart)

    def show_data(self, overlay: ChartOverlay) -> None:
        """Open the chart data dialog, or say why there is no data."""
        from .dialogs.chart_data_dialog import open_chart_data

        try:
            words = self.words(overlay.chart)
        except Exception as exc:  # noqa: BLE001 - said, like the placeholder box
            self._win._set_status(f"Error: {exc}", ERROR)
            return
        open_chart_data(self._win, chart_name(overlay.chart), words)

    def say_place(self, overlay: ChartOverlay, moved: bool) -> None:
        place = to_a1(*overlay.chart.anchor)
        self._win._set_status(f"Moved to {place}" if moved
                              else f"Edge of the sheet, at {place}", RESULT)

    # -- focus --------------------------------------------------------------

    def focus_grid(self) -> None:
        self._win._table.setFocus()

    def focus_next(self) -> bool:
        """Focus the chart after the focused one, going round; False if none."""
        overlays = self.widgets()
        if not overlays:
            return False
        focused = self._win.focusWidget()
        at = overlays.index(focused) + 1 if focused in overlays else 0
        at %= len(overlays)
        overlay = overlays[at]
        self.reveal(overlay)
        overlay.raise_()
        overlay.setFocus(Qt.FocusReason.OtherFocusReason)
        self._win._set_status(f"{overlay.accessibleName()}, "
                              f"chart {at + 1} of {len(overlays)}", RESULT)
        return True

    def reveal(self, overlay: ChartOverlay) -> None:
        """Scroll until the chart is in view, or its top left if it is too big."""
        table = self._win._table
        row, col = overlay.chart.anchor
        table.model().ensure_extent(row + 1, col + 1)
        # This also brings the scroll bars up to date with a grown grid.
        table.scrollTo(table.model().index(row, col))
        self._reposition()
        port, box = table.viewport().rect(), overlay.geometry()
        top = sum(table.rowHeight(r) for r in range(self._frozen("rows")))
        left = sum(table.columnWidth(c) for c in range(self._frozen("cols")))
        for bar, low, high, start, end in (
                (table.verticalScrollBar(), box.top(), box.bottom(), top, port.bottom()),
                (table.horizontalScrollBar(), box.left(), box.right(), left, port.right())):
            bar.setValue(bar.value() + min(max(0, high - end), low - start))
        self._reposition()

    def _frozen(self, side: str) -> int:
        frozen = getattr(self._win, "_frozen", None)
        return getattr(frozen, side) if frozen is not None and frozen.active else 0

    # -- moving by keyboard -------------------------------------------------

    def step(self, overlay: ChartOverlay, down: int, across: int,
             new_undo_step: bool = True) -> bool:
        """Move a chart one visible cell; False at the edge of the sheet.

        Nothing is drawn again, since the picture is the same: a held key
        would otherwise render every chart many times a second.
        """
        win, table = self._win, self._win._table
        chart = overlay.chart
        row, col = (max(0, int(v)) + d for v, d in zip(chart.anchor, (down, across)))
        while row >= 0 and col >= 0 and (table.isRowHidden(row)
                                         or table.isColumnHidden(col)):
            row, col = row + down, col + across
        if row < 0 or col < 0:
            return False
        if new_undo_step:
            win._doc.checkpoint("move chart")
        chart.anchor = (row, col)
        win._doc.mark_dirty()
        self.reveal(overlay)
        win._update_title()
        win._refresh_undo_history()
        return True

    # -- geometry commits (mouse-up of a drag) -------------------------------

    def commit_move(self, overlay: ChartOverlay) -> None:
        """Persist a finished drag-move: pixels → the model's cell anchor.

        The model stores a plain ``(row, col)`` anchor (no pixel offset), so
        the drop snaps to the cell under the overlay's top-left corner — the
        repaint pins it exactly onto that cell. No-op drops (same cell) just
        snap back without touching the undo stack.
        """
        table = self._win._table
        pos = overlay.pos()
        anchor = (_cell_index(table.rowAt, pos.y(), table.rowCount()),
                  _cell_index(table.columnAt, pos.x(), table.columnCount()))
        if anchor == tuple(overlay.chart.anchor):
            self._reposition()
            return
        chart = overlay.chart
        self._commit("move chart", lambda: setattr(chart, "anchor", anchor),
                     f"Moved to {to_a1(*anchor)}")

    def commit_resize(self, overlay: ChartOverlay) -> None:
        """Persist a finished handle-drag: the widget size becomes the model size."""
        chart = overlay.chart
        width, height = overlay.width(), overlay.height()
        if (width, height) == (chart.width, chart.height):
            return

        def apply() -> None:
            chart.width, chart.height = width, height

        self._commit("resize chart", apply,
                     f"Resized to {width} by {height} pixels")

    def _commit(self, label: str, mutate, status: str) -> None:
        """Checkpoint → mutate → repaint: one undo step, same as insert/edit/delete."""
        win = self._win
        win._doc.checkpoint(label)   # snapshot BEFORE the mutation
        mutate()
        win._doc.mark_dirty()
        win.refresh_table()          # re-render + reposition
        win._update_title()
        win._refresh_undo_history()
        win._set_status(status, RESULT)

    # -- sync + render -------------------------------------------------------

    def refresh(self) -> None:
        """Mirror the ACTIVE sheet's charts as overlays and re-render each one.

        Called from ``refresh_table`` (the single repaint choke point), so cell
        edits, recalc, undo/redo, and sheet switches all land here. Undo may have
        rebuilt the chart objects from the envelope, hence overlays re-adopt the
        current object for their id on every pass. Ids are only unique within
        a sheet, so another sheet's chart always gets an overlay of its own.
        """
        sheet = self._win._doc.workbook.sheet
        charts = {ch.id: ch for ch in getattr(sheet, "charts", [])}
        shown = (self._win._doc, sheet.name)
        for chart_id in list(self._overlays):
            if chart_id not in charts or shown != self._shown:
                overlay = self._overlays.pop(chart_id)
                if self._win.focusWidget() is overlay:
                    self.focus_grid()
                overlay.hide()
                overlay.deleteLater()
        self._shown = shown
        if not charts:
            return
        backend = resolve_backend(self._win._settings)
        self._maybe_hint_fallback(backend)
        for chart_id, chart in charts.items():
            overlay = self._overlays.get(chart_id)
            if overlay is None:
                overlay = self._overlays[chart_id] = ChartOverlay(self, chart)
            overlay.update_render(chart, *self._render(chart, backend))
            overlay.show()
        self._overlays = {chart_id: self._overlays[chart_id] for chart_id in charts}
        self._reposition()

    def _maybe_hint_fallback(self, backend: str) -> None:
        """One status-bar hint when 'matplotlib' is asked for but unavailable.

        Deferred one event-loop turn so it lands *after* the status message of
        whatever action triggered this refresh (insert/edit/recalc) instead of
        being overwritten by it.
        """
        pref = (getattr(self._win._settings, "chart_backend", "auto") or "auto").lower()
        if pref == "matplotlib" and backend == "svg" and not self._hinted_fallback:
            self._hinted_fallback = True
            set_status = getattr(self._win, "_set_status", None)
            if set_status is not None:
                from ._qtcompat import QTimer

                QTimer.singleShot(0, lambda: set_status(
                    "matplotlib is not installed. Charts use the built-in drawing. "
                    'To add it, run pip install "abax[charts]"', RESULT))

    def _render(self, chart, backend: str):
        """``(pixmap, payload, backend_used, error)`` for one chart; never raises."""
        workbook = self._win._doc.workbook
        host = workbook.sheet.name
        try:
            if backend == "matplotlib":
                from ..engine.chartmpl import render_chart_mpl

                try:
                    png = bytes(render_chart_mpl(workbook, host, chart, fmt="png"))
                except RuntimeError:
                    png = None  # probe said yes but the backend is unusable
                if png is not None:
                    pixmap = QPixmap.fromImage(QImage.fromData(QByteArray(png)))
                    if not pixmap.isNull():
                        return pixmap, png, "matplotlib", None
                # fall through: render the same data with the stdlib SVG path
            svg = render_chart(workbook, host, chart)
            pixmap = _svg_to_pixmap(svg, chart.width, chart.height)
            if pixmap is None:
                return None, svg, "svg", "The chart cannot be drawn: Qt SVG is missing"
            return pixmap, svg, "svg", None
        except ChartError as exc:
            return None, None, backend, str(exc)
        except Exception as exc:  # a chart must never crash the grid paint
            return None, None, backend, f"The chart cannot be drawn: {exc}"

    def _reposition(self, *_args) -> None:
        """Pin every overlay's top-left to its anchor cell (viewport coords)."""
        table = self._win._table
        for overlay in self._overlays.values():
            row, col = overlay.chart.anchor
            overlay.move(table.columnViewportPosition(max(0, int(col))),
                         table.rowViewportPosition(max(0, int(row))))


def _cell_index(at, coord: int, count: int) -> int:
    """The row/column under viewport pixel ``coord``, clamped into the grid.

    ``at`` is the table's ``rowAt``/``columnAt`` (which answer ``-1`` past the
    content's end). A drop above/left of the viewport clamps to the first
    visible row/column; a drop past the last row/column clamps to the last.
    """
    idx = at(max(0, int(coord)))
    return idx if idx >= 0 else max(0, count - 1)
