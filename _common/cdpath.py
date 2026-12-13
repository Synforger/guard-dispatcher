"""Where `cd` / `pushd` to a bare name goes under CDPATH, as bash reads it. The readers that follow where
a command line stands (area-guard.py's Standing, calls/line_writes.py, command_folder.py) ask `moved`; the
hook tells the line of the call it judges with `judging`, since the value may be set there while the reader
steps through the code of one of its parts."""

from __future__ import annotations

import os
import re
from typing import NamedTuple

#: What `moved` answers when CDPATH holds a value that only the run of the line tells.
UNREAD = "\0unread"

#: Quoted text and escaped characters: nothing in them sets a variable of the line that holds them.
QUOTED = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*"|\\.""", re.DOTALL)
#: One word of an assignment's value as written.
VALUE = re.compile(r"""(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|\$\([^()]*\)|`[^`]*`|[^\s;&|()<>"'`\\])*""")
SET = re.compile(r"(?<![\w$.\-{])CDPATH(?P<append>\+?)=")
#: The commands that drop CDPATH, or give it a value the line does not spell.
DROPPED = re.compile(r"(?<![\w.-])unset[ \t]+(?:-v[ \t]+)?(?:\w+[ \t]+)*CDPATH(?!\w)")
GIVEN = re.compile(r"(?<![\w.-])(?:(?:read|mapfile|readarray|getopts)\b[^\n;&|]*[ \t]|for[ \t]+|-v[ \t]+)CDPATH(?!\w)")
#: The builtins whose assignment stays for the commands after them.
DECLARING = frozenset({"declare", "export", "local", "readonly", "typeset"})
#: What may stand between an assignment made for one command and the `cd` it is made for.
BEFORE_COMMAND = re.compile(r"[ \t]*(?:(?:\w+=\S*|builtin|command)[ \t]+)*")
ASSIGNMENTS = re.compile(rf"(?:[ \t]*\w+\+?={VALUE.pattern})*[ \t]*")
VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")

_judged = ""


class Setting(NamedTuple):
    """One place of a line that gives CDPATH a value."""

    end: int                 # where it has been made
    value: str | None        # as written; None when the line does not spell it
    stays: bool              # whether the commands after its own still have it


def judging(line: str) -> None:
    """The command line of the call the hook judges, its heredoc bodies taken out."""
    global _judged
    _judged = line


def moved(target: str, here: str, line: str = "", occurrence: int = -1) -> str | None:
    """The folder CDPATH takes `cd target` to from `here`: the first of its folders that holds a folder of
    that name now. None where CDPATH says nothing: the `cd` goes under `here`. UNREAD where its value cannot
    be told. `line` is the code the reader steps through, and `occurrence` which of its `cd target`s this is
    (-1: the last)."""
    if not target or target == "-" or target.startswith("/") or target.split("/", 1)[0] in (".", ".."):
        return None
    value = _value(target, line, occurrence)
    if value is None:
        value = _value(target, _judged, -1)
    if value is None:
        value = os.environ.get("CDPATH", "")
    if not value:
        return None
    if "$" in value or "`" in value:
        return UNREAD
    for entry in value.split(":"):
        found = os.path.join(here, os.path.expanduser(entry), target)
        if os.path.isdir(found):
            return found
    return None


def _value(target: str, line: str, occurrence: int) -> str | None:
    """The value `line` has given CDPATH by its `cd target`, the variables in it written out where the line
    or the environment tells them; None when the line gives it none there."""
    if "CDPATH" not in line:
        return None
    masked = QUOTED.sub(lambda m: m.group(0)[0] + "_" * (len(m.group(0)) - 2) + m.group(0)[-1]
                        if len(m.group(0)) > 1 and m.group(0)[0] in "'\"" else "__", line)
    moves = list(re.finditer(rf"(?<![\w./-])(?:cd|pushd)(?:[ \t]+-[-\w@]*)*[ \t]+[\"']?{re.escape(target)}(?![\w.-])",
                             line))
    at = moves[occurrence if -len(moves) <= occurrence < len(moves) else -1].start() if moves else len(line)
    value: str | None = None
    for setting in sorted(_settings(line, masked)):
        if setting.end <= at and not _closed(masked[setting.end:at]) \
                and (setting.stays or BEFORE_COMMAND.fullmatch(line[setting.end:at])):
            value = "$?" if setting.value is None else _written_out(setting.value, masked, line, value)
    return value


def _closed(between: str) -> bool:
    """Whether a `( ... )` that was open where `between` begins closes in it."""
    depth = 0
    for character in between:
        depth += (character == "(") - (character == ")")
        if depth < 0:
            return True
    return False


def _settings(line: str, masked: str) -> list[Setting]:
    """Every place of `line` that gives CDPATH a value or drops it."""
    found = [Setting(m.end(), "", True) for m in DROPPED.finditer(masked)]
    found += [Setting(m.end(), None, True) for m in GIVEN.finditer(masked)]
    for made in SET.finditer(masked):
        written = VALUE.match(line, made.end())
        end = written.end()
        command = re.split(r"[;&|()\n]", masked[:made.start()])[-1].split()
        after = masked[ASSIGNMENTS.match(masked, end).end():]
        stays = bool(DECLARING.intersection(command)) or not after or after[0] in ";\n)#" \
            or after.startswith(("&&", "||"))
        found.append(Setting(end, None if made.group("append") else written.group(0), stays))
    return found


def _written_out(written: str, masked: str, line: str, before: str | None) -> str:
    """The value as written, quotes taken off and each variable filled from `before` (CDPATH itself), from
    the one literal assignment of the line, or from the environment; one that none of them tells stays."""
    text = re.sub(r"""'([^']*)'|"((?:\\.|[^"\\])*)\"|\\(.)""",
                  lambda m: next(part for part in m.groups() if part is not None), written)

    def told(m: re.Match) -> str:
        name = m.group(1) or m.group(2)
        if name == "CDPATH":
            return before if before is not None else os.environ.get(name, "")
        if name == "PWD":
            return "."
        made = [VALUE.match(line, at.end()).group(0).strip("\"'")
                for at in re.finditer(rf"(?<![\w$.-]){name}=", masked)]
        if made:
            return made[0] if len(set(made)) == 1 and "$" not in made[0] else m.group(0)
        return os.environ.get(name, m.group(0))

    # bash reads `~` at the head of each entry as the home folder.
    return ":".join(os.path.expanduser(entry) for entry in VARIABLE.sub(told, text).split(":"))
