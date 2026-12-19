"""How many files the imports of a Python call may be read in, counted as the seconds they would take.

A call of the hook is judged within five seconds. The reading of a file costs little where what the guard keeps of
its text (text_reads) is there, and much where it is read for the first time, so the files are counted by what
they cost and not by how many there are. The seconds are worked out from the constants below and never timed, so that
a busy machine does not change what is judged.

Called by calls.python_imports, which asks `Reading.judge` for each file its imports lead to.
"""

from __future__ import annotations

import enum

#: What the hook is given for one call.
HOOK_SECONDS = 5.0
#: What a call may use of it: a fifth is left for the machine's load.
TIME_BUDGET_SECONDS = HOOK_SECONDS * 4 / 5
#: What a call costs before it reads a file, as measured (a command that imports nothing, through the hook: 0.16 s).
START_SECONDS = 0.16
#: What a file costs whose kept readings are taken from disk, as measured on 961 files of one package (2.8 ms).
SECONDS_PER_KEPT_FILE = 0.0028
#: What a file costs that is read for the first time, as measured on the same files (7.3 ms).
SECONDS_PER_NEW_FILE = 0.0073
#: The most files a call reads even where all of them are kept: more than this are never read in one call.
MAX_KEPT_FILES = int((TIME_BUDGET_SECONDS - START_SECONDS) / SECONDS_PER_KEPT_FILE)


class Verdict(enum.Enum):
    """What a file's turn comes to."""

    READ = "read"           # it is read now
    LATER = "later"         # it is not read in this call, which has used its time: the next call reads on
    NEVER = "never"         # no call reads so many files: the imports are narrowed


class ReadingBudget:
    """The files of one call counted so far: read as kept, read for the first time, and left unread."""

    def __init__(self) -> None:
        self.kept_count = 0
        self.new_count = 0
        self.unread_count = 0
        self.is_full = False        # whether a file was left for the next call
        self.is_over = False        # whether so many files were found that no call reads them

    @property
    def found_count(self) -> int:
        """The files the imports led to so far."""
        return self.kept_count + self.new_count + self.unread_count

    def judge(self, *, is_kept: bool) -> Verdict:
        """What the next file's turn comes to, counted in: `is_kept` is whether what is kept of its text is all there.
        Once a file was left unread, every later one is too (the next call reads on from the first)."""
        if START_SECONDS + (self.found_count + 1) * SECONDS_PER_KEPT_FILE > TIME_BUDGET_SECONDS:
            self.unread_count += 1
            self.is_over = True
            return Verdict.NEVER
        kept_count, new_count = self.kept_count + is_kept, self.new_count + (not is_kept)
        seconds = START_SECONDS + kept_count * SECONDS_PER_KEPT_FILE + new_count * SECONDS_PER_NEW_FILE
        if self.is_full or seconds > TIME_BUDGET_SECONDS:
            self.is_full = True
            self.unread_count += 1
            return Verdict.LATER
        self.kept_count, self.new_count = kept_count, new_count
        return Verdict.READ

    @property
    def read_count(self) -> int:
        return self.kept_count + self.new_count
