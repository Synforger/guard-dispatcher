"""The recipes of the makefile a `make` call reads, as one shell script, for the entry guard (`area-guard.py`, bypass):
a recipe runs as shell, so its lines are held to what a script's lines are, with the variables the call hands it.

The makefile is the one `-f` / `--file` / `--makefile` names, or the first of GNUmakefile, makefile and Makefile in the
folder the call runs in. The target is not solved: every recipe line of the file is read, and a file that cannot be read
(not there, too large, not text) gives none. `include`, variables and pattern rules are not followed.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from pathlib import Path

from programs import registry

#: The names make looks for, in order, when no makefile is named.
DEFAULT_NAMES = ("GNUmakefile", "makefile", "Makefile")
#: A makefile larger than this (1 MiB) is not read.
LARGEST_MAKEFILE_BYTES = 1 << 20
#: What stands before a recipe line's command and is not part of it: `@` (not echoed), `-` (errors ignored), `+`.
RECIPE_PREFIX = re.compile(r"^[ \t@+-]+")


def programs() -> frozenset[str]:
    """The programs that read a makefile (`make`, `gmake`): those whose row names the options that give its file."""
    return registry.names_with("reads", file_options="-f")


def named_files(words: Sequence[str]) -> list[str]:
    """The makefiles the words of a `make` call name (`-f x`, `-fx`, `--file=x`, `--file x`, `-kf x`), in order. The
    value of another option that takes one (`-C dir`, `-o file`) is passed over."""
    file_options = registry.words_of("make", "reads", "file_options")
    valued = file_options | registry.words_of("make", "reads", "options_with_value") \
        | registry.words_of("make", "reads", "chdir_options")
    found: list[str] = []
    at = 1
    while at < len(words):
        word = words[at]
        at += 1
        if word.startswith("--"):
            option, equals, value = word.partition("=")
            next_word = not equals
        elif word.startswith("-") and len(word) > 1:
            option, value, next_word = next(((f"-{letter}", word[place:], not word[place:])
                                             for place, letter in enumerate(word[1:], 2) if f"-{letter}" in valued),
                                            ("", "", False))
        else:
            continue
        if option not in valued:
            continue
        if next_word:
            value, at = (words[at] if at < len(words) else ""), at + 1
        if option in file_options and value:
            found.append(value)
    return found


def makefiles(words: Sequence[str], here: str) -> list[Path]:
    """The makefiles a `make` call run in the folder `here` reads: those it names, or the first default that is a file."""
    names = named_files(words)
    if names:
        return [Path(here, name).expanduser() if name != "-" else Path(os.devnull) for name in names]
    return [path for name in DEFAULT_NAMES if (path := Path(here, name)).is_file()][:1]


def recipe_script(text: str) -> str:
    """The recipe lines of a makefile's text as one shell script: the lines that begin with a tab, without the tab and the
    `@` `-` `+` that follow it, a line continued by a backslash with its continuation. A comment line is left out."""
    script: list[str] = []
    continued_by: str | None = None     # "recipe" or "other": the kind of line the last line's backslash continues
    for raw in text.splitlines():
        if continued_by is not None:
            body = raw[1:] if raw.startswith("\t") else raw
            if continued_by == "recipe":
                script.append(body)
            continued_by = continued_by if _continues(raw) else None
        elif raw.startswith("\t"):
            body = RECIPE_PREFIX.sub("", raw[1:], count=1)
            if body and not body.lstrip().startswith("#"):
                script.append(body)
            continued_by = "recipe" if _continues(raw) else None
        elif _continues(raw):
            continued_by = "other"
    return "\n".join(script)


def _continues(line: str) -> bool:
    """Whether a line ends in a backslash that continues it (an odd number of them)."""
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


def recipes_of(words: Sequence[str], here: str) -> list[tuple[str, str]]:
    """(the makefile's name, its recipes as a script) for each makefile a `make` call reads whose recipes hold a line;
    a file that cannot be read is left out."""
    found: list[tuple[str, str]] = []
    for path in makefiles(words, here):
        try:
            if not path.is_file() or path.stat().st_size > LARGEST_MAKEFILE_BYTES:
                continue
            script = recipe_script(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if script.strip():
            found.append((path.name, script))
    return found
