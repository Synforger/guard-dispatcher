"""The scripts of an agent's tools that the guard's own settings trust, for the entry guard (`area-guard.py`):
the settings guard does not read the distribution script and its test, and the guard of a session's start does
not read a test that starts a stand-in for the session, when the text is one the setting lists.

The setting is `trusted-scripts.txt` (`entry/` under a platform root), written by the guard's owner alone: one
line per script, `<sha256 of its text> <its file name>  # why`. The agent's own repository cannot vouch for a
script: the agent's tab commits to its own master, so the text HEAD holds is no mark of the owner's hand.
A machine with no such file, a script with no line and a text that differs from its line's are none.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path

import guard_places

SETTING = "trusted-scripts.txt"
#: A line of the setting: the sha256 of the script's text, its name, and a reason after a `#`.
LINE = re.compile(r"([0-9a-f]{64})[ \t]+([^\s/#]+)[ \t]*(?:#.*)?")


def is_listed(file: Path, code: str) -> bool:
    """Whether the setting lists `code`, as read from `file`."""
    import hashlib   # loaded where it is used: a call that passes loads no more than it needs
    return (hashlib.sha256(code.encode()).hexdigest(), file.resolve().name) in listed(str(guard_places.setting(SETTING)))


@functools.lru_cache(maxsize=None)
def listed(setting: str) -> frozenset[tuple[str, str]]:
    """The (sha256, name) of each line of the file `setting`; a line that is not one is left out."""
    try:
        lines = Path(setting).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return frozenset()
    return frozenset((found[1], found[2]) for found in map(LINE.fullmatch, lines) if found)
