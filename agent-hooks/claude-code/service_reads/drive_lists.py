"""Whether a Drive file is on a list an area keeps: the `@<list>` condition of a reads.txt line.

Called by rules.py for each value an `@` condition meets. A list is a file of the area's settings
(drive_list.py); the files on it are those a search of the Drive finds, kept as a table
(drive_table.py). A kept table younger than FRESH_SECONDS is trusted. An older one is trusted for
a file it holds; for a file it does not hold the Drive is asked again, so a document made since
(a meeting that has just ended) is found. When the table cannot be had the answer is yes, and the
reason is kept in `unverified`: a file that cannot be told from a meeting is read as one.

A list with a `guests` line takes a part of what its searches find, by who was invited to the events
each file is attached to (calendar_table.py, staff.py). `guests inside` takes a file whose events
were all the company's own, `guests outside` every other one. Whatever cannot be told leaves the
inside list empty and the file on the outside list. The calendar's table is used only while it is no
older than the Drive's, so that a file found since has its events read, and no older than
CALENDAR_FRESH_SECONDS, so that a guest invited since is seen.
"""

from __future__ import annotations

import re
from pathlib import Path

from service_reads.calendar_table import CalendarTable
from service_reads.drive_list import INSIDE, DriveList
from service_reads.drive_table import DriveTable, Unreadable
from service_reads.staff import Staff

#: A kept table of this age or less is the Drive's answer; an older one is asked again for a file it lacks.
FRESH_SECONDS = 60
#: A kept calendar older than this is asked again. Provisional: not yet set from how long reading a
#: real calendar takes.
CALENDAR_FRESH_SECONDS = 600
#: The arguments whose value is a path: its last name is compared with the names on the list.
PATH_KEYS = frozenset({"path"})
#: Text the shell makes when the command runs (a substitution or a variable).
RUNTIME_TEXT = re.compile(r"[`$]")


class DriveLists:
    def __init__(self) -> None:
        self.unverified: list[str] = []      # why a call could not be checked, one line each
        # By the file that keeps the table, so that two lists with the same searches share one answer.
        self._tables: dict[Path, DriveTable] = {}
        self._calendar: CalendarTable | Unreadable | None = None    # a failure is not asked about twice

    def holds(self, key: str, shape: str, value: str) -> bool:
        """Whether `value` of the argument `key` is on the list `shape` names (`@<path of the list file>`).
        When that cannot be told the reason is added to `unverified`, and the answer is True, except
        for a `guests inside` list: nothing is the company's own on a guess."""
        path = Path(shape.removeprefix("@"))
        drive_list = None
        try:
            drive_list = self._read(path)
            return self._holds(path, drive_list, key, value)
        except (Unreadable, ValueError) as error:
            self._note(f"the list {path.stem or shape} could not be checked: {error}")
            return drive_list is None or drive_list.guests != INSIDE

    @staticmethod
    def _read(path: Path) -> DriveList:
        if not path.is_absolute() or not path.is_file():
            raise Unreadable("no such list among the area's lists")
        try:
            return DriveList.parse(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise Unreadable(f"{path.name}: {error}") from None

    def _holds(self, path: Path, drive_list: DriveList, key: str, value: str) -> bool:
        if RUNTIME_TEXT.search(value):
            raise Unreadable("the file is only known when the command runs")
        named = key in PATH_KEYS
        if named and not DriveTable.last_name(value):
            return False    # a listing of a remote or a folder names no file
        kept_at = DriveTable.path_of(drive_list)
        table = self._tables.get(kept_at) or DriveTable.load(drive_list)
        if table is None or (table.age_seconds() > FRESH_SECONDS and not self._in(table, value, named)):
            table = DriveTable.fetch(drive_list)
            table.save(drive_list)
        self._tables[kept_at] = table
        if not self._in(table, value, named):
            return False
        if drive_list.guests is None:
            return True
        # A name several files go by is the company's own only when each of them is.
        files = table.ids_at(value) if named else {value}
        return self._is_internal(path, files, table.fetched_at) == (drive_list.guests == INSIDE)

    def _is_internal(self, path: Path, files: set[str], found_at: float) -> bool:
        """Whether every one of `files`, found on the Drive at `found_at`, is of the company's own
        meetings, by the people of the area that keeps the list at `path`. False when that cannot be told."""
        try:
            staff = Staff.load(path.parent.parent)
            calendar = self._calendar_since(found_at)
        except Unreadable as error:
            self._note(f"the guests of the list {path.stem} could not be checked: {error}")
            return False
        return all(calendar.is_internal(file_id, staff) for file_id in files)

    def _calendar_since(self, found_at: float) -> CalendarTable:
        """A calendar table to trust for files found at `found_at`: the kept one, or a new one."""
        if isinstance(self._calendar, Unreadable):
            raise self._calendar
        calendar = self._calendar or CalendarTable.load()
        if calendar is None or calendar.fetched_at < found_at or calendar.age_seconds() > CALENDAR_FRESH_SECONDS:
            try:
                calendar = CalendarTable.fetch()
            except Unreadable as error:
                self._calendar = error
                raise
            calendar.save()
        self._calendar = calendar
        return calendar

    def _note(self, reason: str) -> None:
        if reason not in self.unverified:
            self.unverified.append(reason)

    @staticmethod
    def _in(table: DriveTable, value: str, named: bool) -> bool:
        return table.holds_path(value) if named else table.holds_id(value)
