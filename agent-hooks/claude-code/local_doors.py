"""The endpoints of this machine a line of destinations.txt gives to someone, and what a call does at
them: `local:<port><path> <area>` is the area's, so reaching it reads inside the area, and
`local:<port><path> unmarked` is written only by a session that has read inside no area. Called by
area-guard.py, which holds the call to what the session may read and has read.

Judging only: it is handed the call's sends (outgoing.sends) and send-scan's module.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple


class Doors(NamedTuple):
    """What a call does at the endpoints given to someone."""

    areas: frozenset[str] = frozenset()    # the areas whose endpoints it reaches, to read or to send
    written: tuple[str, ...] = ()          # the `unmarked` endpoints it writes to


def reached(sends: Iterable, judged) -> Doors:
    """The doors `sends` go through. A send is each thing the call asks an endpoint (outgoing.Send); one
    that carries no body and asks to change nothing is a reading one."""
    areas: set[str] = set()
    written: list[str] = []
    for send in sends:
        if not send.dest.lower().startswith(judged.LOCAL):
            continue
        where = judged.where(send.dest)
        if where == judged.UNMARKED:
            if not send.reading:
                written.append(send.dest)
        elif where not in (judged.UNDECLARED, judged.BLOCK, judged.OUTSIDE):
            areas.add(where)
    return Doors(frozenset(areas), tuple(dict.fromkeys(written)))
