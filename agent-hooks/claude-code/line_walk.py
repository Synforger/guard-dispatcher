"""The walk of a command line that writes each word leading through a link the line makes as the place it
leads to, for the entry guard (`area-guard.py`, command_through_links).

`through` goes over the line command by command, as it stands in a folder (`cd` moves it, a subshell gives
the place back), and reads each word by the path it leads to, not by its letters: `./zz/a`, `$PWD/zz/a`,
`z''z/a` and `a` after `cd zz` are the same name. What the line spells otherwise stays as written; only the
words that lead through a link change. A shell's `-c` string and the body of a heredoc a shell reads are
lines of their own, read from where the command stands. The links are read by `linked_names`, the words by
`word_spans`.
"""

from __future__ import annotations

import os
import re
import shlex
from collections.abc import Callable
from typing import Protocol

import linked_names
import word_spans

SHELL = re.compile(r"(?:ba|z|da|k)?sh")
LEADING_PWD = re.compile(r"\$(?:PWD|\{PWD\})(?=/|$)")
#: The redirections whose next word is no path: a heredoc's delimiter and a here-string.
NO_PATH_AFTER = ("<<", "<<-", "<<<")
#: What `program_of` gives: the words of a command from its program on, then what it hands on to run.
ProgramOf = Callable[[list[str]], tuple[list[str], list, list]]


class Standing(Protocol):
    """Where a line stands as it is read in order (area-guard.py's Standing)."""

    here: str

    def move(self, tool: str, args: list[str]) -> bool: ...
    def open(self, carried: object = None) -> None: ...
    def close(self) -> object: ...


def through(text: str, standing: Standing, program_of: ProgramOf) -> str:
    """`text` with each word that leads through a link the text makes written as the place it leads to.
    `program_of` gives the words of a command from its program on (area-guard.py's program_words). A text
    that cannot be cut into words is returned as it is."""
    try:
        return LineWalk(standing, program_of).rewritten(text)
    except ValueError:
        return text


class _Step:
    """The words of one command of a line, with what each is: its own, a redirection's target, or no path."""

    def __init__(self) -> None:
        self.pieces: list[word_spans.Piece] = []
        self.roles: list[str] = []
        self.redirect = ""
        self.heredocs = 0

    def add_word(self, piece: word_spans.Piece) -> None:
        """Take a word: the target of the redirection just before it, or a word of the command."""
        if not self.redirect:
            role = "word"
        else:
            role = "skip" if self.redirect in NO_PATH_AFTER else "target"
        self.pieces.append(piece)
        self.roles.append(role)
        self.redirect = ""

    def add_redirect(self, operator: str) -> None:
        """Take a redirection: the next word is its target."""
        self.redirect = operator.lstrip("0123456789")
        self.heredocs += self.redirect in ("<<", "<<-")

    def words(self) -> list[word_spans.Piece]:
        """The words of the command itself, past the redirections."""
        return [piece for piece, role in zip(self.pieces, self.roles) if role == "word"]

    def paths(self) -> list[word_spans.Piece]:
        """The words that may be a path: the command's own and the redirections' targets."""
        return [piece for piece, role in zip(self.pieces, self.roles) if role != "skip"]


class LineWalk:
    """One walk of a line: the links and the folders it made so far, and where it stands."""

    def __init__(self, standing: Standing, program_of: ProgramOf) -> None:
        self._standing = standing
        self._program_of = program_of
        self._links: list[linked_names.Link] = []
        self._folders: set[str] = set()

    def rewritten(self, text: str) -> str:
        """`text` with its words that lead through a link written as the place."""
        edits: list[tuple[int, int, str]] = []
        fed: list[bool] = []        # for each heredoc the text opened and not yet read: whether a shell reads it
        step = _Step()
        for piece in word_spans.pieces(text):
            if piece.kind == word_spans.WORD:
                step.add_word(piece)
            elif piece.kind == word_spans.BODY:
                if fed.pop(0) if fed else False:
                    self._read_nested(piece, edits)
            elif word_spans.REDIRECT.fullmatch(piece.value):
                step.add_redirect(piece.value)
            else:
                fed += [self._read_step(step, edits)] * step.heredocs
                if piece.value == "(":
                    self._standing.open()
                elif piece.value == ")":
                    self._standing.close()
                step = _Step()
        fed += [self._read_step(step, edits)] * step.heredocs
        return _spliced(text, edits)

    def _read_step(self, step: _Step, edits: list[tuple[int, int, str]]) -> bool:
        """Read one command: the links it makes, the folders, the words it leads through a link, where it
        moves to. True when the command is a shell."""
        words = [piece.value for piece in step.words()]
        program = self._program_of(words)[0] if words else []
        here = self._standing.here
        made = linked_names.links_of([LEADING_PWD.sub(lambda _: here, word) for word in program], here, self._folders)
        if made:
            self._links += [linked_names.Link(linked_names.led_by(link.name, self._links),
                                              linked_names.led_by(link.place, self._links)) for link in made]
            return False
        if program and os.path.basename(program[0]) == "mkdir":
            self._make_folders(program[1:], here)
        code = self._code_word(step, program)
        if code is not None:
            self._read_nested(code, edits)
        values = {piece.start: new for piece in step.paths() if piece is not code
                  and (new := self._led(piece.value, here)) is not None}
        edits += [(piece.start, piece.end, shlex.quote(values[piece.start]))
                  for piece in step.paths() if piece.start in values]
        if words:
            moved = self._program_of([values.get(piece.start, piece.value) for piece in step.words()])[0]
            if moved:
                self._standing.move(os.path.basename(moved[0]), moved[1:])
        return bool(program) and SHELL.fullmatch(os.path.basename(program[0])) is not None

    def _read_nested(self, piece: word_spans.Piece, edits: list[tuple[int, int, str]]) -> None:
        """Read the text of `piece` as lines of its own, from where the command stands: a shell runs them
        in a subshell, so a `cd` in them does not move this line."""
        self._standing.open()
        inner = self.rewritten(piece.value)
        self._standing.close()
        if inner != piece.value:
            edits.append((piece.start, piece.end, shlex.quote(inner) if piece.kind == word_spans.WORD else inner))

    def _code_word(self, step: _Step, program: list[str]) -> word_spans.Piece | None:
        """The word of a shell command that holds the code it runs (`bash -c 'code'`), or None."""
        if not program or SHELL.fullmatch(os.path.basename(program[0])) is None:
            return None
        words = step.words()
        for at, word in enumerate(program[1:], start=1):
            if word.startswith("-") and not word.startswith("--") and "c" in word[1:] and at + 1 < len(program):
                return words[len(words) - len(program) + at + 1]
        return None

    def _make_folders(self, names: list[str], here: str) -> None:
        """Keep the folders `mkdir` makes, and the ones above them it makes with `-p` (below `here`)."""
        for name in (name for name in names if not name.startswith("-") and not linked_names.UNKNOWN.search(name)):
            path = linked_names.full_path(name, here)
            while path not in self._folders and path.startswith(here + os.sep):
                self._folders.add(path)
                path = os.path.dirname(path)

    def _led(self, word: str, here: str) -> str | None:
        """The place `word` leads to when it leads through a link the line made, else None. A word read from
        `here` is a path; `--option=path` is the path after the `=`."""
        if not self._links:
            return None
        prefix, path = "", word
        if word.startswith("-") and "=" in word:
            head, _, path = word.partition("=")
            prefix = head + "="
        path = LEADING_PWD.sub(lambda _: here, path)
        if not path or linked_names.UNKNOWN.search(path):
            return None
        full = linked_names.full_path(path, here)
        led = linked_names.led_by(full, self._links)
        return None if led == full else prefix + led


def _spliced(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text
