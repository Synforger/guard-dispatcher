"""The words a command line's shell takes as assignments, and what may move the shell between them, in the order they
run, read by the reader of shell_commands. An assignment is what stands before the program of a command (past keywords
and the programs that run the next words, `env` and `sudo` with their options included) and the operands of `export`,
`declare` and the like. A word anywhere else -- an argument, a quoted string handed to a program, the text an `echo`
writes -- sets nothing and is none.

The shell writes a variable in other ways than an assignment, and each is a step too, with the value left unread (a
word the line does not spell): the names a builtin takes to write into (`printf -v`, `read`, `mapfile`, `readarray`,
`getopts`, `wait -p`, `unset`), the name of a `for` or `select` loop and of a `coproc`, a `{name}` that a redirection
fills with a file descriptor, an arithmetic that assigns (`let`, `(( ))`, `$(( ))`, `$[ ]`, the subscript of an
assigned array element, the value of a variable declared `-i`), a `${name:=word}` expansion, and the callback of
`mapfile -C`, which the shell runs as a command line. A name the line does not spell (`read "$n"`, `declare -n`)
or an expansion that assigns to one is an opaque step: what it writes cannot be followed.

A value that spells the folder it was set in (`$PWD`) is filled there, so the moves are told beside the assignments.

Every command line the line runs is read: a substitution, `eval` and `env -S`, what `find -exec` runs, a shell's
`-c` string, the text a shell is fed on standard input, and a file the line writes and then has a shell run. Asked
by the imports of a Python call (calls/python_imports.py).
"""

from __future__ import annotations

import os
import re
import shlex
from collections.abc import Iterable, Iterator
from typing import NamedTuple

from calls.languages import SHELL
from shell_commands import ASSIGNMENT, HEADERS, LEADS, NESTED, RUNTIME, WRITES, Word, _tokens, program_of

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


#: The value a step gives a variable a builtin writes: not spelled, for `startup_files` reads a `$` as a name the
#: line does not spell out.
UNREAD_VALUE = "$value"
#: A name a word spells; the word `UNSPELLED_NAME` stands for one an expansion makes.
NAME = re.compile(r"[A-Za-z_]\w*")
UNSPELLED_NAME = ""
#: The options of a builtin that take a value (a letter of a bundle, with the value attached or the next word).
READ_VALUED = "adinNptu"
MAPFILE_VALUED = "dnOsuCc"
WAIT_VALUED = "p"
#: The builtins that run a callback as a command line (`mapfile -C`), by the option that gives it.
CALLBACK_OPTION = "C"
#: An arithmetic expression that assigns: `name = `, `name op= `, `name++`, `++name`, with an optional subscript.
ARITHMETIC_OPERATOR = r"(?:(?:<<|>>|[-+*/%&^|])?=(?!=)|\+\+|--)"
ARITHMETIC_TARGET = re.compile(rf"(?<![\w$\]])({NAME.pattern})\s*(?:\[[^\]]*\]\s*)?{ARITHMETIC_OPERATOR}"
                               rf"|(?:\+\+|--)\s*({NAME.pattern})")
#: The same for a target an expansion spells (`$n = 1`, `${a}++`, `` `cmd` = 1 ``).
ARITHMETIC_UNSPELLED = re.compile(rf"(?:\$\w+|\$\{{[^}}]*\}}|`[^`]*`)\s*(?:\[[^\]]*\]\s*)?{ARITHMETIC_OPERATOR}")
#: An expansion that assigns: `${name:=word}`, `${name=word}`, `${name[sub]:=word}`; `${!name:=word}` assigns to
#: the variable `name` holds the name of.
EXPANSION_TARGET = re.compile(rf"\$\{{(!?)({NAME.pattern})(?:\[[^\]]*\])?:?=")
#: A word that assigns an element of an array (`name[sub]=value`, `name[sub]+=value`).
ELEMENT_ASSIGNMENT = re.compile(rf"({NAME.pattern})\[(.*)\]\+?=.*", re.S)
#: What may stand before a loop's variable or a coprocess's name: the words that begin a compound command.
LOOPS = frozenset({"for", "select"})


class Step(NamedTuple):
    """One thing a command line does that bears on what a variable holds."""

    kind: str           # "set", "move" (a builtin of MOVING), "opaque" (`eval`, `source`) or "function" (one is defined)
    word: str           # the assignment; the folder a move names, "~" where it names none
    handed: bool        # in a command line the line hands on: a substitution, `-c`, `eval`, a heredoc, a file
    before: str = ""    # for an assignment that stands before a program (`X=1 git push`): that program's words, as a line
    removes: bool = False   # a "set" that takes the name away (`unset`): it gives it no value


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
            if words and (opened := re.fullmatch(r"\{(\w+)\}", words[-1])):
                # `exec {name}>file` opens the file on a descriptor of the shell's choosing and puts its number in `name`
                yield from _written([opened.group(1)], depth)
            target = tokens[at + 1] if at + 1 < len(tokens) else None
            if target is not None and target[0] in ("word", "heredoc"):
                at += 1
                if target[0] == "word":
                    yield from _expanded(target[1], depth)
                elif target[1] and target[1][0] is not None:
                    # an unquoted heredoc's body is expanded as the command runs (the token does not say whether it was quoted)
                    yield from _expanded(str(target[1][0]), depth)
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
            if token == ("control", "(") and tokens[at + 1:at + 2] == [("control", "(")]:
                yield from _written(_arithmetic_targets(_arithmetic_text(tokens[at + 2:])), depth)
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
    running = shlex.join(map(str, program))
    yield from (Step("set", str(word), depth > 0, running) for word in words[:start]
                if word not in lines and ASSIGNMENT.fullmatch(word))
    codes = list(lines)
    yield from _written_around(words, depth)
    if program:
        name = os.path.basename(program[0])
        yield from _builtin_steps(name, program[1:], depth)
        codes += _callbacks(name, program[1:])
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


# --- what the shell's own commands write: the builtins, the loops, the arithmetic and the expansions ----------------

def _written_around(words: list[Word], depth: int) -> Iterator[Step]:
    """The steps of what a command's own words write besides its program's operands: an array element assigned in
    front of the program, the variable a `for` or a `select` loop runs through, the name a `coproc` gives, and a
    `${name:=word}` or an arithmetic expansion in any word the shell expands."""
    head = []
    for at, word in enumerate(words):
        if word in LEADS or ASSIGNMENT.fullmatch(word):
            continue
        if element := ELEMENT_ASSIGNMENT.fullmatch(word):
            yield from _written([element.group(1), *_arithmetic_targets(element.group(2))], depth)
            continue
        head = words[at:]
        break
    if head[:1] and head[0] in LOOPS and len(head) > 1:
        yield from _written(_named(head[1:2]), depth)
    elif head[:1] == ["coproc"] and len(head) > 1 and (len(head) == 2 or head[2] == "{"):
        yield from _written(_named(head[1:2]), depth)
    for word in words:
        yield from _expanded(word, depth)
    if any(word.startswith("$[") for word in words):
        # `$[ name=3 ]`: the lexer cuts it at its spaces, so the arithmetic is read from the words put together
        yield from _expanded(Word(" ".join(words), expands=True), depth)


def _builtin_steps(name: str, arguments: list[Word], depth: int) -> Iterator[Step]:
    """The steps of a builtin that writes the variables its arguments name (or, for `let`, the arithmetic they are)."""
    if name == "printf":
        yield from _written(_named(_printf_targets(arguments)), depth)
    elif name == "read":
        positionals, values, _ = _options(arguments, READ_VALUED)
        yield from _written(_named([*positionals, *(value for option, value in values if option == "a")] or ["REPLY"]),
                            depth)
    elif name in ("mapfile", "readarray"):
        positionals, _, _ = _options(arguments, MAPFILE_VALUED)
        yield from _written(_named(positionals[:1] or ["MAPFILE"]), depth)
    elif name == "getopts":
        yield from _written(_named(arguments[1:2]), depth)
    elif name == "wait":
        yield from _written(_named(value for option, value in _options(arguments, WAIT_VALUED)[1] if option == "p"), depth)
    elif name == "unset":
        positionals, _, letters = _options(arguments, "")
        if "f" not in letters:
            yield from _written(_named(positionals), depth, unread=False)
    elif name == "let":
        for argument in arguments:
            yield from _written(_arithmetic_targets(argument), depth)
    elif name in DECLARING:
        positionals, _, letters = _options(arguments, "")
        if "n" in letters and name != "export":
            yield Step("opaque", "", depth > 0)       # a name reference writes whatever it refers to
        for operand in positionals:
            if element := ELEMENT_ASSIGNMENT.fullmatch(operand):
                yield from _written([element.group(1), *_arithmetic_targets(element.group(2))], depth)
            elif "i" in letters and "=" in operand:
                yield from _written(_arithmetic_targets(operand), depth)


def _callbacks(name: str, arguments: list[Word]) -> list[str]:
    """The command lines `mapfile` runs as its callbacks (`-C`)."""
    if name not in ("mapfile", "readarray"):
        return []
    return [str(value) for option, value in _options(arguments, MAPFILE_VALUED)[1] if option == CALLBACK_OPTION]


def _options(arguments: list[Word], valued: str) -> tuple[list[Word], list[tuple[str, Word]], str]:
    """(the operands, the (letter, value) of each option that takes a value, every option letter) of a builtin's
    arguments. Options stand before the first operand; a bundle ends at a letter that takes a value, which is the rest
    of the word or the next word."""
    operands: list[Word] = []
    values: list[tuple[str, Word]] = []
    letters = ""
    at = 0
    while at < len(arguments):
        word = arguments[at]
        at += 1
        if word == "--":
            operands += arguments[at:]
            break
        if not word.startswith(("-", "+")) or len(word) == 1:
            operands += [word, *arguments[at:]]
            break
        for place, letter in enumerate(word[1:], 1):
            letters += letter
            if letter in valued:
                rest = word[place + 1:]
                if not rest and at < len(arguments):
                    rest, at = arguments[at], at + 1
                values.append((letter, Word(rest)))
                break
    return operands, values, letters


def _printf_targets(arguments: list[Word]) -> list[Word]:
    """The variable `printf -v` writes (`-v name`, `-vname`): printf takes its options before its format."""
    options = []
    at = 0
    while at < len(arguments) and arguments[at].startswith("-") and len(arguments[at]) > 1:
        word = arguments[at]
        at += 1
        if word == "--":
            break
        if word.startswith("-v"):
            if not word[2:] and at < len(arguments):
                options.append(arguments[at])
                at += 1
            else:
                options.append(Word(word[2:]))
    return options


def _named(words: Iterable[Word]) -> list[str]:
    """The variables the words name as targets: `name` or `name[subscript]`, and UNSPELLED_NAME for a word an
    expansion makes. A word that is neither names none (the builtin would refuse it)."""
    names = []
    for word in words:
        base, _, rest = word.partition("[")
        if NAME.fullmatch(base) and (not rest or word.endswith("]")):
            names += [base, *_arithmetic_targets(rest[:-1])]       # the subscript is an arithmetic expression
        elif RUNTIME.search(word) or getattr(word, "expands", False):
            names.append(UNSPELLED_NAME)
    return names


def _written(names: Iterable[str], depth: int, *, unread: bool = True) -> Iterator[Step]:
    """A step for each name a builtin writes: an opaque one for a name the line does not spell, else the name set to
    a value the line does not spell (`unset` leaves it empty: no value)."""
    for name in names:
        if name == UNSPELLED_NAME:
            yield Step("opaque", "", depth > 0)
        else:
            yield Step("set", f"{name}={UNREAD_VALUE if unread else ''}", depth > 0, removes=not unread)


def _expanded(text: str, depth: int) -> Iterator[Step]:
    """The steps of what the shell writes as it expands a word: a `${name:=word}` and an arithmetic expansion
    (`$(( ))`, `$[ ]`). A word with no expansion in it (single quotes) writes nothing."""
    if isinstance(text, Word) and not text.expands:
        return
    targets = [UNSPELLED_NAME if indirect else name for indirect, name in EXPANSION_TARGET.findall(str(text))]
    for span in _arithmetic_spans(str(text)):
        targets += _arithmetic_targets(span)
    yield from _written(targets, depth)


def _arithmetic_spans(text: str) -> Iterator[str]:
    """The arithmetic inside each `$(( ))` and `$[ ]` of a text, the brackets matched."""
    for opener, up, down in (("$((", "(", ")"), ("$[", "[", "]")):
        start = text.find(opener)
        while start != -1:
            depth = 0
            for place in range(start + len(opener) - 1, len(text)):
                depth += text[place] == up
                depth -= text[place] == down
                if depth == 0:
                    break
            else:
                place = len(text)
            end = place - 1 if opener == "$((" else place
            yield text[start + len(opener):end]
            start = text.find(opener, start + 1)


def _arithmetic_text(tokens: list[tuple]) -> str:
    """The text of the arithmetic a `((` opens, from the tokens after it up to its `))`: words keep a space between
    them, an operator the lexer made a token of (`<<`, `|`, `&`) is glued to what stands by it."""
    depth = 2
    text = ""
    previous_word = False
    for token in tokens:
        if token[0] == "control" and token[1] in "()":
            depth += 1 if token[1] == "(" else -1
            if depth == 0:
                break
        if token[0] == "word":
            text += (" " if previous_word else "") + str(token[1])
            previous_word = True
        elif token[0] == "redirect" and token[1] == "<<":
            # the lexer reads `<<` as a heredoc and drops what follows, so `<<=` is not told from a shift: it is read
            # as the assignment, which keeps a variable shifted in place from going unseen
            text += "<<="
            previous_word = False
        elif token[0] in ("control", "redirect"):
            text += str(token[1])
            previous_word = False
    return text


def _arithmetic_targets(text: str) -> list[str]:
    """The variables an arithmetic expression assigns (`=`, `+=`, `<<=`, `++`, ...; not a comparison), and
    UNSPELLED_NAME once for a target an expansion spells."""
    names = [first or second for first, second in ARITHMETIC_TARGET.findall(text)]
    return [*names, UNSPELLED_NAME] if ARITHMETIC_UNSPELLED.search(text) else names
