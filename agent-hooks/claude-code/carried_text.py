"""Whether a command only carries the words it is given as text, for the entry guard (`area-guard.py`,
skip_texts): `git commit -m "..."`, `gh pr create --body "..."` and `echo "..."` hold a sentence, and a variable of
the guards' own spelled in it (`GUARD_X=1`) sets nothing. Which programs carry text, and in which subcommands, is the
program table's (`carries_text` rows of `programs/`); a program with no row carries nothing: what it is handed may
run, so its words are read as before.

Judgement of a command's words by the table: it reads no file and asks no one.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from programs import registry


def carries_text(words: list[str]) -> bool:
    """Whether the words of a command, from its program on, are handed to it as text to print, search or keep."""
    if not words or "/" in words[0]:
        return False
    return any(_carries(entry, words) for entry in registry.entries(words[0], "carries_text"))


def _carries(entry: Mapping[str, Any], words: list[str]) -> bool:
    """Whether one `carries_text` row holds for a call: no word of `except_words` in it, and, where the row names
    subcommands, one of them after the options the row lets stand before it."""
    if any(word in entry.get("except_words", ()) for word in words):
        return False
    if "subcommands" not in entry:
        return True
    flags, valued = set(entry.get("options_before", ())), set(entry.get("options_with_value", ()))
    at = 1
    while at < len(words) and words[at] in flags | valued:
        at += 2 if words[at] in valued else 1
    return at < len(words) and words[at] in entry["subcommands"]


#: Where a line may put a sentence that nothing will run: notes, and nowhere.
NOTE_TARGET = re.compile(r".*\.(?:md|txt)|/dev/null")
#: The options of Python that change nothing of what its code does, and `-`, which has it read its code from its input.
PYTHON_PLAIN_OPTIONS = frozenset({"-", "-B", "-E", "-I", "-S", "-q", "-s", "-u"})
#: The option of Python that hands it its code, alone or among other letters (`-uc`).
PYTHON_CODE_OPTION = re.compile(r"-[A-Za-z]*c")


def keeps_nothing(target: str) -> bool:
    """Whether a redirection's target keeps nothing the line can run later."""
    return NOTE_TARGET.fullmatch(target) is not None


def inline_python(words: list[str]) -> list[str] | None:
    """The code a Python command is given on its line (its `-c` strings), empty where it reads its code from its
    input (`python3 -`), or None where the words are not Python's that way: a file or a module it runs, and any
    option that changes what it does."""
    if not words or not re.fullmatch(r"python(?:\d+(?:\.\d+)*)?", words[0]):
        return None
    code: list[str] = []
    rest = iter(words[1:])
    for word in rest:
        if PYTHON_CODE_OPTION.fullmatch(word):
            if (given := next(rest, None)) is None:
                return None
            code.append(given)
        elif word not in PYTHON_PLAIN_OPTIONS:
            return None
    return code
