"""The marks that tie a call's code to the check after it, and what that check has judged.

Called by area-guard.py before a call (`leave`: this call runs code that may write into these
areas' folders) and by area_after.py after it (`take`: which folders to look at; `judged_before`
and `remember`: each change of a file is judged once per area, by the first session to see it;
`cut_off_told` and `remember_cut_off`: a walk that was cut off is told once to a session for the same
places; `keep_unlooked` and `take_unlooked`: the files a scan that ran out of time did not reach, looked
at first by the session's next marked call in the same area; `keep_edit_judged` and `edited_as_judged`:
a file an Edit left as the whole file the call was held to the area's list for, which the look after a
later call does not judge again).
A call with no mark is not looked at after it: the check never walks a folder for it.

A mark is one file per call under `<marks folder>/area-writes/marks/`, named by the session and the
call, and is taken (removed) by the check that reads it. A mark of a call that never ran (it was
refused after the mark was left) is removed once it is older than STALE_S.

Both hooks start a process for every tool call, so this file imports little: `hashlib` only where a
file is hashed (`digest`), no `dataclasses`, no `typing` (each is a few milliseconds of every call).
"""

from __future__ import annotations

import functools
import json
import os
import re
import stat
import sys
import time
import zlib
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402
from path_forms import resolved  # noqa: E402

STATE = guard_places.marks_folder() / "area-writes"
# A mark older than this belongs to a call that did not run.
STALE_S = 24 * 3600.0
# What stands for the call of a hook event that carries no id.
UNNAMED_CALL = "unnamed"
# How many files a session's cut-off looks leave for its next call in an area, at most: the newest are kept.
UNLOOKED_KEPT = 20_000

#: What to look at after a call, for one area: its name, its folder, the path of the word list its
#: readers are held to (`<area>.txt`), the places in the folder to look at: (path, deep) pairs, a
#: folder looked at in full or only the files in it, and the folders inside it that the session may
#: not read (areas of their own), which are not looked at, and the files the command names as written
#: there, which are held to the list first. The first three are strings.
AreaMark = namedtuple("AreaMark", ["area", "folder", "words", "walks", "skips", "named"], defaults=((),))


def leave(session: str, call: str | None, marks: list[AreaMark]) -> None:
    """Keep that this call may have written into these areas' folders. Nothing is left for no marks."""
    if not marks:
        return
    record = _mark_file(session, call)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        _remove_stale(record.parent)
        record.write_text(json.dumps([{**mark._asdict(), "walks": [[str(path), deep] for path, deep in mark.walks],
                                       "skips": [str(path) for path in mark.skips],
                                       "named": [str(path) for path in mark.named]} for mark in marks]))
    except OSError:
        pass


def take(session: str, call: str | None) -> list[AreaMark]:
    """The marks this call left, removed; an empty list when it left none."""
    record = _mark_file(session, call)
    try:
        found = json.loads(record.read_text())
        record.unlink(missing_ok=True)
        return [AreaMark(item["area"], item["folder"], item["words"], [(Path(p), bool(deep)) for p, deep in item["walks"]],
                         tuple(Path(p) for p in item["skips"]), tuple(Path(p) for p in item.get("named", [])))
                for item in found]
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


def keep_edit_judged(area: str, path: Path, *, inode: int, text_digest: str, at_ns: int) -> None:
    """Keep that a file tool's call was held to the area's list as the whole file `path` becomes: the
    path it resolves to, the inode it has now, the hash of the file as the call will leave it, and when
    this was kept. A later call of the area finds the file as that call left it by `edited_as_judged`."""
    path = resolved(path)
    record = _edited_file(area, path)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        _remove_stale(record.parent)
        record.write_text(json.dumps({"area": area, "path": str(path), "inode": inode, "digest": text_digest, "at_ns": at_ns}))
    except OSError:
        pass


def edited_as_judged(area: str, path: Path) -> bool:
    """Whether the file is, at the path it resolves to, the file a call was held to the area's list
    for: the same text, and either the inode it had, or a file made after that call was judged (the
    tool writes a new file and puts it in the old one's place), never one that was there before. A
    link is followed: a file a link leads to is judged where it is, and a link taken out and put
    back as a file of its own is another path. Where no call was judged yet there is nothing to look
    up, which is every look of a session that edited no file."""
    if not (STATE / "edited").is_dir():
        return False
    real = _resolved_file(path)
    try:
        kept = json.loads(_edited_file(area, real).read_text())
        if kept["area"] != area or kept["path"] != str(real):
            return False
        found = real.stat()
        if not stat.S_ISREG(found.st_mode) or (found.st_ino != kept["inode"] and _made_ns(found) < kept["at_ns"]):
            return False
        return digest(real.read_bytes()) == kept["digest"]
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _resolved_file(path: Path) -> Path:
    """The path a file resolves to: a link is followed, any other file is its name in the folder it is
    in, resolved once for all the files of that folder (a look at thousands of files asks for each)."""
    return resolved(path) if path.is_symlink() else _resolved_folder(path.parent) / path.name


@functools.cache
def _resolved_folder(folder: Path) -> Path:
    return resolved(folder)


def digest(data: bytes) -> str:
    """The hash of a file's bytes."""
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _made_ns(found: os.stat_result) -> int:
    """When the file was made (its birth time where the system keeps one, else its change time)."""
    birth = getattr(found, "st_birthtime", None)
    return int(birth * 1e9) if birth is not None else found.st_ctime_ns


def _edited_file(area: str, path: Path) -> Path:
    """The file that keeps what a call was judged for at a path in an area. It holds the area and the
    path too, so two that share a checksum only make the guard judge the other again."""
    return STATE / "edited" / f"{zlib.crc32(f'{area}:{path}'.encode()):08x}"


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


def keep_unlooked(session: str, area: str, files: list[tuple[Path, int]]) -> None:
    """Keep the files a look in the area did not reach, each with the change time it was found with,
    newest last, for the session's next marked call there. An empty list forgets those kept before."""
    record = _unlooked_file(session, area)
    try:
        if not files:
            record.unlink(missing_ok=True)
            return
        record.parent.mkdir(parents=True, exist_ok=True)
        _remove_stale(record.parent)
        record.write_text(json.dumps([session, area, [[str(path), ns] for path, ns in files[-UNLOOKED_KEPT:]]]))
    except OSError:
        pass


def take_unlooked(session: str, area: str) -> dict[Path, int | None]:
    """The files the session's earlier looks in the area did not reach, with the change time each was
    found with (None when kept without one), removed; empty when there are none."""
    record = _unlooked_file(session, area)
    try:
        kept_session, kept_area, files = json.loads(record.read_text())
        record.unlink(missing_ok=True)
        if (kept_session, kept_area) != (session, area):
            return {}
        if all(isinstance(item, str) for item in files):        # kept by a version that kept names alone
            return {Path(item): None for item in files}
        return {Path(path): int(ns) for path, ns in files}
    except (OSError, ValueError, TypeError):
        return {}


def _unlooked_file(session: str, area: str) -> Path:
    """The file that keeps the files not reached; it holds the session and the area too, as a checksum may be shared."""
    return STATE / "unlooked" / f"{zlib.crc32(f'{session}:{area}'.encode()):08x}"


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
