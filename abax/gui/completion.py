"""Token-aware function autocomplete for the formula bar.

Wraps a ``QCompleter`` but drives it from :mod:`abax.core.completion` so the
popup completes the *current function token* (not the whole field) and includes
user-defined functions. The completion logic itself is the tested core; this is
the thin Qt adapter.

**Spoken.** Focus stays in the field while the list is open, so a screen reader
does not follow the highlight by itself; the highlighted candidate is announced
instead. :class:`HintSpeaker` does the same for the argument hint, which is
otherwise only a tooltip.

**Tab accepts.** While the popup is open, Tab (and Enter, via QCompleter's own
handling) inserts the highlighted candidate — an event filter on both the line
edit and the popup catches Tab before it moves focus.
"""

from __future__ import annotations

from ._qtcompat import QCompleter, QEvent, QObject, QStringListModel, Qt
from .announce import RESULT, announcer_for


def _say(window, text: str) -> None:
    """Speak ``text``; it is on screen already, so the status bar is left alone.

    A hint or a suggestion is passing help, not the last message.
    """
    announcer_for(window).say(text, RESULT, show=lambda _text: None,
                              remember=False)


def _parameter_words(param: str) -> str:
    """``"[z0=50]"`` as ``"z0, default 50"``: a signature's symbols, in words."""
    name, _, default = param.strip("[] ").partition("=")
    name = " ".join(name.replace("_", " ").replace("|", " or ").split())
    if not name.strip(".…"):
        return "more values"
    if default:
        return name + ", default " + default.strip('" ')
    return f"{name}, optional" if "[" in param or "]" in param else name


def spoken_hint(hint: dict) -> str:
    """The argument being typed, first, then its place in the call."""
    place = f"argument {hint['arg_index'] + 1} of {hint['name']}"
    params = hint["params"]
    if not params:
        return place
    param = params[min(hint["arg_index"], len(params) - 1)]
    return f"{_parameter_words(param)}, {place}"


class HintSpeaker:
    """Speaks a field's argument hint once each time the argument changes."""

    def __init__(self, line_edit, window) -> None:
        self._le = line_edit
        self._win = window
        self._told: tuple[str, int] | None = None

    def update(self) -> None:
        """Call whenever the text or the cursor moved."""
        from ..core.completion import signature_hint

        text = self._le.text()
        hint = (signature_hint(text, self._le.cursorPosition())
                if text.startswith("=") else None)
        at = (hint["name"], hint["arg_index"]) if hint else None
        # The formula bar's text also changes as the cursor walks the grid.
        if at == self._told or not self._le.hasFocus():
            return
        self._told = at
        if hint:
            _say(self._win, spoken_hint(hint))


class FormulaCompleter(QObject):
    """Token-aware formula autocomplete for a ``QLineEdit``.

    ``context`` is an optional zero-arg callable returning ``(names, sheets)`` —
    the workbook's defined names and sheet names — so completion offers those
    alongside function names. ``window`` is the main window, whose announcer
    speaks the highlighted candidate; without it nothing is spoken.
    """

    def __init__(self, line_edit, context=None, window=None) -> None:
        super().__init__(line_edit)
        self._le = line_edit
        self._context = context
        self._win = window
        self._completer = QCompleter([], line_edit)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._completer.setWidget(line_edit)
        self._completer.activated.connect(self._insert)
        line_edit.textEdited.connect(self._on_edited)
        # Tab must accept the highlighted candidate instead of moving focus —
        # filter it on both the field and the popup (whichever holds the event).
        # The popup itself is created LAZILY on the first completion: calling
        # QCompleter.popup() constructs a parentless top-level QListView, and
        # creating one per window at construction is exactly the stray window
        # that armed the test fixture's teardown double-free (see conftest.py's
        # _dispose_leaked_qt_windows). Until a completion pops, there is no
        # popup — and nothing to filter.
        line_edit.installEventFilter(self)
        self._popup_wired = False

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt override)
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab)
                and self._popup_wired
                and self._completer.popup().isVisible()):
            popup = self._completer.popup()
            index = popup.currentIndex()
            name = (index.data() if index.isValid()
                    else self._completer.currentCompletion())
            popup.hide()
            if name:
                self._insert(name)
            return True                      # consume: no focus change
        return super().eventFilter(obj, event)

    def _on_edited(self, text: str) -> None:
        from ..core.completion import complete, current_token

        cursor = self._le.cursorPosition()
        names, sheets = self._context() if self._context else ((), ())
        candidates = complete(text, cursor, names=names, sheets=sheets)
        if not candidates:
            if self._popup_wired:            # never create the popup just to hide it
                self._completer.popup().hide()
            return
        token, _ = current_token(text, cursor)
        self._completer.setModel(QStringListModel(candidates, self._completer))
        self._completer.setCompletionPrefix(token)
        if not self._popup_wired:
            # First completion for this field: the popup now has to exist —
            # create it once and give it the Tab-accept filter.
            popup = self._completer.popup()
            popup.setAccessibleName("Suggestions")
            popup.installEventFilter(self)
            popup.selectionModel().currentChanged.connect(self._announce_active)
            self._popup_wired = True
        self._completer.complete()

    def _announce_active(self, current, _previous=None) -> None:
        if self._win is not None and current.isValid():
            _say(self._win, f"{current.data()}, {current.row() + 1} of "
                            f"{current.model().rowCount()}")

    def _insert(self, name: str) -> None:
        from ..core.completion import apply_completion

        text = self._le.text()
        cursor = self._le.cursorPosition()
        new_text, new_cursor = apply_completion(text, cursor, name)
        self._le.setText(new_text)
        self._le.setCursorPosition(new_cursor)
