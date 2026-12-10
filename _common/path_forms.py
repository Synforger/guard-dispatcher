"""One spelling of a path for every comparison the guard makes: the hooks and the scanners import it.

A name with a voiced kana or an accent has two Unicode spellings: composed (NFC, what a person
types and what the settings hold) and decomposed (NFD, what Finder, downloads and synced drives
often store). macOS opens either spelling of the same file, but hands back the stored one from
the working folder and a folder's listing, and a path is compared byte by byte. An area whose
line is written composed would then not hold a folder stored decomposed: a read inside it would
mark nothing. Every path the guard compares is therefore spelled composed, whenever that
spelling still reaches the same file.

Upper and lower case are the same trouble: a file system that takes either (macOS's, as installed)
opens `Org/a` for `org/a`, and hands the path back as it was asked. So whether a path lies under an
area's folder is asked of `holds` and `holds_below`, which compare name by name without case, as
closed_files does. The disk is not asked, and every file system is judged alike: where one tells
the cases apart, a folder that differs only in case counts as the area's too.
"""

from __future__ import annotations

import functools
import os
import unicodedata
from pathlib import Path


def composed(path: str | os.PathLike) -> Path:
    """The path spelled composed (NFC), without touching the disk: for a path to compare that
    came from a folder's listing, beside a root that `resolved` gave."""
    return Path(unicodedata.normalize("NFC", os.fspath(path)))


@functools.lru_cache(maxsize=None)
def _compared_names(path: Path) -> tuple[str, ...]:
    """The names of a path from the root down, composed and without their case."""
    return tuple(unicodedata.normalize("NFC", name).casefold() for name in path.parts)


def holds(root: Path, path: Path) -> bool:
    """Whether `path` is the folder `root` or lies under it, in whatever case and composition either
    is written. Both are real paths (`resolved`)."""
    above = _compared_names(root)
    return _compared_names(path)[:len(above)] == above


def holds_below(root: Path, path: Path) -> bool:
    """Whether `path` lies under the folder `root` and is not that folder itself (see `holds`)."""
    return len(path.parts) > len(root.parts) and holds(root, path)


def resolved(path: str | os.PathLike) -> Path:
    """The real path (links followed), spelled composed when the composed spelling reaches a file
    or folder too (a file system that tells the two spellings apart keeps the stored one)."""
    real = os.path.realpath(path)
    nfc = unicodedata.normalize("NFC", real)
    if nfc == real or os.path.lexists(nfc) or not os.path.lexists(real):
        return Path(nfc)
    return Path(real)
