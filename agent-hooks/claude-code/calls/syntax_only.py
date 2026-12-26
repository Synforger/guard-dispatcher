"""Whether a call only checks the syntax of what it is handed, so it runs nothing of it (`node --check x.js`).
Asked by calls.program_runs, which finds the file of code a command runs.

The options that make a program check and no more are the program's row of the table (`[[no_exec]]`). A call
counts as a check only where nothing shows it could be more: every option before the file is known to load
nothing first and to take nothing back, no variable the call inherits gives the program a file to load, and the
line judged changes neither where nor what the program's name stands for. Anything else is read as a run.
A shell's check at the head of a call is judged by syntax_checks instead. It reads no file.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence

import given_variables
from calls.function_calls import DEFINED
from programs import registry

#: The folders a program named by its path is taken for the machine's own: elsewhere a file of that name may be anything.
OWN_FOLDERS = frozenset({"", "/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin"})


def runs_nothing(program: str, arguments: Sequence[str], command: str | None,
                 environment: Mapping[str, str]) -> bool:
    """Whether `program` with `arguments`, in the command line `command` (None when none is judged: nothing
    can be told of it then), only checks the syntax of its file."""
    folder, name = os.path.split(program)
    checking = registry.words_of(name, "no_exec", "option")
    if not checking or command is None or folder not in OWN_FOLDERS:
        return False
    if any(environment.get(variable) for variable in registry.words_of(name, "no_exec", "variables")):
        return False
    if not _told_to_check(arguments, checking, registry.words_of(name, "no_exec", "beside")):
        return False
    return not given_variables.gives_variables(command) and not _renamed(name, command)


def _told_to_check(arguments: Sequence[str], checking: frozenset[str], beside: frozenset[str]) -> bool:
    """Whether an option of `checking` stands before the file, with no option outside `beside` next to it."""
    told = False
    for word in arguments:
        if word in checking:
            told = True
        elif word == "-" or not word.startswith("-"):
            break                       # the file: the words after it are its own
        elif word not in beside:
            return False
        elif word == "--":
            break
    return told


def _renamed(name: str, command: str) -> bool:
    """Whether the line makes `name` stand for something else: a function, an alias, a remembered path (`hash`,
    zsh's `commands[…]`), or zsh's `path` array, which moves where every name is looked up."""
    if any(name in found.groups() for found in DEFINED.finditer(command)):
        return True
    word = re.escape(name)
    return re.search(rf"\b(?:alias|hash|autoload)\b[^;&|\n]*(?<![\w-]){word}(?![\w-])"
                     rf"|\b(?:functions|aliases|commands)\[[\"']?{word}\b|(?<![\w.-])path\+?=\(", command) is not None
