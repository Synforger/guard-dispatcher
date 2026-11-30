"""Ask the file system about a path a call names, when it may be a path nobody can answer for.

A name longer than the file system holds, or a path under a folder that may not be looked into,
cannot be answered for. `Path.is_file`, `is_dir` and `exists` do not say so the same way on every
Python: up to 3.13 they raise, from 3.14 they answer False. `os.stat` raises on every version, so
the questions here are asked through it. area-guard.py, outgoing.py, credentials.py and
curl_options.py ask here and say at each call what such a path counts as: the answer under which
the call is held to more, never the one under which there is nothing to judge."""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path

#: What `os.stat` raises for a path where nothing is: an answer, not a path nobody can answer for.
NOTHING_THERE = frozenset({errno.ENOENT, errno.ENOTDIR})
FILE, FOLDER, OTHER = "file", "folder", "other"


class Unjudged(Exception):
    """A call names a place the file system cannot answer for, so where it writes cannot be told."""


def kind(path: Path | str) -> str | None:
    """What is at `path` (FILE, FOLDER or OTHER, links followed), None when nothing is there;
    Unjudged when the file system cannot say."""
    try:
        mode = os.stat(path).st_mode
    except OSError as error:
        if error.errno in NOTHING_THERE:
            return None
        raise Unjudged from error
    except ValueError as error:
        raise Unjudged from error
    return FILE if stat.S_ISREG(mode) else FOLDER if stat.S_ISDIR(mode) else OTHER


def is_file(path: Path | str, *, untold: bool) -> bool:
    """Whether `path` is a file, or `untold` when the file system cannot say."""
    return _answer(path, untold, lambda found: found == FILE)


def is_dir(path: Path | str, *, untold: bool) -> bool:
    """Whether `path` is a folder, or `untold` when the file system cannot say."""
    return _answer(path, untold, lambda found: found == FOLDER)


def exists(path: Path | str, *, untold: bool) -> bool:
    """Whether anything is at `path`, or `untold` when the file system cannot say."""
    return _answer(path, untold, lambda found: found is not None)


def _answer(path: Path | str, untold: bool, said) -> bool:
    try:
        return said(kind(path))
    except Unjudged:
        return untold
