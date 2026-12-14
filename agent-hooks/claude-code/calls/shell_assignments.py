"""The words a command line's shell takes as assignments, and what may move the shell between them, in the order they
run, read by the reader of shell_commands. An assignment is what stands before the program of a command (past keywords
and the programs that run the next words, `env` and `sudo` with their options included) and the operands of `export`,
`declare` and the like. A word anywhere else -- an argument, a quoted string handed to a program, the text an `echo`
writes -- sets nothing and is none.

A value that spells the folder it was set in (`$PWD`) is filled there, so the moves are told beside the assignments.

Every command line the line runs is read: a substitution, `eval` and `env -S`, what `find -exec` runs, a shell's
`-c` string, the text a shell is fed on standard input, and a file the line writes and then has a shell run. Asked
by the imports of a Python call (calls/python_imports.py).
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from typing import NamedTuple

from calls.languages import SHELL
from shell_commands import ASSIGNMENT, NESTED, WRITES, Word, _tokens, program_of

#: The builtins whose operands are assignments.
DECLARING = frozenset({"declare", "export", "local", "readonly", "typeset"})
#: The option that hands a shell its command line, alone or among other letters (`-lc`).
COMMAND_OPTION = re.compile(r"-[A-Za-z]*c")
#: The builtins that run a file in the shell itself.
SOURCING = frozenset({".", "source"})
#: The programs whose words are the text they write out.
ECHOES = frozenset({"echo", "printf"})
#: The builtins that move the shell to a folder their words name.
MOVING = frozenset({"cd", "popd", "pushd"})


class Step(NamedTuple):
    """One thing a command line does that bears on what a variable holds."""

    kind: str           # "set", "move" (a builtin of MOVING), "opaque" (`eval`, `source`) or "function" (one is defined)
    word: str           # the assignment; the folder a move names, "~" where it names none
    handed: bool        # in a command line the line hands on: a substitution, `-c`, `eval`, a heredoc, a file


def steps(line: str, depth: int = 0, written: dict[str, list[str]] | None = None) -> Iterator[Step]:
    """Each Step of `line`, in the order it is read. A line with an unclosed quote gives none: the shell runs no such
    line. `written` is the text the line around this one has written to files, by file name."""
    if depth > NESTED:
        return
    try:
        tokens = _tokens(line)
    except ValueError:
        return
    written = {} if written is None else written
    words: list[Word] = []
    fed: list[str] = []
    targets: list[str] = []     # the files the command's output goes to
    at = 0
    while at <= len(tokens):
        token = tokens[at] if at < len(tokens) else ("control", ";")
        if token[0] == "word":
            words.append(token[1])
        elif token[0] == "inner":
            yield from steps(token[1], depth + 1, written)
        elif token[0] == "redirect":
            target = tokens[at + 1] if at + 1 < len(tokens) else None
            if target is not None and target[0] in ("word", "heredoc"):
                at += 1
                # a heredoc's body and a here-string are what the command reads; another target is a file's name
                if target[0] == "heredoc" and target[1][0] is not None:
                    fed.append(str(target[1][0]))
                elif token[1] == "<<<":
                    fed.append(str(target[1]))
                elif token[1] in WRITES:
                    targets.append(str(target[1]))
                elif token[1] == "<":
                    fed += written.get(os.path.basename(str(target[1])), [])
        elif token[0] == "control" or words:    # an operator, or a line break that ends a command
            if words and (str(words[0]) == "function" or tokens[at:at + 2] == [("control", "("), ("control", ")")]):
                yield Step("function", "", depth > 0)
            yield from _of_command(words, fed, depth, written)
            _keep(words, fed, targets, written)
            words, fed, targets = [], [], []
        at += 1


def _keep(words: list[Word], fed: list[str], targets: list[str], written: dict[str, list[str]]) -> None:
    """Keep the text one command writes to files: what it is fed (`cat > f <<EOF`, `tee f <<EOF`), and the words
    an `echo` or a `printf` writes out. A file is known by its name alone, whatever folder it is spelled from."""
    program = program_of(words)[0] if words else []
    name = os.path.basename(program[0]) if program else ""
    if name == "tee":
        targets = [*targets, *(str(word) for word in program[1:] if not word.startswith("-"))]
    texts = [*fed, " ".join(map(str, program[1:]))] if name in ECHOES else fed
    for target in targets:
        written.setdefault(os.path.basename(target), []).extend(texts)


def _of_command(words: list[Word], fed: list[str], depth: int, written: dict[str, list[str]]) -> Iterator[Step]:
    """The steps of one simple command and of the command lines it hands on."""
    if not words or depth > NESTED:
        return
    program, lines, nested = program_of(words)
    start = next((place for place, word in enumerate(words) if program and word is program[0]), len(words))
    # A word handed on as a command line (`eval "X=1 y"`) is that line, read below, not an assignment here.
    yield from (Step("set", str(word), depth > 0) for word in words[:start]
                if word not in lines and ASSIGNMENT.fullmatch(word))
    codes = list(lines)
    if program:
        name = os.path.basename(program[0])
        if name in DECLARING:
            yield from (Step("set", str(word), depth > 0) for word in program[1:] if ASSIGNMENT.fullmatch(word))
        elif name in MOVING:
            named = (str(word) for word in program[1:] if word == "-" or not word.startswith("-"))
            yield Step("move", "~" if name == "popd" else next(named, "~"), depth > 0)
        elif name == "eval" or name in SOURCING:
            yield Step("opaque", "", depth > 0)
        ran = [program[0]]      # a file run by its own path
        if SHELL.fullmatch(name):
            codes += [code for option, code in zip(program[1:], program[2:]) if COMMAND_OPTION.fullmatch(option)][:1]
            codes += fed
        if SHELL.fullmatch(name) or name in SOURCING:
            ran += program[1:]
        codes += [text for word in ran for text in written.get(os.path.basename(word), [])]
    for code in codes:
        yield from steps(str(code), depth + 1, written)
    for inner in nested:
        yield from _of_command(list(inner), [], depth + 1, written)
