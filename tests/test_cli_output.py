"""``use_color``: NO_COLOR, then FORCE_COLOR, then whether it is a terminal."""

from __future__ import annotations

import io

import pytest

from abax._cli_output import use_color


class _Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)


def test_follows_the_terminal_by_default():
    assert use_color(_Tty()) is True
    assert use_color(io.StringIO()) is False


def test_no_color_wins_over_everything(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert use_color(_Tty()) is False
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert use_color(_Tty()) is False


def test_force_color_reaches_a_pipe(monkeypatch):
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert use_color(io.StringIO()) is True


def test_empty_variables_count_as_unset(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "")
    monkeypatch.setenv("FORCE_COLOR", "")
    assert use_color(_Tty()) is True
    assert use_color(io.StringIO()) is False


def test_streams_that_cannot_answer_get_no_color():
    closed = io.StringIO()
    closed.close()

    assert use_color(None) is False
    assert use_color(object()) is False
    assert use_color(closed) is False
