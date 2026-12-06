"""Which changes a `git commit` takes, read from the `git add` and `git commit` of one command line.

area-guard.py lets a marked session commit as a handoff when every change the commit takes lies in
a handoff folder. Counting every change in the working tree refused a journal-only commit for a file
somebody else left deleted. This reads, from the words of each `git add` and of the `git commit`,
what the commit takes besides what is staged already:

- the pathspecs a `git add` names (`git add journal/x`); `-A` / `-u` with no pathspec is everything;
- with `git commit -a`, every change to a tracked file; the pathspecs named on the commit.

None means the words do not tell (an interactive add or commit, a pathspec file): every change in
the working tree then counts, as before.
"""

from __future__ import annotations

import os
from typing import NamedTuple

import commit_options
from programs import registry

# A long option shortened to fewer letters than this after `--` is not read as any of the above.
SHORTEST_LONG_PREFIX = 3


def _scope(subcommand: str, key: str) -> str | tuple[str, ...]:
    """What the program table says of an option of `git add` or `git commit` that decides what the commit takes
    (`writes` of the subcommand in git.toml): `everything_*` stage every change when no pathspec is named,
    `unknown_*` have changes that cannot be read from the words (chosen at the prompt, or in a file),
    `all_*` make a commit take every change to a tracked file."""
    value = registry.find("writes", subcommand=subcommand)[key]
    return tuple(value) if isinstance(value, list) else value


# Commands that move where the command line stands: an add and the commit may then name different places.
MOVES = frozenset({"cd", "pushd", "popd"})
SUBSHELL = frozenset({"(", ")"})


class CommitScope(NamedTuple):
    """What a commit takes besides the changes staged before the command runs."""

    added: tuple[str, ...]        # pathspecs a `git add` in the same command stages
    tracked: bool                 # `git commit -a`: every change to a tracked file
    named: tuple[str, ...]        # pathspecs named on the commit


def add_pathspecs(arguments: list[str]) -> list[str] | None:
    """The pathspecs the words after `git add` stage, or None when they stage everything or what
    they stage cannot be read."""
    pathspecs: list[str] = []
    everything = False
    options_end = False
    for word in arguments:
        if options_end or word == "-" or not word.startswith("-"):
            pathspecs.append(word)
        elif word == "--":
            options_end = True
        elif word.startswith("--"):
            name = word.partition("=")[0]
            if matches(name, _scope("add", "unknown_long")):
                return None
            everything |= matches(name, _scope("add", "everything_long"))
        else:
            letters = set(word[1:])
            if letters & set(_scope("add", "unknown_letters")):
                return None
            everything |= bool(letters & set(_scope("add", "everything_letters")))
    if everything and not pathspecs:
        return None
    return pathspecs


def commit_scope(arguments: list[str]) -> tuple[bool, list[str]] | None:
    """(whether `-a` takes every tracked change, the pathspecs named on the commit) from the words
    after `git commit`, or None when what it takes cannot be read."""
    tracked = False
    pathspecs: list[str] = []
    takes_next = False
    options_end = False
    for word in arguments:
        if takes_next:
            takes_next = False
        elif options_end or not word.startswith("-") or word == "-":
            pathspecs.append(word)
        elif word == "--":
            options_end = True
        elif word.startswith("--"):
            name, has_value, _ = word.partition("=")
            if matches(name, _scope("commit", "unknown_long")):
                return None
            tracked |= matches(name, _scope("commit", "all_long"))
            takes_next = not has_value and commit_options.is_valued_long(name)
        else:
            for at, letter in enumerate(word[1:]):
                if letter in _scope("commit", "unknown_letters"):
                    return None
                if letter == _scope("commit", "all_letter"):
                    tracked = True
                if letter in commit_options.grammar("valued_letters"):
                    takes_next = at == len(word) - 2
                    break
                if letter in commit_options.grammar("optional_letters") or letter not in commit_options.grammar("flag_letters"):
                    break
    return tracked, pathspecs


def matches(name: str, options: tuple[str, ...]) -> bool:
    """A long option written out, or shortened to a prefix of one of `options`."""
    return len(name) - 2 >= SHORTEST_LONG_PREFIX and any(option.startswith(name) for option in options)


def scope_of(words: list[str], breaks: frozenset[str] | set[str]) -> CommitScope | None:
    """What the one `git commit` of a command line takes besides what is staged, from its words
    (split as the shell splits them, with each control operator in `breaks` a word of its own).
    None when the line does not tell: no commit or several, a git run by another program, an add
    and a commit that may stand in different places (`cd`, a subshell, `git -C`), or an add or a
    commit whose changes cannot be read."""
    commands: list[list[str]] = [[]]
    for word in words:
        if word in SUBSHELL:
            return None
        if word in breaks:
            commands.append([])
        else:
            commands[-1].append(word)
    added: list[str] = []
    commit: tuple[bool, list[str]] | None = None
    seen_commit = False
    for argv in commands:
        if not argv:
            continue
        name = os.path.basename(argv[0])
        if name in MOVES:
            return None
        if name != "git":
            if any("git" in word.split() for word in argv[1:]) or "git" in argv:
                return None
            continue
        arguments, at = argv[1:], 0
        while at < len(arguments) and arguments[at].startswith("-"):
            flag, has_value, _ = arguments[at].partition("=")
            if flag in registry.words_of("git", "reads", "option", position="global"):
                return None
            at += 2 if flag in registry.value_arguments("git") and not has_value else 1
        sub, rest = (arguments[at], arguments[at + 1:]) if at < len(arguments) else ("", [])
        if sub == "add":
            pathspecs = add_pathspecs(rest)
            if pathspecs is None:
                return None
            added += pathspecs
        elif sub == "commit":
            if seen_commit:
                return None
            seen_commit = True
            commit = commit_scope(rest)
            if commit is None:
                return None
    if commit is None:
        return None
    return CommitScope(tuple(added), commit[0], tuple(commit[1]))
