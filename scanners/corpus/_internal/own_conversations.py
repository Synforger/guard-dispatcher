"""The ids of this machine's own Claude Code conversations, taken out of a line before it is compared:
corpus-scan.py's main calls it beside own_paths.without_own_paths, with every line it scans.

A session that closes writes the id of its own conversation into the records a tier keeps
(`"session_uuid": "<id>"`), and the notes of an area copy those records. The id is the name of a
file of this machine's record of the conversation (`<home>/.claude*/projects/<project>/<id>.jsonl`,
one `.claude*` folder for each account): it is the machine's own, not text of a client's document.
An id that names no such file stays in the line and is compared as any other text, so an id a
client's document holds is still caught. Only the names of the files are read, never what they hold.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

#: An id as Claude Code writes it: 8-4-4-4-12 hexadecimal digits.
CONVERSATION_ID = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}(?![0-9A-Fa-f])")
#: The folders of home that hold an account's conversations, and the suffix of a record.
ACCOUNT_FOLDER_PREFIX = ".claude"
RECORD_SUFFIX = ".jsonl"


def own_conversation_ids(lines: list[str], home: Path) -> set[str]:
    """The ids written in `lines` that name a conversation record under `home`, in lower case. The
    folders are listed once, and only when a line holds an id at all."""
    written = {m.group(0).lower() for line in lines for m in CONVERSATION_ID.finditer(line)}
    if not written:
        return set()
    return written & _recorded_ids(home)


def without_own_conversation_ids(line: str, own_ids: set[str]) -> str:
    """The line with every id in `own_ids` replaced by a space."""
    if not own_ids:
        return line
    return CONVERSATION_ID.sub(lambda m: " " if m.group(0).lower() in own_ids else m.group(0), line)


def _recorded_ids(home: Path) -> set[str]:
    """The names, without the suffix, of the records of every `.claude*` folder of `home`."""
    ids: set[str] = set()
    for account in _entries(home):
        if not account.name.startswith(ACCOUNT_FOLDER_PREFIX):
            continue
        for project in _entries(Path(account.path) / "projects"):
            ids.update(record.name.removesuffix(RECORD_SUFFIX).lower()
                       for record in _entries(Path(project.path))
                       if record.name.endswith(RECORD_SUFFIX))
    return ids


def _entries(folder: Path) -> list[os.DirEntry]:
    """What `folder` holds, or nothing where it cannot be listed."""
    try:
        with os.scandir(folder) as listing:
            return list(listing)
    except OSError:
        return []
