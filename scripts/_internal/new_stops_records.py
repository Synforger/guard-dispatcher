"""The Bash commands of conversation records: which records to read, and the commands called in them within the last days.

Used by `new_stops.py`. The records are listed by the names and times of a folder's entries, never by reading them: a
record of a marked session is not opened, since the guard refuses that to a session that may not.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402
from tree_parallel import record_folders  # noqa: E402

#: The `--records` word for the records of every session that has no area in its marks.
UNMARKED = "unmarked"
SECONDS_PER_DAY = 86400
RECORD_SUFFIX = ".jsonl"
BASH_TOOL = "Bash"


class Call(NamedTuple):
    """One Bash command of a record, and the folder it was called in."""

    command: str
    cwd: str


def has_areas(mark: Path) -> bool:
    """Whether a session's mark file names an area it has read."""
    try:
        data = json.loads(mark.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and bool(data.get("areas"))


def marked_sessions() -> set[str]:
    """The sessions whose mark file names an area, by the file names of the folder of marks. A session with no mark
    file is not among them: it has read nothing of an area."""
    folder = guard_places.marks_folder()
    names = sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []
    return {name[: -len(".json")] for name in names if name.endswith(".json") and has_areas(folder / name)}


def unmarked_records(days: float) -> list[Path]:
    """The records of every session that has no area in its marks and changed within the days, one for each
    session. They are found by the names and times of the entries of the project folders of every account: the record
    of a marked session is never opened, and a session that never had a mark file counts as unmarked."""
    oldest = time.time() - days * SECONDS_PER_DAY
    marked = marked_sessions()
    found: dict[str, Path] = {}
    for folder in record_folders():
        for project in sorted(folder.iterdir()):
            if project.is_dir():
                found.update(unmarked_records_of(project, oldest, marked, found))
    return sorted(found.values())


def unmarked_records_of(project: Path, oldest: float, marked: set[str], seen: dict[str, Path]) -> dict[str, Path]:
    """The records of one project folder that are of an unmarked session not yet in `seen`, and changed since `oldest`."""
    found: dict[str, Path] = {}
    with os.scandir(project) as entries:
        for entry in entries:
            session, suffix = os.path.splitext(entry.name)
            if suffix != RECORD_SUFFIX or session in marked or session in seen or not entry.is_file():
                continue
            if entry.stat().st_mtime >= oldest:
                found[session] = Path(entry.path)
    return found


def record_files(wanted: list[str], days: float) -> list[Path]:
    """The records to read: each folder's own `*.jsonl` (not below it), each file, and for `unmarked` those of the unmarked sessions."""
    files: list[Path] = []
    for word in wanted:
        path = Path(word).expanduser()
        if word == UNMARKED:
            files.extend(unmarked_records(days))
        elif path.is_dir():
            files.extend(sorted(path.glob("*.jsonl")))
        elif path.is_file():
            files.append(path)
        else:
            sys.exit(f"new-stops: {word} is neither `{UNMARKED}`, a folder nor a file of records")
    return files


def called_at(stamp: object) -> float | None:
    """The time of a record line's `timestamp` in seconds, or None when it has none that reads."""
    try:
        moment = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()


def bash_calls(record: Path, oldest: float) -> Iterator[Call]:
    """The Bash commands called in a record since the time `oldest`; a record that cannot be read gives none."""
    try:
        handle = record.open(encoding="utf-8", errors="replace")
    except OSError:
        return
    with handle:
        for line in handle:
            if '"tool_use"' not in line or f'"{BASH_TOOL}"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            called = called_at(row.get("timestamp", ""))
            if called is None or called < oldest:
                continue
            content = (row.get("message") or {}).get("content")
            for part in content if isinstance(content, list) else ():
                if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") == BASH_TOOL:
                    command = (part.get("input") or {}).get("command")
                    if isinstance(command, str):
                        yield Call(command, row.get("cwd") or "")


def distinct_calls(files: list[Path], days: float) -> list[Call]:
    """The Bash commands of the records called within the days, each command once (the first folder it was called in)."""
    oldest = time.time() - days * SECONDS_PER_DAY
    seen: dict[str, Call] = {}
    for record in files:
        for call in bash_calls(record, oldest):
            seen.setdefault(call.command, call)
    return list(seen.values())
