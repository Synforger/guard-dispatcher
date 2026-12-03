"""The paths a line names that lie inside the destination's own areas, or that the repository the
line is sent from holds, taken out before the line is compared: corpus-scan.py's main calls it for
every line it scans, with the folder the line is written from, the roots of the areas the
destination lies in, and (for a commit or a push) the names the sending repository holds.

A place inside an area is named in that area's own records, and in the records of every area that
speaks of it (the summary of a company names its clients' folders). Writing that name into the
area itself carries nothing it does not hold already. A name the sending repository holds, now or
in its history (repo_names), is carried by the send itself. A path naming any other place, or one
that does not exist, stays in the line and is compared as any other text.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import unquote

if TYPE_CHECKING:
    from repo_names import RepoNames

#: A word that holds a slash and no character that ends a path in prose, markup or a command line:
#: `../docs/guide.html` inside `href="..."`, `(~/notes/todo.md)` inside a Markdown link.
PATH_WORD = re.compile(r"[^\s\"'<>()\[\]{}`,;|]*/[^\s\"'<>()\[\]{}`,;|]*")
#: What follows the path itself in a link: a fragment or a query.
LINK_TAIL = re.compile(r"[#?].*$")


def without_own_paths(line: str, base: Path, roots: list[Path], held: RepoNames | None = None) -> str:
    """The line with every path that names an existing place inside one of `roots`, or a place the
    sending repository holds (`held`), replaced by a space. A relative path is read from `base`
    (the folder of the file the line is in) and from each folder above it (a tier's records name
    its pages from the tier's folder or the agent's, `pages/<tab>/index.html`), and from HOME (how
    paths are written in notes); a link's percent-escapes are decoded. Only the path goes: a
    fragment or a query after it (`./plan.md#<text>`) stays in the line and is compared."""
    if not (roots or held) or "/" not in line:
        return line
    real_roots = [root.resolve() for root in roots]

    def kept(match: re.Match[str]) -> str:
        word = match.group(0)
        if not _names_own_place(word, base, real_roots, held):
            return word
        tail = LINK_TAIL.search(word)
        return " " + (tail.group(0) if tail else "")

    return PATH_WORD.sub(kept, line)


def _names_own_place(word: str, base: Path, roots: list[Path], held: RepoNames | None) -> bool:
    written = LINK_TAIL.sub("", word.removeprefix("file://"))
    for spelling in {written, unquote(written)}:
        if not spelling.strip("/."):
            continue
        expanded = Path(os.path.expandvars(os.path.expanduser(spelling)))
        candidates = [expanded] if expanded.is_absolute() \
            else [folder / expanded for folder in (base, *base.parents)] + [Path.home() / expanded]
        for place in candidates:
            try:
                if place.exists() and any(place.resolve().is_relative_to(root) for root in roots):
                    return True
            except (OSError, ValueError):
                continue
            if held is not None and held.holds(place):
                return True
    return False
