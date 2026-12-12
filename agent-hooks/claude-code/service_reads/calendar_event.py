"""One event of the calendar, as far as who was invited to it and which Drive files are attached.

Made by calendar_table.py from what the Calendar API answers; the table asks each one whether it was
the company's own. It is when everyone invited can be told to be one of the company's people
(staff.py). An event whose invitees cannot all be seen is not: a list left out or cut short, guests
hidden from a reader who did not organize it, a guest who brings others without naming them.
"""

from __future__ import annotations

from typing import NamedTuple

from service_reads.staff import Staff


class CalendarEvent(NamedTuple):
    files: tuple[str, ...]     # the ids of the attached Drive files
    guests: tuple[str, ...]    # who was invited, and the organizer when that is not the token's owner
    is_whole: bool             # whether `guests` is everyone

    @classmethod
    def from_api(cls, item: dict) -> CalendarEvent | None:
        """The event an item of `events.list` describes, or None when no file is attached to it."""
        files = tuple(attached["fileId"] for attached in _records(item.get("attachments"))
                      if isinstance(attached.get("fileId"), str) and attached["fileId"])
        if not files:
            return None
        invited = _records(item.get("attendees"))
        # A room or a piece of equipment is invited as a guest is, and is nobody.
        people = [guest for guest in invited if guest.get("resource") is not True]
        organizer = item.get("organizer") if isinstance(item.get("organizer"), dict) else {}
        is_own = organizer.get("self") is True
        is_whole = (bool(people)
                    and not item.get("attendeesOmitted")
                    and (is_own or item.get("guestsCanSeeOtherGuests") is not False)
                    and not any(guest.get("additionalGuests") for guest in people))
        guests = [str(guest.get("email") or "") for guest in people]
        if not is_own:
            # An organizer need not be on the guest list, and is at the meeting all the same.
            guests.append(str(organizer.get("email") or ""))
        return cls(files, tuple(guests), is_whole)

    def is_internal(self, staff: Staff) -> bool:
        """Whether everyone at the event is one of the company's people."""
        return self.is_whole and all(staff.has(address) for address in self.guests)


def _records(value: object) -> list[dict]:
    """The items of a list of the API's answer. An item that is no record stays, as an empty one: a
    guest that cannot be read is a guest nobody can tell."""
    if not isinstance(value, list):
        return []
    return [item if isinstance(item, dict) else {} for item in value]
