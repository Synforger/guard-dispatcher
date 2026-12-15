"""Whether a command line gives what it runs a variable that changes what the program does, for the entry guard
(`area-guard.py`, through `agent_tooling`): a script of an agent's tools is read as the file holds it, so a run
that puts other code under it (`BASH_ENV=<a script that writes> bash test.sh`, `PATH=<made-up programs>:$PATH
bash test.sh`) is not the run the file says.

Pure judgement of the command line's text: it reads no file and asks no one.
"""

from __future__ import annotations

import functools
import re

from calls.shell_assignments import steps

#: The variables that change what a program does without a word of the program's own code: the files a shell
#: reads as it starts (BASH_ENV, ENV), where a program's name is looked up (PATH), the shell's options and what
#: it runs at each prompt or trace (SHELLOPTS, BASHOPTS, PS4, PROMPT_COMMAND), the functions an environment
#: brings in (BASH_FUNC_*), and what the loader and the runtimes load (LD_*, DYLD_*, PYTHONPATH, PYTHONSTARTUP,
#: PYTHONHOME, NODE_OPTIONS).
GIVEN_VARIABLE = re.compile(r"(?:BASH_ENV|ENV|PATH|SHELLOPTS|BASHOPTS|PS4|PROMPT_COMMAND|LD_\w*|DYLD_\w*"
                            r"|PYTHONPATH|PYTHONSTARTUP|PYTHONHOME|NODE_OPTIONS|BASH_FUNC_.*)\+?")
#: What the reading of assignments (calls.shell_assignments) does not tell: a function put in the environment
#: (`export -f`, `declare -fx`, `env 'BASH_FUNC_x%%=…'`), and a name an expansion spells (`env "$name=/x"`).
HIDDEN_ASSIGNMENT = re.compile(r"BASH_FUNC_|\$[^\s=;|&)]*=|\b(?:export|declare|typeset)\b[^;&|\n]*\s-[A-Za-z]*f")


@functools.lru_cache(maxsize=None)
def gives_variables(command: str) -> bool:
    """Whether a command line sets, anywhere, a variable of GIVEN_VARIABLE (in front of a command, in `env`, in
    `export` or `declare`, in an earlier command of the line, in a command line it hands on), puts a function in
    the environment, or runs what the reading of assignments cannot follow (`eval`, `source`)."""
    for step in steps(command):
        if step.kind == "opaque" or (step.kind == "set" and GIVEN_VARIABLE.fullmatch(step.word.partition("=")[0])):
            return True
    return HIDDEN_ASSIGNMENT.search(command) is not None
