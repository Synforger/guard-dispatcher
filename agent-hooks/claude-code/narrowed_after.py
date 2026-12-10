"""The result of a search that ran with channels left out, looked at once the call has run.

Called by area-guard.py before such a call (`leave`: which channels it leaves out, and whose they
are) and by handed.py after each tool call (`reasons`). Leaving the channels out rests on the
service reading the added terms as "in none of these", which cannot be seen before the call. So the
result is read: when it names a channel that was left out, the session is marked with that channel's
area. When it cannot be checked -- there is none (the call failed), or it is not an answer in which
every result gives its channel's id -- the session is marked with every area that was left out. The
agent is told which areas, and neither the channel nor anything the result holds.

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
# The detailed answer of a search is a JSON object whose `results` is a text: a title, then for each
# result a heading and, on the line under it, the result's channel.
ANSWER_KEYS = frozenset({"results", "pagination_info"})
RESULT_HEADING = re.compile(r"^### Result (\d+) of (\d+)[ \t]*$", re.MULTILINE)
#: The line under the heading: the channel (or the direct message) with its id.
CHANNEL_LINE = re.compile(r"Channel:.*\(ID: [CDG][A-Z0-9]{8,11}\)")
#: What may stand before the first result.
TITLE_LINE = re.compile(r"#{1,2} (?:Search Results|Messages)\b.*")
#: A section of anything but messages. What it lists is not held to the shape above: a file does not
#: say which channel it is from.
OTHER_SECTION = re.compile(r"^## (?!Messages\b)", re.MULTILINE)
# A search that found nothing answers with its title and this line, and nothing else.
FOUND_NOTHING_TITLE = "# Search Results for:"
FOUND_NOTHING = "No results found."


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
    response = event.get("tool_response")
    if each_result_names_its_channel(response):
        text = "\n".join(_strings(response))
        areas = {area for channel, owners in channels.items() if channel in text for area in owners}
        why = "names a channel that was to be left out of it"
    else:
        areas = {area for owners in channels.values() for area in owners}
        why = "cannot be checked for the channels left out of it"
    if areas:
        _add_marks(session, areas)
    note.unlink(missing_ok=True)
    if not areas:
        return []
    return [f"area-guard: the result of this search {why}: this session is now marked with {', '.join(sorted(areas))}."]


def each_result_names_its_channel(response: object) -> bool:
    """Whether a search's response shows where each of its results is from: the detailed answer, whose
    results are counted through and each open with their channel's id, or the one that says it found
    nothing. Anything else -- another shape, a result with no id, a file -- cannot show that a
    channel was left out."""
    results = _results_text(response)
    if results is None or OTHER_SECTION.search(results):
        return False
    if _found_nothing(results):
        return True
    headings = list(RESULT_HEADING.finditer(results))
    if not headings or not _counted_through(headings):
        return False
    title = results[:headings[0].start()].splitlines()
    if any(line.strip() and not TITLE_LINE.fullmatch(line.strip()) for line in title):
        return False
    ends = [*(heading.start() for heading in headings[1:]), len(results)]
    return all(CHANNEL_LINE.fullmatch(results[heading.end():end].lstrip().split("\n", 1)[0].strip())
               for heading, end in zip(headings, ends))


def _found_nothing(results: str) -> bool:
    lines = [line.strip() for line in results.splitlines() if line.strip()]
    return len(lines) == 2 and lines[0].startswith(FOUND_NOTHING_TITLE) and lines[1] == FOUND_NOTHING


def _results_text(response: object) -> str | None:
    """The `results` of a search's answer, or None when the response is not one text holding that
    answer and nothing else."""
    if isinstance(response, dict) and "content" in response:
        response = response["content"]
    if isinstance(response, list) and len(response) == 1 and isinstance(response[0], dict):
        response = response[0].get("text")
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except ValueError:
            return None
    if isinstance(response, dict) and set(response) <= ANSWER_KEYS and isinstance(response.get("results"), str):
        return response["results"]
    return None


def _counted_through(headings: list[re.Match]) -> bool:
    """Whether the headings run 1 of n to n of n, once or more: none is missing and none is cut off."""
    due, total = 1, None
    for heading in headings:
        number, of = int(heading[1]), int(heading[2])
        if number != due or number > of or total not in (None, of):
            return False
        due, total = (number + 1, of) if number < of else (1, None)
    return total is None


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
