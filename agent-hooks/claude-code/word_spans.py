"""The words of a shell text with where each stands in it, for the places that rewrite a word of a command
line and keep the rest as it was written (`linked_names`, which area-guard.py calls).

`pieces` cuts a text into its words (as the shell unquotes them), its operators (`;`, `&&`, `|`, `(`, `)`,
a line break, a redirection) and the bodies of its heredocs. A `$( ... )`, a `${ ... }` and a backtick
string stay in the word that holds them, as written: what runs inside is not read here. A text a quote is
left open in raises ValueError.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

WORD = "word"
OPERATOR = "operator"
BODY = "body"

REDIRECT = re.compile(r"\d*(?:<<<|<<-|<<|<&|<>|<|>>|>&|>\||>)|&>>|&>")
CONTROL = re.compile(r"&&|\|\||;;&|;;|;&|\|&|[;&|()]")
#: The characters that end a word when nothing quotes them.
ENDS = " \t\n;&|()<>"
#: What a backslash keeps of the next character inside double quotes; before any other it stays a backslash.
ESCAPED_IN_DOUBLE = '"\\$`'


class Piece(NamedTuple):
    """One piece of a text: its kind (WORD, OPERATOR, BODY), where it stands in the text, and its value
    (a word unquoted, an operator as written, a heredoc's body as written)."""

    kind: str
    start: int
    end: int
    value: str


def pieces(text: str) -> Iterator[Piece]:
    """The pieces of `text` in order. A heredoc's body comes as one BODY piece after the line break that
    ends the line opening it; the line that closes it is left out."""
    waiting: list[tuple[str, bool]] = []     # (delimiter, whether tabs ahead of the closing line are cut)
    at, last_operator = 0, ""
    while at < len(text):
        char = text[at]
        if char in " \t":
            at += 1
        elif char == "\\" and text.startswith("\\\n", at):
            at += 2
        elif char == "#" and (at == 0 or text[at - 1] in " \t\n;&|()"):
            at = text.find("\n", at) if "\n" in text[at:] else len(text)
        elif char == "\n":
            yield Piece(OPERATOR, at, at + 1, "\n")
            at += 1
            last_operator = "\n"
            for delimiter, cut_tabs in waiting:
                body_end, after = _body_end(text, at, delimiter, cut_tabs)
                yield Piece(BODY, at, body_end, text[at:body_end])
                at = after
            waiting = []
        elif match := (REDIRECT.match(text, at) or CONTROL.match(text, at)):
            yield Piece(OPERATOR, at, match.end(), match.group())
            at = match.end()
            last_operator = match.group()
        else:
            value, end = _word(text, at)
            yield Piece(WORD, at, end, value)
            if last_operator.lstrip("0123456789") in ("<<", "<<-"):
                waiting.append((value, last_operator.endswith("-")))
            at, last_operator = end, ""


def _body_end(text: str, at: int, delimiter: str, cut_tabs: bool) -> tuple[int, int]:
    """(where the heredoc body that starts at `at` ends, where the text goes on after its closing line)."""
    position = at
    while position < len(text):
        line_end = text.find("\n", position)
        line = text[position:line_end if line_end >= 0 else len(text)]
        if (line.lstrip("\t") if cut_tabs else line) == delimiter:
            return position, line_end + 1 if line_end >= 0 else len(text)
        if line_end < 0:
            break
        position = line_end + 1
    return len(text), len(text)


def _word(text: str, at: int) -> tuple[str, int]:
    """(the word that starts at `at` as the shell unquotes it, where it ends)."""
    value: list[str] = []
    while at < len(text) and text[at] not in ENDS:
        char = text[at]
        if char == "\\":
            value.append(text[at + 1] if at + 1 < len(text) else "\\")
            at += 2
        elif char == "'":
            closing = _found(text, "'", at + 1)
            value.append(text[at + 1:closing])
            at = closing + 1
        elif text.startswith("$'", at):
            end = _ansi_end(text, at + 2)
            value.append(text[at + 2:end])
            at = end + 1
        elif char == '"':
            kept, at = _double(text, at + 1)
            value.append(kept)
        elif char == "$" and text.startswith(("$(", "${"), at):
            end = _closing(text, at + 1)
            value.append(text[at:end])
            at = end
        elif char == "`":
            end = _found(text, "`", at + 1) + 1
            value.append(text[at:end])
            at = end
        else:
            value.append(char)
            at += 1
    return "".join(value), at


def _double(text: str, at: int) -> tuple[str, int]:
    """(what a double-quoted string holds, where the text goes on after its closing quote), from just
    after the opening quote."""
    value: list[str] = []
    while at < len(text) and text[at] != '"':
        char = text[at]
        if char == "\\" and at + 1 < len(text):
            value.append(text[at + 1] if text[at + 1] in ESCAPED_IN_DOUBLE else text[at:at + 2])
            at += 2
        elif char == "$" and text.startswith(("$(", "${"), at):
            end = _closing(text, at + 1)
            value.append(text[at:end])
            at = end
        elif char == "`":
            end = _found(text, "`", at + 1) + 1
            value.append(text[at:end])
            at = end
        else:
            value.append(char)
            at += 1
    if at >= len(text):
        raise ValueError("a double quote is left open")
    return "".join(value), at + 1


def _found(text: str, char: str, at: int) -> int:
    """Where `char` stands in `text` from `at`, ValueError when it does not (a quote left open)."""
    end = text.find(char, at)
    if end < 0:
        raise ValueError(f"{char} is left open")
    return end


def _ansi_end(text: str, at: int) -> int:
    """Where the closing quote of a `$'...'` string that starts at `at` stands."""
    while at < len(text) and text[at] != "'":
        at += 2 if text[at] == "\\" else 1
    if at >= len(text):
        raise ValueError("a quote is left open")
    return at


def _closing(text: str, opening: int) -> int:
    """Where the text goes on after the `(` or `{` at `opening` is closed, counting what opens inside it
    and passing what is quoted."""
    pair = {"(": ")", "{": "}"}[text[opening]]
    depth, at = 0, opening
    while at < len(text):
        char = text[at]
        if char == "\\":
            at += 1
        elif char in "'\"":
            at = _found(text, char, at + 1)
        elif char == text[opening]:
            depth += 1
        elif char == pair:
            depth -= 1
            if depth == 0:
                return at + 1
        at += 1
    raise ValueError(f"{text[opening]} is left open")
