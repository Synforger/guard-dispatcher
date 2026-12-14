"""Whether code that a command hands to an interpreter loads or runs what is behind the door that sets a tier aside.

Called by area-guard.py (tier_door_call). Reads the code as text and touches nothing. Python code is read by its
syntax: only an import (an import statement, a call that loads a module or a file of code by name) or a call that
runs the door's file counts, and a name that stands in a string or a path only to be opened, searched for or
printed does not. Code that is not Python, or cannot be read as Python, is judged by the words in it, which stops
more than it needs to.
"""

from __future__ import annotations

import ast
import re
import warnings

#: The modules behind the door, as a word in code that is not read by its syntax.
DOOR_WORDS = re.compile(r"\btier_archive(?:_plan|_checks)?\b")
#: A name that is one of the door's modules or files as an import or a load spells it: `tier_archive`,
#: `pkg.tier_archive_checks`, `/path/tier_archive.py`.
DOOR_NAME = re.compile(r"(?:^|[./])tier_archive(?:_plan|_checks)?(?:\.py)?$")
#: The door's file where a command line or a path names it: `tier-archive.sh`, `/path/tier_archive.py`, in a longer string too.
DOOR_FILE = re.compile(r"(?:^|[\s/])tier[-_]archive\.(?:py|sh)(?:\s|$)")
#: The calls that load a module, or a file of code, by the name they are given.
LOADING_CALLS = frozenset({"import_module", "__import__", "run_module", "run_path", "spec_from_file_location",
                           "SourceFileLoader"})
#: The calls that run a program or a command line.
RUNNING_CALLS = frozenset({"run", "Popen", "call", "check_call", "check_output", "system", "popen", "execv", "execve",
                           "execvp", "execvpe", "execl", "execlp", "spawnv", "spawnl", "spawnvp"})


def loads_door(code: str, *, python: bool) -> bool:
    """Whether the code loads or runs the door: by an import or a run of its file (Python), or, for other code, by naming it."""
    tree = _parsed(code) if python else None
    if tree is None:
        return bool(DOOR_WORDS.search(code))
    return any(_loads(node) for node in ast.walk(tree))


def _loads(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(DOOR_NAME.search(alias.name) for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        return bool(DOOR_NAME.search(node.module or "")) or any(DOOR_NAME.search(alias.name) for alias in node.names)
    if isinstance(node, ast.Call):
        function = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        given = [*node.args, *(keyword.value for keyword in node.keywords)]
        if function in LOADING_CALLS:
            return any(_is_string(argument, DOOR_NAME) for argument in given)
        if function in RUNNING_CALLS:
            return any(_is_string(inside, DOOR_FILE) for argument in given for inside in ast.walk(argument))
    return False


def _is_string(node: ast.AST, pattern: re.Pattern[str]) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and bool(pattern.search(node.value))


def _parsed(code: str) -> ast.Module | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return None
