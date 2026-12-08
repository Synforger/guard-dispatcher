"""What changed on disk during a tool call, for the checks that look at a call's files once it has run.

Called by handed.py (the files left for the operator) and area_after.py (the files a call's code
wrote into an area's folders), both run by Claude Code after each tool call. Reading the disk only:
what to do with a changed file is theirs to decide.

During the call means since the call began (its duration, given by Claude Code, back from now), or
since this session's last call ended if that is earlier: a command left running in the
background writes after its own call has ended.

A file changed when its content changed (`content_ns`, its modification time): the operator who opens
a file, renames it or gives it another mode has not written it. A check that must also see a file
renamed in, copied with its old modification time kept, or set back to an old one after it was
written asks for `change_ns` (its change time, which a program cannot set).

A file a file tool (Edit, Write) wrote is not the change of the calls after it while it stays as
that tool left it: the tool's text was judged before it was written, and the session's last call may
have ended before that tool's call began. handed.py keeps such a file with its `change_ns` once the
tool's call has run (`remember_tool_write`), and a check asks which of its changed files are still
so (`unchanged_tool_writes`). A file changed after the tool wrote it is a change like any other, one
whose modification time was set back to the tool's too; a file only given another mode or attribute
since is counted as well.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402
from path_forms import composed, resolved  # noqa: E402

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
# How many files a session's file tools wrote are kept, at most: those written last.
TOOL_WRITES_KEPT = 2_000

#: When a file changed, in ns, from its stat.
Stamp = Callable[[os.stat_result], int]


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
                         deadline: float | None, skipping: tuple[Path, ...] = (), stamp: Stamp = content_ns
                         ) -> tuple[list[tuple[Path, int]], bool]:
    """(the changed files as changed_files gives them, whether every place was looked at in full).
    A place is (folder, deep): the files under the folder, or with `deep` False only those in it.
    A place another holds is looked at once. Nothing more is looked at once `time.monotonic()`
    passes `deadline`; None looks at everything. A folder of `skipping`, and what is under it, is
    not entered."""
    found = []
    barred = {str(folder) for folder in skipping}
    for folder, deep in _outermost(places):
        if _barred(folder, barred):
            continue
        for here, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if deep and d != REPOSITORY_STORE and (hidden or not d.startswith("."))
                       and os.path.join(here, d) not in barred]
            for name in files:
                if deadline is not None and time.monotonic() > deadline:
                    return found, False
                if name.startswith(".") and not hidden:
                    continue
                path = Path(here) / name
                try:
                    stat = path.stat()
                except OSError:
                    continue
                if stamp(stat) / 1e9 >= since:
                    found.append((path, stamp(stat)))
    return found, True


def call_began(event: dict, session: str) -> float:
    """When this call began, or this session's last call ended if that is earlier; the session's
    last call is then taken to end now."""
    now = time.time()
    duration_ms = event.get("duration_ms")
    began = now - (duration_ms / 1000 if isinstance(duration_ms, (int, float)) else UNTIMED_CALL_S) - SLACK_S
    stamp = STATE / f"{session}.handed"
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


def remember_tool_write(session: str, path: Path) -> None:
    """Keep that a file tool of the session wrote the file as it is now (its `change_ns`). A file that
    is not there is not kept."""
    try:
        stamp = change_ns(path.stat())
    except OSError:
        return
    record = _tool_writes_file(session)
    writes = _tool_writes(record)
    writes[str(resolved(path))] = stamp
    kept = dict(sorted(writes.items(), key=lambda item: item[1])[-TOOL_WRITES_KEPT:])
    part = record.with_name(f"{record.name}.{os.getpid()}")
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        part.write_text(json.dumps(kept))
        os.replace(part, record)
    except OSError:
        pass


def unchanged_tool_writes(session: str, paths: Iterable[Path]) -> set[Path]:
    """The files of `paths` a file tool of the session wrote that have not changed since (their
    `change_ns` is the one kept)."""
    writes = _tool_writes(_tool_writes_file(session))
    if not writes:
        return set()
    # only a file named as one the tools wrote is resolved: a link under another name stays a change
    names = {Path(written).name for written in writes}
    found = set()
    for path in paths:
        if composed(path.name).name not in names or (stamp := writes.get(str(resolved(path)))) is None:
            continue
        try:
            if change_ns(path.stat()) == stamp:
                found.add(path)
        except OSError:
            continue
    return found


def _tool_writes_file(session: str) -> Path:
    return STATE / f"{session}.tool-writes"


def _tool_writes(record: Path) -> dict[str, int]:
    """{file: its `change_ns` when a file tool wrote it} of the record, or empty when it cannot be read."""
    try:
        writes = json.loads(record.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(writes, dict):
        return {}
    return {path: stamp for path, stamp in writes.items() if isinstance(stamp, int)}


def _barred(folder: Path, barred: set[str]) -> bool:
    return str(folder) in barred or any(str(parent) in barred for parent in folder.parents)


def _outermost(places: list[tuple[Path, bool]]) -> list[tuple[Path, bool]]:
    """The places no other holds: a folder looked at deep holds what is under it, and the same
    folder looked at deep and not deep is deep."""
    deep = {folder for folder, is_deep in places if is_deep}
    kept = {folder: folder in deep for folder, _ in places}
    return sorted((folder, is_deep) for folder, is_deep in kept.items()
                  if not any(other in folder.parents for other in deep))
