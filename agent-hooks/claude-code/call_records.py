"""When each session's calls ran and in which folder it works, for the check after a call (area_after.py).

Called by area_after.py after each tool call: every call is recorded when it has run (`record`), and a
call that left a mark asks for the records (`load`) to tell which of the files that changed in its
window are not its own writing, and which of those it names were changed while another session working in
the same area ran a call. A library an unmarked call of the session unpacked has the change time of that
call, inside the time it ran: it is left out. A file another session's call wrote in that session's work
folder has the change time of that call and lies in that folder: it is named, with a word that says so,
for the reader to judge whose it is. What a command left running wrote after its own call has ended has a
change time in no recorded call. Reading and writing the sessions' files only.

hand_after.py keeps a third thing of the calls it looks after: where each looked (`record_seen`, `seen_calls`),
in `<session>.seen`, a line `<start> <end> <the folders and files, as JSON>`, so that a file is taken as another
session's only where that session's call was.

The records of a session are two files beside its marks. `<session>.calls` has a line
`<start> <end> <m|u>` in seconds for each call, `m` when the call left a mark and `u` when it left none (a
line of two words is a call that left none). `<session>.work`
is the session's work folder (`GUARD_WORK_FOLDER`), one line, and is not there for a session that has
none. A call whose duration Claude Code does not give is not recorded: its time is not known, and a file
it put there is told by the next call that looks, as it was before the records. The file is kept to the
last RECORDS_KEPT calls: another session's window can reach back as far as that session's last look,
which this one cannot know, so a look drops none of them.
"""

from __future__ import annotations

import bisect
import json
import os
import time
from collections import namedtuple
from collections.abc import Callable
from pathlib import Path

import call_changes  # noqa: E402
import session_folder  # noqa: E402
from path_forms import holds, resolved  # noqa: E402

#: The calls of a session as the file keeps them: when each began, when it ended, whether it left a mark.
Calls = list[tuple[float, float, bool]]

# A call is taken to have begun this much before its duration says, and to have ended as the hook
# runs. The duration is Claude Code's own clock and a file's change time is the file system's, so a
# call's own first file may be a little before the start the duration gives. It is kept short, for a file
# a command left running put there just before the call stays told. The variable that shortens the
# slack of the windows for the tests shortens it too.
PAD_S = min(call_changes.SLACK_S, 0.25)
# How many calls the file keeps, at most. A line is 32 bytes (two times of ten digits, a point and three
# digits, a space, `m` or `u` and a newline, up to the year 2286), so the file stays under 16 KB.
RECORDS_KEPT = int(os.environ.get("GUARD_CALLS_KEPT", "500"))
LINE_BYTES = 32
# The size a line of `<session>.seen` is reckoned at: its times and a few paths. Past RECORDS_KEPT times this the
# file is cut back to its last RECORDS_KEPT lines.
SEEN_LINE_BYTES = 256


def record(event: dict, session: str, *, marked: bool) -> None:
    """Keep that this call ran from so long before now until now, and the session's work folder. A call
    with no duration is not kept."""
    _keep_work_folder(session)
    duration_ms = event.get("duration_ms")
    if isinstance(duration_ms, bool) or not isinstance(duration_ms, (int, float)):
        return
    ended = event.get("ended_at") or time.time()     # a check made again says when the call returned
    path = _file(session)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as opened:
            opened.write(f"{ended - duration_ms / 1000 - PAD_S:.3f} {ended:.3f} {'m' if marked else 'u'}\n")
        if path.stat().st_size > RECORDS_KEPT * LINE_BYTES:
            _save(path, _read(path)[-RECORDS_KEPT:])
    except OSError:
        pass


def record_seen(session: str, started: float, ended: float, places: list[str]) -> None:
    """Keep that a call of the session, looked after by hand_after.py, ran over this time and at these places."""
    path = call_changes.STATE / f"{session}.seen"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as opened:
            opened.write(f"{started:.3f} {ended:.3f} {json.dumps(places)}\n")
        if path.stat().st_size > RECORDS_KEPT * SEEN_LINE_BYTES:
            kept = path.read_text().splitlines()[-RECORDS_KEPT:]
            scratch = path.with_name(f"{path.name}.{os.getpid()}")
            scratch.write_text("".join(f"{line}\n" for line in kept))
            scratch.replace(path)
    except OSError:
        pass


def seen_calls(since: float) -> dict[str, list[tuple[float, float, str]]]:
    """(when it began, when it ended, its places as written) of each call `record_seen` kept that ended since
    `since`, by session. The places stay text: a caller reads them only of a call whose time matters to it."""
    found: dict[str, list[tuple[float, float, str]]] = {}
    try:
        entries = list(os.scandir(call_changes.STATE))
    except OSError:
        return found
    for entry in entries:
        if not entry.name.endswith(".seen"):
            continue
        try:
            if entry.stat().st_mtime < since:
                continue
            lines = Path(entry.path).read_text().splitlines()
        except OSError:
            continue
        calls = found.setdefault(entry.name[:-len(".seen")], [])
        for line in lines:
            words = line.split(" ", 2)
            try:
                started, ended = float(words[0]), float(words[1])
                if ended >= since:
                    calls.append((started, ended, words[2]))
            except (IndexError, ValueError):
                continue
    return found


def last_seen(session: str) -> str:
    """The places, as written, of the last call `record_seen` kept of the session, however long ago it ran;
    "[]" when it kept none."""
    try:
        lines = (call_changes.STATE / f"{session}.seen").read_text().splitlines()
        return lines[-1].split(" ", 2)[2]
    except (OSError, IndexError):
        return "[]"


#: What the records tell: whether a time falls in a call of the session that left no mark, and for a
#: boundary's folder, whether a file was changed while another session working in it ran a call.
CallTests = namedtuple("CallTests", ["earlier", "during_other_in"])


def load(session: str, *, since: float) -> CallTests:
    """The tests the records give. `earlier(moment)`: the time is in a call of the session that left no mark.
    `during_other_in(boundary)` is a test of a file's path: its change time is in no call of the session, and is
    in a call of another session that works in a folder that holds the file and lies in the boundary's folder or
    is it. A session that works above the boundary's folder (the agents' root, which holds many boundaries)
    writes anywhere in it, so its calls say nothing of a file there. Of the other sessions, those that
    recorded a call since `since` are read."""
    calls = _read(_file(session))
    own = _within(calls)
    others = _others(session, since - call_changes.SLACK_S)

    def during_other_in(boundary: Path) -> Callable[[Path], bool]:
        inside = [(folder, within) for folder, within in others if holds(boundary, folder)]

        def during_other(path: Path) -> bool:
            try:
                moment = path.stat().st_ctime
            except OSError:
                return False
            return not own(moment) and any(within(moment) and holds(folder, path) for folder, within in inside)

        return during_other

    return CallTests(_within([call for call in calls if not call[2]]), during_other_in)


def calls_of(session: str) -> call_changes.Within:
    """The test of whether a time falls in a call the records hold of the session, or in the SLACK_S before one: a
    hook slow to start takes the call to have ended, and so to have begun, later than it did."""
    return _within([(started - call_changes.SLACK_S, ended, marked)
                    for started, ended, marked in _read(_file(session))])


def _others(session: str, since: float) -> list[tuple[Path, call_changes.Within]]:
    """(the work folder, the test of whether a time falls in a call) of each other session that has a work
    folder and recorded a call since `since`."""
    found = []
    try:
        entries = list(os.scandir(call_changes.STATE))
    except OSError:
        return found
    for entry in entries:
        name = entry.name
        if not name.endswith(".calls") or name == _file(session).name:
            continue
        try:
            if entry.stat().st_mtime < since:
                continue
            folder = _work_folder_file(name[:-len(".calls")]).read_text().strip()
        except OSError:
            continue
        if folder:
            found.append((Path(folder), _within(_read(Path(entry.path)))))
    return found


def _keep_work_folder(session: str) -> None:
    """Keep the session's work folder in its file, and take the file away when the session has none."""
    value = session_folder.folder()
    folder = str(resolved(os.path.expanduser(os.path.expandvars(value)))) if value else ""
    path = _work_folder_file(session)
    try:
        if path.read_text().strip() == folder:
            return
    except OSError:
        pass
    try:
        if folder:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{folder}\n")
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def within_spans(spans: list[tuple[float, float]]) -> call_changes.Within:
    """The test of whether a time falls in one of the spans (start, end)."""
    return _within([(started, ended, False) for started, ended in spans])


def _within(calls: Calls) -> call_changes.Within:
    """The test of whether a time falls in one of the calls: they are put in order and the ones that
    overlap are joined, so a time is looked up in the call that began last before it."""
    joined: list[list[float]] = []
    for started, ended, _ in sorted(calls):
        if joined and started <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], ended)
        else:
            joined.append([started, ended])
    starts = [started for started, _ in joined]

    def within(moment: float) -> bool:
        at = bisect.bisect_right(starts, moment) - 1
        return at >= 0 and moment <= joined[at][1]

    return within


def _read(path: Path) -> Calls:
    """The calls in the file, in the order written; a line that does not read is left out."""
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return []
    calls = []
    for line in lines:
        words = line.split()
        try:
            calls.append((float(words[0]), float(words[1]), words[2:] == ["m"]))
        except (IndexError, ValueError):
            continue
    return calls


def _save(path: Path, calls: Calls) -> None:
    """Write the calls as the file's whole content, by renaming a file written beside it."""
    scratch = path.with_name(f"{path.name}.{os.getpid()}")
    scratch.write_text("".join(f"{started:.3f} {ended:.3f} {'m' if marked else 'u'}\n"
                               for started, ended, marked in calls))
    scratch.replace(path)


def _file(session: str) -> Path:
    return call_changes.STATE / f"{session}.calls"


def _work_folder_file(session: str) -> Path:
    return call_changes.STATE / f"{session}.work"
