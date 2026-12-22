"""A call of a function the command line defines, read with the words the call hands it. Asked by area-guard.py's
in_run_order, so every reader of a line reads it. Pure: it reads no file.

A function's body is read where it is defined, its `$1` as a variable, and the words a call hands it are then part of
no command (`f() { rm -f "$1"; }; f <path>`). So behind each call the body is written once more with those words in
place, in parentheses, which give back the folder and the variables: the line reads as it did, and more. Only the
functions the command line itself defines are filled; a script file the line runs keeps its own as they are read.
"""

from __future__ import annotations

import functools
import re
from typing import NamedTuple

from calls.arguments import POSITIONAL, shell_variants
from calls.source import Source
from shell_commands import ASSIGNMENT, LEADS, NESTED, Word, _tokens

#: The most bodies written behind the calls of one line: functions that call themselves or each other many times
#: would grow without end, and past this the calls are read as they were.
MAX_FILLED = 200
#: What a line that defines a function holds; most lines hold neither and are not read again.
DEFINES = re.compile(r"\(\s*\)|\bfunction\s")
#: A name a function may have, as against a word that ends an assignment (`list=()`).
NAME = re.compile(r"[^=\s$`'\"(){}]+")
#: `"$1"`: the word put in its place brings its own quoting.
QUOTED_ONE = re.compile(r'"\$(\{[1-9]\}|[1-9])"')
#: `for f; do`: a loop over the words of the call.
LOOPS_OVER_WORDS = re.compile(r"\bfor\s+\w+\s*(?:;|\n)\s*do\b")
#: A function a command line defines, `name()` or `function name`, wherever in it (a `-c` string, a heredoc).
DEFINED = re.compile(r"(?<![^\s;&|(){}'\"`])([^=\s$`'\"(){};&|<>]+)[ \t]*\([ \t]*\)|\bfunction[ \t]+([^\s(){};&|<>]+)")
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
    if tokens[at].kind != "word" or not _opens_command(tokens, at):
        return None
    keyword = tokens[at].value == "function"
    named = at + 1 if keyword else at
    if named >= len(tokens) or tokens[named].kind != "word" or not NAME.fullmatch(str(tokens[named].value)):
        return None
    after = named + 1
    paired = [(token.kind, token.value) for token in tokens[after:after + 2]] == [("control", "("), ("control", ")")]
    if not (paired or keyword):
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


def _commands(tokens: list[_Token]) -> list[list[_Token]]:
    """The tokens of each simple command, in order: what stands between two operators or line breaks."""
    found: list[list[_Token]] = [[]]
    for token in tokens:
        if token.kind in ("control", "break"):
            found.append([])
        else:
            found[-1].append(token)
    return [command for command in found if command]


class _Filling:
    """One line's calls, filled: the names to fill and how many bodies have been written."""

    def __init__(self, names: frozenset[str] | None) -> None:
        self.names = names      # the functions to fill; None for every one
        self.written = 0

    def fill(self, line: str, functions: dict[str, str], depth: int) -> str:
        """`line` with each call of a function followed by its body, the call's words in place."""
        tokens = _read(line)
        functions = dict(functions)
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
                functions[name] = line[tokens[opener].end:tokens[closer].start]
            at = start = closer + 1
        added += self._calls(line, tokens[start:], functions, depth)
        for place, text in sorted(added, reverse=True):
            line = line[:place] + text + line[place:]
        return line

    def _calls(self, line: str, tokens: list[_Token], functions: dict[str, str], depth: int) -> list[tuple[int, str]]:
        """(where, what to write there) for each call among `tokens`."""
        found: list[tuple[int, str]] = []
        for command in _commands(tokens) if functions and depth < NESTED else []:
            words = [token for index, token in enumerate(command)
                     if token.kind == "word" and (not index or command[index - 1].kind != "redirect")]
            while words and (words[0].value in LEADS or ASSIGNMENT.fullmatch(str(words[0].value))):
                words = words[1:]
            if not words or str(words[0].value) not in functions:
                continue
            bodies = self._bodies(line, words[1:], functions[str(words[0].value)], functions, depth)
            if not bodies:
                continue
            place = command[-1].end
            # a heredoc's body starts at the next line break: text with one of its own goes behind the whole line
            if "\n" in bodies and "<<" in line[line.rfind("\n", 0, place) + 1:]:
                place = len(line)
            found.append((place, bodies))
        return found

    def _bodies(self, line: str, words: list[_Token], body: str, functions: dict[str, str], depth: int) -> str:
        """The body with the call's words in place, once for each word a loop over them takes."""
        uses = POSITIONAL.search(body) or LOOPS_OVER_WORDS.search(body) \
            or any(token.kind == "word" and str(token.value) in functions for token in _read(body))
        if not uses or self.written >= MAX_FILLED:
            return ""
        given: list[str] = []
        as_written: dict[str, str] = {}
        for number, token in enumerate(words):
            word = token.value
            if isinstance(word, Word) and (word.expands or word.globs):
                # filled in by the shell: keep it as the call spells it, read as such a word is anywhere else
                mark = f"__word_{number}__"
                as_written[mark] = line[token.start:token.end]
                given.append(mark)
            else:
                given.append(str(word))
        source = Source("bash", QUOTED_ONE.sub(r"$\1", body), tuple(given), None, False)
        texts = []
        for text in dict.fromkeys(shell_variants(source)[0]):
            text = _written_in(text, as_written)
            self.written += 1
            # the reader of the words joins the lines again: a heredoc's end and a comment need their line break back
            ended = "\n" if body.endswith("\n") else ""
            texts.append(f" ; ( {self.fill(text, functions, depth + 1)}{ended} )")
        return "".join(texts)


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


def defined_names(command: str) -> frozenset[str]:
    """The name of each function `command` defines."""
    return frozenset(found[1] or found[2] for found in DEFINED.finditer(command))


@functools.lru_cache(maxsize=256)
def with_calls_filled(line: str, names: frozenset[str] | None = None) -> str:
    """`line` with the body of each function it defines written once more behind each call of it, the call's words
    in place: of the functions `names` holds, or every one where none are given. A line with none is given back as
    it is."""
    # a call is filled only by a definition this line holds: one that defines none of the names is not read again
    if not DEFINES.search(line) or (names is not None and names.isdisjoint(defined_names(line))):
        return line
    return _Filling(names).fill(line, {}, 0)
