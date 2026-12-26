"""Which syntax checks at the head of a Bash call run nothing of the file they name. Called by area-guard.py,
which judges such a check as the reading of that file.

Whether `bash -n run.sh` is a check depends on everything that stands before it: a function or an alias of
the shell's name, a PATH, a file an earlier command put in place. So this is a list of what is allowed,
matched on the text as typed: the call begins with checks, after a `cd` to a folder written out at most,
each a bare or system shell with `-n` (or `-o noexec`) and one file of plain characters, whose output may
be thrown away (`2>&1`, `>/dev/null`, `2>/dev/null`). From the first word of any other form on, nothing is taken
for a check.
"""

from __future__ import annotations

import re

_PATH = r"[\w.~/][\w.~/-]*"
# Where the output of a check may go: nowhere a file is written.
_DISCARD = r"(?:2>&1|[12]?>[ \t]?/dev/null)"
_ENTER = re.compile(rf"[ \t\n]*cd[ \t]+{_PATH}[ \t]*(?:&&|;|\n)")
# A check ends the command it is: what could run beside it (`|`, `&`) or write first (`> file`) is none.
_CHECK = re.compile(rf"(?P<lead>[ \t\n]*)(?:/bin/|/usr/bin/)?(?:bash|sh|zsh|dash|ksh)[ \t]+(?:-n|-o[ \t]+noexec)"
                    rf"(?P<file>[ \t]+{_PATH}(?:[ \t]+{_DISCARD})*[ \t]*)(?P<end>\Z|\n|;|&&|\|\|)")
# A check wherever a command may begin, with a file or a word that stands for one.
_LEFT = re.compile(r"(?:^|[;&|(\n]|\b(?:then|do|else)\b)[ \t]*(?:/bin/|/usr/bin/)?(?:bash|sh|zsh|dash|ksh)[ \t]+"
                   r"(?:-n|-o[ \t]+noexec)[ \t]+(?=[^-\s;&|<>])")


def left_as_run(line: str) -> bool:
    """Whether `line`, as as_reads left it, still holds a syntax check: that one is judged as a run."""
    return bool(_LEFT.search(line))


def as_reads(command: str) -> str:
    """`command` with the checks at its head written as `cat <file>`."""
    entered = _ENTER.match(command)
    at = entered.end() if entered else 0
    judged = command[:at]
    while check := _CHECK.match(command, at):
        judged += f"{check['lead']}cat{check['file']}{check['end']}"
        at = check.end()
        if not check["end"] or check["end"] == "||":
            break
    return judged + command[at:]
