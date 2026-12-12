"""One list of Drive files an area keeps (`areas/<area>/lists/<name>.drive`), read into the remote
that reaches the Drive, the searches that find the files, and which of those the list takes.

A line is `remote <name>` (an rclone remote, once), `query <Drive search expression>` (once or
more) or `guests inside` / `guests outside` (at most once: of the files found, only those of the
company's own meetings, or all the others); a line that starts with `#` is a comment. Read by
drive_lists.py, which asks the Drive (drive_table.py) for the files the queries find.
"""

from __future__ import annotations

from typing import NamedTuple

REMOTE_WORD = "remote"
QUERY_WORD = "query"
GUESTS_WORD = "guests"
#: The files attached to events, all of them with the company's people only.
INSIDE = "inside"
#: Every other file the queries find.
OUTSIDE = "outside"
LINE_SHAPES = f"`{REMOTE_WORD} <name>`, `{QUERY_WORD} <expression>` or `{GUESTS_WORD} {INSIDE}|{OUTSIDE}`"


class DriveList(NamedTuple):
    remote: str
    queries: tuple[str, ...]
    guests: str | None = None    # INSIDE, OUTSIDE, or None for a list that takes every file found

    @classmethod
    def parse(cls, text: str) -> DriveList:
        """The list a file's text holds. Raises ValueError, with one line saying what is wrong."""
        remotes: list[str] = []
        queries: list[str] = []
        guests: list[str] = []
        for number, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) < 2 or parts[0] not in (REMOTE_WORD, QUERY_WORD, GUESTS_WORD):
                raise ValueError(f"line {number} is not {LINE_SHAPES}")
            if parts[0] == GUESTS_WORD:
                if parts[1].strip() not in (INSIDE, OUTSIDE):
                    raise ValueError(f"line {number} is not {LINE_SHAPES}")
                guests.append(parts[1].strip())
                continue
            if parts[0] == QUERY_WORD:
                queries.append(parts[1].strip())
                continue
            name = parts[1].strip().removesuffix(":")
            if not name or ":" in name:
                raise ValueError(f"line {number}: `{parts[1].strip()}` is not the name of a remote")
            remotes.append(name)
        if len(remotes) != 1:
            raise ValueError(f"it needs exactly one `{REMOTE_WORD}` line, and has {len(remotes)}")
        if not queries:
            raise ValueError(f"it needs at least one `{QUERY_WORD}` line")
        if len(guests) > 1:
            raise ValueError(f"it takes at most one `{GUESTS_WORD}` line, and has {len(guests)}")
        return cls(remotes[0], tuple(queries), guests[0] if guests else None)
