"""The folder a session works in, by the name its tier has now: read by the entry guard, its looks after a call and the
commit checks.

Whatever starts an agent names that folder once, in `GUARD_WORK_FOLDER`, and the process keeps the name for as long as it
runs. A tier whose folder is renamed meanwhile leaves the variable naming a folder that is gone, and the session is taken
for another tab. The client keeps what it renamed (`guard_places.tier_moves`:
`{"<the agent's folder>": [[["<old tier>", "<new tier>"], ...], ...]}`, one list of pairs a run, oldest run first, the
longest old tier first in it), and the name is followed here, as the client follows it for its own tabs.

A name is followed only from a folder that is gone to one that is there, in the shape of a tier under the same agent's
folder. Where the runs lead to more than one folder that is there (a name used again), and where the record does not read,
the name stays as given: the client takes the first folder then, and a guard does not guess which boundary a session
belongs to.
"""

from __future__ import annotations

import json
import os
import unicodedata
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import guard_places
from path_forms import holds_below, resolved

#: The variable that names the folder a session works in.
VARIABLE = "GUARD_WORK_FOLDER"
#: The folder that holds the tiers below an agent's folder, or below a tier.
TIERS = "tiers"

#: One run of renames: (old tier, new tier) pairs.
Run = list[tuple[str, str]]


def folder() -> str | None:
    """The folder this session works in, by its name now; None or "" when the session names none."""
    return followed(os.environ.get(VARIABLE))


def followed(named: str | None) -> str | None:
    """`named`, a value of the variable, by the name its folder has now: as given while that folder is there, and when
    the record does not lead to one folder."""
    if not named:
        return named
    written = os.path.expanduser(os.path.expandvars(named))
    if not os.path.isabs(written) or os.path.isdir(written):
        return named
    gone = resolved(written)
    for kept_for, runs in _record().items():
        agent = resolved(kept_for)
        if holds_below(agent, gone):
            tier = "/".join(gone.parts[len(agent.parts):])
            found = {there for name in _later_names(tier, runs) if (there := _tier_folder(agent, name))}
            if len(found) == 1:
                return str(found.pop())
    return named


def _record() -> dict[str, list[Run]]:
    """The runs kept for each agent's folder; none when there is no record or it does not read."""
    table = guard_places.tier_moves()
    if table is None:
        return {}
    try:
        kept = json.loads(table.read_text(encoding="utf-8"))
        return {agent: [[(unicodedata.normalize("NFC", old), unicodedata.normalize("NFC", new)) for old, new in run]
                        for run in runs] for agent, runs in kept.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _later_names(tier: str, runs: list[Run]) -> Iterator[str]:
    """Every name the runs give `tier`, starting at any of them: a session may have started between two runs."""
    for start in range(len(runs)):
        name = tier
        for run in runs[start:]:
            for old, new in run:
                if name == old or name.startswith(f"{old}/"):
                    name = new + name[len(old):]
                    yield name
                    break


def _tier_folder(agent: Path, tier: str) -> Path | None:
    """The folder of `tier` under the agent's folder, or None when `tier` is no tier there (`tiers/<name>`, any number
    of times over), its folder is not there, or a link takes it out of the agent's tiers."""
    parts = PurePosixPath(tier).parts
    if not parts or len(parts) % 2 or set(parts[0::2]) != {TIERS} or ".." in parts:
        return None
    place = resolved(agent / tier)
    return place if holds_below(resolved(agent / TIERS), place) and os.path.isdir(place) else None
