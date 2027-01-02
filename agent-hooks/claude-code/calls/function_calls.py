"""A call of a function a command line or a shell script defines, and of `bash -c <code> <$0> <words>`, read with
the words the call hands it. Asked by area-guard.py's in_run_order (a line), call_reading (a script file) and
script_argument_orders (the script's own words). Pure: it reads no file.

A function's body is read where it is defined, its `$1` as a variable, and the words a call hands it are then part of
no command (`f() { rm -f "$1"; }; f <path>`). So behind each call the body is written once more with those words in
place: of a `{ }` function between braces, so that its `cd` and the variables it sets hold for what follows the call,
as they do in the shell; of a `( )` function, and of a body that declares variables of its own (`local`), in
parentheses, which give back the folder and the variables. A line is filled with the functions it defines itself, a
script file with its own. The code of `bash -c` is a body of the same kind, the words after its `$0` those of the
call.
The same call repeated with only `;` and line breaks around it is written out MAX_ALIKE times and no more, once where
its body only prints and sets, where each run of its body leaves what the one before left (_runs_alike).

A program held in a variable is a call of a name the line gives too (`PY=python3; $PY x.py`): behind it the call is
written once more with the program's name in place, where the variable holds an interpreter or a shell.
"""

from __future__ import annotations

import dataclasses
import functools
import itertools
import os
import re
import shlex
from collections.abc import Sequence
from typing import NamedTuple

from calls.arguments import ANYWHERE, COMMENT_LINE, POSITIONAL, SET_ANOTHER_WAY, _escaped, shell_variants
from calls.languages import language_of
from calls.source import Source
from code_options import code_words
from shell_commands import ASSIGNMENT, LEADS, NESTED, Word, _tokens, program_of

#: The most bodies written behind the calls of one line: functions that call themselves or each other many times
#: would grow without end, and past this the calls are read as they were.
MAX_FILLED = 200
#: What a line that defines a function holds; most lines hold neither and are not read again.
DEFINES = re.compile(r"\(\s*\)|\bfunction\s")
#: A name a function may have, as against a word that ends an assignment (`list=()`).
NAME = re.compile(r"[^=\s$`'\"(){}]+")
#: `"$1"`: the word put in its place brings its own quoting.
QUOTED_ONE = re.compile(r'"\$(\{[1-9]\}|[1-9])"')
#: A body that declares variables of its own: what it sets must not be read as the caller's.
OWN_VARIABLES = re.compile(r"(?<![\w$-])(?:local|declare|typeset)\s")
#: What is left where a body stood that was moved behind its one call: a `:` with a word of the guard's own, so that
#: a body a line writes itself (`{ :; }`) is not read as one.
MOVED = ": __guard_moved_body__;"
#: A line that may hand a shell's `-c` code words of its own.
HANDS = re.compile(r"\s-[A-Za-z]*c\s[\s\S]*\$(?:[0-9@*]|\{[0-9@*])")
#: `$0` in the code of a `-c`, and an `awk` line, whose `$0` is its own.
ZERO = re.compile(r'"\$(?:0|\{0\})"|\$(?:0(?!\d)|\{0\})')
AWK = re.compile(r"\bawk\b")
#: A variable standing as the program of a command: `$PY`, `${PY}`.
HELD = re.compile(r"\$(?:(\w+)|\{(\w+)\})")
#: A line that may hold one: a variable is set and one is read.
HOLDS = re.compile(r"\b\w+=[\s\S]*\$\{?[A-Za-z_]")
#: `PY=$(which python3)`, `PY="$(command -v python3)"`: the program asked for by its name.
FOUND_BY_NAME = re.compile(r'''\w+="?\$\(\s*(?:which|command\s+-v)\s+([\w.-]+)\s*\)"?''')
#: The same call written again and again with only `;` and line breaks around it is written this many times: what one
#: run leaves for the next (a link, a value handed down a chain) is followed that far, and the rest do not use up
#: MAX_FILLED. A body that only prints and sets leaves nothing to follow and is written for the first alone.
MAX_ALIKE = 8
#: The commands that change nothing on disk where nothing is redirected and nothing is run inside them.
ONLY_PRINTS = frozenset({":", "[", "[[", "echo", "printf", "return", "test"})
#: A command run inside a word: `$( )` (not `$(( ))`), backticks, `<( )`.
RUNS_INSIDE = re.compile(r"\$\((?!\()|`|[<>]\(")
#: What stands between two calls with nothing else between them.
ONLY_ENDS = re.compile(r"[\s;]*")
#: What must follow such a call: anything else may take what it printed (a pipe), and then its body is read there.
ENDS_HERE = re.compile(r"[ \t]*(?:[;\n]|\Z)")
#: A variable given a value, and one read. A body that reads what it sets may leave another value with each run.
SETS_NAME = re.compile(r"(?<![\w$])([A-Za-z_]\w*)(?:\[[^\]]*\])?=")
READS_NAME = re.compile(r"\$\{?#?(\w+)")
#: What sets or reads a variable some other way: `read`, `printf -v`, a loop over it, `a+=`, `${!name}`.
ANOTHER_WAY = re.compile(SET_ANOTHER_WAY.format(name=r"\w+") + r"|\]\+=|\$\{!")
#: The words that may stand before assignments that are the whole of a command.
DECLARES = frozenset({"declare", "export", "local", "readonly", "typeset"})
#: `for f; do`: a loop over the words of the call.
LOOPS_OVER_WORDS = re.compile(r"\bfor\s+\w+\s*(?:;|\n)\s*do\b")
#: A function a command line defines, `name()` or `function name`, wherever in it (a `-c` string, a heredoc).
DEFINED = re.compile(r"(?<![^\s;&|(){}'\"`])([^=\s$`'\"(){};&|<>]+)[ \t]*\([ \t]*\)|\bfunction[ \t]+([^\s(){};&|<>]+)")
#: What moves a script's own words, or gives it others: past it a `$1` may be any of them.
MOVES_OWN = re.compile(r"\bset\s+(?:--|[^-+\s;|&])|\bshift\b")
#: The default of a positional parameter: `${1:-x}`.
POSITIONAL_DEFAULT = re.compile(r"\$\{[1-9]:?[-=]")
#: The option that hands a shell its code: the words behind that code's `$0` are its `$1` on.
CODE_OPTION = re.compile(r"-[A-Za-z]*c")
#: A shell handed words for the code its stdin holds: `bash -s <word>`.
STDIN_WORDS = re.compile(r"sh\b[^\n;|&<]*\s-[A-Za-z]*s[ \t]+(?:--[ \t]+)?[^-<>|;&\s]")
#: The pieces of a word as the shell quotes them, read from its start: only `single` keeps a `$1` from being read.
QUOTED = re.compile(r'''\\.|"(?:\\.|[^"\\])*"|(?P<single>'[^']*')''')
#: All the words of a script handed on, each as one word.
EACH_WORD = frozenset({'"$@"', '"${@}"', "$@"})
#: A body that may leave the caller in another folder.
MOVES_FOLDER = re.compile(r"(?<![\w$.-])(?:cd|pushd|popd)(?![\w.-])")
#: What closes each way a function's body opens.
CLOSERS = {"{": "}", "(": ")"}


class _Token(NamedTuple):
    """One token of shell_commands' reader, with where its text stands in the line."""

    kind: str           # "word", "control", "redirect", "heredoc", "inner" or "break"
    value: object
    start: int
    end: int


def _read(line: str) -> list[_Token]:
    """The tokens of `line`, or none where the reader cannot read it."""
    places: list[tuple[int, int]] = []
    try:
        tokens = _tokens(line, places=places)
    except ValueError:
        return []
    return [_Token(token[0], token[1] if len(token) > 1 else "", *place) for token, place in zip(tokens, places)]


def _opens_command(tokens: list[_Token], at: int) -> bool:
    """Whether the word at `at` stands where a command begins."""
    if at == 0:
        return True
    before = tokens[at - 1]
    return before.kind in ("control", "break") or (before.kind == "word" and before.value in LEADS | {"}"})


def _definition(tokens: list[_Token], at: int) -> tuple[str, int, int] | None:
    """(the name, where the body's opener is, where its closer is) of a function defined at `at`, or None."""
    if tokens[at].kind != "word":
        return None
    keyword = tokens[at].value == "function"
    named = at + 1 if keyword else at
    after = named + 1
    # asked of every word of a line: what most words fail is looked at first
    paired = after + 1 < len(tokens) and tokens[after].value == "(" and tokens[after + 1].value == ")" \
        and tokens[after].kind == tokens[after + 1].kind == "control"
    if not (paired or keyword) or not _opens_command(tokens, at):
        return None
    if named >= len(tokens) or tokens[named].kind != "word" or not NAME.fullmatch(str(tokens[named].value)):
        return None
    after += 2 if paired else 0
    while after < len(tokens) and tokens[after].kind == "break":
        after += 1
    if after >= len(tokens) or tokens[after].value not in CLOSERS:
        return None
    opener, closer = tokens[after].value, CLOSERS[str(tokens[after].value)]
    depth = 0
    for place in range(after, len(tokens)):
        token = tokens[place]
        if opener == "{" and (token.kind != "word" or not _opens_command(tokens, place)) and place != after:
            continue
        depth += 1 if token.value == opener else -1 if token.value == closer else 0
        if not depth:
            return str(tokens[named].value), after, place
    return None


def _command_words(command: list[_Token]) -> list[_Token]:
    """The words of a simple command from its program on: past redirections, keywords and assignments."""
    words = [token for index, token in enumerate(command)
             if token.kind == "word" and (not index or command[index - 1].kind != "redirect")]
    while words and (words[0].value in LEADS or ASSIGNMENT.fullmatch(str(words[0].value))):
        words = words[1:]
    return words


def _commands(tokens: list[_Token]) -> list[list[_Token]]:
    """The tokens of each simple command, in order: what stands between two operators or line breaks."""
    found: list[list[_Token]] = [[]]
    for token in tokens:
        if token.kind in ("control", "break"):
            found.append([])
        else:
            found[-1].append(token)
    return [command for command in found if command]


class _Function(NamedTuple):
    body: str
    braced: bool        # `{ }`: it runs in the caller's shell
    sourced: bool = False       # a sourced file's


class _Filling:
    """One line's calls, filled: the names to fill and how many bodies have been written."""

    def __init__(self, names: frozenset[str] | None, *, of_file: bool = False) -> None:
        self.names = names      # the functions to fill; None for every one
        self.of_file = of_file      # the text is a script's
        self.written = 0
        self.filled: set[str] = set()       # the functions a body was written for
        self.late: set[str] = set()         # those with a body written behind the whole text
        self.once: frozenset[str] = frozenset()     # those to be moved to their one call

    def fill(self, line: str, functions: dict[str, _Function], depth: int,
             moved: dict[str, list[tuple[int, int]]] | None = None,
             as_defined: dict[str, _Function] | None = None) -> str:
        """`line` with each call of a function followed by its body, the call's words in place. A function of
        `moved` (the places of its bodies) that has one body and had it written behind a call is left empty where it
        is defined: it is read once, where it runs. A call of a function of `as_defined` is filled with that body,
        whatever `line` holds where it defines it."""
        tokens = _read(line)
        functions = dict(functions)
        if moved:
            defined_at = {tokens[at + (tokens[at].value == "function")].start
                          for at in range(len(tokens)) if _definition(tokens, at)}
            called = [words[0].value for command in _commands(tokens)
                      if (words := _command_words(command)) and words[0].start not in defined_at]
            self.once = frozenset(name for name, spans in moved.items() if len(spans) == 1 == called.count(name))
        added: list[tuple[int, str]] = []
        at, start = 0, 0
        while at < len(tokens):
            defined = _definition(tokens, at)
            if defined is None:
                at += 1
                continue
            name, opener, closer = defined
            added += self._calls(line, tokens[start:at], functions, depth)
            if self.names is None or name in self.names:
                functions[name] = (as_defined or {}).get(name) \
                    or _Function(line[tokens[opener].end:tokens[closer].start], tokens[opener].value == "{")
            at = start = closer + 1
        added += self._calls(line, tokens[start:], functions, depth)
        edits = [(place, place, text) for place, text in added]
        end = 0
        for first, stop, name in sorted((*spans[0], name) for name, spans in (moved or {}).items() if len(spans) == 1):
            if first >= end and name in self.filled - self.late:     # one defined inside another goes with it
                edits.append((first, stop, f" {MOVED} "))
                end = stop
        for first, stop, text in sorted(edits, reverse=True):
            line = line[:first] + text + line[stop:]
        return line

    def _calls(self, line: str, tokens: list[_Token], functions: dict[str, _Function],
               depth: int) -> list[tuple[int, str]]:
        """(where, what to write there) for each call among `tokens`."""
        found: list[tuple[int, str]] = []
        before, ended, alike = "", 0, 0     # the command before this one, and how often it stood in a row
        for command in _commands(tokens) if depth < NESTED else []:
            words = _command_words(command)
            spelled = line[command[0].start:command[-1].end]
            again = spelled == before and words[:1] == command[:1] and all(token.kind == "word" for token in command) \
                and ONLY_ENDS.fullmatch(line, ended, command[0].start) is not None \
                and ENDS_HERE.match(line, command[-1].end) is not None
            before, ended, alike = spelled, command[-1].end, alike + 1 if again else 1
            zero, once = None, False
            if words and str(words[0].value) in functions:
                function, given = functions[str(words[0].value)], words[1:]
                once = str(words[0].value) in self.once
            elif handed := _handed_code(words):
                function, given, zero = handed
            else:
                continue
            if alike > 1 and (alike > MAX_ALIKE or _only_prints(function.body)) \
                    and _runs_alike(function.body, spelled, functions):
                continue
            bodies = self._bodies(line, given, function, functions, depth, zero=zero, once=once)
            if not bodies:
                continue
            self.filled.add(str(words[0].value))
            place = command[-1].end
            # a heredoc's body starts at the next line break: text with one of its own goes behind the whole line. In
            # a script only the heredoc of the call's own line is in the way, and what stands later is read after
            if "\n" in bodies and "<<" in _own_line(line, place, self.of_file or function.sourced):
                place = len(line)
                self.late.add(str(words[0].value))
            found.append((place, bodies))
        return found

    def _bodies(self, line: str, words: list[_Token], function: _Function, functions: dict[str, _Function],
                depth: int, *, zero: _Token | None, once: bool) -> str:
        """The body with the call's words in place, once for each word a loop over them takes, and once for each
        number of words taken away where a `shift` or a `set` in it moves them where the text does not say. The last
        of them stands for where the call leaves its caller, and is the one written between braces. A body that takes
        no word is written only where it is moved to its one call (`once`): it is read in the folder the call stands
        in."""
        body = function.body
        uses = POSITIONAL.search(body) or LOOPS_OVER_WORDS.search(body) or zero and ZERO.search(body) \
            or any(token.kind == "word" and str(token.value) in functions for token in _read(body))
        if not (uses or once) or self.written >= MAX_FILLED:
            return ""
        given: list[str] = []
        as_written: dict[str, str] = {}
        for number, token in enumerate([*words, *([zero] if zero else [])]):
            word = token.value
            if isinstance(word, Word) and (word.expands or word.globs):
                # filled in by the shell: keep it as the call spells it, read as such a word is anywhere else
                mark = f"__word_{number}__"
                as_written[mark] = line[token.start:token.end]
                given.append(mark)
            else:
                given.append(str(word))
        if zero:
            named = given.pop()
            named = named if named in as_written else shlex.quote(named)
            body = "\n".join(text if AWK.search(text) else ZERO.sub(lambda _: named, text) for text in body.split("\n"))
        source = Source("bash", QUOTED_ONE.sub(r"$\1", body), tuple(given), None, False)
        texts = []
        # A function the body defines takes its `$1` from its own calls. The copy written here holds the call's words
        # there all the same, for a call no text spells; a call that is spelled is filled from what the body defines.
        inside = _defined_inside(body)
        plain, moves_words = shell_variants(source)
        # where the text does not say how far the words have moved on, `$1` may be any of them
        shifted = [text for taken in range(1, len(given)) if moves_words
                   for text in shell_variants(dataclasses.replace(source, arguments=tuple(given[taken:])))[0]]
        variants = list(dict.fromkeys([*shifted, *plain]))
        # the folder a sourced file's function moves to is not followed: no reading beside this one keeps the old
        held = function.sourced and (MOVES_FOLDER.search(body) or any(
            token.kind == "word" and str(token.value) in functions for token in _read(body)))
        # a script's body is read nowhere else once it is moved, so what it sets is always handed on; it may not be
        # set (a `return` ahead of it, a `local` of the same name): behind `&&` both values are read
        stays = function.braced and (self.of_file or uses and not held and not OWN_VARIABLES.search(body))
        behind = ": && " if self.of_file or function.sourced else ""
        for number, text in enumerate(variants):
            text = _written_in(text, as_written)
            self.written += 1
            # the reader of the words joins the lines again: a heredoc's end and a comment need their line break back
            ended = "\n" if body.endswith("\n") else ""
            # `{ :;` leaves the body's first command to stand alone: the readers of assignments take no `{` before one
            opens, closes = (behind + "{ :;", "}") if stays and number == len(variants) - 1 else ("(", ")")
            texts.append(f" ; {opens} {self.fill(text, functions, depth + 1, as_defined=inside)}{ended} {closes}")
        return "".join(texts)


def _runs_alike(body: str, call: str, functions: dict[str, _Function]) -> bool:
    """Whether a run of `body` for the call spelled `call` leaves what the run before it left: it moves to no folder,
    neither it nor the call's words read a variable it sets, and it runs no text of elsewhere and no function, which
    might do either."""
    if MOVES_FOLDER.search(body) or ANOTHER_WAY.search(body) or ANYWHERE.search(body):
        return False
    if set(SETS_NAME.findall(body)) & set(READS_NAME.findall(f"{body} {call}")):
        return False
    return not any(token.kind == "word" and str(token.value) in functions for token in _read(body))


def _only_prints(body: str) -> bool:
    """Whether the body holds assignments and commands that print or test alone, nothing redirected or run inside."""
    tokens = _read(body)
    if not tokens or RUNS_INSIDE.search(body) or any(token.kind in ("redirect", "heredoc") for token in tokens):
        return False
    return all(words[0].value in ONLY_PRINTS for words in map(_command_words, _commands(tokens)) if words)


def _own_line(line: str, place: int, ends: bool) -> str:
    """What stands on the line of `place`, from its start past the `\\` that join it to the ones before; to the next
    line break with `ends`, else to the end of the text."""
    start = line.rfind("\n", 0, place) + 1
    while line[:start].endswith("\\\n"):
        start = line.rfind("\n", 0, start - 1) + 1
    stop = line.find("\n", place) if ends else -1
    return line[start:] if stop < 0 else line[start:stop]


def _handed_code(words: list[_Token]) -> tuple[_Function, list[_Token], _Token] | None:
    """(the code a shell's `-c` takes in the command `words`, as a body in parentheses; the words that are its `$1`
    on; the word that is its `$0`), or None where no word follows the code."""
    program = program_of([token.value for token in words])[0] if len(words) > 2 else []
    if not program or language_of(os.path.basename(program[0])) != "shell":
        return None
    args = words[len(words) - len(program) + 1:]
    handed = code_words(os.path.basename(program[0]), [str(token.value) for token in args])[:1]
    if not handed or handed[0].attached or len(args) < handed[0].at + 2:
        return None
    return _Function(handed[0].text, False), args[handed[0].at + 2:], args[handed[0].at + 1]


def _inside_double_quotes(text: str) -> bool:
    """Whether the end of `text` stands inside a string the shell reads between double quotes."""
    state, at = "", 0
    while at < len(text):
        char = text[at]
        if char == "\\" and state != "'":
            at += 1
        elif state == "'":
            state = "" if char == "'" else state
        elif char in "\"'":
            state = "" if char == state else (state or char)
        at += 1
    return state == '"'


def _written_in(text: str, as_written: dict[str, str]) -> str:
    """`text` with each mark of `as_written` replaced by the word as the call spells it. A word the call spells
    between double quotes, put in a string of the body that is between double quotes too, goes without its own: they
    would end that string, and what follows it would be read as another one."""
    if not as_written:
        return text

    def spelled(match: re.Match[str]) -> str:
        word = as_written[match.group(0)]
        inner = word[1:-1]
        if len(word) > 1 and word[0] == word[-1] == '"' and not re.search(r'(?<!\\)"', inner) \
                and _inside_double_quotes(match.string[:match.start()]):
            return inner
        return word

    return re.sub("|".join(map(re.escape, as_written)), spelled, text)


def _with_programs_written_out(line: str) -> str:
    """`line` with each call whose program is a variable written once more behind it, the interpreter or the shell
    the line set the variable to in its place. A call fed by a heredoc is left: its body is read where it stands."""
    values: dict[str, str] = {}
    added: list[tuple[int, str]] = []
    for command in _commands(_read(line)):
        words = [token for index, token in enumerate(command)
                 if token.kind == "word" and (not index or command[index - 1].kind != "redirect")]
        while words and words[0].value in LEADS:
            words = words[1:]
        given = words[1:] if words and words[0].value in DECLARES else words
        if given and all(ASSIGNMENT.fullmatch(str(token.value)) for token in given):
            for token in given:
                name, _, value = str(token.value).partition("=")
                found = FOUND_BY_NAME.fullmatch(line[token.start:token.end])
                if found or not (isinstance(token.value, Word) and (token.value.expands or token.value.globs)):
                    values[name] = found[1] if found else value
                else:
                    values.pop(name, None)
            continue
        first = words[0] if words else None
        while words and ASSIGNMENT.fullmatch(str(words[0].value)):
            words = words[1:]
        held = HELD.fullmatch(str(words[0].value)) if words else None
        value = values.get(held[1] or held[2], "") if held else ""
        if first is None or language_of(value) is None or any(token.kind == "heredoc" for token in command):
            continue
        program = words[0]
        written = f"{line[first.start:program.start]}{shlex.quote(value)}{line[program.end:command[-1].end]}"
        added.append((command[-1].end, f" ; ( {written} )"))
    for place, text in sorted(added, reverse=True):
        line = line[:place] + text + line[place:]
    return line


def _defined(code: str) -> dict[str, _Function]:
    """Each function `code` defines at its top, by name."""
    tokens = _read(code)
    found: dict[str, _Function] = {}
    at = 0
    while at < len(tokens):
        defined = _definition(tokens, at)
        if defined is None:
            at += 1
            continue
        name, opener, closer = defined
        found[name] = _Function(code[tokens[opener].end:tokens[closer].start], tokens[opener].value == "{", True)
        at = closer + 1
    return found


def _defined_inside(code: str) -> dict[str, _Function]:
    """Each function `code` defines once, at its top or inside another, by name."""
    if not DEFINES.search(code):
        return {}
    tokens = _read(code)
    found: dict[str, list[_Function]] = {}
    for name, opener, closer in filter(None, (_definition(tokens, at) for at in range(len(tokens)))):
        body = code[tokens[opener].end:tokens[closer].start]
        found.setdefault(name, []).append(_Function(body, tokens[opener].value == "{"))
    return {name: functions[0] for name, functions in found.items() if len(functions) == 1}


def defined_bodies(code: str) -> dict[str, str]:
    """The body of each function `code` defines at its top, by name."""
    return {name: function.body for name, function in _defined(code).items()} if DEFINES.search(code) else {}


def moves_past_definitions(code: str) -> bool:
    """Whether the script `code` changes folder past the first function it defines, in a body or between a definition
    and a call: a body read at its call may then stand elsewhere than where it is defined, and a `cd` in a body may
    fail or not run. Such a script is read as it stands as well, which keeps every folder it stood in before."""
    first = DEFINES.search(code)
    return first is not None and MOVES_FOLDER.search(code, first.start()) is not None


def _others_words(code: str, tokens: list[_Token]) -> list[tuple[int, int]]:
    """Where the script `code` holds text whose `$1` is not one of its own words: the body of a function it defines,
    a heredoc that defines one or is fed to a shell with words (`-s`), and what stands between single quotes in a
    string that defines one, or in the code a `-c` is handed words for."""
    handed = {words[at + 1].start for words in map(_command_words, _commands(tokens))
              for at in range(len(words) - 3) if CODE_OPTION.fullmatch(str(words[at].value))}
    spans: list[tuple[int, int]] = []
    for at, token in enumerate(tokens):
        if defined := _definition(tokens, at):
            spans.append((tokens[defined[1]].end, tokens[defined[2]].start))
        if token.kind == "word" and (token.start in handed or DEFINES.search(code, token.start, token.end)):
            spans += [(token.start + piece.start(), token.start + piece.end())
                      for piece in QUOTED.finditer(code[token.start:token.end]) if piece["single"]]
        elif token.kind == "break" and (DEFINES.search(code, token.start, token.end)
                                        or STDIN_WORDS.search(code, code.rfind("\n", 0, token.start) + 1, token.start)):
            spans.append((token.start, token.end))
    return spans


def _moves_own_words(code: str, others: list[tuple[int, int]]) -> bool:
    """Whether the script moves its words on, or takes others, outside what `others` holds."""
    return any(not any(start <= found.start() < stop for start, stop in others) for found in MOVES_OWN.finditer(code))


def _with_words_handed_on(code: str, words: Sequence[str]) -> str:
    """The script `code` with the `"$@"` that a call outside its functions hands one of them written out as the words
    the script is run with, none for none, so that the body behind the call is filled with them. As it is where the
    shell fills one of those words in, or the script moves them."""
    if "$@" not in code and "${@}" not in code:
        return code
    tokens = _read(code)
    others = _others_words(code, tokens)
    if any("$" in word or "`" in word for word in words) or _moves_own_words(code, others):
        return code
    functions = _defined(code)
    handed = " ".join(map(shlex.quote, words))
    for command in reversed(_commands(tokens)):
        called = _command_words(command)
        if not called or str(called[0].value) not in functions \
                or any(start <= called[0].start < stop for start, stop in others):
            continue
        for token in reversed(called[1:]):
            if code[token.start:token.end] in EACH_WORD:
                code = code[:token.start] + handed + code[token.end:]
    return code


def with_unhanded_defaults(text: str, words: Sequence[str]) -> str:
    """Shell code with the default of each positional parameter it may hold no word for written in its place
    (`${1:-x}` as `x`). It holds one for sure where the word and each before it are handed as written: one the shell
    fills in may be empty, or no word at all. A `$1` that is not the script's own (_others_words), or is kept for
    another shell (`\\$1`), stays, and so does every one of a script that moves its words."""
    if not POSITIONAL_DEFAULT.search(text):
        return text
    tokens = _read(text)
    others = _others_words(text, tokens)
    if not tokens and DEFINES.search(text) or _moves_own_words(text, others):
        return text

    def read(found: re.Match[str]) -> str:
        if found["default"] is None or _escaped(found) or any(start <= found.start() < stop for start, stop in others):
            return found[0]
        before = words[:int(found["braced"])]
        held = len(before) == int(found["braced"]) and before[-1] and not any("$" in one or "`" in one for one in before)
        return found[0] if held else found["default"]

    return POSITIONAL.sub(read, text)


@functools.lru_cache(maxsize=None)
def with_script_calls(code: str, words: tuple[str, ...] = ()) -> str:
    """The text of a shell script with the body of each function it defines written behind each call of it. Where
    every use of a function is such a call, its body is moved there rather than written twice: a script is read no
    longer for having its calls filled. `words` are those the script is run with."""
    if not DEFINES.search(code):
        return code
    code = _with_words_handed_on(code, words)
    return _Filling(None, of_file=True).fill(code, {}, 0, _own_bodies(code))


def _array_words(tokens: list[_Token]) -> set[int]:
    """Where each word of an array's value starts (`a=( ... )`): it is no program."""
    found: set[int] = set()
    within = False
    for at, token in enumerate(tokens):
        if within:
            within = not (token.kind == "control" and token.value == ")")
            found.add(token.start)
        elif token.kind == "control" and token.value == "(" and at and str(tokens[at - 1].value).endswith("="):
            within = True
    return found


#: The builtins that run the command their words spell in this shell.
RUNS_ITS_WORDS = frozenset({"command", "builtin"})
#: The option of `command` that only tells what a name is.
ASKS_ONLY = re.compile(r"-p?[vV]+")


def _calls_unseen(tokens: list[_Token], bodies: dict[str, list[tuple[int, int]]], *, handed: bool) -> bool:
    """Whether a function may be called where the text names none: a command whose program is filled in by the shell
    (`${name}t`, `"$@"` outside a body) and holds no `/`, also inside a substitution; with `handed`, also a file read
    into this shell, which has the script's words, an `eval` of a text filled in, and a trap (_trap_unseen)."""
    arrays = _array_words(tokens)
    if any(token.kind == "inner" and _calls_unseen(_read(str(token.value)), {}, handed=handed) for token in tokens):
        return True
    for command in _commands(tokens):
        words = _command_words(command)
        while len(words) > 1 and words[0].value in RUNS_ITS_WORDS:
            words = [] if ASKS_ONLY.fullmatch(str(words[1].value)) else _past_options(words[1:])
        if not words or words[0].start in arrays:
            continue
        program = words[0].value
        inside = any(start <= words[0].start < stop for spans in bodies.values() for start, stop in spans)
        if isinstance(program, Word) and program.expands and "/" not in re.sub(r"\$\{[^}]*\}", "", program) \
                and not (inside and POSITIONAL.fullmatch(str(program))):
            return True
        if handed and program == "trap" and any(_trap_unseen(token.value, bodies) for token in _past_options(words[1:])[:1]):
            return True
        if handed and (program in ("source", ".") or program == "eval" and any(
                isinstance(token.value, Word) and token.value.expands for token in words[1:])):
            return True
    return False


def _past_options(words: list[_Token]) -> list[_Token]:
    """The words behind the options (`-p`, `--`) that stand ahead of them."""
    return list(itertools.dropwhile(lambda token: str(token.value).startswith("-"), words))


def _trap_unseen(text: object, bodies: dict[str, list[tuple[int, int]]]) -> bool:
    """Whether the text a trap runs may call a function without its name standing in it as written."""
    if isinstance(text, Word) and text.expands:
        return True
    tokens = _read(str(text))
    return any(words and words[0].value in bodies for words in map(_command_words, _commands(tokens))) \
        or _calls_unseen(tokens, {}, handed=True)


def _own_bodies(code: str, *, handed: bool = False) -> dict[str, list[tuple[int, int]]]:
    """Where the bodies stand of each function of the script `code` whose every use is a call this module fills:
    every place its name is written is its definition or the program of a command. A function named any other way (a
    trap, a `$( )`, a string) may be called where no words are seen, and is not given here; nor is any where a call
    may name none (_calls_unseen, which `handed` is passed to)."""
    tokens = _read(code)
    bodies: dict[str, list[tuple[int, int]]] = {}
    defined_at: set[int] = set()
    at = 0
    while at < len(tokens):
        defined = _definition(tokens, at)
        if defined is None:
            at += 1
            continue
        name, opener, closer = defined
        bodies.setdefault(name, []).append((tokens[opener].end, tokens[closer].start))
        defined_at.add(tokens[at + 1 if tokens[at].value == "function" else at].start)
        at = opener + 1
    if _calls_unseen(tokens, bodies, handed=handed):
        return {}
    written = COMMENT_LINE.sub(lambda comment: " " * len(comment[0]), code)
    found: dict[str, list[tuple[int, int]]] = {}
    for name, spans in bodies.items():
        seen = defined_at | {token.start for at, token in enumerate(tokens) if token.kind == "word"
                             and token.value == name and _opens_command(tokens, at)}
        if all(use.start() in seen for use in re.finditer(rf"(?<![\w$.-]){re.escape(name)}(?![\w.-])", written)):
            found[name] = spans
    return found


def script_variants(source: Source) -> tuple[list[str], bool]:
    """shell_variants of a shell script whose calls are filled, the words the script is handed put only outside the
    functions it calls itself: a `$1` or a `shift` in such a body is the call's, and the body behind each call already
    holds its words. Past MAX_FILLED bodies a call may have none, and every `$1` takes the script's words. A script
    that moves past its definitions is read as it stands as well (moves_past_definitions)."""
    as_it_stands = shell_variants(source) if moves_past_definitions(source.text) else ([], False)
    filling = _Filling(None, of_file=True)
    code = filling.fill(source.text, {}, 0) if DEFINES.search(source.text) else source.text
    source = dataclasses.replace(source, text=code)
    if filling.written >= MAX_FILLED:
        return shell_variants(source)
    kept, end = [], 0
    parts: list[str] = []
    for start, stop in sorted(span for spans in _own_bodies(code, handed=True).values() for span in spans):
        if start >= end:            # a function defined inside another is kept with it
            parts += [code[end:start], f" \x02{len(kept)}\x02 "]
            kept.append(code[start:stop])
            end = stop
    if not kept:
        return shell_variants(source)
    texts, unreadable = shell_variants(dataclasses.replace(source, text="".join([*parts, code[end:]])))
    for number, body in enumerate(kept):
        texts = [text.replace(f" \x02{number}\x02 ", body) for text in texts]
    return [*texts, *as_it_stands[0]], unreadable or as_it_stands[1]


def defined_names(command: str) -> frozenset[str]:
    """The name of each function `command` defines."""
    return frozenset(found[1] or found[2] for found in DEFINED.finditer(command))


@functools.lru_cache(maxsize=256)
def with_calls_filled(line: str, names: frozenset[str] | None = None, sourced: tuple[str, ...] = ()) -> str:
    """`line` with the body of each function it defines written once more behind each call of it, the call's words
    in place: of the functions `names` holds, or every one where none are given; with those of the `sourced` texts,
    the files the line reads into its shell; and with each program held in a variable written out behind its call. A
    line with none of these is given back as it is."""
    # a call is filled only by a definition this line holds: one that defines none of the names is not read again
    if DEFINES.search(line) and not (names is not None and names.isdisjoint(defined_names(line))) \
            or HANDS.search(line) or sourced:
        functions = {name: function for text in sourced for name, function in _defined(text).items()}
        line = _Filling(names).fill(line, functions, 0)
    return _with_programs_written_out(line) if HOLDS.search(line) else line
