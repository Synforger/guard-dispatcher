"""The names a shell text fixes before it runs a file, written out as the paths they are, for the
entry guard (`area-guard.py`, python_runs): `python3 "$here/walk.py"` is read as the file it names
once `here` is known to be the folder the script stands in.

A name is written out where it can be told without running anything:

- `$PWD`, `$(pwd)`: the folder the text starts in, until the text moves with `cd`, `pushd` or `popd`
  (a `cd` inside `$( ... )` moves no one);
- `$0`, `${BASH_SOURCE[0]}`: the file the text was read from, when the text is that file's whole;
- `$(dirname X)`, `$(readlink -f X)`, `$(realpath X)` and `$(cd [-P] X && pwd [-P])` of names that are
  written out;
- a variable the text sets once, on a line of its own, to such a value, and uses after that line; and
  one a script sets to its own file and then follows through its links
  (`while [ -L "${src}" ]; do ... done`), which is the file's real path.

What stays as written: a name set twice, in a loop, by `read`, `local` or `for`, or in a text with an
`eval`; one built from `mktemp`, an argument, the environment or what a program prints; a name inside
single quotes, which no shell expands. A file the text sources may set names again: it is not looked
into, and a name is told as the text sets it.

The text keeps its shape (the same words, the same quotes) with each name that is told put in its
place, so the readers of a command read it as any other. Only `realpath` looks at the disk.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import NamedTuple

#: What a path put in a text is made of: no space, quote or glob character that would read as other words.
SAFE_PATH = re.compile(r"/[\w@%+=:,./-]*")
#: Characters that end a word of a shell command, outside quotes.
WORD_BREAKS = frozenset(" \t\n;&|(){}<>")
#: The words that move where a shell text stands.
MOVING = frozenset({"cd", "pushd", "popd"})
#: Where a quote, a name or a substitution can start.
SPECIAL = re.compile(r"""['"`$#<\n]""")
#: `<<EOF`, `<<-'EOF'`: a heredoc, with the word that closes its body.
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([A-Za-z_]\w*))")
#: What may stand before the `#` that opens a comment.
BEFORE_COMMENT = frozenset(" \t\n;&|(")
#: A variable or a special parameter written with `$`: `$here`, `${here}`, `$0`, `${BASH_SOURCE[0]}`.
PARAMETER = re.compile(r"\$(?:\{([A-Za-z_]\w*|\d|BASH_SOURCE\[0\])\}|([A-Za-z_]\w*|\d))")
EVAL = re.compile(r"\beval\b")
#: Options of the commands that give a path back, which change nothing for the path of a file.
PATH_OPTIONS = frozenset({"-f", "-e", "-m", "-n", "--"})
LOGICAL_OR_PHYSICAL = frozenset({"-P", "-L", "--"})
#: The names that stand for the file a script is run from.
SCRIPT_NAMES = frozenset({"0", "BASH_SOURCE", "BASH_SOURCE[0]"})
#: Every place a text sets a name, or may: an assignment (alone or in front of a command), a loop,
#: `read`, `local`, `declare`, `unset`, `printf -v`, `getopts`.
SETS = (r"(?<![\w$.{{/-]){name}\+?=(?!=)"
        r"|\bfor\s+{name}\s+in\b"
        r"|\b(?:local|declare|typeset|unset|mapfile|readarray|read)\b[^\n;&|<>]*(?<![$\w{{]){name}\b"
        r"|\bprintf\s+-v\s+{name}\b|\bgetopts\s+\S+\s+{name}\b")
#: A variable set on a line of its own, perhaps after `export`.
LINE_SETS = re.compile(r"(?m)^[ \t]*(?:(?:export|readonly)[ \t]+)?([A-Za-z_]\w*)=")
LINK_LOOP = r"\bwhile\s+\[\s+-L\s+\"?\$\{{?{name}\}}?\"?\s+\]\s*;?\s*do\b(.*?)\bdone\b"


class Binding(NamedTuple):
    """A variable a text sets once: where its value starts, the value as written, and whether a
    loop follows the links of the path it was first given."""

    start: int
    raw: str
    follows_links: bool


def written_out(text: str, *, here: str, script: Path | None = None) -> str:
    """The shell `text`, which starts in the folder `here`, with the names that can be told written
    out (see the module's docstring). `script` is the file `text` was read from, when `text` is that
    file's whole: only then is `$0` a file."""
    if "$" not in text and "`" not in text:
        return text
    return _Names(text, here, script).spelled()


def _after(text: str, start: int) -> int:
    """Where the construct that opens at `start` (a quote, a backtick, `$(` or `${`) ends, or -1 when
    it is left open."""
    kind = text[start]
    if kind == "'":
        end = text.find("'", start + 1)
        return -1 if end < 0 else end + 1
    if kind in "\"`":
        return _close(text, start + 1, kind, "")
    opener = text[start + 1]
    return _close(text, start + 2, ")" if opener == "(" else "}", opener)


def _close(text: str, at: int, closer: str, opener: str) -> int:
    """Where the construct whose closing character is `closer` ends, reading from `at` inside it, or
    -1: what is nested in it (quotes, substitutions) is passed over whole."""
    depth = 1
    while at < len(text):
        char = text[at]
        if char == "\\":
            at += 2
        elif char == closer:
            depth -= 1
            if depth == 0:
                return at + 1
            at += 1
        elif opener and char == opener:
            depth += 1
            at += 1
        elif char == "`" or text.startswith(("$(", "${"), at) or (char in "'\"" and closer != '"'):
            at = _after(text, at)
            if at < 0:
                return -1
        else:
            at += 1
    return -1


def _word_end(text: str, start: int) -> int:
    """Where the word that starts at `start` ends, or -1 when it is left open."""
    at = start
    while at < len(text) and text[at] not in WORD_BREAKS:
        if text[at] == "\\":
            at += 2
        elif text[at] in "'\"`" or text.startswith(("$(", "${"), at):
            at = _after(text, at)
            if at < 0:
                return -1
        else:
            at += 1
    return at


def _heredoc_at(text: str, at: int) -> tuple[str, bool, int] | None:
    """(the word that closes the body, whether leading tabs are cut, where the operator ends) for
    the heredoc operator at `at`, or None (`<<<` is a here-string)."""
    found = None if text.startswith("<<<", at) else HEREDOC.match(text, at)
    if found is None:
        return None
    return found.group(2) or found.group(3) or found.group(4), found.group(1) == "-", found.end()


def _past_bodies(text: str, newline: int, heredocs: list[tuple[str, bool]]) -> int:
    """Where the bodies of the heredocs opened on the line that ends at `newline` end, after the
    line that closes the last (the end of the text where one is left open)."""
    at = newline + 1
    for closer, cut_tabs in heredocs:
        while at < len(text):
            end = text.find("\n", at)
            end = len(text) if end < 0 else end
            line = text[at:end].lstrip("\t") if cut_tabs else text[at:end]
            at = min(end + 1, len(text))
            if line == closer:
                break
    return at


class _Names:
    """One text, read for the names it fixes."""

    def __init__(self, text: str, here: str, script: Path | None) -> None:
        self._text = text
        self._here = here
        self._script = None if script is None else str(script)
        self._moves_at: int | None = None
        self._bindings: dict[str, Binding] | None = None
        self._values: dict[str, str | None] = {}

    def spelled(self) -> str:
        """The text with every name that is told put in its place."""
        return self._spell(self._text, None)

    def _spell(self, text: str, fixed_at: int | None) -> str:
        """`text` with each name that is told put in its place, outside single quotes. A name is told
        where it stands in the main text: `fixed_at` when `text` is a word taken out of it, else its own place."""
        out, at, double = [], 0, False
        heredocs: list[tuple[str, bool]] = []
        while (found := SPECIAL.search(text, at)) is not None:
            start = found.start()
            out.append(text[at:start])
            char = text[start]
            at = start + 1
            if double and char not in "\"$`":
                pass
            elif char == "'":
                end = _after(text, start)
                at = len(text) if end < 0 else end
            elif char == "#":
                if start == 0 or text[start - 1] in BEFORE_COMMENT:
                    at = text.find("\n", start) if "\n" in text[start:] else len(text)
            elif char == "\n":
                if heredocs:
                    at = _past_bodies(text, start, heredocs)
                    heredocs = []
            elif char == "<":
                if (opened := _heredoc_at(text, start)) is not None:
                    heredocs.append(opened[:2])
                    at = opened[2]
            elif char == '"':
                double = not double
            else:
                told = self._told(text, start, start if fixed_at is None else fixed_at)
                if told is not None:
                    out.append(told[0])
                    at = told[1]
                    continue
            out.append(text[start:at])
        out.append(text[at:])
        return "".join(out)

    def _told(self, text: str, start: int, at: int) -> tuple[str, int] | None:
        """(the path, where the name ends) for the name or substitution that starts at `start` in
        `text`, used at `at` of the main text, or None when it is not told."""
        value: str | None = None
        end = start
        if text[start] == "`" or (text.startswith("$(", start) and not text.startswith("$((", start)):
            end = _after(text, start)
            if end > 0:
                inner = text[start + 1:end - 1] if text[start] == "`" else text[start + 2:end - 1]
                value = self._command(inner, at)
        elif (found := PARAMETER.match(text, start)) is not None:
            end = found.end()
            value = self._parameter(found.group(1) or found.group(2), at)
        if value is None or SAFE_PATH.fullmatch(value) is None:
            return None
        return value, end

    def _parameter(self, name: str, at: int) -> str | None:
        """The path a variable or special parameter stands for where it is used at `at`."""
        if name == "PWD":
            return self._folder(at)
        if name in SCRIPT_NAMES:
            return self._script if self._script is not None and not self._moved(at) else None
        binding = self._table().get(name)
        return None if binding is None or binding.start >= at else self._value(name, binding)

    def _folder(self, at: int) -> str | None:
        """The folder the text stands in at `at`, None once it has moved."""
        return None if self._moved(at) else self._here

    def _moved(self, at: int) -> bool:
        """Whether the text has moved with `cd`, `pushd` or `popd` before `at`."""
        if self._moves_at is None:
            self._moves_at = self._first_move()
        return at > self._moves_at

    def _first_move(self) -> int:
        """Where the first word that moves the text stands (0 where the text cannot be read to tell),
        outside quotes, comments and what runs inside `$( ... )` or backticks."""
        text, at = self._text, 0
        heredocs: list[tuple[str, bool]] = []
        while at < len(text):
            char = text[at]
            if char == "\n" and heredocs:
                at = _past_bodies(text, at, heredocs)
                heredocs = []
            elif char == "<" and (opened := _heredoc_at(text, at)) is not None:
                heredocs.append(opened[:2])
                at = opened[2]
            elif char in WORD_BREAKS:
                at += 1
            elif char == "#":
                at = text.find("\n", at)
                if at < 0:
                    break
            else:
                start, word = at, []
                while at < len(text) and text[at] not in WORD_BREAKS:
                    if text[at] in "'\"`" or text.startswith(("$(", "${"), at):
                        end = _after(text, at)
                        if end < 0:
                            return 0
                        word.append("\0")
                        at = end
                    else:
                        word.append(text[at])
                        at += 1
                if "".join(word) in MOVING:
                    return start
        return len(text)

    def _command(self, inner: str, at: int) -> str | None:
        """The path a command inside `$( ... )` gives back: `pwd`, `dirname X`, `readlink -f X`,
        `realpath X`, or `cd [-P] X && pwd [-P]`."""
        commands = _commands(inner)
        if not commands or len(commands) > 2:
            return None
        if len(commands) == 2:
            (cd, *moved), (pwd, *options) = commands
            operands = [word for word in moved if word not in LOGICAL_OR_PHYSICAL]
            if cd != "cd" or pwd != "pwd" or not set(options) <= LOGICAL_OR_PHYSICAL or len(operands) != 1:
                return None
            return self._standing_in(operands[0], at, physical="-P" in [*moved, *options])
        name, *args = commands[0]
        if name == "pwd" and set(args) <= LOGICAL_OR_PHYSICAL:
            folder = self._folder(at)
            return folder if folder is None or "-P" not in args else os.path.realpath(folder)
        operands = [word for word in args if word not in PATH_OPTIONS]
        if len(operands) != 1 or operands[0].startswith("-") or name not in ("dirname", "readlink", "realpath"):
            return None
        path = self._expand(operands[0], at)
        if path is None or not os.path.isabs(path):
            return None
        return (os.path.dirname(path) or None) if name == "dirname" else os.path.realpath(path)

    def _standing_in(self, operand: str, at: int, *, physical: bool) -> str | None:
        """The folder `cd X && pwd` gives back."""
        path = self._expand(operand, at)
        if path is not None and not os.path.isabs(path):
            folder = self._folder(at)
            path = None if folder is None else os.path.join(folder, path)
        if path is None:
            return None
        return os.path.realpath(path) if physical else os.path.normpath(path)

    def _expand(self, word: str, at: int) -> str | None:
        """The text of one word of the text, used at `at`, as the shell reads it, or None where a part
        of it is not told."""
        spelled = self._spell(word, at)
        return None if "$" in spelled or "`" in spelled else _unquoted(spelled)

    def _value(self, name: str, binding: Binding) -> str | None:
        """What a variable that is set once stands for: the value of the line that sets it."""
        if name in self._values:
            return self._values[name]
        self._values[name] = None            # a name defined by itself is not told
        told = self._expand(binding.raw, binding.start)
        if told is not None and binding.follows_links:
            told = os.path.realpath(told) if told == self._script else None
        if told is not None and SAFE_PATH.fullmatch(told) is None:
            told = None
        self._values[name] = told
        return told

    def _table(self) -> dict[str, Binding]:
        if self._bindings is None:
            self._bindings = {} if EVAL.search(self._text) else _bound_once(self._text)
        return self._bindings


def _bound_once(text: str) -> dict[str, Binding]:
    """The variables a text sets on a line of its own and nowhere else, or elsewhere only in the one
    loop that follows the links of the path they were first given."""
    bound: dict[str, Binding] = {}
    seen: set[str] = set()
    for line in LINE_SETS.finditer(text):
        name = line.group(1)
        if name in seen:
            continue
        seen.add(name)
        end = _word_end(text, line.end())
        sets = [found.start() for found in re.finditer(SETS.format(name=re.escape(name)), text)]
        others = [at for at in sets if at != line.start(1)]
        if end < 0 or line.start(1) not in sets:
            continue
        if not others:
            bound[name] = Binding(line.end(), text[line.end():end], False)
        elif _all_in_one_loop(text, name, others):
            bound[name] = Binding(line.end(), text[line.end():end], True)
    return bound


def _all_in_one_loop(text: str, name: str, places: list[int]) -> bool:
    """Whether the text has one `while [ -L "$name" ]` loop and every one of `places` stands in it."""
    loops = list(re.finditer(LINK_LOOP.format(name=re.escape(name)), text, re.S))
    return len(loops) == 1 and all(loops[0].start(1) <= at < loops[0].end(1) for at in places)


def _commands(inner: str) -> list[list[str]] | None:
    """The commands inside `$( ... )` as lists of words as written, split at `&&` and `;`, or None
    when there is a pipe, a redirection or anything else that is not a plain command."""
    commands: list[list[str]] = [[]]
    at = 0
    while at < len(inner):
        char = inner[at]
        if char in " \t\n":
            at += 1
        elif inner.startswith("&&", at) or char == ";":
            commands.append([])
            at += 2 if char == "&" else 1
        elif char in "|&<>(){}":
            return None
        else:
            end = _word_end(inner, at)
            if end <= at:
                return None
            commands[-1].append(inner[at:end])
            at = end
    return [command for command in commands if command]


def _unquoted(word: str) -> str | None:
    """The text of a word without its quotes, as the shell reads them, or None when it holds anything
    that does not read as one fixed word (a glob character, a space, an escape in double quotes)."""
    out: list[str] = []
    at = 0
    while at < len(word):
        char = word[at]
        if char in "'\"":
            end = _after(word, at)
            inner = word[at + 1:end - 1]
            if end < 0 or (char == '"' and "\\" in inner):
                return None
            out.append(inner)
            at = end
        elif char == "\\":
            out.append(word[at + 1:at + 2])
            at += 2
        elif char in WORD_BREAKS or char in "*?[~":
            return None
        else:
            out.append(char)
            at += 1
    return "".join(out)
