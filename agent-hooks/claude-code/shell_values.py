"""The places a shell script names from where it stands, for the entry guard (`area-guard.py`, python_runs).

A script that runs a Python file of its own folder writes the file's name from where the script is:
`python3 "$(dirname "$0")/x.py"`, `here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd); python3 "$here/x.py"`.
Such a name is only known as the script runs, but the hook knows where the script is and where it is run
from, so `value_of` reads it: `$0` and `${BASH_SOURCE[0]}` (the script), `$PWD` / `${PWD}` / `$(pwd)` (the
folder it is run in), the variables the script sets earlier to such a place (`assigned`), and the
substitutions `dirname`, `basename`, `readlink -f`, `realpath` and `cd DIR && pwd`. A name built of
anything else (an argument, an environment variable, a command's output) is not known, and `value_of`
gives None for it. Nothing here runs a command or reads a file but to follow the links on a path.
"""

from __future__ import annotations

import os
import re
from typing import NamedTuple


class ScriptSetting(NamedTuple):
    """Where a script stands: the script (None for a command line), the folder it is run in (None when
    a `cd` may have moved it), and the variables it has set to a known place."""

    script: str | None
    here: str | None
    names: dict[str, str]


ASSIGNMENT = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
DECLARING = frozenset({"export", "readonly", "local", "declare"})
VARIABLE = re.compile(r"\$(?:\{(\w+)(?:\[0\])?\}|(\w+|0))")
DIRNAME = re.compile(r"dirname\s+(?:--\s+)?(.+)")
BASENAME = re.compile(r"basename\s+(?:--\s+)?(.+)")
RESOLVED = re.compile(r"(?:readlink\s+-f|realpath)\s+(?:--\s+)?(.+)")
CD_PWD = re.compile(r"cd\s+(?:-[LP]\s+)?(?:--\s+)?(.+?)\s*(?:&&|;)\s*pwd(?:\s+-[LP])?")
SCRIPT_NAMES = frozenset({"0", "BASH_SOURCE"})


def resolved_text(code: str, setting: ScriptSetting) -> str:
    """`code` with each expansion (`$(...)`, `${NAME}`, `$NAME`) whose value is known (value_of) and is a
    place that is there written as that place, so that a reader that cuts the words of a line at the
    quotes and blanks inside a nested substitution reads the place itself."""
    out: list[str] = []
    at = 0
    while at < len(code):
        end = _expansion_end(code, at) if code[at] == "$" else at
        value = value_of(code[at:end], setting) if end > at and not _moves(code, at) else None
        if value is not None and os.path.exists(value):
            out.append(value)
            at = end
        else:
            out.append(code[at])
            at += 1
    return "".join(out)


def assigned(code: str, script: str | None, here: str | None) -> dict[str, str]:
    """The places the lines of `code` set variables to (`NAME=value`), read in order. A variable set to
    two different places, or once to a place that is not known, is not known."""
    names: dict[str, str] = {}
    unknown: set[str] = set()
    for line in code.splitlines():
        for word in _leading_assignments(line):
            name, text = ASSIGNMENT.fullmatch(word).groups()
            value = value_of(text, ScriptSetting(script, here, names))
            if value is None or name in unknown or names.get(name, value) != value:
                names.pop(name, None)
                unknown.add(name)
            else:
                names[name] = value
    return names


def value_of(text: str, setting: ScriptSetting) -> str | None:
    """The text a shell word comes to as the script runs, or None when that is not known here."""
    text = text.replace('"', "").replace("'", "")
    out: list[str] = []
    at = 0
    while at < len(text):
        if text[at] == "`":
            return None
        if text.startswith("$(", at):
            end = _closing(text, at + 1)
            piece = None if end < 0 else _command(text[at + 2:end], setting)
            at = end + 1
        elif text[at] == "$":
            found = VARIABLE.match(text, at)
            piece = None if found is None else _variable(found.group(1) or found.group(2), setting)
            at = len(text) if found is None else found.end()
        else:
            out.append(text[at])
            at += 1
            continue
        if piece is None:
            return None
        out.append(piece)
    return "".join(out)


def _moves(text: str, at: int) -> bool:
    """Whether the expansion at `at` is what a `cd` or `pushd` goes to: a command line that moves is read
    where it stands, as it is for a name only known as the command runs."""
    return re.search(r"(?:^|[\s;&|(])(?:cd|pushd)\s+(?:-[LP]\s+)?[\"']?$", text[max(0, at - 30):at]) is not None


def _expansion_end(text: str, at: int) -> int:
    """Where the expansion that starts at the `$` at `at` ends (`at` when there is none there)."""
    if text.startswith("$(", at):
        end = _closing(text, at + 1)
        return at if end < 0 else end + 1
    found = VARIABLE.match(text, at)
    return at if found is None else found.end()


def _variable(name: str, setting: ScriptSetting) -> str | None:
    if name in SCRIPT_NAMES:
        return setting.script
    if name == "PWD":
        return setting.here
    return setting.names.get(name)


def _command(inner: str, setting: ScriptSetting) -> str | None:
    inner = inner.strip()
    if inner == "pwd":
        return setting.here
    for pattern, how in ((DIRNAME, os.path.dirname), (BASENAME, os.path.basename), (RESOLVED, os.path.realpath)):
        found = pattern.fullmatch(inner)
        if found is not None:
            value = value_of(found.group(1), setting)
            return None if value is None else how(value)
    found = CD_PWD.fullmatch(inner)
    if found is not None:
        value = value_of(found.group(1), setting)
        if value is None or (setting.here is None and not os.path.isabs(value)):
            return None
        return os.path.realpath(os.path.join(setting.here or os.sep, value))
    return None


def _closing(text: str, opening: int) -> int:
    """Where the `)` that closes the `(` at `opening` stands, or -1."""
    depth = 0
    for at in range(opening, len(text)):
        depth += {"(": 1, ")": -1}.get(text[at], 0)
        if depth == 0:
            return at
    return -1


def _leading_assignments(line: str) -> list[str]:
    """The words `NAME=value` a line begins with (after `export`, `local`, ...), each as the line writes it."""
    words = _words(line.strip())
    if words and words[0] in DECLARING:
        words = words[1:]
    found = []
    for word in words:
        if ASSIGNMENT.fullmatch(word) is None:
            break
        found.append(word)
    return found


def _words(line: str) -> list[str]:
    """The words of a line as it writes them (quotes and substitutions kept): cut at a blank or a
    `;` `&` `|` that stands outside quotes and substitutions."""
    words: list[str] = []
    word: list[str] = []
    quote = ""
    depth = 0
    for char in line:
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth <= 0 and (char.isspace() or char in ";&|#"):
            if word:
                words.append("".join(word))
                word = []
            if char in ";&|#":
                break
            continue
        word.append(char)
    if word:
        words.append("".join(word))
    return words
