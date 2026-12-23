#!/usr/bin/env python3
"""Another agent session as a destination: the Claude Code side.

A message one session sends another is a send like any other: the receiver may write where the
sender may not. Where the receiver sits is not declared anywhere; it is what the entry guard
already keeps: the areas that session has read inside (its marks, `area-guard.py`). A message
is judged against them by `scanners/destinations/send-scan.py` (`--session-areas`):

- into a session that has read inside the areas the text comes from (or inside an area within
  them): passes, the receiver learns nothing it could not read;
- into a session that has read less: the text of the areas it has not read is refused, as for a
  push. A message in words of the sender's own passes.

So the same rule covers every pair of sessions, in both directions, with no line to write.

Claude Code keeps one file per running session under each config directory
(`~/.claude*/sessions/<pid>.json`: its id, its name, its process). `SendMessage` names its
receiver by that name; a client that relays messages between sessions (it types them into the
receiver's terminal, or hands them over some other way) names it by the session's id.

    peers.py --to SESSION --text FILE [--folder WORKING_FOLDER]
                                          judge FILE as a message to SESSION (an id or a name)
                                          exit 0 passes, 1 refuses (one line why), 2 cannot judge
    peers.py --to SESSION --covers SENDER [--folder WORKING_FOLDER]
                                          exit 0 when SESSION knows every area SENDER has read
                                          inside, 1 when not: a relaying client shows the sender's
                                          name (which says where it works) only on 0

A receiver that works in a folder (a tier of the platform) is not known by its marks alone: with
`--folder` the area holding that folder most closely and the areas around it count as read (a
folder an `_outside` line cuts out of an area is in none of them), but not the names its reads
file gives. The folder is the client's to pass: the
receiver's own process starts at the platform's root. The receiver knows where it works, so the
path of that folder in the text (whole, with `~`, or cut from the left at a name's edge) is taken
out before the text is scanned: it is a copy of no one's document.

A relaying client runs this before it delivers, so every way into it is judged at one place.

What the operator typed in a session is judged as what an agent wrote is: it passes unless it names
an area the receiver has not read inside, or copies its documents, whatever the session it was typed
in has read. A relaying client names that session with `--typed-in`; the judgement of a message does
not read it.

    peers.py --to SESSION --text FILE --typed-in SESSION    FILE is what the operator typed there

A message that passes is kept as words of the area its sender works for, when the client names the sender
(`--from SESSION`, or the session of `--typed-in`) and the folder it works in (`--from-folder`): the prints
of its text are added under that area (`relayed_text.py`), and the corpus scan leaves out a hit on them
when text goes to that area (a receiver that copied the message into its documents is not then taken for
their owner). Only a sender that works in one area and has read inside no other is kept, and of its text
only what no other area's tables hold yet (a sentence quoted from another area's documents is theirs);
what is not kept is said on stderr, and the judgement is the same either way.

    peers.py --to SESSION --text FILE --from SESSION --from-folder FOLDER

A session addresses another by the role it holds (`roles.txt` among an area's own settings: a name
and the folder the session works in), and a relaying client shows that name in place of a hidden
one. A role is shown only to a session that reads inside the area keeping it:

    peers.py --roles --folder FOLDER [--session SESSION]
                                          `<role>\t<folder>` per line, for every role a session
                                          working in FOLDER (and holding SESSION's marks) may see

A request that travels between sessions is kept as a ticket in a folder named `tickets`, which the
client's backend alone writes (`ticket_places.py` holds the rule). Where a ticket sits is told here,
and what is written into it is judged here as a message to a session that has read inside the
boundaries of that folder:

    peers.py --place-for SESSION [--typed-in SESSION2] [--folder WORKING_FOLDER]
                                          the folder for a ticket opened by SESSION (and holding what
                                          the operator typed in SESSION2; with --folder, the areas
                                          holding the folder SESSION works in count as read, but not
                                          the names its reads file gives): exit 0 prints it, 1 when the
                                          areas read fit in no one place (one line why), 2 cannot judge
    peers.py --to-place FOLDER --text FILE [--typed-in SESSION]
                                          judge FILE as a message to the folder's boundaries: as
                                          `--to`, with them standing for what a session has read
    peers.py --to SESSION --covers-place FOLDER [--folder WORKING_FOLDER]
                                          exit 0 when SESSION may read every boundary of FOLDER: the
                                          areas it has read inside, and those its working folder
                                          reaches (the folder it started in, unless --folder says), 1 if not
    peers.py --places [--session SESSION]
                                          every folder tickets sit in, one per line; with --session
                                          only those SESSION may read
"""

from __future__ import annotations

import argparse
import fnmatch
import functools
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import area_roles  # noqa: E402
import guard_places  # noqa: E402
from path_forms import resolved  # noqa: E402
import relayed_text  # noqa: E402
import ticket_places  # noqa: E402
import work_reads  # noqa: E402
from children import registry  # noqa: E402

STATE = guard_places.marks_folder()
SEND_SCAN = Path(__file__).resolve().parents[2] / "scanners/destinations/send-scan.py"
# ` [3fa9c1]` after a name tells two sessions of one name apart; the files do not hold it.
REF = re.compile(r"\s*\[[0-9A-Za-z]+\]\s*$")
SESSION_ID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
# What stands for the receiver's own folder once its path is taken out of a text.
RECEIVER_FOLDER = "<receiver folder>"
# A path cut from the left is taken for the folder's only from this many names on: one name alone
# is a word, and the text around it would lose it wherever it stands.
OWN_PATH_MIN_NAMES = 2
# A path ends where no name goes on from it: not into a longer name, an extension, or a folder below.
PATH_END = r"(?![\w-])(?!\.\w)(?!/[\w.~-])"


def config_dirs() -> list[Path]:
    """Every Claude Code config directory on this machine: one per account the operator runs."""
    found = {Path(p) for p in glob.glob(str(Path.home() / ".claude*")) if Path(p, "sessions").is_dir()}
    if named := os.environ.get("CLAUDE_CONFIG_DIR"):
        found.add(Path(named))
    return sorted(found)


def alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
    except (OSError, TypeError, ValueError):
        return False
    return True


def running() -> list[dict]:
    """The sessions running on this machine, as Claude Code records them."""
    out = []
    for folder in config_dirs():
        for path in sorted((folder / "sessions").glob("*.json")):
            try:
                row = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(row, dict) and row.get("sessionId") and alive(row.get("pid")):
                out.append(row)
    return out


def marks(session: str) -> list[str]:
    """The areas a session is held to: what the entry guard keeps for it, and for a child what its
    parent had read when the child was registered."""
    try:
        data = json.loads((STATE / f"{session}.json").read_text())
    except (OSError, ValueError):
        data = []
    own = set(data if isinstance(data, list) else data.get("areas") or [])
    # A renamed area's marks keep its old name (no mark is taken away): read under its name now.
    if own:
        try:
            module = corpus_module()
            own = set(module.renamed(own, module.load_renames()))
        except Exception:  # noqa: BLE001 -- a broken areas.txt refuses the send where the marks are judged
            pass
    return sorted(registry.marks_of(session, own))


def receivers(to: str) -> list[str]:
    """The ids of the sessions `to` names: an id names itself (running or not: its marks outlive
    it), a name every running session that carries it. None when no session here has the name."""
    to = REF.sub("", to.strip())
    if SESSION_ID.match(to):
        return [to]
    return sorted({row["sessionId"] for row in running() if row.get("name") == to})


def subagent(to: str, transcript: str | None) -> bool:
    """Whether `to` is one of this session's own subagents (by its agent id): a message to it
    stays inside the session."""
    if not transcript or not re.fullmatch(r"[0-9A-Za-z_-]+", to):
        return False
    return (Path(transcript).with_suffix("") / "subagents" / f"agent-{to}.jsonl").is_file()


def scan(name: str, payload: Path, areas: list[str], takes: list[str] = ()) -> tuple[int, str]:
    """(exit status, the line why) for a message to the destination `name`, whose session has read
    inside `areas` and which takes the text of the areas `takes` among them although they lie around
    the one it sits in: the send scan's judgement of the text in `payload`."""
    try:
        r = subprocess.run(["python3", str(SEND_SCAN), "--dest", name, "--text", str(payload),
                            "--session-areas", ",".join(areas), "--session-takes", ",".join(takes)],
                           capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return 2, (f"not sent to {name}: the send scan did not finish within 180s -- refused because "
                   f"it could not be judged in time, not because of what it found")
    except OSError:
        return 2, f"not sent to {name}: the send scan could not run"
    if r.returncode == 0:
        return 0, ""
    for line in r.stderr.splitlines():      # which run was hit, ahead of the one line why
        if line.startswith("    "):
            print(line, file=sys.stderr)
    why = (r.stderr.strip().splitlines() or ["the send scan refused it"])[-1].removeprefix("send-scan: ")
    return (1 if r.returncode == 1 else 2), why


def judge_for(name: str, payload: Path, area_sets: list[list[str]], takes: list[str] | None = None) -> tuple[int, str]:
    """(exit status, the line why) for a message to the destination `name`, judged as bound for a
    reader that has read inside each set of areas in turn: the first set that refuses decides.
    `takes` names areas of each set whose text the destination takes too."""
    for areas in area_sets:
        status, why = scan(name, payload, areas, takes or [])
        if status:
            return status, why
    return 0, ""


def reached_in(work_folder: Path) -> set[str]:
    """The areas a receiver working in `work_folder` is in: the area that holds the folder most
    closely (an `_outside` folder cut out of an area holds none) and the areas around it, not the
    names its reads file gives."""
    areas = area_pairs(corpus_module().load_areas())
    inner = area_roles.innermost(resolved(work_folder), areas)
    around = {name for name, _ in areas if any(area_roles.outer(name, one, areas) for one in inner)}
    return reached(work_folder, with_reads_file=False) & (inner | around)


def marks_at(session: str, work_folder: Path | None) -> list[str]:
    """The areas `session` is held to as a receiver: its marks, and with `work_folder` the areas
    the folder it works in is in."""
    if work_folder is None:
        return marks(session)
    return sorted(set(marks(session)) | reached_in(work_folder))


def own_path_pattern(work_folder: Path) -> re.Pattern[str]:
    """What the path of `work_folder` looks like in a text: as given and as resolved, whole and with
    `~` for the home folder, and cut from the left at the edge of a name down to
    `OWN_PATH_MIN_NAMES` names (`tiers/A/tiers/B`, as a restart envelope carries it). Another folder's
    path, one that goes on into a longer name or a folder below, and one with a name before it do not
    match."""
    whole: set[str] = set()
    cut: set[str] = set()
    home = Path.home()
    for folder in {Path(os.path.abspath(work_folder)), resolved(work_folder)}:
        whole.add(str(folder))
        if home in folder.parents:
            whole.add("~/" + folder.relative_to(home).as_posix())
        names = folder.parts[1:]
        cut.update("/".join(names[i:]) for i in range(len(names) - OWN_PATH_MIN_NAMES + 1))

    def alternatives(forms: set[str]) -> str:
        return "|".join(re.escape(form) for form in sorted(forms, key=len, reverse=True))

    groups = [f"(?<![\\w~-])(?:{alternatives(whole)})"]
    if cut:
        groups.append(f"(?<![\\w~/-])(?:{alternatives(cut)})")
    return re.compile("(?:" + "|".join(groups) + ")" + PATH_END)


def without_own_path(text: str, work_folder: Path) -> str:
    """`text` with the path of the folder a receiver works in replaced by `RECEIVER_FOLDER`: the
    receiver knows where it works, so that path says nothing of any area's documents."""
    return own_path_pattern(work_folder).sub(RECEIVER_FOLDER, text)


@contextmanager
def scanned_text(payload: Path, work_folder: Path | None) -> Iterator[Path]:
    """The file to scan for a message in `payload` to a receiver working in `work_folder`: the
    payload itself, or (when the receiver's own path is in it) a copy without that path, which is
    removed after. The payload is not changed."""
    try:
        text = payload.read_bytes().decode("utf-8", errors="surrogateescape")
    except OSError:
        text = None     # the scan reports a file it cannot read
    plain = text if text is None or work_folder is None else without_own_path(text, work_folder)
    if plain is None or plain == text:
        yield payload
        return
    with tempfile.TemporaryDirectory(prefix="peers-") as folder:
        copy = Path(folder) / payload.name
        copy.write_bytes(plain.encode("utf-8", errors="surrogateescape"))
        yield copy


def judge(to: str, payload: Path, work_folder: Path | None = None) -> tuple[int, str]:
    """(exit status, the line why) for a message to `to`, whose sessions work in `work_folder` when
    it is given (the path of that folder in the text is the receiver's own, and is not scanned). A
    name no session here carries is a session elsewhere (another machine, the cloud) as far as this
    machine can tell: it is judged as one that has read nothing. Several sessions of one name must
    each take the message."""
    found = receivers(to)
    with scanned_text(payload, work_folder) as scanned:
        status, why = judge_for(f"session:{REF.sub('', to.strip())}", scanned,
                                [marks_at(s, work_folder) for s in found] or [[]])
    if status and not found:
        why += (". No session running on this machine has that name, so it is taken to be one "
                "elsewhere; this session's own subagent is named by its agent id")
    return status, why


def relaying_area(sender: str, folder: Path) -> tuple[str | None, str]:
    """(the area the words of `sender` are its own for, why there is none): the one area holding the folder
    `sender` works in most closely, when `sender` has read inside no other area. A session that has read
    elsewhere may be copying what it read, so the text it relays is no area's own."""
    areas = area_pairs(corpus_module().load_areas())
    inner = area_roles.innermost(resolved(folder), areas)
    if len(inner) != 1:
        return None, "its folder lies in no one area"
    read_elsewhere = set(marks(sender)) - inner
    if read_elsewhere:
        return None, "the sender has read inside " + ", ".join(sorted(read_elsewhere))
    return next(iter(inner)), ""


def relayed_prints(payload: Path) -> set[int]:
    """The prints of the text in `payload` as the corpus scan takes them: every run, and every whole line as
    a line of code and as a row of data."""
    module = corpus_module()
    text = payload.read_text(encoding="utf-8", errors="replace")
    found = set(module.fingerprints(text))
    for line in text.splitlines():
        found.update(value for kind in ("row", "line") if (value := module.line_print(line, kind)) is not None)
    return found


def without_text_of_other_areas(prints: set[int], area: str) -> set[int]:
    """`prints` less those a table of an area other than `area` already holds, and those the sessions of
    another area relayed: a sentence of another area's documents, or one that area's own sessions wrote and
    passed on before it reached a document, is not the sender's own words however it came into the message
    (quoted from what the sender was told). The sender's own sentence is in neither when it is relayed, only
    in a copy made after. The tables are the ones on disk, which the judgement of the message has just used:
    a walk is not waited for, and while one runs, or a table is not built, what the tables hold is not known:
    LookupError."""
    module = corpus_module()
    areas = module.load_areas()
    tables = module.load(areas, refresh=False, deadline=time.time() + module.LOOKUP_ROOM)
    if unbuilt := sorted(name for name in areas if name not in module.UNSCANNED and name not in tables):
        raise LookupError(f"the tables of {', '.join(unbuilt)} are not built yet, so what they hold is not known")
    with module.lock_file(wait=False) as free:
        if not free:
            raise LookupError("a walk of the tables is running, so what they hold is not known yet")
    others = [table for name, held in tables.items() if name != area and name not in module.UNSCANNED
              for table in held if len(table)]
    relayed_by_others = relayed_text.load(name for name in areas if name != area and name not in module.UNSCANNED)
    return {value for value in prints
            if not module.present(relayed_by_others, value)
            and not any(module.present(table, value) for table in others)}


def record_relay(sender: str, folder: Path, payload: Path) -> str:
    """Keep the prints of a message that passed, as the words of the area `sender` works for, so that the
    sender's own commit of them is not taken for a copy of a receiver's document. The empty string when they
    are kept, else the line why not. A message is delivered or refused by the judgement alone: a failure here
    only leaves the text uncovered."""
    try:
        area, why = relaying_area(sender, folder)
        if area is None:
            return why
        own_words = without_text_of_other_areas(relayed_prints(payload), area)
        if not own_words:
            return "all of it is text of another area's documents already"
        relayed_text.record(area, own_words)
    except Exception as error:  # noqa: BLE001 -- whatever fails here, the message has passed and stays passed
        return f"the prints could not be kept: {type(error).__name__}: {error}"
    return ""


@functools.cache
def corpus_module():
    """The private-document scan as a module: the areas are parsed in that one place."""
    spec = importlib.util.spec_from_file_location("corpus_scan", SEND_SCAN.parents[1] / "corpus/corpus-scan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def covers(to: str, sender: str, work_folder: Path | None = None) -> bool:
    """Whether every session `to` names knows every area the sender has read inside: has read
    inside it, or works inside it (the company around the client it has read; with `work_folder`,
    the folder the receivers work in). A relaying client shows the sender's name (which says where
    it works) only then."""
    module = corpus_module()
    areas = module.load_areas()
    told = marks(REF.sub("", sender.strip()))
    for receiver in receivers(to) or [None]:
        unknown = set(module.unknown_areas(marks_at(receiver, work_folder) if receiver else [], areas))
        if unknown & set(told):
            return False
    return True


def roles(folder: Path, session: str | None) -> list[tuple[str, Path]]:
    """(role, folder) for every role a session working in `folder`, holding `session`'s marks,
    may see: those an area it reads inside keeps (area_roles.visible)."""
    module = corpus_module()
    named_areas = module.load_areas()
    areas = area_pairs(named_areas)
    home = resolved(folder)
    seen = area_roles.reach_from(home, areas, work_reads.named(home)) | set(marks(session) if session else [])
    shown = area_roles.visible(module.kept_roles(named_areas), seen,
                               lambda name, owner: module.within(name, owner, named_areas),
                               module.outward_roles(named_areas))
    return [(name, place) for name, place, _ in shown]


def area_pairs(named_areas: dict[str, list[Path]]) -> area_roles.Areas:
    """The areas as (name, root) pairs, the form `area_roles` and `ticket_places` take."""
    return [(name, root) for name, roots in named_areas.items() for root in roots]


def marks_of(session: str) -> set[str]:
    """The areas read inside by every session `session` names (an id or a name): none for a name no
    session carries."""
    return set().union(*[set(marks(s)) for s in receivers(session)] or [set()])


def place_boundaries(folder: Path) -> set[str]:
    """The areas a ticket folder lies in most closely, and those around them."""
    return ticket_places.boundaries(resolved(folder), area_pairs(corpus_module().load_areas()))


def place_carried(folder: Path) -> list[str]:
    """The boundaries of a ticket folder whose text it may hold although they lie around the area it is in
    most closely: those the `_carries` lines of that area name (a name, or a glob over names; the lines are
    read where a commit reads them, `corpus-scan.py`). Only a boundary the place's reader has read inside
    counts, so what the line names and the reader has not read stays out."""
    named = corpus_module().load_areas()
    carries = corpus_module().load_carries(named)
    areas = area_pairs(named)
    own = area_roles.innermost(resolved(folder), areas)
    patterns = [pattern for name in own for pattern in carries.get(name, ())]
    return sorted(name for name in place_boundaries(folder) - own
                  if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns))


def place_for(session: str, typed: str | None, work_folder: Path | None = None) -> tuple[int, str]:
    """(exit status, the folder or the line why) for a ticket opened by `session`, that holds what
    the operator typed in `typed`. With `work_folder`, the areas holding the folder `session` works in
    count as read too: a tab inside an area that has read nothing yet still writes its name and tier
    inside it. The names the folder's reads file gives do not count: they are areas the session may
    read, and a ticket carries only what it has read, so a reads file naming many areas (`client-*`)
    would leave every ticket of the tab in no one place."""
    try:
        read = marks_of(session) | (marks_of(typed) if typed else set()) | \
            (reached_in(work_folder) if work_folder else set())
        return 0, str(ticket_places.place_for(read, area_pairs(corpus_module().load_areas())))
    except ticket_places.PlaceError as error:
        return error.status, error.why
    except (OSError, ValueError) as error:
        return ticket_places.CANNOT_JUDGE, f"the areas could not be read: {error}"


def judge_place(folder: Path, payload: Path) -> tuple[int, str]:
    """(exit status, the line why) for a message written into the ticket folder `folder`, which
    stands for a reader that has read inside the folder's boundaries, and that takes the text of the
    boundaries around its area that the area's `_carries` line names (`place_carried`)."""
    name = f"place:{resolved(folder)}"
    try:
        wanted = place_boundaries(folder)
        takes = place_carried(folder)
    except (OSError, ValueError) as error:
        return ticket_places.CANNOT_JUDGE, f"not sent to {name}: the areas could not be read ({error})"
    return judge_for(name, payload, [sorted(wanted)], takes)


def reached(work_folder: Path, *, with_reads_file: bool = True) -> set[str]:
    """The areas a session working in `work_folder` may read inside without having read there: the
    areas holding the folder and those around them, and (`with_reads_file`) the areas its reads file
    names, a glob in it (`client-*`) standing for every area it matches. Only names areas.txt has."""
    home = resolved(work_folder)
    areas = area_pairs(corpus_module().load_areas())
    found = area_roles.reach_from(home, areas, work_reads.named(home) if with_reads_file else ())
    return set(found) & {name for name, _ in areas}


def readable(session: str, work_folder: Path | None) -> set[str]:
    """The areas `session` may read inside: those it has, and those the folder it works in reaches
    (without one, the folder its running record says it started in)."""
    home = work_folder or next((Path(row["cwd"]) for row in running()
                                if row["sessionId"] == session and row.get("cwd")), None)
    return set(marks(session)) | (reached(home) if home else set())


def covers_place(to: str, folder: Path, work_folder: Path | None) -> bool:
    """Whether every session `to` names may read every boundary of the ticket folder `folder`
    (the areas around a read area count as read, as in `covers`)."""
    named_areas = corpus_module().load_areas()
    wanted = place_boundaries(folder)
    for session in receivers(to) or [None]:
        read = readable(session, work_folder) if session else set()
        if wanted & set(corpus_module().unknown_areas(sorted(read), named_areas)):
            return False
    return True


def places(session: str | None) -> list[Path]:
    """Every folder a ticket sits in; with `session`, those whose boundaries it may read."""
    found = ticket_places.all_places(area_pairs(corpus_module().load_areas()))
    return [p for p in found if session is None or covers_place(session, p, None)]


def argument_parser() -> argparse.ArgumentParser:
    """The options peers.py takes: main reads them, and the platform check of the client's settings reads
    their names from here (scripts/_internal/client_checks.py)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--to", help="the receiving session: its id, or its name")
    parser.add_argument("--text", type=Path, help="a file holding the message")
    parser.add_argument("--covers", metavar="SESSION", help="exit 0 when the receiver knows every area this "
                        "sending session has read inside (its name may be shown to it), 1 when not")
    parser.add_argument("--typed-in", metavar="SESSION", help="the session the operator typed in (its id, or "
                        "its name). With --place-for the areas it has read inside count towards the folder; with "
                        "--to and --to-place it is accepted and the text is judged like any message")
    parser.add_argument("--from", dest="sender", metavar="SESSION", help="with --to --text: the session that "
                        "sends the message (its id); with --from-folder, a message that passes is kept as words "
                        "of the area that session works for")
    parser.add_argument("--from-folder", type=Path, help="the folder the sending session works in")
    parser.add_argument("--roles", action="store_true", help="print the roles a session working in --folder "
                        "may see, one `<role>\\t<folder>` per line")
    parser.add_argument("--folder", type=Path, help="with --roles: the folder the viewing session works in; "
                        "with --to --text and --to --covers: the folder the receiving session works in; "
                        "with --covers-place: the folder the receiving session works in; "
                        "with --place-for: the folder the opening session works in")
    parser.add_argument("--session", help="with --roles: the viewing session, whose marks count too; "
                        "with --places: only the folders this session may read")
    parser.add_argument("--place-for", metavar="SESSION", help="print the folder a ticket opened by this "
                        "session sits in")
    parser.add_argument("--to-place", metavar="FOLDER", type=Path, help="judge --text as a message written "
                        "into this ticket folder")
    parser.add_argument("--covers-place", metavar="FOLDER", type=Path, help="exit 0 when the --to session may "
                        "read every boundary of this ticket folder, 1 when not")
    parser.add_argument("--places", action="store_true", help="print every folder tickets sit in")
    return parser


def main() -> int:
    parser = argument_parser()
    args = parser.parse_args()
    if args.roles:
        if args.folder is None:
            parser.error("--roles needs --folder")
        for name, place in roles(args.folder, args.session):
            print(f"{name}\t{place}")
        return 0
    if args.places:
        for place in places(args.session):
            print(place)
        return 0
    if args.place_for:
        status, said = place_for(args.place_for, args.typed_in, args.folder)
        print(said, file=sys.stdout if status == 0 else sys.stderr)
        return status
    if args.covers_place:
        if not args.to:
            parser.error("--covers-place needs --to")
        return 0 if covers_place(args.to, args.covers_place, args.folder) else 1
    if args.to_place:
        if args.text is None:
            parser.error("--to-place needs --text")
        status, why = judge_place(args.to_place, args.text)
        if why:
            print(f"peers: {why}", file=sys.stderr)
        return status
    if not args.to:
        parser.error("give --to")
    if args.covers:
        return 0 if covers(args.to, args.covers, args.folder) else 1
    if args.text is None:
        parser.error("give --text, or --covers")
    status, why = judge(args.to, args.text, args.folder)
    if why:
        print(f"peers: {why}", file=sys.stderr)
    sender = args.sender or args.typed_in
    if status == 0 and sender and args.from_folder:
        if not_kept := record_relay(sender, args.from_folder, args.text):
            print(f"peers: not kept as words of the sender's area: {not_kept}", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
