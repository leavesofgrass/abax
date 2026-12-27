"""Keyboard modes for the grid, as a pure state machine. No Qt, no keys.

Three modes. **Insert** is the ordinary spreadsheet: typing starts an edit.
**Normal** takes single letters as vim commands. **Visual** is Normal while
extending a selection. Normal and Visual exist only while the ``vim_mode``
setting is on.

Editing a cell is not a fourth mode but a flag on top of one, which is what
lets Escape (or Enter) put the user back in the mode the edit started from.

The grid turns key presses into an :class:`Event`, calls :func:`transition`,
and announces the new state when its mode changed.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, replace


class Mode(enum.Enum):
    INSERT = "insert"
    NORMAL = "normal"
    VISUAL = "visual"


class Event(enum.Enum):
    ESCAPE = "escape"
    INSERT_KEY = "insert key"        # i
    VISUAL_KEY = "visual key"        # v
    EDIT_STARTED = "edit started"    # typing in Insert, F2, double-click
    EDIT_ENDED = "edit ended"        # committed, or the editor closed itself
    VIM_CHANGED = "vim changed"      # the vim_mode setting was switched


@dataclass(frozen=True)
class State:
    mode: Mode = Mode.INSERT
    editing: bool = False            # a cell editor is open on top of ``mode``

    @property
    def takes_commands(self) -> bool:
        """Letters are vim commands here, not text."""
        return self.mode is not Mode.INSERT and not self.editing

    @property
    def label(self) -> str:
        """One word for the status bar."""
        return "Edit" if self.editing else self.mode.value.capitalize()

    @property
    def announcement(self) -> str:
        """The words to speak on entering this state."""
        return f"{self.label} mode"


def start_state(vim_mode: bool, vim_start_mode: str = "insert") -> State:
    """The state at launch, from the two settings of those names."""
    normal = vim_mode and vim_start_mode == Mode.NORMAL.value
    return State(Mode.NORMAL if normal else Mode.INSERT)


def transition(state: State, event: Event, *, vim: bool) -> State:
    """The state after ``event``. An event that means nothing here changes nothing."""
    if not vim:
        state = replace(state, mode=Mode.INSERT)

    if event is Event.EDIT_STARTED:
        return replace(state, editing=True)
    if state.editing:
        ended = event in (Event.ESCAPE, Event.EDIT_ENDED)
        return replace(state, editing=False) if ended else state
    if not vim:
        return state

    if event is Event.ESCAPE:
        return State(Mode.NORMAL)
    if event is Event.INSERT_KEY and state.mode is Mode.NORMAL:
        return State(Mode.INSERT)
    if event is Event.VISUAL_KEY and state.takes_commands:
        # v toggles, as in vim.
        return State(Mode.NORMAL if state.mode is Mode.VISUAL else Mode.VISUAL)
    return state
