"""What the entry guard last read of the areas, so that a boundary that goes away is known to be gone.

Where the boundaries are comes from files, and one of them (or a folder of them) removed, replaced or
made unreadable would otherwise read as no boundary at all. So each time the areas are read, the roots
and the names of the areas that keep an areas.txt of their own go into one file beside the marks
(`areas-read.json`, one entry for each settings folder). While the areas cannot be read, a call that
reads under a root kept there is refused. area-guard.py calls it.

`python3 areas_record.py <the hook's file>` prints one line when what is there cannot be read or what
was read is gone, for doctor.sh, and changes nothing.
"""

from __future__ import annotations

import json
import os
import stat
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))

import guard_places  # noqa: E402

RECORD_NAME = "areas-read.json"
#: The word after the hook's file that makes the record hold what is there now.
SETTLE = "areas-record"
GUARD_ENTRY = "area-guard.py"
PYTHONS = ("python3", "python")
SETTLE_WHY = ("an agent does not make the entry guard forget an areas.txt it read before "
              f"(`{GUARD_ENTRY} {SETTLE}`)")

Areas = list[tuple[str, Path]]


class Unreadable(OSError):
    """Something of the areas' settings is there and cannot be read, or was read before and is gone."""


class Standing(NamedTuple):
    """What is there of the files that say where the boundaries are."""

    present: bool           # the machine's own areas.txt
    own: tuple[str, ...]    # the areas whose settings folder keeps an areas.txt


def look(*, anew: bool = False) -> Standing:
    """What is there now. Raises OSError for a folder or an areas.txt that is there and cannot be
    read and, unless `anew`, for one the record holds that is no longer there. Nothing at a name is
    no area, as on a machine that never had one."""
    machine = guard_places.setting("areas.txt")
    areas = guard_places.setting("areas")
    for folder in (guard_places.settings_folder(), machine.parent):
        _folder_there(folder)
    present = _file_there(machine)
    own = []
    if _folder_there(areas):
        for entry in sorted(areas.iterdir()):
            if not entry.name.startswith((".", "_")) and entry.is_dir() and _file_there(entry / "areas.txt"):
                own.append(entry.name)
    if not anew and (kept := _entry()):
        if kept["roots"] and not present:
            raise Unreadable("the machine's areas.txt, read before, is gone")
        if set(kept["own"]) - set(own):
            raise Unreadable("an area's areas.txt, read before, is gone")
    return Standing(present, tuple(own))


def keep(standing: Standing, areas: Areas) -> None:
    """Keep what was just read. Nothing is written when the record holds it already, nor on a machine
    that never had an area; a record that cannot be written leaves the reading as it is."""
    entry = {"roots": [[name, str(root)] for name, root in areas], "own": list(standing.own)}
    record = _load()
    key = str(guard_places.settings_folder())
    if record.get(key) == entry or (key not in record and not (areas or standing.own)):
        return
    record[key] = entry
    path = _record()
    beside = path.with_name(f".{RECORD_NAME}.{os.getpid()}")    # whole before it takes the name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        beside.write_text(json.dumps(record), encoding="utf-8")
        os.replace(beside, path)
    except OSError:
        pass


def kept_areas() -> Areas:
    """The areas as they were last read, or none when no record of this settings folder can be read."""
    entry = _entry()
    return [(name, Path(root)) for name, root in entry["roots"]] if entry else []


def read_refusal(tool: str, args: dict, cwd: str, hint: str,
                 reads_under: Callable[[str, dict, str, Areas], bool]) -> str | None:
    """While the areas cannot be read: why a call that only reads is refused, or None. It is refused
    when it reads under a root the record holds, or when that cannot be told."""
    import read_only    # here and below: a broken one leaves the guard judging while the areas read
    areas = kept_areas()
    if not areas or not read_only.reads_only(tool, args):
        return None
    try:
        if not reads_under(tool, args, cwd, areas):
            return None
    except Exception:  # noqa: BLE001 — a call that cannot be judged is not known to stay outside
        pass
    return (f"area-guard: {hint}. This call reads under a folder that was inside an area when the guard last "
            f"read the areas, or may, so it is refused too: tell the operator")


def runs_settle(lines: Iterable[str], commands: Callable[[str], list[list[str]]]) -> bool:
    """Whether any of these command lines runs the guard's `areas-record`; `commands` splits one."""
    return any(Path(word).name == GUARD_ENTRY and words[at + 1:at + 2] == [SETTLE]
               for line in lines if SETTLE in line for words in commands(line) for at, word in enumerate(words))


def only_settles(command: str, hook: Path) -> bool:
    """Whether a command line is the `areas-record` of the hook at `hook` and nothing else."""
    import read_only
    found = read_only.simple_commands(command)
    if found is None or len(found) != 1 or any(word.open for word in found[0]):
        return False
    words = [word.text for word in found[0]]
    if words[0] in PYTHONS:
        words = words[1:]
    return len(words) == 2 and words[1] == SETTLE and Path(os.path.expanduser(words[0])).resolve() == hook


def _folder_there(path: Path) -> bool:
    """Whether a folder is there; Unreadable (or OSError) when something is and it is no folder that
    can be listed and entered."""
    if _nothing(path):
        return False
    if not stat.S_ISDIR(os.stat(path).st_mode):
        raise Unreadable(f"{path} is not a folder")
    os.listdir(path)
    os.stat(os.path.join(path, "."))
    return True


def _file_there(path: Path) -> bool:
    """Whether a file is there; Unreadable (or OSError) when something is and it is no plain file."""
    if _nothing(path):
        return False
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise Unreadable(f"{path} is not a file")
    return True


def _nothing(path: Path) -> bool:
    """Whether nothing at all is at a name: a link that leads nowhere is something."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    return False


def _record() -> Path:
    return guard_places.marks_folder() / RECORD_NAME


def _load() -> dict:
    path = _record()
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _entry() -> dict | None:
    """This settings folder's entry of the record, or None when there is none of the shape kept."""
    entry = _load().get(str(guard_places.settings_folder()))
    if not isinstance(entry, dict):
        return None
    roots, own = entry.get("roots"), entry.get("own")
    if not isinstance(roots, list) or not isinstance(own, list) or not all(isinstance(name, str) for name in own):
        return None
    if not all(isinstance(r, list) and len(r) == 2 and all(isinstance(part, str) for part in r) for r in roots):
        return None
    return entry


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: areas_record.py <the entry guard's file>", file=sys.stderr)
        return 2
    try:
        look()
    except OSError:
        print(f"the entry guard cannot read an areas.txt or its folder, or one it read before is gone, so it "
              f"refuses what changes anything; removed on purpose: python3 {argv[0]} {SETTLE}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
