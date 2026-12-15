"""Whether a command starts a Claude Code session of its own, and which files are Claude Code's settings,
for the entry guard (`area-guard.py`).

A session an agent starts by hand has its own hooks, settings folder and environment: it can leave the
guard's hooks out (`CLAUDE_CONFIG_DIR`, `--setting-sources`, `--settings`), or run with the guard's
settings, marks and work folder swapped for its own (`GUARD_CONFIG_DIR`, `AREA_GUARD_STATE`,
`GUARD_WORK_FOLDER`, `AGENT_CHILD`). A settings file an agent writes can switch the hooks off for the
session that reads it (`disableAllHooks`). So the guard refuses the call that starts a session, whatever
the environment and the flags say, and the call that writes a settings file, whatever it writes.

Only the words of a command are read here: the judgements take no file, no state and no environment, so a
test calls them directly. `area-guard.py` reads the command line into words and the files it runs, and asks
`session_started_by` about each program it finds; it asks `is_claude_settings` about each path a call writes.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

#: The first arguments of `claude` that start no session: they print and end. A variable set before the
#: program does not change that, so `CLAUDE_CONFIG_DIR=<dir> claude doctor` passes too.
HELPER_ARGUMENTS = frozenset({"--version", "-v", "--help", "-h", "doctor", "update"})
#: The package `npx`, `bunx` and `pnpm dlx` run to start a session.
PACKAGE = "@anthropic-ai/claude-code"
#: The file of the launcher of a machine's agents, which starts a session with the settings of its account.
LAUNCHER_FILE = "claude-launch.py"
#: The distribution script: it copies the one settings truth into every config folder.
DISTRIBUTION_SCRIPT = "sync-claude-settings.sh"

_NODE_RUNNERS = frozenset({"node", "bun", "deno"})
_PYTHON = re.compile(r"python[\d.]*")
_CLI_OF_PACKAGE = re.compile(r"claude-code/(?:cli|bin)|" + re.escape(PACKAGE))
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=.*", re.S)
_SETTINGS_NAME = re.compile(r"settings[^/]*\.json")
#: The folder a project's or an account's Claude Code settings sit in: `.claude`, `.claude-work`, ...
_SETTINGS_FOLDER_PREFIX = ".claude"

SESSION_WHY = ("a session it starts has its own hooks, settings and environment, so it can leave the guard "
               "out or swap the guard's settings, marks and owner. Open a tab with `tabs new` "
               "(`claude --version`, `-h`, `doctor` and `update` start no session and pass)")
SETTINGS_WHY = ("Claude Code's settings (the hooks and `disableAllHooks` among them) are written by the "
                "operator or by the distribution script `sync-claude-settings.sh`")


def session_started_by(words: list[str], launchers: frozenset[str] = frozenset()) -> str | None:
    """What a simple command starts of a Claude Code session, named as the command spells it, or None.
    `words` start at the program (a variable, `env`, `sudo`, `nice` ... already taken off). `launchers` are
    the names of the commands that start an agent's session from a shell: one is named like the agent's
    folder, so the caller hands over the names of the folders of the agents.

    The session starters are `claude` (by name or by path), the package run by `npx` or `bunx`
    (`program_words` hands it over as the program), a runtime that runs the package's `cli`, the
    launcher file and a command of `launchers`. The first three start none when their first argument is one of
    HELPER_ARGUMENTS (`claude --version`); the launcher file and a launcher start one whatever they are given."""
    if not words:
        return None
    name = os.path.basename(words[0]).casefold()
    if name == "claude" or words[0].startswith(PACKAGE):
        return _unless_helper(words[0], words[1:])
    if name in _NODE_RUNNERS:
        at = next((i for i, word in enumerate(words[1:], 1) if _CLI_OF_PACKAGE.search(word)), None)
        return None if at is None else _unless_helper(f"{words[0]} {words[at]}", words[at + 1:])
    if name == LAUNCHER_FILE or (_PYTHON.fullmatch(name) and any(
            os.path.basename(word) == LAUNCHER_FILE for word in words[1:3])):
        return LAUNCHER_FILE
    if words[0] in launchers or os.path.basename(words[0]) in launchers:
        return words[0]
    return None


def only_looks_up(words: list[str]) -> bool:
    """Whether a simple command, as it is written (a variable before it, `command` first), only asks where a
    program is (`command -v claude`): the words after `command -v` name a program and start none."""
    program = [word for word in words if not _ASSIGNMENT.fullmatch(word)]
    return program[:1] == ["command"] and program[1:2] in (["-v"], ["-V"])


def _unless_helper(spelled: str, arguments: list[str]) -> str | None:
    """`spelled` when the arguments start a session, None when they only print (HELPER_ARGUMENTS)."""
    return None if arguments[:1] and arguments[0] in HELPER_ARGUMENTS else spelled


def is_claude_settings(path: Path) -> bool:
    """Whether a path is a Claude Code settings file: `settings*.json` in a folder named `.claude*`
    (a project's `.claude/settings.json` and `settings.local.json`, an account's `~/.claude/settings.json`
    and `~/.claude-work/settings.json`), in whatever folder. The name is compared without case: a file
    system may fold it."""
    return bool(_SETTINGS_NAME.fullmatch(path.name.casefold())) \
        and path.parent.name.casefold().startswith(_SETTINGS_FOLDER_PREFIX)
