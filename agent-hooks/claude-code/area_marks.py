"""The marks that tie a call's code to the check after it, and what that check has judged.

Called by area-guard.py before a call (`leave`: this call runs code that may write into these
areas' folders) and by area_after.py after it (`take`: which folders to look at; `judged_before`
and `remember`: each change of a file is judged once per area, by the first session to see it;
`cut_off_told` and `remember_cut_off`: a look that was cut off is told once to a session for the same
places).
A call with no mark is not looked at after it: the check never walks a folder for it.

A mark is one file per call under `<marks folder>/area-writes/marks/`, named by the session and the
call, and is taken (removed) by the check that reads it. A mark of a call that never ran (it was
refused after the mark was left) is removed once it is older than STALE_S.

Both hooks start a process for every tool call, so this file imports little: no `hashlib`, no
`dataclasses`, no `typing` (each is a few milliseconds of every call).
"""

from __future__ import annotations

import json
import re
import sys
import time
import zlib
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402

STATE = guard_places.marks_folder() / "area-writes"
# A mark older than this belongs to a call that did not run.
STALE_S = 24 * 3600.0
# What stands for the call of a hook event that carries no id.
UNNAMED_CALL = "unnamed"

#: What to look at after a call, for one area: its name, its folder, the path of the word list its
#: readers are held to (`<area>.txt`), the places in the folder to look at: (path, deep) pairs, a
#: folder looked at in full or only the files in it, and the folders inside it that the session may
#: not read (areas of their own), which are not looked at. The first three are strings.
AreaMark = namedtuple("AreaMark", ["area", "folder", "words", "walks", "skips"])


def leave(session: str, call: str | None, marks: list[AreaMark]) -> None:
    """Keep that this call may have written into these areas' folders. Nothing is left for no marks."""
    if not marks:
        return
    record = _mark_file(session, call)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        _remove_stale(record.parent)
        record.write_text(json.dumps([{**mark._asdict(), "walks": [[str(path), deep] for path, deep in mark.walks],
                                       "skips": [str(path) for path in mark.skips]} for mark in marks]))
    except OSError:
        pass


def take(session: str, call: str | None) -> list[AreaMark]:
    """The marks this call left, removed; an empty list when it left none."""
    record = _mark_file(session, call)
    try:
        found = json.loads(record.read_text())
        record.unlink(missing_ok=True)
        return [AreaMark(item["area"], item["folder"], item["words"], [(Path(p), bool(deep)) for p, deep in item["walks"]],
                         tuple(Path(p) for p in item["skips"])) for item in found]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def judged_before(area: str, path: Path, changed_ns: int) -> bool:
    """Whether this change of the file was judged for the area already."""
    try:
        return _judged_file(area, path).read_text() == f"{path}\n{changed_ns}\n"
    except OSError:
        return False


def remember(area: str, path: Path, changed_ns: int) -> None:
    """Keep that this change of the file was judged for the area."""
    record = _judged_file(area, path)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(f"{path}\n{changed_ns}\n")
    except OSError:
        pass


def cut_off_told(session: str, mark: AreaMark) -> bool:
    """Whether the session was told already that looking at this mark's places was cut off."""
    try:
        return _cut_off_file(session, mark).read_text() == _cut_off_key(session, mark)
    except OSError:
        return False


def remember_cut_off(session: str, mark: AreaMark) -> None:
    """Keep that the session was told that looking at this mark's places was cut off."""
    record = _cut_off_file(session, mark)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        _remove_stale(record.parent)
        record.write_text(_cut_off_key(session, mark))
    except OSError:
        pass


def _cut_off_key(session: str, mark: AreaMark) -> str:
    """The session, the area and the places of the mark, one line each."""
    return "\n".join([session, mark.area, *sorted(f"{path} {deep}" for path, deep in mark.walks)]) + "\n"


def _cut_off_file(session: str, mark: AreaMark) -> Path:
    """The file that keeps that the session was told. It holds the key too, so two keys that share a
    checksum only make the guard tell the other again."""
    return STATE / "cut-off" / f"{zlib.crc32(_cut_off_key(session, mark).encode()):08x}"


def _mark_file(session: str, call: str | None) -> Path:
    """The file of a call's mark, named by the two ids (word characters; any other is replaced)."""
    return STATE / "marks" / re.sub(r"[^\w-]", "_", f"{session}.{call or UNNAMED_CALL}")


def _judged_file(area: str, path: Path) -> Path:
    """The file that keeps the last change judged of a file for an area. It holds the path too, so
    two files that share a checksum only make the guard judge the other again."""
    return STATE / "judged" / f"{zlib.crc32(f'{area}:{path}'.encode()):08x}"


def _remove_stale(folder: Path) -> None:
    limit = time.time() - STALE_S
    for record in folder.iterdir():
        try:
            if record.stat().st_mtime < limit:
                record.unlink()
        except OSError:
            pass
