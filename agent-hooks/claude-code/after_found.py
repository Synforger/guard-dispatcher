"""What a look after a call found, kept until a conversation is told it.

after_worker.py keeps it (`keep`); handed.py (after a call, and as a conversation stops) and after_settle.py (before a
call that takes something out) hand it over (`telling`). One file a finding under `<marks folder>/behind/found/`,
readable by its owner alone, removed once told. It goes to the conversation whose call was looked at; after that
conversation was replaced, to the next one of the same tab; and, told to none for HANDOVER_S, to a conversation that
works in the same work folder, with the tab that left it named.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import after_queue  # noqa: E402
import private_files  # noqa: E402
import session_folder  # noqa: E402

#: A finding nobody was told of for this long goes to another conversation of the same work folder.
HANDOVER_S = float(os.environ.get("GUARD_LOOK_HANDOVER_S", "3600"))
#: A finding older than this is removed: no conversation of its tab or folder came to take it.
KEPT_S = 7 * 24 * 3600.0
TAB = "PWA_SID"


#: The records a look has to write of what it has told (hand_after.py, handed.py), held until the findings are kept:
#: a look ended half way must find the same again, not take it for told.
_held_back: list[Callable[[], None]] = []


def once_kept(write: Callable[[], None]) -> None:
    """Write a record of what was told, once the findings it stands for are kept (`commit`)."""
    _held_back.append(write)


def commit() -> None:
    """The findings are kept or told: write the records held for them."""
    while _held_back:
        _held_back.pop(0)()


def forget() -> None:
    """The findings were lost with a look that broke: none of its records is written."""
    _held_back.clear()


def keep(session: str, refused: list[str], notes: list[str], variables: dict[str, str]) -> None:
    """Keep what was found for the session, whose call ran with `variables`. Nothing is kept for nothing."""
    if not refused and not notes:
        return
    work = session_folder.followed(variables.get(session_folder.VARIABLE))
    record = {"session": session, "tab": variables.get(TAB), "work": work,
              "refused": refused, "notes": notes, "at": time.time()}
    private_files.write(after_queue.FOUND / f"{time.time_ns():020d}-{os.getpid()}", json.dumps(record))


def any_for(session: str) -> bool:
    """Whether a finding with something to act on waits for this conversation."""
    return any((record := after_queue.read(after_queue.FOUND / name)) is not None and record.get("refused")
               and _whose(record, session, others=True) is not None for name in after_queue.names(after_queue.FOUND))


@contextlib.contextmanager
def telling(session: str, *, only_refused: bool = False, others: bool = True
            ) -> Iterator[tuple[list[str], list[str]]]:
    """(what the agent has to act on, notes) of the findings that go to this conversation, held for it: removed when
    the block ends well, kept when it raises. With `only_refused`, nothing is taken unless one of them has something
    to act on. Without `others`, none left by another conversation in the same folder is taken."""
    held = []
    refused: list[str] = []
    notes: list[str] = []
    try:
        for name in after_queue.names(after_queue.FOUND):
            path = after_queue.FOUND / name
            if (record := after_queue.read(path)) is None:
                continue
            if (whose := _whose(record, session, others=others)) is None:
                if time.time() - record.get("at", 0) > KEPT_S:
                    path.unlink(missing_ok=True)
                continue
            if (opened := after_queue.lock(path)) is None:
                continue
            held.append((path, opened, record, whose))
        if only_refused and not any(record["refused"] for _, _, record, _ in held):
            yield [], []
            for _, opened, _, _ in held:
                os.close(opened)
            held = []
            return
        for _, _, record, whose in held:
            own = whose == "own"
            refused += record["refused"] if own else [_handed_over(text, record, whose) for text in record["refused"]]
            notes += record["notes"] if own else [_handed_over(text, record, whose) for text in record["notes"]]
        yield refused, notes
        for path, _, _, _ in held:
            path.unlink(missing_ok=True)
    finally:
        for _, opened, _, _ in held:
            os.close(opened)


def _whose(record: dict, session: str, *, others: bool) -> str | None:
    """How the finding comes to this conversation: its own, its tab's, or left in its folder; None where it does
    not."""
    if record.get("session") == session:
        return "own"
    if (tab := os.environ.get(TAB)) and record.get("tab") == tab:
        return "tab"
    work = session_folder.folder()    # a record left before its folder was renamed names the old one
    if others and work and time.time() - record.get("at", 0) > HANDOVER_S \
            and session_folder.followed(record.get("work")) == work:
        return "folder"
    return None


def _handed_over(text: str, record: dict, whose: str) -> str:
    """A finding as another conversation is told it: who left it, and no word a list holds (the lines that show a
    hit are those of the conversation that read its way to it)."""
    kept = "\n".join(line for line in text.splitlines() if not line.startswith("    "))
    by = "an earlier conversation of this tab" if whose == "tab" else \
        f"tab {record.get('tab') or 'unknown'}, which was not told"
    return f"(found after a call of {by})\n{kept}"
