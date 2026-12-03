"""What changed on disk during a tool call, for the checks that look at a call's files once it has run.

Called by handed.py (the files left for the operator) and area_after.py (the files a call's code
wrote into an area's folders), both run by Claude Code after each tool call. Reading the disk only:
what to do with a changed file is theirs to decide.

During the call means since the call began (its duration, given by Claude Code, back from now), or
since this session's last call ended if that is earlier: a command left running in the background
writes after its own call has ended.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402

STATE = guard_places.marks_folder()
# A file's modification time is kept to the second on some file systems, and the hook starts a
# little after the call ends: the call is taken to have begun this much earlier.
SLACK_S = 2.0
# A call whose duration Claude Code does not give is taken to have run this long.
UNTIMED_CALL_S = 600.0
# The only folder `changed_files(..., hidden=True)` passes over: a repository's own store, which
# holds nobody's writing and is large.
REPOSITORY_STORE = ".git"


def changed_files(folders: list[Path], since: float, *, hidden: bool = False) -> list[tuple[Path, int]]:
    """(file, modification time in ns) of every file under the folders changed since `since`.
    Hidden folders and files are passed over, or with `hidden` only a repository's own store is."""
    found = []
    for folder in folders:
        for here, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d != REPOSITORY_STORE and (hidden or not d.startswith("."))]
            for name in files:
                if name.startswith(".") and not hidden:
                    continue
                path = Path(here) / name
                try:
                    stat = path.stat()
                except OSError:
                    continue
                if stat.st_mtime >= since:
                    found.append((path, stat.st_mtime_ns))
    return found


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
