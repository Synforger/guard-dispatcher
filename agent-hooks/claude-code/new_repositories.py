"""Whether every git of a command line stays in repositories the line makes in new folders, so that a
git config of its own (`export GIT_CONFIG_GLOBAL="$T/gitconfig"`, as a test sets one to keep the
machine's hooks out of its throwaway repository) takes the hooks off nothing that was there and
nothing that leaves the machine. area-guard.py (send_places) hands over, in the order it reads them,
each variable the line sets, each git call and each other command. For a line that pushes, what those
commands bring into the config from a file is read too (brought_settings.py).

It judges names and words alone. Anything it does not know (a subcommand, an option that may take the
word after it, a config key) counts as reaching outside.
"""
from __future__ import annotations

import bisect
import functools
import os
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
from brought_settings import Configs, Redirected  # noqa: E402
from later import later_pattern  # noqa: E402
from shell_commands import ASSIGNMENT, LEADS, _tokens  # noqa: E402

#: The variables that name a file of git's settings in place of the machine's.
CONFIG_FILE_VARIABLES = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM")
#: The variables that give git a config of the command's own; the last is a switch, and its value names no file.
CONFIG_VARIABLES = (*CONFIG_FILE_VARIABLES, "GIT_CONFIG_NOSYSTEM")
#: Variables naming a file or a folder git works from: each must lie in a new folder.
PLACE_VARIABLES = frozenset({"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                             "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"})
#: Config keys that change neither where git works nor where it sends, nor bring in code to run
#: (`-c user.name=t`). Of `init`, the first branch's name alone: `init.templateDir` brings in hooks.
HARMLESS_KEYS = later_pattern(r"(?:user|commit|tag|advice|gc|protocol)\.|init\.defaultbranch\b", re.I)
CONFIG_READS = frozenset({"--get", "--get-all", "--get-regexp", "--list", "-l"})
CONFIG_OPTIONS = frozenset({"--global", "--local", "--add", "--bool", "--int", "--replace-all"})
#: What a config file written by the command may hold that moves where git sends, or reads more config.
REWRITES = re.compile(r"insteadof|pushurl|\[\s*(?:url|include|includeif|remote)\b", re.I)
#: Subcommands that work in their own repository, whatever words follow.
LOCAL = frozenset({
    "add", "branch", "cat-file", "checkout", "commit", "commit-tree", "diff", "for-each-ref", "hash-object", "log",
    "ls-files", "ls-tree", "merge", "merge-base", "mktree", "mv", "read-tree", "reset", "rev-list", "rev-parse", "rm",
    "show", "show-ref", "status", "switch", "symbolic-ref", "tag", "update-index", "update-ref", "write-tree"})
#: Subcommands whose first word that is no option says which repository they talk to.
ADDRESSED = frozenset({"fetch", "ls-remote", "pull", "push"})
ADDRESSED_OPTIONS = frozenset({
    "--all", "--atomic", "--delete", "--dry-run", "--exit-code", "--ff-only", "--follow-tags", "--force",
    "--force-with-lease", "--heads", "--mirror", "--no-rebase", "--no-tags", "--porcelain", "--prune", "--quiet",
    "--rebase", "--refs", "--set-upstream", "--tags", "--verbose"})
#: Their short options, none of which takes a value, alone or together (`-qf`).
ADDRESSED_SHORT = re.compile(r"-[dfnpqtuv]+")
CLONE_OPTIONS = frozenset({"-q", "--quiet", "--bare", "--mirror", "-n", "--no-checkout", "--no-hardlinks",
                           "--single-branch", "--no-single-branch", "--no-tags"})
CLONE_VALUED = frozenset({"-b", "--branch", "-o", "--origin", "--depth"})
INIT_OPTIONS = frozenset({"-q", "--quiet", "--bare"})
INIT_VALUED = frozenset({"-b", "--initial-branch"})
WORKTREE_OPTIONS = frozenset({"-q", "--quiet", "-f", "--force", "--detach"})
WORKTREE_VALUED = frozenset({"-b", "-B"})
WORKTREE_VERBS = frozenset({"list", "lock", "prune", "remove", "unlock"})
REMOTE_OPTIONS = frozenset({"-v", "--verbose", "-f", "--tags", "--no-tags", "--push", "--add", "--delete"})
REMOTE_VERBS = frozenset({"get-url", "prune", "remove", "rename", "rm", "set-head", "show", "update"})
#: Subcommands that leave nothing in history and send nothing, whatever words follow.
NOTHING_LASTS = frozenset({
    "add", "blame", "cat-file", "check-attr", "check-ignore", "check-ref-format", "count-objects", "describe", "diff",
    "diff-files", "diff-index", "diff-tree", "for-each-ref", "grep", "log", "ls-files", "ls-remote", "ls-tree",
    "merge-base", "name-rev", "rev-list", "rev-parse", "shortlog", "show", "show-ref", "stash", "status", "var",
    "version", "worktree"})
#: Subcommands that make a commit or send, `commit` and `push` aside (send_places counts those as sends).
MAKES_COMMITS = frozenset({"am", "cherry-pick", "commit-tree", "filter-branch", "merge", "notes", "pull", "rebase",
                           "revert", "send-pack", "subtree"})
#: The words that give up a `merge`, a `rebase` and the like, and make no commit.
GIVES_UP = (["--abort"], ["--quit"])
#: Subcommands that put what they make into the repository of the folder they run in, and send nothing.
KEPT_IN_FOLDER = (LOCAL - {"worktree"}) | {"am", "cherry-pick", "config", "rebase", "revert"}
#: The options of `git config` that write a file other than the repository's own.
CONFIG_ELSEWHERE = frozenset({"--global", "--system", "--file", "-f"})
#: Programs that may bring a repository that was there, or a way to one, into a folder; `cp` only where it copies
#: folders (COPIES_FOLDERS).
BRINGS_IN = frozenset({"cp", "ditto", "mv", "rsync"})
COPIES_FOLDERS = re.compile(r"-[A-Za-z]*[aRr][A-Za-z]*|--recursive|--archive")
#: A name that an expansion spells: no text of the line says which it is.
UNKNOWN_NAME = re.compile(r"[$`]")
#: A remote's name, as against a path or a URL.
REMOTE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
#: An address git reads as no path of this machine: one with a `:` before its first `/` (`host:path`,
#: `user@host:path`, a URL with its scheme, `ext::…`).
ELSEWHERE = re.compile(r"[^/]*:")
# What may set a name again in shell code (check_code): a command that takes names, `unset`, which takes one away, where
# their command ends, a name that stands alone, a name written with `+=` or an index, a name assigned, and where an
# arithmetic opens and ends. A name that is no plain word (`a[0]`) is searched for by itself (_searched_set_again).
TAKES_NAMES = re.compile(r"\b(?:for|select|read|mapfile|readarray|getopts|printf[ \t]+-v)\b")
UNSETS = re.compile(r"\bunset\b")
COMMAND_END = re.compile(r"[;&|\n<>]")
PLAIN_NAME = re.compile(r"\w+")
NAME_ALONE = re.compile(r"(?<![$\w{/.-])(\w+)(?![\w/.-])")
ADDED_TO = re.compile(r"(?<![\w$])(\w+)(?=\+=|\[[^\]\n]*\]=)")
ASSIGNED = re.compile(r"(?<![\w$])(\w+)(?=[ \t]*(?:[-+*/%&^|]|<<|>>)?=(?!=))")
ARITHMETIC_OPENS = re.compile(r"\(\(|\blet\b")
ARITHMETIC_ENDS = re.compile(r"[\n;]|\)(?=\))")
# What says a word `echo` or `printf` is given is a sentence nothing runs or reads back (_without_messages).
PRINTERS = frozenset({"echo", "printf"})
PRINTER_DEFINED = re.compile(r"\b(?:echo|printf)[ \t]*\([ \t]*\)|\bfunction[ \t]+(?:echo|printf)\b")
QUOTED_WORD = re.compile(r'"(?:\\.|[^"\\])*"' + r"|'[^']*'")
#: A substitution, an arithmetic, or an expansion that holds more than a name: it runs, or may set a name.
RUNS_IN_QUOTES = re.compile(r"`|\$\(|\$\[|\$\{(?!#?\w+\})")
TAKES_TEXT_IN = frozenset({"eval", "source", "."})
#: What opens each compound command, by what ends it: redirected or piped at its end, what is printed inside it goes
#: where that says.
OPENS = {"}": "{", "done": "do", "fi": "if", "esac": "case", ")": "("}
ENDS_COMPOUND = frozenset(OPENS) - {")"}


class _Reach(str):
    """A reason of `outside` that says what kind of git call it is about."""

    def __repr__(self) -> str:
        """Told apart from the same words of another kind, where each reason is kept once."""
        return f"{type(self).__name__}({str.__repr__(self)})"


class PlacePasses(_Reach):
    """A reason that another place for the guards' settings (skip_variables.PLACES) is not held for: what it is about
    leaves nothing in history that was there and sends nothing."""


class LinksOut(PlacePasses):
    """A reason from a `git worktree add` of a repository that was there: its work tree takes commits into it."""


class CommitReach(_Reach):
    """A reason from a git call that makes a commit or sends and is no `commit` or `push` (MAKES_COMMITS)."""


def with_kind(reason: str, sub: str, words: Sequence[str]) -> str:
    """`reason`, marked with what the git call `sub words` leaves behind it."""
    # `init` makes a repository and no commit; with a git dir of its own it may point a folder at one that was there
    if sub in NOTHING_LASTS or _only_reads(sub, words) or sub in MAKES_COMMITS and list(words) in GIVES_UP \
            or sub == "init" and not any(word.startswith("--separate") for word in words):
        return PlacePasses(reason)
    return CommitReach(reason) if sub in MAKES_COMMITS else reason


def _only_reads(sub: str, words: Sequence[str]) -> bool:
    """Whether a call of a subcommand that can write is one of its forms that only read."""
    operands = [word for word in words if not word.startswith("-")]
    if sub == "hash-object":
        return "-w" not in words
    if sub == "config":
        if set(words) & CONFIG_READS or list(words[:1]) in (["get"], ["list"]):
            return True
        options = set(words) - set(operands)
        return len(operands) == 1 and options <= CONFIG_OPTIONS - {"--add", "--replace-all"}
    if sub == "remote":
        return not operands or operands[0] in ("get-url", "show")
    if sub == "branch":
        return not operands and set(words) <= {"-a", "-r", "-v", "-vv", "--all", "--list", "--show-current"}
    if sub == "symbolic-ref":
        return len(operands) == 1 and set(words) - set(operands) <= {"-q", "--quiet", "--short"}
    return sub == "tag" and (not words or words[0] in ("-l", "--list"))


class Handed(NamedTuple):
    """What a line had made by the time it ran some code, handed on to the reading of that code."""

    repositories: tuple[str, ...] = ()
    configs: tuple[tuple[str, str], ...] = ()     # (the variable of CONFIG_FILE_VARIABLES, the file)


class NewRepositories:
    """The repositories a command line makes in its new folders, and what of its git reaches past them."""

    def __init__(self, new_folders: set[str], resolve: Callable[[str, str], Path],
                 before: Handed = Handed()) -> None:
        """`new_folders` is the caller's set of folders `mktemp -d` makes, filled as the line is read;
        `resolve(path, base)` gives a path as it leads. `before` is what the line that runs this code had made
        (`handed`). A subcommand that stays in its own repository (LOCAL), run at the top of one of those, stays
        there too, and no other is let by for them: a folder inside one may by now be a link or a repository that
        leads out. What this code writes into their config files, and into that line's own, is looked
        at, since the line may push after (`watches_config`)."""
        self._new_folders = new_folders
        self._resolve = resolve
        self._made: set[Path] = set()       # the repositories the line has made so far
        self._made_before = {Path(folder) for folder in before.repositories}
        self._handed_down = before != Handed()
        self._bare: set[Path] = set()       # those made with no work tree, whose config lies at their top
        self._named: set[str] = set()       # variables holding a place in a new folder
        self._remotes: set[str] = set()     # the names the line has given a remote
        self._referred: list[str] = []      # the names a `declare -n` makes a name refer to
        self._outside: list[str] = []
        self._has_own_config = False
        # the config files of the line's own, in its new folders, and the variable that names each
        self._config_names = dict(before.configs)
        self._configs = {Path(file) for _, file in before.configs}
        self._commands: list[tuple[str, tuple[str, ...], str]] = []     # (program, its words, its folder)
        self._pushes = False
        self._links = False         # a link, or a work tree of a repository that was there, may lie in a new folder
        self._stayed = False        # a call passed for standing in a new folder alone (_stays_in_new_folders)

    @property
    def has_own_config(self) -> bool:
        """The line gives git a config of its own (CONFIG_VARIABLES)."""
        return self._has_own_config

    @property
    def watches_config(self) -> bool:
        """What the code writes may move where a push of the line goes: the line has a config of its own, or runs
        this code after it made a repository or a config of its own."""
        return self._has_own_config or self._handed_down

    @property
    def handed(self) -> Handed:
        """What is made by now, by this line and those that run it, for the code it runs; nothing where no
        config of a line's own is in question."""
        if not self.watches_config:
            return Handed()
        return Handed(tuple(sorted(str(folder) for folder in self._made | self._made_before)),
                      tuple(sorted(self._config_names.items())))

    @property
    def outside(self) -> tuple[str, ...]:
        """What reaches past the repositories the line makes; empty when nothing does."""
        return tuple(self._outside)

    def add_outside(self, reason: str) -> None:
        self._links = self._links or isinstance(reason, LinksOut)
        self._outside.append(reason)

    def add_variable(self, name: str, value: str, folder: str) -> None:
        """A variable the line sets, its value written out as far as it can be, set while in `folder`."""
        self._has_own_config = self._has_own_config or name in CONFIG_VARIABLES
        if self._is_new(value, folder):
            self._named.add(name)
            if name in CONFIG_FILE_VARIABLES:
                file = self._resolve(value, folder)
                self._configs.add(file)
                self._config_names[name] = str(file)
        elif name in PLACE_VARIABLES and value != os.devnull:
            self._outside.append(f"{name}={value}")

    def add_reference(self, target: str) -> None:
        """A name the line makes another name refer to (`declare -n r=T`): setting `r` then sets `T`."""
        self._referred.append(target)

    def add_command(self, program: str, words: Sequence[str], folder: str) -> None:
        """A command that is no git call, its words written out as far as they can be, run in `folder`."""
        self._links = self._links or self._may_lead_out(program, words, folder)
        self._commands.append((program, tuple(words), folder))

    def check_brought(self, redirected: Sequence[Redirected]) -> list[str]:
        """For a line that pushes under a config of its own, what its commands put into that config, or into the
        config of a repository the line makes, that may move where git sends: each reason, counted as outside too.
        `redirected` are the outputs the line sends to files."""
        if not (self._pushes and self._has_own_config or self._handed_down):
            return []
        local = {made / ("config" if made in self._bare else ".git/config") for made in self._made}
        # which of the caller's are bare is not handed on: both places are looked at
        local |= {made / name for made in self._made_before for name in ("config", ".git/config")}
        configs = Configs(self._configs | local, self._resolve, REWRITES)
        # a script run again holds its commands again, and one gives one answer here: each is asked once
        found = [configs.brought_by_command(program, words, stood)
                 for program, words, stood in dict.fromkeys(self._commands)]
        found += [configs.brought_by_redirect(output) for output in redirected]
        reasons = list(dict.fromkeys(reason for reason in found if reason))
        self._outside.extend(reasons)
        return reasons

    def add_call(self, places: Sequence[Path], settings: Sequence[str], sub: str, words: Sequence[str]) -> None:
        """One git call: the folders it works in (where it runs first), the values of its `-c`, its
        subcommand and the words after it. What it reaches is marked with what the call leaves behind (with_kind)."""
        start = len(self._outside)
        self._judge_call(places, settings, sub, words)
        self._outside[start:] = [with_kind(reason, sub, words) if type(reason) is str else reason
                                 for reason in self._outside[start:]]

    def _judge_call(self, places: Sequence[Path], settings: Sequence[str], sub: str, words: Sequence[str]) -> None:
        here = str(places[0])
        self._pushes = self._pushes or sub == "push"
        for setting in settings:
            if not HARMLESS_KEYS.match(setting):
                self._outside.append(f"git -c {setting.split('=', 1)[0]}")
        if sub in ("init", "clone"):
            self._add_made(sub, here, places[1:], list(words))
            return
        for place in places:
            if not (self._is_made(place) or sub in LOCAL and self._was_made_before(place)):
                reason = f"git {sub} in {place}, no repository the command makes"
                if sub == "worktree" and "add" in words and not all(self._is_new(str(at), str(at)) for at in places):
                    self.add_outside(LinksOut(reason))
                else:
                    stays = self._stays_in_new_folders(places, sub, words)
                    self._stayed = self._stayed or stays
                    self._outside.append(PlacePasses(reason) if stays else reason)
                return
        if sub in LOCAL:
            return
        if sub in ADDRESSED:
            self._add_addressed(sub, here, list(words))
        elif sub == "remote":
            self._add_remote(here, list(words))
        elif sub == "worktree":
            self._add_worktree(here, list(words))
        elif sub != "config" or not self._only_harmless_config(words):
            self._outside.append(f"git {sub} {' '.join(words)}".rstrip())

    def _may_lead_out(self, program: str, words: Sequence[str], folder: str) -> bool:
        """Whether a command may lead a new folder to a repository that was there: `ln`, or a copy or a move of a
        folder from outside the new folders."""
        if program == "ln":
            return True
        if program not in BRINGS_IN or program == "cp" and not any(map(COPIES_FOLDERS.fullmatch, words)):
            return False
        sources = [word for word in words if not word.startswith("-")][:-1]
        return not all(self._is_new(source, folder) for source in sources)

    def _stays_in_new_folders(self, places: Sequence[Path], sub: str, words: Sequence[str]) -> bool:
        """Whether a call in a repository the line is not seen to make (one a loop runs `git init` in) keeps what it
        makes in the new folders all the same: every folder it works in lies in one, and nothing of the line may have
        led such a folder to a repository that was there."""
        if sub not in KEPT_IN_FOLDER or self._links or sub == "config" and CONFIG_ELSEWHERE & set(words):
            return False
        return all(self._is_new(str(place), str(place)) for place in places)

    def check_code(self, code: str, shell_code: str, text_taken_in: str = "") -> None:
        """What the text of the line, its comments left out, says past its calls. `shell_code` is the part
        of `code` a shell may run: the body of a heredoc fed to python or another language says of
        loops (`for each in …`) nothing of the shell's names, but a file's text a heredoc writes is
        read as shell, since the command may read the file in (`. file`). `text_taken_in` is what such
        bodies say, when the command takes text into the shell with `eval`, `source` or `.`. A name holding a
        new folder, or one of PLACE_VARIABLES, that a loop, a builtin or an arithmetic of `shell_code` also sets
        (`for T in …`, `read T`, `T+=…`, `(( T = … ))`, `let T=…`), or that `text_taken_in` assigns, may stand
        elsewhere when git runs; `unset` takes a variable of git's away, which leads nowhere. And a config the
        line writes itself, in any heredoc, may move where git sends (REWRITES)."""
        said = _without_messages(shell_code)
        set_again, unset = _names_set_again(said, text_taken_in)
        for name in sorted(self._named | PLACE_VARIABLES):
            reason = f"{name} is also set by a loop or a builtin"
            if not PLAIN_NAME.fullmatch(name):
                if _searched_set_again(name, said, text_taken_in):
                    self._outside.append(reason)
            elif name in set_again:
                self._outside.append(reason)
            elif name not in PLACE_VARIABLES and name in unset:
                # a name taken away and not spelled again leads no git anywhere
                self._outside.append(reason if _spelled_after_unset(name, shell_code) else PlacePasses(reason))
        for target in self._referred:
            if target in self._named | PLACE_VARIABLES or UNKNOWN_NAME.search(target):
                self._outside.append(f"{target} is reached by a reference (`declare -n`), which sets it by another name")
        if self._stayed and "gitdir:" in code:
            self._outside.append("the command writes `gitdir:`, which may lead a new folder to a repository "
                                 "that was there")
        if found := REWRITES.search(code):
            self._outside.append(f"the command writes `{found.group(0)}`, which may move where git sends")

    def _is_new(self, path: str, base: str) -> bool:
        """The path lies in a new folder, as it is written: one with a part only known as it runs does not."""
        if not path or "$" in path or "`" in path:
            return False
        return self._lies_in(self._resolve(path, base), self._new_folders)

    def _is_new_address(self, address: str, base: str) -> bool:
        """An address a git call talks to is a path, or a `file://` URL, that lies in a new folder."""
        path = address.removeprefix("file://")
        return not ELSEWHERE.match(path) and self._is_new(path, base)

    def _is_made(self, place: Path) -> bool:
        return self._lies_in(self._resolve(str(place), str(place)), self._made)

    def _was_made_before(self, place: Path) -> bool:
        return self._resolve(str(place), str(place)) in self._made_before

    def _lies_in(self, path: Path, folders: set) -> bool:
        return not {path, *path.parents}.isdisjoint(map(Path, folders)) if folders else False

    def _make(self, target: str, base: str, call: str) -> None:
        if self._is_new(target, base):
            self._made.add(self._resolve(target, base))
        else:
            self._outside.append(f"{call} makes {target}, outside the new folders")

    def _add_made(self, sub: str, here: str, git_dirs: Sequence[Path], words: list[str]) -> None:
        options, valued = (CLONE_OPTIONS, CLONE_VALUED) if sub == "clone" else (INIT_OPTIONS, INIT_VALUED)
        operands = self._operands(f"git {sub}", words, options, valued)
        if operands is None:
            return
        for place in git_dirs:
            if not self._is_new(str(place), here):
                self._outside.append(f"git {sub} in {place}, outside the new folders")
        bare = "--bare" in words or "--mirror" in words
        if sub == "init":
            target = operands[0] if operands else here
            self._make(target, here, "git init")
            if bare:
                self._bare.add(self._resolve(target, here))
            return
        if not operands:
            self._outside.append("git clone with no source")
            return
        if not self._is_new_address(operands[0], here):
            self._outside.append(f"git clone from {operands[0]}")
        self._remotes.add(next((words[at + 1] for at, word in enumerate(words[:-1]) if word in ("-o", "--origin")),
                               "origin"))
        name = os.path.basename(operands[0].rstrip("/"))
        target = operands[1] if len(operands) > 1 else name.removesuffix(".git")
        self._make(target, here, "git clone")
        if bare:
            self._bare.add(self._resolve(target, here))

    def _add_addressed(self, sub: str, here: str, words: list[str]) -> None:
        operands = self._operands(f"git {sub}", words, ADDRESSED_OPTIONS, frozenset(), short=ADDRESSED_SHORT,
                                  attached=("--force-with-lease=",))
        if operands is None:
            return
        # With no word for it, git talks to a remote the repository holds: `origin`, unless set otherwise.
        target = operands[0] if operands else "origin"
        if REMOTE_NAME.fullmatch(target):
            # A repository may hold remotes the line did not give it (a copy that `git init` ran in again).
            if target not in self._remotes:
                self._outside.append(f"git {sub} to {target}, a remote the command does not set")
        elif not self._is_new_address(target, here):
            self._outside.append(f"git {sub} to {target}")

    def _add_remote(self, here: str, words: list[str]) -> None:
        operands = self._operands("git remote", words, REMOTE_OPTIONS, frozenset())
        if not operands or operands[0] in REMOTE_VERBS:
            return
        if operands[0] not in ("add", "set-url"):
            self._outside.append(f"git remote {operands[0]}")
            return
        self._remotes.update(operands[1:2])
        for url in operands[2:]:
            if not self._is_new_address(url, here):
                self._outside.append(f"git remote {operands[0]} {url}")

    def _add_worktree(self, here: str, words: list[str]) -> None:
        if words[:1] and words[0] in WORKTREE_VERBS:
            return
        operands = self._operands("git worktree", words, WORKTREE_OPTIONS, WORKTREE_VALUED)
        if operands is None:
            return
        if operands[:1] != ["add"] or len(operands) < 2:
            self._outside.append(f"git worktree {' '.join(words)}")
            return
        self._make(operands[1], here, "git worktree add")

    def _only_harmless_config(self, words: Sequence[str]) -> bool:
        operands = [word for word in words if word not in CONFIG_OPTIONS]
        if set(operands) & CONFIG_READS or operands[:1] in (["get"], ["list"]):
            return True
        return bool(operands) and HARMLESS_KEYS.match(operands[0]) is not None

    def _operands(self, call: str, words: list[str], options: frozenset[str], valued: frozenset[str], *,
                  short: re.Pattern | None = None, attached: tuple[str, ...] = ()) -> list[str] | None:
        """The words that are no option, or None (the call counted as outside) when an option is not one
        of these: it might take the word after it, which would then be read as something else."""
        operands: list[str] = []
        at = 0
        while at < len(words):
            word = words[at]
            if word == "--":
                return operands + words[at + 1:]
            if not word.startswith("-"):
                operands.append(word)
            elif word in valued:
                at += 1
            elif not (word in options or (short and short.fullmatch(word)) or word.startswith(attached or ("\0",))
                      or any(word.startswith(f"{name}=") for name in valued if name.startswith("--"))):
                self._outside.append(f"{call} {word}")
                return None
            at += 1
        return operands


def _spelled_after_unset(name: str, shell_code: str) -> bool:
    """Whether `$name` stands anywhere behind the first `unset` of it."""
    taken = re.search(rf"\bunset\b[^;&|\n<>]*?(?<![$\w]){name}(?!\w)", shell_code)
    return taken is None or re.search(rf"\$\{{?{name}(?!\w)", shell_code[taken.end():]) is not None


@functools.lru_cache(maxsize=256)
def _without_messages(shell_code: str) -> str:
    """`shell_code` with each sentence `echo` or `printf` prints left empty, so that a `for` or a `read` among its
    words sets no name. A sentence is a word quoted as a whole that runs nothing (RUNS_IN_QUOTES). A printing that
    is itself redirected or piped, or stands in a compound command that is, keeps its words, as `printf -v` does.
    The text is given back as it is where what is printed may be read back into this shell (TAKES_TEXT_IN).

    Each kind of compound pairs on its own, an ending with the nearest opening: a call's words written into a string
    of the body behind it may quote an ending away. An ending with no opening reaches back to the start."""
    if not ("echo" in shell_code or "printf" in shell_code) or not TAKES_NAMES.search(shell_code) \
            or PRINTER_DEFINED.search(shell_code):
        return shell_code
    places: list[tuple[int, int]] = []
    try:
        tokens = _tokens(shell_code, places=places)
    except ValueError:
        return shell_code
    sentences: list[tuple[int, int]] = []
    # where each compound still open starts, by what opens it; and where the `( )` closed last started
    opened: dict[str, list[int]] = {opener: [] for opener in OPENS.values()}
    group = 0
    command: list[tuple[str, str, int]] = []      # (the kind, the text, where it starts) of each token of one command
    before = ""                                    # what ended the command before it
    for token, (start, end) in zip([*tokens, ("break",)], [*places, (len(shell_code), len(shell_code))]):
        if token[0] not in ("control", "break"):
            # a word that a `\` carries on to the next line holds both (`}\` is still a `}`)
            command.append((token[0], shell_code[start:end].removesuffix("\\\n"), start))
            continue
        ended_by = shell_code[start:end]
        words, elsewhere = _printed_to(command)
        elsewhere = elsewhere or ended_by in ("|", "|&")
        at = next((i for i, (word, _) in enumerate(words)
                   if word not in LEADS and word not in ENDS_COMPOUND and not ASSIGNMENT.fullmatch(word)), len(words))
        program = words[at][0] if at < len(words) else ""
        if program in TAKES_TEXT_IN:
            return shell_code
        # a closer heads its command (`} > f`, `done | x`); after a `)` it has no word (`) > f`, as against `f() {`)
        closer = words[0][0] if words and words[0][0] in ENDS_COMPOUND else ")" if not words and before == ")" else ""
        if closer:
            starts = opened[OPENS[closer]]
            since = group if closer == ")" else starts.pop() if starts else 0
            while elsewhere and sentences and sentences[-1][0] >= since:
                sentences.pop()     # printed inside what is redirected or piped: it keeps its words
        for word, place in words[:at + 1]:
            if word in opened:
                opened[word].append(place)
        given = words[at + 1:]
        if program in PRINTERS and not elsewhere and not any(word.startswith("-v") for word, _ in given):
            sentences += [(place, place + len(word)) for word, place in given
                          if QUOTED_WORD.fullmatch(word) and not RUNS_IN_QUOTES.search(word)]
        if ended_by == "(":
            opened[ended_by].append(start)
        elif ended_by == ")":
            group = opened["("].pop() if opened["("] else 0
        command, before = [], ended_by
    for start, end in reversed(sentences):
        shell_code = f"{shell_code[:start]}''{shell_code[end:]}"
    return shell_code


def _printed_to(command: list[tuple[str, str, int]]) -> tuple[list[tuple[str, int]], bool]:
    """(the words of one command with where each starts, whether its output goes anywhere but the standard
    streams)."""
    words: list[tuple[str, int]] = []
    redirect, elsewhere = "", False
    for kind, text, start in command:
        if kind == "redirect" and ">" in text:
            redirect = text
        elif kind == "word" and redirect:
            elsewhere = elsewhere or not (redirect == ">&" and text in ("1", "2"))
            redirect = ""
        elif kind == "word":
            words.append((text, start))
    return words, elsewhere


@functools.lru_cache(maxsize=256)
def _names_set_again(shell_code: str, text_taken_in: str) -> tuple[frozenset[str], frozenset[str]]:
    """The plain names `shell_code` or `text_taken_in` sets again, and those `shell_code` unsets. Each text is read in
    one pass, however many names are asked about: a long line holds many of both."""
    set_again = set(ADDED_TO.findall(shell_code)) | set(ASSIGNED.findall(text_taken_in))
    unset: set[str] = set()
    for part in COMMAND_END.split(shell_code):
        for setter, names in ((TAKES_NAMES, set_again), (UNSETS, unset)):
            if found := setter.search(part):
                names.update(NAME_ALONE.findall(part, found.end()))
    opened = [found.end() for found in ARITHMETIC_OPENS.finditer(shell_code)]
    if opened:      # an assignment counts where an arithmetic opened before it and has not ended
        closed = [found.start() for found in ARITHMETIC_ENDS.finditer(shell_code)]
        for found in ASSIGNED.finditer(shell_code):
            before = bisect.bisect_right(opened, found.start())
            if before:
                end = bisect.bisect_left(closed, opened[before - 1])
                if end == len(closed) or closed[end] >= found.start():
                    set_again.add(found[1])
    return frozenset(set_again), frozenset(unset)


def _searched_set_again(name: str, shell_code: str, text_taken_in: str) -> bool:
    """_names_set_again for one name that is no plain word, searched for as it is spelled."""
    setters = "for|select|read|mapfile|readarray|getopts|printf[ \t]+-v|unset"
    word = re.escape(name)
    assigned = rf"(?<![\w$]){word}[ \t]*(?:[-+*/%&^|]|<<|>>)?=(?!=)"
    return bool(re.search(rf"\b(?:{setters})\b[^;&|\n<>]*?(?<![$\w{{/.-]){word}(?![\w/.-])"
                          rf"|(?<![\w$]){word}(?:\+=|\[[^\]\n]*\]=)"
                          rf"|(?:\(\(|\blet\b)(?:(?!\)\))[^\n;])*?{assigned}", shell_code)
                or re.search(assigned, text_taken_in))
