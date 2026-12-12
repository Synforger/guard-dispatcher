"""Who is one of an area's people, by the two files the area keeps beside its reads.txt:
`domains.txt` (the company's mail domains, aliases too) and `people.txt` (the addresses of its
people), one entry a line.

Used by drive_lists.py for a list with a `guests` line. An address of the company's domain that
`people.txt` does not name is nobody's the guard can tell: it may be a group with outsiders in it.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from service_reads.drive_table import Unreadable

DOMAINS_FILE = "domains.txt"
PEOPLE_FILE = "people.txt"


class Staff(NamedTuple):
    domains: frozenset[str]
    people: frozenset[str]

    @classmethod
    def load(cls, area_folder: Path) -> Staff:
        """The people of the area whose settings `area_folder` holds. Raises Unreadable when either file
        is missing or cannot be read."""
        domains = frozenset(entry.removeprefix("@") for entry in _entries(area_folder / DOMAINS_FILE))
        return cls(domains, frozenset(_entries(area_folder / PEOPLE_FILE)))

    def has(self, address: str) -> bool:
        """Whether the address is a person of the area: named in `people.txt`, at a domain of `domains.txt`."""
        address = address.strip().casefold()
        _, at, domain = address.rpartition("@")
        return bool(at) and domain in self.domains and address in self.people


def _entries(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        raise Unreadable(f"the area's {path.name} is missing or cannot be read") from None
    return [entry for line in text.splitlines() if (entry := line.split("#", 1)[0].strip().casefold())]
