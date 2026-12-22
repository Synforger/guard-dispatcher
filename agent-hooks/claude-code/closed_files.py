"""The files closed to every session, as the machine's closed.txt lists them. Called by area-guard.py,
which finds the paths and globs a call reaches and asks here whether one of them is closed.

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
#: What a glob of one name is made of: a set of letters, or a character by itself.
GLOB_PIECE = re.compile(r"\[!?\]?[^\]]*\]|.", re.DOTALL)

#: The names of a path from the root down, without their case.
Names = tuple[str, ...]


class ClosedFilesBroken(Exception):
    """The table is there and cannot be read as written, so what it closes is not known."""


class ClosedFiles:
    """The listed paths, asked whether a path is one of them, a folder holds one or a glob reaches one."""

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

    def reached_by(self, pattern: str) -> bool:
        """Whether an absolute glob can match a listed path, what lies under one, or a folder that holds
        one, whatever is there now: it is compared with each line name by name, as deep as both go. A
        `**` stands for any number of names, and a `..` after a glob leads where its matches say, so
        such a glob is asked about as everything under the folder it starts in."""
        parts = Path(pattern).parts
        plain = _plain_depth(parts)
        if "**" in pattern or ".." in parts[plain:]:
            return self.held_under(os.path.join(*parts[:plain]))
        # Followed before it is folded: a `..` after a link goes up from where the link leads.
        spellings = (_names(os.path.normpath(pattern)), _names(_followed(pattern)))
        return any(all(map(_may_share, names, line)) for names in spellings for line in self._listed)


def _names(path: str) -> Names:
    return tuple(part.casefold() for part in Path(path).parts)


def _spellings(path: str) -> list[Names]:
    """A path as it is written and where its links lead. The links are followed in the path as given,
    before its `..` are folded, as the kernel does: `link/..` is the folder above where the link leads."""
    written = os.path.normpath(path)
    try:
        led = os.path.realpath(path)
    except (OSError, ValueError):
        led = written
    return list(dict.fromkeys([_names(written), _names(led)]))


def _plain_depth(parts: tuple[str, ...]) -> int:
    """How many names of a path stand before its first glob."""
    return next((at for at, part in enumerate(parts) if GLOB_CHARACTER.search(part)), len(parts))


def _followed(path: str) -> str:
    """A path or a glob with the links of the names before its first glob followed."""
    parts = Path(path).parts
    plain = _plain_depth(parts)
    return os.path.join(os.path.realpath(os.path.join(*parts[:plain])), *parts[plain:])


def _spellings_of_line(line: str) -> list[Names]:
    """A line as it is written, with the links of the names before its first glob followed, and where
    each file it matches now leads."""
    matches = glob.glob(line) if GLOB_CHARACTER.search(line) else []
    return [_names(line), _names(_followed(line)), *(_names(os.path.realpath(match)) for match in matches)]


def _match(names: Names, line: Names) -> bool:
    """Whether each name of a line matches the name of the path at its depth (as many as the line has)."""
    return all(name == pattern or fnmatch.fnmatchcase(name, pattern) for name, pattern in zip(names, line))


def _may_share(one: str, other: str) -> bool:
    """Whether two globs of one name (a plain name is one) can match the same name."""
    if not GLOB_CHARACTER.search(one):
        return one == other or fnmatch.fnmatchcase(one, other)
    if not GLOB_CHARACTER.search(other):
        return fnmatch.fnmatchcase(other, one)
    left, right = GLOB_PIECE.findall(one), GLOB_PIECE.findall(other)
    # Each place is how far both globs have got over one name they both match.
    waiting, seen = [(0, 0)], set()
    while waiting:
        place = waiting.pop()
        if place in seen:
            continue
        seen.add(place)
        i, j = place
        if place == (len(left), len(right)):
            return True
        star_left = i < len(left) and left[i] == "*"
        star_right = j < len(right) and right[j] == "*"
        # A star may take nothing more.
        waiting += [(i + 1, j)] if star_left else []
        waiting += [(i, j + 1)] if star_right else []
        if i == len(left) or j == len(right):
            continue
        # The next character of the name: a star stays where it is and takes it.
        if star_left and not star_right:
            waiting.append((i, j + 1))
        elif star_right and not star_left:
            waiting.append((i + 1, j))
        elif not star_left and _may_be_same(left[i], right[j]):
            waiting.append((i + 1, j + 1))
    return False


def _may_be_same(one: str, other: str) -> bool:
    """Whether two pieces that each stand for one character can stand for the same one. Two sets are
    taken to share one."""
    for character, piece in ((one, other), (other, one)):
        if len(character) == 1 and character != "?":
            return piece == "?" or fnmatch.fnmatchcase(character, piece)
    return True
