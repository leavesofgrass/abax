"""Decisions about terminal output that the command line makes in one place.

Core code never imports this module: it takes ``color`` as a parameter, and the
command that calls it passes ``use_color(stream)``.
"""

from __future__ import annotations

import os
from typing import Any


def use_color(stream: Any) -> bool:
    """Whether to write color codes to ``stream``.

    A non-empty ``NO_COLOR`` always means no. Otherwise a non-empty
    ``FORCE_COLOR`` means yes, whatever its value. Otherwise only a terminal
    gets color.
    """
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError, OSError):  # no stream, or a closed one
        return False
