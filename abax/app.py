"""CLI entry point.

Lazy imports only — never import Qt, Textual, or curses at module top level.
The ``--help``/``--version``/``--deps`` fast paths respond instantly without
touching the GUI/TUI stacks (and never create a venv).
"""

from __future__ import annotations

import argparse
import sys

from . import __version__


def _add_json_flag(sub: argparse.ArgumentParser) -> None:
    """Accept ``--json`` after the command too.

    A subparser's defaults overwrite the top parser's results, so an ordinary
    ``False`` default here would undo ``abax --json view``. SUPPRESS leaves the
    top value alone unless the flag is given.
    """
    sub.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                     help="print JSON instead of text")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="abax",
        description="abax: a keyboard-first statistics and data-science workstation.",
    )
    p.add_argument("--version", action="store_true", help="print version and exit")
    p.add_argument("--deps", action="store_true", help="print optional-dependency status and exit")
    p.add_argument(
        "--macros",
        action="append",
        default=[],
        metavar="PATH",
        help="macro file or directory to load (repeatable); adds UDFs and macros",
    )
    p.add_argument("--json", action="store_true",
                   help="print JSON instead of text, for commands that support it")
    sub = p.add_subparsers(dest="command")

    pg = sub.add_parser("gui", help="launch the Qt GUI")
    pg.add_argument("file", nargs="?", help="spreadsheet to open")

    pt = sub.add_parser("tui", help="launch the terminal UI (Textual, curses fallback)")
    pt.add_argument("file", nargs="?", help="spreadsheet to open")
    pt_backend = pt.add_mutually_exclusive_group()
    pt_backend.add_argument("--curses", action="store_true",
                            help="force the curses front-end (SSH-safe, 8-colour/mono)")
    pt_backend.add_argument("--textual", action="store_true",
                            help="force the Textual front-end")

    pv = sub.add_parser("view", help="print a spreadsheet as a table")
    pv.add_argument("file", help="spreadsheet to open (.csv/.xlsx/.json)")
    pv.add_argument("--sheet", help="sheet name (default: active)")
    _add_json_flag(pv)

    pc = sub.add_parser("convert", help="convert between formats by extension")
    pc.add_argument("src")
    pc.add_argument("dst")
    pc.add_argument("--values", action="store_true", help="write computed values, not formulas")

    pe = sub.add_parser("get", help="print one cell's computed value")
    pe.add_argument("file")
    pe.add_argument("ref", help="A1 reference, e.g. B7")

    sub.add_parser("deps", help="install the optional dependencies (full-fat)")

    pm = sub.add_parser("macro", help="list or run macros")
    msub = pm.add_subparsers(dest="macro_cmd")
    msub.add_parser("list", help="list discovered macros and user functions")
    mr = msub.add_parser("run", help="run a macro against a file")
    mr.add_argument("name")
    mr.add_argument("file")
    mr.add_argument("-o", "--output", help="save path (default: overwrite the input file)")
    mr.add_argument("--at", metavar="A1", help="anchor cell for relative macros (e.g. C5)")

    pdoc = sub.add_parser("doctor", help="print an environment / health diagnostic report")
    _add_json_flag(pdoc)

    pn = sub.add_parser("notebook", help="run a Jupyter notebook headlessly")
    nsub = pn.add_subparsers(dest="notebook_cmd")
    nr = nsub.add_parser("run", help="execute a notebook and write results back")
    nr.add_argument("path", help="the .ipynb file to execute")
    nr.add_argument("-o", "--output", metavar="OUT",
                    help="write the executed notebook here (default: overwrite in place)")

    pf = sub.add_parser("fetch", help="download a data URL and print it as a table")
    pf.add_argument("url", help="http(s) URL of a CSV, JSON, Excel or other data file or web page")
    pf.add_argument("--sheet", help="sheet to print (default: the first)")

    ps = sub.add_parser("sql", help="run a read-only SQL query against a SQLite database")
    ps.add_argument("db", help="path to a .db / .sqlite file")
    ps.add_argument("query", help="the SQL SELECT to run")

    pd = sub.add_parser("diff", help="show cell-level differences between two workbooks")
    pd.add_argument("old", help="the older / left .abax or .json workbook")
    pd.add_argument("new", help="the newer / right .abax or .json workbook")
    _add_json_flag(pd)

    pp = sub.add_parser("pipe", help="stream stdin into a workbook range and save")
    pp.add_argument("target", help="anchor cell / range, e.g. Sheet1!A1 or B2")
    pp.add_argument("file", help="workbook to write into (.abax/.json/.csv and more)")
    pp.add_argument("--tsv", action="store_true", help="force tab-separated columns")
    pp.add_argument("--csv", action="store_true", help="force comma-separated columns")

    prp = sub.add_parser("report", help="export a PM report (HTML or Markdown) for a workbook")
    prp.add_argument("file", help="workbook with project definitions (.abax/.json/.xlsx and more)")
    prp.add_argument("-o", "--output", default="report.html", metavar="FILE",
                     help="output path; use .md for Markdown (default: report.html)")

    pr = sub.add_parser("profile", help="report the slowest formula cells in a workbook")
    pr.add_argument("file", help="workbook to profile (.abax/.json/.xlsx and more)")
    pr.add_argument("--sheet", help="restrict to one sheet (default: every sheet)")
    pr.add_argument("--repeat", type=int, default=1, metavar="N",
                    help="average N timing passes for a steadier estimate (default: 1)")
    pr.add_argument("--limit", type=int, default=20, metavar="N",
                    help="show at most N rows (default: 20; 0 = all)")

    psc = sub.add_parser("schedule", help="run CPM scheduling on each project in a workbook")
    psc.add_argument("file", help="run CPM scheduling on each project in a workbook")
    psc.add_argument("--write", action="store_true",
                     help="fill EMPTY Start/Due cells with auto-scheduled dates "
                          "and save the workbook (existing dates are never touched)")

    pta = sub.add_parser("tasks", help="list and validate each project's tasks in a workbook")
    pta.add_argument("file", help="workbook with project definitions (.abax/.json/.xlsx and more)")
    pta.add_argument("--project", metavar="NAME",
                     help="restrict the listing to one project (default: every project)")

    # No arguments declared, not even --help: main() hands them all to
    # abax.cli_chart, which has its own parser.
    sub.add_parser("chart", add_help=False,
                   help="describe a workbook's charts in words")

    return p


_SUBCOMMANDS = frozenset(
    {"gui", "tui", "view", "convert", "get", "macro", "deps", "doctor", "notebook",
     "fetch", "sql", "diff", "pipe", "report", "profile", "schedule", "tasks",
     "chart"})


def _normalize_argv(argv: list[str]) -> list[str]:
    """A bare file path (no subcommand) opens it in the GUI, so `abax data.csv`
    behaves like `abax gui data.csv`. Flags and real subcommands pass through."""
    if argv and not argv[0].startswith("-") and argv[0] not in _SUBCOMMANDS:
        return ["gui", *argv]
    return argv


def _open_output_to_any_character() -> None:
    """Let stdout and stderr carry any character a cell or a label can hold.

    A terminal already does. Output sent to a file or a pipe gets the
    platform's own encoding instead: a Windows code page, or ASCII in the C
    locale, and a single character outside it would end the command in a
    traceback. Such output is written as UTF-8, which is what Python itself
    does from 3.15 on. A terminal that is not UTF-8 keeps its encoding and
    shows a question mark for what it cannot show.
    """
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower()
        if encoding.replace("-", "").replace("_", "") == "utf8":
            continue
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass        # a stream that is not ours to change, such as a test's


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # Frozen-app escape hatch (PyInstaller): in a bundled build sys.executable
    # is this exe, so the console bridge can't spawn ``python -c ...`` — it
    # relaunches *us* with this sentinel instead, and we become the isolated
    # code-execution worker and nothing else (no Qt, no CLI parsing).
    if argv and argv[0] == "--run-console-worker":
        from .console_worker import main as _worker_main

        _worker_main()
        return 0
    _open_output_to_any_character()
    argv = _normalize_argv(argv)
    parser = _build_parser()
    args, extra = parser.parse_known_args(argv)
    if extra and args.command != "chart":
        parser.error(f"unrecognized arguments: {' '.join(extra)}")

    # --- fast paths (no heavy imports) ---
    if args.version:
        print(f"abax {__version__}")
        return 0
    if args.deps:
        from .diagnostics import format_deps

        print(format_deps())
        return 0

    # Load macros (and their UDFs) so every command — view/get/gui/tui — can use
    # them. Cheap when no macro files exist; runs after the fast paths above.
    from .macros import default_macro_dirs, discover_macros, install_functions

    registry = discover_macros([*default_macro_dirs(), *args.macros])
    udfs = install_functions(registry)

    cmd = args.command
    if cmd == "gui":
        from .gui.runner import run_gui

        return run_gui(args.file, registry)
    if cmd == "tui":
        return _cmd_tui(args, registry)
    if cmd == "view":
        return _cmd_view(args.file, args.sheet, args.json)
    if cmd == "convert":
        return _cmd_convert(args.src, args.dst, args.values)
    if cmd == "get":
        return _cmd_get(args.file, args.ref)
    if cmd == "deps":
        return _cmd_deps()
    if cmd == "macro":
        return _cmd_macro(args, registry, udfs)
    if cmd == "doctor":
        from .doctor import run_doctor

        return run_doctor(json_output=args.json)
    if cmd == "notebook":
        return _cmd_notebook(args)
    if cmd == "fetch":
        return _cmd_fetch(args)
    if cmd == "sql":
        return _cmd_sql(args)
    if cmd == "diff":
        return _cmd_diff(args.old, args.new, args.json)
    if cmd == "pipe":
        return _cmd_pipe(args)
    if cmd == "report":
        return _cmd_report(args)
    if cmd == "profile":
        return _cmd_profile(args)
    if cmd == "schedule":
        return _cmd_schedule(args)
    if cmd == "tasks":
        return _cmd_tasks(args)
    if cmd == "chart":
        return _cmd_chart(extra, args.json)

    # No subcommand: prefer GUI, fall back to TUI, then help.
    from . import _runtime as rt

    if rt._HAS_QT:
        from .gui.runner import run_gui

        return run_gui(None, registry)
    if sys.stdout.isatty():
        from .tui import run_tui

        return run_tui(None, registry)
    parser.print_help()
    return 0


def _error(message: str) -> None:
    """One plain line on stderr, whatever line breaks ``message`` holds."""
    print("Error: " + " ".join(message.split()), file=sys.stderr)


def _file_error(verb: str, path: str, exc: BaseException) -> None:
    """Say in one line why ``path`` could not be read. ``verb`` completes
    "cannot ..." when the reason is not one of the common ones."""
    from pathlib import Path

    p = Path(path)
    if isinstance(exc, OSError) and p.is_dir():
        _error(f"this is a folder: {path}")
    elif isinstance(exc, FileNotFoundError) and not p.exists():
        _error(f"file not found: {path}")
    elif isinstance(exc, PermissionError) and verb == "open":
        _error(f"no permission to read: {path}")
    else:
        _error(f"cannot {verb} {path}: {_reason(exc)}")


def _reason(exc: BaseException) -> str:
    return getattr(exc, "strerror", None) or str(exc) or type(exc).__name__


def _open(path: str):
    """The document at ``path``, or ``None`` after printing why not."""
    from .engine.document import Document

    try:
        return Document.open(path)
    except Exception as exc:  # noqa: BLE001 — loaders raise many kinds
        _file_error("open", path, exc)
        return None


def _cmd_chart(argv: list[str], json_output: bool) -> int:
    """``abax chart ...``: hand the arguments, unparsed, to ``cli_chart.run``.

    Exit code 3 means this build has no chart command, like the other
    missing-component exits; anything else comes from ``run``.
    """
    try:
        from .cli_chart import run
    except ModuleNotFoundError as exc:
        if exc.name != f"{__package__}.cli_chart":
            raise  # the module is there, but something it needs is not
        print("Not available yet: abax chart", file=sys.stderr)
        return 3
    return run(argv, json_output=json_output)


def _cmd_diff(old: str, new: str, json_output: bool = False) -> int:
    """``abax diff OLD NEW`` — a cell-level workbook diff, ``diff(1)``-style exit
    codes: 0 = identical, 1 = differences found, 2 = error."""
    from ._cli_output import use_color
    from .core.abaxdiff import DiffError, diff_files, render_text, to_dict

    try:
        d = diff_files(old, new)
    except DiffError as exc:
        if exc.path is not None and isinstance(exc.__cause__, OSError):
            _file_error("open", exc.path, exc.__cause__)
        else:
            _error(str(exc))
        return 2
    if json_output:
        _print_json(to_dict(d))
    elif d.is_empty:
        print("no differences")
    else:
        print(render_text(d, color=use_color(sys.stdout)))
    return 0 if d.is_empty else 1


def _print_json(data) -> None:
    import json

    print(json.dumps(data, indent=2))


def _cmd_pipe(args) -> int:
    """``abax pipe TARGET FILE`` — stream stdin into a workbook range and save."""
    from .core.pipe import PipeError, apply_stream, parse_target

    try:
        sheet_name, _r, _c = parse_target(args.target)
    except PipeError as exc:
        _error(str(exc))
        return 2
    doc = _open(args.file)
    if doc is None:
        return 2
    wb = doc.workbook
    sheet = (wb.get_sheet(sheet_name) or wb.sheet) if sheet_name else wb.sheet
    delimiter = "\t" if args.tsv else ("," if args.csv else None)
    text = sys.stdin.read()
    rows, cells = apply_stream(sheet, args.target, text, delimiter=delimiter)
    try:
        doc.save()
    except Exception as exc:  # noqa: BLE001
        _error(f"cannot save {args.file}: {_reason(exc)}")
        return 2
    print(f"wrote {cells} cell(s) across {rows} row(s) at {args.target}")
    return 0


def _cmd_report(args) -> int:
    """``abax report FILE`` — export a PM report (HTML or Markdown)."""
    from datetime import date

    from .core.pm.taskmodel import parse_tasks

    doc = _open(args.file)
    if doc is None:
        return 2
    wb = doc.workbook
    projects = []
    for proj in wb.projects:
        for s in wb.sheets:
            if s.name == proj.sheet:
                hr = proj.header_row
                fc = proj.first_col
                lc = proj.last_col
                if lc < 0:
                    _, nc = s.used_bounds()
                    lc = nc - 1
                tasks = parse_tasks(
                    s, header_row=hr, first_col=fc, last_col=lc,
                    first_data_row=proj.first_data_row if proj.first_data_row >= 0 else None,
                    last_data_row=proj.last_data_row if proj.last_data_row >= 0 else None,
                )
                projects.append((proj, tasks))
                break
    if not projects:
        _error("no projects defined in this workbook")
        return 2
    out = args.output
    if out.endswith(".md"):
        from .core.pm.report import report_markdown
        content = report_markdown(projects, date.today())
    else:
        from .core.pm.report import report_html
        content = report_html(projects, date.today())
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"report written to {out}")
    return 0


def _cmd_schedule(args) -> int:
    """``abax schedule FILE`` — run CPM scheduling on each project in a workbook.

    For every project defined in the workbook, parse its task rows, run the
    Critical Path Method, and print the critical-path task ids/titles. With
    ``--write``, additionally fill **empty** Start/Due cells with dates
    proposed by ``auto_schedule`` (existing dates are never touched) and save
    the workbook in place.

    Exit codes: **0** = every project scheduled, **1** = a project's tasks
    contain a dependency cycle, **2** = the file can't be opened or the workbook
    defines no projects.
    """
    from .core.pm.schedule import auto_schedule, compute_cpm, critical_path
    from .core.pm.taskmodel import detect_columns, parse_tasks, write_task

    doc = _open(args.file)
    if doc is None:
        return 2
    wb = doc.workbook
    projects = []
    for proj in wb.projects:
        for s in wb.sheets:
            if s.name == proj.sheet:
                hr = proj.header_row
                fc = proj.first_col
                lc = proj.last_col
                if lc < 0:
                    _, nc = s.used_bounds()
                    lc = nc - 1
                tasks = parse_tasks(
                    s, header_row=hr, first_col=fc, last_col=lc,
                    first_data_row=proj.first_data_row if proj.first_data_row >= 0 else None,
                    last_data_row=proj.last_data_row if proj.last_data_row >= 0 else None,
                )
                projects.append((proj, s, tasks))
                break
    if not projects:
        _error("no projects defined in this workbook")
        return 2

    rc = 0
    wrote_any = False
    for proj, sheet, tasks in projects:
        print(f"{proj.name} ({len(tasks)} task(s))")
        try:
            cpm = compute_cpm(tasks)
        except ValueError as exc:
            _error(str(exc))
            rc = 1
            continue
        titles = {t.id: t.title for t in tasks}
        crit = critical_path(cpm)
        if crit:
            path = ", then ".join(f"{tid} ({titles.get(tid, '')})" for tid in crit)
            print(f"  critical path: {path}")
        else:
            print("  critical path: (none)")

        if getattr(args, "write", False):
            fc = proj.first_col
            lc = proj.last_col
            if lc < 0:
                _, nc = sheet.used_bounds()
                lc = nc - 1
            headers = [
                str(v) if v is not None else ""
                for v in (sheet.get_value(proj.header_row, fc + c)
                          for c in range(lc - fc + 1))
            ]
            col_map = detect_columns(headers)
            by_id = {t.id: t for t in tasks}
            written = 0
            for tid, start, finish in auto_schedule(tasks):
                task = by_id.get(tid)
                if task is None:
                    continue
                # Fill gaps only — never overwrite a date the user typed.
                if task.start is None and "start" in col_map:
                    write_task(sheet, task, "start", start,
                               col_map=col_map, first_col=fc)
                    written += 1
                if task.due is None and "due" in col_map:
                    write_task(sheet, task, "due", finish,
                               col_map=col_map, first_col=fc)
                    written += 1
            print(f"  wrote {written} date cell(s)")
            wrote_any = wrote_any or written > 0

    if getattr(args, "write", False) and wrote_any and rc == 0:
        doc.save()
        print(f"saved {args.file}")
    return rc


def _cmd_tasks(args) -> int:
    """``abax tasks FILE`` — list each project's tasks, then validate them.

    For every project defined in the workbook (or only ``--project NAME``),
    print one line per task — id, title, status, start to due, assignee —
    followed by a validation section flagging:

    - **overdue** tasks (due before today, status not done-like — the same
      done-detection the portfolio health roll-up uses),
    - tasks **missing** a start or due date,
    - **unknown dependency** references (``Depends`` ids that match no task
      id in the project).

    The listing goes to stdout either way; the exit code is the scriptable
    gate. Exit codes: **0** = validation found nothing, **1** = validation
    found problems, **2** = the file can't be opened, the workbook defines no
    projects, or ``--project`` names an unknown project.
    """
    from datetime import date

    from .core.pm.portfolio import overdue_tasks
    from .core.pm.taskmodel import parse_tasks

    doc = _open(args.file)
    if doc is None:
        return 2
    wb = doc.workbook
    if args.project is not None and wb.projects.get(args.project) is None:
        _error(f"no such project: {args.project!r}")
        return 2
    projects = []
    for proj in wb.projects:
        if args.project is not None and proj.name.upper() != args.project.upper():
            continue
        for s in wb.sheets:
            if s.name == proj.sheet:
                hr = proj.header_row
                fc = proj.first_col
                lc = proj.last_col
                if lc < 0:
                    _, nc = s.used_bounds()
                    lc = nc - 1
                tasks = parse_tasks(
                    s, header_row=hr, first_col=fc, last_col=lc,
                    first_data_row=proj.first_data_row if proj.first_data_row >= 0 else None,
                    last_data_row=proj.last_data_row if proj.last_data_row >= 0 else None,
                )
                projects.append((proj, tasks))
                break
    if not projects:
        _error("no projects defined in this workbook")
        return 2

    today = date.today()
    n_problems = 0
    for proj, tasks in projects:
        print(f"{proj.name} ({len(tasks)} task(s))")

        # -- listing --------------------------------------------------------
        w_id = max([len(t.id) for t in tasks], default=0)
        w_title = max([len(t.title) for t in tasks], default=0)
        w_status = max([len(t.status or "-") for t in tasks], default=0)
        for t in tasks:
            start = t.start.isoformat() if t.start else "-"
            due = t.due.isoformat() if t.due else "-"
            line = (f"  {t.id:<{w_id}}  {t.title:<{w_title}}  "
                    f"{(t.status or '-'):<{w_status}}  {start:>10} to {due:<10}  "
                    f"{t.assignee}")
            print(line.rstrip())

        # -- validation -----------------------------------------------------
        issues: list[str] = []
        for t in overdue_tasks(tasks, today):
            issues.append(f"overdue: {t.id} ({t.title}) was due {t.due.isoformat()}")
        for t in tasks:
            missing = [name for name, v in (("start", t.start), ("due", t.due))
                       if v is None]
            if missing:
                issues.append(f"missing {' and '.join(missing)}: {t.id} ({t.title})")
        ids = {t.id for t in tasks}
        for t in tasks:
            for dep in t.depends:
                if dep not in ids:
                    issues.append(
                        f"unknown dependency: {t.id} ({t.title}) depends on {dep!r}")
        if issues:
            print(f"  {len(issues)} problem(s):")
            for msg in issues:
                print(f"    {msg}")
            n_problems += len(issues)
        else:
            print("  validation: ok")
    return 1 if n_problems else 0


def _cmd_profile(args) -> int:
    """``abax profile FILE`` — time every formula cell and print the slowest.

    Mirrors the GUI formula profiler headlessly (same `core.profile` engine).
    Exit codes: 0 = report printed, 2 = open error / unknown sheet.
    """
    from .core import profile

    doc = _open(args.file)
    if doc is None:
        return 2
    if args.sheet is not None and doc.workbook.get_sheet(args.sheet) is None:
        _error(f"no such sheet: {args.sheet!r}")
        return 2
    timings = profile.profile_recalc(
        doc.workbook, sheet=args.sheet, repeat=max(1, args.repeat))
    print(profile.format_report(timings, limit=args.limit))
    return 0


def _cmd_deps() -> int:
    """Install every optional dependency (full-fat), blocking with progress."""
    from . import autodeps

    autodeps.set_enabled(True)
    todo = autodeps.prefetch_all(background=False, force=True)
    if todo:
        print(f"Attempted {len(todo)} package(s): {', '.join(todo)}")
    have = sum(1 for _pip, mod in autodeps.ALL if autodeps.installed(mod))
    print(f"Optional dependencies present: {have}/{len(autodeps.ALL)}")
    for note in autodeps.unsupported_notes():
        print(note)
    return 0


def _cmd_tui(args, registry) -> int:
    """Launch the terminal UI, choosing the front-end.

    Textual is the default when it's installed and the session is a real
    interactive terminal; ``--curses`` forces the SSH-safe curses view (as does a
    non-TTY stdout or Textual being absent), and ``--textual`` forces Textual.
    """
    import sys as _sys

    from .tui.textual_app import run_textual_tui, textual_available

    force_curses = getattr(args, "curses", False)
    force_textual = getattr(args, "textual", False)
    interactive = _sys.stdout.isatty() and _sys.stdin.isatty()
    use_textual = force_textual or (textual_available() and interactive and not force_curses)
    if use_textual:
        return run_textual_tui(args.file, registry)
    from .tui import run_tui
    return run_tui(args.file, registry)


def _cmd_view(path: str, sheet_name: str | None, json_output: bool = False) -> int:
    doc = _open(path)
    if doc is None:
        return 2
    sheet = doc.workbook.get_sheet(sheet_name) if sheet_name else doc.workbook.sheet
    if sheet is None:
        _error(f"no such sheet: {sheet_name}")
        return 2
    if json_output:
        columns, rows = _table(sheet)
        _print_json({"sheet": sheet.name, "columns": columns, "rows": rows})
    else:
        print(_render_table(sheet))
    return 0


def _cmd_convert(src: str, dst: str, values: bool) -> int:
    doc = _open(src)
    if doc is None:
        return 2
    _print_warnings(doc)
    try:
        doc.save(dst)
    except Exception as exc:  # noqa: BLE001 - e.g. openpyxl missing, unknown type
        _error(f"cannot save {dst}: {_reason(exc)}")
        return 3
    _print_warnings(doc)  # the save replaced the list with its own notes
    print(f"converted {src} to {dst}")
    return 0


def _print_warnings(doc) -> None:
    for note in doc.warnings:
        print("Warning: " + " ".join(note.split()), file=sys.stderr)


def _cmd_get(path: str, ref: str) -> int:
    doc = _open(path)
    if doc is None:
        return 2
    print(doc.workbook.sheet.format_value(doc.workbook.sheet.get(ref)))
    return 0


def _cmd_macro(args, registry, udfs) -> int:
    if args.macro_cmd == "run":
        from .macros import MacroError, run_macro

        cursor = None
        if args.at:
            from .core.reference import parse_a1

            cursor = parse_a1(args.at)
        doc = _open(args.file)
        if doc is None:
            return 2
        try:
            ctx = run_macro(registry, args.name, doc.workbook, cursor=cursor)
        except MacroError as exc:
            _error(str(exc))
            return 4
        for msg in ctx.messages:
            print(msg)
        out = args.output or args.file
        doc.save(out)
        print(f"ran macro {args.name!r}; saved {out}")
        return 0

    # default / "list"
    if registry.macros:
        print("macros:")
        for name in sorted(registry.macros):
            print(f"  {name}")
    else:
        print("no macros found (drop .py files in CONFIG_DIR/macros or pass --macros PATH)")
    if udfs:
        print("user functions:")
        for name in udfs:
            print(f"  {name}()")
    return 0


def _cmd_notebook(args) -> int:
    if args.notebook_cmd != "run":
        print("usage: abax notebook run FILE [-o OUT]", file=sys.stderr)
        return 2
    from .engine.nbrun import run_notebook

    # No -o means overwrite in place, so always pass a concrete output path
    # (run_notebook writes only when path_out is given).
    out = args.output or args.path
    try:
        summary = run_notebook(args.path, out)
    except Exception as exc:  # noqa: BLE001 - surface any read/execute failure cleanly
        _file_error("run", args.path, exc)
        return 4
    ran = summary.get("cells", "?")
    errs = summary.get("error_cells") or []
    msg = f"executed {ran} cell(s); wrote {out}"
    if errs:
        msg += f" ({len(errs)} cell(s) raised, see the notebook outputs)"
    print(msg)
    return 0


def _cmd_fetch(args) -> int:
    from .core.io import urlfetch
    from .engine.document import Document

    # The download lives only as long as the ``fetched`` block: Document.open
    # reads the file eagerly, so every exit below (4, 2 and 0) leaves nothing
    # of the fetched data behind in the temp directory.
    try:
        with urlfetch.fetched(args.url) as path:
            doc = Document.open(str(path))
    except Exception as exc:  # noqa: BLE001 - surface network/parse failures cleanly
        _error(f"fetch failed: {exc}")
        return 4
    sheet = doc.workbook.get_sheet(args.sheet) if args.sheet else doc.workbook.sheet
    if sheet is None:
        _error(f"no such sheet: {args.sheet!r}")
        return 2
    print(_render_table(sheet))
    return 0


def _cmd_sql(args) -> int:
    import sqlite3

    from .engine import dbapi

    try:
        if args.db != ":memory:":
            # sqlite creates a missing file, so a typo would leave an empty
            # database behind and be reported as a missing table.
            open(args.db, "rb").close()
        conn = sqlite3.connect(args.db)
    except Exception as exc:  # noqa: BLE001
        _file_error("open", args.db, exc)
        return 4
    try:
        headers, rows = dbapi.query(conn, args.query)
    except Exception as exc:  # noqa: BLE001 - bad SQL / unreadable db
        _error(f"cannot query {args.db}: {exc}")
        return 4
    finally:
        conn.close()
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(line)
    for row in rows:
        print("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(row)))
    return 0


def _table(sheet) -> tuple[list[str], list[list[str]]]:
    """Column letters and display text: what both the table and the JSON show."""
    from .core.reference import index_to_col

    n_rows, n_cols = sheet.used_bounds()
    if n_rows == 0:
        return [], []
    return ([index_to_col(c) for c in range(n_cols)],
            [[sheet.display(r, c) for c in range(n_cols)] for r in range(n_rows)])


def _render_table(sheet) -> str:
    headers, rows = _table(sheet)
    if not rows:
        return "(empty)"
    row_label_w = len(str(len(rows)))
    widths = [max(len(cell) for cell in col) for col in zip(headers, *rows, strict=True)]
    labels = ["", *(str(r) for r in range(1, len(rows) + 1))]
    return "\n".join(
        f"{label:>{row_label_w}} | "
        + " | ".join(cell.ljust(w) for cell, w in zip(cells, widths, strict=True))
        for label, cells in zip(labels, [headers, *rows], strict=True))


if __name__ == "__main__":
    raise SystemExit(main())
