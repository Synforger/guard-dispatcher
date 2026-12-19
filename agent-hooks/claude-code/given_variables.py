"""Whether a command line gives what it runs a variable that changes what the program does, for the entry guard
(`area-guard.py`, through `agent_tooling`): a script of an agent's tools is read as the file holds it, so a run
that puts other code under it (`BASH_ENV=<a script that writes> bash test.sh`, `PATH=<made-up programs>:$PATH
bash test.sh`) is not the run the file says.

Pure judgement of the command line's text: it reads no file and asks no one.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterator
from pathlib import Path

from calls.shell_assignments import Step, steps

#: The variables that change what a program does without a word of the program's own code: the files a shell
#: reads as it starts (BASH_ENV, ENV), where a program's name is looked up (PATH), the shell's options and what
#: it runs at each prompt or trace (SHELLOPTS, BASHOPTS, PS4, PROMPT_COMMAND), the functions an environment
#: brings in (BASH_FUNC_*), and what the loader and the runtimes load (LD_*, DYLD_*, PYTHONPATH, PYTHONSTARTUP,
#: PYTHONHOME, NODE_OPTIONS).
GIVEN_VARIABLE = re.compile(r"(?:BASH_ENV|ENV|PATH|SHELLOPTS|BASHOPTS|PS4|PROMPT_COMMAND|LD_\w*|DYLD_\w*"
                            r"|PYTHONPATH|PYTHONSTARTUP|PYTHONHOME|NODE_OPTIONS|BASH_FUNC_.*)\+?")
#: The variables whose value is a file of code a shell runs as it starts: Bash reads BASH_ENV when it is not
#: interactive, and a POSIX shell reads ENV when it is. Both count wherever a shell starts: which one a shell reads
#: depends on how it is called (`bash`, `sh`, `--posix`, `-i`), and the line does not tell.
STARTUP_VARIABLES = frozenset({"BASH_ENV", "ENV"})
#: What the shell makes of a value as it runs: a variable, a substitution.
UNSPELLED = re.compile(r"[$`]")
#: What the reading of assignments (calls.shell_assignments) does not tell: a function put in the environment
#: (`export -f`, `declare -fx`, `env 'BASH_FUNC_x%%=…'`), and a name an expansion spells (`env "$name=/x"`).
HIDDEN_ASSIGNMENT = re.compile(r"BASH_FUNC_|\$[^\s=;|&)]*=|\b(?:export|declare|typeset)\b[^;&|\n]*\s-[A-Za-z]*f")


def given(command: str) -> Iterator[Step]:
    """Each step of a command line that gives a variable (see `gives_variables`): an assignment of GIVEN_VARIABLE,
    and a command (`eval`, `source`) whose assignments the reading cannot follow. The one place the line is read for
    them: `gives_variables` and `startup_files` ask it."""
    for step in steps(command):
        if step.kind == "opaque" or (step.kind == "set" and GIVEN_VARIABLE.fullmatch(step.word.partition("=")[0])):
            yield step


@functools.lru_cache(maxsize=None)
def gives_variables(command: str) -> bool:
    """Whether a command line sets, anywhere, a variable of GIVEN_VARIABLE (in front of a command, in `env`, in
    `export` or `declare`, in an earlier command of the line, in a command line it hands on), puts a function in
    the environment, or runs what the reading of assignments cannot follow (`eval`, `source`)."""
    return next(given(command), None) is not None or HIDDEN_ASSIGNMENT.search(command) is not None


@functools.lru_cache(maxsize=None)
def sets_any(command: str, names: frozenset[str]) -> bool:
    """Whether a command line sets, anywhere `gives_variables` looks, one of `names` (an assignment, `export`,
    `env`, in an earlier command of the line or one it hands on), or runs what the reading of assignments cannot
    follow (`eval`, `source`, HIDDEN_ASSIGNMENT): then what the line does not say may be what the names change."""
    return any(step.kind == "opaque" or (step.kind == "set" and step.word.partition("=")[0].rstrip("+") in names)
               for step in steps(command)) or HIDDEN_ASSIGNMENT.search(command) is not None


@functools.lru_cache(maxsize=None)
def startup_files(command: str) -> tuple[str | None, ...]:
    """The file each BASH_ENV and ENV a command line sets, anywhere `gives_variables` looks, names, as the line
    spells it (`$HOME` and `~/` written out as the home folder). None for one the line does not spell out: a name an
    expansion or a substitution makes, and a value added to what the variable held (`BASH_ENV+=…`)."""
    files: list[str | None] = []
    for step in given(command):
        name, _, value = step.word.partition("=")
        if step.kind != "set" or name.rstrip("+") not in STARTUP_VARIABLES:
            continue
        home = str(Path.home())
        value = re.sub(r"(?<![\w/])~(?=/|$)", home, value.replace("${HOME}", home).replace("$HOME", home))
        files.append(None if name.endswith("+") or UNSPELLED.search(value) else value)
    return tuple(dict.fromkeys(files))
