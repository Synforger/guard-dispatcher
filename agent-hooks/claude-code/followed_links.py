"""Where the symlinks below a folder lead: what a walk that follows links, or one that hands a link's own
path to a program that opens it, reads beside the folder itself. area-guard.py calls it for the folders
of such a command or code."""

from __future__ import annotations

import fnmatch
import functools
import os
from collections import deque
from collections.abc import Callable
from pathlib import Path

import path_checks

#: How much is looked through for symlinks before a walk is taken as one that cannot be told: folder
#: entries, and folders below one another. 150,000 entries, 21 folders deep, took 3 s to look through.
ENTRIES_LOOKED_AT = 400_000
LEVELS_LOOKED_AT = 64
#: How much is looked through for the links a walk only hands on by their own paths. No option of such a
#: command says to follow links, so past this the rest is left and nothing is refused. Looked through
#: nearest first, 50,000 entries reached 7 folders deep and took 0.3 to 0.9 s.
HANDED_ENTRIES_LOOKED_AT = 50_000


class TooMuchToFollow(path_checks.Unjudged):
    """A walk that reads through links holds more than is looked through, so what it reads cannot be told."""

    #: What the refusal says. No folder is named: its path may carry the name of an area.
    reason = (f"area-guard: this command follows symlinks through more than is looked through for them "
              f"({ENTRIES_LOOKED_AT} entries, {LEVELS_LOOKED_AT} folders deep), so what it reads cannot be told: "
              f"name narrower folders, leave out the option that follows links, or hand on files alone "
              f"(`-type f`)")


@functools.lru_cache(maxsize=None)
def targets(folder: Path) -> tuple[str, ...]:
    """The real paths of the folders and files that the symlinks below `folder` lead to, and of those
    that the links below those folders lead to; TooMuchToFollow when there is more than is looked through."""
    return _looked_through(folder, through=True)


@functools.lru_cache(maxsize=None)
def handed(folder: Path, names: tuple[tuple[str, bool], ...] | None, levels: int | None,
           skipped_names: tuple[str, ...], skipped_paths: tuple[str, ...]) -> tuple[str, ...]:
    """The real paths that the symlinks below `folder` lead to, no link gone through: of the links whose
    name matches one of `names` (the pattern, whether case is left aside; None: of any name), down to
    `levels` folders below it (None: all), past what is named by `skipped_names` (globs) or lies at
    `skipped_paths`. The nearest folders are looked through first, up to HANDED_ENTRIES_LOOKED_AT
    entries."""
    def takes(entry: os.DirEntry) -> bool:
        if entry.path in skipped_paths or any(fnmatch.fnmatchcase(entry.name, each) for each in skipped_names):
            return False
        if names is None or not entry.is_symlink():
            return True
        return any(fnmatch.fnmatchcase(entry.name.lower() if fold else entry.name,
                                       pattern.lower() if fold else pattern) for pattern, fold in names)

    return _looked_through(folder, takes=takes, levels=levels)


def _looked_through(folder: Path, *, takes: Callable[[os.DirEntry], bool] | None = None,
                    levels: int | None = None, through: bool = False) -> tuple[str, ...]:
    """What the links met in a walk of `folder` lead to, nearest first; `through`: the walk goes on
    through a link to a folder, and more than is looked through is refused rather than left."""
    limit = ENTRIES_LOOKED_AT if through else HANDED_ENTRIES_LOOKED_AT
    pending = deque([(os.path.realpath(folder), 0)])
    seen: set[str] = set()
    found: list[str] = []
    entries = 0
    while pending:
        current, level = pending.popleft()
        if current in seen:
            continue
        seen.add(current)
        if level > LEVELS_LOOKED_AT:
            if through:
                raise TooMuchToFollow
            continue
        try:
            with os.scandir(current) as listed:
                for entry in listed:
                    entries += 1
                    if entries > limit:
                        if through:
                            raise TooMuchToFollow
                        return tuple(dict.fromkeys(found))
                    if takes is not None and not takes(entry):
                        continue
                    if entry.is_symlink():
                        target = os.path.realpath(entry.path)
                        if os.path.isdir(target):
                            found.append(target)
                            if through:
                                pending.append((target, 0))
                        elif os.path.isfile(target):
                            found.append(target)
                    elif entry.is_dir(follow_symlinks=False) and (levels is None or level < levels):
                        pending.append((entry.path, level + 1))
        except OSError:     # a folder that may not be listed is one the command cannot walk either
            continue
    return tuple(dict.fromkeys(found))
