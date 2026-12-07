"""Split the test files of a run into N shards of about the same weight, so N CI jobs each run one.

Used by run_bats.py. It touches no file: run_bats.py reads the weights and hands them here. A file weighs its seconds
in `.tooling/repo/test-seconds.txt` (one `<path> <seconds>` line each), or the count of its tests when that file does
not name it. The heaviest file goes first into the lightest shard (longest processing time first), with ties broken
by the path and by the shard's number, so the same files and weights always split the same way.
"""

from __future__ import annotations

import re
from typing import NamedTuple

SHARD_PATTERN = re.compile(r"^(?P<index>\d+)/(?P<count>\d+)$")
SECONDS_LINE = re.compile(r"^(?P<path>\S(?:.*\S)?)\s+(?P<seconds>\d+(?:\.\d+)?)$")
SECONDS_DECIMALS = 1


class ShardError(ValueError):
    """A shard or a weights file this cannot read; its message is the one line to print."""


class Shard(NamedTuple):
    """The shard a job runs: the index-th of count, counted from 1."""

    index: int
    count: int

    def label(self) -> str:
        """The shard as it is written: `k/N`."""
        return f"{self.index}/{self.count}"


def parse_shard(text: str) -> Shard:
    """The shard written as `k/N`, with N one or more and k from 1 to N."""
    match = SHARD_PATTERN.match(text.strip())
    if not match:
        raise ShardError(f"the shard is not `k/N` with whole numbers: {text!r}")
    shard = Shard(int(match["index"]), int(match["count"]))
    if shard.count < 1 or not 1 <= shard.index <= shard.count:
        raise ShardError(f"the shard {shard.label()} needs N of 1 or more and k from 1 to N")
    return shard


def parse_seconds(text: str, source: str) -> dict[str, float]:
    """The seconds of each file named in a weights file; blank lines and `#` lines are skipped."""
    seconds: dict[str, float] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = SECONDS_LINE.match(stripped)
        if not match:
            raise ShardError(f"{source}:{number}: not `<path> <seconds>`: {line!r}")
        seconds[match["path"]] = float(match["seconds"])
    return seconds


def format_seconds(seconds: dict[str, float]) -> str:
    """The text of a weights file: one `<path> <seconds>` line each, sorted by path."""
    return "".join(f"{path} {value:.{SECONDS_DECIMALS}f}\n" for path, value in sorted(seconds.items()))


def split(weights: dict[str, float], count: int) -> list[list[str]]:
    """The files in count shards, each shard's files in the order they were given out (heaviest first)."""
    shards: list[list[str]] = [[] for _ in range(count)]
    loads = [0.0] * count
    for path in sorted(weights, key=lambda name: (-weights[name], name)):
        lightest = min(range(count), key=lambda number: (loads[number], number))
        shards[lightest].append(path)
        loads[lightest] += weights[path]
    return shards
