"""Files the agent left for the operator to hand to people, judged after the call that left them.

Called by Claude Code after each tool call (PostToolUse, and PostToolUseFailure for a call that
ended in an error). A file tool's write into such a file is judged before it is made
(outgoing.py); every other way of writing one -- a redirection, a copy, a program that writes its
own output -- is only seen once the call has run. So after each call, every file a `file:` line of
destinations.txt names (see send-scan.py) that changed during the call is judged as a send there,
and the agent is told which ones carry what may not reach people. The file stays where it is: the
guard only observes, and the agent rewrites or removes it.

During the call is as call_changes.py reads it, from this check's own stamp. Each change of a file
is judged once, by the first session to see it (`<marks folder>/handed/`), so another session's file
is not reported twice.

The same hook also runs area_after.py for a call that left a mark before it ran: the files the
code of a command wrote into an area's folders are held to that area's word list. And
narrowed_after.py for a search the guard let run with channels left out: its result is looked at for
them. All are told together, in one reply. What the agent has to act on blocks the reply; a look at
an area's folders that was cut off with nothing found is only a note beside the call's result.

A file whose text cannot be taken out while it is still being written (a PDF an application is
saving) is held, not reported: it is looked at again at each later call, and reported only once it
has not changed for SETTLE_S and still cannot be read (`<marks folder>/handed/held.json`). A file
taken away or renamed in the meantime was not handed on under that name.

A file that arrived from outside and has not changed since is nobody's writing here, and is not
judged: a browser or a chat application marks what it takes in (macOS's quarantine attribute) with
the time, and the operator's download lands in the folder during whatever call happens to be
running. One changed after the mark is judged like any other, and a command's own download (`curl`)
carries no mark.

This file is the entry point and does its own reading of the folders and of what it judged; where
a file sits and what it may carry are decided by send-scan.py, and a file's text is taken out by
outgoing.py.
"""

from __future__ import annotations

import functools
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import area_after  # noqa: E402
import call_changes  # noqa: E402
import guard_places  # noqa: E402
import narrowed_after  # noqa: E402
from path_forms import resolved  # noqa: E402

SEND_SCAN = Path(__file__).resolve().parents[2] / "scanners/destinations/send-scan.py"
OUTGOING = Path(__file__).with_name("outgoing.py")
STATE = guard_places.marks_folder()
OFF = guard_places.setting("agent-off")
GLOB = re.compile(r"[*?\[]")
SEND_SCAN_TIMEOUT_S = 180
QUARANTINE = "com.apple.quarantine"
# How long after its mark a file may still be the one that arrived: the application marks it when
# the download starts or ends. Over the marked files of a working Downloads folder the longest was
# 13 s. A download that takes longer is judged like any other file.
ARRIVING_S = 60.0
# How long a file that cannot be read must stay unchanged before it is reported. Two sessions saw the
# same PDF change, unreadable each time, 56 s apart before it was renamed; the same bound as
# ARRIVING_S. The variable shortens it for the tests.
SETTLE_S = float(os.environ.get("GUARD_HANDED_SETTLE_S", "60"))
HELD = "held.json"


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def roots(patterns: list[str]) -> list[Path]:
    """The folders the patterns reach into: each pattern's path up to its first wildcard."""
    found = set()
    for pattern in patterns:
        path = os.path.expanduser(pattern[len("file:"):])
        fixed = GLOB.split(path, 1)[0]
        # `~/handout/*` reaches into ~/handout, `~/handout/report-*` too, and a pattern with no
        # wildcard names one file, in its folder
        folder = Path(fixed if fixed.endswith("/") else os.path.dirname(fixed) or "/")
        if folder.is_dir():
            found.add(resolved(folder))
    return sorted(found)


def record_of(path: Path) -> Path:
    return STATE / "handed" / hashlib.sha256(str(path).encode()).hexdigest()[:24]


def judged_before(path: Path, mtime_ns: int) -> bool:
    """Whether this change of the file was judged already."""
    try:
        return record_of(path).read_text().strip() == str(mtime_ns)
    except OSError:
        return False


def remember(path: Path, mtime_ns: int) -> None:
    """Keep that this change of the file was judged."""
    record = record_of(path)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(f"{mtime_ns}\n")
    except OSError:
        pass


def arrived_unchanged(path: Path, mtime_ns: int) -> bool:
    """Whether the file carries an application's quarantine mark (`flags;<hex seconds>;app;id`) and
    has not changed since it arrived. No mark, or one that cannot be read, is False."""
    try:
        r = subprocess.run(["xattr", "-p", QUARANTINE, str(path)], capture_output=True, text=True, timeout=10)
        marked_s = int(r.stdout.split(";")[1], 16) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, IndexError, ValueError):
        return False
    return marked_s is not None and mtime_ns / 1e9 <= marked_s + ARRIVING_S


class Unsettled(Exception):
    """The file cannot be read yet, and changed too lately to tell that it is done being written."""


def held_files() -> list[Path]:
    """The files held for being unreadable while still changing."""
    try:
        return [Path(p) for p in json.loads((STATE / "handed" / HELD).read_text())]
    except (OSError, ValueError, TypeError):
        return []


def keep_held(paths: list[Path]) -> None:
    record = STATE / "handed" / HELD
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(sorted({str(p) for p in paths})))
    except OSError:
        pass


def refusal(name: str, path: Path, mtime_ns: int, outgoing: ModuleType) -> str | None:
    """Why the file may not be handed on, or None. A file that arrived from outside as it is, and a
    file that is not text (an image, an archive), carry no words to judge and pass. Raises
    Unsettled for a file that cannot be read and changed within SETTLE_S."""
    if arrived_unchanged(path, mtime_ns):
        return None
    text, why = outgoing.file_text(path, SEND_SCAN)
    if text is None:
        if why == "not a text file":
            return None
        if time.time() - mtime_ns / 1e9 < SETTLE_S:
            raise Unsettled
        return f"{name} cannot be scanned ({why})"
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8",
                                     dir=os.environ.get("TMPDIR") or None) as fh:
        fh.write(text)
    try:
        r = subprocess.run(["python3", str(SEND_SCAN), "--dest", name, "--text", fh.name],
                           capture_output=True, text=True, timeout=SEND_SCAN_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return f"{name} could not be judged within {SEND_SCAN_TIMEOUT_S}s"
    finally:
        os.unlink(fh.name)
    if r.returncode == 0:
        return None
    why = (r.stderr.strip().splitlines() or ["the send scan refused it"])[-1].removeprefix("send-scan: ")
    # the word and the line each hit stands on, as a send's refusal shows them
    return why + "".join(f"\n    {line.strip()}" for line in r.stderr.splitlines() if line.startswith("    "))


def handed_reasons(began: Callable[[], float]) -> list[str]:
    """Why each file left for the operator that changed during the call may not be handed on."""
    judged = load(SEND_SCAN, "send_scan")
    if not (patterns := judged.file_patterns()):
        return []
    outgoing = None
    found = []
    held = held_files()
    still: list[Path] = []
    candidates = dict(call_changes.changed_files(roots(patterns), began()))
    for path in held:
        try:
            candidates.setdefault(path, call_changes.content_ns(path.stat()))
        except OSError:
            continue
    for path, mtime_ns in candidates.items():
        name = judged.file_name(path)
        if not judged.file_matches(name, patterns) or judged_before(path, mtime_ns):
            continue
        outgoing = outgoing or load(OUTGOING, "outgoing")
        try:
            why = refusal(name, path, mtime_ns, outgoing)
        except Unsettled:
            still.append(path)
            continue
        if why:
            found.append(why)
        remember(path, mtime_ns)
    if held or still:
        keep_held(still)
    if not found:
        return []
    return ["handed: a file left for the operator to hand to people carries what may not reach them. "
            "It stays where it is until it is rewritten or removed:\n" + "\n".join(f"  {why}" for why in found)]


def main() -> int:
    event = json.load(sys.stdin)
    if OFF.exists():
        return 0
    session = event.get("session_id") or "unknown"
    # when the call began is read (and that check's stamp moved) only by a check that has files to look at
    handed_began = functools.cache(lambda: call_changes.call_began(event, session, check="handed"))
    area_began = functools.cache(lambda: call_changes.call_began(event, session, check="area"))
    # the search's result first: its marks are kept even if looking at the files fails
    reasons = narrowed_after.reasons(event, session) + handed_reasons(handed_began)
    refused, notes = area_after.reasons(event, session, area_began)
    reasons += refused
    if reasons:
        print(json.dumps({"decision": "block", "reason": "\n\n".join(reasons + notes)}, ensure_ascii=False))
    elif notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event.get("hook_event_name", "PostToolUse"),
                                                 "additionalContext": "\n\n".join(notes)}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
