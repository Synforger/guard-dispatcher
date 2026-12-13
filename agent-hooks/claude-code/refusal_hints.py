"""What a refusal adds when the call has another way to do what it was for. Called by area-guard.py,
which ends the refusal with each line; no line changes what passes.
"""

from __future__ import annotations

import syntax_checks

_SYNTAX_CHECK = ("To check a script's syntax, run `bash -n FILE` as a call of its own: anywhere else it is read "
                 "as a run of FILE.")


def for_syntax_check(line: str) -> list[str]:
    """For a command line without its heredoc bodies, as syntax_checks.as_reads left it."""
    return [_SYNTAX_CHECK] if syntax_checks.left_as_run(line) else []
