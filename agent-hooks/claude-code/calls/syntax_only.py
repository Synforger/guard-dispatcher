"""Whether a call only checks the syntax of what it is handed, so it runs nothing of it (`node --check x.js`).
Asked by calls.program_runs, which finds the file of code a command runs.

The options that make a program check and no more are the program's row of the table (`[[no_exec]]`). A call
counts as a check only where nothing shows it could be more: every option before the file is known to load
nothing first and to take nothing back, no variable the call inherits or the line sets gives the program a file
to load, and every command of the line is known to hand on no other text (calls.lone_line), so the check can have
been read from the line alone. Anything else is read as a run.
A shell's check at the head of a call is judged by syntax_checks instead. It reads no file.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence

import given_variables
from calls import lone_line
from programs import registry

#: The folders a program named by its path is taken for the machine's own: elsewhere a file of that name may be anything.
OWN_FOLDERS = frozenset({"", "/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin"})


def runs_nothing(program: str, arguments: Sequence[str], command: str | None, here: str,
                 environment: Mapping[str, str]) -> bool:
    """Whether `program` with `arguments`, in the command line `command` standing in `here` (None when none is
    judged: nothing can be told of it then), only checks the syntax of its file."""
    if command is None or not _is_check(program, arguments):
        return False
    variables = registry.words_of(os.path.basename(program), "no_exec", "variables")
    if any(environment.get(variable) for variable in variables) or given_variables.gives_variables(command):
        return False
    # The call may have been read from a script or from code: it counts only where the line hands on no text.
    return lone_line.hands_on_nothing(command, here, _is_check)


def _is_check(program: str, arguments: Sequence[str]) -> bool:
    """Whether the words are those of a check: the machine's own program, told to check before its file, with no
    option outside `beside` next to that one."""
    folder, name = os.path.split(program)
    checking = registry.words_of(name, "no_exec", "option")
    if not checking or folder not in OWN_FOLDERS:
        return False
    beside = registry.words_of(name, "no_exec", "beside")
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
