"""Runs a program as the client's backend runs one: by a process whose parent is the machine's first process, with no claude above it.

A test that runs tier-archive.sh from a session of Claude Code would have a claude above the script and be taken for
that session. This forks twice, so that the program's parent is gone and the first process adopts it, and waits for
the program to finish.

usage: detached.py <file for what the program prints> <file for its exit status> <program> [arguments...]
Both files are written when the program ends; the exit status is the last thing written. Exit 0 when the program ran at
all, 3 when it did not end in WAIT_S seconds.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

#: How long the caller waits for the program to end.
WAIT_S = 120
POLL_S = 0.02
#: The file descriptors kept in the detached process: standard input, output and error.
KEPT_DESCRIPTORS = 3
#: The most descriptors a detached process closes: whatever the test runner handed on above these are not its to keep.
CLOSED_DESCRIPTORS = 256
NOT_ENDED_EXIT = 3


def run_detached(output: Path, status: Path, program: list[str]) -> None:
    """In the grandchild: run the program, print what it printed to `output`, then its exit status to `status`."""
    os.setsid()
    os.closerange(KEPT_DESCRIPTORS, CLOSED_DESCRIPTORS)
    with open(os.devnull, "rb") as nothing:
        done = subprocess.run(program, stdin=nothing, capture_output=True, text=True, check=False)
    output.write_text(done.stdout + done.stderr, encoding="utf-8")
    written = status.with_name(status.name + ".part")
    written.write_text(str(done.returncode), encoding="utf-8")
    os.rename(written, status)


def main(argv: list[str]) -> int:
    output, status, *program = argv
    child = os.fork()
    if child == 0:
        if os.fork() == 0:
            try:
                run_detached(Path(output), Path(status), program)
            finally:
                os._exit(0)
        os._exit(0)
    os.waitpid(child, 0)
    deadline = time.monotonic() + WAIT_S
    while not os.path.exists(status):
        if time.monotonic() > deadline:
            return NOT_ENDED_EXIT
        time.sleep(POLL_S)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
