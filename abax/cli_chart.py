"""``abax chart FILE``: the charts of a workbook as words, a table, CSV or JSON.

Every form comes from one :func:`~abax.core.chartobj.describe_chart` result per
chart, so they cannot disagree. Exit codes: 0 done, 1 the file has no charts,
2 an error.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Optional

__all__ = ["run"]


@dataclass
class _Entry:
    """One chart of the file: described, or the reason it cannot be."""

    number: int
    sheet: str
    chart: object
    words: object = None
    error: Optional[str] = None

    @property
    def name(self) -> str:
        return " ".join(self.chart.title.split()) or self.chart.id or f"{self.chart.kind} chart"

    def to_dict(self) -> dict:
        d = {"number": self.number, "id": self.chart.id, "title": self.chart.title,
             "sheet": self.sheet, "kind": self.chart.kind, "source": self.chart.source,
             "summary": None, "description": None, "table": None, "error": self.error}
        if self.words is not None:
            table = self.words.table
            d.update(summary=self.words.summary, description=self.words.long,
                     table={"headers": list(table.headers),
                            "rows": [list(row) for row in table.rows]})
        return d


class _BadArguments(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _BadArguments(message)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="abax chart", allow_abbrev=False,
                description="Describe the charts in a workbook in words.")
    p.add_argument("file", metavar="FILE", help="the workbook to read")
    p.add_argument("--chart", metavar="N",
                   help="pick one chart by number, id or title")
    form = p.add_mutually_exclusive_group()
    form.add_argument("--table", action="store_true", help="the chart's data as a table")
    form.add_argument("--csv", action="store_true", help="the chart's data as CSV")
    form.add_argument("--json", action="store_true", help="everything, as JSON")
    return p


def run(argv, *, json_output: bool = False) -> int:
    """Run ``abax chart`` with ``argv``; ``json_output`` is the top ``--json``."""
    from .app import _error, _open, _print_json

    try:
        args = _parser().parse_args(argv)
        if json_output and (args.table or args.csv):
            raise _BadArguments("--json cannot be used with --table or --csv")
    except _BadArguments as exc:
        _error(str(exc))
        return 2
    as_json = args.json or json_output

    doc = _open(args.file)
    if doc is None:
        return 2
    entries = _read(doc.workbook)
    if not entries:
        if as_json:
            _print_json({"charts": []})
        else:
            # A table or CSV may be going to a file; keep words out of it.
            print("No charts in this file.",
                  file=sys.stderr if args.table or args.csv else sys.stdout)
        return 1

    if args.chart is not None:
        found = _pick(entries, args.chart)
        if len(found) != 1:
            _error(f"{len(found)} charts are called {args.chart}, use a number" if found
                   else f"no chart {args.chart} here, {_charts(len(entries))}")
            return 2
        entries = found
    if as_json:
        _print_json({"charts": [e.to_dict() for e in entries]})
        return 2 if any(e.error for e in entries) else 0
    if len(entries) > 1:
        if args.table or args.csv:
            _error(f"{len(entries)} charts here, pick one with --chart")
            return 2
        return _print_list(entries)

    entry = entries[0]
    if entry.error:
        _error(f"cannot read chart {entry.number}: {entry.error}")
        return 2
    if args.csv:
        _print_csv(entry.words.table)
    elif args.table:
        _print_table(entry.words.table)
    else:
        print(entry.words.summary)
        print(entry.words.long)
    return 0


def _charts(n: int) -> str:
    return f"{n} {'chart' if n == 1 else 'charts'}"


def _read(workbook) -> list:
    from .core.chartobj import ChartError, describe_chart

    entries = []
    for sheet in workbook.sheets:
        for chart in sheet.charts:
            entry = _Entry(len(entries) + 1, sheet.name, chart)
            try:
                entry.words = describe_chart(workbook, sheet.name, chart)
            except ChartError as exc:
                entry.error = " ".join(str(exc).split())
            entries.append(entry)
    return entries


def _pick(entries: list, wanted: str) -> list:
    """The charts ``wanted`` names: by number, else by id, else by title."""
    key = " ".join(wanted.split()).casefold()
    for match in (lambda e: str(e.number) == key,
                  lambda e: e.chart.id.casefold() == key,
                  lambda e: " ".join(e.chart.title.split()).casefold() == key):
        found = [e for e in entries if match(e)]
        # Ids repeat from sheet to sheet, so a title may still settle it.
        if len(found) == 1:
            return found
    return [e for e in entries
            if key in (e.chart.id.casefold(), " ".join(e.chart.title.split()).casefold())]


def _print_list(entries: list) -> int:
    print(f"{_charts(len(entries))}. Pick one with --chart.")
    for e in entries:
        print(f"{e.number}: {e.name}, sheet {e.sheet}")
        print(e.words.summary if e.words else f"Cannot be read: {e.error}")
    return 2 if any(e.error for e in entries) else 0


def _cell_text(v) -> str:
    """A table value exactly, without a trailing ``.0``."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    return str(v)


def _print_table(table) -> None:
    rows = [[" ".join(_cell_text(v).split()) for v in table.headers]]
    rows += [[" ".join(_cell_text(v).split()) or "blank" for v in row] for row in table.rows]
    widths = [max(map(len, col)) for col in zip(*rows)]
    for row in rows:
        print(" | ".join(t.ljust(w) for t, w in zip(row, widths)).rstrip())


def _print_csv(table) -> None:
    import csv

    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(table.headers)
    out.writerows([_cell_text(v) for v in row] for row in table.rows)
