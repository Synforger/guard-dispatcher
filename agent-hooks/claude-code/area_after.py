"""Files that changed in an area's folders during a call, held to that area's word list once the call has run.

Called by handed.py after each tool call. A command that runs code (a script from a file, `python3 -c`,
a heredoc) writes what the code makes of what it reads, and none of that is in the command line:
area-guard.py can judge the words the line and the code hold before the call (area_words_refusal),
not the text a script builds from the agent's notes. The same holds for a copy of a file
(`cat notes > file`, `cp`, `tee`). So when it let such a call through it left a mark
(area_marks.leave) naming the area and the places in its folder the call may write into: the folder
a path names (in full), the folder of a file it names (all that is under it for code, only the files
in it for a copy), or, for code that does not say where it writes (or that was not read), the
session's work folder (in full). A folder inside the area that the session may not read (an area of
its own) is never looked at, and none of its files is named. Here, for a call with a mark only, every
file in those places that changed during the call (call_changes) is read for the words of the area's
own list (`<area>.txt`, the words that area's readers must not meet), and the agent is told which
files hold such words and in which list. The words themselves are not printed. The files stay where they are:
the guard only observes, and the agent rewrites or removes them.

Looking takes at most WALK_LIMIT_S. A folder too large to look at in that time is not called clean:
the agent is told that not all of it was looked at. What a command left running writes after its
call has ended is seen by the next call that looks at the same place.

A file in an agent's own folder (`<platform root>/agents/`) is the agent's notes and is not held to
the list, as before a write. Each change of a file is judged once per area (area_marks).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import call_changes  # noqa: E402
import guard_places  # noqa: E402
from area_marks import AreaMark, UNNAMED_CALL, judged_before, remember, take  # noqa: E402

ANON_SCAN = Path(__file__).resolve().parents[2] / "scanners/words/anon-scan.sh"
SCAN_TIMEOUT_S = 60
# The names of the files one scan is given ride in an environment variable, which the system holds to
# about a megabyte together with the rest of the environment.
SCAN_BATCH_CHARS = 100_000
SHOWN_FILES = 8
# How long the places of a call's marks may be looked at. The variable shortens it for the tests.
WALK_LIMIT_S = float(os.environ.get("GUARD_AREA_WALK_LIMIT_S", "2"))


def reasons(event: dict, session: str, began: Callable[[], float]) -> list[str]:
    """What to tell the agent about the files that changed in an area's folders during this call: one
    paragraph per area that holds a word of its list, or whose places were too large to look at in
    full. Empty when the call left no mark, wrote nothing there, or wrote nothing that carries such a
    word."""
    marks = take(session, event.get("tool_use_id") or UNNAMED_CALL)
    if not marks or not ANON_SCAN.is_file():
        return []
    since = began()
    deadline = time.monotonic() + WALK_LIMIT_S
    paragraphs = []
    for mark in marks:
        changed, complete = call_changes.changed_files_within(
            mark.walks, since, hidden=True, deadline=deadline, skipping=mark.skips)
        if paragraph := _judged(mark, changed, complete):
            paragraphs.append(paragraph)
    return paragraphs


def _judged(mark: AreaMark, changed: list[tuple[Path, int]], complete: bool) -> str | None:
    """Why the files of `changed` in the mark's places may not stay there (and that not all of them
    were looked at, when `complete` is False), or None."""
    agents = guard_places.agents_folder()
    mine = {path: changed_ns for path, changed_ns in changed
            if _in_places(path, mark) and not (agents is not None and agents in path.parents)
            and not judged_before(mark.area, path, changed_ns)}
    counts, unread = _scan(mark, list(mine)) if mine else ({}, set())
    for path, changed_ns in mine.items():
        if path not in unread:
            remember(mark.area, path, changed_ns)
    name = Path(mark.words).name
    lines = [f"{path}: {count} place{'s' if count > 1 else ''} hold a word of {name}"
             for path, count in counts.items()]
    lines += [f"{path}: could not be read for {name}, so it is not known to be clean" for path in unread]
    shown = lines[:SHOWN_FILES] + ([f"... and {len(lines) - SHOWN_FILES} more"] if len(lines) > SHOWN_FILES else [])
    found = (f"area-guard: during this call files changed in {mark.folder}, in {mark.area}, and hold a word "
             f"{mark.area}'s readers must not meet ({name}); this call may have written them, or another hand "
             f"changed them at the same time. The file stays where it is until it "
             f"is rewritten or removed:" + "".join(f"\n  {line}" for line in shown)) if lines else ""
    cut = (f"area-guard: this call may have changed files in {mark.folder}, in {mark.area}, but looking at "
           f"what changed there took longer than {WALK_LIMIT_S:g}s and was cut off: not all of it was held to "
           f"{name}. Check the files it wrote there yourself, or write fewer files into a smaller folder."
           ) if not complete else ""
    return "\n".join(part for part in (found, cut) if part) or None


def _in_places(path: Path, mark: AreaMark) -> bool:
    """Whether the file is in one of the mark's places (under a folder looked at in full, or in a folder
    looked at for the files in it) and in no folder the session may not read."""
    return any(path.parent == folder or (deep and folder in path.parents) for folder, deep in mark.walks) \
        and not any(skipped in path.parents for skipped in mark.skips)


def _scan(mark: AreaMark, files: list[Path]) -> tuple[dict[Path, int], set[Path]]:
    """(how many places of each file hold a word of the list, the files that could not be read)."""
    hits: dict[Path, int] = {}
    unread: set[Path] = set()
    for batch in _batches(files):
        found, missed = _scan_batch(mark, batch)
        hits.update(found)
        unread |= missed
    return hits, unread


def _batches(files: list[Path]) -> list[list[Path]]:
    """The files in groups whose names fit one scan's environment variable."""
    batches: list[list[Path]] = [[]]
    size = 0
    for path in files:
        if size and size + len(str(path)) > SCAN_BATCH_CHARS:
            batches.append([])
            size = 0
        batches[-1].append(path)
        size += len(str(path)) + 1
    return batches


def _scan_batch(mark: AreaMark, files: list[Path]) -> tuple[dict[Path, int], set[Path]]:
    try:
        r = subprocess.run(["bash", str(ANON_SCAN)], capture_output=True, text=True, timeout=SCAN_TIMEOUT_S,
                           env={**os.environ, "ANON_WORDS_FILE": mark.words, "ANON_SHOW_MATCH": "1",
                                "ANON_SCAN_PATHS": "\n".join(map(str, files))})
    except (OSError, subprocess.TimeoutExpired):
        return {}, set(files)
    if r.returncode == 0:
        return {}, set()
    named = {str(path): path for path in files}
    hits = _counted(r.stdout, named)
    unread = {path for line in r.stderr.splitlines() if "NOT scanned" in line
              and (path := _named_by(line, named)) is not None}
    # a scan that failed and says no file: it judged none of them
    return hits, unread or (set() if hits else set(files))


def _named_by(line: str, named: dict[str, Path]) -> Path | None:
    """The file a scan's line starts with (`<file>:<place>:<text>`; a file's name may hold a colon)."""
    for at, character in enumerate(line):
        if character == ":" and line[:at] in named:
            return named[line[:at]]
    return None


def _counted(output: str, named: dict[str, Path]) -> dict[Path, int]:
    """How many lines of the scan's output start with each file."""
    counts: dict[Path, int] = {}
    for line in output.splitlines():
        if (path := _named_by(line, named)) is not None:
            counts[path] = counts.get(path, 0) + 1
    return counts
