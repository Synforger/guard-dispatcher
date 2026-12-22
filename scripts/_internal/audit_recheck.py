"""The run `weekly-audit.sh --recheck` looks again at: weekly-audit.sh calls it with the folder of the audit's logs.

A recheck is made of the newest weekly run that reached its last line (a log holds every run of its
day, and a run that stopped half way has no last line). It prints the name of that run's log, then one
repository per line, those the run reported as having findings, in the order the run listed them:

    audit_recheck.py <log folder>     exit 0 and print them, exit 1 and say why when no run has finished

The recheck's own logs (`recheck-*.log`) are not weekly runs and are never read here.
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

from audit_due import RUN_END, RUN_START

#: How a weekly run marks a repository that came out with findings: `--- <repo>: FINDINGS ---`.
FINDINGS_LINE = re.compile(r"^--- (.+): FINDINGS ---$")


def finished_runs(text: str) -> list[tuple[datetime, list[str]]]:
    """Each run of one log that reached its last line: when it started, and the repositories it reported."""
    runs: list[tuple[datetime, list[str]]] = []
    started: datetime | None = None
    reported: list[str] = []
    for line in text.splitlines():
        if match := RUN_START.match(line):
            started, reported = datetime.fromisoformat(f"{match.group(1)}T{match.group(2)}"), []
        elif started is not None and (found := FINDINGS_LINE.match(line)):
            reported.append(found.group(1))
        elif started is not None and RUN_END.match(line):
            runs.append((started, reported))
            started = None
    return runs


def latest_run(folder: Path) -> tuple[str, list[str]] | None:
    """The log's file name and the repositories reported by the newest finished weekly run, or None when none has finished."""
    latest: tuple[datetime, str, list[str]] | None = None
    for log in sorted(folder.glob("weekly-audit-*.log")):
        for started, reported in finished_runs(log.read_text(encoding="utf-8", errors="replace")):
            if latest is None or (started, log.name) >= (latest[0], latest[1]):
                latest = (started, log.name, reported)
    return None if latest is None else (latest[1], latest[2])


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: audit_recheck.py <log folder>", file=sys.stderr)
        return 2
    found = latest_run(Path(argv[0]))
    if found is None:
        print(f"no weekly run has finished in {argv[0]}: there is nothing to look at again", file=sys.stderr)
        return 1
    print(found[0])
    for repo in found[1]:
        print(repo)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
