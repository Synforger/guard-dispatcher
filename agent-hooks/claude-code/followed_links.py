"""Where the symlinks below a folder lead: what a walk that follows links reads beside the folder itself.
area-guard.py calls it for the folders of a command whose program is called so as to follow them."""

from __future__ import annotations

import functools
import os
from pathlib import Path

import path_checks

#: How much is looked through for symlinks before a walk is taken as one that cannot be told: folder
#: entries, and folders below one another. 150,000 entries, 21 folders deep, took 3 s to look through.
ENTRIES_LOOKED_AT = 400_000
LEVELS_LOOKED_AT = 64


class TooMuchToFollow(path_checks.Unjudged):
    """A walk that follows links holds more than is looked through, so what it reads cannot be told."""

    #: What the refusal says. No folder is named: its path may carry the name of an area.
    reason = (f"area-guard: this command follows symlinks through more than is looked through for them "
              f"({ENTRIES_LOOKED_AT} entries, {LEVELS_LOOKED_AT} folders deep), so what it reads cannot be told: "
              f"name narrower folders, or leave out the option that follows links")


@functools.lru_cache(maxsize=None)
def targets(folder: Path) -> tuple[str, ...]:
    """The real paths of the folders and files that the symlinks below `folder` lead to, and of those
    that the links below those folders lead to; TooMuchToFollow when there is more than is looked through."""
    pending = [(os.path.realpath(folder), 0)]
    seen: set[str] = set()
    found: list[str] = []
    entries = 0
    while pending:
        current, level = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        if level > LEVELS_LOOKED_AT:
            raise TooMuchToFollow
        try:
            with os.scandir(current) as listed:
                for entry in listed:
                    entries += 1
                    if entries > ENTRIES_LOOKED_AT:
                        raise TooMuchToFollow
                    if entry.is_symlink():
                        target = os.path.realpath(entry.path)
                        if os.path.isdir(target):
                            found.append(target)
                            pending.append((target, 0))
                        elif os.path.isfile(target):
                            found.append(target)
                    elif entry.is_dir(follow_symlinks=False):
                        pending.append((entry.path, level + 1))
        except OSError:     # a folder that may not be listed is one the command cannot walk either
            continue
    return tuple(dict.fromkeys(found))
