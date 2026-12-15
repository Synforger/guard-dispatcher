"""Run a command again after a pause until it succeeds. Used by the steps of action.yml, whose downloads
(apt's index, a release archive) fail now and then for a reason the next minute does not share.

Usage:
  python3 retry.py <command> [<argument> ...]

Prints each failed try and exits with the exit code of the last try when every try failed.
"""

from __future__ import annotations

import subprocess
import sys
import time

# The one place that says how hard a setup step tries: the tries, and the seconds to wait between two.
# A 403 from a release host and an index a mirror did not serve both lasted longer than curl's own
# backoff (1 s doubling, 37 s in all) in the failed runs, so the wait is a fixed half minute.
TRY_COUNT = 5
PAUSE_SECONDS = 30


def run_with_retries(command: list[str]) -> int:
    """Run `command` up to TRY_COUNT times, PAUSE_SECONDS apart, and return the last exit code."""
    exit_code = 1
    for try_number in range(1, TRY_COUNT + 1):
        exit_code = subprocess.run(command, check=False).returncode
        if exit_code == 0:
            return 0
        print(f"::warning::try {try_number} of {TRY_COUNT} failed with exit code {exit_code}: {' '.join(command)}", flush=True)
        if try_number < TRY_COUNT:
            time.sleep(PAUSE_SECONDS)
    return exit_code


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: retry.py <command> [<argument> ...]")
    sys.exit(run_with_retries(sys.argv[1:]))
