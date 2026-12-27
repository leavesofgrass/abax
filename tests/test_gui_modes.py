"""The keyboard modes as a table: every state, every event, vim on and off."""

from __future__ import annotations

import ast
from itertools import product
from pathlib import Path

import pytest

from abax.gui import modes
from abax.gui.modes import Event, Mode, State, start_state, transition

I, N, V = (State(m) for m in (Mode.INSERT, Mode.NORMAL, Mode.VISUAL))
IE, NE, VE = (State(m, editing=True) for m in (Mode.INSERT, Mode.NORMAL, Mode.VISUAL))

#: With vim keys on. Rows are the state before, columns the event.
EVENTS = (Event.ESCAPE, Event.INSERT_KEY, Event.VISUAL_KEY,
          Event.EDIT_STARTED, Event.EDIT_ENDED, Event.VIM_CHANGED)
VIM_ON = {
    #     Escape  i   v   edit starts  edit ends  setting
    I:   (N,      I,  I,  IE,          I,         I),
    N:   (N,      I,  V,  NE,          N,         N),
    V:   (N,      V,  N,  VE,          V,         V),
    IE:  (I,      IE, IE, IE,          I,         IE),
    NE:  (N,      NE, NE, NE,          N,         NE),
    VE:  (V,      VE, VE, VE,          V,         VE),
}
#: With vim keys off only editing changes, and the mode is always Insert.
VIM_OFF = {
    before: (I, IE if before.editing else I, IE if before.editing else I,
             IE, I, IE if before.editing else I)
    for before in VIM_ON
}


@pytest.mark.parametrize("vim, table", [(True, VIM_ON), (False, VIM_OFF)],
                         ids=["vim-on", "vim-off"])
def test_every_transition(vim, table):
    assert set(EVENTS) == set(Event)           # no event left out of the table
    assert set(table) == {State(m, e) for m, e in product(Mode, (False, True))}
    for before, row in table.items():
        for event, after in zip(EVENTS, row, strict=True):
            assert transition(before, event, vim=vim) == after, (before, event)


def test_escape_from_an_edit_returns_to_where_it_started():
    for start in (I, N, V):
        editing = transition(start, Event.EDIT_STARTED, vim=True)
        assert transition(editing, Event.ESCAPE, vim=True) == start


@pytest.mark.parametrize("vim, setting, expected", [
    (True, "insert", I), (True, "normal", N),
    (False, "insert", I), (False, "normal", I),   # Normal needs vim keys
    (True, "from-a-newer-abax", I),
])
def test_start_state(vim, setting, expected):
    assert start_state(vim, setting) == expected


def test_who_gets_the_letters():
    # In Insert a letter starts an edit; in Normal and Visual it is a command;
    # while editing it belongs to the editor.
    assert [s.takes_commands for s in (I, N, V)] == [False, True, True]
    assert not any(s.takes_commands for s in (IE, NE, VE))


@pytest.mark.parametrize("state, label, spoken", [
    (I, "Insert", "Insert mode"), (N, "Normal", "Normal mode"),
    (V, "Visual", "Visual mode"), (IE, "Edit", "Edit mode"),
    (NE, "Edit", "Edit mode"), (VE, "Edit", "Edit mode"),
])
def test_words_put_the_mode_first(state, label, spoken):
    assert state.label == label
    assert state.announcement == spoken


def test_states_are_values():
    with pytest.raises(AttributeError):
        I.editing = True
    assert State(Mode.INSERT) == I and hash(State(Mode.INSERT)) == hash(I)


def test_the_machine_knows_nothing_about_qt():
    tree = ast.parse(Path(modes.__file__).read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
                 for a in n.names}
    assert imported <= {"__future__", "dataclasses", "enum"}
