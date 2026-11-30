"""Ask the file system about a path a call names, when it may be a path nobody can answer for.

`Path.is_file`, `is_dir` and `exists` raise on a name longer than the file system holds and under a
folder that may not be looked into. area-guard.py, outgoing.py, credentials.py and curl_options.py
ask here and say at each call what such a path counts as: the answer under which the call is held to
more, never the one under which there is nothing to judge."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path


class Unjudged(Exception):
    """A call names a place the file system cannot answer for, so where it writes cannot be told."""


def is_file(path: Path, *, untold: bool) -> bool:
    """Whether `path` is a file, or `untold` when the file system cannot say."""
    return _answer(path.is_file, untold)


def is_dir(path: Path, *, untold: bool) -> bool:
    """Whether `path` is a folder, or `untold` when the file system cannot say."""
    return _answer(path.is_dir, untold)


def exists(path: Path, *, untold: bool) -> bool:
    """Whether anything is at `path`, or `untold` when the file system cannot say."""
    return _answer(path.exists, untold)


def _answer(question: Callable[[], bool], untold: bool) -> bool:
    try:
        return question()
    except (OSError, ValueError):
        return untold
