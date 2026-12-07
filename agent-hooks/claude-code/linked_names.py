"""The names a command line gives to places by linking them in the same line, for the entry guard
(`area-guard.py`, command_through_links).

A link that does not exist yet cannot be followed when the line is read: `ln -s <settings folder> zz &&
echo x >> zz/areas.txt` writes a setting, and `zz` leads nowhere before the line runs. `ln_through` reads
the links one `ln` command makes (`ln -s T L`, `ln -sf T`, `ln -s T... DIR`, `ln -s -t DIR T...`, `-n` and
`-h` replacing a link that is there), and `through_path` writes each later word that leads through one as
the place the link leads to, by where the word leads and not by how it is spelled (`./zz`, `$PWD/zz`,
`z''z`, a name read from another folder after a `cd`). A link made through a link made earlier is followed
to the end. A code string (`through_text`) holds the names as text.

A link whose target is only known as the command runs (a variable, a substitution, a pattern) is not
followed: the line is judged as it is written. Nothing here touches a file but to tell a folder or a
link from a file and to follow the links that are there.
"""

from __future__ import annotations

import os
import re
from typing import NamedTuple

#: The characters that make a word only known as the command runs.
UNKNOWN = re.compile(r"[$`*?\[{]")
#: What may not stand before or after a name in code for it to be one: a longer name or the middle of a path.
BEFORE = r"(?<![\w./~-])"
AFTER = r"(?=/|$|[\s'\"`;|&)<>])"
#: `$PWD`, `${PWD}` and `$(pwd)`: the folder the command stands in.
PWD = re.compile(r"\$\{PWD\}|\$PWD\b|\$\(pwd\)")
#: `$NAME` and `${NAME}`.
VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
#: A word that is code or a line of words (a quote, a blank, a substitution) and not one path.
CODE_WORD = re.compile(r"[\s'\"`()<>;|&]")
#: How far a link made through a link is followed.
CHAIN_LIMIT = 8


class Link(NamedTuple):
    """One name a command links to a place: the name as a full path (the links in its folder followed,
    the name itself not), and the place it leads to."""

    name: str
    place: str


class Made(NamedTuple):
    """What the line has made so far: its links, and the folders it made (`mkdir`)."""

    links: list[Link]
    folders: set[str]


def new_made() -> Made:
    return Made([], set())


def expand_variables(word: str, variables: dict[str, str]) -> str:
    """`word` with each `$NAME` and `${NAME}` the line set to a plain word before written as that word."""
    return VARIABLE.sub(lambda found: variables.get(found.group(1) or found.group(2), found.group(0)), word)


def assigned_by(words: list[str]) -> dict[str, str]:
    """The variables a command of nothing but assignments sets (`D=zz`), to values that are plain words."""
    found = {}
    for word in words:
        name, equals, value = word.partition("=")
        if not equals or not re.fullmatch(r"[A-Za-z_]\w*", name):
            return {}
        if not UNKNOWN.search(value):
            found[name] = value
    return found


def expand_here(word: str, here: str) -> str:
    """`word` with the folder the command stands in written for `$PWD`, `${PWD}` and `$(pwd)`."""
    return PWD.sub(lambda _: here, word)


def ln_through(words: list[str], here: str, made: Made) -> list[str]:
    """The words of an `ln` command with each place it names written as where it leads through the links
    made before (a link name, and a link's target), and the links it makes added to `made`. The words as
    they are when it makes no symbolic link or names a place only known as the command runs."""
    words = [words[0], *(expand_here(word, here) for word in words[1:])]
    options, operands, folder = _split(words[1:])
    symbolic = any(word.startswith("--symbolic") or (word[1:2] != "-" and "s" in word[1:]) for word in options)
    if not symbolic or not operands or any(UNKNOWN.search(word) for word in [*operands, *([folder] if folder else [])]):
        return words
    replacing = any(word == "--no-dereference" or (word[1:2] != "-" and re.search("[nh]", word[1:])) for word in options)
    if folder is not None:
        targets, made_in, inside = operands, folder, True
    elif len(operands) == 1:
        targets, made_in, inside = operands, ".", True
    else:
        targets, made_in = operands[:-1], operands[-1]
        inside = len(targets) > 1 or _is_folder(_full(made_in, here), made, replacing)
    through_made_in = through_path(made_in, here, made.links)
    base = _full(through_made_in, here)
    placed = []
    for target in targets:
        name = os.path.join(base, os.path.basename(target.rstrip("/"))) if inside else base
        leads = os.path.normpath(os.path.join(os.path.dirname(name), os.path.expanduser(target)))
        placed.append((name, through_path(leads, here, made.links), leads))
    made.links.extend(Link(_canonical(name), place) for name, place, _ in placed)
    rewritten = list(words)
    for at, word in enumerate(words):
        for (_, place, leads), target in zip(placed, targets):
            if word == target and place != leads:
                rewritten[at] = place
        if word == made_in and through_made_in != made_in and (folder is not None or at == len(words) - 1 or len(operands) == 1):
            rewritten[at] = through_made_in
    return rewritten


def note_folders(words: list[str], here: str, made: Made) -> None:
    """Add the folders a `mkdir` command makes (`mkdir -p a/b` makes both) to `made`."""
    for word in words[1:]:
        if not word.startswith("-") and not UNKNOWN.search(word):
            path = _full(through_path(word, here, made.links), here)
            while path != os.path.dirname(path):
                made.folders.add(_canonical(path))
                path = os.path.dirname(path)


def through_path(word: str, here: str, links: list[Link]) -> str:
    """`word`, read from `here`, written as the place it leads to when it leads through a link of `links`
    (the whole path from its start to a link's name is the link's name), and as it is otherwise. A link
    made through a link is followed to the end."""
    if not links or not any(os.path.basename(link.name) in word for link in links) and not PWD.search(word):
        return word
    value = expand_here(word, here)
    for _ in range(CHAIN_LIMIT):
        moved = _through_once(value, here, links)
        if moved is None:
            return value if value != word else word
        value = moved
    return value


def through_text(text: str, here: str, links: list[Link]) -> str:
    """Code (a `-c` string, a heredoc) with each name of a link written as the place it leads to,
    wherever it stands as a whole name (as the full path, as read from `here`, and with `./`)."""
    for link in links:
        relative = os.path.relpath(link.name, here)
        spellings = dict.fromkeys([link.name, relative, f"./{relative}"])
        for spelling in spellings:
            text = re.sub(BEFORE + re.escape(spelling) + AFTER, lambda _: link.place, text)
    return text


def is_code_word(word: str) -> bool:
    """Whether a word is code or a line of words, which `through_text` reads, and not one path."""
    return CODE_WORD.search(word) is not None


def _through_once(value: str, here: str, links: list[Link]) -> str | None:
    full = _full(value, here)
    parts = full.split(os.sep)[1:]
    for count in range(1, len(parts) + 1):
        name = _canonical(os.sep + os.sep.join(parts[:count]))
        for link in reversed(links):
            if link.name == name:
                return os.path.join(link.place, *parts[count:])
    return None


def _is_folder(path: str, made: Made, replacing: bool) -> bool:
    """Whether a link made at `path` goes inside it: a folder that is there or the line made, but not a
    link that `-n` / `-h` replace."""
    if replacing and os.path.islink(path):
        return False
    return os.path.isdir(path) or _canonical(path) in made.folders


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


def _canonical(path: str) -> str:
    """`path` with the links in its folder followed and its own last name as it stands: where a link at
    that name is made."""
    folder, name = os.path.split(path)
    return os.path.join(os.path.realpath(folder), name)
