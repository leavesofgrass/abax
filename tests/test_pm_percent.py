"""Percent done is a percentage, 0 to 100, everywhere a task is drawn or read."""

from __future__ import annotations

from datetime import date

from abax.core.pm import pmsvg
from abax.core.pm.taskmodel import Task, done_fraction


def _task(percent: float) -> Task:
    return Task(row=0, title="Build", id="T1", start=date(2025, 1, 1),
                due=date(2025, 1, 10), percent_done=percent)


def test_done_fraction_is_the_percentage_over_a_hundred():
    assert done_fraction(_task(50.0)) == 0.5
    assert done_fraction(_task(0.0)) == 0.0
    assert done_fraction(_task(100.0)) == 1.0
    assert done_fraction(_task(250.0)) == 1.0      # never past the bar's end
    assert done_fraction(_task(-5.0)) == 0.0


def test_the_gantt_words_say_the_percentage_the_task_holds():
    words = pmsvg.describe_gantt([_task(40.0)])
    assert "Build: 2025-01-01 to 2025-01-10, 40 percent done." in words.long


def test_a_task_one_percent_done_is_not_drawn_as_finished():
    half = pmsvg.gantt_svg([_task(50.0)])
    full = pmsvg.gantt_svg([_task(100.0)])
    tiny = pmsvg.gantt_svg([_task(1.0)])
    assert len({half, full, tiny}) == 3
