"""Whether a Claude Code settings file registers the guard's agent entry hook, and how whole the entry is.

One answer for both who ask: `scripts/doctor.sh` says per config folder whether the guard is registered, and the
entry guard (`area-guard.py`) refuses to copy a settings truth that leaves the guard out. A shell script runs
`python3 _common/guard_registration.py <settings file>` and reads the exit code (the constants below).
"""

from __future__ import annotations

import json
import sys

#: The hook the entry is registered by, as every settings file names it.
ENTRY_HOOK = ".git-hooks/agent-hooks/claude-code/area-guard.py"
#: The copy the entry runs inside, and the mark of a whole copy in the command that runs it.
FAIL_CLOSED = ".git-hooks/fail-closed/fail_closed.py"
COMPLETE_MARK = "# fail-closed: complete"

#: The entry runs for every tool, inside a fail-closed copy it checks is whole.
REGISTERED = 0
#: The settings file is unreadable, or names the hook nowhere.
NOT_REGISTERED = 1
#: The hook is named, but only for a list of tools: a call through any other tool is never asked about.
SOME_TOOLS_ONLY = 3
#: The entry is for every tool but runs without the fail-closed copy or without the mark of a whole one.
UNCHECKED_COPY = 4
#: The states in which the guard is registered for every tool: doctor.sh counts both as registered.
REGISTERED_FOR_EVERY_TOOL = (REGISTERED, UNCHECKED_COPY)


def state_of(settings: object) -> int:
    """How the settings (the JSON a Claude Code settings file holds) register the entry hook: one of the
    constants above. Anything that is not a settings object registers nothing."""
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    groups = [g for g in (hooks.get("PreToolUse", []) if isinstance(hooks, dict) else [])
              if isinstance(g, dict) and any(ENTRY_HOOK in h.get("command", "") for h in g.get("hooks", []) if isinstance(h, dict))]
    if not groups:
        return NOT_REGISTERED
    every = [g for g in groups if g.get("matcher") in ("*", "", None)]
    if not every:
        return SOME_TOOLS_ONLY
    commands = [h.get("command", "") for g in every for h in g.get("hooks", []) if isinstance(h, dict)]
    return REGISTERED if any(FAIL_CLOSED in c and COMPLETE_MARK in c for c in commands) else UNCHECKED_COPY


def main(arguments: list[str]) -> int:
    """`guard_registration.py <settings file>`: exit with the state of the file (NOT_REGISTERED when unreadable)."""
    try:
        with open(arguments[0], encoding="utf-8") as handle:
            return state_of(json.load(handle))
    except (OSError, ValueError, IndexError):
        return NOT_REGISTERED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
