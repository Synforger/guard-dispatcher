"""Where the `boundary.txt` files of the agents' tiers are: corpus-scan.py asks as it puts the areas
together, and the agent's entry guard asks which file a call writes.

A tier is a folder under an agent's own folder (`<root>/agents/<agent>/`), reached through its
`tiers/` folders, at any depth. A tier that was set aside lies in the `_archive/` folder of the
`tiers/` folder it came from (`tiers/_archive/<tier>`) and is still a tier: its boundary stays.
Nothing else is entered, so a `boundary.txt` among the records of a tier (`journal/`, `pages/`,
`_archive/`) is not one, nor is one in another folder that starts with `_`. A link is not followed: what it leads to (a
repository, a folder of someone else's) is no tier, and read as one its `boundary.txt` would
declare a boundary no key was asked for.

The areas are put together before every tool call, so the tree is not walked each time: the list is
kept beside the guard's marks, where no agent writes, with the time every folder it came from was
last changed. A file or a folder made, moved or taken away changes the folder it is in, and the
tree is walked again.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

import guard_places
from path_forms import holds_below, resolved

#: The name of the file a tier declares its boundary in.
NAME = "boundary.txt"
#: The folders of a tier that hold the tiers below it.
TIER_FOLDERS = ("tiers",)
#: The folder of a folder of tiers that holds the tiers set aside.
ARCHIVE = "_archive"
#: A folder changed this shortly before it was listed is listed again next time: a file system that
#: keeps times coarsely may give a second change the same time.
RECENT_NS = 1_000_000_000
#: Kept for a folder that was changed too recently to be trusted: no folder has this time.
UNSETTLED = -1


def record_file() -> Path:
    """Where the list is kept between calls."""
    return guard_places.marks_folder() / "tiers" / "boundary-files.json"


def tier_of(path: Path) -> Path | None:
    """The tier `path` is the `boundary.txt` of, told by where it lies (the file need not be there),
    or None. The path is read as it is spelled and as its links lead, whatever the case of its names."""
    agents = guard_places.agents_folder()
    if agents is None:
        return None
    for spelled in dict.fromkeys((path, resolved(path))):
        if spelled.name.casefold() != NAME:
            continue
        for root in dict.fromkeys((agents, resolved(agents))):
            if holds_below(root, spelled) and _names_a_tier(list(spelled.parts[len(root.parts):-1])):
                return spelled.parent
    return None


def _names_a_tier(parts: list[str]) -> bool:
    """Whether names below the agents' folder lead to a tier: an agent, then pairs of a folder of
    tiers and a tier in it, the tier set aside in the folder's `_archive/` where it is."""
    if len(parts) < 3 or parts[0].startswith((".", "_")):
        return False
    rest = parts[1:]
    while rest:
        if rest[0].casefold() not in TIER_FOLDERS:
            return False
        rest = rest[1:]
        if len(rest) > 1 and rest[0].casefold() == ARCHIVE:
            rest = rest[1:]
        if not rest or not is_tier_name(rest[0]):
            return False
        rest = rest[1:]
    return True


def is_tier_name(name: str) -> bool:
    """Whether a folder of this name may be a tier: not hidden, not set aside with `_`."""
    return not name.startswith((".", "_"))


def scan(folder: Path) -> dict[str, bool]:
    """name -> whether it is a folder itself (a link to one is not), of what `folder` holds. Empty
    for one that is not there. OSError for one that cannot be listed."""
    try:
        with os.scandir(folder) as entries:
            return {entry.name: entry.is_dir(follow_symlinks=False) for entry in entries}
    except (FileNotFoundError, NotADirectoryError):
        return {}


def tiers_in(holder: Path, listing: Callable[[Path], dict[str, bool]] = scan) -> list[Path]:
    """The tiers a folder of tiers holds: its folders that may be tiers, and the ones set aside in
    its `_archive/`. `listing` lists a folder as `scan` does."""
    names = listing(holder)
    found = [holder / name for name, is_folder in sorted(names.items()) if is_folder and is_tier_name(name)]
    for name, is_folder in sorted(names.items()):
        if is_folder and name.casefold() == ARCHIVE:
            kept = listing(holder / name)
            found += [holder / name / each for each, is_each_folder in sorted(kept.items())
                      if is_each_folder and is_tier_name(each)]
    return found


def files() -> list[Path]:
    """Every tier's `boundary.txt`, from the kept list when no folder it came from has changed.
    Empty when the guard runs on its own (no platform root). OSError for a folder of tiers that
    cannot be listed: where its boundaries are is not known."""
    agents = guard_places.agents_folder()
    if agents is None:
        return []
    try:
        kept = json.loads(record_file().read_text(encoding="utf-8"))
        if kept["agents"] == str(agents) and all(_changed_at(folder) == at for folder, at in kept["folders"].items()):
            return [Path(file) for file in kept["files"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass    # no list yet, or one that does not read: walk
    return walk()


def walk() -> list[Path]:
    """Walk the tiers, keep the list and return it."""
    agents = guard_places.agents_folder()
    if agents is None:
        return []
    folders: dict[str, int | None] = {}
    found: list[Path] = []
    started = time.time_ns()

    def listed(folder: Path) -> dict[str, bool]:
        """What `folder` holds as `scan` lists it; the folder's time is noted first."""
        at = _changed_at(str(folder))
        folders[str(folder)] = at if at is None or started - at > RECENT_NS else UNSETTLED
        return scan(folder)

    def agents_in(folder: Path) -> list[Path]:
        """The folders in `folder` that may be agents: not hidden, not set aside with `_`."""
        return [folder / name for name, is_folder in sorted(listed(folder).items())
                if is_folder and is_tier_name(name)]

    def visit(folder: Path, is_tier: bool) -> None:
        names = listed(folder)
        by_folded = {name.casefold(): name for name in names}
        if is_tier and NAME in by_folded:
            found.append(folder / by_folded[NAME])
        for wanted in TIER_FOLDERS:
            name = by_folded.get(wanted)
            if name is not None and names[name]:
                for tier in tiers_in(folder / name, listed):
                    visit(tier, True)

    for agent in agents_in(agents):
        visit(agent, False)
    found.sort()
    _keep({"agents": str(agents), "folders": folders, "files": [str(file) for file in found]})
    return found


def brought_by(folder: Path) -> list[Path]:
    """The `boundary.txt` files a folder would bring along as a tier: its own, and those of the tiers
    inside it, those set aside too. A link brings none: it would not be followed."""
    found: list[Path] = []
    pending = [] if os.path.islink(folder) else [folder]
    while pending:
        tier = pending.pop()
        try:
            if os.path.isfile(tier / NAME):
                found.append(tier / NAME)
            for name in TIER_FOLDERS:
                if os.path.isdir(tier / name) and not os.path.islink(tier / name):
                    pending += _every_folder_in(tier / name)
        except OSError:
            continue
    return found


def _every_folder_in(holder: Path) -> list[Path]:
    """Every folder a folder of tiers holds, whatever its name (a copy brings them all, read or not), and
    those in its `_archive/` too."""
    found = []
    for name, is_folder in scan(holder).items():
        if is_folder:
            found.append(holder / name)
            if name.casefold() == ARCHIVE:
                found += [holder / name / each for each, is_each_folder in scan(holder / name).items() if is_each_folder]
    return found


def _changed_at(folder: str) -> int | None:
    """When what a folder holds was last changed, or None for one that is not there."""
    try:
        return os.stat(folder).st_mtime_ns
    except (FileNotFoundError, NotADirectoryError):
        return None


def _keep(record: dict) -> None:
    """Keep the list, in one step so a call reading beside this one sees the old or the new."""
    path = record_file()
    waiting = path.with_name(f"{path.name}.{os.getpid()}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        waiting.write_text(json.dumps(record), encoding="utf-8")
        os.replace(waiting, path)
    except OSError:
        pass    # a list that cannot be kept is walked again next time
