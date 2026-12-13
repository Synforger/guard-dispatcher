"""What of the disk and the machine decides whether a tier may be moved, and what the move leaves behind.

Reads the repositories inside the tier, the sessions working in it and the guard's settings; writes only the
record of a move. Called by tier_archive.py.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agent-hooks" / "claude-code"))
import guard_places  # noqa: E402
import order  # noqa: E402

#: How long a git or lsof call may take before the tier is refused as unread.
CALL_TIMEOUT_S = 30
#: Folders a walk for repositories does not enter.
NOT_ENTERED = frozenset({".git", "node_modules"})
#: Where the moves are recorded, under the guard's marks.
RECORD = ("tiers", "archive-moves.jsonl")
#: The variable Claude Code gives each call of a tool: the id of the session the call is made in. A call without
#: it does not come from Claude Code (the client's backend calls the script on the operator's click).
SESSION_VARIABLE = "CLAUDE_CODE_SESSION_ID"
#: Why a call made in a session is refused when the operator has typed nothing there that can be read.
NO_OPERATOR_MESSAGE = "no_operator_message"
#: The name of the process of a session of Claude Code, and how many processes above a call are read for it.
CLAUDE_NAME = "claude"
MAX_ANCESTORS = 64
#: The variable the client gives each tab: the id of the tab, with which its table of conversations is read.
TAB_VARIABLE = "PWA_SID"


def operator_word() -> tuple[str | None, str | None]:
    """(why the call is refused, when the operator said it). A call made in a session of Claude Code (its id is in
    the environment) goes on only when the conversation that session is, as the client's table of tabs confirmed
    it (order.tab_transcript, by the tab in PWA_SID), holds a message the operator typed (order.last_typed_at);
    the time of the last one is what the record keeps. The table gives the conversation: its file must be the
    session's own (named by the session's id), so an id of another session or tab is no way in. A call without
    the id is the backend's and is let through, unless a claude is among the processes above the call
    (under_claude): a session that cleared its id from the environment is still a session."""
    session = os.environ.get(SESSION_VARIABLE)
    if not session:
        return (NO_OPERATOR_MESSAGE, None) if under_claude() else (None, None)
    tab = os.environ.get(TAB_VARIABLE)
    transcript = order.tab_transcript(tab) if tab else None
    found = order.last_typed_at(transcript) if transcript and Path(transcript).stem == session else None
    return (None, found[1]) if found else (NO_OPERATOR_MESSAGE, None)


def under_claude() -> bool:
    """Whether a process named claude is above this one, or the processes above it cannot be read: the call comes from
    a session of Claude Code that has no id in its environment (it was cleared), not from the client's backend, which
    its launcher starts and no claude is above. Read with `ps` from the parent up to the machine's first process."""
    process = os.getppid()
    for _ in range(MAX_ANCESTORS):
        if process <= 1:
            return False
        try:
            found = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(process)], capture_output=True, text=True,
                                   timeout=CALL_TIMEOUT_S, check=False).stdout.split(None, 1)
        except (OSError, subprocess.TimeoutExpired):
            return True
        if len(found) != 2 or not found[0].isdigit():
            return True
        if os.path.basename(found[1].strip()) == CLAUDE_NAME:
            return True
        process = int(found[0])
    return True


def unsaved_work(tier: Path) -> str | None:
    """Why a repository in the tier (its own `.git`, or one nested in it) holds work that a move would strand,
    or None: a change not committed, or a commit ahead of its upstream."""
    for repository in _repositories(tier):
        shown = repository.relative_to(tier).as_posix() if repository != tier else "."
        status = _git(repository, "status", "--porcelain")
        if status is None:
            return f"the repository at {shown} cannot be read"
        if status.strip():
            return f"the repository at {shown} has changes that are not committed"
        ahead = _git(repository, "rev-list", "--count", "@{u}..HEAD")
        if ahead is not None and ahead.strip().isdigit() and int(ahead) > 0:
            return f"the repository at {shown} has commits its upstream does not"
    return None


def sessions_in(tier: Path) -> int | None:
    """How many claude processes have the tier, or a folder in it, as their working folder, or None when the
    sessions of the machine cannot be listed."""
    try:
        found = subprocess.run(["lsof", "-a", "-d", "cwd", "-c", "claude", "-Fpn"], capture_output=True, text=True,
                               timeout=CALL_TIMEOUT_S, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    real = os.path.realpath(tier)
    process = None
    inside = set()
    for line in found.splitlines():
        if line.startswith("p"):
            process = line[1:]
        elif line.startswith("n") and _inside(os.path.realpath(line[1:]), real):
            inside.add(process)
    return len(inside)


def lines_naming(tier: Path) -> int:
    """How many lines of the guard's boundary settings (the machine's areas.txt, and everything under areas/)
    name the tier's folder, written out or from `~`. The lines are only counted: a path may say what an area holds."""
    forms = {str(tier), os.path.realpath(tier)}
    home = str(Path.home())
    forms |= {"~" + form[len(home):] for form in forms if form.startswith(home + "/")}
    pattern = re.compile("(?:" + "|".join(re.escape(form) for form in sorted(forms)) + r")(?![\w.\-])")
    return sum(1 for file in _setting_files() for line in _lines(file) if pattern.search(line))


def record(evidence: str, source: Path, destination: Path, restored: bool, said_at: str | None) -> None:
    """Keep that the move was made, on what ground, and when the operator's last message of the session said it
    (`operator_said_at`, null for a call outside Claude Code; the message itself is not kept), beside the
    guard's marks. A record that cannot be kept is not a reason to undo the move."""
    place = guard_places.marks_folder().joinpath(*RECORD)
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "evidence": evidence, "from": source.as_posix(),
           "to": destination.as_posix(), "restored": restored, "operator_said_at": said_at}
    try:
        place.parent.mkdir(parents=True, exist_ok=True)
        with place.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass    # the move stands without its record


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def _repositories(tier: Path) -> list[Path]:
    """The folders in the tier that hold a `.git` (a folder, or a file in a worktree), the tier's own included.
    No link is followed."""
    found = []
    for folder, names, files in os.walk(tier, followlinks=False):
        if ".git" in names or ".git" in files:
            found.append(Path(folder))
        names[:] = [name for name in names if name not in NOT_ENTERED]
    return sorted(found)


def _git(repository: Path, *words: str) -> str | None:
    """What `git <words>` prints in the repository, or None when it fails."""
    try:
        done = subprocess.run(["git", "-C", str(repository), *words], capture_output=True, text=True,
                              timeout=CALL_TIMEOUT_S, check=False, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _setting_files() -> list[Path]:
    """The machine's areas.txt and every file of an area's own settings."""
    found = [guard_places.setting("areas.txt")]
    folder = guard_places.setting("areas")
    if folder.is_dir():
        found += sorted(path for path in folder.rglob("*") if path.is_file())
    return found


def _lines(file: Path) -> list[str]:
    try:
        return file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
