"""What the tiers' `boundary.txt` files add to the areas: the lines of areas.txt they stand for.
corpus-scan.py calls it as it puts the areas together, and reads from it which boundary each file
opens. It reads no file: the caller hands it what each one holds.

A boundary.txt opens one boundary, and the tier it sits in is always inside it. A path written
inside the tier is read only while it stays there: one a link leads out of it is not, so a folder
outside comes in only by its own path, which whoever wrote the file could see. A line is held to
what an area's own areas.txt may say. In a tier that lies inside another boundary, that boundary's:
folders inside it, and no name of an area outside it. In the outermost tier the line may name any
folder. A `_carries` line names areas within the boundary it is held to, which the caller checks
with the rest of the areas' own `_carries` lines.
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import Callable, NamedTuple

from path_forms import holds, holds_as_written, holds_below, resolved

CARRIES = "_carries"
SHOWS = "_shows"
REMOTE = "host:"

Areas = dict[str, list[Path]]


class Boundary(NamedTuple):
    """What one boundary.txt declares."""

    file: Path
    name: str | None        # the boundary it opens, None when none of its lines does
    around: str | None      # the boundary its tier lies inside, None for the outermost


class Declared(NamedTuple):
    """What every boundary.txt declares, together."""

    lines: list[str]                                        # lines of areas.txt
    carries: list[tuple[str, Path, list[str], str]]         # (held to, file, words, line)
    boundaries: list[Boundary]


def around(tier: Path, areas: Areas) -> str | None:
    """The innermost boundary the folder lies inside, not counting one it is itself a folder of, in
    whatever case either is written."""
    held = [(len(root.parts), name) for name, roots in areas.items() if not name.startswith("_")
            for root in roots if holds_below(root, tier)]
    return max(held)[1] if held else None


def opening(lines: list[str]) -> list[str]:
    """The words of the line a boundary.txt holding these lines would open its boundary with: its
    first line that can open one. Empty when none can."""
    for line in lines:
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            continue
        if words and not words[0].startswith("_") and "*" not in words[0]:
            return words
    return []


def opened_name(lines: list[str]) -> str | None:
    """The boundary a boundary.txt holding these lines would open."""
    words = opening(lines)
    return words[0] if words else None


def folders_outside(lines: list[str], tier: Path) -> set[str]:
    """What a boundary.txt holding these lines takes into its boundary from outside its tier: the
    folders it writes as outside or that are outside now, and its roots on other machines. A path
    whose end is not told by the file counts as outside: one with `$VAR`, which each session expands
    its own way, and a `<path>/*`, whose sub-folders may be links that lead anywhere."""
    found: set[str] = set()
    for written in opening(lines)[1:]:
        if written.startswith(REMOTE) or "$" in written or written.endswith("/*"):
            found.add(written)
            continue
        path = os.path.join(tier, os.path.expanduser(written))
        folder = resolved(path)
        # Inside only letter for letter: a spelling in doubt takes the stronger key. A path written
        # outside the tier that a link brings back in may lead elsewhere tomorrow.
        if not _written_inside(path, tier, holds_as_written) or not holds_as_written(resolved(tier), folder):
            found.add(str(folder))
    return found


def leads_out(path: str, tier: Path) -> bool:
    """Whether a path of a boundary.txt is written inside its tier and a link leads it, or for a
    `<path>/*` one of the folders it stands for, out of it. A spelling in doubt leads out: it is
    written inside in whatever case, and stays inside only letter for letter."""
    whole = os.path.expanduser(os.path.expandvars(path))
    folder = whole.removesuffix("/*")
    if not _written_inside(folder, tier, holds):
        return False
    end = resolved(tier)
    if not holds_as_written(end, resolved(folder)):
        return True
    if folder == whole:
        return False
    try:
        with os.scandir(folder) as entries:
            return any(entry.is_symlink() and entry.is_dir() and not entry.name.startswith(".")
                       and not holds_as_written(end, resolved(entry.path)) for entry in entries)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _written_inside(path: str, tier: Path, under: Callable[[Path, Path], bool]) -> bool:
    """Whether a path as it is written, no link followed, is `under` the tier's folder, spelled as it
    was found or as its links end."""
    written = Path(os.path.normpath(path))
    return any(under(spelled, written) for spelled in (tier, resolved(tier)))


def has_comment(line: str) -> bool:
    """Whether a line holds anything a reader of it passes over: a comment, or words that do not read
    as a line at all."""
    try:
        return shlex.split(line, comments=True) != shlex.split(line)
    except ValueError:
        return True


def declared(files: list[tuple[Path, list[str]]], base: list[str], *, areas_of: Callable[[list[str]], Areas],
             expand: Callable[[str], Path], within: Callable[[str, str, Areas], bool],
             skip: Callable[[Path, str, str], None]) -> Declared:
    """What the files (path, lines) add to `base`, the lines of the machine's areas.txt. An outer
    tier is read before the tiers inside it. A line that is not read is handed to `skip`."""
    areas = areas_of(base)
    lines: list[str] = []
    carries: list[tuple[str, Path, list[str], str]] = []
    boundaries: list[Boundary] = []
    for file, content in sorted(files, key=lambda f: (len(f[0].parts), str(f[0]))):
        tier = resolved(file.parent)
        outer = around(tier, areas)
        name: str | None = None
        carried: list[tuple[list[str], str]] = []
        for line in content:
            try:
                words = shlex.split(line, comments=True)
            except ValueError:
                skip(file, line, "is not a line of areas.txt")
                continue
            if not words:
                continue
            head = words[0]
            if head == CARRIES:
                carried.append((words, line))
            elif head == SHOWS:
                skip(file, line, "only the machine's own areas.txt shows an area's name outside it")
            elif head.startswith("_"):
                skip(file, line, "only the machine's own areas.txt sets a folder apart from every area")
            elif "*" in head:
                skip(file, line, "a boundary.txt opens one boundary, and a name with `*` stands for many")
            elif name is not None:
                skip(file, line, f"a boundary.txt opens one boundary, and this one opens {name}")
            elif outer is not None and head in areas and not within(head, outer, areas):
                skip(file, line, f"{head} is an area outside {outer}, which this tier lies inside")
            else:
                name = head
                folders = [str(tier)]
                for written in words[1:]:
                    if written.startswith(REMOTE):
                        folders.append(written)
                        continue
                    full = written if written.startswith(("/", "~", "$")) else os.path.join(tier, written)
                    if leads_out(full, file.parent):
                        skip(file, line, f"{written} is written inside the tier and a link leads out of it: write "
                                         f"the folder outside by its own path")
                    elif outer is not None and not any(holds_below(root, expand(full.removesuffix("/*")))
                                                       for root in areas[outer]):
                        skip(file, line, f"{written} is not a folder inside {outer}")
                    else:
                        folders.append(full)
                added = shlex.join([name, *folders])
                lines.append(added)
                if any(folder.endswith("/*") for folder in folders):
                    drawn = areas_of([added])
                else:   # the line says its folders as they are: no need to read it back
                    drawn = {name: [tier, *(expand(f) for f in folders[1:] if not f.startswith(REMOTE))]}
                for each, roots in drawn.items():
                    areas[each] = areas.get(each, []) + roots
        holder = outer or name
        for words, line in carried:
            if holder is None:
                skip(file, line, "this file opens no boundary")
            else:
                carries.append((holder, file, words, line))
        boundaries.append(Boundary(file, name, outer))
    return Declared(lines, carries, boundaries)
