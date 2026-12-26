"""Whether a command line is the only text its commands can be read from: none of them hands on another text (a
script, a `-c` string, `eval`, a function's body) from which the guard could read a command of its own.
Asked by calls.syntax_only, whose judgement holds only for the text it looked at.

What such a text sets (a PATH, NODE_OPTIONS, a function by the program's name) is not on the line, so a check
read from it cannot be told from a run. The answer is therefore a list of what is known to hand on nothing:
checks, a few programs that run nothing they are handed, and Python code that can start no program and imports
no file from where the line stands. Anything else, and a line that cannot be read, answers no.

It reads files only to learn what such Python code would import.
"""

from __future__ import annotations

import functools
import os
import re
from collections.abc import Callable, Iterator, Sequence

from calls import python_imports
from calls.languages import PYTHON
from shell_commands import ASSIGNMENT, ENDS, HEADERS, LEADS, NESTED, Word, _commands, _tokens

#: Programs that run nothing they are handed, whatever their words.
RUNS_NOTHING = frozenset({"[", "cat", "cd", "echo", "false", "grep", "head", "ls", "printf", "pwd", "tail", "test",
                          "true", "wc"})
#: A word that sets, or names to be set (`for PATH in`, `read PATH`, `printf -v PATH`), where the programs are
#: looked up or what node loads first.
SETS_LOOKUP = re.compile(r"(?:PATH|path|NODE_OPTIONS)(?:\+?=|\[|$)")
#: The options of Python that may stand before code it is handed: none of them brings in other code.
PYTHON_FLAGS = frozenset({"-B", "-E", "-I", "-s", "-u"})


@functools.lru_cache(maxsize=None)
def hands_on_nothing(command: str, here: str, is_check: Callable[[str, tuple[str, ...]], bool]) -> bool:
    """Whether every command of the line `command`, which stands in `here`, is known to hand on no other text.
    `is_check` says whether a program with its arguments only checks syntax."""
    folders: list[str] | None = [here]         # where the line may stand; None once a `cd` goes where it does not spell
    try:
        for words, stdin in _each_command(command):
            if any(SETS_LOOKUP.match(word) for word in words):
                return False
            at = 0
            while at < len(words) and (words[at] in LEADS or ASSIGNMENT.fullmatch(words[at])):
                at += 1
            rest = words[at:]
            if not rest or rest[0] in HEADERS | ENDS:
                continue
            program, arguments = rest[0], tuple(rest[1:])
            if program == "cd":
                folders = _moved(folders, arguments)
            elif program in RUNS_NOTHING or is_check(program, arguments):
                continue
            elif not (PYTHON.fullmatch(program) and folders is not None
                      and _stays_alone(rest, stdin, folders, command)):
                return False
    except ValueError:          # a quote or a substitution left open: the line is not read
        return False
    return True


def _each_command(text: str, depth: int = 0) -> Iterator[tuple[list[Word], tuple[str, str] | None]]:
    """(the words, the standard input) of each simple command of `text`, those inside a substitution first."""
    if depth > NESTED:
        raise ValueError("nested too deep to be read")
    for words, stdin, inner in _commands(_tokens(text)):
        for code in inner:
            yield from _each_command(code, depth + 1)
        yield words, stdin


def _moved(folders: list[str] | None, arguments: Sequence[str]) -> list[str] | None:
    """`folders` with those a `cd` with `arguments` may come to, or None where the line does not spell it."""
    if folders is None or len(arguments) != 1 or arguments[0].startswith("-") or getattr(arguments[0], "expands", True):
        return None
    return [*folders, *(os.path.join(folder, os.path.expanduser(arguments[0])) for folder in folders)]


def _stays_alone(words: list[Word], stdin: tuple[str, str] | None, folders: list[str], command: str) -> bool:
    """Whether a Python of `words` runs only code the line spells, which can start no program and imports no
    file from any of `folders`."""
    arguments = words[1:]
    while arguments and arguments[0] in PYTHON_FLAGS:
        arguments = arguments[1:]
    if arguments[:1] == ["-c"] and len(arguments) > 1 and not arguments[1].expands:
        code = str(arguments[1])
    elif (not arguments or arguments[0] == "-") and stdin is not None and stdin[0] == "text":
        code = stdin[1]                 # "text" is what the line spells: a body the shell fills in is "unknown"
    else:
        return False                    # a file, a module, or code the line does not hold
    from code_writes import python as code_python      # loaded here: most lines hold no Python
    if code_python.reaches_out(code) is not None:
        return False
    for folder in folders:
        found = python_imports.of(tuple(words), folder, None, (code,), command)
        if found.files or found.unreadable:
            return False
    return True
