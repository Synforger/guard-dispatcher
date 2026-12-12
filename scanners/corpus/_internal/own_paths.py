"""The paths a line names that lie inside the destination's own areas, taken out before the line is
compared: corpus-scan.py's main calls it for every line it scans, with the folder the line is
written from and the roots of the areas the destination lies in.

A place inside an area is named in that area's own records, and in the records of every area that
speaks of it (the summary of a company names its clients' folders). Writing that name into the
area itself carries nothing it does not hold already. A place of a folder the scan leaves out
(`_exempt`) and of no area is named in every area's records that copied a text naming it, and it
is nobody's text: it is taken out wherever the line goes. So is a place of a public clone (a folder
the table of public text is built from) that no area holds: the public text holds the path in its
relative form, the notes of an area hold the copies of a text that named it. Such a place is named
absolute, from `~`, or from the root of the folder it lies in. A path naming any other place, or one
that does not exist, stays in the line and is compared as any other text.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import unquote

#: A word that holds a slash and no character that ends a path in prose, markup or a command line:
#: `../docs/guide.html` inside `href="..."`, `(~/notes/todo.md)` inside a Markdown link.
PATH_WORD = re.compile(r"[^\s\"'<>()\[\]{}`,;|]*/[^\s\"'<>()\[\]{}`,;|]*")
#: What follows the path itself in a link: a fragment or a query.
LINK_TAIL = re.compile(r"[#?].*$")


def without_own_paths(line: str, base: Path, roots: list[Path],
                      shared: list[Path] = (), apart: list[Path] = ()) -> str:
    """The line with every path that names an existing place inside one of `roots`, or inside one
    of `shared` and inside none of `apart`, replaced by a space. A relative path is read from
    `base` (the folder of the file the line is in) and from each folder above it (a tier's records
    name its pages from the tier's folder or the agent's, `pages/<tab>/index.html`), from HOME
    (how paths are written in notes) and from each root of `shared` (a clone's file is named from
    the clone's root); a link's percent-escapes are decoded."""
    if not (roots or shared) or "/" not in line:
        return line
    places = _Places([r.resolve() for r in roots], [r.resolve() for r in shared], [r.resolve() for r in apart])
    return PATH_WORD.sub(lambda m: " " if _names_own_place(m.group(0), base, places) else m.group(0), line)


class _Places:
    """Where a path may lie to be taken out: inside `roots`, or inside `shared` and not inside `apart`
    (the areas that lie in a shared folder keep their places)."""

    def __init__(self, roots: list[Path], shared: list[Path], apart: list[Path]) -> None:
        self.roots, self.shared, self.apart = roots, shared, apart

    def hold(self, place: Path) -> bool:
        if any(place.is_relative_to(root) for root in self.roots):
            return True
        return (any(place.is_relative_to(root) for root in self.shared)
                and not any(place.is_relative_to(root) for root in self.apart))


def _names_own_place(word: str, base: Path, places: _Places) -> bool:
    written = LINK_TAIL.sub("", word.removeprefix("file://"))
    for spelling in {written, unquote(written)}:
        if not spelling.strip("/."):
            continue
        expanded = Path(os.path.expandvars(os.path.expanduser(spelling)))
        candidates = [expanded] if expanded.is_absolute() \
            else [folder / expanded for folder in (base, *base.parents, Path.home(), *places.shared)]
        for place in candidates:
            try:
                if place.exists() and places.hold(place.resolve()):
                    return True
            except (OSError, ValueError):
                continue
    return False
