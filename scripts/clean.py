#!/usr/bin/env python3
"""Remove build output from the repository root. Lists only, unless told to apply.

Usage::

    py scripts/clean.py            # list what would be removed
    py scripts/clean.py --apply    # remove exactly that

This replaces an ``rm -rf`` recipe. Every target is found by listing the root,
never by a typed path, and is checked before anything is touched: it must sit
directly in the repository root and must not be a link to somewhere else. One
bad target refuses the whole run.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from fnmatch import fnmatchcase
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Generated names, matched in the repository root only.
PATTERNS = (
    "dist", "build", "_stage", "__pycache__", ".pytest_cache",
    "*.egg-info", "*.pyz",
)


def find_targets(root: Path) -> list[Path]:
    """Entries directly in *root* whose name matches a build-output pattern."""
    return sorted(p for p in root.iterdir()
                  if any(fnmatchcase(p.name, pat) for pat in PATTERNS))


def problem(path: Path, root: Path) -> str | None:
    """Why *path* must not be removed, or ``None`` when it is safe.

    ``resolve`` follows links and Windows junctions, so a linked entry does not
    resolve to its own place in the root and is refused.
    """
    root = root.resolve()
    if path.resolve() != root / path.name or path.resolve() == root:
        return "not directly inside the repository, or a link"
    return None


def show(text: str) -> str:
    """*text* with control, private-use and lone surrogate characters spelled out."""
    return "".join(
        ch if ch.isprintable() else f"<U+{ord(ch):04X}>" for ch in text)


def remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def main(argv: list[str] | None = None, *, root: Path = REPO_ROOT) -> int:
    ap = argparse.ArgumentParser(
        description="List build output in the repository root, or remove it.")
    ap.add_argument("--apply", action="store_true",
                    help="remove the listed items (default: list only)")
    args = ap.parse_args(argv)

    root = root.resolve()
    targets = find_targets(root)
    if not targets:
        print(f"Nothing to remove in {show(str(root))}")
        return 0

    refused = [(p, why) for p in targets if (why := problem(p, root))]
    if refused:
        for path, why in refused:
            print(f"Refused: {show(str(path))}: {why}", file=sys.stderr)
        print("Nothing removed.", file=sys.stderr)
        return 1

    print(f"{len(targets)} to remove:")
    for path in targets:
        print(f"  {'folder' if path.is_dir() else 'file'} {show(str(path))}")
    if not args.apply:
        print("Nothing removed. Add --apply to remove.")
        return 0

    failed = 0
    for path in targets:
        try:
            remove(path)
        except OSError as exc:
            failed += 1
            print(f"Failed: {show(str(path))}: {exc}", file=sys.stderr)
        else:
            print(f"Removed: {show(str(path))}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
