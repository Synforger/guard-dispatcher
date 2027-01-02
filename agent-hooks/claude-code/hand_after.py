"""What a session's calls left on this machine, looked at after each call, where the guard lets local
writes run (`hand-writes.txt` says `tell`; with `stop`, or no file, this does nothing and area_after.py
looks as before).

area-guard.py calls `expect` before a call with the places it lets the call write; handed.py calls
`note` as every call returns, which keeps what cannot be told later and looks at nothing, and `look` with what it
kept, mostly from a worker apart from the tab (after_worker.py). A look made later leaves to other looks a file
changed after its call that no call of this session changed or made. The look does not rest on the reading of the command: besides those places
it reads the repository the command stands in (and one it `cd`s to) and the session's work folder. A call
that may go on after it returns (run in the background, `&`, `nohup`, `setsid`, a watch) leaves its places with
the session, and every later look reads them too.

Each changed file is held to four things:

- place: the session read inside a boundary, the file is outside what it may write (area-guard's own
  `may_write`), and it is in another boundary or in a repository that publishes outside every boundary.
  Such a file is listed (left_outside.py), words of an area in it or not. The session's own work folder,
  the agents' folders and the settings are never listed.
- names: the word lists of the areas that hold the file; in a repository outside every area, the list
  that repository is committed with. Not the `.git` file of a worktree (area_after.is_worktree_pointer).
- copies: text of the documents of other areas (send-scan.py `judge_handed`), where the session has
  read something that comparison would count.
- secret: key values (scanners/secrets/secret-scan.py), but not where keys are kept by rule, nor in a browser's
  own profile (browser_profiles.py), nor in a file of node_modules or of what uv unpacked in its cache that the
  call changed without naming a place there (installed_files.py).

A folder the command line spells a path of (or the folder of a file it spells), where it is another boundary's, is
looked at too, wherever the word stands: as a script's argument, in the list of a loop, inside a string. A file
that stood before the call there, or in the folder the command stands in where that is such a place, and is gone
after it, is told as removed.

A file git has already at a remote (clean and pushed) is not this session's writing and is left out, and so is a
file of another user that this one may not write, in a folder it may not write either (a log of the system): no
call of the session put it there. So are the record Claude Code keeps of a session (`~/.claude*/projects`) and its
history of what was typed (`~/.claude*/history.jsonl`): the entry guard lets no call write one, and each grows as the
sessions go on, so a look would read it whole again and again. So is the key it keeps for each session that runs
(`~/.claude*/sessions/<process>.<digest>.key`), which another session told to remove it would take from the one it is of.
So is the signature it keeps of the limits and of the settings it was handed
(`~/.claude*/{policy-limits,remote-settings}.json.signature.json`), which it writes anew on its own, while the file
holds that alone.
Of a file the guard did not hand over by its own path (one below a folder it handed over is none), whose it is
goes by when it changed and where the calls then running were: only in another session's call at that place, it is
theirs and left out; in one of theirs there and in one of this session's, it cannot be told, so it is told with a
word that says so and not listed; else it is looked at as this session's. A change that lies in no call of this
session is told with a word that says who changed it cannot be told; where all that leads to the file is a temporary
folder of the machine let write whole (code that makes a file there under a name of its own), it is not told: every
session and every program writes there, and what this one took from there is looked at where it goes.

A file is this session's to remove only where one of its calls made it: it was created during such a call, the
path held no file before (as `expect` saw it, or a commit made earlier), and every change since lies in a call of
the session. Of any other file the session is told to put back what it changed, not to remove it. A program that
replaces a file by renaming another over it gives it a new creation time, so `expect` lists what stands where
the look will read, and not only the places the call names. Where that list says nothing of a file (git
ignores it, or its folder could not be listed), it counts as there, unless the guard named that very path and
no file was at it.

The session is told once of each content of a file, with the path, the lines and the kinds, never a word, a text,
a key or a boundary's name. Nothing is moved.

A file one of the checks could not run over is named and looked at once more after the next call; where a check
cannot run over it then either, it is named once more, and not again until it changes.
"""

from __future__ import annotations

import contextlib
import fnmatch
import functools
import heapq
import importlib.util
import itertools
import json
import math
import os
import re
import sys
import time
import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType, ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import after_found  # noqa: E402
import after_queue  # noqa: E402
import area_after  # noqa: E402
import area_marks  # noqa: E402
import attributes_alone  # noqa: E402
import browser_profiles  # noqa: E402
import call_changes  # noqa: E402
import call_records  # noqa: E402
import escaped_dollars  # noqa: E402
import guard_places  # noqa: E402
import judging_git  # noqa: E402
import hand_writes  # noqa: E402
import installed_files  # noqa: E402
import left_outside  # noqa: E402
import monitor_calls  # noqa: E402
import records as conversation_records  # noqa: E402
import session_folder  # noqa: E402
import session_state  # noqa: E402
import walk_rests  # noqa: E402
from path_forms import compared_names, from_root, holds, holds_below, resolved  # noqa: E402
from shared_checks import SharedChecks, stamps_of  # noqa: E402

HERE = Path(__file__).resolve().parent
SEND_SCAN = HERE.parents[1] / "scanners/destinations/send-scan.py"
SECRET_SCAN = HERE.parents[1] / "scanners/secrets/secret-scan.py"
# The name this look's own stamp, carried files and cut-off records go by; no area is named so.
LOOK = "hand"
CARRIED = "*hand"
# How long the walk and the git calls of the folders the command stands in and the session works in may
# take: they are read after every call that may write, so this is what a plain command pays at most.
BROAD_LIMIT_S = float(os.environ.get("GUARD_HAND_BROAD_LIMIT_S", "0.2"))
# How many files and folders of what an earlier walk left are looked at before the time is asked: however slow the
# machine is, each look then comes further, and the walk ends. The variable shortens it for the tests.
WALK_STEP = int(os.environ.get("GUARD_HAND_WALK_STEP", "500"))
#: A look that goes on with what earlier looks left begins no other group of checks once it has run this long and a
#: sheet of another session waits.
YIELD_S = float(os.environ.get("GUARD_LOOK_RUN_S", "5"))
#: The most groups of checks a look begins, read for the tests alone.
TEST_LOOK_GROUPS = "GUARD_TEST_LOOK_GROUPS"
# How long the walks before a call may take, all together: every call that may write waits for them, and a folder
# cut off costs only that no file below it counts as the call's to remove.
LIST_LIMIT_S = float(os.environ.get("GUARD_HAND_LIST_LIMIT_S", "0.05"))
# How much of the files one run of the checks takes: a check stopped by the time loses all it was given, so what a
# look finishes must be small beside the look (4 s). Key values are the slowest to look for, some 2.4 MB/s.
GROUP_BYTES = int(os.environ.get("GUARD_HAND_GROUP_BYTES", str(2 << 20)))   # the variable makes groups small for the tests
# A file larger than that is begun only with this much of the look's time left. One that has it and is not
# finished never will be: it is told, and not kept for the next look.
LARGE_FILE_SHARE = 0.75
# How much before the start its duration gives a call is taken to have begun, where no `expect` record gives
# the start: the hook after a call starts a little late, the more the machine is loaded.
LEAD_S = 1.0
# A call an `expect` record stands for and no look has taken is running for this long at most: the longest a
# command runs in front is 600 s. A record older than that is of a call that was refused or broken off.
RUNNING_S = 660.0
# What the line of a file says when another session's call ran where it is as it changed, and one of this
# session's did; and of a file changed outside every call of this session.
OTHER_HERE = "another session was working here too"
UNTOLD = "changed outside this session's calls, so who changed it cannot be told"
# What heads the files a call of the session made, which it may remove, and the other files, which it may not.
MADE_HEAD = ("hand-after: files changed during this call that may not stay as and where they are. Remove each, "
             "or move it into the folder of the work it belongs to:")
KEPT_HEAD = ("hand-after: files changed during this call that may not stay as they are, and are not known to be "
             "made by this session. Do not remove them: put back what this session changed in each (from git, or by "
             "undoing the edit), or tell the tab of its folder:")
LISTED_FOOT = ("\nA file told as `[place]` is listed as left outside: it is not committed, handed on or read by "
               "another session until it is removed or moved, or is back to what git holds; where none of these "
               "fits, the guard's own tab takes it off the list (`left_outside.py --clear <path>`).")
REMOVED_HEAD = ("hand-after: files that stood before this call are gone, from where this session may not remove "
                "them. Bring each back (from git, a copy or the trash), or tell the tab of its folder:")
# What follows the name of a check that could not run, for its first and its second time on a file's content.
MOVED_HEAD = ("hand-after: these files changed here could not be looked at: their folder went while this look was made, "
              "and they are not known to be removed, so they are not known to be clean. Tell the guard's tab:")
UNCHECKED_HEAD = ("could not be checked, so these are not known to be clean, and are looked at once more after the "
                  "next call:")
UNCHECKED_AGAIN_HEAD = ("could not be checked again, so these are not known to be clean, and are not looked at again "
                        "until they change:")
SKIPPED_FOLDERS = frozenset({".git", "__pycache__"})
#: Where the system shows what the kernel holds as if it were files: `/proc` and `/sys` of Linux, and `/dev/fd`, where a
#: process sees the files it holds open itself. No call leaves a file there, the times of many are always new, some have
#: no end to read to (the `pagemap` of a process), and what a look would read under `/dev/fd` is its own.
KERNEL_VIEWS = ("/proc", "/sys", "/dev/fd")
#: Set by a worker while it takes the sheets of one session one after another: the folders its looks listed, the
#: states they asked git for and what their checks found in files (shared_checks.py), which the looks after them
#: take. A look takes what was listed, asked or checked after its own call ended. None: every look does its own.
reused: dict[tuple, tuple] | None = None
#: What of `reused` this process put there, for a worker to keep of the process that looked.
added: dict[tuple, tuple] = {}
#: Whether the last look of this process ran out of its time without finishing one file (after_worker.py).
stalled = False
#: The clock a worker sets around a look (look_clock.LookClock), which is told the stages and the counts of it.
#: None, as in every other process: nothing is timed.
clock: object | None = None
#: A folder changed this shortly before it was listed is listed again: a file system that keeps its times coarsely
#: would give a change right after the listing the same time.
SETTLE_S = 0.1
# A command that leaves something running after it returns: a `&` that is no part of `&&` or of a redirection,
# `nohup`, `setsid`. A `&` in a quoted word may match, which only adds places to read.
LEFT_RUNNING = re.compile(r"""(?<![&>|<\\])&(?=\s|$|[;)}"'])|(?:^|[;&|\n(])\s*(?:nohup|setsid)\s""")
# A path a command writes from the root, and how many of a command are looked at.
WHOLE_PATH = re.compile(r"""(?<![\w.~/}*-])/[^\s'"`$;|&<>(){}*?\\]+""")
NAMED_KEPT = 64
# Which folders a walk reads first: those the command names, then the others.
NAMED, OTHERS = 0, 1
# How many places of such calls a session keeps, the newest.
RUNNING_ON_KEPT = 64
CHANGE_OF_FOLDER = re.compile(r"""(?:(?:^|[;&|\n(])\s*(?:cd|pushd)|\bgit\s+-C)\s+("[^"]*"|'[^']*'|[^\s;&|)<>]+)""")
# A line of judge_handed's refusal, for the files it is given under the names `#<number>`. The last one may end with
# where the file belongs (send-scan.py `wrong_place_hint`).
HANDED_LINE = re.compile(r"not sent to #(\d+): it carries (.*), on line ([\d, ]+)(?: and \d+ more)?(?: -- .*)?$")
SHOWN_LINES = 5
KINDS = ("place", "names", "copies", "secret")
# Of the folders a command line spells a path of: how many are looked at, how many are asked about, and how long their
# listing before a call and their walk after it may each take, apart from the other walks.
NAMED_FOLDERS = 4
NAMED_ASKED = 16
NAMED_LIMIT_S = float(os.environ.get("GUARD_HAND_NAMED_LIMIT_S", "0.03"))
# How long one git call may take where no shorter time is given.
GIT_LIMIT_S = 2.0
# A word of a command line or of the code in it, and a quoted path from the root or the home folder, spaces and all.
SPELLED_WORD = re.compile(r"""[^\s'"`;|&()<>=,{}\[\]]+""")
SPELLED_QUOTED = re.compile(r""""((?:~|\$HOME|\$\{HOME\})?/[^"\n]*)"|'(~?/[^'\n]*)'""")
#: A short option a path is glued to (`-o/dir`, `-op/dir`, `-oout/dir`): the path is what follows it.
GLUED_OPTION = re.compile(r"^-(?:[A-Za-z]{1,2}(?=[~/.])|[A-Za-z])")
#: Where the part of a word that the line does not spell begins: a variable, a pattern.
UNSPELLED_PART = re.compile(r"[$*?\[]")


def timed(stage: str) -> contextlib.AbstractContextManager[None]:
    """What runs inside is that stage of the look being timed (`clock`)."""
    return contextlib.nullcontext() if clock is None else clock.stage(stage)


def _counted(name: str, number: int) -> None:
    if clock is not None:
        clock.count(name, number)


def active() -> bool:
    """Whether local writes run and are looked at here (hand_writes.load_mode says `tell`)."""
    return hand_writes.load_mode(guard_places.setting("hand-writes.txt"))[0] == hand_writes.TELL


def expect(session: str, tool_use_id: str | None, places: Iterable[tuple[str | os.PathLike | None, bool]],
           marks: Iterable[str], *, cwd: str | None = None, command: str | None = None,
           before: Iterable[str] = (), outside: Callable[[Path], bool] | None = None) -> None:
    """Keep the places the call is let write, as (path, all below it) pairs, a path of None for a destination that
    could not be read, the areas the session has read inside, this call included, and the files that stand before
    the call where its look will read: the places, `cwd` and the folders `command` changes to from there, and the
    work folder. `before` are the areas the session had read before this call, and `outside` says whether a folder
    is another boundary's to such a session (area-guard's told_outside): the folders `command` spells a path of
    that are, are looked at, and what is gone from them or from `cwd` afterwards is told. What the call itself
    names does not open its removal: that is judged by `before`, as the check before the call judges it."""
    if not active() or os.environ.get(escaped_dollars.AGAIN):    # the first judgement's record stands
        return
    record = _expected_file(session, tool_use_id)
    record.parent.mkdir(parents=True, exist_ok=True)
    # where the call stands, for the looks of other sessions while it runs; what it `cd`s to is not told here
    stands = [*filter(None, [session_folder.folder()])]
    with contextlib.suppress(OSError):
        stands.append(os.getcwd())
    places = [[None if path is None else os.fspath(path), bool(deep)] for path, deep in places]
    # what the call did not make
    standing, unlisted, gone = _standing(session, cwd, command, places)
    spelled, watched = [], []
    if outside is not None and before and isinstance(command, str):
        spelled = _spelled_outside(cwd, command, outside)
        _list_spelled(spelled, standing, unlisted, gone)
        watched = [str(folder) for folder, _ in spelled]
        if cwd and os.path.isdir(cwd) and outside(here := resolved(cwd)) and not holds(here, Path.home()):
            watched.append(str(_repository(here) or here))
    # two lines: a look reads the first of every running call's record, and the second, which may be long, of its own
    record.write_text(json.dumps({"session": session, "places": places, "marks": sorted(marks), "stands": stands})
                      + "\n" + json.dumps({"there": standing, "unlisted": unlisted, "gone": gone,
                                           "before": sorted(before), "watched": watched,
                                           "spelled": [(str(folder), deep) for folder, deep in spelled]}))


def forget(event: dict, session: str) -> None:
    """Remove what `expect` and area-guard kept of the call, once what `note` took of it is where it is not lost."""
    with contextlib.suppress(OSError):
        _expected_file(session, event.get("tool_use_id")).unlink(missing_ok=True)
    area_marks.forget(session, event.get("tool_use_id") or area_marks.UNNAMED_CALL)


def note(event: dict, session: str, *, ended: float | None = None) -> dict | None:
    """What a look at this call needs that is only there as it returns, kept as words and numbers: the places,
    what stood there before, when the call ran (it had ended by `ended`, now when None). None where no look is
    called for. Nothing is walked or judged."""
    return _Look(event, session).note(time.time() if ended is None else ended)


def finds_nothing(files: list[Path], session: str, marks: set[str], deadline: float) -> bool:
    """Whether the checks of a look, made now for a session that has read `marks`, hold none of `files` for anything
    and reach the end of each before `deadline`. A file the session may not read, and one in a folder of what is
    handed to people, is never said to be clean here: a look asks more of those."""
    guard = _guard()
    areas = guard.load_areas()
    judge = _Judge(guard, areas, _Look({}, session)._marks(guard, areas, marks), session)
    if any(holds(root, path) for root in judge.unreadable for path in files) \
            or any(guard.handoff_of(path) is not None for path in files):
        return False
    judge.read_git(files)
    found, left = judge.findings(files, deadline)
    return not (found or left or judge.unchecked or judge.too_large or judge.unfinished)


def look(noted: dict, event: dict, session: str, marks: Iterable[str],
         *, deadline: float = math.inf) -> tuple[list[str], list[str], int]:
    """(what the agent has to act on, notes, how many files were put off) about what a call left on the machine: a
    paragraph for the files to remove and one for the files to put back, and one note. `noted` is what `note` kept
    of the call, `marks` what the session had read as it returned. Files not reached by `deadline` (of
    time.monotonic) are put off to the session's next look, and counted."""
    global stalled
    looked = _Look(event, session, deadline=deadline)
    try:
        said = looked.look(noted, set(marks))
        stalled = looked.stalled
        return said
    except Exception as error:  # noqa: BLE001 -- a look that fails says so and leaves the hook's other checks to run
        after_found.forget()
        return [failed(error)], [], 0


def _places_of(hand: dict) -> set[str]:
    """The paths a look at what `note` kept goes to."""
    return {str(one[0]) for name in ("places", "broad", "running_on", "spelled") for one in hand.get(name, ())} \
        | set(hand.get("named", ()))


def comes_to_more(sheets: list[dict]) -> bool:
    """Whether a look at a later sheet goes somewhere the look at the first, the oldest, does not. Where none does,
    the first looks back the furthest at all their places, and what it checks serves the others."""
    first = _places_of(sheets[0]["hand"])
    return any(_places_of(sheet["hand"]) - first for sheet in sheets[1:])


def check_ahead(sheets: list[dict], *, limit_s: float) -> None:
    """Check in one run of each check the files the calls of these sheets of one session left between them, and keep
    what is found (`reused`) for the looks at the sheets, which say what is said as they do without this. Nothing is
    told, listed or put off here: a file the checks do not reach within `limit_s` of the files being gathered, or one
    the merged places do not come to, is checked by the look at its sheet."""
    hands = [sheet["hand"] for sheet in sheets]
    together = dict(hands[0])
    for name in ("places", "broad", "running_on", "spelled"):
        together[name] = list(dict.fromkeys(tuple(one) for hand in hands for one in hand.get(name, ())))
    # what was removed is told by each look for itself
    together["watched"], together["gone"] = [], []
    for name in ("there", "absent", "unlisted", "named", "marks"):
        together[name] = list(dict.fromkeys(one for hand in hands for one in hand.get(name, ())))
    together["since"] = min(hand["since"] for hand in hands)
    together["began"] = min(hand["began"] for hand in hands)
    together["until"] = max(hand["until"] for hand in hands)
    marks = {mark for sheet in sheets for mark in sheet["marks"]}
    _Look(sheets[0]["event"], sheets[0]["session"]).check(together, marks, limit_s=limit_s)


def failed(error: Exception) -> str:
    return (f"hand-after: the files this call changed could not be looked at ({type(error).__name__}: {error}), "
            f"so they are not known to be clean")


#: area-guard.py as loaded ahead of the looks (`preload`), by a process that makes many.
_loaded: ModuleType | None = None


def preload() -> None:
    """Load what every look takes of area-guard.py, for the processes forked from this one."""
    global _loaded
    _loaded = _guard()
    # reading the areas once brings in what the scan takes, which each child would else build anew; where the
    # areas cannot be read, the look that needs them says so
    with contextlib.suppress(Exception):
        _loaded.load_areas()


def _expected_file(session: str, call: str | None) -> Path:
    return area_marks.STATE / "expected" / re.sub(r"[^\w-]", "_", f"{session}.{call or area_marks.UNNAMED_CALL}")


def _guard() -> ModuleType:
    """area-guard.py, for its judgement of where a session may write and its reading of the areas."""
    if _loaded is not None:
        return _loaded
    spec = importlib.util.spec_from_file_location("area_guard", HERE / "area-guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _repository(path: Path) -> Path | None:
    """The nearest folder at or above `path` that holds a `.git`."""
    return next((folder for folder in (path, *path.parents) if (folder / ".git").exists()), None)


def _broad_folders(cwd: str | None, command: object) -> list[tuple[Path, bool]]:
    """(folder, whether it is the work folder) for the folders read whatever the command said."""
    folders = [(cwd, False)] if cwd else []
    if cwd and isinstance(command, str):
        for word in CHANGE_OF_FOLDER.findall(command):
            folders.append((os.path.join(cwd, os.path.expanduser(os.path.expandvars(word.strip("\"'")))), False))
    if work := session_folder.folder():
        folders.append((work, True))
    kept = {}
    for folder, is_work in folders:
        # os.path: a word of the command that is no name the system takes is no folder, not an error
        if os.path.isdir(path := resolved(folder)):
            kept.setdefault(path, is_work)
    return list(kept.items())


def _is_too_wide(folder: Path) -> bool:
    """Whether a folder that is no repository holds the things of everyone rather than of one work, so that only the
    files right in it are read: home and what is above it, the root of the platform, and a folder of one job right
    below that root (`agents`, `tools`, `state`), where every session and every service writes at any moment."""
    if holds(folder, Path.home()):
        return True
    if (named := guard_places.platform_root()) is None:
        return False
    root = resolved(named)
    return holds(folder, root) or folder.parent == root


def _tops() -> set[Path]:
    """The real paths of the root of the machine and of the folders right below it: `/tmp` of macOS is `/private/tmp`,
    and `/lib` of a Linux may be `/usr/lib`."""
    root = Path("/")
    return {root, *(resolved(folder) for folder in root.iterdir())}


def _all_over(folders: set[Path]) -> set[Path]:
    """The top folders of the machine among `folders` where there is more than one: what a text `/*` in the code a
    call runs comes to, and no one place of the call. The root itself holds every one of them, so it is taken so
    alone too: a text `/` in that code comes to it."""
    tops = folders & _tops() if len(folders) > 1 else set()
    return tops if len(tops) > 1 else folders & {Path("/")}


@functools.cache
def _homes(home: str) -> frozenset[Path]:
    """The home folder as it is spelled and as its links lead."""
    return frozenset({Path(home), resolved(home)})


def _all_below_home(folder: Path, deep: bool) -> bool:
    """Whether a walk of `folder` reads all below the home folder."""
    return deep and any(holds(folder, home) for home in _homes(str(Path.home())))


def _in_kernel_view(path: str) -> bool:
    """Whether the path is one of KERNEL_VIEWS or lies below one."""
    return any(path == view or path.startswith(f"{view}/") for view in KERNEL_VIEWS)


def _no_call_wrote(path: Path, stat: os.stat_result) -> bool:
    """Whether no call of the session can have put the file there: the kernel shows it, or it is a record or the key
    Claude Code keeps of a session, its history of what was typed or the signature of the limits it was handed, or it is
    another user's, and this one may write neither it nor the folder it is in. A call has no `sudo`; in a folder it may
    write, it can have put such a file all the same (one a container wrote through a mount, one moved there)."""
    if _in_kernel_view(str(path)):
        return True
    # asked of every file a walk meets, and most lie in no config folder, where what Claude Code keeps is
    if f"/{conversation_records.CONFIG_OPENING}" in str(path).lower():
        homes = _homes(str(Path.home()))
        if conversation_records.is_own_record(path, homes) or conversation_records.is_input_history(path, homes, as_written=True) \
                or conversation_records.is_session_key(path, homes) \
                or conversation_records.is_limits_signature(path, homes):
            return True
    return stat.st_uid != os.geteuid() and not os.access(path, os.W_OK) and not os.access(path.parent, os.W_OK)


def _task_writer(path: Path, temporary: set[Path]) -> str | None:
    """The conversation whose background command Claude Code writes into the file, as its path says
    (`<temporary root>/claude-<user id>/<project>/<conversation>/tasks/<name>.output`); None for any other file."""
    if path.suffix != ".output" or len(path.parents) < 5:
        return None
    tasks, conversation, _, made_for_user, root = path.parents[:5]
    if tasks.name != "tasks" or made_for_user.name != f"claude-{os.geteuid()}" or root not in temporary:
        return None
    return conversation.name


def _git(folder: Path, *words: str, fed: str | None = None, limit_s: float = GIT_LIMIT_S) -> str | None:
    """What git prints in `folder`, or None when it cannot say. check-ignore's "none of them" is an answer."""
    import subprocess   # loaded where it is used: most calls find no changed file
    try:
        with timed("git"):
            r = judging_git.run(["-c", "core.quotePath=false", *words], folder=folder, input=fed, capture_output=True,
                                text=True, errors="surrogateescape", timeout=limit_s)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 or (words[0] == "check-ignore" and r.returncode == 1) else None


class _CutOff(Exception):
    """A walk ran past its deadline; `left` gives (the files, the folders) it had not reached, listing by name the
    rest of the folder it was in. A caller that keeps nothing of a cut walk does not ask, and pays nothing."""

    def __init__(self, left: Callable[[], tuple[list[walk_rests.Entry], list[walk_rests.Entry]]]
                 = lambda: ([], [])) -> None:
        super().__init__()
        self.left = left


def _marks_place() -> tuple[Path, tuple[int, int] | None]:
    """The folder the guard keeps its marks in now, and which one it is on the disk (None when it is not there). No
    session writes in it, and it holds tens of thousands of files that grow with every call, so no walk goes into it."""
    kept = guard_places.marks_on_disk()
    try:
        stat = os.stat(kept)
    except OSError:
        return kept, None
    return kept, (stat.st_dev, stat.st_ino)


def _files_below(folder: Path, *, deep: bool, deadline: float,
                 moved: Callable[[os.stat_result], float | None] = lambda stat: None,
                 first: Sequence[Path] = (), after: float | None = None, since: float = -math.inf,
                 resumed: Sequence[walk_rests.Entry] | None = None,
                 at_least: int = 0) -> Iterator[tuple[Path, float | None]]:
    """The files in `folder`, and below it with `deep`, each with what `moved` says of the folder it came in. A walk
    of a large folder is cut off, so what a call most likely wrote comes first: the folders below it named in `first`
    with all below them, then of all the folders still to be read the one something was put in or taken from last.
    With `after`, what was listed after that moment serves (`reused`), and of the files listed with their times only
    those that changed since `since` or came in with a folder are given. With `resumed`, the walk goes on with
    those folders (`_CutOff.left`) in place of `folder`. The time is asked once `at_least` entries have been read.
    A folder met on the data volume is walked once, spelled from the root (`_spelled_once`).
    Nothing in the guard's marks folder is given or left for later (`_marks_place`)."""
    kept, own = _marks_place()
    # (NAMED or not, the time it changed, turned round, its path, what `moved` says): the least is read next
    if resumed is None:
        if holds(kept, folder):
            return
        try:
            waiting = [(OTHERS, -math.inf, str(folder), moved(folder.stat()))]
        except OSError:
            return
    else:
        waiting = []
        for path, came in dict((from_root(path), came) for path, came in resumed).items():
            if Path(path).is_relative_to(kept):   # left by a walk made before this one was kept out
                continue
            with contextlib.suppress(OSError):
                stat = os.stat(path, follow_symlinks=False)
                heapq.heappush(waiting, (OTHERS, -stat.st_mtime, path, came or moved(stat)))
    # the folders already waiting or never to: none of them is queued again, nor left for later
    ahead, root_moved = {str(kept)}, waiting[0][3] if resumed is None else None
    read = 0
    for path in first if deep else ():
        with contextlib.suppress(OSError, ValueError):
            between = [path, *path.parents][:len(path.relative_to(folder).parts)]
            if between and not holds(kept, path):
                came = next(filter(None, (moved(at.stat()) for at in between)), None)
                ahead.add(str(path))
                heapq.heappush(waiting, (NAMED, -math.inf, str(path), came or root_moved))
    while waiting:
        rank, _, where, moved_at = heapq.heappop(waiting)
        if _in_kernel_view(where):
            continue
        try:
            listing = _spelled_once(_listing(where, after), folder)
            for entry in listing:
                if read >= at_least and time.monotonic() > deadline:
                    raise _CutOff(functools.partial(_not_reached, itertools.chain([entry], listing), waiting,
                                                    deep=deep, ahead=ahead, moved_at=moved_at, since=since))
                read += 1
                name, path, is_dir, changed_ns = entry
                if is_dir:
                    if deep and name not in SKIPPED_FOLDERS and path not in ahead:
                        stat = os.stat(path, follow_symlinks=False)
                        if (stat.st_dev, stat.st_ino) != own:
                            heapq.heappush(waiting, (rank, -stat.st_mtime, path, moved_at or moved(stat)))
                elif changed_ns is None or moved_at is not None or changed_ns / 1e9 >= since:
                    yield Path(path), moved_at
        except OSError:
            continue


def _spelled_once(listing: Iterable[tuple[str, str, bool, int | None]],
                  top: Path) -> Iterator[tuple[str, str, bool, int | None]]:
    """`listing`, met by a walk of `top`, with each folder of the data volume that stands at the root too spelled
    from the root (path_forms.from_root), and without it where the walk comes to it by that spelling: a folder is
    walked once, and what is found in it is compared as it is spelled everywhere else. What only the volume holds is
    as it was, and so is the walking of a folder the root reaches by a link alone (`/home`), which no walk follows."""
    for name, path, is_dir, changed_ns in listing:
        if is_dir and (short := from_root(path)) != path:
            if holds(top, Path(short)) and not os.path.islink(short):
                continue
            path = short
        yield name, path, is_dir, changed_ns


def _not_reached(entries: Iterable[tuple[str, str, bool, int | None]], waiting: list[tuple], *, deep: bool,
                 ahead: set[str], moved_at: float | None,
                 since: float) -> tuple[list[walk_rests.Entry], list[walk_rests.Entry]]:
    """(the files, the folders) a walk had not reached: `entries` of the folder it was in, and the folders still
    `waiting`. Those the walk would have passed over are left out."""
    files, folders = [], [(path, came) for _, _, path, came in waiting]
    with contextlib.suppress(OSError):
        for name, path, is_dir, changed_ns in entries:
            if is_dir:
                if deep and name not in SKIPPED_FOLDERS and path not in ahead:
                    folders.append((path, moved_at))
            elif changed_ns is None or moved_at is not None or changed_ns / 1e9 >= since:
                files.append((path, moved_at))
    return files, folders


def _listing(where: str, after: float | None) -> Iterable[tuple[str, str, bool, int | None]]:
    """(name, path, whether a folder, when a file last changed in ns) of the folders and files `where` holds. With
    `after` and `reused`, what was listed after that moment serves while the folder's times stand, and what is listed
    here is kept; else the times of the files are not read (None). Raises OSError."""
    if after is None or reused is None:
        return _scanned(where, timed=False)
    stat = os.stat(where)
    times = (stat.st_mtime_ns, stat.st_ctime_ns)
    key = ("listed", where)
    if (kept := reused.get(key)) is not None and kept[1] == times and kept[0] > after:
        return kept[2]
    listed_at = time.time()
    listed = list(_scanned(where, timed=True))
    if max(times) / 1e9 < listed_at - SETTLE_S:
        reused[key] = added[key] = (listed_at, times, listed)
    return listed


def _scanned(where: str, *, timed: bool) -> Iterator[tuple[str, str, bool, int | None]]:
    with os.scandir(where) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                yield entry.name, entry.path, True, None
            elif entry.is_file():
                changed_ns = None   # its time is not known: it is given, and whoever takes it asks
                if timed:
                    # one removed as the folder is read must not end the listing of the others
                    with contextlib.suppress(OSError):
                        changed_ns = call_changes.change_ns(entry.stat())
                yield entry.name, entry.path, False, changed_ns


def _status_after(top: Path, within: Path, after: float | None,
                  limit_s: float = GIT_LIMIT_S) -> list[tuple[str, str]] | None:
    """`_status`, or with `after` and `reused` what git said after that moment, while every file it named that was
    there is there still: one renamed or removed since is asked about again."""
    if after is None or reused is None:
        return _status(top, within, limit_s)
    key = ("status", str(top), str(within))
    if (kept := reused.get(key)) is not None and kept[0] > after \
            and all("D" in letters or os.path.lexists(top / name) for letters, name in kept[1]):
        return kept[1]
    asked_at = time.time()
    if (status := _status(top, within, limit_s)) is not None:
        reused[key] = added[key] = (asked_at, status)
    return status


def _status(top: Path, within: Path, limit_s: float = GIT_LIMIT_S) -> list[tuple[str, str]] | None:
    """(the two letters git gives, the name from `top`) of each file under `within` that is not clean, or None
    where git cannot say."""
    status = _git(top, "status", "--porcelain", "-z", "--untracked-files=all", "--", str(within), limit_s=limit_s)
    if status is None:
        return None
    named, fields = [], iter(status.split("\0"))
    for field in fields:
        if field:
            named.append((field[:2], field[3:]))
            if field[0] in "RC":
                next(fields, None)      # the name a renamed file had
    return named


def _spelled_folders(cwd: str | None, command: str) -> Iterator[tuple[Path, bool]]:
    """(folder, whether all below it) for each path `command` spells that is a folder now, or lies in one."""
    import held_environment     # only a line whose folders are looked for reads it
    texts = (command, *held_environment.spelled_defaults(command))       # what a default spells comes after
    words: list[str] = []
    for text in texts:
        words += [found[1] or found[2] for found in SPELLED_QUOTED.finditer(text)]
        words += [word for word in SPELLED_WORD.findall(text) if "/" in word]
    for word in dict.fromkeys(words):
        word = os.path.expanduser(GLUED_OPTION.sub("", word.replace("${HOME}", "~").replace("$HOME", "~")))
        if unspelled := UNSPELLED_PART.search(word):
            word = os.path.dirname(word[:unspelled.start()] + "_")      # the folder spelled ahead of it
        if not word or not (os.path.isabs(word) or cwd):
            continue
        path = os.path.join(cwd or "", word)
        if os.path.isdir(path):
            yield resolved(path), True
        elif os.path.isdir(os.path.dirname(path)):
            yield resolved(os.path.dirname(path)), False


def _spelled_outside(cwd: str | None, command: str, outside: Callable[[Path], bool]) -> list[tuple[Path, bool]]:
    """The folders `command` spells a path of that are `outside` what the session may write, at most NAMED_FOLDERS of
    the first NAMED_ASKED; the home folder and what holds it are too wide."""
    found: dict[Path, bool] = {}
    asked: set[Path] = set()
    for folder, deep in _spelled_folders(cwd, command):
        if holds(folder, Path.home()):
            continue
        if folder in asked:
            if folder in found:
                found[folder] = found[folder] or deep
            continue
        if len(asked) >= NAMED_ASKED or len(found) >= NAMED_FOLDERS:
            break
        asked.add(folder)
        if outside(folder):
            found[folder] = deep
    return list(found.items())


def _list_spelled(spelled: list[tuple[Path, bool]], files: list[str], unlisted: list[str], gone: list[str]) -> None:
    """Add to the lists of _standing what stands in the folders the command line spells, in NAMED_LIMIT_S, git
    stopped with the rest: a folder not listed in that time counts as unlisted."""
    deadline = time.monotonic() + NAMED_LIMIT_S
    for folder, deep in spelled:
        if (top := _repository(folder)) is not None:
            if (status := _status(top, folder, _left(deadline))) is None:
                unlisted.append(str(folder))
                continue
            files.extend(str(top / name) for letters, name in status if letters[1] != "D" and name[-1] != "/")
            gone.extend(str(top / name) for letters, name in status if "D" in letters)
            continue
        try:
            files.extend([str(path) for path, _ in _files_below(folder, deep=deep, deadline=deadline)])
        except _CutOff:
            unlisted.append(str(folder))


def _left(deadline: float) -> float:
    """The seconds left until `deadline` of `time.monotonic()`, a moment at least: a git call given none is
    stopped at once."""
    return max(deadline - time.monotonic(), 0.001)


def _standing(session: str, cwd: str | None, command: str | None,
              places: list[list]) -> tuple[list[str], list[str], list[str]]:
    """(the files that stand, before the call, where its look will read; the folders that could not be listed; the
    files git already names as deleted there).
    In a repository these are the ones git does not call clean, untracked or added among them: of a clean one a
    commit holds the path, which _held_by_git asks. What git ignores is listed only where the call names it."""
    files: set[str] = set()
    unlisted: list[str] = []
    gone: list[str] = []
    # (folder, whether only what is below it is read, else all of its repository)
    folders = list(_broad_folders(cwd, command))
    named = [(resolved(path), deep) for path, deep in places if path]
    named += _running_on(session, [])
    for place, deep in named:
        if os.path.isdir(place):
            folders.append((place, True))
        elif os.path.isfile(place):
            files.add(str(place))
            if deep:
                folders.append((place.parent, True))
    listed: list[tuple[Path, Path]] = []
    walked: list[tuple[Path, bool]] = []      # (folder, whether what is below it too)
    for folder, narrow in folders:
        if (top := _repository(folder)) is None:
            # as the look walks it
            walked.append((folder, not _is_too_wide(folder)))
        else:
            within = folder if narrow else top
            if any(top == other and holds(done, within) for other, done in listed):
                continue
            listed.append((top, within))
            if (status := _status(top, within)) is None:
                unlisted.append(str(within))
                continue
            files.update(str(top / name) for letters, name in status if letters[1] != "D" and name[-1] != "/")
            gone += [str(top / name) for letters, name in status if "D" in letters]
            walked += [(top / name, True) for _, name in status if name[-1] == "/"]    # a repository nested here
    deadline = time.monotonic() + LIST_LIMIT_S
    for below, deep in walked:
        try:
            found = [str(path) for path, _ in _files_below(below, deep=deep, deadline=deadline)]
        except _CutOff:
            unlisted.append(str(below))     # all below it counts as there, so the names met are not needed
        else:
            files.update(found)
    return sorted(files), unlisted, gone


def _changed_above(path: Path) -> float:
    """When the nearest folder above `path` that is there last changed: what tells when a file that is gone went."""
    for folder in path.parents:
        with contextlib.suppress(OSError):
            if folder.is_dir():
                return folder.stat().st_ctime
    return 0.0


class _Found:
    """One changed file: when it last changed, the moment it came to be where it is (its own change time, or
    that of the folder moved in with it), whether it came with a folder, the place of the guard or the walk
    it was found under, whether the guard handed over its own path as a destination, whether git named it as changed,
    whether an earlier look left it unchecked, and what an earlier walk had left where going on with that found it."""

    def __init__(self, stat: os.stat_result, *, moved_at: float | None = None, named: Path | None = None,
                 handed: bool = False, of_git: bool = False, carried: bool = False,
                 rest: walk_rests.Rest | None = None) -> None:
        self.changed_ns = call_changes.change_ns(stat)
        self.numbers = (stat.st_dev, stat.st_ino)
        self.moved = moved_at is not None
        self.moment = stat.st_ctime if moved_at is None else moved_at
        self.named, self.handed, self.of_git, self.carried = named, handed, of_git, carried
        self.rest = rest


class _Look:
    """One call's look: gather the changed files, judge them, tell."""

    #: Whether the look stopped beginning checks before its time was over, and whether it ran out of its time or
    #: stopped so without finishing one file.
    yielded = stalled = False
    #: What earlier looks had left as this one began: the files carried that it took, each with the change time
    #: kept, and what their walks had not reached. Its records take the place of these alone.
    considered: Mapping[Path, int | None] = MappingProxyType({})
    received: Sequence[walk_rests.Rest] = ()

    #: The folders whose cut walks a later look goes on with, and those let go as too much to keep.
    going_on: frozenset[str] | set[str] = frozenset()
    let_go: Sequence[str] = ()

    def __init__(self, event: dict, session: str, *, deadline: float = math.inf) -> None:
        self.event, self.session = event, session
        # past this the look puts off what it has not reached
        self.deadline = deadline
        self.put_off: set[Path] = set()
        # files a check could not run over for the first time: kept for one more look
        self.once_more: set[Path] = set()
        self.found: dict[Path, _Found] = {}
        self.cut_folders: list[Path] = []
        # what the walks of this look, and of earlier ones, have left for the session's later looks
        self.rests: list[walk_rests.Rest] = []
        # the top folders of the machine, where the guard named several of them at once
        self.all_over: set[Path] = set()
        # when the call began, where an `expect` record says it
        self.expected_at: float | None = None
        # the folders read whatever the command said, where `note` kept them
        self.broad: list[tuple[Path, bool]] | None = None
        # the files that were there before the call, in lower case (a file system without case), and the folders
        # whose files could not be listed then, each of which counts as there
        self.was_there: set[str] = set()
        self.unlisted: list[Path] = []
        # the places the guard named by their own path where no file was
        self.absent: set[str] = set()
        # no file of the guard's marks is looked at, however it is named (`_marks_place`)
        self.marks_place = guard_places.marks_on_disk()
        # for what is told as removed: the files listed before the call as spelled, those git named deleted then,
        # the folders whose removals are told, and what git names as deleted now
        self.stood: list[str] = []
        self.gone_before: set[str] = set()
        self.watched: list[Path] = []
        self.before: set[str] = set()       # the areas the session had read before the call
        self.deleted: list[Path] = []
        # the folders the command line spells a path of, outside what the session may write
        self.spelled: list[tuple[Path, bool]] = []
        self.calls: _Calls | None = None
        # the temporary folders of the machine, and the places that lead to a file which hold none of those whole
        self.temporary: set[Path] = set()
        self.narrower: list[Path] = []
        # (place, whether the guard handed it over) of the session's calls that may still be running
        self.running_on: list[tuple[Path, bool]] = []
        # the folders the command names, kept by `note`: the command itself is not there when the look is made
        self.named: list[Path] = []
        # whether the call writes at a destination the guard could not read
        self.unread_destination = False

    def note(self, ended: float) -> dict | None:
        """What `look` takes of this call (see `note`)."""
        places, marks = self._taken()
        call_records.record(self.event, self.session, marked=True)
        # nothing is looked at for a call that writes nothing, unless the guard named a place
        if not places and call_changes.writes_nothing(self.event):
            return self._note_of_the_left(marks, ended)
        since = call_changes.call_began(self.event, self.session, check=LOOK)
        self._keep_seen([place for place, _, handed in places if handed], ended)
        goes_on = self._goes_on(places)
        running_on = _running_on(self.session, goes_on)
        # a call that goes on writes after it returned, so no end is kept for it
        installed_files.keep_named(self.session, [place for place, _, handed in places if handed], since,
                                   math.inf if goes_on else ended, unread=self.unread_destination)
        return {"places": [[str(place), deep, handed] for place, deep, handed in places], "marks": sorted(marks),
                "there": sorted(self.was_there), "unlisted": [str(path) for path in self.unlisted],
                "absent": sorted(self.absent), "since": since, "until": ended,
                "began": self.expected_at if self.expected_at is not None else call_changes.call_started(self.event),
                "broad": [[str(folder), work] for folder, work in self._broad()],
                "running_on": [[str(place), handed] for place, handed in running_on],
                "named": [str(folder) for folder in self._named()],
                "watched": [str(folder) for folder in self.watched], "before": sorted(self.before),
                "spelled": [[str(folder), deep] for folder, deep in self.spelled],
                "gone": self._gone_at_return(ended), "gone_before": sorted(self.gone_before)}

    def look(self, noted: dict, session_marks: set[str]) -> tuple[list[str], list[str]]:
        """Gather the changed files, judge them, tell."""
        if (collected := self._collect(noted, session_marks)) is None:
            lost = self._lost_told()
            self._keep_rests()
            self._keep_later(set())
            notes = ["hand-after: " + "\n".join(lines)] if (lines := self._let_go_lines()) else []
            return lost + self._dropped_told(), notes, 0
        judge, files, removed = collected
        listed = not left_outside.empty()
        for path in files:
            # where it cannot be told who changed it, its digest alone keeps it from being anyone's own
            if listed and path not in judge.ambiguous:
                left_outside.changed_by(path, self.session)
        findings, left = judge.findings(files, min(self.deadline, time.monotonic() + area_after.CHECK_LIMIT_S),
                                        self._enough(bool(noted.get("goes_on"))))
        judge.keep_clean(files, findings, left)
        findings = self._without_others_runs(findings)
        with timed("told"):
            told = self._told(judge, findings, left)
        if judge.moved_away:
            told.append(_paragraph(MOVED_HEAD, sorted(map(str, judge.moved_away))))
        if lines := [line for path, moment in removed if (line := self._removed_line(judge, path, moment))]:
            told.append(_paragraph(REMOVED_HEAD, lines))
        self._keep_rests()
        later = left | self.put_off
        notes = self._notes(judge)     # first: it says which files a check did not run over (`once_more`)
        told += self._lost_told()
        self._keep_later(later | self.once_more)
        told += self._dropped_told()
        cut = self.yielded or time.monotonic() >= self.deadline
        self.stalled = cut and all(path in later for path in files)
        return told, notes, len(later) if cut else 0

    def _keep_later(self, later: set[Path]) -> None:
        """Keep for a later look the files of `later` beside those carried that this look did not take, once what it
        found is kept: a send of a file it took waits for it until what was found in that file can be told."""
        after_found.once_kept(functools.partial(self._write_later, later))

    def _write_later(self, later: set[Path]) -> None:
        """The write of `_keep_later`, over the list as it is then: another look of the session may have put a file
        off since this one took it."""
        with after_queue.deciding(self.session, anyway=True):
            kept = {path: ns or 0 for path, ns in area_marks.unlooked(self.session, CARRIED).items()
                    if path not in self.considered or self.considered[path] != ns}
            kept.update((path, held.changed_ns) for path, held in self.found.items() if path in later)
            # kept before the list is cut short: a look ended in between would else lose that it was
            if (over := len(kept) - area_marks.UNLOOKED_KEPT) > 0:
                area_marks.note_dropped(self.session, CARRIED, over)
            area_marks.keep_unlooked(self.session, CARRIED, list(kept.items()))

    def _lost_told(self) -> list[str]:
        """The paragraph for the records of earlier looks that are there and do not read: what they held is looked at
        by nobody, so it is said before this look writes over them."""
        lost = [] if area_marks.unlooked_known(self.session, CARRIED) is not None \
            else ["the list of the files they put off does not read"]
        if walk_rests.load_known(self.session) is None:
            lost.append("the record of what their walks had not reached does not read")
        if not lost:
            return []
        return [f"hand-after: the files changed during earlier calls were not all looked at: {', and '.join(lost)}. "
                f"Those files are not looked at until they change, so they are not known to be clean. Tell the "
                f"guard's tab"]

    def _dropped_told(self) -> list[str]:
        """The paragraph for the files put off that were one too many to keep, said once."""
        if not (count := area_marks.dropped(self.session, CARRIED)):
            return []
        after_found.once_kept(functools.partial(area_marks.forget_dropped, self.session, CARRIED))
        return [f"hand-after: the files changed during earlier calls were not all looked at: more files were put off "
                f"than the {area_marks.UNLOOKED_KEPT:,} kept for a later look, and {count:,} of them are not looked "
                f"at until they change, so they are not known to be clean. Tell the guard's tab"]

    def _enough(self, goes_on: bool) -> Callable[[int], bool]:
        """What says, given how many groups of checks were begun, that no other is to be: with `goes_on`, once the
        look has run YIELD_S and a sheet of another session waits."""
        named = os.environ.get(TEST_LOOK_GROUPS, "")
        most = int(named) if named.isdigit() and int(named) else math.inf
        began = time.monotonic()

        def enough(begun: int) -> bool:
            self.yielded = self.yielded or begun >= most or goes_on and time.monotonic() - began >= YIELD_S \
                and after_queue.others_wait(self.session)
            return self.yielded

        return enough

    def check(self, noted: dict, session_marks: set[str], *, limit_s: float) -> None:
        """Gather and judge as `look` does, for what the checks leave in `reused` alone; the checks have `limit_s`."""
        if (collected := self._collect(noted, session_marks)) is not None:
            judge, files, _ = collected
            judge.findings(files, time.monotonic() + limit_s)

    def _collect(self, noted: dict,
                 session_marks: set[str]) -> tuple[_Judge, list[Path], list[tuple[Path, float]]] | None:
        """(the judge, the files to judge, the files gone) of the call `noted` tells of, or None where nothing was
        changed or removed."""
        places = [(Path(place), deep, handed) for place, deep, handed in noted["places"]]
        self.since, self.until, self.began = noted["since"], noted["until"], noted["began"]
        self.was_there, self.absent = set(noted["there"]), set(noted["absent"])
        self.unlisted = [Path(path) for path in noted["unlisted"]]
        self.broad = [(Path(folder), work) for folder, work in noted["broad"]]
        self.running_on = [(Path(place), handed) for place, handed in noted["running_on"]]
        # a sheet kept before a guard that names these has none
        self.named = [Path(folder) for folder in noted.get("named", ())]
        self.watched = [Path(folder) for folder in noted.get("watched", ())]
        self.before, self.gone_before = set(noted.get("before", ())), set(noted.get("gone_before", ()))
        self.spelled = [(Path(folder), deep) for folder, deep in noted.get("spelled", ())]
        # a sheet that goes on takes what earlier looks left and nothing else; while one waits, no other takes its files
        if noted.get("goes_on"):
            self._take_left(carried=True)
            removed = []
        else:
            self._gather(places)
            removed = self._removed(noted)
        if not self.found and not self.cut_folders and not removed:
            return None
        guard = _guard()
        areas = guard.load_areas()
        kept = set(noted["marks"]) | session_marks
        # a sheet that goes on also looks at what later calls left, which may have read more than its own call: the
        # marks only grow, so those the session holds now are all of theirs
        if noted.get("goes_on"):
            held = session_state.areas_now(guard_places.marks_folder(), self.session)
            kept |= {name for name, _ in areas} if held is None else set(held)
        judge = _Judge(guard, areas, self._marks(guard, areas, kept), self.session)
        judge.ended = self.until
        self.temporary = guard.temporary_roots()
        led = {place for place, *_ in [*places, *self.broad, *self.spelled, *self.running_on]} | set(self.named)
        self.narrower = [place for place in led if not any(holds(place, root) for root in self.temporary)]
        _counted("found", len(self.found))
        _counted("carried", sum(held.carried or held.rest is not None for held in self.found.values()))
        kept = self._kept(judge)
        judge.numbers = {path: self.found[path].numbers for path in kept}
        judge.no_key_sought = installed_files.passed_over(self.session,
                                                          {path: self.found[path].moment for path in kept})
        return judge, kept, removed

    def _keep_rests(self) -> None:
        """Keep what the walks of this look left, once what it found is kept: a look ended half way walks it again."""
        rests, self.let_go = walk_rests.within_bounds(walk_rests.merged(self.rests))
        self.going_on = {rest.folder for rest in rests}
        after_found.once_kept(functools.partial(walk_rests.save, self.session, rests, self.received))

    def _let_go_lines(self) -> list[str]:
        """What is said of the walks that are not gone on with for being too much to keep; said each time, as it is
        what was not looked at and will not be."""
        return [f"too much is left to look at under {folder}, so it is let go; files changed there may not have been "
                f"seen." for folder in self.let_go]

    def _note_of_the_left(self, marks: set[str], ended: float) -> dict | None:
        """What `look` takes of a call nothing is looked at for, where an earlier look left something: it goes on
        with that alone. None where nothing is left."""
        # a list that does not read is something left too: the look is what says so
        if not (walk_rests.kept(self.session) or area_marks.unlooked_known(self.session, CARRIED) != {}):
            return None
        none = ("places", "there", "unlisted", "absent", "broad", "running_on", "named", "watched", "before",
                "spelled", "gone", "gone_before")
        return {**{name: [] for name in none}, "marks": sorted(marks), "since": ended, "until": ended, "began": ended}

    def _gone_at_return(self, ended: float) -> list[tuple[str, float]]:
        """(file, when its folder last changed) for each file that stood before the call in a folder whose removals are
        told and is gone as the call returns: one listed then, or a clean one git now names as deleted. A look made
        later cannot tell this from what a later call took away."""
        if not self.watched:
            return []
        gone = [path for path in self.stood
                if not os.path.lexists(path) and any(holds(folder, Path(path)) for folder in self.watched)]
        deadline = time.monotonic() + NAMED_LIMIT_S
        for folder in self.watched:
            # where the listing before the call was cut off, what was gone already is not known
            if any(holds(cut, folder) for cut in self.unlisted) or (top := _repository(folder)) is None:
                continue
            gone += [path for letters, name in _status(top, folder, _left(deadline)) or ()
                     if "D" in letters and (path := str(top / name)) not in self.gone_before]
        return [(path, min(_changed_above(Path(path)), ended)) for path in dict.fromkeys(gone)]

    def _removed(self, noted: dict) -> list[tuple[Path, float]]:
        """(file, when it went) for each file told as removed: those gone as the call returned, and those git names as
        deleted since. Of the latter, one that went after the call, in no call of this session, is not this look's."""
        gone = {Path(path): moment for path, moment in noted.get("gone", ())}
        for path in self.deleted:
            if str(path) not in self.gone_before and path not in gone:
                gone[path] = _changed_above(path)
        return [(path, moment) for path, moment in gone.items() if path.name != ".DS_Store"
                and not SKIPPED_FOLDERS & set(path.parts[:-1]) and any(holds(folder, path) for folder in self.watched)]

    def _removed_line(self, judge: _Judge, path: Path, moment: float) -> str | None:
        """The line that tells of a file that is gone, where the session, which read inside a boundary, may not remove
        it: another boundary's, or a public repository's. None for one it left there itself, and for one that went
        while only another session's call was there; where both sessions' calls were, the line says so."""
        boundary = judge.boundary_of(path)
        other = self.calls.in_other(path, moment, boundary)
        own = self.calls.in_own(moment)
        if (other or moment > self.until) and not own \
                or guard_places.in_own_folder(path) or left_outside.own(path, self.session):
            return None
        top = _repository(next(folder for folder in path.parents if folder.is_dir()))
        owners = judge.guard.area_roles.innermost(path, judge.areas)
        outward = bool(top) and not owners and judge.guard.publishes_outside(top, judge.areas)
        if not (owners or outward) or judge.guard.may_remove(path, self.before, judge.areas) \
                or judge._may_stay(path, top):
            return None
        return f"[removed] {path}" + (f" ({OTHER_HERE})" if other else "")

    def _taken(self) -> tuple[list[tuple[Path, bool, bool]], set[str]]:
        """(the places to look at, the marks `expect` kept for this call). A place is (path, all below it,
        whether it was handed over as a destination): those `expect` kept and, of the marks area-guard left
        for area_after.py, which this look stands in for, the files the command names (handed over) and the
        folders to walk (not: they are wide)."""
        record = _expected_file(self.session, self.event.get("tool_use_id"))
        places, marks = [], set()
        try:
            began = record.stat().st_mtime
            kept = {}
            for line in filter(None, record.read_text().split("\n")):
                kept.update(json.loads(line))
            places = [(resolved(path), deep, True) for path, deep in kept["places"] if path]
            self.unread_destination = any(path is None for path, _ in kept["places"])
            marks = set(kept["marks"])
            self.expected_at = began
            # spelled as the look spells them already, and too many to resolve one by one
            self.was_there = {path.casefold() for path in kept.get("there", ())}
            self.unlisted = [Path(path) for path in kept.get("unlisted", ())]
            self.stood = list(kept.get("there", ()))
            self.gone_before = set(kept.get("gone", ()))
            self.watched = [Path(path) for path in kept.get("watched", ())]
            self.before = set(kept.get("before", ()))
            self.spelled = [(Path(path), deep) for path, deep in kept.get("spelled", ())]
            self.absent = {str(path).casefold() for path, _, _ in places} - self.was_there
        except (OSError, ValueError, KeyError, TypeError):
            pass
        for mark in area_marks.left(self.session, self.event.get("tool_use_id") or area_marks.UNNAMED_CALL):
            places += [*((path, deep, False) for path, deep in mark.walks),
                       *((path, False, True) for path in mark.named)]
        return places, marks

    def _keep_seen(self, handed: list[Path], ended: float) -> None:
        """Keep when this call ran and at which places, for the looks of other sessions and the later ones of
        this session."""
        duration_ms = self.event.get("duration_ms")
        timed = isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool)
        # with no duration the call is taken as long as the look takes it: its own writing must not pass for others'
        starts = [ended - duration_ms / 1000 - LEAD_S if timed else call_changes.call_started(self.event)]
        starts += [self.expected_at] if self.expected_at is not None else []
        places = _stood_at([*(folder for folder, _ in self._broad()), *handed])
        call_records.record_seen(self.session, min(starts), ended, places)

    def _goes_on(self, places: list[tuple[Path, bool, bool]]) -> list[tuple[str, bool]]:
        """The places of this call to keep for the later looks, or none where it ends as it returns: what the
        guard named, and the folders read for it (the whole repository, but of the work folder that alone)."""
        given = self.event.get("tool_input") or {}
        command = given.get("command")
        if not (self.event.get("tool_name") == monitor_calls.TOOL or given.get("run_in_background")
                or isinstance(command, str) and LEFT_RUNNING.search(command)):
            return []
        stood = [(folder if work else _repository(folder) or folder, False) for folder, work in self._broad()]
        stood += [(folder, False) for folder, _ in self.spelled]
        # what `/*` came to is not kept: every later look of the session would read each of them again
        all_over = _all_over({place for place, deep, _ in places if deep})
        named = [(place, handed) for place, _, handed in places if place not in all_over]
        return [(str(place), handed) for place, handed in [*named, *stood]]

    def _gather(self, places: list[tuple[Path, bool, bool]]) -> None:
        """Fill `found`: the guard's places first, then the folders the command stands in and the session
        works in, the places of the calls that may still be running, and what earlier looks left."""
        # A text `/*` in the code a call runs is read as a place, and comes to every top folder of the machine: no
        # look reads those through, so they wait behind the other places and have only the time of the broad ones.
        self.all_over = _all_over({place for place, deep, _ in places if deep})
        self._look_at([place for place in places if place[0] not in self.all_over], area_after.WALK_LIMIT_S)
        self._look_at([place for place in places if place[0] in self.all_over], BROAD_LIMIT_S)
        deadline = time.monotonic() + BROAD_LIMIT_S
        for folder, work in self._broad():
            self._read_folder(folder, whole=not work, deadline=deadline, after=self.until)
        deadline = time.monotonic() + NAMED_LIMIT_S
        for folder, deep in self.spelled:
            if (top := _repository(folder)) is not None:
                self._from_git(top, folder, deadline, self.until, until=deadline)
            elif folder.is_dir():
                self._walk(folder, deep=deep, deadline=deadline, named=folder, after=self.until)
        deadline = time.monotonic() + BROAD_LIMIT_S
        for place, handed in self.running_on:
            if place.is_file():
                self._add(place, named=place if handed else None)
            elif place.is_dir():
                # what still runs there writes on, which what was listed before this look does not show
                self._read_folder(place, whole=False, deadline=deadline, after=None)
        self._take_left(carried=not after_queue.goes_on(self.session))

    def _take_left(self, *, carried: bool) -> None:
        """Add to `found` what earlier looks left: what their walks did not reach and, with `carried`, the files they
        put off."""
        deadline = time.monotonic() + area_after.WALK_LIMIT_S
        rests = walk_rests.load(self.session)
        # copied before they are gone on with: what another look keeps meanwhile is told apart by these
        self.received = [rest._replace(spans=list(rest.spans), files=list(rest.files), folders=list(rest.folders))
                         for rest in rests]
        for rest in rests:
            if (left := self._go_on(rest, deadline)) is not None:
                self.rests.append(left)
        put_off = area_marks.unlooked(self.session, CARRIED) if carried else {}
        self.considered = put_off
        for path, kept_ns in put_off.items():
            with contextlib.suppress(OSError):
                if path not in self.found:
                    if not _no_call_wrote(path, stat := path.stat()):
                        self.found[path] = _Found(stat, carried=True)
                elif kept_ns is not None:
                    self.found[path].carried = True

    def _go_on(self, rest: walk_rests.Rest, deadline: float) -> walk_rests.Rest | None:
        """Look at what an earlier walk left, until `deadline` but WALK_STEP entries at the least, so that it comes to
        an end however slow the machine is; what is left still, or None."""
        with timed("walk"):
            return self._go_on_walking(rest, deadline)

    def _go_on_walking(self, rest: walk_rests.Rest, deadline: float) -> walk_rests.Rest | None:
        folder = Path(rest.folder)
        named = folder if rest.named else None
        looked = 0
        while looked < len(rest.files) and (looked < WALK_STEP or time.monotonic() <= deadline):
            path, moved_at = rest.files[looked]
            self._add(Path(from_root(path)), moved_at=moved_at, named=named, rest=rest,
                      wide=_all_below_home(folder, rest.deep))
            looked += 1
        if files := rest.files[looked:]:
            return rest._replace(files=files)
        if not rest.folders:
            return None
        wide = _all_below_home(folder, rest.deep)
        try:
            for path, moved_at in _files_below(folder, deep=rest.deep, deadline=deadline, since=rest.since,
                                               moved=functools.partial(self._moved, since=rest.since),
                                               resumed=rest.folders, at_least=max(WALK_STEP - looked, 1)):
                self._add(path, moved_at=moved_at, named=named, rest=rest, wide=wide)
        except _CutOff as cut:
            files, folders = cut.left()
            return rest._replace(files=files, folders=folders)
        return None

    def _look_at(self, places: list[tuple[Path, bool, bool]], limit_s: float) -> None:
        """Look at places the guard named, for `limit_s` all together."""
        deadline = time.monotonic() + limit_s
        for place, deep, handed in places:
            if place.is_file():
                self._add(place, named=place, handed=handed)
                if deep:
                    self._walk(place.parent, deep=False, deadline=deadline, named=place.parent,
                               after=self.until)
            elif place.is_dir():
                # a folder handed over says nothing of whose a file below it is
                self._walk(place, deep=deep, deadline=deadline, named=place, after=self.until)

    def _read_folder(self, folder: Path, *, whole: bool, deadline: float, after: float | None) -> None:
        """Look into a folder the guard did not hand over: as git names the changes where it is in a repository
        (with `whole`, those of all the repository), else by walking it."""
        if (top := _repository(folder)) is not None:
            self._from_git(top, top if whole else folder, deadline, after)
        else:
            self._walk(folder, deep=not _is_too_wide(folder), deadline=deadline, after=after)

    def _broad(self) -> list[tuple[Path, bool]]:
        """The folders read whatever the command said (`_broad_folders`)."""
        if self.broad is not None:
            return self.broad
        return _broad_folders(self.event.get("cwd"), (self.event.get("tool_input") or {}).get("command"))

    def _moved(self, stat: os.stat_result, *, since: float | None = None) -> float | None:
        """When a folder was renamed into place since `since`, this call's where not given (its own change time is
        new and what it holds was not touched), else None."""
        since = self.since if since is None else since
        return stat.st_ctime if stat.st_ctime >= since > stat.st_mtime else None

    def _add(self, path: Path, *, moved_at: float | None = None, named: Path | None = None,
             handed: bool = False, of_git: bool = False, rest: walk_rests.Rest | None = None,
             wide: bool = False) -> None:
        """Take the file into `found` where it changed since this call began, or with `rest` since the earliest of
        the calls whose walks left it. With `wide`, met by a walk of all below home, one whose attributes alone moved
        is left (attributes_alone.py), unless it came with a folder, lies right in home or lies right in a folder the
        command names."""
        if path.is_relative_to(self.marks_place):
            return
        try:
            stat = path.stat()
        except OSError:
            return
        since = self.since if rest is None else rest.since
        changed = call_changes.change_ns(stat) / 1e9 >= since
        # asked of a changed file alone: a walk hands over every file, and the rest costs a stat or two
        if wide and changed and moved_at is None and path.parent not in self.named and path.parent not in _homes(str(Path.home())) \
                and attributes_alone.moved_alone(path, stat, since):
            return
        if path.name != ".DS_Store" and (moved_at is not None or changed) and not _no_call_wrote(path, stat):
            held = self.found.setdefault(path, _Found(stat, moved_at=moved_at, named=named, rest=rest))
            held.named = held.named or named
            held.handed = held.handed or handed
            held.of_git = held.of_git or of_git

    def _walk(self, folder: Path, *, deep: bool, deadline: float, named: Path | None = None,
              after: float | None) -> None:
        wide = _all_below_home(folder, deep)
        try:
            with timed("walk"):
                for path, moved_at in _files_below(folder, deep=deep, deadline=deadline, moved=self._moved,
                                                   first=self._named_below(folder) if deep else (),
                                                   after=after, since=self.since):
                    self._add(path, moved_at=moved_at, named=named, wide=wide)
        except _CutOff as cut:
            self.cut_folders.append(folder)
            # what `/*` came to is named and let go: it is the whole machine
            if folder not in self.all_over:
                files, folders = cut.left()
                spans = [(self.since, self.until)]
                self.rests.append(walk_rests.Rest(str(folder), deep, named is not None, spans, files, folders))

    def _named(self) -> list[Path]:
        """The folders the command names by their whole path, or that hold a file it names so."""
        command = (self.event.get("tool_input") or {}).get("command")
        words = WHOLE_PATH.findall(command)[:NAMED_KEPT] if isinstance(command, str) else ()
        named = dict.fromkeys(resolved(word) for word in words)
        folders = dict.fromkeys(path if path.is_dir() else path.parent for path in named)
        return [path for path in folders if path.is_dir()]

    def _named_below(self, folder: Path) -> list[Path]:
        """Those of the folders the command names that lie below `folder`, without one inside another, which is
        walked with it."""
        below = [path for path in self.named if holds_below(folder, path)]
        return [path for path in below if not any(holds_below(other, path) for other in below)]

    def _from_git(self, top: Path, within: Path, deadline: float, after: float | None, *,
                  until: float | None = None) -> None:
        """The changed files of a repository under `within`, as git names them: not clean, or committed
        in the window and at no remote. What git ignores is not named; the guard's places hold that. With `until`,
        git is stopped there, and the folder counts as cut off."""
        scope = ["--", str(within)]
        status = _status_after(top, within, after, GIT_LIMIT_S if until is None else _left(until))
        committed = _git(top, "log", "--branches", "HEAD", "--not", "--remotes", f"--since=@{int(self.since) - 1}",
                         "--name-only", "-z", "--pretty=format:", *scope,
                         limit_s=GIT_LIMIT_S if until is None else _left(until))
        if status is None:
            self.cut_folders.append(within)
            return
        names = [name for _, name in status]
        names += [name.lstrip("\n") for name in (committed or "").split("\0")]
        self.deleted += [top / name for letters, name in status if "D" in letters and not os.path.lexists(top / name)]
        self.deleted += [top / name for name in (each.lstrip("\n") for each in (committed or "").split("\0"))
                         if name and not os.path.lexists(top / name)]
        moved_folders: dict[Path, float | None] = {}
        for name in filter(None, names):
            path = top / name
            if name.endswith("/"):                      # a repository nested in this one
                self._walk(path, deep=True, deadline=deadline, after=after)
                continue
            if SKIPPED_FOLDERS & set(Path(name).parts[:-1]):
                continue
            moved_at = None
            for folder in path.parents:
                if folder == top or moved_at is not None:
                    break
                if folder not in moved_folders:
                    try:
                        moved_folders[folder] = self._moved(folder.stat())
                    except OSError:
                        moved_folders[folder] = None
                moved_at = moved_folders[folder]
            self._add(path, moved_at=moved_at, of_git=True)

    def _marks(self, guard: ModuleType, areas: list, kept: set[str]) -> set[str]:
        """What the session had read inside as the call returned: what the guard handed over and kept for it
        (`kept`), and its parent's."""
        marks = set(guard.under_names_now(sorted(kept)))
        if areas:
            child = guard.children.registry.registration_of(os.environ.get("PWA_SID"))
            marks = set(guard.children.registry.held_marks(child, marks))
        return marks - {guard.EXEMPT, guard.NO_AREA}

    def _kept(self, judge: _Judge) -> list[Path]:
        """The files to judge: those git does not already hold at a remote, that were not only another
        session's call's to write, and, inside a folder of an area the session may not read, only those under a place the
        guard named there. Named files first, the newest first."""
        # what an earlier look of this run judged and found nothing in is not judged again
        clean = judge.clean_before(self.found)
        # what git named is neither ignored nor held clean at a remote
        judge.read_git([path for path, found in self.found.items() if not found.of_git and path not in clean])
        records = call_records.load(self.session, since=self.since)
        during_other = {}
        kept = []
        # read back to the oldest moment asked: a file an earlier look left changed before this window
        self.calls = _Calls(self.session, min((held.moment for held in self.found.values()), default=self.since),
                            self.began, self.event.get("transcript_path"))
        # what the guard itself keeps is no session's writing
        kept_by_guard = [guard_places.marks_on_disk(), resolved(guard_places.word_tables_folder())]
        calls_of = functools.cache(call_records.calls_of)
        for path, found in self.found.items():
            if path in clean:
                continue
            own, ran = self.calls.in_own(found.moment), self.calls.ran(found.moment)
            # asked before a file is put off: a file kept from an earlier look has passed these, by that look
            if not (own or ran or found.carried) and self._only_in_temporary(path, found.rest):
                continue
            if not found.handed and self._of_another_conversation(path, calls_of):
                continue
            if found.rest is not None and not own and not self._of_the_cut_calls(path, found):
                continue
            if time.monotonic() >= self.deadline:
                self.put_off.add(path)
                continue
            if judge.at_remote(path) or any(holds(folder, path) for folder in kept_by_guard):
                continue
            if any(holds(root, path) and not (found.named and holds(root, found.named))
                   for root in judge.unreadable):
                continue
            boundary = judge.boundary_of(path)
            # changed after the call looked at, by no call of this session: the look of whoever did takes it up
            if found.moment > self.until \
                    and not (found.handed or found.carried or found.rest or own or self._made_then(path)):
                continue
            if not found.handed:
                other = self.calls.in_other(path, found.moment, boundary)
                if other and not own:
                    continue
                if other:
                    judge.ambiguous.add(path)
            elif not found.carried and not found.moved:
                if boundary not in during_other:
                    during_other[boundary] = records.during_other_in(boundary)
                if during_other[boundary](path):
                    continue
            if not ran:
                judge.untold.add(path)
            kept.append(path)
        return sorted(kept, key=lambda path: (self.found[path].named != path, -self.found[path].changed_ns))

    def _only_in_temporary(self, path: Path, rest: walk_rests.Rest | None) -> bool:
        """Whether all that leads this look to the file is a temporary folder of the machine, whole. A walk gone on
        with (`rest`) leads to it from the folder it was of."""
        places = self.narrower
        if rest is not None and not any(holds(Path(rest.folder), root) for root in self.temporary):
            places = [*places, Path(rest.folder)]
        return any(holds(root, path) for root in self.temporary) \
            and not any(holds(place, path) for place in places)

    def _of_another_conversation(self, path: Path, calls_of: Callable[[str], call_changes.Within]) -> bool:
        """Whether the file is the output of another conversation's background command: it lies in that one's folder
        for them, and was made during one of its calls and no call of this session. Where either cannot be told, it
        is not."""
        writer = _task_writer(path, self.temporary)
        if writer is None or writer == self.session or (born := left_outside.born(path)) is None:
            return False
        return calls_of(writer)(born) and not (self.calls.ran(born) or calls_of(self.session)(born))

    def _without_others_runs(self, findings: dict[Path, dict[str, list[int]]]) -> dict[Path, dict[str, list[int]]]:
        """`findings` but for the files that only a temporary folder led to in the folder of another conversation's bats
        run and in none of this one's. A file the guard handed over is not one of them: it leads to itself. The
        processes are asked only where there is such a finding."""
        asked = [path for path in findings if self._only_in_temporary(path, self.found[path].rest)]
        if not asked:
            return findings
        import bats_runs   # loaded where it is used: most calls find nothing
        others, own = bats_runs.runs_of(self.session)
        others = {run for run in others if not any(holds(run, root) for root in self.temporary)}
        theirs = {path for path in asked
                  if any(holds(run, path) for run in others) and not any(holds(run, path) for run in own)}
        return {path: kinds for path, kinds in findings.items() if path not in theirs}

    def _of_the_cut_calls(self, path: Path, found: _Found) -> bool:
        """Whether a file a walk went on to changed, or was made, during a call whose walk was cut off. What changed
        it later, in no call of this session, is not what that walk was looking for."""
        born = left_outside.born(path)
        return found.rest.covers(found.moment) or born is not None and found.rest.covers(born)

    def _told(self, judge: _Judge, findings: dict[Path, dict[str, list[int]]], left: set[Path]) -> list[str]:
        """The paragraphs for the files with something not told before of their content, those a call of the
        session made apart from the others; `place` files are listed whether told or not."""
        born_here = {path: when for path in findings if (when := self._born_here(judge, path)) is not None}
        was_there = {path for path in findings if str(path).casefold() in self.was_there}
        # of these the list taken before the call says nothing where git ignores them or it was cut off
        unseen = {path for path in born_here if str(path).casefold() not in self.was_there | self.absent}
        was_there |= {path for path in unseen
                      if judge.ignores(path) or any(holds(folder, path) for folder in self.unlisted)}
        was_there |= _held_by_git({path: when for path, when in born_here.items() if path not in was_there},
                                  self.deadline)
        made_lines, kept_lines, listing = [], [], False
        # the files listed here, whose contents are kept at once (left_outside.keep_contents)
        held: list[Path] = []
        for path, kinds in findings.items():
            if time.monotonic() >= self.deadline:
                self.put_off.add(path)
                continue
            untold = path in judge.untold
            made = path in born_here and path not in was_there and not untold and path not in judge.ambiguous
            listed = "place" in kinds and path not in judge.ambiguous
            if listed:
                made = left_outside.note(path, self.session, judge.marks, born_here=path in born_here,
                                         was_there=path in was_there, untold=untold, held=held)
            if not _new_to_tell(self.session, path, set(kinds), keep=path not in left):
                continue
            tags, where = [], []
            for kind in (kind for kind in KINDS if kind in kinds):
                tags.append(f"[{kind}]")
                if numbers := sorted(set(kinds[kind])):
                    more = f" and {len(numbers) - SHOWN_LINES} more" if len(numbers) > SHOWN_LINES else ""
                    where.append(f"{kind} line {', '.join(map(str, numbers[:SHOWN_LINES]))}{more}")
            if holders := judge.holders.get(path):
                more = f" and {len(holders) - SHOWN_LINES} more" if len(holders) > SHOWN_LINES else ""
                where.append(f"a key in {', '.join(holders[:SHOWN_LINES])}{more}")
            if path in judge.unread:
                where.append("could not be read, so it is not known to be clean")
            if path in judge.ambiguous:
                where.append(OTHER_HERE)
            elif untold:
                where.append(UNTOLD)
            listing = listing or listed
            (made_lines if made else kept_lines).append(
                f"{' '.join(tags)} {path}" + (f" ({'; '.join(where)})" if where else ""))
        left_outside.keep_contents(held)
        told = [_paragraph(head, lines) for head, lines in ((MADE_HEAD, made_lines), (KEPT_HEAD, kept_lines)) if lines]
        if listing:
            told[-1] += LISTED_FOOT
        return told

    def _made_then(self, path: Path) -> bool:
        """Whether the file was created during the call looked at."""
        born = left_outside.born(path)
        return born is not None and self.since <= born <= self.until

    def _born_here(self, judge: _Judge, path: Path) -> float | None:
        """When the file was created, where that lies in a call of this session and in no call of another at
        that place; else None."""
        when = left_outside.born(path)
        if when is None or not self.calls.ran(when) or self.calls.in_other(path, when, judge.boundary_of(path)):
            return None
        return when

    def _notes(self, judge: _Judge) -> list[str]:
        """What no look will look at, each told once: a file too large for a look's time, a folder a walk was cut
        off in, a check that could not run. The files a look ran out of time for are not told: the next look of
        the session takes them up."""
        parts = []
        if large := [path for path in sorted(judge.too_large)
                     if _new_to_tell(self.session, path, {"too-large"}, keep=True)]:
            parts.append(_paragraph("too large to look at in the time of one look, so not known to be clean, and "
                                    "not looked at again until it changes:", [str(path) for path in large]))
        for folder in dict.fromkeys(Path("/") if folder in self.all_over else folder for folder in self.cut_folders):
            key = area_marks.AreaMark(CARRIED, str(folder), "", [(folder, True)], ())
            if not area_marks.cut_off_told(self.session, key):
                after_found.once_kept(functools.partial(area_marks.remember_cut_off, self.session, key))
                after = "the rest of it is looked at after later calls" if str(folder) in self.going_on \
                    else "files changed there may not have been seen"
                parts.append(f"looking for what changed under {folder} was cut off; {after}.")
        parts += self._let_go_lines()
        parts += self._unchecked_notes(judge)
        return ["hand-after: " + "\n".join(parts)] if parts else []

    def _unchecked_notes(self, judge: _Judge) -> list[str]:
        """What a check could not run over, with the files by name, told the first and the second time of a
        content; those of the first time are put in `once_more`. One gone since its check is not told, nor one
        moved where no file is asked for by its numbers (any system but macOS)."""
        numbers = judge.numbers if Path(area_after.BY_NUMBER).is_dir() else {}
        failed = area_after.present(set().union(*judge.unchecked.values()), numbers)
        self.once_more = {path for path in failed if _new_to_tell(self.session, path, {"unchecked"}, keep=True)}
        again = {path for path in failed - self.once_more
                 if _new_to_tell(self.session, path, {"unchecked again"}, keep=True)}
        return [_paragraph(f"{what} {head}", sorted(map(str, paths & told)))
                for what, paths in sorted(judge.unchecked.items())
                for told, head in ((self.once_more, UNCHECKED_HEAD), (again, UNCHECKED_AGAIN_HEAD)) if paths & told]


def _members_told(said: str, path: Path) -> list[str]:
    """The files in the zip at `path` that the lines the key scan printed name (`<zip>!<file>:<line>: <kind>`)."""
    below = f"{path}!"
    return list(dict.fromkeys(line[len(below):].rsplit(":", 2)[0] for line in said.splitlines()
                              if line.startswith(below)))


def _paragraph(head: str, lines: list[str]) -> str:
    # every file: each is told once, and one left to a count would not be told again
    return head + "".join(f"\n  {line}" for line in lines)


def _held_by_git(born: dict[Path, float], deadline: float = math.inf) -> set[Path]:
    """Those of the files, given with when each was created, whose path a commit made before then holds: git
    wrote such a file anew (a checkout, a stash), it did not come to be. A repository git cannot answer for holds
    all of them, as do the files not asked about by `deadline`: the session is then not told to remove them."""
    by_top: dict[Path, list[Path]] = {}
    for path in born:
        if (top := _repository(path.parent)) is not None:
            by_top.setdefault(top, []).append(path)
    held: set[Path] = set()
    for top, files in by_top.items():
        for batch in area_after.batches(files, set()):
            # git keeps the second of a commit: one made in the second the file was created is the same call's
            before = int(min(born[path] for path in batch)) - 1
            names = None if time.monotonic() >= deadline else _git(
                top, "log", "--all", f"--until=@{before}", "--name-only", "-z", "--pretty=format:", "--",
                *(str(path.relative_to(top)) for path in batch))
            if names is None:
                held |= set(batch)
                continue
            known = {top / name.lstrip("\n") for name in names.split("\0") if name.strip()}
            held |= known & set(batch)
    return held


def _running_on(session: str, more: list[tuple[str, bool]]) -> list[tuple[Path, bool]]:
    """The places kept of the session's calls that may still be running, `more` added to them."""
    record = area_marks.STATE / "running-on" / re.sub(r"[^\w-]", "_", session)
    try:
        kept = {place: bool(handed) for place, handed in json.loads(record.read_text())}
        os.utime(record)    # a session still looking keeps its places past the clean of old records
    except (OSError, ValueError, TypeError):
        kept = {}
    for place, handed in more:
        kept[place] = kept.pop(place, False) or handed
    # a record may hold what `/*` came to: dropped as it is read, from the record too
    dropped = _all_over({Path(place) for place in kept})
    for top in dropped:
        kept.pop(str(top), None)
    if more or dropped:
        kept = dict(list(kept.items())[-RUNNING_ON_KEPT:])
        record.parent.mkdir(parents=True, exist_ok=True)
        area_marks.remove_stale(record.parent)
        record.write_text(json.dumps(list(kept.items())))
    return [(Path(place), handed) for place, handed in kept.items()]


def _new_to_tell(session: str, path: Path, kinds: set[str], *, keep: bool) -> bool:
    """Whether the session was not told all of these kinds of this content of the file; with `keep`, it
    is told now."""
    import hashlib   # loaded where it is used: most calls find nothing
    try:
        with path.open("rb") as opened:
            digest = hashlib.file_digest(opened, "sha256").hexdigest()
    except OSError:
        digest = ""
    record = area_marks.STATE / "told" / f"{zlib.crc32(f'{session}:{path}'.encode()):08x}"
    key = [session, str(path), digest]
    if kinds <= _told_kinds(record, key):
        return False
    if keep:
        after_found.once_kept(functools.partial(_write_told, record, key, kinds))
    return True


def _told_kinds(record: Path, key: list) -> set[str]:
    try:
        kept = json.loads(record.read_text())
        return set(kept[3]) if kept[:3] == key else set()
    except (OSError, ValueError, IndexError, TypeError):
        return set()


def _write_told(record: Path, key: list, kinds: set[str]) -> None:
    """Add the kinds to what the record holds as it is written: one look tells of a file in two places."""
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps([*key, sorted(kinds | _told_kinds(record, key))]))


def _stood_at(paths: Iterable[str | os.PathLike]) -> list[str]:
    """The places a call stood or wrote at: the repository a folder is in, else the folder or the file."""
    places = []
    for path in map(resolved, paths):
        places.append(str(_repository(path) or path) if path.is_dir() else str(path))
    return list(dict.fromkeys(places))


class _Calls:
    """When the calls of this session and of the others ran, and where those of the others were: from what the
    looks kept (call_records.seen_calls), and for a call still running, from its `expect` record. `began` is when
    the call being looked at began. A call of this session with such a record is running until now, unless
    `transcript`, the session's conversation record, says when it came back as an error.

    The others' calls are kept by the place they were at (its names, as `holds` compares them), each place with
    the times a call was there: a file asks the places above it, however many calls ran."""

    def __init__(self, session: str, since: float, began: float, transcript: str | None = None) -> None:
        now = time.time()
        seen = call_records.seen_calls(since - LEAD_S)
        own = [(started, ended) for started, ended, _ in seen.get(session, [])]
        # the calls of this session that are known to have run: an `expect` record no look has taken is also
        # left by a call refused at the permission prompt or broken off, so one older than this call is not one
        known = list(own)
        others: dict[tuple[str, ...], list[tuple[float, float]]] = {}
        names = functools.cache(lambda path: compared_names(Path(path)))
        written = functools.cache(lambda places: tuple(map(names, json.loads(places))))
        for other, calls in seen.items():
            if other != session:
                for started, ended, places in calls:
                    for place in written(places):
                        others.setdefault(place, []).append((started, ended))
        stood = functools.cache(lambda path: _stood_at([path]))
        last = functools.cache(call_records.last_seen)
        records = area_marks.STATE / "expected"
        # the records of this session that no look has taken: (its name, when it was made)
        untaken: list[tuple[str, float]] = []
        for record in records.iterdir() if records.is_dir() else ():
            try:
                started = record.stat().st_mtime
                if now - started > RUNNING_S:
                    continue
                with record.open() as opened:
                    kept = json.loads(opened.readline())
                if kept["session"] == session:
                    untaken.append((record.name, started))
                    continue
                # where it stands: what it said, and where its session's last call stood, however long ago
                for path in [*kept["stands"], *(path for path, _ in kept["places"] if path),
                             *json.loads(last(kept["session"]))]:
                    for place in stood(path):
                        others.setdefault(names(place), []).append((started, now))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        over: dict[str, float] = {}
        if untaken:
            import errored_calls   # loaded where it is used: a record is seldom left untaken
            errored = errored_calls.errored_since(transcript, min(started for _, started in untaken))
            over = {_expected_file(session, call).name: at for call, at in errored.items()}
        for name, started in untaken:
            span = (started, over.get(name, now))
            own.append(span)
            if started >= began:
                known.append(span)
        self._own, self._known = call_records.within_spans(own), call_records.within_spans(known)
        self._others = {place: call_records.within_spans(spans) for place, spans in others.items()}

    def in_own(self, moment: float) -> bool:
        """Whether the moment may be in a call of this session: one that ran, or one an `expect` record stands for."""
        return self._own(moment)

    def ran(self, moment: float) -> bool:
        """Whether the moment is in a call of this session that is known to have run."""
        return self._known(moment)

    def in_other(self, path: Path, moment: float, boundary: Path) -> bool:
        """Whether the moment is in a call of another session that was where the file is: at a place inside
        `boundary`, the file's repository or boundary, that holds it. A place above the boundary holds too much
        to say anything of the file."""
        names, top = compared_names(path), compared_names(boundary)
        if names[:len(top)] != top:
            return False
        return any((there := self._others.get(names[:length])) is not None and there(moment)
                   for length in range(len(top), len(names) + 1))


def _groups(files: list[Path]) -> list[list[Path]]:
    """The files in their order, SCAN_BATCH_FILES at most and GROUP_BYTES at most in one group; a larger file is
    alone in its own."""
    groups: list[list[Path]] = []
    held_bytes = 0
    for path in files:
        size = _size(path)
        if not groups or len(groups[-1]) >= area_after.SCAN_BATCH_FILES or held_bytes + size > GROUP_BYTES:
            groups.append([])
            held_bytes = 0
        groups[-1].append(path)
        held_bytes += size
    return groups


def _size(path: Path) -> int:
    """How many bytes the checks read of the file: none of a form that keeps no text."""
    try:
        return 0 if area_after.weight(path) == area_after.UNREADABLE else path.stat().st_size
    except OSError:
        return 0


class _Judge:
    """What the four checks say of files, for a session with these marks."""

    def __init__(self, guard: ModuleType, areas: list, marks: set[str], session: str) -> None:
        self.guard, self.areas, self.marks, self.session = guard, areas, marks, session
        # when the call judged had ended: a check another look made takes its place only where it began later
        self.ended = math.inf
        reach = guard.reach(areas)
        self.unreadable = [] if reach is None else [
            root for name, root in areas if name not in reach and name not in (guard.EXEMPT, guard.NO_AREA)]
        self.work = guard.work_folder()
        self.settings = resolved(guard_places.settings_folder())
        # a check that could not run -> the files it was given then
        self.unchecked: dict[str, set[Path]] = {}
        self.unread: set[Path] = set()
        # by zip, the files in it a key was found in, which its line names
        self.holders: dict[Path, list[str]] = {}
        # archives the word scan answered for by what lies inside them, which the copy check still reads
        self.inside: set[Path] = set()
        # files another session's call may have written as well as one of this session's
        self.ambiguous: set[Path] = set()
        # files changed outside every call of this session
        self.untold: set[Path] = set()
        # files a look with its time to itself did not finish
        self.too_large: set[Path] = set()
        # files a check did not go through: none counts as judged
        self.unfinished: set[Path] = set()
        # the (device, inode) of each file as it was listed, where a listing gave them (area_after.present)
        self.numbers: dict[Path, tuple[int, int]] = {}
        # files moved from their paths before the scan that was to read them could start
        self.moved_away: set[Path] = set()
        # files the key scan is not run over: a look after a call says which, every other asker has none
        self.no_key_sought: set[Path] = set()
        # for the looks after this one (`keep_clean`): when the checks of a file began, its stamps and what every check
        # goes by (`_goes_by`) then, how old the held answers they took were, the word lists it was held to, and the
        # version of each list asked
        self._begun: dict[Path, tuple[float, tuple, tuple]] = {}
        self._served: dict[Path, float] = {}
        self._lists: dict[Path, list[tuple[str | None, Path | None, str | None]]] = {}
        self._versions: dict[tuple[str | None, Path | None], str | None] = {}
        self._ignored: set[Path] = set()
        self._remote: set[Path] = set()
        self._boundaries: dict[Path, Path] = {}
        self._ask_git_once()

    def _ask_git_once(self) -> None:
        """Keep the answers of the guard that take git calls, which `may_write` asks again for every file: the
        repository of a folder (`repo_root`), and for each repository what `publishes_outside` says (a handful
        of git calls and a scanner)."""
        rooted, roots = self.guard.repo_root, {}

        def repo_root(path: Path) -> Path | None:
            folder = path if path.is_dir() else path.parent
            if folder not in roots:
                roots[folder] = rooted(path)
            return roots[folder]

        self.guard.repo_root = repo_root
        asked, answers = self.guard.publishes_outside, {}

        def publishes_outside(place: Path, areas: list) -> bool:
            key = (_repository(place), self.guard.area_as_written(place, areas))
            if key not in answers:
                answers[key] = asked(place, areas)
            return answers[key]

        self.guard.publishes_outside = publishes_outside

    def read_git(self, files: list[Path]) -> None:
        """Ask each repository once which of its files it ignores, and which it holds clean at a remote."""
        by_top: dict[Path, list[Path]] = {}
        for path in files:
            if (top := _repository(path.parent)) is not None:
                by_top.setdefault(top, []).append(path)
        for top, held in by_top.items():
            names = [str(path.relative_to(top)) for path in held]
            ignored = _git(top, "check-ignore", "-z", "--stdin", fed="\0".join(names))
            self._ignored |= {top / name for name in (ignored or "").split("\0") if name}
            # a commit no remote holds: everything here may still be on its way out
            if (ahead := _git(top, "rev-list", "-n1", "HEAD", "--not", "--remotes")) != "":
                if ahead:       # not where git cannot say
                    _counted("local_commit_repos", 1)
                    _counted("local_commit_files", len(held))
                continue
            # in batches: the names are words of one command line
            for batch in area_after.batches(held, set()):
                status = _git(top, "status", "--porcelain", "-z", "--untracked-files=all", "--",
                              *(str(path.relative_to(top)) for path in batch))
                if status is not None:
                    dirty = {top / field[3:] for field in status.split("\0") if field}
                    self._remote |= set(batch) - dirty - self._ignored

    def clean_before(self, files: Iterable[Path]) -> set[Path]:
        """Those of the files a look of this run judged and found nothing in, where the file and all that judgement
        went by stand as they did. Not among those: a repository made around the file or turned public since, a changed
        .gitignore, and a source document added or changed since."""
        if (shared := self._shared()) is None:
            return set()
        clean = set()
        for path in files:
            if (stamps := stamps_of(path)) is None or (went_by := shared.take_clean(path, stamps)) is None:
                continue
            common, lists = went_by
            if common == self._goes_by and all(version == self._version_of(table, folder)
                                               for table, folder, version in lists):
                clean.add(path)
        return clean

    def keep_clean(self, files: list[Path], found: dict, left: set[Path]) -> None:
        """Keep, for the looks after this one, those of the judged files that every check went through and found
        nothing in. None where a check could not run, and none whose writer cannot be told."""
        if (shared := self._shared()) is None or self.unchecked:
            return
        for path in set(files) - found.keys() - left - self.unread - self.unfinished - self.too_large - self.ambiguous:
            lists = self._lists.get(path, [])
            if path in self._begun and all(version is not None for *_, version in lists):
                begun, stamps, common = self._begun[path]
                # as old as the oldest answer it rests on; 0, which keeps nothing, where one covers only its start
                shared.give_clean(path, min(begun, self._served.get(path, begun)), stamps, (common, tuple(lists)))

    @functools.cached_property
    def _goes_by(self) -> tuple:
        """What the checks of every file go by besides the file and its word lists: the session, what it read inside,
        the areas, each setting of the guard and each word list as they stand (a list made since is in no file's
        lists), and the version of the key scan."""
        import looked_files   # loaded where it is used: most calls find no changed file
        held = [guard_places.words_folder(), *map(guard_places.setting, guard_places.SETTINGS)]
        settings = [(str(path), stamps_of(path)) for one in held
                    for path in (one, *(sorted(one.rglob("*")) if one.is_dir() else ()))]
        return (self.session, tuple(sorted(self.marks)), tuple((name, str(root)) for name, root in self.areas),
                tuple(settings), looked_files.LookedFiles.of_key_values().version)

    def _version_of(self, table: str | None, folder: Path | None) -> str | None:
        """The version of the word scan with this list, or None where which list it takes is not known."""
        if (table, folder) not in self._versions:
            import looked_files   # loaded where it is used: most calls find no changed file
            looked = looked_files.LookedFiles.of_words(table, folder)
            self._versions[table, folder] = looked.version if looked.told else None
        return self._versions[table, folder]

    def ignores(self, path: Path) -> bool:
        return path in self._ignored

    def at_remote(self, path: Path) -> bool:
        return path in self._remote

    def boundary_of(self, path: Path) -> Path:
        """The folder whose sessions may have written the file: its repository, else its area's folder."""
        if (found := self._boundaries.get(path.parent)) is None:
            held = [root for name, root in self.areas
                    if name not in (self.guard.EXEMPT, self.guard.NO_AREA) and holds(root, path.parent)]
            found = _repository(path.parent) or max(held, key=lambda root: len(root.parts), default=path.parent)
            self._boundaries[path.parent] = found
        return found

    def findings(self, files: list[Path], deadline: float, enough: Callable[[int], bool] = lambda begun: False) \
            -> tuple[dict[Path, dict[str, list[int]]], set[Path]]:
        """(the kinds each file is held for, with their lines; the files not looked at in full because
        `time.monotonic()` passed `deadline`, which the next look takes up). Each group is looked at to its end before
        the next, so that a look out of time has finished some, and those do not come back."""
        limit_s = deadline - time.monotonic()
        found: dict[Path, dict[str, list[int]]] = {}
        left: set[Path] = set()
        begun = 0
        for group in _groups(files):
            remaining = deadline - time.monotonic()
            large = _size(group[0]) > GROUP_BYTES
            if remaining <= 0 or begun and enough(begun) or (large and remaining < LARGE_FILE_SHARE * limit_s):
                left |= set(group)
                continue
            begun += 1
            held, missed = self._group_findings(group, deadline)
            found.update(held)
            if large:
                self.too_large |= missed
            else:
                left |= missed
        if clock is not None:
            clock.judged(set(files) - left - self.too_large)
            _counted("key_files", sum("secret" in kinds for kinds in found.values()))
        return found, left

    def _group_findings(self, files: list[Path], deadline: float) -> tuple[dict[Path, dict[str, list[int]]], set[Path]]:
        """What `findings` says, of one group."""
        found: dict[Path, dict[str, list[int]]] = {}
        names: dict[tuple[str | None, Path | None], list[Path]] = {}
        copies: dict[tuple[str, tuple[str, ...]], list[Path]] = {}
        secrets: list[Path] = []
        # files of a repository in no area, asked where it publishes only once a word is found in them
        unplaced: dict[Path, Path] = {}
        if reused is not None:
            # taken before the checks: what changes while they run is then not what is held
            begun, common = time.time(), self._goes_by
            self._begun.update((path, (begun, stamps, common)) for path in files
                               if (stamps := stamps_of(path)) is not None)
        for path in files:
            top = _repository(path.parent)
            own_folder = guard_places.in_own_folder(path) or holds(self.settings, path)
            exempt = self.guard.area_of(path, self.areas) == self.guard.EXEMPT
            owners = set() if own_folder or exempt else self.guard.area_roles.innermost(path, self.areas)
            open_repository = bool(top) and not (owners or own_folder or exempt or path in self._ignored)
            # a session that read nothing has no place or copies to be held to: only a word found asks
            outward = open_repository and bool(self.marks) and self.guard.publishes_outside(top, self.areas)
            if self.marks and (owners or outward) and not self._may_stay(path, top):
                found.setdefault(path, {})["place"] = []
            if area_after.weight(path) == area_after.UNREADABLE:
                self.unfinished.add(path)
                continue
            parts = path.parts[:-1]
            if not (path in self._ignored or "secrets" in parts or path.name == ".env"
                    or path.name.startswith(".env.") or browser_profiles.in_profile(path, top)):
                if path in self.no_key_sought:
                    self.unfinished.add(path)      # no key was looked for: not a file found clean
                else:
                    secrets.append(path)
            if own_folder or exempt or area_after.is_worktree_pointer(path):
                continue
            listed = False
            for name, _ in self.areas:
                table = guard_places.words_folder() / f"{name}.txt"
                if name not in (self.guard.EXEMPT, self.guard.NO_AREA) and self.guard.inside(path, name, self.areas) \
                        and table.is_file():
                    names.setdefault((str(table), None), []).append(path)
                    listed = True
            if not listed and (outward or (open_repository and not self.marks)):
                names.setdefault((None, top), []).append(path)
                if not self.marks:
                    unplaced[path] = top
            if target := (sorted(owners)[0] if owners else "OUTSIDE" if outward else None):
                # only text of an area the comparison counts could be in it, and the session read none
                if any(mark != target and not self.guard.area_roles.outer(mark, target, self.areas)
                       for mark in self.marks):
                    patterns = self.guard.carried(path, self.areas)
                    taken = tuple(sorted({name for name, _ in self.areas
                                          if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)}))
                    copies.setdefault((target, taken), []).append(path)
        with timed("words"):
            left = self._names(names, found, deadline)
        for path, top in unplaced.items():
            if "names" in found.get(path, {}) and not self.guard.publishes_outside(top, self.areas):
                del found[path]["names"]
                if not found[path]:
                    del found[path]
        with timed("keys"):
            left |= self._secrets(secrets, found, deadline)
        with timed("copies"):
            left |= self._copies(copies, found, deadline)
        return found, left

    def _may_stay(self, path: Path, top: Path | None) -> bool:
        """Whether the session may leave a file of its own here: its own work folder, a handoff folder,
        or a place it may write."""
        if self.work is not None and holds(self.work, path) and top == _repository(self.work) \
                and self.guard.area_roles.innermost(path, self.areas) \
                == self.guard.area_roles.innermost(self.work, self.areas):
            return True
        return self.guard.handoff_of(path) is not None or self.guard.may_write(path, self.marks, self.areas)

    def _names(self, groups: dict, found: dict, deadline: float) -> set[Path]:
        import subprocess
        left: set[Path] = set()
        if not area_after.ANON_SCAN.is_file():
            self.unfinished.update(*groups.values())
            return left
        import looked_files   # loaded where it is used: most calls find no changed file
        for (table, folder), files in groups.items():
            looked = looked_files.LookedFiles.of_words(table, folder)
            if shared := self._shared():
                looked.share(shared)
                # the list these files are held to, for `keep_clean`
                version = self._versions.setdefault((table, folder), looked.version if looked.told else None)
                for path in files:
                    self._lists.setdefault(path, []).append((table, folder, version))
            unknown = []
            for path in files:
                if (kept := looked.load(path)) is None:
                    unknown.append(path)
                elif kept.lines is not None:
                    found.setdefault(path, {}).setdefault("names", []).extend(kept.lines)
            heavy = {path for path in unknown if area_after.weight(path) == area_after.HEAVY}
            # no batch of no file: with no path named, the scan reads all the folder it is run in
            for batch in filter(None, area_after.batches(sorted(unknown, key=heavy.__contains__), heavy)):
                remaining = deadline - time.monotonic()
                try:
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired("anon-scan", 0)
                    r, said = area_after.run_scan(table, batch, remaining, cwd=folder)
                except subprocess.TimeoutExpired:
                    left |= set(batch)
                    continue
                except FileNotFoundError:
                    # the folder the scan was to start in went after its files were listed
                    if folder is None or folder.is_dir():
                        raise
                    self.unfinished.update(batch)
                    self.moved_away |= area_after.present(set(batch), self.numbers)
                    continue
                for path, (flags, at) in said.items():
                    # `m` and `x` are of a file inside an archive, which is told by the archive's name, with no line
                    if "h" in flags or "m" in flags:
                        found.setdefault(path, {}).setdefault("names", []).extend(filter(None, at))
                    # a file the scan could not read, or one inside it, is not known to be clean
                    if ("u" in flags or "x" in flags) and path.exists():
                        self.unread.add(path)
                        found.setdefault(path, {}).setdefault("names", [])
                    if ("m" in flags or "x" in flags) and "u" not in flags:
                        self.inside.add(path)
                # kept only where the answer is of the file's own lines: what was said of a file inside is not kept
                looked.save({path: list(filter(None, at)) if flags else None for path, (flags, at) in said.items()
                             if flags in ("", "h")})
                self.unfinished.update(path for path in batch if path not in said or said[path][0] not in ("", "h"))
                nothing = r.returncode == 2 and area_after.NOTHING_SCANNED in r.stderr
                if not said and not nothing:
                    self.unchecked.setdefault("the words of files changed here", set()).update(batch)
        return left

    def _secrets(self, files: list[Path], found: dict, deadline: float) -> set[Path]:
        import subprocess
        left: set[Path] = set()
        if not files or not SECRET_SCAN.is_file():
            self.unfinished.update(files)
            return left
        import looked_files   # loaded where it is used: most calls find no changed file
        looked = looked_files.LookedFiles.of_key_values()
        if shared := self._shared():
            looked.share(shared)
        unknown = []
        for path in files:
            if (kept := looked.load(path)) is None:
                unknown.append(path)
            elif kept.lines is not None:
                found.setdefault(path, {}).setdefault("secret", []).extend(kept.lines)
        # those go last in the run, so that no other file is read on from them, and what is found in them is not kept
        opening = {path for path in unknown if looked_files.opens_private_key(path)}
        self.unfinished.update(opening)
        # no batch of no file: with no file named, the scan reads its standard input
        for batch in filter(None, area_after.batches(sorted(unknown, key=opening.__contains__), set())):
            # one removed since it changed has nothing to look through, and would fail the run over all beside it
            there = area_after.present(set(batch))
            self.unfinished.update(set(batch) - there)
            if not (batch := [path for path in batch if path in there]):
                continue
            remaining = deadline - time.monotonic()
            try:
                if remaining <= 0:
                    raise subprocess.TimeoutExpired("secret-scan", 0)
                # the look has its time alone: of a binary its printable runs; every way out reads it whole
                command = [sys.executable, str(SECRET_SCAN), "--binaries-as-runs"]
                ran, said = area_after.run_reporting(command, batch, remaining)
            except subprocess.TimeoutExpired:
                left |= set(batch)
                continue
            # no whole report: the scan did not look through them
            if not said:
                self.unchecked.setdefault("key values in files changed here", set()).update(batch)
            for path, (flags, at) in said.items():
                if flags:
                    found.setdefault(path, {}).setdefault("secret", []).extend(at)
                # a zip, or a file in it, that could not be opened is not known to hold no key
                if "u" in flags or "x" in flags:
                    self.unread.add(path)
                if "h" in flags and (holders := _members_told(ran.stdout, path)):
                    self.holders[path] = holders
            # a run with a key in it keeps no file of it as clean
            clean = not any(flags for flags, _ in said.values())
            self.unfinished.update(path for path in batch if not clean or path not in said)
            # nor is what a zip holds or hides kept: a kept result would not name the files in it
            looked.save({path: at if flags else None for path, (flags, at) in said.items()
                         if path not in opening and (flags or clean) and flags in ("", "h")
                         and path not in self.holders})
        return left

    @staticmethod
    def _by_box(send, groups: dict) -> list[tuple[str, tuple[str, ...], tuple[str, ...] | None, list[Path]]]:
        """The groups of `_copies`, those that go into an intake box apart: (the area, the areas its line takes, what
        judge_handed is told of the box, the files). A file in a box is not compared with itself where it already
        lies. The folder a file is in, its links followed, decides the box, so each such folder is asked about once."""
        apart: dict[tuple, list[Path]] = {}
        boxes: dict[tuple[str, Path], tuple[str, ...] | None] = {}
        for (target, taken), files in groups.items():
            for path in files:
                if (at := (target, resolved(path).parent)) not in boxes:
                    boxes[at] = send.box_globs(send.file_name(path), target)
                apart.setdefault((target, taken, boxes[at]), []).append(path)
        return [(*key, files) for key, files in apart.items()]

    def _shared(self) -> SharedChecks | None:
        """The answers held for the sheets of one session, where this look is one of them."""
        return None if reused is None else SharedChecks(reused, added, self.ended, self._served)

    def _copies(self, groups: dict, found: dict, deadline: float) -> set[Path]:
        left: set[Path] = set()
        if not groups:
            return left
        outgoing = self.guard.outgoing_module()
        send = outgoing.send_scan_module(SEND_SCAN)
        shared = self._shared()
        for target, taken, not_own, files in self._by_box(send, groups):
            members, held = [], []
            compared = ("copies", target, taken, not_own)
            for path in files:
                if "names" in found.get(path, {}) and path not in self.inside:
                    continue        # already to be rewritten; what it is then is compared then
                if shared and shared.take(compared, path)[0]:
                    continue        # compared since this call ended, and nothing found
                if time.monotonic() >= deadline:
                    left.add(path)
                    continue
                text, unread = outgoing.file_text(path, SEND_SCAN)
                if unread:
                    self.unfinished.add(path)
                if text and text.strip():
                    members.append((f"#{len(held)}", text.splitlines(), None))
                    held.append(path)
            if not members:
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                left |= set(held)
                continue
            send.DOCUMENT_SCAN_SECONDS = max(1, round(remaining))
            status, why = send.judge_handed(target, taken, members, not_own, [str(path.parent) for path in held])
            if status:
                self.unfinished.update(held)
            # a run that hits says nothing of the files beside the hit ones, so only a clean one is held
            if status == 0 and shared:
                for path in held:
                    shared.give(compared, path, None)
            # what was hit is told also where a later scan could not judge the rest (status 2)
            hit: set[Path] = set()
            for part in why.split("; ") if status else []:
                if m := HANDED_LINE.match(part):
                    kind = "names" if "(word list)" in m[2] else "copies"
                    # setdefault: an archive already told by a file inside it stays with no line
                    found.setdefault(held[int(m[1])], {}).setdefault(
                        kind, [int(n) for n in m[3].split(",") if n.strip()])
                    hit.add(held[int(m[1])])
            if status == 2:
                if time.monotonic() >= deadline:
                    left |= set(held) - hit
                else:
                    self.unchecked.setdefault("copies of documents in files changed here", set()).update(set(held) - hit)
        return left
