"""Whether every git of a command line stays in repositories the line makes in new folders, so that a
git config of its own (`export GIT_CONFIG_GLOBAL="$T/gitconfig"`, as a test sets one to keep the
machine's hooks out of its throwaway repository) takes the hooks off nothing that was there and
nothing that leaves the machine. area-guard.py (send_places) hands over, in the order it reads them,
each variable the line sets and each git call.

It judges names and words alone. Anything it does not know (a subcommand, an option that may take the
word after it, a config key) counts as reaching outside.
"""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Sequence
from pathlib import Path

#: The variables that give git a config of the command's own in place of the machine's.
CONFIG_VARIABLES = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM")
#: Variables naming a file or a folder git works from: each must lie in a new folder.
PLACE_VARIABLES = frozenset({"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                             "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"})
#: Config keys that change neither where git works nor where it sends, nor bring in code to run
#: (`-c user.name=t`). Of `init`, the first branch's name alone: `init.templateDir` brings in hooks.
HARMLESS_KEYS = re.compile(r"(?:user|commit|tag|advice|gc|protocol)\.|init\.defaultbranch\b", re.I)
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
#: A name that an expansion spells: no text of the line says which it is.
UNKNOWN_NAME = re.compile(r"[$`]")
#: A remote's name, as against a path or a URL.
REMOTE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
#: An address git reads as no path of this machine: one with a `:` before its first `/` (`host:path`,
#: `user@host:path`, a URL with its scheme, `ext::…`).
ELSEWHERE = re.compile(r"[^/]*:")


class NewRepositories:
    """The repositories a command line makes in its new folders, and what of its git reaches past them."""

    def __init__(self, new_folders: set[str], resolve: Callable[[str, str], Path]) -> None:
        """`new_folders` is the caller's set of folders `mktemp -d` makes, filled as the line is read;
        `resolve(path, base)` gives a path as it leads."""
        self._new_folders = new_folders
        self._resolve = resolve
        self._made: set[Path] = set()       # the repositories the line has made so far
        self._named: set[str] = set()       # variables holding a place in a new folder
        self._remotes: set[str] = set()     # the names the line has given a remote
        self._referred: list[str] = []      # the names a `declare -n` makes a name refer to
        self._outside: list[str] = []
        self._has_own_config = False

    @property
    def has_own_config(self) -> bool:
        """The line gives git a config of its own (CONFIG_VARIABLES)."""
        return self._has_own_config

    @property
    def outside(self) -> tuple[str, ...]:
        """What reaches past the repositories the line makes; empty when nothing does."""
        return tuple(self._outside)

    def add_outside(self, reason: str) -> None:
        self._outside.append(reason)

    def add_variable(self, name: str, value: str, folder: str) -> None:
        """A variable the line sets, its value written out as far as it can be, set while in `folder`."""
        self._has_own_config = self._has_own_config or name in CONFIG_VARIABLES
        if self._is_new(value, folder):
            self._named.add(name)
        elif name in PLACE_VARIABLES and value != os.devnull:
            self._outside.append(f"{name}={value}")

    def add_reference(self, target: str) -> None:
        """A name the line makes another name refer to (`declare -n r=T`): setting `r` then sets `T`."""
        self._referred.append(target)

    def add_call(self, places: Sequence[Path], settings: Sequence[str], sub: str, words: Sequence[str]) -> None:
        """One git call: the folders it works in (where it runs first), the values of its `-c`, its
        subcommand and the words after it."""
        here = str(places[0])
        for setting in settings:
            if not HARMLESS_KEYS.match(setting):
                self._outside.append(f"git -c {setting.split('=', 1)[0]}")
        if sub in ("init", "clone"):
            self._add_made(sub, here, places[1:], list(words))
            return
        for place in places:
            if not self._is_made(place):
                self._outside.append(f"git {sub} in {place}, no repository the command makes")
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
        for name in sorted(self._named | PLACE_VARIABLES):
            setters = "for|select|read|mapfile|readarray|getopts|printf[ \t]+-v"
            if name not in PLACE_VARIABLES:
                setters += "|unset"
            word = re.escape(name)
            assigned = rf"(?<![\w$]){word}[ \t]*(?:[-+*/%&^|]|<<|>>)?=(?!=)"
            if re.search(rf"\b(?:{setters})\b[^;&|\n<>]*?(?<![$\w{{/.-]){word}(?![\w/.-])"
                         rf"|(?<![\w$]){word}(?:\+=|\[[^\]\n]*\]=)"
                         rf"|(?:\(\(|\blet\b)(?:(?!\)\))[^\n;])*?{assigned}", shell_code) \
                    or re.search(assigned, text_taken_in):
                self._outside.append(f"{name} is also set by a loop or a builtin")
        for target in self._referred:
            if target in self._named | PLACE_VARIABLES or UNKNOWN_NAME.search(target):
                self._outside.append(f"{target} is reached by a reference (`declare -n`), which sets it by another name")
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

    def _lies_in(self, path: Path, folders: set) -> bool:
        return any(path == Path(folder) or Path(folder) in path.parents for folder in folders)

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
        if sub == "init":
            self._make(operands[0] if operands else here, here, "git init")
            return
        if not operands:
            self._outside.append("git clone with no source")
            return
        if not self._is_new_address(operands[0], here):
            self._outside.append(f"git clone from {operands[0]}")
        self._remotes.add(next((words[at + 1] for at, word in enumerate(words[:-1]) if word in ("-o", "--origin")),
                               "origin"))
        name = os.path.basename(operands[0].rstrip("/"))
        self._make(operands[1] if len(operands) > 1 else name.removesuffix(".git"), here, "git clone")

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
