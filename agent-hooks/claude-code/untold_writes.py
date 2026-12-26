"""Whether a command line may write where reading it command by command does not see.

area-guard.py holds what a command writes into an area's folders to that area's word list, and reads
the line up to the last command it sees writing there (writing_parts). A command by itself does not
know what the commands before it set, so a later one may write there unseen: to a name held in a
variable or a loop's variable, to a substitution's output, or to a relative name after a `cd` whose
folder is not told. writing_parts asks here, and reads every command of the line when the answer is
yes.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from programs import registry

#: What a name holds while a part of it is not read.
UNREAD = re.compile(r"[$`]")
#: A variable the line sets to a new temporary file or folder, which lies in no area.
MADE_TEMPORARY = re.compile(r"\b([A-Za-z_]\w*)=\"?\$\(\s*mktemp\b")
VARIABLE_NAME = re.compile(r"\$\{?([A-Za-z_]\w*)")
#: An option after which the next word is the script of an in-place editor, so no operand is one.
SCRIPT_OPTION = re.compile(r"-[A-Za-z]*[eEf]|--expression(?:=.*)?|--file(?:=.*)?")


class Step(NamedTuple):
    """What writing_parts knows of one command of the line."""

    program: Sequence[str]      # its words from its program on
    targets: Sequence[Path]     # what reading it by itself sees it write
    redirected: bool            # a redirection of it writes a file


def writes_a_file(redirects: Iterable[tuple[str, str]]) -> bool:
    """Whether a redirection writes a file: not `/dev/null`, and not another descriptor (`2>&1`)."""
    return any(">" in operator and target != "/dev/null"
               and not (operator.endswith("&") and (target == "-" or target.isdigit()))
               for operator, target in redirects)


def _may_hold_an_area(written: Iterable[Path], written_from_root: Callable[[], Iterable[Path]],
                      folders: Sequence[Path]) -> bool:
    """Whether a name of the line that still holds an expansion may lie in one of `folders`: it begins
    with one (read from `/`, it stands right below it), or an area lies under the folder spelled ahead
    of the part not read."""
    unread = [str(path) for path in written if UNREAD.search(str(path))]
    if not unread:
        return False
    if any(str(path).startswith(("/$", "/`")) for path in written_from_root()):
        return True
    for name in unread:
        head = Path(name[:UNREAD.search(name).start()].rpartition("/")[0] or "/")
        if any(folder == head or head in folder.parents for folder in folders):
            return True
    return False


def _edits_in_place_unread(program: Sequence[str], filled: Callable[[str], str]) -> bool:
    """Whether an editor that writes the files it is handed (`sed -i`) is handed one the line does not
    tell. Such a write counts files that are there, so a name in a variable is seen by no reading."""
    if not program:
        return False
    tool, args = os.path.basename(program[0]), list(program[1:])
    options = registry.words_of(tool, "writes", "when_option_prefix")
    if not options or not any(word.startswith(tuple(options)) for word in args):
        return False
    operands = [word for word in args if word and not word.startswith("-")]
    if not any(SCRIPT_OPTION.fullmatch(word) for word in args):
        operands = operands[1:]
    return any(filled(word).startswith(("$", "`")) for word in operands)


def _outside(target: str, folders: Sequence[Path], holds: Callable[[Path], bool]) -> bool:
    """Whether a folder spelled whole lies in no area and has none under it."""
    if UNREAD.search(target) or not target.startswith("/"):
        return False
    folder = Path(os.path.normpath(target))
    return not holds(folder / "file") and not any(folder in each.parents for each in folders)


def _writes_after_a_move_not_told(steps: Sequence[Step], line: str, folders: Sequence[Path], holds: Callable[[Path], bool],
                                  filled: Callable[[str], str], chained: Callable[[str], str]) -> bool:
    """Whether a command writes a file after a `cd` whose folder the line does not tell: a relative name
    there may be anywhere. A variable set after `&&` (`cd a && S=/tmp/x`) holds its value or nothing, so a `cd`
    to it is told when that value lies outside every area."""
    temporary = set(MADE_TEMPORARY.findall(line))
    moved = False
    for step in steps:
        tool = os.path.basename(step.program[0]) if step.program else ""
        if tool in ("cd", "pushd"):
            word = next((word for word in step.program[1:] if not word.startswith("-")), "")
            target = filled(word)
            names = set(VARIABLE_NAME.findall(target))
            moved = moved or bool(UNREAD.search(target)) and not (names and names <= temporary) \
                and not _outside(chained(word), folders, holds)
        elif moved and (step.redirected or step.targets):
            return True
    return False


def any_unseen(steps: Sequence[Step], line: str, *, written: Sequence[Path],
               written_from_root: Callable[[], Iterable[Path]], folders: Sequence[Path],
               holds: Callable[[Path], bool], filled: Callable[[str], str], chained: Callable[[str], str]) -> bool:
    """Whether the line may write into an area by a command not seen to. `written` is what reading the
    whole line sees it write, `written_from_root` the same read as if the line stood in `/`, `folders`
    the areas' folders, `filled` writes out the variables whose value the line leaves in no doubt, and `chained`
    those set after `&&` too."""
    seen = {path for step in steps for path in step.targets}
    return any(holds(path) and path not in seen for path in written) \
        or _may_hold_an_area(written, written_from_root, folders) \
        or any(_edits_in_place_unread(step.program, filled) for step in steps) \
        or _writes_after_a_move_not_told(steps, line, folders, holds, filled, chained)
