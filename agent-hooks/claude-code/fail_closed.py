#!/usr/bin/env python3
"""Run the entry guard so that a guard that cannot judge a call refuses it, unless the call only reads.

Claude Code lets a call run when its hook fails, runs out of time or is not there. So the hook is run
inside this file: when the guard raises, ends half way, takes longer than DEADLINE_S, cannot be
loaded (a file half written) or is gone, the call passes only if read_only.py says it only reads,
and is refused otherwise. A read that passes this way is kept (`<marks folder>/unjudged/`), and the
guard marks the session with what it read inside before it judges the session's next call. The
operator's switch (`agent-off`) still passes every call.

install.sh copies this file and read_only.py out of the clone (`~/.git-hooks/fail-closed/`), so
they stand while the clone is being updated or after it is gone, and the settings entry runs

    fail_closed.py <the hook's file>

with the call on stdin. area-guard.py also runs its own `main` through `run`, for an entry that
names it directly. Standard library and read_only.py only: nothing else of the guard is imported.

Each of the two files ends with COMPLETE_MARK, which tells a whole file from one cut short, even
where the cut file still parses. The settings entry runs this copy only when its last line is the
mark, and the hook itself otherwise; this file uses read_only.py only when that one ends with the
mark and loads, and runs the hook itself otherwise. Keep the mark last.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import signal
import sys
import time
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

#: The last line of this file and of read_only.py. install.sh copies a file only when it ends with
#: it, and spells it into the settings entry.
COMPLETE_MARK = "# fail-closed: complete"

#: The seconds the guard is given for one call. Claude Code gives a command hook 600 s and lets the
#: call run when they are over, so the guard stops itself at nine tenths of them.
DEADLINE_S = 540.0
#: Shortens the deadline (the tests); it never lengthens it.
DEADLINE_VARIABLE = "GUARD_HOOK_DEADLINE_S"
#: How long a missing hook file is waited for: a clone being updated takes a file away and puts it
#: back.
MISSING_WAIT_S = 2.0
MISSING_STEP_S = 0.1
#: What a session id of a command run for another machine starts with (remote_runs.SESSION_PREFIX, spelled again:
#: this file imports nothing of the guard).
RUN_SESSION_PREFIX = "remote-run-"
#: What a refusal says passes meanwhile.
STILL_PASSES = ("calls that only read still pass (Read / Grep / Glob, and a command of ls, cat, grep, git status "
                "and the like)")
#: What a refusal says is refused: a call of a tab, and a command run for another machine (which nothing reads after).
EDIT_REFUSED = f"this call, which changes something or may, is refused while {STILL_PASSES}"
RUN_REFUSED = "a command run for another machine is refused whatever it does, reads too, while the guard cannot judge"


class Deadline(BaseException):
    """The guard's time for this call is over. Not an Exception, so no part of the guard that goes on
    past a failure goes on past this."""


class Unfinished(Exception):
    """The guard ended without an answer: its `main` returned something else than success."""


def run(judge: Callable[[], int], clone: Path) -> int:
    """Judge the call on stdin with `judge` (the guard's `main`, which reads it from stdin and prints a
    refusal), and refuse it here when `judge` cannot. `clone` is the folder a failure is placed in."""
    printed = io.StringIO()
    text = ""
    try:
        text = sys.stdin.read()
        sys.stdin = io.StringIO(text)
        with _deadline(), contextlib.redirect_stdout(printed):
            status = judge()
            if status != 0:
                raise Unfinished(f"the guard ended with {status!r}")
    except BaseException as error:  # noqa: BLE001 — every way of failing would let the call run
        # What the guard had already refused stands as it said it.
        if not printed.getvalue():
            _refuse_unless_read(text, _what_broke(error, clone))
            return 0
    sys.stdout.write(printed.getvalue())
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: fail_closed.py <the entry guard's file>", file=sys.stderr)
        return 2
    hook = Path(argv[0])
    if _reader() is None:
        # This copy cannot tell a read: the hook runs as an entry that names it runs it, in this
        # process's place, with the call still on stdin. A hook that is not there passes the call.
        if _appears(hook):
            os.execv(sys.executable, [sys.executable, str(hook)])
        return 0
    if not _appears(hook):
        _refuse_unless_read(sys.stdin.read(), f"the guard's hook file is missing ({hook}; its install.sh restores it)")
        return 0
    sys.argv = [str(hook)]
    return run(lambda: _load(hook).main(), hook.resolve().parents[2])


def _load(hook: Path) -> object:
    spec = importlib.util.spec_from_file_location("area_guard", hook)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _reader() -> ModuleType | None:
    """read_only.py beside this file, or None when it is not complete or cannot be loaded."""
    try:
        if Path(__file__).with_name("read_only.py").read_text(encoding="utf-8").splitlines()[-1] != COMPLETE_MARK:
            return None
        import read_only
    except Exception:  # noqa: BLE001 — gone, cut short or broken: this file cannot use it
        return None
    return read_only


def _appears(hook: Path) -> bool:
    ends = time.monotonic() + MISSING_WAIT_S
    while not hook.is_file():
        if time.monotonic() >= ends:
            return False
        time.sleep(MISSING_STEP_S)
    return True


def _seconds() -> float:
    try:
        asked = float(os.environ.get(DEADLINE_VARIABLE, ""))
    except ValueError:
        return DEADLINE_S
    return asked if 0 < asked < DEADLINE_S else DEADLINE_S


@contextlib.contextmanager
def _deadline() -> Iterator[None]:
    seconds = _seconds()

    def over(signum: int, frame: object) -> None:
        raise Deadline(f"the guard did not finish within {seconds:g} s")

    before = signal.signal(signal.SIGALRM, over)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def _what_broke(error: BaseException, clone: Path) -> str:
    """The kind of failure and the file and line it happened at. The error's own words are left out:
    they may carry the name of an area to a session that may not read there."""
    kind = str(error) if isinstance(error, Deadline) else f"the guard broke on this call: {type(error).__name__}"
    if isinstance(error, SyntaxError) and error.filename:
        where = (error.filename, error.lineno)
    else:
        cause = error.__cause__ or error
        frames = traceback.extract_tb(cause.__traceback__)
        # The innermost line of the guard's own: where a library raised, the guard's call of it.
        own = [f for f in frames if _inside(f.filename, clone)] or frames
        where = (own[-1].filename, own[-1].lineno) if own else None
    placed = f" at {_shown(where[0], clone)}:{where[1]}" if where else ""
    hint = getattr(error, "hint", "")
    return f"{kind}{placed}{f' ({hint})' if hint else ''}"


def _inside(filename: str, clone: Path) -> bool:
    """Whether a frame is the guard's: a file of the clone other than this one. A frame with no file
    (`<frozen ...>`) would resolve against the folder the hook runs in."""
    if filename.startswith("<"):
        return False
    return Path(filename).resolve().is_relative_to(clone) and Path(filename).name != Path(__file__).name


def _shown(filename: str, clone: Path) -> str:
    path = Path(filename).resolve()
    return str(path.relative_to(clone)) if path.is_relative_to(clone) else str(path)


def _refuse_unless_read(text: str, why: str) -> None:
    run_for_other = False
    try:
        event, reader = json.loads(text), _reader()
        # A command run for another machine marks no session after it, so a read that passed would be unmarked:
        # it is refused as everything else is.
        run_for_other = str(event.get("session_id", "")).startswith(RUN_SESSION_PREFIX)
        if reader is not None and not run_for_other and reader.reads_only(event.get("tool_name"), event.get("tool_input")):
            _keep_for_later(event)
            return
    except Exception:  # noqa: BLE001 — a call that cannot be read is not known to only read, or kept
        pass
    if _switch().exists():
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": f"area-guard: {why}, so {RUN_REFUSED if run_for_other else EDIT_REFUSED}: "
                                    f"tell the operator"}}, ensure_ascii=False))


def passed_reads(session: str) -> Path:
    """The folder of a session's reads that passed unjudged, one file each."""
    return _marks_folder() / "unjudged" / re.sub(r"[^\w-]", "_", session)


def _keep_for_later(event: dict) -> None:
    """Keep a read that passes unjudged. Raises when it cannot be kept: it is refused then, since the
    session could not be marked with it."""
    folder = passed_reads(str(event.get("session_id", "unknown")))
    folder.mkdir(parents=True, exist_ok=True)
    written = folder / f"{time.time_ns()}-{os.getpid()}.part"
    written.write_text(json.dumps(event))
    written.rename(written.with_suffix(".json"))


def _marks_folder() -> Path:
    """Where `_common/guard_places.py` puts the marks (spelled here again, like `_switch`)."""
    named, root = os.environ.get("AREA_GUARD_STATE"), os.environ.get("AGENT_PLATFORM_ROOT")
    if named or not root:
        return Path(named or Path.home() / ".cache/area-guard")
    return Path(root).expanduser() / "state/guard/marks"


def _switch() -> Path:
    """The operator's switch, where `_common/guard_places.py` puts `agent-off` (spelled here again, as
    that file may be what is gone; the tests hold the two to one answer)."""
    flat, root = os.environ.get("GUARD_CONFIG_DIR"), os.environ.get("AGENT_PLATFORM_ROOT")
    if flat or not root:
        return Path(flat or Path.home() / ".config/guard") / "agent-off"
    return Path(root).expanduser() / "config/guard/entry/agent-off"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
# fail-closed: complete
