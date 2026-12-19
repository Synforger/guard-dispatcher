"""The variables and settings that swap the git, or the program git connects with, in a call that sends or fetches,
for the entry guard (`area-guard.py`, swapped_send): a `git` another folder of `PATH` finds first, `GIT_SSH_COMMAND`, a
proxy, a setting `-c` gives for one call, run a program no hook of the machine has read, so what the call does is not
what its words say. It is the same kind of way round the guard as a skip variable, and is refused in the same words.

A variable counts where a command line gives it to a call (`NAME=x git push`, `env NAME=x git push`) and where it
sets it for the commands after (`export`, `declare`, `printf -v`, `read`, `for`: calls.shell_assignments reads each).
`unset NAME`, `env -u NAME` and `env -i` take a variable away: they swap nothing.

Judgement of the words of a command: it reads no file and asks no one.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator

from calls.shell_assignments import Step, steps

#: The variables whose value is another git, another program git connects with, or another way to reach the remote.
NAMES = frozenset({
    "PATH", "GIT_SSH_COMMAND", "GIT_SSH", "GIT_SSH_VARIANT", "GIT_EXEC_PATH", "GIT_PROXY_COMMAND",
    "GIT_SSL_NO_VERIFY", "GIT_SSL_CAINFO", "GIT_SSL_CAPATH",
})
#: The ends of the names of proxy variables, in capitals and in small letters.
PROXY_ENDS = ("_PROXY", "_proxy")

#: A line that may name one: the cheap test before the line is read as steps.
MENTIONED = re.compile(r"\bPATH\b|\bGIT_(?:SSH|EXEC_PATH|PROXY_COMMAND|SSL_)|_(?:PROXY|proxy)\b")

#: The subcommands of git that send or fetch, and the words after `remote` and `submodule` that do.
SUBCOMMANDS = frozenset({"push", "fetch", "pull", "ls-remote", "clone"})
SUBCOMMANDS_WITH_WORD = {"remote": frozenset({"update"}), "submodule": frozenset({"update", "sync"})}

#: The settings a call may be given that swap the program git connects with, or the address it connects to: the
#: ssh and proxy commands, whether and how the certificate is checked, and the rewriting of an address.
SWAPPING_SETTING = re.compile(
    r"core\.(?:sshcommand|gitproxy)|http\.(?:.*\.)?(?:\w*proxy\w*|sslverify|sslcainfo|sslcapath)|url\..+",
    re.IGNORECASE)


#: A line in which a setting may be given to a git call: `-c key=value`, `--config-env`.
SETTING_GIVEN = re.compile(r"\bgit\b.*\s(?:-c\s*\S|--config-env)", re.DOTALL)


#: The folders of programs the machine itself keeps: a `PATH` of these alone finds no program that was made up.
SYSTEM_PROGRAM_FOLDERS = frozenset({"/bin", "/sbin", "/usr/bin", "/usr/sbin", "/usr/local/bin", "/opt/homebrew/bin"})


def names_system_programs(value: str) -> bool:
    """Whether a value of `PATH`, as the line spells it, names the machine's own program folders and nothing else (no
    variable, no folder of its own): `env -i PATH=/usr/bin:/bin git push` runs the git the machine keeps."""
    folders = value.split(":")
    return bool(value) and "$" not in value and all(folder in SYSTEM_PROGRAM_FOLDERS for folder in folders)


def swaps(name: str) -> bool:
    """Whether a variable of this name swaps what a send runs or connects with (the `+` of `NAME+=x` left out)."""
    name = name.rstrip("+")
    return name in NAMES or name.endswith(PROXY_ENDS)


def swapping_steps(command: str) -> list[Step]:
    """The steps of a command line that give a variable of `swaps` a value, in the order they stand. A step that takes
    a name away (`unset`) and a line that names none give none."""
    if not MENTIONED.search(command):
        return []
    return [step for step in steps(command)
            if step.kind == "set" and not step.removes and swaps(step.word.partition("=")[0])]


def fetches(words: list[str]) -> bool:
    """Whether the words of one command, its program first, are a git call that sends or fetches: `push`, `fetch`,
    `pull`, `ls-remote`, `clone`, `remote update`, `submodule update` and `submodule sync`."""
    if not words or os.path.basename(words[0]) != "git":
        return False
    sub, after = subcommand(words)
    return sub in SUBCOMMANDS or bool(set(after[:1]) & SUBCOMMANDS_WITH_WORD.get(sub, frozenset()))


def subcommand(words: list[str]) -> tuple[str, list[str]]:
    """(the subcommand of the words of one git command, the words after it), past the options before it. An option
    that takes its value as the next word (`-C`, `-c`, `--git-dir`, `--work-tree`, `--namespace`, `--config-env`,
    `--exec-path` with `=` only) is passed with it."""
    valued = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix", "--attr-source"}
    at = 1
    while at < len(words) and words[at].startswith("-"):
        at += 2 if words[at] in valued else 1
    return (words[at], words[at + 1:]) if at < len(words) else ("", [])


def swapping_settings(words: list[str]) -> Iterator[tuple[str, str]]:
    """(the key, the value) of the settings the words of one git call give it (`-c key=value`, `-ckey=value`,
    `--config-env key=VAR`) that swap what it connects with (SWAPPING_SETTING)."""
    at = 1
    while at < len(words) and words[at].startswith("-"):
        word = words[at]
        setting = None
        if word == "-c" or word == "--config-env":
            at += 1
            setting = words[at] if at < len(words) else ""
        elif word.startswith("--config-env="):
            setting = word.partition("=")[2]
        elif word.startswith("-c") and not word.startswith("--"):
            setting = word[2:]
        key, _, value = (setting or "").partition("=")
        if setting is not None and SWAPPING_SETTING.fullmatch(key):
            yield key, ("$" + value if word.startswith("--config-env") else value)
        at += 2 if word in ("-C", "--git-dir", "--work-tree", "--namespace") else 1
