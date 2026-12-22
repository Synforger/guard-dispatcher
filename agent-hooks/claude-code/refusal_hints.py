"""What a refusal adds when the call has another way to do what it was for. Called by area-guard.py,
which ends the refusal with each line; no line changes what passes.
"""

from __future__ import annotations

import re

import syntax_checks
from code_writes import python

_SYNTAX_CHECK = ("To check a script's syntax, run `bash -n FILE` as a call of its own: anywhere else it is read "
                 "as a run of FILE.")
_PYTHON_FILE = ("To write a `.py` file, use the editor tool (Edit / Write) instead of a heredoc: a line that writes "
                "one with Python is read as one that may run what it says.")
_CARRIED_FIND = ("A search by a name that hands its names on (`$(find …)`, a variable, `xargs`) is read as every file "
                 "under the folder it walks: walk the folder of your own area (`find <that folder> -name …`), "
                 "write the path out, or find the one file with Glob (a listing of names marks nothing) and open "
                 "the path it gives, which is judged by that path alone.")
# A walk that lists names (find, fd, rg --files, git ls-files) taken into a substitution, or piped to xargs.
_CARRIED_WALK = re.compile(r"(?:\$\(|`)\s*(?:find|fd|rg\s+--files|git\s+ls-files)\b|"
                           r"\b(?:find|fd)\b[^|;&]*\|\s*xargs\b")
# A written name as written_code gives it: quoted.
_PYTHON_NAME = re.compile(r"""\.py['"]$""")


def for_syntax_check(line: str) -> list[str]:
    """For a command line without its heredoc bodies, as syntax_checks.as_reads left it."""
    return [_SYNTAX_CHECK] if syntax_checks.left_as_run(line) else []


def for_python_file(bodies: list[str]) -> list[str]:
    """For the code a command line feeds Python through heredocs."""
    written = (name for code in bodies for name in python.written_code(code, known_writes_only=True).splitlines())
    return [_PYTHON_FILE] if any(map(_PYTHON_NAME.search, written)) else []


def for_carried_find(line: str) -> list[str]:
    """For a command line that takes the names a walk lists into a substitution or a pipe to `xargs`."""
    return [_CARRIED_FIND] if _CARRIED_WALK.search(line) else []
