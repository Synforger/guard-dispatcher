"""The variables a command line sets for the programs it runs, for area-guard.py's reading of the Python code
those programs run: a path the code builds from a variable is judged with the guard's own environment, which
is the session's, unless the command line puts the variable somewhere else.

`K=v prog`, `export K=v; prog`, `env K=v prog`, `env -u K prog`, `unset K` and `env -i prog` all make the
value the program sees differ from the one the guard sees. The reading is by the text of the command line, so a
name is taken as set wherever an assignment of it is written, quoted or not.
"""

from __future__ import annotations

import re

#: What stands for every variable: the environment is emptied or replaced.
ALL = "*"
#: A word that assigns a variable: `K=v`, `K+=v`.
_ASSIGNMENT = re.compile(r"(?<![\w\-./$])([A-Za-z_]\w*)\+?=")
#: The variables `unset K L` and `env -u K` / `env --unset=K` take away.
_UNSET = re.compile(r"\bunset\s+(?:-[fv]\s+)?((?:[A-Za-z_]\w*\s*)+)|\s(?:-u\s*|--unset[= ])([A-Za-z_]\w*)")
#: `env -i` / `env --ignore-environment` / `env -`, which start the program with no variable.
_CLEARED = re.compile(r"\benv\b[^;&|\n]*\s(?:-i|--ignore-environment|-)(?=\s|$)")


def set_in(command: str) -> frozenset[str]:
    """The names of the variables `command` sets, or ALL when it empties the environment."""
    if _CLEARED.search(command):
        return frozenset({ALL})
    names = set(_ASSIGNMENT.findall(command))
    for unset in _UNSET.finditer(command):
        names.update((unset[1] or unset[2]).split())
    return frozenset(names)
