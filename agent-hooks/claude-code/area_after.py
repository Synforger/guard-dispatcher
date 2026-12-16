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
files hold such words and in which list. The words themselves are not printed. A file that is gone when the scan comes to read it is not told, and
not counted among those that could not be read. The files stay where they are:
the guard only observes, and the agent rewrites or removes them.

Looking takes at most CHECK_LIMIT_S, the walk of the folders at most WALK_LIMIT_S of it. A call with
marks for more than one area has the places of each walked for WALK_LIMIT_S of their own, so that one
large folder does not leave the next unwalked, and the time of each walk after the first is added to
CHECK_LIMIT_S. A folder too large to look at in that time is not called clean: the agent is told that
not all of it was looked at (how many files were looked at, how many of them had changed and were held
to the list, and where the rest is). Where nothing was found in what was looked at, that is a note and
not an error: there is nothing to rewrite, and an error would read like a word that was found. That a
look was cut off is told once to a session for the same places (area_marks.cut_off_told): the next
call there would only say it again. What a command left running writes after its call has ended is
seen by the next call that looks at the same place: the start of the look is this check's own
(call_changes), which the calls it does not look after do not move. The files those calls put in the folders
are not this call's: every call of every session is recorded when it has run, with the session's work
folder (call_records), and a file whose change time is in a call of this session that left no mark (a
library unpacked by it, whatever modification time the archive gave) is left out. A file named in the
notice whose change time is in no call of this session but in a call of another session that works in a
folder that holds the file and lies in the folder of the area looked at (a session that works above it writes
anywhere in it, so its calls say nothing of a file there) is told with a word that says it was changed while
another session working in the area ran a call: nothing is left out for it and the number of files named does
not change. One a command left running put there between two calls is told as before.

A file in an agent's own folder (`<platform root>/agents/`) is the agent's notes and is not held to
the list, as before a write: those folders are not walked. Each change of a file is judged once per
area (area_marks).

A binary file of BIG_FILE_BYTES or more whose first bytes name a form that keeps no text in it as it
is (UNREADABLE_FORMS: a video, a sound, an image, a compressed stream; also a NumPy array whose dtype is
a number) is left out before anything is counted or scanned: reading it took the whole look, and the
files of text the same call wrote were left unlooked at. A big binary file of any other form (a tar
archive, a database, a zip, a PDF, an HDF5 file, a NumPy array of strings or objects: each keeps text
in it) is held to the list, but after the files of text and the small files of the call, and alone in
its scan, so that those are looked at first; a file it leaves unlooked at is counted in the notice that
the look was cut off. A file of text is held to the list at any size.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import call_changes  # noqa: E402
import call_records  # noqa: E402
import guard_places  # noqa: E402
from area_marks import (AreaMark, UNNAMED_CALL, cut_off_told, judged_before, keep_unlooked, remember,  # noqa: E402
                        remember_cut_off, take, take_unlooked)
from path_forms import holds, holds_below, resolved  # noqa: E402

ANON_SCAN = Path(__file__).resolve().parents[2] / "scanners/words/anon-scan.sh"
# The names of the files one scan is given ride in an environment variable, which the system holds to
# about a megabyte together with the rest of the environment.
SCAN_BATCH_CHARS = 100_000
# What the scan prints on stderr, with exit code 2, when it was given paths and none of them was a file.
NOTHING_SCANNED = "anon-scan: nothing scanned"
# One scan starts a process and loads the word list (about 0.1 s) and then reads each file (about
# 4.5 ms: 2,000 small files took 9.2 s). A batch this size takes under half a second, so a look that
# runs out of time wastes at most that much of work in the batch it stops in.
SCAN_BATCH_FILES = 100
SHOWN_FILES = 8
# What a file's line says of a file changed while another session working in the area ran a call.
OTHER_SESSION_NOTE = "changed while another session working in this area ran a call"
# How long the places of one mark may be walked, and how long the whole look (the walk and the scan
# of what it found) may take, not counting the walks of a call's further marks. The agent waits for the
# look after every call that left a mark, so it is kept short: 2 s for the walk (46,000 files take
# 0.2 s, so only a far larger folder reaches it) and 2 s more for the scan, which holds some 400
# files. A call returns within about 0.3 s of the whole limit (the hook's start and the last scan's
# stop). The variables shorten them for the tests.
WALK_LIMIT_S = float(os.environ.get("GUARD_AREA_WALK_LIMIT_S", "2"))
CHECK_LIMIT_S = float(os.environ.get("GUARD_AREA_CHECK_LIMIT_S", "4"))
# A file this large or larger is a big one. The scan reads a binary file at some 13 MB/s (64 MB of random
# bytes took 4.9 s on a machine at a load of 25 on 8 cores), so a call that writes a few hundred
# megabytes used the whole look on one file and left the files of text after it unlooked at. 8 MiB is
# 0.6 s of that, under a sixth of the look: a binary file below it is read as before (a path or a name
# a build wrote into it is a run of text in it); a text file is read at any size.
BIG_FILE_BYTES = 8 << 20
# Whether a big file is binary is git's own test (and the one scanners/words/_internal/scan_files.pl
# makes): a NUL in its first BINARY_PROBE_BYTES.
BINARY_PROBE_BYTES = 8000
# The forms of a big file that keep no text in it as it is, from its first bytes: each is (the
# bytes at an offset it holds, ...) and the name of the form. A word of the list is not in them as
# the agent wrote it, so a big file of one is not read. A tar archive, a SQLite database, a zip, a PDF,
# a pickle and an HDF5 file are not here: the text put in one stays in it as it is, and the scan reads
# it. A NumPy array is told by its dtype (NUMPY_MAGIC, NUMERIC_DTYPE), not by its first bytes.
NUMPY_MAGIC = b"\x93NUMPY"
# A NumPy array keeps no text in it as it is when its dtype is a number: `descr` in the ASCII header at
# its start is a byte order (`<`, `>`, `|`, or none) and a kind of number (`f` float, `i` and `u`
# integer, `b` bool, `c` complex) and a width (`<f8`). A dtype `S` or `U` keeps its text, and `O`
# is a pickle; a dtype made of fields (`descr` is a list) or any other kind is read.
NUMERIC_DTYPE = re.compile(rb"'descr':\s*'[<>|=]?[fiubc]\d+'")
UNREADABLE_FORMS: tuple[tuple[tuple[tuple[int, bytes], ...], str], ...] = (
    (((4, b"ftyp"),), "ISO base media: MP4, MOV, M4A, HEIC"),
    (((0, b"\x1a\x45\xdf\xa3"),), "Matroska, WebM"),
    (((0, b"RIFF"), (8, b"AVI ")), "AVI"),
    (((0, b"RIFF"), (8, b"WAVE")), "WAVE"),
    (((0, b"RIFF"), (8, b"WEBP")), "WebP"),
    (((0, b"ID3"),), "MP3 with a tag"),
    (((0, b"fLaC"),), "FLAC"),
    (((0, b"\x89PNG\r\n\x1a\n"),), "PNG"),
    (((0, b"\xff\xd8\xff"),), "JPEG"),
    (((0, b"GIF87a"),), "GIF"),
    (((0, b"GIF89a"),), "GIF"),
    (((0, b"II*\0"),), "TIFF, little endian"),
    (((0, b"MM\0*"),), "TIFF, big endian"),
    (((0, b"\x1f\x8b"),), "gzip"),
    (((0, b"\xfd7zXZ\0"),), "xz"),
    (((0, b"\x28\xb5\x2f\xfd"),), "Zstandard"),
    (((0, b"BZh"),), "bzip2"),
)


def reasons(event: dict, session: str, began: Callable[[], float]) -> tuple[list[str], list[str]]:
    """What to tell the agent about the files that changed in an area's folders during this call: (what
    it has to act on, one paragraph per area where a file holds a word of its list or could not be
    read; the notes, one per area whose places were too large to look at in full and where nothing was
    found). Both are empty when the call left no mark, wrote nothing there, or wrote nothing that
    carries such a word."""
    marks = take(session, event.get("tool_use_id") or UNNAMED_CALL)
    call_records.record(event, session, marked=bool(marks))
    if not marks:
        return [], []
    if not ANON_SCAN.is_file():
        return [], []
    since = began()
    records = call_records.load(session, since=since)
    check_deadline = time.monotonic() + CHECK_LIMIT_S
    agents = guard_places.agents_folder()
    unwalked = (agents,) if agents is not None else ()
    refused, notes = [], []
    for at, mark in enumerate(marks):
        tally = call_changes.Tally()
        walk_started = time.monotonic()
        changed, walked = call_changes.changed_files_within(
            mark.walks, since, hidden=True, deadline=walk_started + WALK_LIMIT_S, skipping=mark.skips + unwalked,
            stamp=call_changes.change_ns, tally=tally, arrived_since=call_changes.call_started(event),
            earlier_calls=records.earlier)
        if at:
            check_deadline += time.monotonic() - walk_started
        found, cut = _judged(session, mark, changed, walked, tally.files, check_deadline,
                             records.during_other_in(resolved(mark.folder)))
        if found:
            refused.append("\n".join(part for part in (found, cut) if part))
        elif cut:
            notes.append(f"{cut}\nNothing found in what was looked at holds such a word: this is a note, not a finding.")
    return refused, notes


def _judged(session: str, mark: AreaMark, changed: list[tuple[Path, int]], walked: bool, seen_count: int,
            deadline: float, during_other: Callable[[Path], bool]) -> tuple[str, str]:
    """(why the files of `changed` in the mark's places may not stay there; that not all of them
    were looked at: the walk did not reach them all, `walked` False after `seen_count` files, or
    `time.monotonic()` passed `deadline` before the changed ones were all held to the list). Each is
    empty when there is nothing of it to say. A file `during_other` says was changed while another session
    working in the area ran a call is told with a word that says so."""
    agents = guard_places.agents_folder()
    carried, unchanged = _carried(session, mark, agents)
    # A file an earlier look left that has not changed since is that call's, though it changed close
    # enough to this call's start to fall in its window; one that has changed since is this call's when
    # its walk found it, and stays carried when it did not.
    mine = {path: changed_ns for path, changed_ns in changed
            if _in_places(path, mark) and path not in unchanged and not judged_before(mark.area, path, changed_ns)}
    # A big file of a form that keeps no text in it as it is is not held to the list: it counts as judged
    # (each change once) and is in none of the numbers of a cut-off notice. A big binary file of another
    # form is held to it last.
    heavy: set[Path] = set()
    for path, changed_ns in {**carried, **mine}.items():
        weight = _weight(path)
        if weight == _UNREADABLE:
            remember(mark.area, path, changed_ns)
            mine.pop(path, None)
            carried.pop(path, None)
        elif weight == _HEAVY:
            heavy.add(path)
    counts, unread, left = (_scan(mark, _in_order(mark, mine, carried, heavy), deadline, heavy)
                            if mine or carried else ({}, set(), set()))
    every = {**carried, **mine}
    for path, changed_ns in every.items():
        if path not in unread and path not in left:
            remember(mark.area, path, changed_ns)
    keep_unlooked(session, mark.area, [(path, every[path]) for path in [*carried, *sorted(mine, key=mine.__getitem__)]
                                       if path in left])
    name = Path(mark.words).name
    lines = [f"{path}: {count} place{'s' if count > 1 else ''} hold a word of {name}{_noted(path, during_other)}"
             for path, count in counts.items()]
    lines += [f"{path}: could not be read for {name}, so it is not known to be clean{_noted(path, during_other)}"
              for path in unread]
    shown = lines[:SHOWN_FILES] + ([f"... and {len(lines) - SHOWN_FILES} more"] if len(lines) > SHOWN_FILES else [])
    found = (f"area-guard: during this call files changed in {mark.folder}, in {mark.area}, and hold a word "
             f"{mark.area}'s readers must not meet ({name}); this call may have written them, or another hand "
             f"changed them at the same time. The file stays where it is until it "
             f"is rewritten or removed:" + "".join(f"\n  {line}" for line in shown)) if lines else ""
    # A walk cut off says the same of the same places at every call, so a session is told it once; a scan
    # cut off before this call's own files were all held is told at every call it happens in. The files an
    # earlier look left are held quietly in the time that remains: a word found in one is told, and
    # running out of time before them is not.
    cut = ""
    own_left = [path for path in mine if path in left]
    if own_left:
        cut = _cut_off_notice(mark, name, walked=walked, seen_count=seen_count, found_count=len(mine), left=own_left)
    elif not walked and not cut_off_told(session, mark):
        remember_cut_off(session, mark)
        cut = _cut_off_notice(mark, name, walked=walked, seen_count=seen_count, found_count=len(mine), left=[])
    return found, cut


def _noted(path: Path, during_other: Callable[[Path], bool]) -> str:
    """The word added to the line of a file that was changed while another session working in the area ran a
    call: its writer may be that session. The session and its folder are not named."""
    return f" ({OTHER_SESSION_NOTE})" if during_other(path) else ""


_UNREADABLE, _HEAVY, _LIGHT = "unreadable", "heavy", "light"


def _weight(path: Path) -> str:
    """`_UNREADABLE` for a binary file of BIG_FILE_BYTES or more whose first bytes name a form of
    UNREADABLE_FORMS, `_HEAVY` for another big binary file, `_LIGHT` for every other file (a text file of
    any size, a file below BIG_FILE_BYTES, one that cannot be read: the scan says so of it)."""
    try:
        if path.stat().st_size < BIG_FILE_BYTES:
            return _LIGHT
        with path.open("rb") as opened:
            head = opened.read(BINARY_PROBE_BYTES)
    except OSError:
        return _LIGHT
    if b"\0" not in head:
        return _LIGHT
    if head.startswith(NUMPY_MAGIC):
        return _UNREADABLE if _numeric_array(head) else _HEAVY
    # a text file that merely starts with the letters of a header (`ID3`, `BZh`) is not of its form
    if any(all(head[at:at + len(magic)] == magic for at, magic in form) for form, _ in UNREADABLE_FORMS):
        return _UNREADABLE
    return _HEAVY


def _numeric_array(head: bytes) -> bool:
    """Whether the header of the NumPy array that starts `head` names a dtype of numbers. The header is
    ASCII and ends with a newline, its length two bytes after the version for version 1 and four for the
    others; one that `head` does not hold whole is not told."""
    if len(head) < 12:
        return False
    length_size = 2 if head[6] == 1 else 4
    end = 8 + length_size + int.from_bytes(head[8:8 + length_size], "little")
    header = head[8 + length_size:end]
    # NumPy reads the header as a dict literal, where a key written twice takes its last value: a
    # header that names `descr` more than once is not told by its first.
    return end <= len(head) and header.count(b"'descr'") == 1 and NUMERIC_DTYPE.search(header) is not None


def _carried(session: str, mark: AreaMark, agents: Path | None) -> tuple[dict[Path, int], set[Path]]:
    """The files an earlier look of the session in this area did not reach that are still there, still in
    a folder the session may read and not judged since, with their change time now; and which of them
    have not changed since that look found them."""
    carried, unchanged = {}, set()
    for path, kept_ns in take_unlooked(session, mark.area).items():
        try:
            changed_ns = call_changes.change_ns(path.stat())
        except OSError:
            continue
        if not any(holds_below(skipped, path) for skipped in mark.skips) \
                and not (agents is not None and agents in path.parents) and not judged_before(mark.area, path, changed_ns):
            carried[path] = changed_ns
            if kept_ns is None or kept_ns == changed_ns:
                unchanged.add(path)
    return carried, unchanged


def _in_order(mark: AreaMark, mine: dict[Path, int], carried: dict[Path, int], heavy: set[Path]) -> list[Path]:
    """The files to hold to the list, in the order a scan cut off by time should reach them: those the
    command names as written, then the rest of this call's, newest first, then those an earlier look left;
    the big binary files of `heavy`, which take the time of many files, after all of the others."""
    named = [path for path in mark.named if path in mine]
    rest = sorted((path for path in mine if path not in named), key=mine.__getitem__, reverse=True)
    ordered = list(dict.fromkeys([*named, *rest, *(path for path in carried if path not in mine)]))
    return [*(path for path in ordered if path not in heavy), *(path for path in ordered if path in heavy)]


def _cut_off_notice(mark: AreaMark, name: str, *, walked: bool, seen_count: int, found_count: int,
                    left: list[Path]) -> str:
    """The paragraph that says looking at the mark's places was cut off: how many files were looked at,
    how many of those that changed were held to the list (all but `left`), and where the rest is: the
    places of a walk that did not finish, and the folders of the files left."""
    if left:
        slow, limit_s = f"holding what changed there to {name}", CHECK_LIMIT_S
        more = "" if walked else ", and looking for the changed files was cut off too, so there may be more"
    else:
        slow, limit_s = "looking for what changed there", WALK_LIMIT_S
        more = ", so there may be more changed files than these"
    # a place inside a folder the session may not read is not named
    places = [] if walked else [folder for folder, _ in mark.walks
                                if not any(holds(skipped, folder) for skipped in mark.skips)]
    unlooked = list(dict.fromkeys(map(str, [*places, *sorted(path.parent for path in left)])))
    shown = unlooked[:SHOWN_FILES] + ([f"... and {len(unlooked) - SHOWN_FILES} more"]
                                      if len(unlooked) > SHOWN_FILES else [])
    return (f"area-guard: this call may have changed files in {mark.folder}, in {mark.area}, but {slow} took "
            f"longer than {limit_s:g}s and was cut off. Files looked at: {seen_count}; of the {found_count} files "
            f"that changed there {found_count - len(left)} were held to {name}, the rest were not looked at{more}. "
            f"Check the files it wrote there yourself, or write fewer files into a smaller folder. "
            f"Not looked at in full:" + "".join(f"\n  {place}" for place in shown))


def _in_places(path: Path, mark: AreaMark) -> bool:
    """Whether the file is in one of the mark's places (under a folder looked at in full, or in a folder
    looked at for the files in it) and in no folder the session may not read."""
    return any(path.parent == folder or (deep and folder in path.parents) for folder, deep in mark.walks) \
        and not any(holds_below(skipped, path) for skipped in mark.skips)


def _scan(mark: AreaMark, files: list[Path], deadline: float, heavy: set[Path]) -> tuple[dict[Path, int], set[Path], set[Path]]:
    """(how many places of each file hold a word of the list, the files that could not be read, the
    files not looked at because `time.monotonic()` passed `deadline`)."""
    hits: dict[Path, int] = {}
    unread: set[Path] = set()
    batches = _batches(files, heavy)
    for at, batch in enumerate(batches):
        scanned = _scan_batch(mark, batch, deadline - time.monotonic())
        if scanned is None:
            return hits, _present(unread), {path for rest in batches[at:] for path in rest}
        found, missed = scanned
        hits.update(found)
        unread |= missed
    return hits, _present(unread), set()


def _present(unread: set[Path]) -> set[Path]:
    """The files of `unread` that are there now. One that is gone (nor the folder it was in) has nothing left to
    read: it was taken away while the scan was at work, which is not a failure to read it. One that cannot
    be read for another reason (no right to read it) is there."""
    kept = set()
    for path in unread:
        try:
            path.stat()
        except FileNotFoundError:
            continue
        except OSError:
            pass
        kept.add(path)
    return kept


def _batches(files: list[Path], heavy: set[Path]) -> list[list[Path]]:
    """The files in groups of SCAN_BATCH_FILES at most, whose names fit one scan's environment variable;
    each file of `heavy` alone in one, since a scan that runs out of time loses all it holds, and the
    files that come before it must not be lost with it."""
    batches: list[list[Path]] = [[]]
    size = 0
    for path in files:
        if batches[-1] and (len(batches[-1]) >= SCAN_BATCH_FILES or size + len(str(path)) > SCAN_BATCH_CHARS
                            or path in heavy or batches[-1][-1] in heavy):
            batches.append([])
            size = 0
        batches[-1].append(path)
        size += len(str(path)) + 1
    return batches


def _scan_batch(mark: AreaMark, files: list[Path], timeout_s: float) -> tuple[dict[Path, int], set[Path]] | None:
    """(how many places of each file hold a word, the files that could not be read), or None when the
    scan did not finish within `timeout_s`."""
    if timeout_s <= 0:
        return None
    try:
        r = subprocess.run(["bash", str(ANON_SCAN)], capture_output=True, text=True, timeout=timeout_s,
                           env={**os.environ, "ANON_WORDS_FILE": mark.words, "ANON_SHOW_MATCH": "1",
                                "ANON_SCAN_PATHS": "\n".join(map(str, files))})
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        return {}, set(files)
    if r.returncode == 0:
        return {}, set()
    # exit 2 and "nothing scanned": every file of the batch was gone (or no file) when the scan came to
    # it; a file taken away before it was read has nothing left to tell, as `_present` holds below
    if r.returncode == 2 and NOTHING_SCANNED in r.stderr:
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
