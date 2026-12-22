"""The file a shell runs as it starts, for the call that starts it: `BASH_ENV` and `ENV` of the command line being
judged (given_variables.startup_files) name the code a shell reads before the script it was handed, so a call that
starts a shell runs that file too. It is read as the file handed to a shell is (calls.read of `source <file>`), so a
name written in the same line, a relative name and a name built from the home folder are read as for a script.
"""

from __future__ import annotations

import os

import given_variables
from calls import program_runs
from calls.call import Call
from calls.languages import SHELL
from calls.line import Line, current

#: The builtins that run a file in the shell itself: they start no shell, so the startup file is not read for them.
IN_PLACE = frozenset({".", "source"})


def named_for(call: Call) -> tuple[str | None, ...]:
    """The startup files the command line being judged names, for a call that starts a shell (`bash x.sh`,
    `sh -c '…'`, a script run by its path that a shell runs); none for any other call, and for a call with no line
    judged. None stands for a name the line does not spell out."""
    judged = current()
    if judged is None or not call.words:
        return ()
    names = given_variables.startup_files(judged.command)
    return names if names and starts_shell(call, judged) else ()


def starts_shell(call: Call, judged: Line) -> bool:
    """Whether a call starts a shell: a shell by its name or its path, or a file the shell runs (`./run.sh`)."""
    name = os.path.basename(call.words[0])
    if name in IN_PLACE:
        return False
    if SHELL.fullmatch(name):
        return True
    found = program_runs.run_of(list(call.words), call.cwd, judged)
    return found is not None and found[0] == "shell" and os.path.basename(found[1]) not in IN_PLACE
