"""The result of a search that ran with channels left out, looked at once the call has run.

Called by area-guard.py before such a call (`leave`: which channels it leaves out, and whose they
are) and by handed.py after each tool call (`reasons`). Leaving the channels out rests on the
service reading the added terms as "in none of these", which cannot be seen before the call. So the
result is read: when it names a channel that was left out, the session is marked with that channel's
area. When it cannot be checked -- there is none (the call failed), or it names no channel by id at
all -- the session is marked with every area that was left out. The agent is told which areas, and
neither the channel nor anything the result holds.

A note is one file per call under `<marks folder>/narrowed/`, named by the session and the call,
and is removed by the check that reads it. The list the session's file keeps (`narrowed`) does not
serve: every call writes that file whole, so of searches run at the same time it holds only one. A
call with no note costs one look for the file, and a tool that is no MCP's not even that.
"""

from __future__ import annotations

import fcntl
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402
from area_marks import UNNAMED_CALL  # noqa: E402

STATE = guard_places.marks_folder()
#: A channel's id as a word of its own: `C` and 8 to 11 capitals and digits, a digit among them (so
#: that a word written in capitals is not one).
CHANNEL_ID = re.compile(r"(?<![A-Za-z0-9])C(?=[A-Z]*[0-9])[A-Z0-9]{8,11}(?![A-Za-z0-9])")


def leave(session: str, call: str | None, exclusions: list, lines: list, added: str, readable: set[str]) -> None:
    """Keep which channels this call leaves out. `exclusions` and `lines` are the `exclude` and the
    read lines of `reads.txt`, `added` the terms the call was given, `readable` the areas the session
    may read. A note that cannot be written raises: a call that cannot be checked after is not let
    run."""
    note = _note(session, call)
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps(_channels_left_out(exclusions, lines, added, readable)))


def reasons(event: dict, session: str) -> list[str]:
    """What to tell the agent when this call was a narrowed search whose result names a channel left
    out, or cannot be checked for one: one line, once the session is marked. Empty for every other
    call."""
    if not str(event.get("tool_name")).startswith("mcp__"):
        return []
    note = _note(session, event.get("tool_use_id"))
    try:
        channels: dict[str, list[str]] = json.loads(note.read_text())
    except FileNotFoundError:
        return []
    text = "\n".join(_strings(event.get("tool_response")))
    areas = {area for channel, owners in channels.items() if channel in text for area in owners}
    why = "names a channel that was to be left out of it"
    if not areas and not carries_channel_ids(text):
        areas = {area for owners in channels.values() for area in owners}
        why = "cannot be checked for the channels left out of it"
    if areas:
        _add_marks(session, areas)
    note.unlink(missing_ok=True)
    if not areas:
        return []
    return [f"area-guard: the result of this search {why}: this session is now marked with {', '.join(sorted(areas))}."]


def carries_channel_ids(text: str) -> bool:
    """Whether a search's result is of the shape that names its channels by id. One that is not
    cannot show that a channel was left out, however little it names."""
    return CHANNEL_ID.search(text) is not None


def _channels_left_out(exclusions: list, lines: list, added: str, readable: set[str]) -> dict[str, list[str]]:
    """{channel: its areas the session may not read}, for the channels the terms in `added` name."""
    terms = set(added.split())
    found: dict[str, set[str]] = {}
    for _, _, _, term in exclusions:
        before, _, rest = term.partition("{")
        key, _, after = rest.partition("}")
        for _, area, conditions in lines:
            for name, channel in conditions:
                if name == key and area not in readable and f"{before}{channel}{after}" in terms:
                    found.setdefault(channel, set()).add(area)
    return {channel: sorted(areas) for channel, areas in found.items()}


def _strings(value: object) -> Iterator[str]:
    """Every string a result holds, its keys too."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _add_marks(session: str, areas: set[str]) -> None:
    """Add the areas to the marks in the session's file, in the form area-guard.py keeps. Locked, so
    that the checks of two searches that end together both keep theirs."""
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / f"{session}.json").open("a+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        file.seek(0)
        try:
            state = json.loads(file.read())
        except ValueError:
            state = []
        if isinstance(state, list):
            state = {"areas": state, "tabs": {}}
        state["areas"] = sorted(set(state.get("areas") or []) | areas)
        file.seek(0)
        file.truncate()
        file.write(json.dumps(state))


def _note(session: str, call: str | None) -> Path:
    """The file of a call's note, named by the two ids (word characters; any other is replaced)."""
    return STATE / "narrowed" / re.sub(r"[^\w-]", "_", f"{session}.{call or UNNAMED_CALL}")
