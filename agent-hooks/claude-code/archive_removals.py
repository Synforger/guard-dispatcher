"""What a call of an archive program takes away as it packs: whether it does (`tar --remove-files`), asked of the
`removes` row of the program table that names an option for it (`when_option`, shortened down to `shortest_option`),
and the names a list file it is given (`-T`, `--files-from`: the `list_options` of the table's `archive` row) holds.
area-guard.py (packed_removed, unread_removal_lists) calls it with the options of the call it has read, and reads the
files handed to the call, and the names of its lists, as removed ones when it answers True."""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

from programs import registry

PACKED = "packed"
#: A list file longer than this is not read (a list of file names is far shorter): the call is held as one read fails.
LIST_BYTES_MAX = 1 << 20
STANDARD_INPUT = "-"
NULL_OPTION = "--null"


def removes_packed(tool: str, options: Iterable[str | None]) -> bool:
    """Whether one of `options` (the options of a call, as area-guard.archive_words tells them, a word that is
    no option as None) is the option the table gives `tool` for taking away what it packs, or a prefix of it."""
    wanted = [entry for entry in registry.entries(tool, "removes") if entry.get("operand") == PACKED]
    return any(
        len(option) >= len(entry["shortest_option"]) and entry["when_option"].startswith(option)
        for entry in wanted for option in options if option is not None and option.startswith("--"))


def with_lists_written_out(tool: str, args: list[str]) -> list[str]:
    """`args` with a long list option given as the start of it (`--files-f`, down to the table's
    `shortest_list_option`) written out in full; the words after a `--` stay as they are."""
    longs = [option for option in registry.words_of(tool, "archive", "list_options") if option.startswith("--")]
    shortest = min(registry.words_of(tool, "archive", "shortest_list_option"), key=len, default=None)
    if not longs or shortest is None:
        return list(args)
    found: list[str] = []
    for at, word in enumerate(args):
        if word == "--":
            return [*found, *args[at:]]
        option, equals, value = word.partition("=")
        full = next((each for each in longs if option.startswith("--") and len(option) >= len(shortest)
                     and each.startswith(option)), None)
        found.append(full + equals + value if full else word)
    return found


def listed_names(word: str, folders: Iterable[str], *, null: bool) -> list[str] | None:
    """The names the list file `word` (the value of `-T` / `--files-from`) holds, one to a line (to a NUL with `--null`),
    read from each of `folders` it stands in: the folder the call stands in and the one `-C` has moved it to, since
    which of the two the program reads it from is not told. None when the names cannot be told, so the call is held:
    the standard input, a name that holds a variable, a file that stands in none of the folders or is too long to
    read, and a file with a line that begins with a dash (GNU tar reads it as an option, `-C dir`) or with a NUL
    byte where `--null` is not given."""
    if word == STANDARD_INPUT or "$" in word or "`" in word:
        return None
    names: list[str] = []
    found = False
    for folder in dict.fromkeys(folders):
        path = Path(os.path.join(folder, os.path.expanduser(word)))
        try:
            if path.stat().st_size > LIST_BYTES_MAX:
                return None
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found = True
        if not null and "\0" in text:
            return None
        lines = [line for line in text.split("\0" if null else "\n") if line]
        if any(line.startswith("-") for line in lines):
            return None
        names.extend(lines)
    return names if found else None
