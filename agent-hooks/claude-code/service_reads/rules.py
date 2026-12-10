"""Which areas a reading call to a service reads inside: judged from the lines of the areas'
`reads.txt` (read by the private-document scan, `kept_reads`) and the call alone.

Called by area-guard.py, which counts what this returns as read, as a file read inside those areas
is: a session that may not read there is refused before the call runs.

A line is (destination pattern, area, conditions). The destination is named as the send guard
names it: an MCP tool, `browser:<host>`, `host:<host>`, `rclone:<remote>`. A condition is an
argument of the call and the shape its value has (`channel_id=C0123*`): a line with conditions sets
apart what those values reach (a channel the company hands to one of its cases), a line with none
takes the rest. A call that gives several values (channels) reads where each of them does.

A call that gives no value to any argument the conditions of its destination name (a search over
every channel) may read where every line points. A call that gives some of them is inside a line
with conditions only when it gives each argument that line asks for, and the lines with none are
left out when such lines claim every value it gives. Among the lines with none, one that writes the
destination in full (no glob) stands alone: the glob lines are added up only when there is no such
line.

A shape that opens with `@` names a list of Drive files instead (`fileId=@meetings`, see
drive_lists.py): the value fits when it is a file on the list. A call that gives no value is
outside such a line, as it is outside a line whose condition its value does not fit.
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
    """Whether the values a call gives for `key` meet a condition. A glob takes a call that gives no
    value; a list does not."""
    if shape.startswith(LIST_MARK):
        return given is not None and any(lists.holds(key, shape, value) for value in given)
    return given is None or any(matches(value, shape) for value in given)


def rest_areas(named: list[Line]) -> set[str]:
    """The areas of the lines with no conditions: of those that write the destination in full, if any does."""
    rest = [(pattern, area) for pattern, area, conditions in named if not conditions]
    in_full = {area for pattern, area in rest if not any(mark in pattern for mark in GLOB_MARKS)}
    return in_full or {area for _, area in rest}


def areas_read(lines: list[Line], destination: str, args: dict, lists: DriveLists) -> set[str]:
    """The areas a reading call to `destination` reads inside; none when no line names it."""
    named = [line for line in lines if matches(destination, line[0])]
    keys = dict.fromkeys(key for _, _, conditions in named for key, _ in conditions)
    given = {key: found for key in keys if (found := values(args, key)) is not None}
    # A call that gives none of the keys may reach what any line sets apart; one that gives some is
    # outside every line that asks for a key it leaves out.
    met = [(area, conditions) for _, area, conditions in named
           if conditions and all((not given or key in given) and fits(key, given.get(key), shape, lists)
                                 for key, shape in conditions)]
    found = {area for area, _ in met}
    # Only a line the call is inside claims a value: one of its conditions alone sets nothing apart.
    claims = [condition for _, conditions in met for condition in conditions]
    claimed = bool(given) and all(
        any(k == key and fits(key, [value], shape, lists) for k, shape in claims)
        for key, of_key in given.items() for value in of_key)
    if not claimed:
        found |= rest_areas(named)
    return found
