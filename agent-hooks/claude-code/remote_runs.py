"""`tabs remote-run`, for the entry guard (`area-guard.py`).

`tabs remote-run <machine> ... -- <command...>` has another machine's backend run a command in a throwaway
worktree and hand the end of its log back to the tab that called. The other machine's guard does not see that
command, so a tab that has read inside a boundary, or stands in one, could have a command there read what it
may not and carry the text home as the log. The guard refuses the call on the calling side (`refusal`), and a
machine that accepts calls has the client ask this guard about the command before it runs (README, *A command
run for another machine*): that call carries a session id made of `SESSION_PREFIX` and a run id.

Only the words of a command are read here: the judgements take no file, no state and no environment, so a test
calls them directly. `area-guard.py` reads the command line into words and asks `starts` about each program it
finds, the way it asks `nested_claude.session_started_by`.
"""

from __future__ import annotations

import os

#: What a session id of a command run for another machine starts with: the client makes one session for each run.
SESSION_PREFIX = "remote-run-"
#: The subcommand of `tabs` that runs a command on another machine.
SUBCOMMAND = "remote-run"
#: The one option `tabs` takes before its subcommand, and that it takes a value.
AGENT_DIR = "--agent-dir"

NAME = "tabs remote-run"

STOPPED = ("area-guard: `tabs remote-run` is stopped: {why}. The command it runs on the other machine is not seen by "
           "that machine's guard, so it could read there what this session may not and bring it back as the log. "
           "Run it from a new tab opened in a folder outside every boundary")
NO_WORK_FOLDER = ("area-guard: a command run for another machine (session {session}) names no work folder "
                  f"(`GUARD_WORK_FOLDER`), so which boundaries it may read inside is not told: the client sets it to "
                  f"the folder the command runs in")
GIVES_INPUT = ("area-guard: a command run for another machine is refused rather than narrowed: {what} would have to "
               "be changed to let it run, and the client runs only what it asked about")


def is_run_session(session: str) -> bool:
    """Whether a session id is the one of a command run for another machine."""
    return session.startswith(SESSION_PREFIX)


def starts(words: list[str]) -> str | None:
    """`tabs remote-run` when a simple command is the call (`words` start at the program, with a variable, `env`,
    `sudo`, `nice` ... already taken off), or None. `tabs` takes `--agent-dir <folder>` before its subcommand."""
    if not words or os.path.basename(words[0]) != "tabs":
        return None
    rest = words[1:]
    while rest:
        head = rest[0]
        if head == AGENT_DIR:
            rest = rest[2:]
        elif head.startswith(AGENT_DIR + "=") or (head.startswith("-") and head != "--"):
            rest = rest[1:]
        else:
            break
    return NAME if rest[:1] == [SUBCOMMAND] else None


def stopped_for(held: set[str], standing: str | None) -> str | None:
    """Why the call is refused, or None: the session has read inside `held` (the boundaries it read, counting the
    call itself, `_exempt` and what is in no area left out), or it stands in the boundary `standing` names."""
    if held:
        return STOPPED.format(why=f"this session has read inside {', '.join(sorted(held))}")
    if standing:
        return STOPPED.format(why=f"the call is made from a folder inside {standing}")
    return None
