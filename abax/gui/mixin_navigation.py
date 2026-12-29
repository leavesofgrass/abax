"""NavigationMixin — the keyboard modes, and vim-style movement in the grid.

The window's mode is ``_mode``, a :class:`~abax.gui.modes.State`. Everything
that can change it goes through :meth:`NavigationMixin.mode_event`, which asks
the state machine and then shows and speaks the result.

In Normal, j/k/h/l move, g/G jump to the top or bottom, / goes to the formula
bar, i returns to Insert and v starts Visual, where the same movements extend
the selection. The arrow keys and the mouse work in every mode.
"""

from __future__ import annotations

from ._qtcompat import Qt
from .announce import MODE, RESULT, announcer_for
from .modes import Event, Mode, State, transition
from ..core.reference import to_a1

_STEPS = {"j": (1, 0), "k": (-1, 0), "h": (0, -1), "l": (0, 1)}


class NavigationMixin:
    _mode = State()

    def mode_event(self, event: Event) -> None:
        """Tell the state machine what happened, and report a change of mode.

        Opening or closing a cell editor updates the label but is not spoken:
        the screen reader already names the editor, or the cell, as focus moves.
        """
        before = self._mode
        vim = bool(getattr(self._settings, "vim_mode", True))
        after = self._mode = transition(before, event, vim=vim)
        if after.mode is not before.mode:
            if before.mode is Mode.VISUAL:
                self._table.collapse_selection()
            self.announce_mode()
        elif after != before:
            self._update_status_cluster()

    def announce_mode(self) -> None:
        """Speak the mode, and show it in its label, not over the status message.

        It is not remembered, so an error can still be read after Escape.
        """
        announcer_for(self).say(
            self._mode.announcement, MODE,
            show=lambda _text: self._update_status_cluster(), remember=False)

    def move_to(self, row: int, col: int) -> None:
        """Put the cursor on a cell; in Visual the selection stretches to it."""
        if self._mode.mode is not Mode.VISUAL:
            self._table.setCurrentCell(row, col)
            return
        before = self._table._selection_bounds()
        self._table.extend_selection_to(row, col)
        after = self._table._selection_bounds()
        if after is not None and after != before:
            self._announce_range(*after)

    def _announce_range(self, top: int, left: int, bottom: int, right: int) -> None:
        """Speak the selected range. The status bar keeps its sum and count."""
        first, last = to_a1(top, left), to_a1(bottom, right)
        cells = (bottom - top + 1) * (right - left + 1)
        text = f"{first}, 1 cell" if cells == 1 else f"{first} to {last}, {cells:,} cells"
        announcer_for(self).say(text, RESULT, show=lambda _text: None, remember=False)

    def move_selection(self, dr: int, dc: int) -> None:
        """Step the cursor; a merged region counts as one cell, in any mode."""
        self.move_to(*self._table.step_target(dr, dc))

    def goto_top(self) -> None:
        self.move_to(0, self._table.currentColumn())

    def goto_bottom(self) -> None:
        self.move_to(self._table.rowCount() - 1, self._table.currentColumn())

    def handle_vim_key(self, text: str) -> bool:
        """Run ``text`` as a command; True if it was one.

        Only Normal and Visual have commands. The host calls this from
        ``keyPressEvent``.
        """
        if not self._mode.takes_commands:
            return False
        if text in _STEPS:
            self.move_selection(*_STEPS[text])
        elif text == "g":
            self.goto_top()
        elif text == "G":
            self.goto_bottom()
        elif text == "i":
            self.mode_event(Event.INSERT_KEY)
        elif text == "v":
            self.mode_event(Event.VISUAL_KEY)
        elif text == "/":
            self._formula_bar.setFocus(Qt.FocusReason.ShortcutFocusReason)
        elif text == ":" and self._mode.mode is Mode.NORMAL:
            self.show_command_palette()
        else:
            return False
        return True
