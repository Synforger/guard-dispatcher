"""Which words of a command line name a place it only reads, runs or stands in.

area-guard.py holds what a command writes into an area's folders to that area's word list
(writing_parts). A path names folders, whose names such a list may hold, and most paths of a line are
no part of what it writes. writing_parts asks here which words it may leave out: the folder of a `cd`
when no command read can write where it stands (prints_no_folder), and, for a command whose output
reaches no area, the paths it only reads or runs (read_paths). Any doubt keeps the word.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Sequence
from typing import NamedTuple

import calls
from calls import Call
from programs import registry
from shell_commands import ASSIGNMENT, PIPES
from untold_writes import UNREAD, writes_a_file

#: The programs that cannot write the name of the folder they stand in: what they write is what their
#: words, their input or the files they read hold. `cd` and `sed` have conditions of their own.
CANNOT_TELL_FOLDER = frozenset({"cat", "cp", "echo", "egrep", "fgrep", "grep", "head", "ls", "mkdir", "mv",
                                "printf", "rm", "tail", "tee", "test", "touch", "wc"})
#: Those of them whose words may be a pattern of their own (`.*`), which names no file.
TAKE_PATTERNS = frozenset({"egrep", "fgrep", "grep"})
#: What in a command line's text tells a folder it stands or stood in, or runs a command inside another.
TELLS_FOLDER = re.compile(
    r"PWD|DIRSTACK|CDPATH|BASH_EXECUTION_STRING|/proc/|`|\$\(|[<>]\(|\$\{!|\$\{?_(?![A-Za-z0-9_])|~[-+0-9]"
    r"|(?<![\w./-])(?:pwd|dirs)(?![\w./-])"
    r"|(?:(?<=[\s/'\"=:{,])|^)\.\.(?=$|[\s/'\";|&)<>},])", re.M)
#: A pattern that matches `..`, the folder above (`.*`, `.?`).
DOT_PATTERN = re.compile(r"(?:^|/)\.[*?\[]")
#: What writes words of other commands of the line wherever it stands: `$_` the last word of the one before,
#: `$BASH_EXECUTION_STRING` the whole line.
WRITES_THE_LINE = re.compile(r"\$\{?_(?![A-Za-z0-9_])|BASH_EXECUTION_STRING")
_ADDRESS = r"(?:\d+|\$|/(?:\\.|[^/\\\n])*/I?)"
#: One command of a `sed` script that writes nothing but lines: print, delete, quit, the line number, or
#: a substitution with no `e` or `w` flag. GNU sed's `e` runs a command and its `F` writes a file name.
PLAIN_SED_COMMAND = re.compile(
    rf"\s*(?:{_ADDRESS}(?:\s*,\s*\+?{_ADDRESS})?)?\s*!?\s*"
    r"(?:[pdq=]|s([^\\\n\w\s])(?:\\.|(?!\1)[^\\\n])*\1(?:\\.|(?!\1)[^\\\n])*\1[gpiIm0-9]*)")
SED_SEPARATOR = re.compile(r"\s*(?:[;\n][\s;]*|$)")
#: `-i` of `sed` run together with other flags (`-ni`).
BUNDLED_IN_PLACE = re.compile(r"-[nErsz]+[iI]")
#: The options of `sed` that neither give a script nor name a file of one.
SED_FLAGS = re.compile(r"-[nErsz]+|-[iI].*|--in-place(?:=.*)?|--quiet|--silent|--regexp-extended|--")


class Command(NamedTuple):
    """One command of a line."""

    words: Sequence[str]
    program: Sequence[str]                  # its words from its program on
    redirects: Sequence[tuple[str, str]]
    ended_by: str


def _plain_script(script: str) -> bool:
    at = 0
    while at < len(script):
        found = PLAIN_SED_COMMAND.match(script, at)
        separator = found and SED_SEPARATOR.match(script, found.end())
        if not separator:
            return False
        at = separator.end()
    return True


def _plain_sed(args: Sequence[str]) -> bool:
    """Whether every script of a `sed` call is read and writes no name (PLAIN_SED_COMMAND)."""
    scripts: list[str] = []
    operands: list[str] = []
    words = iter(args)
    for word in words:
        if re.fullmatch(r"-[nErsz]*e", word):
            scripts.append(next(words, ""))
        elif word.startswith("--expression="):
            scripts.append(word.partition("=")[2])
        elif SED_FLAGS.fullmatch(word):
            continue
        elif word.startswith("-"):
            return False                    # `-f`, a script in a file, and whatever else is not known
        elif word:
            operands.append(word)
    if not scripts:
        scripts = operands[:1]
    return bool(scripts) and all(map(_plain_script, scripts))


def _cannot_write_its_folder(command: Command, system: frozenset[str]) -> bool:
    words, program, redirects, ended_by = command
    if not words:           # what closes a group carries the output of the commands in it
        return not writes_a_file(redirects) and ended_by not in PIPES
    if not program:
        return all(ASSIGNMENT.match(word) and not UNREAD.search(word) for word in words)
    if len(program) != len(words) or os.path.dirname(program[0]) not in system:
        return False
    tool, args = os.path.basename(program[0]), program[1:]
    if tool == "cd":        # it prints the folder it goes to when told `-` or led by CDPATH
        return "-" not in args and not writes_a_file(redirects) and ended_by not in PIPES
    if tool == "sed":
        return _plain_sed(args)
    if tool not in CANNOT_TELL_FOLDER:
        return False
    return tool in TAKE_PATTERNS or not any(DOT_PATTERN.search(word) for word in args)


def prints_no_folder(text: str, commands: Iterable[Command], *, system: frozenset[str]) -> bool:
    """Whether none of the commands can write the name of a folder the line stands in. `text` is the
    command line as the shell expands it (no quoted heredoc's body), `system` the folders of the
    machine's own programs."""
    return not TELLS_FOLDER.search(text) and all(_cannot_write_its_folder(command, system) for command in commands)


def _only_reads(program: Sequence[str], system: frozenset[str],
                writes_no_file: Callable[[list[str], bool], bool]) -> bool:
    """Whether the program table knows the call only reads what it is handed."""
    if os.path.dirname(program[0]) not in system:
        return False
    tool = os.path.basename(program[0])
    if writes_no_file(list(program), False) or tool in registry.names_with("reads", only=True):
        return True
    options = registry.words_of(tool, "writes", "when_option_prefix")      # `sed` writes with `-i` alone
    return bool(options) and tool in registry.names_with("reads", prints="all") \
        and not any(word.startswith(tuple(options)) or BUNDLED_IN_PLACE.match(word) for word in program[1:])


def _is_there(word: str, here: str, check: Callable[[str], bool]) -> bool:
    value = word.partition("=")[2] if word.startswith("--") else word
    return bool(value) and not value.startswith("-") and check(os.path.join(here, value))


def read_paths(program: Sequence[str], here: str, fed: Sequence[str], *, system: frozenset[str],
               writes_no_file: Callable[[list[str], bool], bool]) -> frozenset[int]:
    """The places in a command of the words that name a file or folder that is there and that it only
    reads or runs: every one for a program the table knows to only read (`writes_no_file` answers for
    those that take no option that writes), else the program and the file of code it runs alone -- a
    script may write what it is handed, its own path too (`keep.py keep.py`)."""
    if not program:
        return frozenset()
    if _only_reads(program, system, writes_no_file):
        return frozenset(at for at, word in enumerate(program) if at and _is_there(word, here, os.path.exists))
    run = {0} if "/" in program[0] else set()
    if sources := calls.read(Call(tuple(program), here, tuple(fed))).sources:
        at = len(program) - len(sources[0].arguments) - 1
        if at >= 0:
            run.add(at)
    return frozenset(at for at in run if _is_there(program[at], here, os.path.isfile))
