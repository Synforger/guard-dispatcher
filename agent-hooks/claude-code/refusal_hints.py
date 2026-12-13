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
# A written name as written_code gives it: quoted.
_PYTHON_NAME = re.compile(r"""\.py['"]$""")


def for_syntax_check(line: str) -> list[str]:
    """For a command line without its heredoc bodies, as syntax_checks.as_reads left it."""
    return [_SYNTAX_CHECK] if syntax_checks.left_as_run(line) else []


def for_python_file(bodies: list[str]) -> list[str]:
    """For the code a command line feeds Python through heredocs."""
    written = (name for code in bodies for name in python.written_code(code, known_writes_only=True).splitlines())
    return [_PYTHON_FILE] if any(map(_PYTHON_NAME.search, written)) else []
