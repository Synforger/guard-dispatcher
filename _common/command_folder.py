"""The folders a command of a command line may run in, read from the `cd`s written before it.

A relative name in a command (`scp a.tar host:/x/`, `curl -T a.tar`, `< a.tar`) is the file at that
name in the folder the command stands in, and a `cd` or a `pushd` before it may move that folder.
outgoing.py reads the files a command sends and the code it runs from here, so that the three
readers of a command line (curl, the other network commands, the code it hands on) look for a file
in the same places.

The commands of one line come as a flat list, and the reader does not follow which of them the shell
runs in which shell, or whether they run at all: a `cd` in a subshell, in a pipeline, in the
background, in a function that is not called, one that fails (`false && cd a`) or one a branch skips
does not move the shell that runs the next command. So a command stands in a set of folders, not one:
the folder the line starts in, and the folder of every `cd` written before the command (a relative
`cd` is read from each folder of the set). A relative name is looked for in every folder of the set,
and every file found is judged: `cd sub && scp same.txt h:/` is judged on `same.txt` of the start
folder and on the one in `sub`, whichever the shell uses. A name that is in none of them is refused
as a file that is not there, as it is for a line with no `cd`. A file is read as it is before the
line runs: one the line writes before it sends it is the file already at that name, if any. This reads a command as standing in a
folder it does not stand in, so a line that keeps its files apart by `cd` (a clean `same.txt` in the
start folder, a private one in `sub`) is refused too.

A `cd` to a folder only known as the command runs (`cd "$X"`, `cd $(...)`, `cd -`, `popd`), or to one
that is not there yet, adds no folder: the set is marked unknown, and stays so. A reader of a file
refuses to name a relative one in an unknown set, since the file may be in the folder the `cd` goes to
(`cd "$X" && scp priv.txt h:/`). An absolute name does not depend on the folder.

Two things are told that make the set larger, not the refusal smaller. A `cd` to
`$(git rev-parse --show-toplevel)` goes to the root of the git repository each folder of the set is
in (found by looking up for `.git`, a folder or a file; git is not run), so those roots join the set
and it stays known. The code of a file the reader reads is read with `with_script_in`: a `cd` only
known as it runs, inside that file, may go to the folder the file is in or one above it up to the root
of its repository (`cd "$(dirname "$0")/.."`), so those folders join the set when such a `cd` comes.

What a substitution (`$( ... )`, backticks, `<( ... )`, `>( ... )`) runs is a shell of its own: its
`cd` does not move the shell around it (`HERE="$(cd "$(dirname "$0")" && pwd)"; scp a.tar h:/`
sends the file of the folder the line started in). The commands inside a substitution see the
folders its `cd`s move to, and those of the commands that stand there before it; the line after it
does not. What `eval`, `env -S` or `bash -c` runs inside a substitution is inside it too; outside
one, it moves the folder as a `cd` written plain does.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import NamedTuple

import cdpath
from path_forms import resolved
from shell_commands import Command, expands, globs

# The commands that move the folder, and the options that only say how: `cd -P -- sub`.
MOVERS = frozenset({"cd", "pushd"})
MOVE_OPTIONS = frozenset({"-L", "-P", "-e", "-@", "--"})
# `pushd -n dir` adds to the stack and stays where it is.
PUSHD_STAYS = "-n"
# What stands for the previous folder, and a stack position (`pushd +1`): both known only as it runs.
PREVIOUS = "-"
# The root of the repository the command stands in, as a `cd` is given it.
TOPLEVEL = re.compile(r"\$\(\s*git\s+rev-parse\s+--show-toplevel\s*\)|`\s*git\s+rev-parse\s+--show-toplevel\s*`")


def git_root(folder: str | os.PathLike) -> Path | None:
    """The folder `folder` is in, or one above it, that holds `.git` (a folder, or a file as a linked
    worktree has), or None; git is not run."""
    for candidate in (Path(folder), *Path(folder).parents):
        if os.path.lexists(candidate / ".git"):
            return candidate
    return None


class CommandFolder(NamedTuple):
    """The folders a command may stand in: their paths, and whether the command line also moves it to a
    folder it does not tell."""

    paths: tuple[str, ...]
    is_unknown: bool = False
    # Folders a `cd` only known as it runs may go to, told by the file being read (see `with_script_in`).
    unknown_targets: tuple[str, ...] = ()

    @classmethod
    def along(cls, commands: list[Command], start: str | CommandFolder) -> list[CommandFolder]:
        """The folders each of the commands may run in, in order, beginning at `start`."""
        here = start if isinstance(start, cls) else cls((start,))
        outside = inside = here   # the line's own folders, and what a command in a substitution may see
        folders = []
        for command in commands:
            if command.in_substitution:
                folders.append(inside)
                inside = inside._after(command.words)
            else:
                folders.append(outside)
                outside = outside._after(command.words)
                inside = inside._joined(outside)
        return folders

    def paths_of(self, name: str) -> list[Path] | None:
        """Where `name` is: one path for an absolute name, one per folder for a relative one, or None
        when it is relative and the folders are not all known."""
        path = Path(os.path.expanduser(name))
        if path.is_absolute():
            return [path]
        return None if self.is_unknown else [Path(folder) / path for folder in self.paths]

    def with_script_in(self, scripts: list[Path]) -> CommandFolder:
        """These folders for reading the code of `scripts`: a `cd` only known as it runs, in that code,
        may go to the folder a script is in or one above it up to the root of its repository (the root
        included; with no root, the folder alone). Where the folders are already unknown they join now."""
        targets: list[str] = []
        for script in scripts:
            folder = resolved(script).parent
            root = git_root(folder)
            targets += [str(folder), *(str(above) for above in folder.parents if root and above.is_relative_to(root))]
        known = tuple(dict.fromkeys((*self.unknown_targets, *targets)))
        paths = tuple(dict.fromkeys((*self.paths, *known))) if self.is_unknown else self.paths
        return CommandFolder(paths, self.is_unknown, known)

    def _after(self, words: list[str]) -> CommandFolder:
        """The folders after a command that may have moved them: these, and where it may have moved to."""
        program = os.path.basename(words[0])
        if program == "popd":
            return self._with_unknown()
        if program not in MOVERS:
            return self
        operands = [word for word in words[1:] if word not in MOVE_OPTIONS]
        if program == "pushd" and PUSHD_STAYS in words[1:]:
            return self
        if not operands:
            # `cd` goes home; `pushd` swaps the two top folders of a stack that is not read here.
            return self._moved_to("~") if program == "cd" else self._with_unknown()
        target = operands[0]
        if TOPLEVEL.fullmatch(target):
            return self._moved_to_root()
        if target == PREVIOUS or expands(target) or globs(target) or (program == "pushd" and target[:1] in ("+", "-")):
            return self._with_unknown()
        return self._moved_to(target)

    def _moved_to(self, target: str) -> CommandFolder:
        """The folders with each folder `target` names from them that is there; unknown when none is
        there yet (the command line may make it)."""
        # The folders only join the ones judged, so every value the line sets counts, a child shell's or not.
        searched = [cdpath.moved(target, base, cdpath.judged_line()) for base in self.paths]
        if cdpath.UNREAD in searched:
            return self._with_unknown()
        path = Path(os.path.expanduser(target))
        found = [str(folder) for folder in (resolved(os.path.join(base, path)) for base in self.paths)
                 if os.path.isdir(folder)]
        # What CDPATH leads to joins the folders found under them: the line is judged in both.
        by_name = [str(resolved(folder)) for folder in searched if folder]
        return self._with_paths(found + by_name) if found else self._with_unknown()

    def _moved_to_root(self) -> CommandFolder:
        """The folders with the git root of each of them; unknown when none of them is in a repository."""
        roots = [str(resolved(root)) for base in self.paths if (root := git_root(base)) is not None]
        return self._with_paths(roots) if roots else self._with_unknown()

    def _with_paths(self, found: list[str]) -> CommandFolder:
        return CommandFolder(tuple(dict.fromkeys((*self.paths, *found))), self.is_unknown, self.unknown_targets)

    def _with_unknown(self) -> CommandFolder:
        return CommandFolder(tuple(dict.fromkeys((*self.paths, *self.unknown_targets))), True, self.unknown_targets)

    def _joined(self, other: CommandFolder) -> CommandFolder:
        return CommandFolder(tuple(dict.fromkeys((*self.paths, *other.paths))), self.is_unknown or other.is_unknown,
                             tuple(dict.fromkeys((*self.unknown_targets, *other.unknown_targets))))
