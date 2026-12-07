#!/usr/bin/env python3
"""Run the guard's own reader and the tree reader side by side over the Bash commands of the conversation
records, and keep what differs without the commands' text (entry point, with the reading and writing it
needs; the comparison itself is tree_differences.py).

Run by `scripts/tree-parallel.sh`, which launchd starts every hour and at login with `--if-due` (see
scripts/install-tree-parallel.sh), so that it runs once a day. No hook is touched: the guard keeps judging
with its own reader while this measures, after the fact, where the tree reader would read differently.

Each run reads the Bash calls the records (`~/.claude*/projects/`, and `$CLAUDE_CONFIG_DIR/projects/`)
hold after the last run, hands every distinct command to both readers, and appends to one file of the
guard's state folder (`<root>/state/guard/tree-parallel/differences.jsonl`, or
`~/.local/state/guard-dispatcher/tree-parallel/` with no platform root):

- one `difference` line per command the readers read differently: an HMAC of the command under a key
  made once per machine (`key`, next to the file), its length in bytes and the kinds of the difference
- one `run` line: when it ran, up to which record time it read, how many commands it compared, how many
  differed, and shfmt's version; on a machine without shfmt, only that it was skipped

The text of a command is never written: the records already hold it, and a difference is opened by
finding the command whose HMAC it carries, from a session that may read where that command was run.

    tree-parallel.sh [--if-due] [--since <ISO time>] [--records <folder>]...
"""

from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import hmac
import importlib
import json
import os
import secrets
import sys
import warnings
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "_common"))
sys.path.insert(0, str(ROOT / "agent-hooks" / "claude-code"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import guard_places  # noqa: E402
from shfmt_tree import TreeRefusal, read_tree, shfmt_version  # noqa: E402
from tree_differences import (command_units, difference_kinds, step_units, tree_command_units,  # noqa: E402
                              tree_fed)

FOLDER_NAME = "tree-parallel"
OUTPUT_NAME = "differences.jsonl"
KEY_NAME = "key"
KEY_BYTES = 32
#: How far back the first run reads, when no run before it says where it stopped.
FIRST_RUN_SPAN = datetime.timedelta(days=1)
#: The guard's entry hook, by its module name (its file name has a `-`, so it is not imported by name).
GUARD_MODULE = "area-guard"
PRIVATE_FILE_MODE = 0o600
PRIVATE_FOLDER_MODE = 0o700


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="tree-parallel.sh", description=__doc__.splitlines()[0])
    parser.add_argument("--if-due", action="store_true", help="run only when no run was made today (local time)")
    parser.add_argument("--since", type=_time, help="read the records after this time instead of after the last run")
    parser.add_argument("--records", action="append", type=Path,
                        help="a folder of conversation records (default: every account's projects folder)")
    arguments = parser.parse_args(argv)
    # The guard's reader parses Python a command holds, and a stray escape in it warns on stderr with
    # part of that code: the launchd log must not hold it.
    warnings.simplefilter("ignore")

    state = state_folder()
    output = state / OUTPUT_NAME
    previous_runs = runs(output)
    started = datetime.datetime.now(datetime.timezone.utc)
    if arguments.if_due and previous_runs and \
            _time(previous_runs[-1]["at"]).astimezone().date() == started.astimezone().date():
        return 0
    version = shfmt_version()
    if version is None:
        _append(output, [{"row": "run", "at": started.isoformat(), "skipped": "shfmt is not installed"}])
        print("tree-parallel: shfmt is not installed; skipped")
        return 0

    # A run that was skipped read nothing: the next one goes on from the last run that read.
    reached = next((run["until"] for run in reversed(previous_runs) if run.get("until")), None)
    since = arguments.since or (_time(reached) if reached else None) or started - FIRST_RUN_SPAN
    commands, until = read_commands(arguments.records or record_folders(), since)
    key = load_key(state)
    guard = importlib.import_module(GUARD_MODULE)
    shell_commands = importlib.import_module("shell_commands")
    rows: list[dict] = []
    counts: collections.Counter = collections.Counter()
    for command in commands:
        kinds = kinds_of(guard, shell_commands, command)
        counts.update(kinds)
        if kinds:
            rows.append({"row": "difference", "at": started.isoformat(), "hmac": command_hmac(key, command),
                         "bytes": len(command.encode("utf-8")), "kinds": kinds})
    run = {"row": "run", "at": started.isoformat(), "since": since.isoformat(), "until": until.isoformat(),
           "commands": len(commands), "differing": len(rows), "kinds": dict(counts), "shfmt": version}
    _append(output, [*rows, run])
    print(json.dumps(run))
    return 0


def state_folder() -> Path:
    """The folder of this tool's key and output, next to the weekly audit's in the guard's state."""
    return guard_places.audit_logs_folder().parent / FOLDER_NAME


def record_folders() -> list[Path]:
    """Every account's folder of conversation records on this machine."""
    folders = set(Path.home().glob(".claude*/projects"))
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        folders.add(Path(os.environ["CLAUDE_CONFIG_DIR"]).expanduser() / "projects")
    return sorted(folder for folder in folders if folder.is_dir())


def runs(output: Path) -> list[dict]:
    """The `run` lines of the output, oldest first."""
    if not output.exists():
        return []
    with output.open(encoding="utf-8") as lines:
        return [row for row in map(json.loads, lines) if row.get("row") == "run"]


def read_commands(folders: list[Path], since: datetime.datetime) -> tuple[list[str], datetime.datetime]:
    """(each distinct Bash command the records in `folders` hold after `since`, in the order they were
    first found; the time of the latest of their calls, `since` when there is none)."""
    seen: dict[str, None] = {}
    until = since
    for record in sorted(path for folder in folders for path in folder.rglob("*.jsonl")):
        if record.stat().st_mtime < since.timestamp():
            continue
        for at, command in _bash_calls(record):
            if at > since:
                seen.setdefault(command, None)
                until = max(until, at)
    return list(seen), until


def load_key(state: Path) -> bytes:
    """This machine's HMAC key, made the first time it is asked for and readable by its owner only."""
    key_file = state / KEY_NAME
    state.mkdir(parents=True, exist_ok=True, mode=PRIVATE_FOLDER_MODE)
    try:
        descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    except FileExistsError:
        return key_file.read_bytes()
    with os.fdopen(descriptor, "wb") as file:
        file.write(secrets.token_bytes(KEY_BYTES))
    return key_file.read_bytes()


def command_hmac(key: bytes, command: str) -> str:
    """The HMAC-SHA256 of a command under this machine's key: the same command gives the same value, and
    a short one cannot be found again by trying every command without the key."""
    return hmac.new(key, command.encode("utf-8"), hashlib.sha256).hexdigest()


def kinds_of(guard: ModuleType, shell_commands: ModuleType, command: str) -> list[str]:
    """The kinds of what differs between the guard's reading of `command` and the tree's; empty when they
    agree. A reader that fails or refuses is a kind of its own, named without the command's text."""
    reading = read_tree(command)
    if isinstance(reading, TreeRefusal):
        return [f"tree_refused_{reading.reason.value}"]
    try:
        written = guard.in_run_order(command)
        line, fed = guard.split_heredocs(written)
        current = step_units(guard, guard.read_steps(line, written=written))
    except Exception as error:   # a failure of the guard's reader is a finding, not a stop
        return [f"current_failed_{type(error).__name__}"]
    try:
        steps = reading.steps()
        tree = step_units(guard, steps)
        tree_heredocs = tree_fed(guard, steps)
    except Exception as error:   # the same of the tree reader
        return [f"tree_failed_{type(error).__name__}"]
    kinds = difference_kinds(current, tree, command) if current != tree else []
    if sorted(set(fed)) != sorted(set(tree_heredocs)):
        kinds.append("heredoc_fed")
    try:
        current_commands = command_units(shell_commands, command)
        tree_commands = tree_command_units(shell_commands, read_tree, command)
    except Exception as error:
        return [*kinds, f"simple_commands_failed_{type(error).__name__}"]
    if current_commands != tree_commands:
        kinds.append("simple_commands_differ")
    return kinds


def _bash_calls(record: Path) -> Iterator[tuple[datetime.datetime, str]]:
    """(the time, the command) of each Bash call in one conversation record."""
    with record.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            try:
                row = json.loads(line)
                content = row.get("message", {}).get("content")
                at = _time(row["timestamp"])
            except (ValueError, AttributeError, KeyError, TypeError):
                continue
            for item in content if isinstance(content, list) else []:
                if isinstance(item, dict) and item.get("type") == "tool_use" and item.get("name") == "Bash":
                    command = (item.get("input") or {}).get("command")
                    if isinstance(command, str) and command:
                        yield at, command


def _append(output: Path, rows: list[dict]) -> None:
    """Append rows to the output, made readable by its owner only."""
    output.parent.mkdir(parents=True, exist_ok=True, mode=PRIVATE_FOLDER_MODE)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_APPEND, PRIVATE_FILE_MODE)
    with os.fdopen(descriptor, "a", encoding="utf-8") as file:
        file.writelines(json.dumps(row) + "\n" for row in rows)


def _time(text: str) -> datetime.datetime:
    """An ISO time as an aware datetime (a time with no zone is taken as UTC)."""
    at = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return at if at.tzinfo is not None else at.replace(tzinfo=datetime.timezone.utc)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
