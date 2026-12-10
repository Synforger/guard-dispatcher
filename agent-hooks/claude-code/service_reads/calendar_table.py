"""The events of the calendar that have Drive files attached, with who was invited to each.

Built by asking the Calendar API (calendar_api.py) and kept in the guard's cache beside the Drive's
tables. Used by drive_lists.py, which decides when a kept table is too old to trust, and by
scripts/google_calendar_token.py to try the token it made.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import guard_places
from service_reads import calendar_api
from service_reads.calendar_event import CalendarEvent
from service_reads.staff import Staff

#: Where the table sits, under the folder the corpus scan keeps its own tables in.
CACHE_FILE = "calendar/events.json"
#: How long reading the whole calendar may take before the table counts as not built.
FETCH_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class CalendarTable:
    events: tuple[CalendarEvent, ...]
    fetched_at: float    # when the Calendar was first asked, in seconds since the epoch

    @classmethod
    def load(cls) -> CalendarTable | None:
        """The kept table, or None when none is kept or it cannot be read."""
        try:
            kept = json.loads(cls.path().read_text(encoding="utf-8"))
            events = tuple(CalendarEvent(tuple(map(str, files)), tuple(map(str, guests)), is_whole is True)
                           for files, guests, is_whole in kept["events"])
            return cls(events, float(kept["fetched_at"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    @classmethod
    def fetch(cls, timeout_seconds: float = FETCH_TIMEOUT_SECONDS) -> CalendarTable:
        """Ask the Calendar. Raises Unreadable when there is no token, Google refuses or cannot be
        reached, or the whole calendar is not read in time."""
        asked_at, deadline = time.time(), time.monotonic() + timeout_seconds
        bearer = calendar_api.access_token(calendar_api.load_token())
        found = (CalendarEvent.from_api(item) for item in calendar_api.events(bearer, deadline))
        return cls(tuple(event for event in found if event is not None), asked_at)

    @staticmethod
    def path() -> Path:
        return guard_places.corpus_folder() / CACHE_FILE

    def save(self) -> None:
        """Keep the table for the next call. A cache that cannot be written only costs a query next time."""
        path = self.path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f"{path.name}.{os.getpid()}")
            temporary.write_text(json.dumps({"fetched_at": self.fetched_at, "events": self.events}), encoding="utf-8")
            os.replace(temporary, path)
        except OSError:
            return

    def age_seconds(self) -> float:
        return time.time() - self.fetched_at

    def is_internal(self, file_id: str, staff: Staff) -> bool:
        """Whether the file is attached to an event, and every event it is attached to was the company's own."""
        attached = [event for event in self.events if file_id in event.files]
        return bool(attached) and all(event.is_internal(staff) for event in attached)
