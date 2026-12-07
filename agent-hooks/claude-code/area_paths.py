"""The paths into an area's own folder, as text that is held to the area's word list.

An area's word list holds the words its readers must not meet, and a folder's name is often one of
them (the platform's folder of a company's agent bears the agent's name). A note written in that
area's folder that links to another note in the same folder names the folder in the link, so a
word of the folder's name in the path is no word the note says: it is where the note lies. Counting it
sent a note that did nothing but name its own place back to its writer.

`own` gives, for one area, the pattern of such a path: a spelling of one of the area's folders (the
full path, from `~`, `$HOME` or `${HOME}`) and what goes on to the end of the word, which is the path
that goes below it (a markdown link's `(...)`, a backtick or a quote ends it). A path that goes below
a folder of another area inside the folder is not one, and neither is one that goes outside it. The
scan takes the pattern in its environment (`ANON_OWN_PATHS`, scanners/words/_internal/scan_files.pl)
and reads each match as a run of the same length of a harmless character, so the lines and places
it reports are the same. Both guards that hold a text to an area's list give it (area-guard.py before
a call, area_after.py after it).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

#: What may stand ahead of a path: none of what a path itself is made of.
_AHEAD = r"A-Za-z0-9_.~$/\-"
#: What ends a path: a space, a quote, what closes a link or a group, a list's comma, and the
#: punctuation of the text around it (Japanese ones included, which no space sets apart).
_END = r"\s'\"`;|&()<>\[\],:、。，．：；！？「」『』（）【】"


def own(area: str, areas: Iterable[tuple[str, Path]]) -> str:
    """The pattern of a path into a folder of `area` (Perl and Python both read it), or "" when the area
    has no folder. `areas` is the (name, folder) list of area-guard.load_areas."""
    areas = list(areas)
    roots = [folder for name, folder in areas if name == area]
    inner = [folder for name, folder in areas if name != area and any(root in folder.parents for root in roots)]
    if not roots:
        return ""
    held = _paths(roots)
    skipped = f"(?!{_paths(inner)})" if inner else ""
    return f"(?<![{_AHEAD}]){skipped}{held}"


def _paths(folders: list[Path]) -> str:
    """A folder of the list, or a path below one, as a word of a line; the spellings of each are the
    full path, the one without macOS's `/private`, and, below the home folder, from `~` and `$HOME`."""
    homes = list(dict.fromkeys([str(Path.home()), str(Path.home().resolve())]))
    spellings: list[str] = []
    for folder in folders:
        full = str(folder).rstrip("/")
        for spelled in dict.fromkeys([full, full.removeprefix("/private")]):
            spellings.append(re.escape(spelled))
            for home in homes:
                if spelled.startswith(home + "/"):
                    rest = re.escape(spelled[len(home) + 1:])
                    spellings += [rf"~/{rest}", rf"\$HOME/{rest}", rf"\$\{{HOME\}}/{rest}"]
    return rf"(?:{'|'.join(spellings)})(?:/[^{_END}]*)?(?![^{_END}])"
