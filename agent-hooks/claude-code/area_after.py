"""Files a call's code wrote into an area's folders, held to that area's word list once the call has run.

Called by handed.py after each tool call. A command that runs code (a script from a file, `python3 -c`,
a heredoc) writes what the code makes of what it reads, and none of that is in the command line:
area-guard.py can judge the words the line and the code hold before the call (area_words_refusal),
not the text a script builds from the agent's notes. So when it let such a call through it left a mark
(area_marks.leave) naming the areas whose folders the code may write into. Here, for a call with a mark
only, every file under those folders that changed during the call (call_changes) is read for the
words of the area's own list (`<area>.txt`, the words that area's readers must not meet), and the
agent is told which files hold such words and in which list. The words themselves are not printed.
The files stay where they are: the guard only observes, and the agent rewrites or removes them.

A file in an agent's own folder (`<platform root>/agents/`) is the agent's notes and is not held to
the list, as before a write. Each change of a file is judged once per area (area_marks).
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import call_changes  # noqa: E402
import guard_places  # noqa: E402
from area_marks import AreaMark, UNNAMED_CALL, judged_before, remember, take  # noqa: E402

ANON_SCAN = Path(__file__).resolve().parents[2] / "scanners/words/anon-scan.sh"
SCAN_TIMEOUT_S = 60
SHOWN_FILES = 8


def reasons(event: dict, session: str, began: Callable[[], float]) -> list[str]:
    """What to tell the agent about the files this call's code wrote into an area's folders: one
    paragraph per area that holds a word of its list. Empty when the call left no mark, wrote
    nothing there, or wrote nothing that carries such a word."""
    marks = take(session, event.get("tool_use_id") or UNNAMED_CALL)
    if not marks or not ANON_SCAN.is_file():
        return []
    changed = call_changes.changed_files(_outermost([Path(mark.folder) for mark in marks]), began(), hidden=True)
    return [paragraph for mark in marks if (paragraph := _judged(mark, changed))]


def _judged(mark: AreaMark, changed: list[tuple[Path, int]]) -> str | None:
    """Why the files of `changed` under the mark's folder may not stay there, or None."""
    folder = Path(mark.folder)
    agents = guard_places.agents_folder()
    mine = {path: mtime_ns for path, mtime_ns in changed
            if (folder in path.parents) and not (agents is not None and (agents in path.parents))
            and not judged_before(mark.area, path, mtime_ns)}
    if not mine:
        return None
    counts, unread = _scan(mark, list(mine))
    for path, mtime_ns in mine.items():
        if path not in unread:
            remember(mark.area, path, mtime_ns)
    lines = [f"{path}: {count} place{'s' if count > 1 else ''} hold a word of {Path(mark.words).name}"
             for path, count in counts.items()]
    lines += [f"{path}: could not be read for {Path(mark.words).name}, so it is not known to be clean"
              for path in unread]
    if not lines:
        return None
    shown = lines[:SHOWN_FILES] + ([f"... and {len(lines) - SHOWN_FILES} more"] if len(lines) > SHOWN_FILES else [])
    return (f"area-guard: code this call ran wrote into {mark.folder}, in {mark.area}, text that holds a word "
            f"{mark.area}'s readers must not meet ({Path(mark.words).name}). The file stays where it is until it "
            f"is rewritten or removed:" + "".join(f"\n  {line}" for line in shown))


def _scan(mark: AreaMark, files: list[Path]) -> tuple[dict[Path, int], set[Path]]:
    """(how many places of each file hold a word of the list, the files that could not be read)."""
    try:
        r = subprocess.run(["bash", str(ANON_SCAN)], capture_output=True, text=True, timeout=SCAN_TIMEOUT_S,
                           env={**os.environ, "ANON_WORDS_FILE": mark.words, "ANON_SHOW_MATCH": "1",
                                "ANON_SCAN_PATHS": "\n".join(map(str, files))})
    except (OSError, subprocess.TimeoutExpired):
        return {}, set(files)
    if r.returncode == 0:
        return {}, set()
    counts = {path: sum(line.startswith(f"{path}:") for line in r.stdout.splitlines()) for path in files}
    unread = {path for path in files if any(line.startswith(f"{path}:") and "NOT scanned" in line
                                            for line in r.stderr.splitlines())}
    hits = {path: count for path, count in counts.items() if count}
    # a scan that failed and says no file: it judged none of them
    return hits, unread or (set() if hits else set(files))


def _outermost(folders: list[Path]) -> list[Path]:
    """The folders no other of them holds, so a folder inside another is walked once."""
    return sorted({folder for folder in folders if not any(other in folder.parents for other in folders)})
