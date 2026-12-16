"""Which Bash commands a count of new stops takes in, and how it states what two versions of the guard said.

Used by `new_stops.py`. Nothing here reads a file or runs a command, so a test calls it as it is.
"""
from __future__ import annotations

import collections
import re
from collections.abc import Iterable

#: What a judgement says of a refused command, whatever the hook's own word for it is.
STOP = "stop"
HOOK_REFUSAL = "deny"
#: The head of a command that `--show` prints.
SHOWN_CHARACTERS = 80
#: Stands for a refusal whose reason fits no kind.
NO_KIND = "-"
NOTHING_MATCHED = "no command matched"
#: The seconds the judgement of one matched command is reckoned to take, both versions judging side by side.
SECONDS_PER_JUDGEMENT = 0.5
SECONDS_PER_MINUTE = 60


def compile_pattern(text: str) -> re.Pattern[str]:
    """The regular expression a `--match` or `--with` names."""
    return re.compile(text)


def stated(verdict: str) -> str:
    """The verdict as the count writes it: `stop` for the hook's refusal, the hook's own word otherwise."""
    return STOP if verdict == HOOK_REFUSAL else verdict


def is_picked(command: str, matches: list[re.Pattern[str]], required: re.Pattern[str] | None) -> bool:
    """Whether the count takes the command in: one of the `--match` patterns finds it, and so does `--with` when given."""
    return any(pattern.search(command) for pattern in matches) and (required is None or required.search(command) is not None)


def matched_line(*, record_count: int, command_count: int, matched_count: int) -> str:
    """The line that says, before any judging, how many commands the patterns picked and about how long judging them takes."""
    minutes = matched_count * SECONDS_PER_JUDGEMENT / SECONDS_PER_MINUTE
    return f"matched {matched_count} of {command_count} commands in {record_count} records; judging takes about {minutes:.1f} min"


def pair_counts(pairs: Iterable[tuple[str, str]]) -> collections.Counter[tuple[str, str]]:
    """How many commands each pair (verdict before, verdict after) holds."""
    return collections.Counter(pairs)


def summary_lines(*, record_count: int, command_count: int, matched_count: int, pairs: Iterable[tuple[str, str]]) -> list[str]:
    """The two lines the count opens with: what was read, and the pairs of verdicts (`pass->stop=3`)."""
    counts = pair_counts(pairs)
    pair_text = " ".join(f"{before}->{after}={count}" for (before, after), count in sorted(counts.items()))
    return [f"records {record_count} / commands {command_count} / matched {matched_count}", pair_text or NOTHING_MATCHED]


def kind_of_change(before_kind: str, after_kind: str, after_verdict: str) -> str:
    """The kind of the reason of the refusal a change is about: the new version's when it refuses, else the old one's."""
    kind = after_kind if after_verdict == STOP else before_kind
    return kind or NO_KIND


def change_line(number: int, before: str, after: str, kind: str, command: str | None) -> str:
    """One command whose verdict changed: its number, the verdicts, the kind of the reason, and its head when asked."""
    fields = [str(number), before, after, kind]
    if command is not None:
        fields.append(command[:SHOWN_CHARACTERS].replace("\n", " "))
    return "\t".join(fields)
