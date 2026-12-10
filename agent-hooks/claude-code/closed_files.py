"""The files closed to every session, as the machine's closed.txt lists them. Called by area-guard.py,
which finds the paths a call reaches and asks here whether one of them is closed.

One path or glob per line, absolute or from the home folder (`~/service/config.yml`,
`~/service/service.db*`); a `#` after a blank starts a comment. A `*` stands for the letters of one
name and does not reach past a `/`. A line closes what it names and, for a folder, everything under
it. Names are compared without their case, and by where links lead as well as by how they are written.

Reads the table and where the links of its lines lead; what it is asked about it only compares.
"""

from __future__ import annotations

import fnmatch
import glob
import os
import re
from collections.abc import Iterable
from pathlib import Path

COMMENT = re.compile(r"(?:^|\s)#")
GLOB_CHARACTER = re.compile(r"[*?\[]")

#: The names of a path from the root down, without their case.
Names = tuple[str, ...]


class ClosedFilesBroken(Exception):
    """The table is there and cannot be read as written, so what it closes is not known."""


class ClosedFiles:
    """The listed paths, asked whether a path is one of them or a folder holds one."""

    @classmethod
    def load(cls, table: Path) -> ClosedFiles | None:
        """The table's lines, or None when the machine keeps no table or it lists nothing."""
        if not (table.exists() or table.is_symlink()):
            return None
        try:
            text = table.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise ClosedFilesBroken(f"{table} cannot be read ({type(error).__name__})") from error
        listed: list[Names] = []
        for number, line in enumerate(text.splitlines(), 1):
            path = COMMENT.split(line, maxsplit=1)[0].strip()
            if not path:
                continue
            if not path.startswith(("/", "~/")):
                raise ClosedFilesBroken(f"{table}:{number} is not a path from `/` or `~/`")
            listed += _spellings_of_line(os.path.normpath(os.path.expanduser(path)))
        return cls(list(dict.fromkeys(listed))) if listed else None

    def __init__(self, listed: list[Names]) -> None:
        self._listed = listed

    def closes(self, path: str | Path) -> bool:
        """Whether `path` is a listed one, or lies under one."""
        return any(len(names) >= len(line) and _match(names, line)
                   for names in _spellings(str(path)) for line in self._listed)

    def held_under(self, folder: str | Path, excluded: Iterable[str] = ()) -> bool:
        """Whether a listed path lies under `folder`, past the folder names a walk of it leaves out."""
        excluded = [pattern.casefold() for pattern in excluded]
        return any(len(line) > len(names) and _match(names, line[:len(names)])
                   and not any(fnmatch.fnmatchcase(part, pattern) for part in line[len(names):-1] for pattern in excluded)
                   for names in _spellings(str(folder)) for line in self._listed)


def _names(path: str) -> Names:
    return tuple(part.casefold() for part in Path(path).parts)


def _spellings(path: str) -> list[Names]:
    """A path as it is written and where its links lead."""
    written = os.path.normpath(path)
    try:
        led = os.path.realpath(written)
    except (OSError, ValueError):
        led = written
    return list(dict.fromkeys([_names(written), _names(led)]))


def _spellings_of_line(line: str) -> list[Names]:
    """A line as it is written, with the links of the names before its first glob followed, and where
    each file it matches now leads."""
    parts = Path(line).parts
    plain = next((at for at, part in enumerate(parts) if GLOB_CHARACTER.search(part)), len(parts))
    followed = os.path.join(os.path.realpath(os.path.join(*parts[:plain])), *parts[plain:])
    matches = glob.glob(line) if plain < len(parts) else []
    return [_names(line), _names(followed), *(_names(os.path.realpath(match)) for match in matches)]


def _match(names: Names, line: Names) -> bool:
    """Whether each name of a line matches the name of the path at its depth (as many as the line has)."""
    return all(name == pattern or fnmatch.fnmatchcase(name, pattern) for name, pattern in zip(names, line))
