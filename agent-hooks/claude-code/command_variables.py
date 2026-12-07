"""What a command line may change in the environment of the programs it runs, for area-guard.py's reading of
the Python code those programs run: a `subprocess` call is read as running a file (script_runs.py) only when
no command line around it puts the program or the home folder somewhere else.

A command TYPED in the call (or handed to a shell with `-c`, or on its standard input) is read narrowly:
a word that assigns a variable, `export`, `.`, `source`, `eval`, `env`, `read`, `printf -v`, `for`, `set -a`
and `BASH_ENV=` each may put any variable anywhere, so it makes ALL of them unknown. The text of a script file
is read for the variables it names only (`HOME=`, `PATH=`, ...): such a file sources and loops as a matter of
course (the startup script of an agent does), and a word it assigns that is no variable of WATCHED changes no
program the code starts.
"""

from __future__ import annotations

import re

#: What stands for every variable: the environment is emptied, replaced, or changed where it cannot be read.
ALL = "*"
#: The variables that decide which program a bare name starts, which home folder `~` is, and what a shell or
#: Python loads before it runs the file it is given.
WATCHED = frozenset({"HOME", "PATH", "BASH_ENV", "ENV", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"})
#: A word that assigns a variable: `K=v`, `K+=v`.
_ASSIGNMENT = re.compile(r"(?<![\w\-./$])([A-Za-z_]\w*)\+?=")
#: The variables `unset K L` and `env -u K` / `env --unset=K` take away.
_UNSET = re.compile(r"\bunset\s+(?:-[fv]\s+)?((?:[A-Za-z_]\w*\s*)+)|\s(?:-u\s*|--unset[= ])([A-Za-z_]\w*)")
#: `env -i` / `env --ignore-environment` / `env -`, which start the program with no variable.
_CLEARED = re.compile(r"\benv\b[^;&|\n]*\s(?:-i|--ignore-environment|-)(?=\s|$)")
#: A builtin or command that may set a variable whose name the text does not give: it is the head of a command
#: (after a separator or an opening bracket, a keyword, or another command's `-c` string's quote).
_UNBOUNDED = re.compile(
    r"(?:^|[;&|({\n'\"`]|\b(?:then|do|else|elif|if|while|until|!))\s*"
    r"(?:export|source|eval|env|read|for|\.|printf\s+-v|set\s+-[A-Za-z]*a)(?=[\s;|&)}\"'`]|$)|\bBASH_ENV=", re.M)
#: `export $(cat env.txt)`, `export "K"=v`, `declare -x K`, `typeset -x K`: a name made by expansion or quoting.
_DECLARE = re.compile(r"(?:^|[;&|({\n]|\b(?:then|do|else))\s*(?:declare|typeset|local|readonly)\b")


def set_in(command: str, *, typed: bool = True) -> frozenset[str]:
    """The names of the variables `command` sets, or ALL when it empties the environment or, for a command
    typed in the call (`typed`), uses a form that may set any variable (see the module's docstring). A script
    file's text (`typed` False) gives only the names it assigns, unsets or exports that are in WATCHED, or ALL
    when it empties the environment."""
    if _CLEARED.search(command):
        return frozenset({ALL})
    names = set(_ASSIGNMENT.findall(command))
    for unset in _UNSET.finditer(command):
        names.update((unset[1] or unset[2]).split())
    if typed:
        return frozenset({ALL}) if names or _UNBOUNDED.search(command) or _DECLARE.search(command) else frozenset()
    return frozenset(names & WATCHED) | (frozenset({ALL}) if "BASH_ENV=" in command else frozenset())
