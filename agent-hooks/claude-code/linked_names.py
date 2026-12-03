"""The names a command line gives to places by linking them in the same line, for the entry guard
(`area-guard.py`, command_through_links).

A link that does not exist yet cannot be followed when the line is read: `ln -s <settings folder> zz &&
echo x >> zz/areas.txt` writes a setting, and `zz` leads nowhere before the line runs. `links_of` reads
the links one command makes (`ln -s T L`, `ln -sf T`, `ln -s T... DIR`, `ln -s -t DIR T...`), and
`through` writes the rest of the line as if each name stood for the place it links to, so that the
line can be judged by that spelling as well as by the one it is written in.

A link whose target is only known as the command runs (a variable, a substitution) is not followed: the
line is judged as it is written. Nothing here touches a file but to tell a folder from a file.
"""

from __future__ import annotations

import os
import re
from typing import NamedTuple

#: The characters that make a word only known as the command runs.
UNKNOWN = re.compile(r"[$`*?\[{]")
#: What may not stand before or after a name for it to be one: a longer name or the middle of a path.
BEFORE = r"(?<![\w./~-])"
AFTER = r"(?=/|$|[\s'\"`;|&)<>])"


class Link(NamedTuple):
    """One name a command links to a place: the name as the command writes it, and as a full path, the
    place, and the word of the `ln` command it is read from (the name, or the folder it is made in)."""

    spelled: str
    name: str
    place: str
    anchor: str


def links_of(words: list[str], here: str) -> list[Link]:
    """The links the command `words` (from its program on) makes, a relative name read from `here`.
    A link of a variable or a pattern, and a command that makes none, give none."""
    if not words or os.path.basename(words[0]) != "ln":
        return []
    options, operands, folder = _split(words[1:])
    if not any(word.startswith("--symbolic") or (word[1:2] != "-" and "s" in word[1:]) for word in options):
        return []
    if not operands or any(UNKNOWN.search(word) for word in [*operands, *([folder] if folder else [])]):
        return []
    if folder is not None:
        targets, made_in = operands, folder
    elif len(operands) == 1:
        targets, made_in = operands, "."        # `ln -s T` makes `./<T's name>`
    else:
        targets, made_in = operands[:-1], operands[-1]
    is_folder = folder is not None or len(operands) == 1 or len(targets) > 1 \
        or os.path.isdir(_full(made_in, here))
    names = [os.path.join(made_in, os.path.basename(target.rstrip("/"))) if is_folder else made_in
             for target in targets]
    anchor = operands[0] if len(operands) == 1 and folder is None else made_in
    return [Link(name, _full(name, here), _target(target, _full(name, here)), anchor)
            for target, name in zip(targets, names)]


def through(command: str, links: list[Link]) -> str:
    """The command with each linked name, wherever it stands after the command that links it, written
    as the place it links to. The name is the one as written and as the full path."""
    for link in links:
        made = re.search(r"\bln\b[^;&|\n]*?" + re.escape(link.anchor), command)
        if made is None:
            continue
        head, rest = command[:made.end()], command[made.end():]
        for spelling in dict.fromkeys([link.spelled, os.path.normpath(link.spelled), link.name]):
            rest = re.sub(BEFORE + re.escape(spelling) + AFTER, lambda _: link.place, rest)
        command = head + rest
    return command


def _split(args: list[str]) -> tuple[list[str], list[str], str | None]:
    """(the options, the operands, the folder `-t` / `--target-directory` names) of a `ln` command."""
    options: list[str] = []
    operands: list[str] = []
    folder: str | None = None
    at = 0
    while at < len(args):
        word = args[at]
        if word == "--":
            operands += args[at + 1:]
            break
        if word in ("-t", "--target-directory") and at + 1 < len(args):
            folder = args[at + 1]
            at += 2
            continue
        if word.startswith("--target-directory="):
            folder = word.partition("=")[2]
        elif word.startswith("-") and word != "-":
            options.append(word)
        else:
            operands.append(word)
        at += 1
    return options, operands, folder


def _full(path: str, here: str) -> str:
    return os.path.normpath(os.path.join(here, os.path.expanduser(path)))


def _target(target: str, name: str) -> str:
    """The place a link at `name` to `target` leads to: a relative target is read from the link's folder."""
    return os.path.normpath(os.path.join(os.path.dirname(name), os.path.expanduser(target)))
