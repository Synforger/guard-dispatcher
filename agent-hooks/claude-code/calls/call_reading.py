"""What a call runs, read: the code of its file, as the disk holds it and as the command line being judged
writes it (see calls.readings and calls.program_runs)."""

from __future__ import annotations

import functools
from pathlib import Path

from calls import line, readings
from calls.call import Call
from calls.source import Source


class CallReading:
    """The answer of `read`: each part is looked for when it is first asked."""

    def __init__(self, call: Call) -> None:
        self._call = call

    @functools.cached_property
    def file(self) -> Path | None:
        """The one file the code is read from, even where it holds no code (a file that is not there);
        None for no file, and for several fed."""
        return readings.file_named(self._call, line.current())

    @functools.cached_property
    def on_disk(self) -> Source | None:
        """The code as the disk alone holds it, what the command line writes and feeds left out; None when
        the disk holds no such code."""
        return self._source(self._on_disk_reading, written=False)

    @functools.cached_property
    def sources(self) -> tuple[Source, ...]:
        """The code of the file the call runs: the disk's reading, then the one with what the command
        line writes or feeds, where that reads otherwise. None when the call runs no file of code."""
        written = readings.reading_of(self._call, line.current())
        reading = written if written != self._on_disk_reading else None
        found = [self.on_disk, self._source(reading, written=True)]
        return tuple(source for source in found if source is not None)

    @functools.cached_property
    def _on_disk_reading(self) -> readings.Reading | None:
        return readings.reading_of(self._call, None)

    def _source(self, reading: readings.Reading | None, *, written: bool) -> Source | None:
        if reading is None:
            return None
        program, text, arguments = reading
        return Source(program, text, arguments, self.file, written and self.file is not None,
                      self._call.environment)


def read(call: Call) -> CallReading:
    """What the file `call` runs holds, as code; nothing when the call runs no file of code."""
    return CallReading(call)
