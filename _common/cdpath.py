"""Where `cd` / `pushd` to a bare name goes under CDPATH, as bash reads it. The readers that follow where
a command line stands (area-guard.py's Standing, calls/line_writes.py, command_folder.py) ask `moved`.

No reading of a value is trusted to clear a call: where a `cd` was read to go elsewhere (`took`), the hook
judges the call again with CDPATH given no say (`without`, `OFF`), and either judgement refuses. The hook
tells the line of the call it judges with `judging`, since the value may be set there while the reader
steps through the code of one of its parts. Such code may be a child shell's, so of the values the judged
line sets it is given only those a child gets: an exported one, and one set for the shell that runs it."""

from __future__ import annotations

import contextlib
import os
import re
from collections.abc import Iterator
from typing import NamedTuple

from shell_lines import HEREDOC

#: What `moved` answers when CDPATH holds a value that only the run of the line tells.
UNREAD = "\0unread"
#: The variable of the environment that gives CDPATH no say: every `cd` is read under the folder it stands in.
OFF = "GUARD_CDPATH_NO_SAY"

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
#: What hands CDPATH on to the child shells: it exported by name or with its value, or every variable.
EXPORTED = re.compile(r"(?<![\w.-])(?:(?:export|(?:declare|typeset)[ \t]+-\w*x\w*)[ \t]+(?:[^;&|()\n]*[ \t])?CDPATH(?!\w)"
                      r"|set[ \t]+(?:-\w*a\w*|-o[ \t]+allexport)(?!\w))")
#: A shell an assignment is made for, past what only runs it.
FOR_SHELL = re.compile(r"[ \t]*(?:(?:\w+=\S*|-\S+|builtin|command|env|exec|nice|nohup|sudo|time)[ \t]+)*"
                       r"(?:\S*/)?(?:ash|bash|dash|ksh|sh|zsh)(?![\w.-])")
#: An option that hands a shell a string to run.
SHELL_STRING = re.compile(r"(?<![\w-])-\w*c(?![\w-])")
#: What may stand between an assignment made for one command and the `cd` it is made for.
BEFORE_COMMAND = re.compile(r"[ \t]*(?:(?:\w+=\S*|builtin|command)[ \t]+)*")
ASSIGNMENTS = re.compile(rf"(?:[ \t]*\w+\+?={VALUE.pattern})*[ \t]*")
VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")

_judged = ""
_took = False


class Setting(NamedTuple):
    """One place of a line that gives CDPATH a value."""

    end: int                 # where it has been made
    value: str | None        # as written; None when the line does not spell it
    stays: bool              # whether the commands after its own still have it
    for_shell: bool          # whether it is made for a shell the command starts


def judging(line: str) -> None:
    """The command line of the call the hook judges, its heredoc bodies taken out."""
    global _judged, _took
    _judged, _took = line, False


def took() -> bool:
    """Whether a `cd` of the judged call was read to go to another folder than without CDPATH."""
    return _took


@contextlib.contextmanager
def without() -> Iterator[None]:
    """Give CDPATH no say for as long as the block runs."""
    before = os.environ.get(OFF)
    os.environ[OFF] = "1"
    try:
        yield
    finally:
        os.environ.pop(OFF) if before is None else os.environ.update({OFF: before})


def judged_line() -> str:
    """The command line `judging` was told, for a reader that steps through no line of its own."""
    return _judged


def moved(target: str, here: str, line: str = "", occurrence: int = -1) -> str | None:
    """The folder CDPATH takes `cd target` to from `here`: the first of its folders that holds a folder of
    that name now. None where CDPATH says nothing: the `cd` goes under `here`. UNREAD where its value cannot
    be told. `line` is the code the reader steps through, and `occurrence` which of its `cd target`s this is
    (-1: the last)."""
    global _took
    if os.environ.get(OFF) or not target or target == "-" or target.startswith("/") or target.split("/", 1)[0] in (".", ".."):
        return None
    value = _value(target, line, occurrence)
    if value is None:
        value = _value(target, _judged, -1, child=not _run_by_this_shell(line))
    if value is None:
        value = os.environ.get("CDPATH", "")
    if not value:
        return None
    if "$" in value or "`" in value:
        return UNREAD
    for entry in value.split(":"):
        found = os.path.join(here, os.path.expanduser(entry), target)
        if os.path.isdir(found):
            _took = _took or os.path.realpath(found) != os.path.realpath(os.path.join(here, target))
            return found
    return None


def _run_by_this_shell(code: str) -> bool:
    """Whether `code` is run by the shell of the judged line itself (`$( … )`, backticks, `eval`), so that it
    has the variables that shell has. A line that hands any shell a string is taken to run none so."""
    if not code or SHELL_STRING.search(_judged):
        return False
    head = re.escape(code.strip().split("\n")[0][:40])
    return re.search(rf"(?:\$\(|`|(?<![\w-])eval[ \t]+[\"']?)[ \t]*{head}", _judged) is not None


def _value(target: str, line: str, occurrence: int, *, child: bool = False) -> str | None:
    """The value `line` has given CDPATH by its `cd target`, the variables in it written out where the line
    or the environment tells them; None when the line gives it none there. With `child`, the value a shell
    the line starts gets."""
    if "CDPATH" not in line:
        return None
    line = _without_bodies(line)
    masked = QUOTED.sub(lambda m: m.group(0)[0] + "_" * (len(m.group(0)) - 2) + m.group(0)[-1]
                        if len(m.group(0)) > 1 and m.group(0)[0] in "'\"" else "__", line)
    moves = list(re.finditer(rf"(?<![\w./-])(?:cd|pushd)(?:[ \t]+-[-\w@]*)*[ \t]+[\"']?{re.escape(target)}(?![\w.-])",
                             line))
    at = moves[occurrence if -len(moves) <= occurrence < len(moves) else -1].start() if moves else len(line)
    value: str | None = None
    # A variable the environment already holds is exported: what the line sets it to is, too.
    exported = "CDPATH" in os.environ or EXPORTED.search(masked[:at]) is not None
    for setting in sorted(_settings(line, masked)):
        if setting.end > at or _closed(masked[setting.end:at]):
            continue
        if not child:
            held = setting.stays or BEFORE_COMMAND.fullmatch(line[setting.end:at]) is not None
        else:
            held = setting.value == "" or (exported and setting.stays) \
                or (setting.for_shell and not re.search(r"[;&|\n]", masked[setting.end:at]))
        if held:
            value = "$?" if setting.value is None else _written_out(setting.value, masked, line, value)
    return value


def _without_bodies(line: str) -> str:
    """The line without the bodies of its heredocs: text a command is fed sets nothing in the shell that reads
    the line (a body a shell runs is read as code of its own)."""
    at = 0
    while opening := HEREDOC.search(line, at):
        start = line.find("\n", opening.end()) + 1
        if not start:
            break
        close = re.compile(rf"^\t*{re.escape(opening.group(3))}[ \t]*$", re.M).search(line, start)
        line = line[:start] + (line[close.end():] if close else "")
        at = start
    return line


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
    found = [Setting(m.end(), "", True, False) for m in DROPPED.finditer(masked)]
    found += [Setting(m.end(), None, True, False) for m in GIVEN.finditer(masked)]
    for made in SET.finditer(masked):
        written = VALUE.match(line, made.end())
        end = written.end()
        command = re.split(r"[;&|()\n]", masked[:made.start()])[-1].split()
        after = masked[ASSIGNMENTS.match(masked, end).end():]
        stays = bool(DECLARING.intersection(command)) or not after or after[0] in ";\n)#" \
            or after.startswith(("&&", "||"))
        found.append(Setting(end, None if made.group("append") else written.group(0), stays,
                             not stays and FOR_SHELL.match(after) is not None))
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
