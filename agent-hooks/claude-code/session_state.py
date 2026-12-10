"""The file that keeps what a session has read inside: `<marks folder>/<session>.json`.

Called by area-guard.py. It holds {"areas": [...], "tabs": {tabId: host}}, and once the guard has
narrowed a search of the session, "narrowed": [{"call", "tool", "argument", "added"}].

Every tool call runs the guard in a process of its own, and several run at once. So a write only
adds: under the folder's lock it reads what the file holds then, adds to that, and puts a new file in
its place. No call undoes what another added, and a reader, which takes no lock, meets the old file
or the new one and never one half written (which would read as a session with no marks).
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
from collections.abc import Iterable, Iterator
from pathlib import Path

LOCK_FILE = ".lock"
#: How many of the searches the guard narrowed a session's file keeps, the newest ones.
NARROWED_KEPT = 100


def load(folder: Path, session: str) -> dict:
    """What the session's file holds; no marks when there is none. A bare list is the older file
    (marks only)."""
    try:
        data = json.loads(_file(folder, session).read_text())
    except (OSError, ValueError):
        data = []
    if isinstance(data, list):
        return {"areas": sorted(data), "tabs": {}}
    state = {"areas": sorted(data.get("areas") or []), "tabs": dict(data.get("tabs") or {})}
    if data.get("narrowed"):
        state["narrowed"] = list(data["narrowed"])
    return state


def add(folder: Path, session: str, *, areas: Iterable[str] = (), tabs: dict | None = None,
        narrowed: Iterable[dict] = ()) -> None:
    """Add marks, the pages browser tabs were opened at, and searches the guard narrowed to the
    session's file. Nothing in it is taken away; a tab opened again is at its new page."""
    folder.mkdir(parents=True, exist_ok=True)
    with _locked(folder):
        state = load(folder, session)
        state["areas"] = sorted(set(state["areas"]) | set(areas))
        state["tabs"].update(tabs or {})
        if searches := list(narrowed):
            state["narrowed"] = [*state.get("narrowed", []), *searches][-NARROWED_KEPT:]
        _replace(_file(folder, session), json.dumps(state))


def _file(folder: Path, session: str) -> Path:
    return folder / f"{session}.json"


@contextlib.contextmanager
def _locked(folder: Path) -> Iterator[None]:
    """One writer at a time. The lock is on a file of its own: a session's file is replaced by each
    write, so a lock on it would not be the next writer's."""
    with (folder / LOCK_FILE).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _replace(path: Path, text: str) -> None:
    written = path.with_name(f".{path.name}.{os.getpid()}")
    written.write_text(text)
    os.replace(written, path)
