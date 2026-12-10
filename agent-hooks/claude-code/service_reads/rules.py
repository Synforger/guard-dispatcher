"""Which areas a reading call to a service reads inside: judged from the lines of the areas'
`reads.txt` (read by the private-document scan, `kept_reads`) and the call alone.

Called by area-guard.py, which counts what this returns as read, as a file read inside those areas
is: a session that may not read there is refused before the call runs.

A line is (destination pattern, area, conditions). The destination is named as the send guard
names it: an MCP tool, `browser:<host>`, `host:<host>`, `rclone:<remote>`. A condition is an
argument of the call and the shape its value has (`channel_id=C0123*`): a line with conditions sets
apart what those values reach (a channel the company hands to one of its cases), a line with none
takes the rest. A call that gives several values (channels) reads where each of them does.

A call is inside a line with conditions only when it gives a value for each of them. The lines with
none are left out when lines with conditions claim every value the call gives their arguments; an
argument the call does not give does not count, and a call that gives none of them (a search over
every channel) is the rest's. Among the lines with none, one that writes the destination in full
(no glob) stands alone: the glob lines are added up only when there is no such line.

A shape that opens with `@` names a list of Drive files instead (`fileId=@meetings`, see
drive_lists.py): the value fits when it is a file on the list.
"""

from __future__ import annotations

import fnmatch
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from service_reads.drive_lists import DriveLists

Line = tuple[str, str, tuple[tuple[str, str], ...]]

LIST_MARK = "@"
#: The characters that make a destination pattern a glob.
GLOB_MARKS = "*?["


def values(args: dict, key: str) -> list[str] | None:
    """The values a call gives an argument (a list gives several), or None when it gives none."""
    value = args.get(key)
    if value is None or value == "" or value == []:
        return None
    return [str(item) for item in (value if isinstance(value, list) else [value])]


def matches(value: str, shape: str) -> bool:
    return fnmatch.fnmatchcase(value.casefold(), shape.casefold())


def fits(key: str, given: list[str] | None, shape: str, lists: DriveLists) -> bool:
    """Whether one of the values a call gives for `key` meets a condition; a call that gives none meets none."""
    if given is None:
        return False
    if shape.startswith(LIST_MARK):
        return any(lists.holds(key, shape, value) for value in given)
    return any(matches(value, shape) for value in given)


def rest_areas(named: list[Line]) -> set[str]:
    """The areas of the lines with no conditions: of those that write the destination in full, if any does."""
    rest = [(pattern, area) for pattern, area, conditions in named if not conditions]
    in_full = {area for pattern, area in rest if not any(mark in pattern for mark in GLOB_MARKS)}
    return in_full or {area for _, area in rest}


def areas_read(lines: list[Line], destination: str, args: dict, lists: DriveLists) -> set[str]:
    """The areas a reading call to `destination` reads inside; none when no line names it."""
    named = [line for line in lines if matches(destination, line[0])]
    met = [(area, conditions) for _, area, conditions in named
           if conditions and all(fits(key, values(args, key), shape, lists) for key, shape in conditions)]
    found = {area for area, _ in met}
    # Only a line the call is inside claims a value: one of its conditions alone sets nothing apart.
    claims = [condition for _, conditions in met for condition in conditions]
    keys = dict.fromkeys(key for _, _, conditions in named for key, _ in conditions)
    given = [(key, value) for key in keys for value in values(args, key) or []]
    claimed = bool(given) and all(
        any(k == key and fits(key, [value], shape, lists) for k, shape in claims) for key, value in given)
    if not claimed:
        found |= rest_areas(named)
    return found
