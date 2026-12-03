"""The folder each command of a command line runs in, read from the `cd`s written before it.

A relative name in a command (`scp a.tar host:/x/`, `curl -T a.tar`, `< a.tar`) is the file at that
name in the folder the command stands in, and a `cd`, a `pushd` or a subshell's `cd` before it moves
that folder. outgoing.py reads the files a command sends and the code it runs from here, so that
the three readers of a command line (curl, the other network commands, the code it hands on) look
for a file in the same place.

A move to a folder only known as the command runs (`cd "$X"`, `cd $(...)`, `cd -`, `popd`), or to
one that is not there yet, leaves the folder unknown: its last known path stays for a reader that
only needs somewhere to look, and `is_known` is False, so a reader of a file refuses to name one
relative to it. An absolute name does not depend on the folder, and a move to an absolute folder
that is there makes it known again.

The commands of one line come as a flat list: a subshell's `cd` is read as moving the folder for
every command after it, `(cd a; true); scp b h:/` included. Hence a file named after one is looked
for in the wrong folder, and the reader that does not find it refuses.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

from path_forms import resolved
from shell_commands import Command, expands, globs

# The commands that move the folder, and the options that only say how: `cd -P -- sub`.
MOVERS = frozenset({"cd", "pushd"})
MOVE_OPTIONS = frozenset({"-L", "-P", "-e", "-@", "--"})
# `pushd -n dir` adds to the stack and stays where it is.
PUSHD_STAYS = "-n"
# What stands for the previous folder, and a stack position (`pushd +1`): both known only as it runs.
PREVIOUS = "-"


class CommandFolder(NamedTuple):
    """Where a command stands: the folder's path, and whether the command line leaves it in no doubt."""

    path: str
    is_known: bool = True

    @classmethod
    def along(cls, commands: list[Command], start: str | CommandFolder) -> list[CommandFolder]:
        """The folder each of the commands runs in, in order, beginning at `start`."""
        folder = start if isinstance(start, cls) else cls(start)
        folders = []
        for command in commands:
            folders.append(folder)
            folder = folder._after(command.words)
        return folders

    def path_of(self, name: str) -> Path | None:
        """The path `name` names from here, or None when it is relative and the folder is not known."""
        path = Path(os.path.expanduser(name))
        if path.is_absolute():
            return path
        return Path(self.path) / path if self.is_known else None

    def _after(self, words: list[str]) -> CommandFolder:
        """The folder after a command that may have moved it."""
        program = os.path.basename(words[0])
        if program == "popd":
            return self._unknown()
        if program not in MOVERS:
            return self
        operands = [word for word in words[1:] if word not in MOVE_OPTIONS]
        if program == "pushd" and PUSHD_STAYS in words[1:]:
            return self
        if not operands:
            # `cd` goes home; `pushd` swaps the two top folders of a stack that is not read here.
            return self._moved_to("~") if program == "cd" else self._unknown()
        target = operands[0]
        if target == PREVIOUS or expands(target) or globs(target) or (program == "pushd" and target[:1] in ("+", "-")):
            return self._unknown()
        return self._moved_to(target)

    def _moved_to(self, target: str) -> CommandFolder:
        """The folder `target` names from here; unknown when there is no such folder yet."""
        path = Path(os.path.expanduser(target))
        if not path.is_absolute() and not self.is_known:
            return self
        path = resolved(os.path.join(self.path, path))
        return CommandFolder(str(path)) if os.path.isdir(path) else self._unknown()

    def _unknown(self) -> CommandFolder:
        return CommandFolder(self.path, is_known=False)
