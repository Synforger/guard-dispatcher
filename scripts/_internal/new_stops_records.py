"""The Bash commands of conversation records: which records to read, and the commands called in them within the last days.

Used by `new_stops.py`. A record is read by its name, never by walking a folder of them: a walk would be a read of every
record in it, marked ones too, and the guard refuses that to a session that may not.
"""
from __future__ import annotations

import json
import re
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

#: The `--records` word for the records of the sessions the guard has marked with no area.
UNMARKED = "unmarked"
SECONDS_PER_DAY = 86400
SESSION_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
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


def unmarked_sessions() -> list[str]:
    """The sessions the guard keeps a mark file for that names no area, by the file names of its folder of marks."""
    folder = guard_places.marks_folder()
    names = sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []
    sessions = {name.rpartition(".")[0] for name in names if SESSION_ID.fullmatch(name.rpartition(".")[0])}
    marked = {name[: -len(".json")] for name in names if name.endswith(".json") and has_areas(folder / name)}
    return sorted(sessions - marked)


def unmarked_records(days: float) -> list[Path]:
    """The records of the unmarked sessions that changed within the days, each found by its own name in the
    project folders of every account."""
    projects = [project for folder in record_folders() for project in sorted(folder.iterdir()) if project.is_dir()]
    oldest = time.time() - days * SECONDS_PER_DAY
    found: list[Path] = []
    for session in unmarked_sessions():
        for project in projects:
            record = project / f"{session}.jsonl"
            try:
                changed = record.stat().st_mtime
            except OSError:
                continue
            if changed >= oldest:
                found.append(record)
            break
    return found


def record_files(wanted: list[str], days: float) -> list[Path]:
    """The records to read: each folder's own `*.jsonl` (not below it), each file, and for `unmarked` the unmarked sessions'."""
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
