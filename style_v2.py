"""Compatibility entry point for historical scripts. New commands use v32.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v32 import main
from project import Archive
from style_batch import (
    EXP,
    LOCAL,
    ORIGINAL,
    PILOT,
    STYLES,
    VERSION,
    assignments,
    counts,
    export,
    old_outputs,
    plan,
    process,
    source_for,
)


__all__ = [
    "Archive",
    "EXP",
    "LOCAL",
    "ORIGINAL",
    "PILOT",
    "STYLES",
    "VERSION",
    "assignments",
    "counts",
    "export",
    "old_outputs",
    "plan",
    "process",
    "source_for",
]


if __name__ == "__main__":
    try:
        # Keep the original command set and the five-question controlled protocol.
        main(legacy=True)
    except (ValueError, RuntimeError, OSError) as exc:
        raise SystemExit(str(exc))
