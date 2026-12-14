"""The text the sessions of an area relayed to other sessions, kept as prints so a scan can tell it is the area's own.

A session that has read nothing but inside its own area writes words of its own; when a relaying client
passes them on, a receiver in another area may copy them into the documents it keeps (a journal, a note).
Those copies then sit in that area's tables, and the sender's own commit of the same words looks like a
copy of the receiver's documents. `peers.py` records the prints of each message it passes, under the
sender's area; `corpus-scan.py` leaves out a hit whose print is among those of an area the destination
is in. Only prints (hashes of normalized runs) are kept, never the words.

The prints of an area are kept one file per day, `<relayed folder>/<area>/<YYYY-MM-DD>.q`: a run of
unsigned 64-bit values. A day holds at most DAY_CAP_PRINTS prints and a file older than RETAIN_DAYS is
removed when the area is next recorded, so the folder cannot grow without bound. Text relayed before it
was recorded is not covered.
"""

from __future__ import annotations

import re
import time
from array import array
from collections.abc import Iterable
from pathlib import Path

import guard_places

#: How many days of an area's relayed text count: a journal is written within a day or two of the message.
RETAIN_DAYS = 14
#: The most prints one area records in a day (1.6 MB): a day of messages holds a few tens of thousands.
DAY_CAP_PRINTS = 200_000
SUFFIX = ".q"
PRINT_BYTES = 8
DAY_SECONDS = 24 * 3600
DAY_FORMAT = "%Y-%m-%d"
_UNSAFE = re.compile(r"[^\w.-]")


def folder_of(area: str) -> Path:
    """The folder that holds the prints of `area`."""
    return guard_places.relayed_folder() / (_UNSAFE.sub("_", area).lstrip(".") or "_")


def record(area: str, prints: Iterable[int], *, now: float | None = None) -> int:
    """Add `prints` to the area's prints of today and return how many were written: fewer when the day is
    full. Files past RETAIN_DAYS are removed first."""
    now = time.time() if now is None else now
    folder = folder_of(area)
    folder.mkdir(parents=True, exist_ok=True)
    forget_old(folder, now)
    today = folder / (_day(now) + SUFFIX)
    held = today.stat().st_size // PRINT_BYTES if today.exists() else 0
    new = array("Q", sorted(set(prints))[:max(DAY_CAP_PRINTS - held, 0)])
    if new:
        with today.open("ab") as handle:
            handle.write(new.tobytes())
    return len(new)


def load(areas: Iterable[str], *, now: float | None = None) -> array:
    """The prints the sessions of `areas` relayed within RETAIN_DAYS, sorted, so that a value is found by bisection."""
    now = time.time() if now is None else now
    oldest = _day(now - RETAIN_DAYS * DAY_SECONDS)
    found: set[int] = set()
    for area in areas:
        folder = folder_of(area)
        if not folder.is_dir():
            continue
        for path in folder.glob("*" + SUFFIX):
            if path.stem < oldest:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            whole = array("Q")
            whole.frombytes(data[:len(data) // PRINT_BYTES * PRINT_BYTES])
            found.update(whole)
    return array("Q", sorted(found))


def forget_old(folder: Path, now: float) -> None:
    """Remove the files of `folder` that are older than RETAIN_DAYS."""
    oldest = _day(now - RETAIN_DAYS * DAY_SECONDS)
    for path in folder.glob("*" + SUFFIX):
        if path.stem < oldest:
            path.unlink(missing_ok=True)


def _day(moment: float) -> str:
    return time.strftime(DAY_FORMAT, time.gmtime(moment))
