"""What changed on disk during a tool call, for the checks that look at a call's files once it has run.

Called by handed.py (the files left for the operator) and area_after.py (the files a call's code
wrote into an area's folders), both run by Claude Code after each tool call. Reading the disk only:
what to do with a changed file is theirs to decide.

During the call means since the call began (its duration, given by Claude Code, back from now), or
since the last call of this session that the same check looked after ended, if that is earlier: a
command left running in the background writes after its own call has ended. Each check keeps its own
stamp (`<session>.<check>`), so a check that looks after every call does not move the start of one
that looks after some calls only, past what the background wrote in between.

A file changed when its content changed (`content_ns`, its modification time): the operator who opens
a file, renames it or gives it another mode has not written it. A check that must also see a file
renamed in, copied with its old modification time kept, or set back to an old one after it was
written asks for `change_ns` (its change time, which a program cannot set).

A check that looks back past its own call, to see what a command left running wrote after an earlier
call, asks for `arrived_since` too. What an unpacked archive leaves is a file whose modification time
is the archive's (old, or ahead of now) and whose change time is that of the call that unpacked it:
a call that left no mark and that no check looked after. Such a file is not changed in this call. So is
a file another session's call wrote in the folder that session works in: its change time is in that call.
The change time tells both from what a command left running put there between two calls (a copy that
keeps the old modification time, an archive unpacked in the background): that time is in no call, and the
file is told by the next call that looks. The calls are those of call_records.py, which tells a file by
its change time and its path, given as `left_out`.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402

STATE = guard_places.marks_folder()
# A file's modification time is kept to the second on some file systems, and the hook starts a
# little after the call ends: the call is taken to have begun this much earlier. The variable
# shortens it for the tests: a file's change time cannot be set back, so a file that changed
# before the call is one that is older than the call by more than this.
SLACK_S = float(os.environ.get("GUARD_CALL_SLACK_S", "2"))
# A call whose duration Claude Code does not give is taken to have run this long.
UNTIMED_CALL_S = 600.0
# The only folder `hidden=True` passes over: a repository's own store, which holds nobody's writing
# and is large.
REPOSITORY_STORE = ".git"

#: When a file changed, in ns, from its stat.
Stamp = Callable[[os.stat_result], int]
#: Whether a time falls in some calls (call_records.py).
Within = Callable[[float], bool]
#: Whether a file, given by its change time and its path, was put there by a call that is not the one that
#: looks (call_records.py).
LeftOut = Callable[[float, Path], bool]


class Tally:
    """How many files a walk has looked at."""

    files = 0


def content_ns(stat: os.stat_result) -> int:
    """When a file's content last changed, in ns: its modification time."""
    return stat.st_mtime_ns


def change_ns(stat: os.stat_result) -> int:
    """When a file last changed in any way, in ns: its modification time or its change time, the later.
    Opening, renaming or giving a file another mode moves the change time alone."""
    return max(stat.st_mtime_ns, stat.st_ctime_ns)


def changed_files(folders: list[Path], since: float, *, hidden: bool = False,
                  stamp: Stamp = content_ns) -> list[tuple[Path, int]]:
    """(file, its time in ns by `stamp`) of every file under the folders changed since `since`.
    Hidden folders and files are passed over, or with `hidden` only a repository's own store is."""
    found, _ = changed_files_within([(folder, True) for folder in folders], since, hidden=hidden, deadline=None,
                                    stamp=stamp)
    return found


def changed_files_within(places: list[tuple[Path, bool]], since: float, *, hidden: bool = False,
                         deadline: float | None, skipping: tuple[Path, ...] = (), stamp: Stamp = content_ns,
                         tally: Tally | None = None, arrived_since: float | None = None,
                         left_out: LeftOut | None = None) -> tuple[list[tuple[Path, int]], bool]:
    """(the changed files as changed_files gives them, whether every place was looked at in full).
    A place is (folder, deep): the files under the folder, or with `deep` False only those in it.
    A place another holds is looked at once. Nothing more is looked at once `time.monotonic()`
    passes `deadline`; None looks at everything. A folder of `skipping`, and what is under it, is
    not entered. The files looked at are counted into `tally`.

    With `arrived_since` (when the call itself began, later than `since`), a file is changed when its
    change time is from `arrived_since`; else, unless `left_out` says the call that put it there is not this
    one, when its modification time is from `since` until now (not ahead of it) or its change time is from
    `since`. The time a changed file is given back with is still the one `stamp` gives."""
    found = []
    ahead = time.time() + SLACK_S
    barred = {str(folder) for folder in skipping}
    for folder, deep in _outermost(places):
        if _barred(folder, barred):
            continue
        # the folders still to look into, the next one last: a folder's own files come before what is under it
        waiting = [str(folder)]
        while waiting:
            files, folders = _listed(waiting.pop(), hidden=hidden)
            for entry in files:
                if deadline is not None and time.monotonic() > deadline:
                    return found, False
                if tally is not None:
                    tally.files += 1
                try:
                    stat = entry.stat()
                except OSError:
                    continue
                if _changed(stat, entry.path, since, arrived_since, ahead, stamp, left_out):
                    found.append((Path(entry.path), stamp(stat)))
            if deep:
                waiting += [path for path in reversed(folders) if path not in barred]
    return found, True


def call_started(event: dict) -> float:
    """When this call itself began: its duration, given by Claude Code, back from now, and the slack."""
    duration_ms = event.get("duration_ms")
    return time.time() - (duration_ms / 1000 if isinstance(duration_ms, (int, float)) else UNTIMED_CALL_S) - SLACK_S


def call_began(event: dict, session: str, *, check: str) -> float:
    """When this call began, or the session's last call that `check` (`handed`, `area`) looked after
    ended if that is earlier; that check's last call is then taken to end now."""
    now = time.time()
    began = call_started(event)
    stamp = STATE / f"{session}.{check}"
    try:
        began = min(began, float(stamp.read_text()) - SLACK_S)
    except (OSError, ValueError):
        pass
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(f"{now}\n")
    except OSError:
        pass
    return began


def _changed(stat: os.stat_result, path: str, since: float, arrived_since: float | None, ahead: float, stamp: Stamp,
             left_out: LeftOut | None) -> bool:
    """Whether a file with this stat is changed in the window; see changed_files_within."""
    if arrived_since is None:
        return stamp(stat) / 1e9 >= since
    if stat.st_ctime >= arrived_since:
        return True
    # asked only of a file the window holds: nearly every file of a large folder is older than it
    if not (since <= stat.st_mtime <= ahead or stat.st_ctime >= since):
        return False
    return left_out is None or not left_out(stat.st_ctime, Path(path))


def _listed(folder: str, *, hidden: bool) -> tuple[list[os.DirEntry[str]], list[str]]:
    """(the files in the folder, the folders in it to look into); hidden ones are left out unless
    `hidden`, and a repository's own store always. A link to a folder is in neither: it is not
    followed. A folder that cannot be listed holds nothing.

    The entries of `os.scandir` are used as they are: building a path object for every file of a large
    folder takes as long as looking at it."""
    files: list[os.DirEntry[str]] = []
    folders: list[str] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith(".") and not hidden:
                    continue
                try:
                    is_folder = entry.is_dir()
                except OSError:
                    is_folder = False
                if not is_folder:
                    files.append(entry)
                elif entry.name != REPOSITORY_STORE and not entry.is_symlink():
                    folders.append(entry.path)
    except OSError:
        pass
    return files, folders


def _barred(folder: Path, barred: set[str]) -> bool:
    return str(folder) in barred or any(str(parent) in barred for parent in folder.parents)


def _outermost(places: list[tuple[Path, bool]]) -> list[tuple[Path, bool]]:
    """The places no other holds: a folder looked at deep holds what is under it, and the same
    folder looked at deep and not deep is deep."""
    deep = {folder for folder, is_deep in places if is_deep}
    kept = {folder: folder in deep for folder, _ in places}
    return sorted((folder, is_deep) for folder, is_deep in kept.items()
                  if not any(other in folder.parents for other in deep))
