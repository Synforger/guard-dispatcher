"""The guard's named entries: the programs of its own clone an agent is pointed at, and the line that points at them.

A named entry is a file of the clone with the words it is run with, run by `python3` (with `-B` or without, and
nothing else before the file). The hook (calls.own_programs, through calls.readings) runs such a call without reading
the file as other code or counting it as a write into the clone, while the file holds what origin/develop holds;
every other file of the clone is judged as any code is. The refusals that point an agent at an entry (area-guard.py,
send-scan.py, anon-scan.sh) print the line `hint` builds from the same table, so what they name is what the hook lets
run.

A shell script prints the hint with `python3 -B _common/guard_entries.py --hint`.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import NamedTuple

#: Where the guard's bootstrap links the clone's folders in the home (`~/.git-hooks/agent-hooks`).
LINKS = "~/.git-hooks"
#: The words before the entry's file in the command the hint names (`-B`: Python writes no bytecode into the clone).
RUNNER = ("python3", "-B")
#: The words before the file an entry runs under: the hint's, and the same without `-B`.
RUNNERS = (RUNNER, RUNNER[:1])


class Entry(NamedTuple):
    """One named entry: the file, as a path inside the clone, and the words after it."""

    path: str
    arguments: tuple[str, ...]


#: The word-list table: which words may go where.
WORDS = Entry("agent-hooks/claude-code/area-guard.py", ("words",))

#: Every named entry. Only these are run unread.
ENTRIES = (WORDS,)


def is_entry(runner: Sequence[str], path: str, arguments: Sequence[str]) -> bool:
    """Whether a file, as a path inside the clone, run by the words `runner` with `arguments`, is a named entry."""
    return tuple(runner) in RUNNERS and Entry(path, tuple(arguments)) in ENTRIES


def command(entry: Entry) -> str:
    """The command an agent types to run `entry`."""
    return " ".join([*RUNNER, f"{LINKS}/{entry.path}", *entry.arguments])


def hint() -> str:
    """The line a word-list refusal ends with: the command that prints which words may go where."""
    return f"which words may go where: {command(WORDS)}"


def main(argv: list[str]) -> int:
    if argv != ["--hint"]:
        print("usage: guard_entries.py --hint", file=sys.stderr)
        return 2
    print(hint())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
