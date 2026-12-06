"""One running of a program, as a command line spells it: what calls.read is asked about."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Call:
    """A program and the words handed to it, where the command stands when it reaches them."""

    words: tuple[str, ...]      # the program first, past what stands before it (`sudo`, `env`, an assignment)
    cwd: str                    # the folder the command stands in
    fed: tuple[str, ...] = ()   # the files its standard input comes from (`< f`, `cat f |`), when the line names them
    environment: tuple[tuple[str, str], ...] = ()   # the variables the caller gave it (`X=/a bash s.sh`)
