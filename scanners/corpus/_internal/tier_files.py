"""Where the `boundary.txt` files of the agents' tiers are: corpus-scan.py asks as it puts the areas
together, and the agent's entry guard asks which file a call writes.

A tier is a folder under an agent's own folder (`<root>/agents/<agent>/`), reached through its
`projects/`, `subprojects/` or `tiers/` folders, at any depth. Nothing else is entered, so a
`boundary.txt` among the records of a tier (`journal/`, `pages/`, `_archive/`) is not one.

The areas are put together before every tool call, so the tree is not walked each time: the list is
kept beside the guard's marks, where no agent writes, with the time every folder it came from was
last changed. A file or a folder made, moved or taken away changes the folder it is in, and the
tree is walked again.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import guard_places
from path_forms import resolved

#: The name of the file a tier declares its boundary in.
NAME = "boundary.txt"
#: The folders of a tier that hold the tiers below it.
TIER_FOLDERS = ("projects", "subprojects", "tiers")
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
            prefix = str(root).casefold() + os.sep
            if str(spelled).casefold().startswith(prefix) and _names_a_tier(str(spelled)[len(prefix):].split(os.sep)[:-1]):
                return spelled.parent
    return None


def _names_a_tier(parts: list[str]) -> bool:
    """Whether names below the agents' folder lead to a tier: an agent, then pairs of a folder of
    tiers and a tier in it."""
    if len(parts) < 3 or len(parts) % 2 == 0:
        return False
    if any(folder.casefold() not in TIER_FOLDERS for folder in parts[1::2]):
        return False
    return not any(name.startswith((".", "_")) for name in parts[0::2])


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
    seen: set[tuple[int, int]] = set()      # a link back up the tree is followed once
    started = time.time_ns()

    def listed(folder: Path) -> dict[str, bool]:
        """name -> whether it is a folder, of what `folder` holds; the folder's time is noted first."""
        at = _changed_at(str(folder))
        folders[str(folder)] = at if at is None or started - at > RECENT_NS else UNSETTLED
        try:
            with os.scandir(folder) as entries:
                return {entry.name: entry.is_dir() for entry in entries}
        except (FileNotFoundError, NotADirectoryError):
            return {}

    def below(folder: Path, names: dict[str, bool]) -> list[Path]:
        """The folders in `folder` that may be agents or tiers: not hidden, not set aside with `_`."""
        return [folder / name for name, is_folder in sorted(names.items())
                if is_folder and not name.startswith((".", "_"))]

    def visit(folder: Path, is_tier: bool) -> None:
        try:
            status = os.stat(folder)
        except (FileNotFoundError, NotADirectoryError):
            return
        if (status.st_dev, status.st_ino) in seen:
            return
        seen.add((status.st_dev, status.st_ino))
        names = listed(folder)
        by_folded = {name.casefold(): name for name in names}
        if is_tier and NAME in by_folded:
            found.append(folder / by_folded[NAME])
        for wanted in TIER_FOLDERS:
            name = by_folded.get(wanted)
            if name is not None and names[name]:
                for tier in below(folder / name, listed(folder / name)):
                    visit(tier, True)

    for agent in below(agents, listed(agents)):
        visit(agent, False)
    found.sort()
    _keep({"agents": str(agents), "folders": folders, "files": [str(file) for file in found]})
    return found


def brought_by(folder: Path) -> list[Path]:
    """The `boundary.txt` files a folder would bring along as a tier: its own, and those of the tiers
    inside it."""
    found: list[Path] = []
    pending, seen = [folder], set()
    while pending:
        tier = pending.pop()
        try:
            status = os.stat(tier)
            if (status.st_dev, status.st_ino) in seen:
                continue
            seen.add((status.st_dev, status.st_ino))
            if os.path.isfile(tier / NAME):
                found.append(tier / NAME)
            for name in TIER_FOLDERS:
                if os.path.isdir(tier / name):
                    with os.scandir(tier / name) as entries:
                        pending += [Path(entry.path) for entry in entries if entry.is_dir()]
        except OSError:
            continue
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
