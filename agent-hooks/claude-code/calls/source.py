"""One piece of code a call runs, read as the code it holds: what calls.read answers with."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Source:
    """The code of a file a call runs, with the words the call hands it."""

    program: str                    # the program the readers read the code as (`bash`, `python3`, `node`, ...)
    text: str                       # the code
    arguments: tuple[str, ...]      # the words the call hands the code: those after its file
    file: Path | None               # the file it was read from; None when it came from none or from several
    written_by_command: bool        # the text is what the command line writes there, not what the disk holds
    environment: tuple[tuple[str, str], ...] = ()   # the variables the call was given
    modules: tuple[tuple[str, str], ...] = ()       # the local modules the call imports, by dotted name, with their code
