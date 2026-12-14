"""When the calls ran that the check after a call (area_after.py) did not look after, one line per call.

Called by area_after.py after each tool call: a call that left no mark is recorded here (`record`), and a
call that did leave one asks for the records (`load`) to tell what an earlier call put in an area's folder
from what a command left running put there between two calls. A library an unmarked call unpacked has the
change time of that call, inside the time it ran; what a command left running wrote after its own call
has ended has a change time in no recorded call. Reading and writing the session's file only.

The records of a session are one file beside its marks (`<session>.calls`), a line `<start> <end>` in
seconds for each call. A call whose duration Claude Code does not give is not recorded: its time is not
known, and a file it put there is told by the next call that looks, as it was before the records. The
file is kept to the last RECORDS_KEPT calls (a session of unmarked calls only never looks), and each look
drops the calls that the windows of the later looks cannot reach (`forget_before`).
"""

from __future__ import annotations

import bisect
import os
import time
from pathlib import Path

import call_changes  # noqa: E402

# A call is taken to have begun this much before its duration says, and to have ended as the hook
# runs. The duration is Claude Code's own clock and a file's change time is the file system's, so a
# call's own first file may be a little before the start the duration gives. It is kept short, for a file
# a command left running put there just before the call stays told. The variable that shortens the
# slack of the windows for the tests shortens it too.
PAD_S = min(call_changes.SLACK_S, 0.25)
# How many calls the file keeps, at most. A line is 30 bytes (two times of ten digits, a point and three
# digits, a space and a newline, up to the year 2286), so the file stays under 15 KB.
RECORDS_KEPT = int(os.environ.get("GUARD_UNMARKED_CALLS_KEPT", "500"))
LINE_BYTES = 30


def record(event: dict, session: str) -> None:
    """Keep that this call ran from so long before now until now. A call with no duration is not kept."""
    duration_ms = event.get("duration_ms")
    if isinstance(duration_ms, bool) or not isinstance(duration_ms, (int, float)):
        return
    ended = time.time()
    path = _file(session)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as opened:
            opened.write(f"{ended - duration_ms / 1000 - PAD_S:.3f} {ended:.3f}\n")
        if path.stat().st_size > RECORDS_KEPT * LINE_BYTES:
            _save(path, _read(path)[-RECORDS_KEPT:])
    except OSError:
        pass


def load(session: str, *, forget_before: float) -> call_changes.Within:
    """Whether a time falls in a call of the session that left no mark. The calls that ended before
    `forget_before` are dropped from the file: no later look reaches back to them."""
    path = _file(session)
    calls = _read(path)
    kept = [call for call in calls if call[1] >= forget_before]
    if len(kept) < len(calls):
        try:
            _save(path, kept)
        except OSError:
            pass
    return _within(kept)


def _within(calls: list[tuple[float, float]]) -> call_changes.Within:
    """The test of whether a time falls in one of the calls: they are put in order and the ones that
    overlap are joined, so a time is looked up in the call that began last before it."""
    joined: list[list[float]] = []
    for started, ended in sorted(calls):
        if joined and started <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], ended)
        else:
            joined.append([started, ended])
    starts = [started for started, _ in joined]

    def within(moment: float) -> bool:
        at = bisect.bisect_right(starts, moment) - 1
        return at >= 0 and moment <= joined[at][1]

    return within


def _read(path: Path) -> list[tuple[float, float]]:
    """The calls in the file, in the order written; a line that does not read is left out."""
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return []
    calls = []
    for line in lines:
        words = line.split()
        try:
            calls.append((float(words[0]), float(words[1])))
        except (IndexError, ValueError):
            continue
    return calls


def _save(path: Path, calls: list[tuple[float, float]]) -> None:
    """Write the calls as the file's whole content, by renaming a file written beside it."""
    scratch = path.with_name(f"{path.name}.{os.getpid()}")
    scratch.write_text("".join(f"{started:.3f} {ended:.3f}\n" for started, ended in calls))
    scratch.replace(path)


def _file(session: str) -> Path:
    return call_changes.STATE / f"{session}.calls"
