#!/usr/bin/env python3
"""Count the commands whose verdict changes between two versions of the guard, over the Bash calls of conversation records.

Run by `scripts/new-stops.sh`, by a reviewer of a pull request that tightens the guard. Both versions are exported
from git (new_stops_versions.py); the commands the `--match` patterns pick from the records of the last days
(new_stops_records.py) are judged by the area-guard.py of each (hook_verdicts.py), and the pairs of verdicts are
counted (new_stops_match.py). Nothing is run and nothing is written but the hook's own trial marks, which
sit under a session id of this run in the real folder of marks: the folder is not moved, for the guard
stops a session that moves it.

Before it judges, it writes one line to the standard error (how many commands the patterns picked, and about how long
judging them takes); `--count-only` stops there and judges nothing.

Prints two lines (`records N / commands N / matched N`, then the pairs such as `pass->stop=3`), then one line per command whose
verdict changed: its number, the verdict before and after, and the kind of the reason. Never the command or the
reason, which may carry a word of a boundary; `--show` adds the head of the command, for records outside one.

usage: new-stops.sh <version before> <version after> --match <regex> [--match <regex> ...] [--with <regex>]
                    [--days 14] [--records unmarked|<folder or file>...] [--count-only] [--show] [--repo <repository>]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hook_verdicts  # noqa: E402
import new_stops_match  # noqa: E402
import new_stops_records  # noqa: E402
import new_stops_versions  # noqa: E402

DEFAULT_DAYS = 14.0
USAGE_EXIT = 2
TIMED_OUT = "timeout"


class Judgement(NamedTuple):
    """What one version of the guard said of one command: the verdict as the count writes it, and the kind of its reason."""

    verdict: str
    kind: str


def judge_calls(tree: Path, calls: list[new_stops_records.Call], session: str) -> list[Judgement]:
    """The judgements of the guard in a tree on each call, in order, under one trial session id."""
    hook = hook_verdicts.hook_of(str(tree))
    words = hook_verdicts.reason_words(hook)
    judgements = []
    for call in calls:
        cwd = call.cwd if os.path.isdir(call.cwd) else str(Path.home())
        try:
            verdict, reason, _ = hook_verdicts.verdict_of(hook, cwd, call.command, session=session)
        except subprocess.TimeoutExpired:
            verdict, reason = TIMED_OUT, ""
        judgements.append(Judgement(new_stops_match.stated(verdict), hook_verdicts.kind_of(reason, words)))
    return judgements


def parse(arguments: list[str]) -> argparse.Namespace:
    """The call's arguments."""
    parser = argparse.ArgumentParser(prog="new-stops.sh", description="Count the commands a change of the guard would start to stop.")
    parser.add_argument("before", help="the version (commit, branch or tag) before the change")
    parser.add_argument("after", help="the version after the change")
    parser.add_argument("--match", action="append", required=True, type=new_stops_match.compile_pattern,
                        help="a regular expression; a command it finds is counted (repeat for more: any one)")
    parser.add_argument("--with", dest="required", type=new_stops_match.compile_pattern,
                        help="a regular expression a counted command must find too")
    parser.add_argument("--days", type=float, default=DEFAULT_DAYS, help="count the calls of this many days (default 14)")
    parser.add_argument("--records", nargs="+", default=[new_stops_records.UNMARKED], metavar="unmarked|PATH",
                        help="`unmarked`: the records of the sessions with no mark of an area; or folders and files of records")
    parser.add_argument("--count-only", action="store_true", help="print how many commands the patterns pick and about how long judging takes, then stop without judging")
    parser.add_argument("--show", action="store_true", help="print the head of each changed command, for records outside a boundary")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2], help="the repository the versions are in")
    return parser.parse_args(arguments)


def main(arguments: list[str]) -> int:
    parsed = parse(arguments)
    files = new_stops_records.record_files(parsed.records, parsed.days)
    calls = new_stops_records.distinct_calls(files, parsed.days)
    matched = [call for call in calls if new_stops_match.is_picked(call.command, parsed.match, parsed.required)]
    print(new_stops_match.matched_line(record_count=len(files), command_count=len(calls), matched_count=len(matched)), file=sys.stderr)
    if parsed.count_only:
        return 0
    try:
        with (new_stops_versions.exported_tree(parsed.repo, parsed.before) as before_tree,
              new_stops_versions.exported_tree(parsed.repo, parsed.after) as after_tree):
            run = f"new-stops-{os.getpid()}"
            # One worker per version: each keeps its own trial session, so the marks one command leaves cannot
            # reach the version that is not judging it.
            with ThreadPoolExecutor(max_workers=2) as pool:
                before_future = pool.submit(judge_calls, before_tree, matched, f"{run}-before")
                after_future = pool.submit(judge_calls, after_tree, matched, f"{run}-after")
                before, after = before_future.result(), after_future.result()
    except new_stops_versions.VersionError as error:
        print(f"new-stops: {error}", file=sys.stderr)
        return USAGE_EXIT
    for line in new_stops_match.summary_lines(record_count=len(files), command_count=len(calls), matched_count=len(matched),
                                              pairs=[(was.verdict, now.verdict) for was, now in zip(before, after)]):
        print(line)
    for number, (call, was, now) in enumerate(zip(matched, before, after), start=1):
        if was.verdict != now.verdict:
            kind = new_stops_match.kind_of_change(was.kind, now.kind, now.verdict)
            print(new_stops_match.change_line(number, was.verdict, now.verdict, kind, call.command if parsed.show else None))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
