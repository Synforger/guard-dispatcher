#!/usr/bin/env python3
"""Judge a payload sent to a named destination the way a push is judged.

A service or a host has no folder to tell which area it sits in, so where each destination sits
is declared per machine in `$GUARD_CONFIG_DIR/destinations.txt`, one line per destination, the
first match winning:

    <pattern>   <area> [+<area>]... | outside | block | unmarked   [order]

The pattern is a glob over the destination's name: a tool name (`mcp__*drive*`, `Artifact`) or
`host:<host name>` for a network send (`host:*.example.com`). `block` refuses every send to it,
whatever it carries; a call that only reads through it still passes, except at an endpoint of this
machine (`local:`), where a block refuses reads too. A line naming an unknown area stops every send until it is fixed.

A `+<area>` word after the line's area lets the destination take that area's text too: an area
within the line's own, whose text is then judged there as it would be at a destination inside it
(its documents and its identifier shapes pass; those of every other area within still do not). It
widens what may be sent there and nothing else: who reads inside by reaching the destination, and
which word list it gets, stay the line's area's. One naming anything but an area within the line's
own, standing after `order`, or on an `outside`, `block`, `unmarked` or `repo:` line stops every
send until it is fixed. In an area's own destinations.txt such a word is left out and named
(`corpus-scan.py --settings`), and the rest of its line is read.

An endpoint of this machine may be given to someone instead. `local:<port><path> <area>` is the area's:
besides the scan of what a call sends there, the entry guard counts every call that reaches it, a read
or a send, as reading inside the area, as it counts a file read in the area's folder.
`local:<port><path> unmarked` is written only by a session that has read inside no area, counting the
call itself: what it holds is read by everyone and marks nobody. `unmarked` stands only on a `local:`
line, and nothing sent there is scanned. The entry guard judges both (agent-hooks' local_doors.py).

A third word `order` holds the destination's sends until the operator orders each one: the entry
point that sees the call decides whether it was ordered (agent-hooks' order.py). Reading through it
and drafting in it need no order. What reaches people there passes the operator's eyes first (the
shown call, or the draft the operator sends), so its payload gets the word list and not the
private-document scan: the operator reads the text that goes, and the words the agent may write
without knowing (a handle, a name) are still stopped. `block order` and any other third
word stop every send until the line is fixed.

On a `repo:` line `order` means something else: a push that rewrites that repository's history
(`--force`, `--force-with-lease`, `+<refspec>`, a force set in a config) passes only on the
operator's approval, shown in a ```guard block; every other push goes as before. Both entry points
see it: area-guard.py before the command runs, and the pre-push hook for a force it did not see.

A host written as a number (a decimal IPv4 address, an IPv6 one in any spelling) is also read as
the address it is, and so is a `host:` line written as one. That reading only blocks: where the
first line naming the address is a `block`, the send is blocked; it never places a send in an area.

A destination no line names is undeclared and passes unscanned: the guard stops what it knows
leaves an area, and a server or a service at work (a build machine, an internal API) is not
stopped for being unlisted. What publishes to the internet or to a personal account is outside
every area without a line (DEFAULTS: the Artifact tools, the same tools served over MCP
(`mcp__claude-artifacts__*`), WebFetch, WebSearch, claude.ai's connectors, RemoteTrigger, DesignSync and
SendToProject); a line in the file overrides it. A WebFetch is named by the host it reads
(`host:<host>`) when a `host:` line names that host, so a site sits where its line puts it: the
company's own pages take the company's words (`host:*.example.com company`).

The pattern `browser:<host>` names the page a browser tool types into (see agent-hooks'
outgoing.py): `browser:*.example.com company`. The pattern `app:<name>` names an application an
`osascript` script sends Apple events to, in lower case: `app:calendar personal`.

The pattern `file:<path>` names a file the agent leaves on this machine for the operator to hand to
people (`file:~/handout/* company`; `~` stands for the home folder, and `*` reaches into
subfolders). The entry point judges a file tool's write there before it is made, and every file
there that changed during any other call after it (agent-hooks' handed.py). What lands there
reaches people through the operator's hands, so it gets the destination's word list and not the
private-document scan, as a send held to `order` does.

The payload is compared by the private-document scan (`corpus-scan.py --dest-area`) with the
areas the destination sits outside of; a destination outside every area also gets the word-list
scan (`anon-scan.sh`), as a public repository does, and one inside an area gets that area's own
word list when the machine keeps one next to the master (`company.txt` beside `master.txt`).

A company's name is public, and is on the word list all the same. In a web search and a fetch
(`--web-lookup`) a hit of the word list whose whole text is a line of public-names.txt, beside
destinations.txt, is not counted. A longer hit, a hit of any other word and the private-document
scan stand as for every other send.

The ids a call names objects of the service by (`--handles`: the file to read, the page to write
to) are not text it carries there: the service already holds what they name. They get the word
list and not the private-document scan, which would take an id a private document links to for a
run of that document.

Usage:
    send-scan.py --dest NAME --text FILE [--handles FILE] [--reading] [--web-lookup]
                                           exit 0 passes, 1 refuses (one line why), 2 cannot judge
    send-scan.py --where NAME              print where NAME sits: an area, outside, block or undeclared
                                           (followed by ` order` when its sends need one)
    send-scan.py --file-patterns           print the `file:` patterns of the lines, one per line

Another session of the operator's agents is a destination too, and no line declares it: it sits in
the areas it has read inside, which the entry point that knows the sessions passes
(`--session-areas`, see agent-hooks' peers.py). Its payload gets the private-document scan and no
word list, since only the operator's agents read it:

    send-scan.py --dest NAME --text FILE --session-areas AREAS   AREAS joined by commas, empty for none
                 [--session-takes AREAS]   of them, the areas whose text it takes though they lie around the one it sits in
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "_common"))
import guard_places  # noqa: E402
import host_numbers  # noqa: E402
import words_file  # noqa: E402

DESTINATIONS = guard_places.setting("destinations.txt")
# Names anyone may read, one a line: not counted by the word list in a web search or a fetch.
PUBLIC_NAMES = guard_places.setting("public-names.txt")
CORPUS = HERE.parent / "corpus/corpus-scan.py"
ANON = HERE.parent / "words/anon-scan.sh"
# The operator's word lists: master.txt, and one per area that has its own readers (`company.txt`
# for the company, which works under real names but keeps the operator's handles out).
WORD_LISTS = guard_places.words_folder()
OUTSIDE = "outside"
BLOCK = "block"
UNMARKED = "unmarked"
UNDECLARED = "undeclared"
ORDER = "order"
# How many word-list hits a refusal shows; the rest are counted.
SHOWN_HITS = 5
# The seconds the private-document scan is given: corpus-scan.py waits for a walk only in what is
# left of them (--budget), so a scan that first reads many changed documents still answers in time.
DOCUMENT_SCAN_SECONDS = 120
# Destinations outside every area with no line in destinations.txt: they publish to the internet
# (a search, a fetched URL) or to the operator's personal account on claude.ai. The Artifact tools
# reach a session either built in or through an MCP server of their own, under either spelling.
# word_table.py names the same patterns.
DEFAULTS = [(pattern, OUTSIDE, False, ()) for pattern in (
    "Artifact*", "mcp__claude[-_]artifacts__*", "WebFetch", "WebSearch", "mcp__claude_ai_*",
    "RemoteTrigger", "DesignSync", "SendToProject")]


# Names for what stays on this machine: a service on the loopback host (`local:<port><path>`), a
# tmux session typed into (`tmux:<session>`) and a file left for the operator (`file:<path>`).
# Nothing leaves the machine through them, so a catch-all line (`* outside`) does not reach them:
# only a line that names the kind does.
FILE = "file:"
HOST = "host:"
LOCAL = "local:"
ON_THIS_MACHINE = (LOCAL, "tmux:", FILE)


def file_name(path: Path) -> str:
    """The destination name of a file: `file:` and its path, the home folder spelled `~`."""
    home = Path.home()
    return f"{FILE}~/{path.relative_to(home)}" if home in path.parents else f"{FILE}{path}"


def lines_as_written() -> list[list[str]]:
    """The words of each line of the machine's destinations.txt and of every area's own, without
    judging them: a cheap look, made on every call, for whether the call has to be read at all."""
    files = [DESTINATIONS]
    areas = guard_places.setting("areas")
    if areas.is_dir():
        files += [d / "destinations.txt" for d in areas.iterdir() if d.is_dir() and not d.name.startswith((".", "_"))]
    found = []
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        found += [words for line in lines if (words := line.split("#", 1)[0].split())]
    return found


def file_patterns() -> list[str]:
    """The `file:` patterns of the lines, as written: whether any file is a destination at all, asked
    before every call's writes are looked at. Where a matching file sits is decided by find()."""
    return [words[0] for words in lines_as_written() if words[0].lower().startswith(FILE)]


def gives_local_endpoints() -> bool:
    """Whether any line gives an endpoint of this machine to an area or to `unmarked`."""
    return any(len(words) > 1 and words[0].lower().startswith(LOCAL) and words[1] not in (BLOCK, OUTSIDE)
               for words in lines_as_written())


def file_matches(name: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(name.lower(), p.lower()) for p in patterns)


class Broken(Exception):
    """destinations.txt (or areas.txt) cannot be read as written."""


_CORPUS = None


def corpus_module():
    """corpus-scan.py, loaded once: it reads the areas and their own settings."""
    global _CORPUS
    if _CORPUS is None:
        spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
        _CORPUS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_CORPUS)
    return _CORPUS


def area_roots() -> dict[str, list[Path]]:
    """The folders of each area, by name; none when the machine has no areas.txt."""
    areas = guard_places.setting("areas.txt")
    try:
        return corpus_module().load_areas(areas) if areas.is_file() else {}
    except ValueError as error:
        raise Broken(str(error)) from error


def area_names() -> set[str]:
    return set(area_roots()) - corpus_module().UNSCANNED


def words_hint() -> str:
    """The line a word-list refusal shows under its hits: the word table to read (words_file.hint)."""
    try:
        named = corpus_module().load_areas(guard_places.setting("areas.txt"))
    except Exception:  # noqa: BLE001 — areas that cannot be read place no session; the line names the folder
        named = None
    return words_file.hint(named)


def rules() -> list[tuple[str, str, bool, tuple[str, ...]]]:
    """(pattern, where it sits, whether its sends need the operator's order, the areas within it
    whose text it takes too), in the file's order."""
    areas = area_roots()
    module = corpus_module()
    known = set(areas) - module.UNSCANNED
    out = []
    machine = DESTINATIONS.read_text(encoding="utf-8").splitlines() if DESTINATIONS.is_file() else []
    for n, line in enumerate(machine, start=1):
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        words, taken, refused = module.destination_takes(words, areas)
        if len(words) not in (2, 3) or (words[1] not in (OUTSIDE, BLOCK, UNMARKED) and words[1] not in known):
            raise Broken(f"{DESTINATIONS}:{n} is not `<pattern> <area|outside|block|unmarked> [+<area>]... [order]` "
                         f"with a known area")
        if refused:
            raise Broken(f"{DESTINATIONS}:{n}: {refused[0]}")
        ordered = len(words) == 3
        if words[1] == UNMARKED and (ordered or not words[0].lower().startswith(LOCAL)):
            raise Broken(f"{DESTINATIONS}:{n}: `unmarked` stands only on a `local:` line, with no third word")
        if ordered and words[2] != ORDER:
            raise Broken(f"{DESTINATIONS}:{n} ends with `{words[2]}`: the only third word is `order`")
        if ordered and words[1] == BLOCK:
            raise Broken(f"{DESTINATIONS}:{n} is `block order`: a blocked destination takes no send to order")
        out.append((words[0], words[1], ordered, taken))
    # Then the lines each area keeps for itself (areas/<area>/destinations.txt): a destination it
    # places inside itself or blocks, ahead of the defaults. A line reaching outside is not read.
    if module.area_folders():
        try:
            out += module.kept_destinations(module.load_areas(guard_places.setting("areas.txt")))
        except ValueError as error:
            raise Broken(str(error)) from error
    return out


def remote_place(name: str) -> tuple[str, str | None]:
    """For `host:<host>:<path>` (a send to a path on another machine): (`host:<host>`, the area of
    the innermost root on that machine holding the path, or None). Anything else: (name, None)."""
    if not name.lower().startswith("host:") or name.count(":") < 2:
        return name, None
    host, _, path = name[len("host:"):].partition(":")
    spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    areas = guard_places.setting("areas.txt")
    try:
        remote = module.load_remote_areas(areas) if areas.is_file() else []
    except ValueError as error:
        raise Broken(str(error)) from error
    return f"host:{host}", module.remote_area(host, path, remote)


def find(name: str) -> tuple[str, bool]:
    """(where name sits, whether its sends need the operator's order), as placed() decides them."""
    return placed(name)[:2]


def placed(name: str) -> tuple[str, bool, tuple[str, ...]]:
    """(where name sits, whether its sends need the operator's order, the areas within that place
    whose text it takes too): the first line that matches.
    A path on another machine sits in the area of the root holding it; its order, and where a path
    in no root sits, come from the machine's own line (`host:<host>`). What that leaves open is
    blocked when the address the name is a spelling of is (blocked_by_number)."""
    machine, area = remote_place(name)
    lines = rules() + DEFAULTS
    target, ordered, taken = first_line(machine, lines)
    if area is not None:
        # The line's `+` words are about the line's own area: a root in another one takes none.
        return area, ordered, taken if area == target else ()
    if target != BLOCK and blocked_by_number(name, lines):
        return BLOCK, False, ()
    return target, ordered, taken


def first_line(name: str, lines: list[tuple[str, str, bool, tuple[str, ...]]]) -> tuple[str, bool, tuple[str, ...]]:
    """What the first line matching name as it is written says."""
    kind = next((k for k in ON_THIS_MACHINE if name.lower().startswith(k)), None)
    for pattern, target, ordered, taken in lines:
        if kind and not pattern.lower().startswith(kind):
            continue
        if fnmatch.fnmatchcase(name.lower(), pattern.lower()):
            return target, ordered, taken
    return UNDECLARED, False, ()


def blocked_by_number(name: str, lines: list[tuple[str, str, bool, tuple[str, ...]]]) -> bool:
    """Whether a name is a spelling of an address whose first line is a block (host_numbers)."""
    if not name.lower().startswith(HOST):
        return False

    def names_it(pattern: str, number) -> bool:
        if pattern.lower().startswith(HOST):
            return host_numbers.matches(pattern[len(HOST):], number)
        return fnmatch.fnmatchcase(f"{HOST}{number}", pattern.lower())

    return any(next((target for pattern, target, *_ in lines if names_it(pattern, number)), None) == BLOCK
               for number in host_numbers.of_destination(name[len(HOST):]))


def host_named(name: str) -> bool:
    """Whether a `host:` line names this host (`host:<host>`). A fetch is named by the host it
    reads only then: a line for every destination (`*`) or for the tool itself does not move it."""
    lines = rules()
    return any(p.lower().startswith(HOST) and fnmatch.fnmatchcase(name.lower(), p.lower()) for p, *_ in lines) \
        or blocked_by_number(name, lines)


def where(name: str) -> str:
    return find(name)[0]


def needs_order(name: str) -> bool:
    return find(name)[1]


def judge(name: str, payload: Path, reading: bool = False, handles: Path | None = None,
          web_lookup: bool = False) -> tuple[int, str]:
    """(exit status, the line why) for a payload bound for `name`. A reading call to a destination
    blocked for sending is judged as outside every area: reading through it still works, except at
    an endpoint of this machine (`local:`), which a block closes to reads as well. `handles`
    holds the ids the call names the service's objects by: read against the word list only.
    `web_lookup` says the call is a web search or a fetch: the public names pass the word list."""
    try:
        destination, held, taken = placed(name)
    except Broken as broken:
        return 2, f"{broken}; nothing is sent until it is fixed"
    if destination in (UNDECLARED, UNMARKED):
        return 0, ""      # who may write an `unmarked` one is the entry guard's to judge: it knows the session
    if destination == BLOCK and name.lower().startswith(LOCAL):
        # An endpoint of this machine answers whatever it holds: a list it serves, a screen it
        # streams. Reading it is an action there, so a blocked one is closed to reads too.
        return 1, f"{name} is blocked for sending and reading ({DESTINATIONS}): it is an endpoint of this machine"
    if destination == BLOCK and reading:
        destination = OUTSIDE
    if destination == BLOCK:
        return 1, f"{name} is blocked for sending ({DESTINATIONS}); reading through it still works"
    place = "outside every area" if destination == OUTSIDE else f"in {destination}"
    env = dict(os.environ)
    # A destination outside every area gets the operator's word list; one inside an area gets that
    # area's own list when the machine has one (a service the company reads takes real names, not
    # the operator's handles), and none otherwise.
    area_words = WORD_LISTS / f"{destination}.txt" if destination != OUTSIDE else None
    if area_words is not None and area_words.is_file():
        env["ANON_WORDS_FILE"] = str(area_words)
    if (destination == OUTSIDE or env.get("ANON_WORDS_FILE") == str(area_words)) and ANON.is_file():
        import subprocess   # loaded where it is used: the agent's entry guard reads this file on every call
        words = {}
        master = guard_places.master_words()
        # Outside, the folder the call is typed in does not choose the list (its `guard.wordlist` would).
        if destination == OUTSIDE and not env.get("ANON_WORDS_FILE") and master.is_file():
            words["ANON_WORDS_FILE"] = str(master)
        passed = ["--pass-words", str(PUBLIC_NAMES)] if web_lookup and PUBLIC_NAMES.is_file() else []
        try:
            r = subprocess.run(["bash", str(ANON), *passed], capture_output=True, text=True, timeout=60,
                               env={**env, **words, "ANON_SHOW_MATCH": "1",
                                    "ANON_SCAN_PATHS": "\n".join(map(str, filter(None, (payload, handles))))})
        except subprocess.TimeoutExpired:
            return 2, (f"not sent to {name}: the word-list scan did not finish within 60s -- refused "
                       f"because it could not be judged in time, not because of what it found")
        except OSError as error:
            return 2, f"not sent to {name}: the word-list scan could not run ({error})"
        if r.returncode != 0:
            # Which word was hit, ahead of the one line why, as the private-document scan does: the
            # agent that wrote it rewrites that word, not a guess at it.
            for line in word_hits(r.stdout, payload, handles):
                print(f"    {line}", file=sys.stderr)
            print(f"    {words_hint()}", file=sys.stderr)
            return 1, f"not sent to {name} ({place}): it carries a flagged identifier (word list)"
    if (held and not reading) or name.lower().startswith(FILE):
        # 人に届く前に operator が中身を見る (= 指示の枠に出した呼び、 operator が送る下書き、 operator が
        # 渡す file)。 資料の写しは operator の目が守り、 ここで照合しない (= 禁止語は上で照合済み)。
        # 読む呼びは指示を経ずに通り operator の目に触れないので、 指示の要る送り先でも照合する
        return 0, ""
    return documents(name, place, "OUTSIDE" if destination == OUTSIDE else destination, payload, env,
                     f"Replace the text, or declare where it sits in {DESTINATIONS}", taken)


def word_hits(printed: str, payload: Path, handles: Path | None) -> list[str]:
    """The word-list scan's hits (`<file>:<line>:<word>\t<text around it>`, ANON_SHOW_MATCH) as
    lines naming the word and where it sits in what is sent, the first SHOWN_HITS of them."""
    found = []
    for line in printed.splitlines():
        for label, source in ((f"{payload}:", "line"), (f"{handles}:", "id on line") if handles else (None, None)):
            if label and line.startswith(label):
                where, _, rest = line[len(label):].partition(":")
                word, _, around = rest.partition("\t")
                found.append(f"{source} {where}: word list {word!r} in {around[:80]!r}")
                break
    shown = found[:SHOWN_HITS]
    return shown + ([f"... and {len(found) - SHOWN_HITS} more"] if len(found) > SHOWN_HITS else [])


def documents(name: str, place: str, dest_area: str, payload: Path, env: dict, remedy: str,
              taken: tuple[str, ...] = ()) -> tuple[int, str]:
    """The private-document scan of a payload bound for a place in `dest_area` (corpus-scan's
    `--dest-area`: an area, several joined by commas, or OUTSIDE), which takes the text of the
    areas `taken` too (`--takes`)."""
    import subprocess
    takes = ["--takes", ",".join(taken)] if taken else []
    try:
        r = subprocess.run(["python3", str(CORPUS), "--text", str(payload), "--dest-area", dest_area,
                            *takes, "--budget", str(DOCUMENT_SCAN_SECONDS)],
                           capture_output=True, text=True, timeout=DOCUMENT_SCAN_SECONDS, env=env)
    except subprocess.TimeoutExpired:
        return 2, (f"not sent to {name}: the private-document scan did not finish within {DOCUMENT_SCAN_SECONDS}s -- "
                   f"refused because it could not be judged in time (often many documents "
                   f"changed since the last look, read first), not because of what it found")
    except OSError as error:
        return 2, f"not sent to {name}: the private-document scan could not run ({error})"
    if r.returncode == 1:
        # Which run was hit, as the scan found it, ahead of the one line why: whoever wrote the
        # payload rewrites that run, not a guess at it.
        for line in r.stderr.splitlines():
            if line.startswith("    "):
                print(line, file=sys.stderr)
        return 1, (f"not sent to {name} ({place}): it carries text from a private area the destination "
                   f"is outside of. {remedy}")
    if r.returncode != 0:
        said = (r.stderr.strip().splitlines() or [""])[-1].removeprefix("[corpus] ")
        return 2, f"not sent to {name}: the private-document scan could not judge it" + (f" ({said})" if said else "")
    return 0, ""


def judge_session(name: str, payload: Path, read_inside: list[str], taken: tuple[str, ...] = ()) -> tuple[int, str]:
    """(exit status, the line why) for a payload bound for another session of the operator's
    agents, which has read inside `read_inside` (none: it sits outside every area). `taken` names
    areas among them whose text the destination takes although they lie around the one it sits in
    (a place that an area's `_carries` line lets hold them: peers.py), as a destination line's
    `+<area>` word does.

    The session sits where it has read: text of those areas, and of an area around them, tells
    it nothing new, and it can write only inside them. Text of any other area would be carried
    to wherever that session may write, so it is refused, and so is a name of an area it has not
    read inside, nor around (the folders' names the area goes by: corpus-scan's `area_words`).
    The operator's word list does not apply: only the operator's agents read the message, and what
    one of them sends on is judged where it leaves."""
    try:
        known = area_names()
    except Broken as broken:
        return 2, f"{broken}; nothing is sent until it is fixed"
    if stale := sorted(set(read_inside) - known):
        return 2, (f"not sent to {name}: it has read inside {', '.join(stale)}, which {guard_places.setting('areas.txt')} "
                   f"no longer names, so where it sits cannot be judged")
    place = f"a session that has read inside {', '.join(sorted(read_inside))}" if read_inside \
        else "a session that has read inside no area"
    status, why = documents(name, place, ",".join(sorted(read_inside)) or "OUTSIDE", payload,
                            dict(os.environ),
                            "Replace the text with words of your own", taken)
    if status:
        return status, why
    # The names of the areas it does not know are not told it either: a client's name in a message
    # to a session that has not read the client says where the sender works.
    text = payload.read_text(encoding="utf-8", errors="replace")
    try:
        named = corpus_module().named_areas(text, read_inside)
    except ValueError as error:
        return 2, f"{error}; nothing is sent until it is fixed"
    if named:
        # Where each name stands, as its writer wrote it: the writer finds it without cutting the text
        # down, and learns no area's own name (a word only says that it names one, as the refusal does).
        places = corpus_module().name_places(text, [word for _, word in named])
        shown = ", ".join(f"line {line} {written!r}" for line, written in places[:SHOWN_HITS])
        more = f" and {len(places) - SHOWN_HITS} more" if len(places) > SHOWN_HITS else ""
        for line, written in places:
            print(f"    line {line}: {written!r}", file=sys.stderr)
        return 1, (f"not sent to {name} ({place}): it names {corpus_module().areas_count({a for a, _ in named})} "
                   f"that session has not read inside ({shown}{more}). Write it without the name")
    return 0, ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dest", help="the destination's name (a tool name, or host:<name>)")
    parser.add_argument("--text", type=Path, help="a file holding the payload")
    parser.add_argument("--where", metavar="NAME", help="print where NAME sits")
    parser.add_argument("--handles", type=Path, help="a file holding the ids the call names the service's "
                        "objects by: read against the word list, not against the private documents")
    parser.add_argument("--reading", action="store_true", help="the payload is a reading call's own strings")
    parser.add_argument("--web-lookup", action="store_true", help="the call is a web search or a fetch: "
                        "the names public-names.txt lists pass the word list")
    parser.add_argument("--session-areas", metavar="AREAS", help="the destination is another agent session that "
                        "has read inside these areas (joined by commas; empty for none)")
    parser.add_argument("--session-takes", metavar="AREAS", default="", help="with --session-areas: the areas "
                        "among them whose text the destination takes although they lie around the one it sits in "
                        "(joined by commas)")
    parser.add_argument("--file-patterns", action="store_true", help="print the `file:` patterns of the "
                        "destination lines, one per line")
    args = parser.parse_args()
    if args.file_patterns:
        for pattern in file_patterns():
            print(pattern)
        return 0
    if args.session_areas is not None:
        if not (args.dest and args.text):
            parser.error("give --dest and --text with --session-areas")
        status, why = judge_session(args.dest, args.text, [n for n in args.session_areas.split(",") if n],
                                    tuple(n for n in args.session_takes.split(",") if n))
        if why:
            print(f"send-scan: {why}", file=sys.stderr)
        return status
    if args.where:
        try:
            target, ordered = find(args.where)
            print(f"{target} {ORDER}" if ordered else target)
        except Broken as broken:
            print(f"send-scan: {broken}", file=sys.stderr)
            return 2
        return 0
    if not (args.dest and args.text):
        parser.error("give --dest and --text, or --where")
    status, why = judge(args.dest, args.text, args.reading, args.handles, args.web_lookup)
    if why:
        print(f"send-scan: {why}", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
