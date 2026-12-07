"""The names a command line gives to places by linking them in the same line (`ln -s T L`), for the entry
guard (`area-guard.py`, command_through_links; the walk of a line is `line_walk.py`).

A link that does not exist yet cannot be followed when the line is read: `ln -s <settings folder> zz &&
echo x >> zz/areas.txt` writes a setting, and `zz` leads nowhere before the line runs. `links_of` reads the
links one command makes (`ln -s T L`, `-f`, `-n`, a name left out, a folder, `-t`), and `led_by` says where
a path leads through the links the line made so far, a link of a link included.

A link whose target is only known as the command runs (a variable, a substitution) is not followed: the
line is judged as it is written. Nothing here touches a file but to tell a folder from a file.
"""

from __future__ import annotations

import os
import re
from collections.abc import Collection
from typing import NamedTuple

#: The characters that make a word only known as the command runs.
UNKNOWN = re.compile(r"[$`*?\[{]")


class Link(NamedTuple):
    """One name a command links to a place: the name as a full path, and the place it leads to."""

    name: str
    place: str


def links_of(words: list[str], here: str, made_folders: Collection[str] = ()) -> list[Link]:
    """The links the command `words` (from its program on) makes, a relative name read from `here`.
    `made_folders` are folders the line made before (`mkdir`). A link of a variable or a pattern, and a
    command that makes none, give none."""
    if not words or os.path.basename(words[0]) != "ln":
        return []
    options, operands, folder = _split(words[1:])
    if not _has(options, "s", "symbolic"):
        return []
    if not operands or any(UNKNOWN.search(word) for word in [*operands, *([folder] if folder else [])]):
        return []
    if folder is not None:
        targets, made_in = operands, folder
    elif len(operands) == 1:
        targets, made_in = operands, "."        # `ln -s T` makes `./<T's name>`
    else:
        targets, made_in = operands[:-1], operands[-1]
    # `-n` / `-h` take a link to a folder as the name to replace, not as the folder to make the link in.
    replaces = _has(options, "n", "no-dereference") or _has(options, "h", "no-dereference")
    is_folder = folder is not None or len(operands) == 1 or len(targets) > 1 or made_in.endswith("/") \
        or (not replaces and _is_folder(full_path(made_in, here), made_folders))
    names = [full_path(os.path.join(made_in, os.path.basename(target.rstrip("/"))) if is_folder else made_in, here)
             for target in targets]
    return [Link(name, _target(target, name)) for target, name in zip(targets, names)]


def led_by(path: str, links: list[Link]) -> str:
    """The full path `path` leads to through the links, a name that stands first or inside a link written
    as the place it links to, until no link is left to go through (a link of a link)."""
    for _ in range(len(links) + 1):
        for link in reversed(links):
            if path == link.name or path.startswith(link.name + os.sep):
                path = os.path.normpath(link.place + path[len(link.name):])
                break
        else:
            return path
    return path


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


def _has(options: list[str], short: str, long: str) -> bool:
    return any(word == f"--{long}" or (word[1:2] != "-" and short in word[1:]) for word in options)


def _is_folder(path: str, made_folders: Collection[str]) -> bool:
    return path in made_folders or os.path.isdir(path)


def full_path(path: str, here: str) -> str:
    return os.path.normpath(os.path.join(here, os.path.expanduser(path)))


def _target(target: str, name: str) -> str:
    """The place a link at `name` to `target` leads to: a relative target is read from the link's folder."""
    return os.path.normpath(os.path.join(os.path.dirname(name), os.path.expanduser(target)))
