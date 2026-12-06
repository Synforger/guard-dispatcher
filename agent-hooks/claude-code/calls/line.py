"""The command line being judged: what it writes and feeds, which every reading of a file it runs adds.

One call of a hook judges one command line (`judging`, from the hook's main). A command line inside it
(a `bash -c` string, a script it runs) is read beside the same writes: a file the line writes and then
runs is read once as the disk holds it and once with what the line writes there.
"""

from __future__ import annotations

import functools

from calls import line_writes


class Line:
    """A command line and the folder it stands in; what it writes is read the first time it is asked."""

    def __init__(self, command: str, here: str) -> None:
        self.command = command
        self.here = here

    @functools.cached_property
    def writes(self) -> line_writes.Writes:
        """What the line writes and feeds, from `here`."""
        return line_writes.of(self.command, self.here)


_judged: Line | None = None


def judging(command: str, here: str) -> None:
    """Judge the command line `command`, which stands in `here`: what it writes and feeds is read with
    the files it runs. One call of a hook judges one command line."""
    global _judged
    _judged = Line(command, here)


def current() -> Line | None:
    """The command line being judged, or None when none is."""
    return _judged
