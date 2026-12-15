"""Whether a call of an archive program takes away the files it packs (`tar --remove-files`), asked of the
`removes` row of the program table that names an option for it (`when_option`, shortened down to
`shortest_option`). area-guard.py (packed_removed) calls it with the options of the call it has read, and
reads the files handed to the call as removed ones when it answers True."""

from __future__ import annotations

from collections.abc import Iterable

from programs import registry

PACKED = "packed"


def removes_packed(tool: str, options: Iterable[str | None]) -> bool:
    """Whether one of `options` (the options of a call, as area-guard.archive_words tells them, a word that is
    no option as None) is the option the table gives `tool` for taking away what it packs, or a prefix of it."""
    wanted = [entry for entry in registry.entries(tool, "removes") if entry.get("operand") == PACKED]
    return any(
        len(option) >= len(entry["shortest_option"]) and entry["when_option"].startswith(option)
        for entry in wanted for option in options if option is not None and option.startswith("--"))
