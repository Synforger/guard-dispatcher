#!/usr/bin/env python3
"""corpus-scan — stop text copied out of private documents from leaving its area.

The word list catches names someone thought to write down. Text copied from a
real document -- a sentence from a slide, a row of a table -- is on no list.
This scanner compares what is about to be sent with the documents themselves.

Areas are defined on this machine only (never in a repository). The places below are the ones
used when the guard runs on its own; under a platform root the same files sit in
`<root>/config/guard/boundaries/` (allow.txt in `exit/`, background.txt named public.txt), and
`_common/guard_places.py` holds every place:

    ~/.config/guard/areas.txt
        <name> <path> [<path> ...]     one area per line; nested paths belong
                                       to the innermost area
        <prefix>* <path>/* ...         one area per sub-folder of <path>, named
                                       <prefix><folder> (= a client folder made
                                       tomorrow is an area from the moment it exists)
        <name> <path>/* ...            every sub-folder of <path> joins <name>, one
                                       made tomorrow too (hidden folders do not)
        <name> host:<host>:<path> ...  a folder on another machine (`host:build1:/srv/x`)
                                       joins <name>: what is sent there is judged as sent
                                       into <name>, and naming it marks an agent session
                                       (the agent hooks). Its text is not on this machine,
                                       so it is not scanned; <name> needs a folder here too
        _outside <path> ...            folders in no area, whatever holds them
                                       (a personal folder on the company's machine)
        _exempt <path> ...             repositories that are never scanned
        _carries <area> <other> ...    a repository inside <area> that has no remote may
                                       be committed to with the text of the areas named
                                       (a glob names several: `client-*`). Only a commit:
                                       whatever leaves that repository is judged as before
        _shows <area> <name> ...       names of <area>'s folders that may be said to any
                                       session (a folder named by an ordinary word). Only
                                       the machine's own file gives one
    ~/.config/guard/patterns/<name>.txt
        one regular expression per line (case-insensitive) for identifiers of
        that area that follow a shape: product codes, client names
    ~/.config/guard/allow.txt          phrases that are fine to send
    ~/.config/guard/ignore.txt         folders inside an area that hold no documents
                                       of it (an external corpus, build logs); a name may
                                       hold `*`, `?` or `[...]`, within that one name
    ~/.config/guard/background.txt     folders of public text and code; whatever
                                       also appears there is not specific to an
                                       area and is dropped (a table of it keeps for a
                                       week, or until a published repository's remote
                                       moves; past that a scan uses the old table while
                                       it is rebuilt apart, and a rebuild reads only
                                       the files that changed)

An area's documents are everything under its paths that holds its words:

    prose  Office (.pptx .docx .xlsx, read from their XML), PDF (pdftotext),
           SQLite (.sqlite .db, every text value of its tables), Markdown -- every run of RUN consecutive characters mostly Japanese
           (JAPANESE_SHARE), or LATIN_RUN otherwise, is a print; a sent run is
           compared only when RUN_CONTENT of its characters are kanji, katakana,
           Latin letters or digits (kana and signs alone end anyone's sentence)
    rows   CSV, TSV, plain text -- every whole row of at least that length is a
           print, and one copied row is a hit
    lines  every other file a git repository there tracks (= its code and its
           Markdown) -- every whole line of at least that length is a print, and
           CODE_LINES consecutive copied lines are a hit (a lone common line --
           an import, an idiom -- is written by the same people everywhere)

A run, a row or a line with no letter and no digit in it is no print: the separator
row of a table, a horizontal rule, a banner of signs, an empty row of a CSV say
nothing, and every document that has one holds the same one. A line of a
stylesheet is no print either (style_lines): every page sets its tables and headings
the same way.

Inside a repository only what it tracks counts (untracked output and vendored
third-party folders do not). A sent line is a hit when it holds a prose run or
is a whole printed row, and a block of CODE_LINES sent lines is a hit when each
is a whole printed line. Prints are kept per document and reused while the
document is unchanged; documents changed since the last look are found through
Spotlight and added at once. When Spotlight cannot answer (disabled, or an area
it does not index) the size and modification time each document's print was
built from are compared with what `stat` gives now instead, and only the folders
whose modification time moved are listed again (a file created, removed or
renamed changes its folder's time): a document edited, deleted or created since
the last look is caught at once without walking everything. A full walk still comes at least every six
hours (MAX_AGE), and when more than MAX_DELTA documents changed since the last one. A scan that finds
one due starts it as a process of its own and does not wait for it (DUE_WALK_WAIT): it goes on with
the tables it has just brought up to date and the walk finishes apart, so a send is judged within its
own time limit however long the walk takes. With no tables on disk that fit the areas
(a fresh cache, or areas.txt naming other areas) the build starts the same way and the scan waits for it up to
WALK_WAIT, and refuses to judge when it is not done by then; so does a scan that finds the tables built
against other settings or another table of public text. Only one process at a time walks or writes the fingerprints
(a lock file in the cache); the rest use what is already there rather than wait or walk beside it.

What is checked depends on where the text is going: every area but the
destination's own, the innermost ones that contain it. A repository inside an
area may carry that area's text; an area around it (the company around one of
its clients) is still checked, so what goes to a client does not take the
company's own text.

The destination is the GitHub repository being sent to, not the folder the
command was typed in -- a pull request opened from inside a client folder onto
a public repository leaves the client all the same:

    public on GitHub                 outside every area, whatever folder its clone is in
    private, with a local clone      where that clone lives
    private, no clone on this machine, or visibility unknown
                                     outside every area (fail-closed)
    another machine, in a root of areas.txt (`build1:/srv/acme/x.git`, `ssh://build1/srv/acme/x.git`)
                                     the area of the innermost root holding the path
    not on GitHub (a local path, another host)
                                     where the sending repository lives

    corpus-scan.py --range <from>..<to> [--dest <url>]   a push (pre-push passes the push URL;
                                          several bases come as "<to> ^<from> ^<from>")
    corpus-scan.py --text <file> --gh-argv <file>        one gh payload (gh-guard)
    corpus-scan.py --text <file> --repo <dir> --commit   what a commit adds to the repository at <dir>
                                          (pre-commit): it stays on this machine, so the areas a
                                          `_carries` line lets that repository hold are not checked
    corpus-scan.py --where [--dest <url> | --gh-argv <file>]
                                          print where the destination lives, or OUTSIDE
    corpus-scan.py --force-order --dest <url>
                                          print `order` when a push that rewrites history to <url> needs
                                          the operator's approval (the first `repo:` line that fits it
                                          ends with `order`), and nothing otherwise
    corpus-scan.py --refresh              rebuild the fingerprints now, in the folder of this version's PRINT_KEY
                                          only: run from a copy of a version before it is deployed, it builds
                                          what that version will need and leaves the running version's alone
    corpus-scan.py --refresh-public       rebuild the table of public text if it is not current, unless
                                          another process is at it (what a scan starts when it finds
                                          the table past its week)
    corpus-scan.py --status               what is configured and how fresh, naming each area and
                                          each document that could not be read, and why (for the
                                          operator)
    corpus-scan.py --summary              the same in counts, grouped by why, naming nothing (for
                                          output that an agent or a log reads: doctor, bootstrap)

Exit: 0 clean or not configured, 1 hit, 2 usage / configuration error.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import fnmatch
import importlib
import importlib.util
import itertools
import json
import os
import re
import shlex
import sys
import time
from array import array
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "_internal"))
import guard_places  # noqa: E402
import relayed_text  # noqa: E402
from path_forms import composed, holds, holds_below, line_holds, named_by, resolved  # noqa: E402
from own_conversations import own_conversation_ids, without_own_conversation_ids  # noqa: E402
from own_paths import without_own_paths  # noqa: E402
from ref_files import remote_head as head_in_files  # noqa: E402
from sorted_prints import inserted, new_to, without  # noqa: E402
from link_heads import link_heads  # noqa: E402
from read_estimate import LOUD_SECONDS, estimate, updated  # noqa: E402
from style_lines import is_style_line  # noqa: E402
import tier_files  # noqa: E402
import tier_lines  # noqa: E402


class later:
    """A module that is loaded when something of it is first used.

    This file is also read as a module, for its areas alone, by the agent's entry guard -- before
    every tool call -- and each run of it as a command pays for what it loads. What only a scan
    uses is not loaded until a scan uses it."""

    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, attribute: str):
        value = getattr(importlib.import_module(self._name), attribute)
        setattr(self, attribute, value)     # the next use finds it here, at the cost of a plain attribute
        return value


bisect, hashlib, heapq, html = later("bisect"), later("hashlib"), later("heapq"), later("html")
shutil, subprocess, tempfile = later("shutil"), later("subprocess"), later("tempfile")
unicodedata, zipfile = later("unicodedata"), later("zipfile")
sqlite_text = later("sqlite_text")
# The word-list scan: what an outward role's name is checked with (outward_name_refusals).
ANON_SCAN = Path(__file__).resolve().parents[1] / "words/anon-scan.sh"

# How many consecutive characters count as copied. Fourteen characters of
# Japanese are a phrase; twelve of English are two common words ("machine with"),
# so a run without any Japanese has to be much longer before it means anything.
RUN = int(os.environ.get("GUARD_CORPUS_RUN", "14"))
LATIN_RUN = int(os.environ.get("GUARD_CORPUS_LATIN_RUN", "40"))
# How many consecutive whole lines of an area's code or data a sent file has to hold to be a hit.
CODE_LINES = int(os.environ.get("GUARD_CORPUS_CODE_LINES", "2"))
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
# A run counts as Japanese, and so as a copy at RUN characters, when at least this share of it is
# Japanese (numerator, denominator). At a half, a short phrase of Japanese and an English name
# ("README の見出し") counted, and a common phrase of six and six stopped a push.
JAPANESE_SHARE = (2, 3)
# A sent run counts as copied only when it carries this many characters that say what it is about: a
# kanji, a katakana, a Latin letter or a digit. Fourteen characters of kana and signs around a word or
# two ("は直していません (= ") are how anyone ends a sentence, and an area's documents written by the
# same agent hold them as often as its messages do: over 3919 lines an agent wrote outside every area,
# the runs with four or fewer were all such endings but one pair of names, which its longer mentions
# still caught. Only the sent side is counted, so an area's prints stay as they are.
RUN_CONTENT = int(os.environ.get("GUARD_CORPUS_RUN_CONTENT", "5"))
CONTENT = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u30a0-\u30ffA-Za-z0-9]")


def mostly_japanese(text: str) -> bool:
    return len(JAPANESE.findall(text)) * JAPANESE_SHARE[1] >= len(text) * JAPANESE_SHARE[0]
# A letter or a digit, of any script. What holds none is ruling, not writing.
WORD = re.compile(r"[^\W_]")
# A stretch of signs and spaces long enough to hold a whole run that says nothing.
SIGNS = re.compile(r"[\W_]{%d,}" % LATIN_RUN)
# The head of a link (its scheme, host and the folders of its path written as names) is shared by
# every link to that page (link_heads). A command's options (`--format=csv`, `-i`) are written the
# same by everyone who runs the tool.
# A run that is half or more of what everyone writes the same (options and the heads of links) is how a
# command is called or where a link points, not anyone's text: `: https://drive.google.com/drive/folders`
# is the same after whatever sentence leads into it.
OPTION = re.compile(r"(?<!\S)--?[A-Za-z][^\s]*")
MAX_AGE = int(os.environ.get("GUARD_CORPUS_MAX_AGE", str(6 * 3600)))
BACKGROUND_MAX_AGE = int(os.environ.get("GUARD_CORPUS_PUBLIC_MAX_AGE", str(7 * 24 * 3600)))
# How many prints of public text are held as one set while the table is put together.
PUBLIC_RUN = 2_000_000
# How many times one refresh of the table of public text looks again at the heads of the published
# repositories: one that moved while it ran is caught up with by it, not by a process of its own.
CATCH_UP_ROUNDS = 3
# How long a refresh just started is given to take the lock of the table before another scan starts one.
SPAWN_GRACE = 30
BUILD_LOCK, PUBLIC_LOCK = "build.lock", "background.lock"
CACHE = guard_places.corpus_folder()
EXEMPT = "_exempt"
NO_AREA = "_outside"
# Names on areas.txt that hold no documents of their own.
UNSCANNED = {EXEMPT, NO_AREA}
#: Not an area: a line of areas.txt that says which other areas' text an area's repositories may hold.
CARRIES = "_carries"
#: Not an area: a line of areas.txt that says which names of an area are no secret.
SHOWS = "_shows"
#: Not an area: a line of areas.txt that gives the names an area went by before it was renamed.
FORMERLY = "_formerly"
#: A root on another machine: `host:<host>:<absolute path>` (read by load_remote_areas, not load_areas).
REMOTE = "host:"
OFFICE = {".pptx", ".docx", ".xlsx", ".pptm", ".docm", ".xlsm"}
DATABASES = {".sqlite", ".sqlite3", ".db", ".db3"}
# Documents read for their text wherever they sit and whatever their size: inside a repository an
# attachment or an app's data is the area's even when untracked, and a deck or a database is mostly
# bytes that are not its text.
ANYWHERE = OFFICE | {".pdf"} | DATABASES
# A Finder alias opens with these bytes. It holds where its original lies, not the original's words,
# and one named like a document (`report.pdf`) would be listed as a document that could not be read.
ALIAS_MAGIC = b"book\0\0\0\0"
# Aliases are a few kilobytes; a file larger than this is not looked at for one.
ALIAS_MAX_BYTES = 1 << 20
TEXT ={".md", ".csv", ".tsv", ".txt"}
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock", "poetry.lock", "uv.lock",
             "Gemfile.lock", "composer.lock", "go.sum"}
GENERATED = {".pbxproj", ".xcscheme", ".xcworkspacedata", ".storyboard", ".xib", ".plist", ".csproj", ".sln",
             ".vcxproj", ".filters", ".meta", ".uproject", ".uplugin"}
# Names of license texts (is_license_text): one of four words as the whole name or followed by `.` or `-`,
# a license followed by `_` and a digit (Boost's `LICENSE_1_0.txt`), and a notice of third-party licenses with `-`, `_` or nothing between its words. A table of data
# (DATA_TABLES) is never one.
LICENSE_FILE = re.compile(r"(?:LICENSE|LICENCE|COPYING|NOTICE)(?:[.-].*)?|LICEN[CS]E_[0-9].*", re.IGNORECASE)
DATA_TABLES = {".csv", ".tsv"}
THIRD_PARTY_NOTICES = re.compile(r"third[-_]?party[-_]?notices(?:[-_.].*)?", re.IGNORECASE)
# Folders of a repository that hold someone else's code: public text, not the area's.
VENDORED = {"vendor", "vendors", "external", "extern", "third_party", "thirdparty", "third-party", "3rdparty"}
# Raised when the code that reads or prints a document changes, so that the kept prints of an unchanged
# document are wrong. A change of a value that decides what a print holds is not one: PRINT_KEY has them.
PRINT_FORMAT = 6
# Everything that decides what a kept print holds, as one word: the format and the lengths and share
# that pick the runs. It names the folder every print is kept in and is in every document's stamp, so
# prints made with other values (GUARD_CORPUS_RUN, GUARD_CORPUS_LATIN_RUN) are never reused, only made
# again. RUN_CONTENT, CODE_LINES and MAX_FILE are left out: they act on what is sent, or on which
# documents are read, and no kept print depends on them.
PRINT_KEY = "-".join(str(value) for value in (PRINT_FORMAT, RUN, LATIN_RUN, *JAPANESE_SHARE))
# Everything that depends on the key lives in this one folder: the prints of each document, the index
# of them, the areas' tables, the summary, the table of public text and its locks. Two versions with
# other keys neither read nor write each other's folder, so a version can be built (--refresh) before
# it is deployed while the running one goes on. What does not depend on the key (the rates of reading,
# what GitHub said of a repository, where the clones lie, the scratch copies of databases) stays in CACHE.
PRINTS = CACHE / f"prints-{PRINT_KEY}"
# The name of a store of any key: the key is numbers joined by "-".
STORE_NAME = re.compile(r"prints-[0-9]+(?:-[0-9]+)*")
# A store of another key that nothing has written to for this long is dropped by the next full build.
STORE_KEEP_SECONDS = 7 * 24 * 3600
DOCS = PRINTS / "docs"
INDEX = DOCS / "index.json"
SUMMARY = PRINTS / "summary.json"
# How long each kind of document took to read, per document (read_estimate): kept apart from the
# summary, which a walk writes anew.
READ_RATES = CACHE / "read-rates.json"
# Every folder the last full walk went through, with its modification time: a file created, removed
# or renamed in a folder changes that folder's time, so the stat fallback of catch_up() finds new
# documents by listing only the folders whose time moved.
FOLDERS = DOCS / "folders.json"
# Past this many changed documents since the last full walk, a full walk is due (= the delta is still
# written, so nothing changed goes unseen until the walk folds it into the area's table).
MAX_DELTA = int(os.environ.get("GUARD_CORPUS_MAX_DELTA", "200"))
# How long the Spotlight questions (mdutil, mdfind), asked all at once, are waited for together: a
# root whose answer is not in by then counts as not answered, so a stuck indexer holds a scan this
# long at most, however many roots there are.
SPOTLIGHT_WAIT = float(os.environ.get("GUARD_SPOTLIGHT_WAIT", "30"))
# The least a question already asked is given past that time: one that has finished is still read.
SPOTLIGHT_READ = 0.05
# How long a scan waits for a walk or a build it started when the tables on disk cannot judge (none fit
# the areas, or they were merged against other settings: walk_apart, build_apart). Past it the scan goes on
# with the tables on disk, or refuses when there are none, and the walk finishes apart. A caller that gives
# the whole scan a time (--budget, send-scan.py) gets less when bringing the tables up to date has already
# used it: reading thousands of documents a checkout rewrote takes most of a minute.
WALK_WAIT = int(os.environ.get("GUARD_CORPUS_WALK_WAIT", "60"))
# How long a scan waits for a full walk that is due while the tables on disk fit the areas (past MAX_AGE, or
# more than MAX_DELTA documents changed): none. The tables catch_up() has just brought up to date judge, and
# the walk finishes apart.
DUE_WALK_WAIT = int(os.environ.get("GUARD_CORPUS_DUE_WALK_WAIT", "0"))
# What a scan given a time keeps of it for judging the text once the tables are read: under 1s on a
# machine of 156,000 documents, 20 times that.
LOOKUP_ROOM = float(os.environ.get("GUARD_CORPUS_LOOKUP_ROOM", "20"))
# How often a scan with no tables that fit looks for the ones the build started apart writes.
BUILD_POLL = 0.1
# An area this small has its table merged anew within the scan that sees one of its documents
# rewritten or deleted (well under a second); a larger one gets a full walk started apart.
SMALL_AREA = int(os.environ.get("GUARD_CORPUS_SMALL_AREA", "1000"))
# Bringing the tables up to date past this many seconds says where the time went: about 2.5 times
# the 4s it takes on a machine of 110,000 documents.
SLOW_SAY = float(os.environ.get("GUARD_CORPUS_SLOW_SAY", "10"))
# One PDF's extractor gets far less than the judgement's own budget (send-scan.py's 120s for the
# whole scan): a single huge attachment must not eat that budget, so it is marked unreadable
# instead, on its own, well before the outer timeout could fire.
PDF_TIMEOUT = int(os.environ.get("GUARD_CORPUS_PDF_TIMEOUT", "30"))
# How much of pdftotext's own message a reason keeps.
PDF_ERROR_CHARS = 100
TEXT_RUN = re.compile(r"<(?:a:|w:)?t(?:\s[^>]*)?>([^<]*)</(?:a:|w:)?t>")
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "third_party", "dist", "build",
             "target", ".fetchcontent-cache", "DerivedData", "site-packages", ".gradle", "obj", "bin",
             "Intermediate", "Binaries"}
MAX_FILE = 5_000_000
# A repository turned public is caught within this many seconds of the change.
VISIBILITY_TTL = int(os.environ.get("GUARD_VISIBILITY_TTL", "600"))
CLONES_TTL = 3600
OUTSIDE = "OUTSIDE"
#: The third word of a destination line that holds a send (a forced push, for a `repo:` line) to the operator's order.
ORDER = "order"
GITHUB_URL = [
    re.compile(r"^(?:[a-z+]+://)?(?:[^@/]+@)?github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", re.I),
    # an ssh host alias (`git@github-work:owner/repo`) still lands on github.com
    re.compile(r"^(?:ssh://)?git@github[\w.-]*[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", re.I),
    re.compile(r"^([\w.-]+)/([\w.-]+)$"),
]
GH_API_REPO = re.compile(r"^/?repos/([\w.-]+)/([\w.-]+)")
COMMENT_MARKS = re.compile(r"^\s*(?:#+|//+|/\*+|\*+|--|;+|%+|<!--|'''|\"\"\")\s*|\s*(?:\*/|-->)\s*$")


def say(message: str) -> None:
    print(f"[corpus] {message}", file=sys.stderr)


def atomic_write(path: Path, data: bytes | str, *, keep_time: float | None = None) -> None:
    """Write the whole of `path` at once: a temporary file next to it, then one rename. A reader
    never opens a half-written file, and two writers racing (one lost the lock between the check
    and the write) leave the last one's version whole, never a mix of both. `keep_time` is the
    modification time the new file carries (the old one's, when a write is not a new build)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data.encode() if isinstance(data, str) else data)
        if keep_time is not None:
            os.utime(tmp, (keep_time, keep_time))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


@contextlib.contextmanager
def lock_file(wait: bool, name: str = BUILD_LOCK):
    """The one lock a build or a catch-up takes, so several processes never write the same cache
    files at once: only the holder walks or writes; the rest read what is already there. The table
    of public text has a lock of its own (PUBLIC_LOCK): rebuilding it holds up no walk.

    Non-blocking unless `wait` (nothing usable exists yet, so there is nothing to fall back to,
    and this run must be the one that builds it). A process that loses a non-blocking race yields
    False having touched nothing -- it goes on to use whatever is already on disk."""
    PRINTS.mkdir(parents=True, exist_ok=True)
    with open(PRINTS / name, "a+") as fh:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def unreadable_reason(entry) -> str | None:
    """The reason an old-format entry (a bare path, from before this had one) or a new one
    ([path, reason]) carries, or None."""
    return entry[1] if isinstance(entry, list) and len(entry) > 1 else None


def unreadable_line(unreadable: list) -> str:
    """--summary / doctor's one line for documents that could not be read: how many, and how many
    for each reason (a time-out, a missing extractor, its exit code, ...) -- never which ones."""
    counts = Counter(unreadable_reason(e) or "could not be read" for e in unreadable)
    detail = ", ".join(f"{reason}: {n}" for reason, n in sorted(counts.items()))
    return f"{len(unreadable)} documents could not be read (see --status): {detail}"


def areas_count(names) -> str:
    """How many areas, without their names: a line printed on every push or `gh` call lands in
    whatever reads the output -- an agent's conversation, a CI log -- and an area's name names
    what it holds. A refusal still names the area, for the operator to act on."""
    n = len(names)
    return f"{n} area" + ("" if n == 1 else "s")


def expand(path: str) -> Path:
    return resolved(os.path.expanduser(os.path.expandvars(path)))


def read_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


# Settings an area keeps for itself (`areas/<area>/` beside the machine's own files), written by
# the session the operator hands them to (`agent-writes.txt`): areas.txt, destinations.txt,
# allow.txt, ignore.txt, patterns/ and reads.txt. A line there works inside the area only: a
# sub-area within its folders, a destination placed in it or blocked, a phrase fine to send of its
# text, a shape of its identifiers, a folder of it that holds none of its documents, a service
# whose reading calls read inside it or an area within it. A line that would reach
# outside the area is skipped and named (`--settings`), so a slip of the area's keeper stops
# nothing else. The machine's own files come first and win.
AREA_SETTINGS = guard_places.setting("areas")
#: "<file>: <line> -- <why>" for every line of an area's settings this process skipped.
SKIPPED: list[str] = []


def area_folders() -> list[tuple[str, Path]]:
    """(area, folder) for each area that keeps settings of its own."""
    if not AREA_SETTINGS.is_dir():
        return []
    return [(f.name, f) for f in sorted(AREA_SETTINGS.iterdir())
            if f.is_dir() and not f.name.startswith((".", "_"))]


def skip(path: Path, line: str, why: str) -> None:
    note = f"{path}: {line!r} -- {why}"
    if note not in SKIPPED:
        SKIPPED.append(note)


def inside(path: Path, roots: list[Path]) -> bool:
    """Strictly inside one of the roots: a folder of the area, not the area itself."""
    return any(holds_below(root, path) for root in roots)


def within(name: str, owner: str, areas: dict[str, list[Path]]) -> bool:
    """The owner itself, or an area all of whose folders here lie inside the owner's."""
    if name == owner:
        return True
    roots, outer = areas.get(name) or [], areas.get(owner) or []
    return bool(roots and outer) and all(inside(r, outer) for r in roots)


def kept_lines(name: str, areas: dict[str, list[Path]], of: str | None = None) -> list[tuple[str, Path, str]]:
    """(owner, file, line) of `name` (a file of an area's settings) in every area's folder that is
    an area here, or in the folders of the areas `of` lies within when it is given."""
    out = []
    for owner, folder in area_folders():
        path = folder / name
        lines = read_lines(path)
        if not lines:
            continue
        if owner not in areas or owner in UNSCANNED:
            for line in lines:
                skip(path, line, f"{owner} is no area")
            continue
        if of is None or within(of, owner, areas):
            out += [(owner, path, line) for line in lines]
    return out


def _areas_of(lines: list[str]) -> dict[str, list[Path]]:
    explicit: dict[str, list[Path]] = {}
    templates: list[tuple[str, list[Path]]] = []
    for line in lines:
        parts = shlex.split(line, comments=True)
        # `_carries`, `_shows` and `_formerly` give names, not paths: load_carries, load_shown, load_renames
        if len(parts) < 2 or parts[0] in (CARRIES, SHOWS, FORMERLY):
            continue
        # A relative path would resolve against wherever the scan runs -- an `_exempt .` would
        # exempt every folder. A line that is not a definition is a broken file, not a pass.
        if bad := [p for p in parts[1:] if not p.startswith(("/", "~", "$", REMOTE))]:
            raise ValueError(f"areas.txt: {line!r} names {bad[0]!r}, not an absolute or ~ path")
        parts = [parts[0], *(p for p in parts[1:] if not p.startswith(REMOTE))]
        if len(parts) < 2:
            continue
        if "*" in parts[0]:
            templates.append((parts[0], [expand(p[:-2]) for p in parts[1:] if p.endswith("/*")]))
        else:
            explicit.setdefault(parts[0], []).extend(expand(p) for p in parts[1:] if not p.endswith("/*"))
            if joined := [expand(p[:-2]) for p in parts[1:] if p.endswith("/*")]:
                templates.append((parts[0], joined))
    areas = dict(explicit)
    named = {r for roots in explicit.values() for r in roots}
    for template, parents in templates:
        for parent in parents:
            try:
                children = [c for c in sorted(parent.iterdir()) if c.is_dir() and not c.name.startswith(".")]
            except (FileNotFoundError, NotADirectoryError):
                children = []
            for child in children:
                child = expand(str(child))
                if child not in named:
                    areas.setdefault(template.replace("*", child.name), []).append(child)
    # A folder written twice (in the machine's file and in a tier's) is one folder of the area.
    return {name: list(dict.fromkeys(roots)) for name, roots in areas.items()}


#: What the tiers declare, by what was read: one call of the guard puts the areas together several times.
DECLARED: dict[tuple, tier_lines.Declared] = {}


def tier_declared(base: list[str], instead: tuple[Path, list[str]] | None = None) -> tier_lines.Declared:
    """What the tiers' boundary.txt files add to `base`, the lines of the machine's areas.txt.
    `instead` (a boundary.txt, lines) reads that file as holding those lines, there or not yet.
    ValueError for one that cannot be read: where the boundaries are is not known."""
    files = []
    try:
        found = tier_files.files()
    except OSError as error:
        raise ValueError(f"the tiers' {tier_files.NAME} files cannot be listed ({error})") from error
    if instead is not None:
        tier = resolved(instead[0].parent)
        found = [file for file in found
                 if not (len(resolved(file.parent).parts) == len(tier.parts) and holds(tier, resolved(file.parent)))]
        files.append(instead)
    for file in found:
        try:
            if not file.is_file():
                raise OSError("it is not a file")
            files.append((file, read_lines(file)))
        except (OSError, UnicodeDecodeError) as error:
            raise ValueError(f"{file} cannot be read ({error})") from error
    read = (tuple(base), tuple((file, tuple(lines)) for file, lines in files))
    if read not in DECLARED:
        DECLARED[read] = tier_lines.declared(files, base, areas_of=_areas_of, expand=expand, within=within, skip=skip)
    return DECLARED[read]


def tier_boundaries() -> list[tier_lines.Boundary]:
    """The boundary each tier's boundary.txt opens, and the one its tier lies inside."""
    return tier_declared(read_lines(guard_places.setting("areas.txt"))).boundaries


def unread_in(file: Path, lines: list[str]) -> list[str]:
    """Why each of `lines` would not be read, were the boundary.txt `file` to hold them: one note per
    line that is skipped, `<file>: <line> -- <why>`."""
    SKIPPED.clear()
    DECLARED.clear()        # a judgement kept from before would name none of the lines it skipped
    area_lines(instead=(file, [line.strip() for line in lines
                               if line.strip() and not line.lstrip().startswith("#")]))
    return [note for note in SKIPPED if note.startswith(f"{file}: ")]


def area_lines(source: Path | None = None, instead: tuple[Path, list[str]] | None = None) -> list[str]:
    """The lines of areas.txt, those the tiers' boundary.txt files stand for (tier_lines), then each
    area's own lines that stay inside it: a sub-area whose folders here lie inside the area's (and
    its roots on other machines), or a `_carries` line between areas within it. A line that sets a
    folder apart from every area (`_exempt`, `_outside`), reaches an area defined elsewhere, or
    names a folder outside is skipped."""
    path = source or guard_places.setting("areas.txt")
    lines = read_lines(path)
    # The machine's own file, however its path is spelled (a symlink, a relative config folder):
    # an area's own lines missed here would drop the sub-areas they draw, a boundary gone silent.
    if path.resolve() != (guard_places.setting("areas.txt")).resolve():
        return lines
    tiers = tier_declared(lines, instead)
    lines += tiers.lines
    carries = list(tiers.carries)
    top = _areas_of(lines) if area_folders() else {}
    for owner, own, line in kept_lines("areas.txt", top):
        try:
            parts = shlex.split(line, comments=True)
        except ValueError:
            skip(own, line, "is not a line of areas.txt")
            continue
        if len(parts) < 2:
            skip(own, line, "is not a line of areas.txt")
        elif parts[0] == CARRIES:
            carries.append((owner, own, parts, line))
        elif parts[0] == SHOWS:
            skip(own, line, "only the machine's own areas.txt shows an area's name outside it")
        elif parts[0] == FORMERLY:
            # A name no line holds any more cannot be told to have been inside the owner.
            skip(own, line, "only the machine's own areas.txt gives the names an area went by")
        elif parts[0].startswith("_"):
            skip(own, line, "only the machine's own areas.txt sets a folder apart from every area")
        elif parts[0] in top and not within(parts[0], owner, top):
            skip(own, line, f"{parts[0]} is an area of the machine's own areas.txt, outside {owner}")
        elif bad := [p for p in parts[1:] if not p.startswith(REMOTE)
                     and not (p.startswith(("/", "~", "$")) and inside(expand(p[:-2] if p.endswith("/*") else p),
                                                                    top[owner]))]:
            skip(own, line, f"{bad[0]} is not a folder inside {owner}")
        else:
            lines.append(line)
    if carries:
        areas = _areas_of(lines)
        for owner, own, parts, line in carries:
            named = parts[1:]
            if len(named) < 2 or any(any(c in n for c in "*?[") or not within(n, owner, areas) for n in named):
                skip(own, line, f"a {CARRIES} line here names areas within {owner} only, without globs")
            else:
                lines.append(line)
    return lines


def kept_allowed(name: str, areas: dict[str, list[Path]]) -> list[str]:
    """Phrases fine to send of the area `name`'s text that the areas it lies within keep: taken
    out of a line before it is compared with that area's documents (the machine's allow.txt is
    also taken out of the tables when they are built)."""
    return [line for _, _, line in kept_lines("allow.txt", areas, of=name)]


def shared_places(areas: dict[str, list[Path]]) -> list[str]:
    """The paths of the folders that hold the roots of two or more areas, as they are written from
    HOME when they lie in it, longest first: taken out of a line before it is compared with any
    area's documents. Every area's documents name where the areas live, so a run over such a path
    is no area's text; what follows it (an area's own folders and files) is still compared. A path
    of one folder is left in: a short name taken out of a line would break the runs of prose that
    hold it."""
    home = Path.home()
    roots = [root for rs in areas.values() for root in rs]
    places = set()
    for root in roots:
        for folder in (root, *root.parents):
            if folder == home or folder == folder.parent:
                break
            if sum(1 for other in roots if other == folder or folder in other.parents) < 2:
                continue
            written = folder.relative_to(home) if folder.is_relative_to(home) else folder.relative_to(folder.anchor)
            if len(written.parts) >= 2:
                places.add(normalize(str(written)))
    return sorted(places, key=len, reverse=True)


# A wildcard in a folder's name on an ignore line: `*`, `?` or `[...]`, matched within one name.
IGNORE_WILDCARD = re.compile(r"[*?\[]")


def is_ignored(path: Path, ignored: list[Path]) -> bool:
    """Whether the path is an ignored folder or lies inside one. A name of an ignore line may hold
    a wildcard, matched against the name at that depth only (`tiers/*/pages` reaches one
    level of tiers, never a folder deeper down)."""
    for folder in ignored:
        if not IGNORE_WILDCARD.search(str(folder)):
            if path == folder or folder in path.parents:
                return True
        elif len(path.parts) >= len(folder.parts) and all(
                fnmatch.fnmatchcase(name, pattern) for name, pattern in zip(path.parts, folder.parts)):
            return True
    return False


def kept_ignored(areas: dict[str, list[Path]]) -> list[Path]:
    """Folders an area keeps out of its own walk (no document of it there): only inside its folders.
    A line with a wildcard is inside when the folder its fixed names lead to is the area's or lies
    inside it, so the wildcard never reaches past the area."""
    out = []
    for owner, path, line in kept_lines("ignore.txt", areas):
        folder = expand(line)
        fixed = Path(*itertools.takewhile(lambda name: not IGNORE_WILDCARD.search(name), folder.parts))
        reaches = fixed != folder and (fixed in areas[owner] or inside(fixed, areas[owner]))
        if line.startswith(("/", "~", "$")) and (inside(folder, areas[owner]) if fixed == folder else reaches):
            out.append(folder)
        else:
            skip(path, line, f"is not a folder inside {owner}")
    return out


def ignored_folders(areas: dict[str, list[Path]]) -> list[Path]:
    return [expand(p) for p in read_lines(guard_places.setting("ignore.txt"))] + kept_ignored(areas)


def kept_patterns(name: str, areas: dict[str, list[Path]]) -> list[tuple[Path, str]]:
    """(file, line) of the identifier shapes of `name` the areas it lies within keep."""
    out = []
    for owner, folder in area_folders():
        path = folder / "patterns" / f"{name}.txt"
        if owner in areas and owner not in UNSCANNED and within(name, owner, areas):
            out += [(path, line) for line in read_lines(path)]
    return out


#: What a destination line may name besides an area: the kinds of send-scan.py's patterns.
DESTINATION_KINDS = ("repo:", "host:", "local:", "tmux:", "browser:", "file:")


#: Opens a word of a destination line naming an area inside the line's own whose text the
#: destination takes too: `<pattern> <area> [+<area>]... [order]`.
TAKES = "+"
#: What a destination line may say in an area's place that takes no `+<area>` word.
TAKES_NOTHING = ("outside", "block", "unmarked")


def destination_takes(words: list[str], areas: dict[str, list[Path]]) -> tuple[list[str], tuple[str, ...], list[str]]:
    """(the words of a destination line without its `+<area>` ones, the areas those name, why each
    `+<area>` word that cannot stand is refused). One stands after the line's area, ahead of
    `order`, and names an area within it. A `repo:` line takes none: a push is judged by the
    place the line names alone."""
    plain, taken, refused = words[:2], [], []
    for at, word in enumerate(words[2:], start=2):
        if not word.startswith(TAKES):
            plain.append(word)
            continue
        pattern, target, name = words[0].lower(), words[1], word.removeprefix(TAKES)
        if not all(w.startswith(TAKES) for w in words[2:at]):
            why = "stands right after the area, ahead of `order`"
        elif target in TAKES_NOTHING:
            why = f"`{target}` takes no `{TAKES}` word"
        elif pattern.startswith("repo:"):
            why = f"a `repo:` line takes no `{TAKES}` word"
        elif name not in areas or name in UNSCANNED or not within(name, target, areas):
            why = f"{name!r} is no area within {target}"
        else:
            taken.append(name)
            continue
        refused.append(f"`{word}`: {why}")
    return plain, tuple(taken), refused


def kept_destinations(areas: dict[str, list[Path]]) -> list[tuple[str, str, bool, tuple[str, ...]]]:
    """(pattern, where it sits, whether its sends need the operator's order, the areas within it
    whose text it takes too) of the destination lines each area keeps, in order: a destination
    placed in the area or an area within it, or blocked. Putting one outside every area, a line
    catching every destination, or a line that does not read as one is skipped and named. A
    `+<area>` word that cannot stand is named and left out of its line, which is read without it:
    skipping the whole line would leave its destination undeclared, and unscanned."""
    out = []
    for owner, path, line in kept_lines("destinations.txt", areas):
        words, taken, refused = destination_takes(line.split("#", 1)[0].split(), areas)
        if len(words) not in (2, 3) or (len(words) == 3 and words[2] != ORDER):
            skip(path, line, "is not `<pattern> <area|block> [+<area>]... [order]`")
            continue
        pattern, target, ordered = words[0], words[1], len(words) == 3
        literal = pattern.lower()
        for kind in DESTINATION_KINDS:
            literal = literal.removeprefix(kind)
        literal = re.sub(r"[*?\[\]]", "", literal)
        if target == "outside":
            skip(path, line, "only the machine's own destinations.txt puts a destination outside every area")
        elif target != "block" and not (target in areas and within(target, owner, areas)):
            skip(path, line, f"{target} is no area within {owner}")
        elif len(literal) < 3:
            skip(path, line, "catches every destination: name the service or the host")
        elif ordered and target == "block":
            skip(path, line, "takes `order` only for a send that can be ordered")
        else:
            for why in refused:
                skip(path, line, f"{why}; that word is not read, the rest of the line is")
            out.append((pattern, target, ordered, taken))
    return out


#: A condition of a reads.txt line: an argument of the call and the shape its value has.
READ_CONDITION = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.+)$")
#: Stands where a line of reads.txt names an area, on a line that says how a search is narrowed to
#: leave areas out (`kept_excludes`).
EXCLUDE = "exclude"
#: What such a line adds: `<argument>=<term>`, the term opening with `-` and holding one `{<argument>}`.
EXCLUDE_TERM = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(-[^{}]*\{[A-Za-z_][A-Za-z0-9_]*\}[^{}]*)$")
#: A comment of such a line opens a word of its own: the term may hold a `#` (`<#...>`).
WORD_COMMENT = re.compile(r"(?:^|\s)#")


def names_a_service(pattern: str) -> bool:
    """Whether a destination pattern of reads.txt names a service or a site, rather than catching all."""
    # Every MCP tool's name opens with `mcp__`: it names no service.
    literal = pattern.lower().removeprefix("mcp__")
    for kind in DESTINATION_KINDS:
        literal = literal.removeprefix(kind)
    return len(re.sub(r"[*?\[\]_]", "", literal)) >= 3


def kept_reads(areas: dict[str, list[Path]]) -> list[tuple[str, str, tuple[tuple[str, str], ...]]]:
    """(destination pattern, area, conditions) of the lines each area keeps in `reads.txt`, in
    order: what a reading call to a service, or a browser tab at a site, reads inside. A line is
    `<destination> <area> [<argument>=<shape>]...`, the destination named as the send guard names
    it (an MCP tool, `browser:<host>`, `host:<host>`). Placing a read outside the area that keeps the
    line, a line catching every destination, or a line that does not read as one is skipped and
    named. An `exclude` line is not one of these (`kept_excludes`)."""
    out = []
    for owner, path, line in kept_lines("reads.txt", areas):
        words = line.split("#", 1)[0].split()
        if words[1:2] == [EXCLUDE]:
            continue
        conditions = [READ_CONDITION.match(w) for w in words[2:]]
        if len(words) < 2 or not all(conditions):
            skip(path, line, "is not `<destination> <area> [<argument>=<shape>]...`")
            continue
        pattern, target = words[0], words[1]
        if not (target in areas and within(target, owner, areas)):
            skip(path, line, f"{target} is no area within {owner}")
        elif not names_a_service(pattern):
            skip(path, line, "catches every destination: name the service or the site")
        else:
            out.append((pattern, target, tuple((m.group(1), m.group(2)) for m in conditions)))
    return out


def kept_excludes(areas: dict[str, list[Path]]) -> list[tuple[str, frozenset[str], str, str]]:
    """(destination pattern, the areas the line may leave out, argument, term) of the lines each area
    keeps in `reads.txt` as `<destination> exclude <argument>=<term>`: how a search that would read
    inside an area is narrowed to stay out of it (the entry guard's service_reads/search_exclude.py).
    A line leaves out only the area that keeps it and the areas within. A line catching every
    destination, or one that does not read as such a line, is skipped and named."""
    out = []
    for owner, path, line in kept_lines("reads.txt", areas):
        words = WORD_COMMENT.split(line, maxsplit=1)[0].split()
        if words[1:2] != [EXCLUDE]:
            continue
        added = EXCLUDE_TERM.match(words[2]) if len(words) == 3 else None
        if added is None:
            skip(path, line, f"is not `<destination> {EXCLUDE} <argument>=-...{{<argument>}}...`")
        elif not names_a_service(words[0]):
            skip(path, line, "catches every destination: name the service or the site")
        else:
            covered = frozenset(name for name in areas if within(name, owner, areas))
            out.append((words[0], covered, added.group(1), added.group(2)))
    return out


#: The word after a role's folder that shows the role to sessions outside the area too.
OUTWARD = "outside"


def kept_roles(areas: dict[str, list[Path]]) -> list[tuple[str, Path, str]]:
    """(role, folder, area) of the lines each area keeps in `roles.txt`: the name a session that
    works in the folder goes by among the sessions that read inside the area. A line is
    `<role> <folder> [outside]`; a folder outside the area that keeps the line, or a line that does
    not read as one, is skipped and named."""
    return [(name, folder, owner) for name, folder, owner, _ in _role_lines(areas)]


def outward_roles(areas: dict[str, list[Path]]) -> list[tuple[str, Path, str]]:
    """(role, folder, area) of the roles marked `outside`: shown to every session, inside the area or
    not, so a session that may not read there can still address the one that works there. Such a
    name says what the session does, never where: one that holds a name of an area (the folders it
    is made of) or a word of the operator's word lists is skipped and named."""
    marked = [(name, folder, owner, path) for name, folder, owner, path in _role_lines(areas) if path]
    refused = outward_name_refusals([name for name, *_ in marked], areas)
    out = []
    for name, folder, owner, path in marked:
        if name in refused:
            skip(path, f"{name} {folder} {OUTWARD}", refused[name])
        else:
            out.append((name, folder, owner))
    return out


def outward_name_refusals(names: list[str], areas: dict[str, list[Path]]) -> dict[str, str]:
    """name -> why it may not be shown outside its area: it holds a name of an area, or a word of a
    word list (the operator's own, and each area's), as the word-list scan matches them."""
    refused: dict[str, str] = {}
    for area, words in area_words(areas).items():
        for name in names:
            for word in sorted(words):
                shape = (rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])" if word.isascii() else re.escape(word))
                if name not in refused and re.search(shape, name, re.IGNORECASE):
                    refused[name] = f"names {area}: a role shown outside its area says what it does, not where"
    left = [name for name in names if name not in refused]
    # One list named for the scan (ANON_WORDS_FILE, as the word-list scan takes it), else every list.
    named = os.environ.get("ANON_WORDS_FILE")
    lists = ([Path(named)] if named else sorted(guard_places.words_folder().glob("*.txt"))) if left else []
    if lists:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("\n".join(left) + "\n")
        try:
            for words_file in lists:
                r = subprocess.run(["bash", str(ANON_SCAN)], capture_output=True, text=True, timeout=60,
                                   env={**os.environ, "ANON_WORDS_FILE": str(words_file), "ANON_SHOW_MATCH": "1",
                                        "ANON_SCAN_PATHS": fh.name})
                for hit in r.stdout.splitlines():
                    if hit.startswith(f"{fh.name}:"):
                        number = hit[len(fh.name) + 1:].split(":", 1)[0]
                        if number.isdigit() and 0 < int(number) <= len(left):
                            refused.setdefault(left[int(number) - 1],
                                               f"holds a word of {words_file.name}: a role shown outside its area "
                                               "says what it does, not where")
        except (OSError, subprocess.TimeoutExpired):
            refused.update({name: "the word lists could not be checked" for name in left if name not in refused})
        finally:
            os.unlink(fh.name)
    return refused


def _role_lines(areas: dict[str, list[Path]]) -> list[tuple[str, Path, str, Path | None]]:
    """(role, folder, area, the file of the line when it is marked `outside`, else None)."""
    out = []
    for owner, path, line in kept_lines("roles.txt", areas):
        words = line.split("#", 1)[0].split()
        if len(words) not in (2, 3) or (len(words) == 3 and words[2] != OUTWARD):
            skip(path, line, f"is not `<role> <folder> [{OUTWARD}]`")
            continue
        folder = expand(words[1])
        roots = areas[owner]
        if folder not in roots and not inside(folder, roots):
            skip(path, line, f"{words[1]} is not inside {owner}")
        else:
            out.append((words[0], folder, owner, path if len(words) == 3 else None))
    return out


def skipped_settings() -> list[str]:
    """Every line of the areas' own settings that is not read, with why (`--settings`)."""
    areas = load_areas()
    kept_ignored(areas)
    kept_destinations(areas)
    kept_reads(areas)
    kept_excludes(areas)
    kept_roles(areas)
    outward_roles(areas)
    for name in areas:
        kept_allowed(name, areas)
        patterns(name, areas)
    return list(SKIPPED)


def load_areas(source: Path | None = None) -> dict[str, list[Path]]:
    """Areas by name. A line whose name holds `*` and whose paths end in `/*` makes one
    area per sub-folder (`client-* /srv/company/clients/*` -> `client-acme` for `clients/acme`);
    on a line whose name does not, every sub-folder of such a path joins the line's area
    (`company ~/*`). Either way a folder created tomorrow is guarded from the moment it exists.
    A path already named on an explicit line keeps that line's name, so `_outside ~/personal`
    keeps `~/personal` out of `company ~/*`. Each area's own lines join them (`area_lines`)."""
    return _areas_of(area_lines(source))


def area_words(areas: dict[str, list[Path]], source: Path | None = None) -> dict[str, set[str]]:
    """The names each area goes by: the names of the folders that make it. A folder a client line
    makes (`client-* .../clients/*`) is the client's name; a line that joins every sub-folder of a
    folder (`company /srv/company/*`) goes by that folder's name, not by its sub-folders' (`repos`,
    `docs`). A Latin name shorter than three letters names nothing (`ai`, `ml`)."""
    joined: dict[str, set[Path]] = {}
    for line in area_lines(source):
        parts = shlex.split(line, comments=True)
        if len(parts) >= 2 and "*" not in parts[0] and not parts[0].startswith("_"):
            joined.setdefault(parts[0], set()).update(expand(p[:-2]) for p in parts[1:] if p.endswith("/*"))
    words: dict[str, set[str]] = {}
    for name, roots in areas.items():
        if name in UNSCANNED or name.startswith("_"):
            continue
        parents = joined.get(name, set())
        names = {r.name for r in roots if r.parent not in parents} | {p.name for p in parents}
        words[name] = {w for w in names if len(w) >= (3 if w.isascii() else 2)}
    return words


def unknown_areas(read_inside: list[str], areas: dict[str, list[Path]]) -> list[str]:
    """The areas a session that has read inside `read_inside` does not know: neither read inside
    nor around one it has (the company around its client is where it works)."""
    return [n for n in areas if n not in UNSCANNED and not n.startswith("_") and n not in read_inside
            and not any(outer(n, r, areas) for r in read_inside)]


def load_shown(words: dict[str, set[str]]) -> dict[str, set[str]]:
    """The names of each area that may be said to any session: the `_shows <area> <name> ...` lines,
    `words` being the names each area goes by (`area_words`).

    A folder named by an ordinary word would make that word unsayable in every message. A line
    shows the names it gives and no more: another name of the area, the same name of another
    area, and the area's text are judged as before. Only the machine's own file is read, since a
    shown name reaches outside its area. A line that gives no name of an area is a broken file,
    not a pass."""
    shown: dict[str, set[str]] = {}
    for line in read_lines(guard_places.setting("areas.txt")):
        parts = shlex.split(line, comments=True)
        if not parts or parts[0] != SHOWS:
            continue
        if len(parts) < 3:
            raise ValueError(f"areas.txt: {line!r} is not `{SHOWS} <area> <name> ...`")
        if parts[1] not in words:
            raise ValueError(f"areas.txt: {line!r} names {parts[1]!r}, which is no area")
        for name in parts[2:]:
            matched = {word for word in words[parts[1]] if word.casefold() == name.casefold()}
            if not matched:
                raise ValueError(f"areas.txt: {line!r} names {name!r}, no name {parts[1]} goes by")
            shown.setdefault(parts[1], set()).update(matched)
    return shown


def name_shape(word: str) -> re.Pattern[str]:
    """How a name of an area is found in a text: as a word of its own when it is written in ASCII
    (`acme` in `acme-tools`, not in `acmes`), anywhere when it is not. Case is ignored."""
    shape = rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])" if word.isascii() else re.escape(word)
    return re.compile(shape, re.IGNORECASE)


def named_areas(text: str, read_inside: list[str]) -> list[tuple[str, str]]:
    """(area, name) for each name of an area unknown to the session that the text carries, but
    the names a `_shows` line shows."""
    areas = load_areas()
    words = area_words(areas)
    shown = load_shown(words)
    found = []
    for area in unknown_areas(read_inside, areas):
        for word in sorted(words.get(area, set()) - shown.get(area, set())):
            if name_shape(word).search(text):
                found.append((area, word))
    return found


def name_places(text: str, names: list[str]) -> list[tuple[int, str]]:
    """(line, the text as written there) for each place `names` stand in `text`, in order: what a
    refusal shows its writer, who wrote them, without the areas they name."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        hits = sorted((m.start(), m.group(0)) for name in set(names) for m in name_shape(name).finditer(line))
        found += [(number, written) for _, written in hits]
    return found


def load_remote_areas(source: Path | None = None) -> list[tuple[str, str, str]]:
    """The roots on other machines, (area, host, path), the longest path first so the innermost
    wins. A root is `host:<host>:<absolute path>`, or `host:<host>:~/<path>` under that machine's home
    (matched as written: a command names it the same way), on the line of an area that also has a
    folder on this machine: its text is scanned there, and what is sent into it is judged against
    the areas it is outside of. A malformed root, a glob, or an area with no folder here is a broken
    file, not a pass."""
    source = source or guard_places.setting("areas.txt")
    local = load_areas(source)
    out = []
    for line in area_lines(source):
        parts = shlex.split(line, comments=True)
        for part in parts[1:]:
            if not part.startswith(REMOTE):
                continue
            host, _, path = part[len(REMOTE):].partition(":")
            if parts[0] in UNSCANNED or parts[0] == CARRIES or "*" in parts[0] + path \
                    or not host or not (path.startswith("/") or path.startswith("~/")):
                raise ValueError(f"areas.txt: {part!r} is not `{REMOTE}<host>:<absolute path or ~/path>` "
                                 f"on an area's line")
            if not local.get(parts[0]):
                raise ValueError(f"areas.txt: {parts[0]!r} has a folder on another machine and none here")
            out.append((parts[0], host.lower(), path.rstrip("/") or "/"))
    return sorted(out, key=lambda r: len(r[2]), reverse=True)


# A push URL that names a path on another machine: `ssh://[user@]host[:port]/path`, or git's
# scp-like `[user@]host:path` (no slash before the colon; a path without a leading `/` is under that
# machine's home).
SSH_URL = re.compile(r"^ssh://(?:[^@/]+@)?([^/:@]+)(?::\d+)?(/.*)$", re.I)
SCP_URL = re.compile(r"^(?:[^@/:]+@)?([^/:@]+):(?!//)(.+)$")


def push_place(url: str) -> tuple[str, str] | None:
    """(host, path) of a push URL on another machine, the path written as a root is (`~/x` under
    its home), or None for a local path or any other URL."""
    url = url.strip()
    if m := SSH_URL.match(url):
        host, path = m.group(1), m.group(2)
        path = "~/" + path[3:] if path.startswith("/~/") else path
    elif (m := SCP_URL.match(url)) and "://" not in url:
        host, path = m.group(1), m.group(2)
        path = path if path.startswith(("/", "~/")) else "~/" + path
    else:
        return None
    return host.lower(), path.rstrip("/") or "/"


def remote_area(host: str, path: str, remote: list[tuple[str, str, str]]) -> str | None:
    """The innermost area holding `path` on `host` (a root on another machine), or None."""
    host = host.lower()
    for name, h, root in remote:
        if h == host and (path == root or path.startswith(root.rstrip("/") + "/")):
            return name
    return None


def load_carries(areas: dict[str, list[Path]], source: Path | None = None) -> dict[str, list[str]]:
    """Which other areas' text a repository inside an area may hold when it is committed to:
    area -> the names (or globs over names) its `_carries` lines give.

    An area that gathers what others hold -- the notes of someone who reads the company's
    meetings and each client's mail -- writes down text of every one of them, and a repository
    of those notes that has no remote sends it nowhere. A commit there is then not refused for
    carrying it. Nothing else changes: the repository's own files are documents of its area, and
    whatever leaves it (a push, a `gh` call, a tool's send, a message to another session) is
    judged as before. A line that is not `_carries <an area> <a name or glob> ...` is a broken
    file, not a pass."""
    carries: dict[str, list[str]] = {}
    for line in area_lines(source):
        parts = shlex.split(line, comments=True)
        if not parts or parts[0] != CARRIES:
            continue
        if len(parts) < 3:
            raise ValueError(f"areas.txt: {line!r} is not `{CARRIES} <area> <other area> ...`")
        if parts[1] not in areas or parts[1] in UNSCANNED:
            raise ValueError(f"areas.txt: {line!r} names {parts[1]!r}, which is no area")
        if bad := [w for w in parts[2:] if w.startswith(("/", "~", "$", "_"))]:
            raise ValueError(f"areas.txt: {line!r} names {bad[0]!r}, not an area's name")
        carries.setdefault(parts[1], []).extend(parts[2:])
    return carries


def load_renames(source: Path | None = None) -> dict[str, str]:
    """The name each area went by before it was renamed -> its name now, from the `_formerly <area>
    <name it went by> ...` lines of the machine's own file. An area's own file gives none (area_lines
    skips them): a name no line holds any more cannot be told to have been inside the area that owns
    the file, so such a line could read the old marks of a session outside it as marks inside it.

    A session's marks keep the name of each area it read inside, and a mark is never taken away. When
    an area is renamed (its line given a new name, its folders moved), the marks of a session that read
    it before still say the old name, which no line names any more, so where that session sits could
    not be judged and nothing could be sent to it. Read through this table, such a mark is the area's
    mark under its name now. A line that is not `_formerly <an area> <a name> ...`, or gives as a former
    name one that is an area now, raises ValueError; the readers of marks then rename nothing, and an
    old mark stays one that cannot be judged, as before the line."""
    areas = load_areas(source)
    renames: dict[str, str] = {}
    for line in area_lines(source):
        parts = shlex.split(line, comments=True)
        if not parts or parts[0] != FORMERLY:
            continue
        if len(parts) < 3:
            raise ValueError(f"areas.txt: {line!r} is not `{FORMERLY} <area> <name it went by> ...`")
        if parts[1] not in areas or parts[1] in UNSCANNED:
            raise ValueError(f"areas.txt: {line!r} names {parts[1]!r}, which is no area")
        if bad := [w for w in parts[2:] if w in areas or w.startswith(("/", "~", "$", "_")) or any(c in w for c in "*?[")]:
            raise ValueError(f"areas.txt: {line!r} gives {bad[0]!r}, which is an area now or no area's name")
        for old in parts[2:]:
            if renames.setdefault(old, parts[1]) != parts[1]:
                raise ValueError(f"areas.txt: {old!r} is given as the former name of two areas")
    return renames


def renamed(marks: list[str] | set[str], renames: dict[str, str]) -> list[str]:
    """Marks with each name an area went by read as its name now (load_renames)."""
    return sorted({renames.get(name, name) for name in marks})


# Set by git for a hook, and by a command run in a linked worktree: they name the repository the
# command runs in, and they win over `git -C <folder>` (`git rev-parse --local-env-vars`).
REPOSITORY_GIT_VARS = frozenset((
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
    "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
    "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE",
    "GIT_COMMON_DIR"))


def git_in(folder: str | Path, *args: str, text: bool = False) -> subprocess.CompletedProcess:
    """A git command about the repository at `folder`, whichever repository a hook that runs this
    scan sits in: with the hook's own GIT_DIR, every published repository was read as that one and
    the table of public text lost all their text."""
    environment = {k: v for k, v in os.environ.items() if k not in REPOSITORY_GIT_VARS}
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=text, env=environment)


def has_remote(repo: Path) -> bool:
    """A repository with a remote has somewhere to send what it holds."""
    listed = git_in(repo, "remote", text=True)
    return listed.returncode != 0 or bool(listed.stdout.strip())


def built_summary() -> dict | None:
    try:
        return json.loads(SUMMARY.read_text())
    except (OSError, ValueError):
        return None


def normalize(text: str) -> str:
    """Fold width, case and spacing so a copy is caught however it was re-typed."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip().casefold()


def digest(window: str) -> int:
    return int.from_bytes(hashlib.blake2b(window.encode(), digest_size=8).digest(), "big")


def windows(text: str):
    """Every run that counts as a copy: RUN characters mostly Japanese, or LATIN_RUN otherwise.
    A run with no letter and no digit in it is not one (the separator row of a wide table, a rule
    of dashes): it says nothing, and every document that has one holds the same one."""
    text = normalize(text)
    for i in range(len(text) - RUN + 1):
        short = text[i:i + RUN]
        # A particle after a word of English ("README.md を") is still English.
        if mostly_japanese(short):
            yield short
    # The runs that start inside [first, last] lie wholly in a stretch of signs, or start in the
    # head of a link.
    heads = link_heads(text)
    silent = sorted([(m.start(), m.end() - LATIN_RUN) for m in SIGNS.finditer(text)]
                    + [(start, end - 1) for start, end in heads])
    # How many characters before each position belong to a command's options or to the head of a link.
    common = [0] * (len(text) + 1)
    spans = [*(m.span() for m in OPTION.finditer(text)), *heads]
    for start, end in spans:
        for k in range(start, end):
            common[k + 1] = 1
    for k in range(len(text)):
        common[k + 1] += common[k]
    at = 0
    for i in range(len(text) - LATIN_RUN + 1):
        while at < len(silent) and silent[at][1] < i:
            at += 1
        if at < len(silent) and silent[at][0] <= i:
            continue
        if (common[i + LATIN_RUN] - common[i]) * 2 >= LATIN_RUN:
            continue
        long = text[i:i + LATIN_RUN]
        if not mostly_japanese(long[:RUN]):
            yield long


def fingerprints(text: str) -> set[int]:
    return {digest(w) for w in windows(text)}


def line_print(line: str, kind: str = "line") -> int | None:
    """One print for a whole line of code ("line") or a row of data ("row"), long enough to mean
    something on its own (the same bar as a run: 14 characters mostly Japanese, 40 otherwise).
    Code is copied line by line, and printing every run of every line would hold hundreds of
    millions of values. The kinds are kept apart: a row is one hit, code takes CODE_LINES.
    A line with no letter and no digit in it (a banner of signs, an empty row) is no print, nor a
    line of a stylesheet (style_lines): every page sets its tables and headings the same way."""
    text = normalize(line)
    if WORD.search(text) is None or is_style_line(text):
        return None
    if len(text) >= LATIN_RUN or (len(text) >= RUN and mostly_japanese(text)):
        return digest(f"\0{kind}\0" + text)
    return None


# --- building an area's fingerprints ------------------------------------------

def office_units(path: Path) -> list[str]:
    units = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith(".xml"):
                xml = archive.read(name).decode("utf-8", "replace")
                units += [html.unescape(t) for t in TEXT_RUN.findall(xml)]
    return units


def join_wrapped(lines: list[str]) -> list[str]:
    """A PDF breaks a sentence wherever the page ran out of width. Paragraphs are rejoined --
    without a space between two Japanese characters, with one otherwise -- so a sentence
    copied out whole still holds the runs the page split."""
    paragraphs, current = [], ""
    for line in lines:
        line = line.strip()
        if not line:
            if current:
                paragraphs.append(current)
            current = ""
            continue
        glue = "" if current and JAPANESE.match(current[-1]) and JAPANESE.match(line[0]) else " "
        current = f"{current}{glue}{line}" if current else line
    if current:
        paragraphs.append(current)
    return paragraphs


def pdf_units(path: Path) -> list[str]:
    run = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True,
                         timeout=PDF_TIMEOUT)
    if run.returncode != 0:
        said = pdf_error(run.stderr.decode("utf-8", "replace"))
        raise OSError(f"pdftotext exited {run.returncode}" + (f": {said}" if said else ""))
    return join_wrapped(run.stdout.decode("utf-8", "replace").splitlines())


def pdf_error(printed: str) -> str:
    """The line of pdftotext's messages that says why it gave up (a password, a broken file), for the
    reason a document could not be read. What it quotes is left out: the reason is printed where no
    file is named (unreadable_line)."""
    lines = [line.strip() for line in printed.splitlines() if line.strip()]
    errors = [line for line in lines if "Error" in line] or lines
    return re.sub(r"'[^'\n]*[/.][^'\n]*'", "'…'", errors[-1])[:PDF_ERROR_CHARS] if errors else ""


def text_units(path: Path) -> list[str]:
    data = path.read_bytes()
    if b"\0" in data[:8192]:          # binary under a text name
        return []
    return data.decode("utf-8", "replace").splitlines()


def is_license_text(name: str) -> bool:
    """Whether a file's name says it holds license texts, its own or those of the third-party
    software it ships with: `LICENSE`, `LICENCE`, `COPYING` or `NOTICE` as the whole name or
    followed by `.` or `-` (`LICENSE`, `License.md`, `LICENSE-MIT`, `COPYING.LIB`, `NOTICE.txt`), a
    license followed by `_` and a digit (Boost's `LICENSE_1_0.txt`; a dated notice such as
    `notice_2026-11.txt` is a document),
    and a notice of third-party licenses (`THIRD_PARTY_NOTICES.txt`, `THIRD-PARTY-NOTICES.mobile.txt`,
    `ThirdPartyNotices`). A name that goes on into other words (`Notice to employees.txt`,
    `Licensees.csv`, `license_keys.csv`) is a document someone wrote, and so is a table of data
    (`.csv`, `.tsv`) or an Office file, a PDF or a database (ANYWHERE: `License agreement draft.pdf`)
    of any of these names. A notice is text a build writes, so only a plain text file of that name
    (TEXT, or no extension) is one, and a notice in the singular (`Third-party notice of
    termination.docx`) never is. A name such as `NOTICE-2026-11.txt` cannot be told from its name
    and stays a license text; `LICENSE_MIT` goes on into a word and is a document."""
    suffix = Path(name).suffix.lower()
    if LICENSE_FILE.fullmatch(name):
        return suffix not in ANYWHERE and suffix not in DATA_TABLES
    return bool(THIRD_PARTY_NOTICES.fullmatch(name)) and (suffix in TEXT or suffix == "")


def unit_reader(path: Path, tracked: bool):
    """(kind, read) for a file, or None when it is not a document. kind "runs" prints every run
    of prose (Office, PDF, SQLite, Markdown outside repositories); kind "rows" prints whole rows of data
    (CSV, TSV, plain text); kind "lines" prints whole lines of code (every other file a repository
    tracks, its Markdown included), which is what an agent most easily copies."""
    suffix, name = path.suffix.lower(), path.name
    if name.startswith("~$") or name in LOCKFILES or suffix in {".lock", ".map"} or name.endswith(".min.js"):
        return None
    # Public boilerplate: license texts, and project files an IDE writes from its own template.
    if is_license_text(name) or suffix in GENERATED:
        return None
    if suffix in OFFICE:
        # Office files are measured by their text, not their size: a deck is
        # mostly images, and its XML parts stay small however large it gets.
        return "runs", lambda: office_units(path)
    if suffix == ".pdf":
        return "runs", lambda: pdf_units(path)
    if suffix in DATABASES:
        return ("runs", lambda: sqlite_text.units(path, CACHE / "scratch")) if sqlite_text.is_database(path) else None
    if suffix == ".md" and not tracked:
        return "runs", lambda: text_units(path)
    # Markdown a repository tracks documents its code, in the words its authors use everywhere:
    # it is matched by the line, like the code, not by the run like a slide.
    if suffix in TEXT - {".md"}:
        return "rows", lambda: text_units(path)
    if suffix == ".md" or tracked:
        return "lines", lambda: text_units(path)
    return None


class Repos:
    """Which repository a file belongs to, and what that repository tracks (asked once per repository)."""

    def __init__(self) -> None:
        self.names: dict[Path, set[str]] = {}

    def of(self, folder: Path) -> Path | None:
        return next((p for p in [folder, *folder.parents] if (p / ".git").exists()), None)

    def tracked(self, repo: Path) -> set[str]:
        if repo not in self.names:
            out = git_in(repo, "ls-files", "-z").stdout
            self.names[repo] = {n.decode("utf-8", "replace") for n in out.split(b"\0") if n}
        return self.names[repo]

    def reader(self, path: Path, repo: Path | None | bool = False, root: Path | None = None):
        """unit_reader for a file, applying the repository rule: inside a repository only what it
        tracks, minus vendored code (= untracked output and third-party copies are not its documents).
        Office files, PDFs and databases (ANYWHERE) count wherever they sit. `repo` may be passed
        when already known.

        Only a repository that lies inside the area (`root`) is the area's. One that holds the area
        from outside -- an agent's own state tree with a folder for the company -- keeps its notes,
        not the area's documents: only its Office files, PDFs and databases are read."""
        if repo is False:
            repo = self.of(path.parent)
        if repo is not None and root is not None and not holds(root, repo):
            return unit_reader(path, tracked=False) if path.suffix.lower() in ANYWHERE else None
        if repo is not None and path.suffix.lower() not in ANYWHERE:
            relative = str(path.relative_to(repo))
            if relative not in self.tracked(repo) or any(p.lower() in VENDORED for p in Path(relative).parts[:-1]):
                return None
        return unit_reader(path, tracked=repo is not None)


def document(path: Path, repos: Repos, repo: Path | None | bool = False, root: Path | None = None):
    """(stamp, (kind, read)) for a document, or None. The stamp changes whenever the content may have."""
    reader = repos.reader(path, repo, root)
    if reader is None:
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    if not path.is_file() or (st.st_size > MAX_FILE and path.suffix.lower() not in ANYWHERE):
        return None
    if path.suffix.lower() in ANYWHERE and st.st_size <= ALIAS_MAX_BYTES and is_alias(path):
        return None
    # How a document is read and printed is part of its stamp: prints made the old way are never reused.
    mtime_ns, size = content_stat(path, st)
    return f"{PRINT_KEY}:{reader[0]}:{mtime_ns}:{size}", reader


def is_alias(path: Path) -> bool:
    """Whether the file is a Finder alias: a pointer to a file elsewhere, which holds no document."""
    try:
        with path.open("rb") as handle:
            return handle.read(len(ALIAS_MAGIC)) == ALIAS_MAGIC
    except OSError:
        return False


def database_read_with(path: Path) -> Path:
    """The document a changed file is read as: a database for its write-ahead log, else itself."""
    database = sqlite_text.database_of(path)
    return database if database is not None and database.suffix.lower() in DATABASES else path


def content_stat(path: Path, st: os.stat_result) -> tuple[int, int]:
    """(mtime_ns, size) of what a document's text is read from: a database's write-ahead log
    counts with it (the newer of the two times, the sum of the sizes), so a row written to the
    log alone changes the stamp."""
    log = sqlite_text.log_of(path) if path.suffix.lower() in DATABASES else None
    try:
        extra = log.stat() if log else None
    except OSError:
        extra = None
    if extra is None:
        return st.st_mtime_ns, st.st_size
    return max(st.st_mtime_ns, extra.st_mtime_ns), st.st_size + extra.st_size


def documents(roots: list[Path], inner: list[tuple[str, Path]], ignored: list[Path], repos: Repos,
              folders: dict | None = None):
    """(path, stamp, read) for every document under roots, skipping nested areas (`inner`, as
    inner_roots gives them) and ignored folders. Every folder walked goes into `folders` with its
    modification time (for catch_up())."""
    nested = named_by(inner)
    for root in roots:
        repo_of = {root: repos.of(root)}     # a folder's repository is its own, or its parent's
        for folder, dirs, files in os.walk(root):
            here = Path(folder)
            if here != root:
                repo_of[here] = here if (here / ".git").exists() else repo_of[here.parent]
            # A listing gives names as stored: compared in the spelling the roots are in.
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                       and not nested(composed(here / d)) and not is_ignored(composed(here / d), ignored)]
            if folders is not None:
                with contextlib.suppress(OSError):
                    folders[folder] = here.stat().st_mtime_ns
            for name in files:
                found = document(here / name, repos, repo_of[here], root)
                if found:
                    yield (here / name, *found)


def published_repos(parent: Path) -> list[str]:
    """The repositories one or two folders under `parent`."""
    return [str(gitdir.parent) for gitdir in sorted(parent.glob("*/.git")) + sorted(parent.glob("*/*/.git"))]


def remote_head(repo: str) -> tuple[str, str] | None:
    """(`origin/main`, the commit it is at) of a repository's remote default branch, None when it
    has none. The refs are read from their files; git is asked only for a repository kept another way."""
    found = head_in_files(repo)
    if found:
        return found
    name = git_in(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", text=True).stdout.strip()
    commit = git_in(repo, "rev-parse", name, text=True).stdout.strip() if name else ""
    return (name, commit) if commit else None


def published_files(parent: Path, areas: dict[str, list[Path]]):
    """(key, stamp, name, read) for every file of every repository under parent, as published on
    its remote: the stamp is the blob's id, and read() gives its text (None when it is not text).

    Only what the remote's default branch already carries -- never the working
    tree, where the leak being prepared would whitelist itself. A file whose place in the working
    tree lies inside an area is that area's document, not public text: a repository that holds the
    folders of its own client work (an agent's notes, pushed to a remote of its own) would otherwise
    make the client's words public, and nothing copied from them would be caught.
    """
    for repo in published_repos(parent):
        if head := remote_head(repo):
            yield from tree_files(repo, head[1], areas)


def tree_files(repo: str, commit: str, areas: dict[str, list[Path]]):
    """`published_files` of one repository, every file the commit holds."""
    # -z: a name is given as it is, whatever characters it holds (quoted, `git show` would not find it).
    listing = git_in(repo, "ls-tree", "-r", "-z", commit)
    for row in listing.stdout.decode("utf-8", "replace").split("\0"):
        meta, _, name = row.partition("\t")
        words = meta.split()
        if not name or len(words) != 3 or words[1] != "blob":
            continue
        if not in_an_area(Path(repo) / name, areas):
            yield f"{repo}\0{name}", words[2], name, blob_reader(repo, commit, name)


def changed_files(repo: str, was: str, commit: str, areas: dict[str, list[Path]]):
    """`tree_files` less what the commit `was` holds as it is: the files that are new or changed.
    None when `was` is not a commit of this repository that the commit grew from (the history was
    rewritten, or the clone dropped it): what it held may not be public any more, so it is no
    base to add to."""
    if git_in(repo, "merge-base", "--is-ancestor", was, commit).returncode != 0:
        return None
    diff = git_in(repo, "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=d", was, commit)
    if diff.returncode != 0:
        return None
    fields = diff.stdout.decode("utf-8", "replace").split("\0")
    files = []
    # Each change is `:<mode> <mode> <id> <id> <status>`, then its name.
    for meta, name in zip(fields[0::2], fields[1::2]):
        words = meta.split()
        if len(words) == 5 and words[1] != "160000" and not in_an_area(Path(repo) / name, areas):
            files.append((f"{repo}\0{name}", words[3], name, blob_reader(repo, commit, name)))
    return files


def blob_reader(repo: str, commit: str, name: str):
    """read() for a file of a commit: its text, None when it is not text."""
    def read() -> str | None:
        blob = git_in(repo, "show", f"{commit}:{name}")
        if blob.returncode != 0 or len(blob.stdout) > MAX_FILE or b"\0" in blob.stdout[:8192]:
            return None
        return blob.stdout.decode("utf-8", "replace")
    return read


def walked_files(root: Path):
    """(key, stamp, name, read) for every file under a folder of public text: the stamp is its
    size and modification time, and read() gives its text (None when it is not text).

    Inside a git repository the files it tracks are read, those in hidden folders too: an area's
    repository counts what it tracks the same way, so a template's `.github/` or notes folder
    would otherwise be an area's text and never public. Elsewhere hidden folders are passed over."""
    for folder, dirs, files in os.walk(root):
        if ".git" in dirs or ".git" in files:
            dirs[:] = []
            yield from filter(None, map(walked_file, tracked_paths(Path(folder))))
            continue
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        yield from filter(None, (walked_file(Path(folder, name)) for name in files))


def tracked_paths(repo: Path) -> list[Path]:
    """The files a repository tracks, less those under a folder SKIP_DIRS names."""
    r = git_in(repo, "ls-files", "-z")
    if r.returncode != 0:
        return []
    names = [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n]
    return [repo / n for n in names if not SKIP_DIRS & set(Path(n).parts[:-1])]


def walked_file(path: Path):
    try:
        if path.is_symlink():
            return None
        status = path.stat()
    except OSError:
        return None
    if status.st_size > MAX_FILE:
        return None

    def read(path: Path = path) -> str | None:
        try:
            data = path.read_bytes()
        except OSError:
            return None
        return None if b"\0" in data[:8192] else data.decode("utf-8", "replace")

    return str(path), f"{status.st_size}:{status.st_mtime_ns}", path.name, read


def in_an_area(path: Path, areas: dict[str, list[Path]]) -> bool:
    """Whether the path lies inside an area (not one that is exempt, nor one outside every area)."""
    found = area_root(areas, composed(path))
    return found is not None and found[0] != EXEMPT


def public_files(source: Path):
    """Every file background.txt makes public, with the stamp its prints were taken at."""
    areas = load_areas()
    for entry in read_lines(source):
        if entry.startswith("published "):
            yield from published_files(expand(entry.split(None, 1)[1]), areas)
        else:
            yield from walked_files(expand(entry))


def public_prints(name: str, text: str) -> set[int]:
    """What a public file makes unremarkable: every run of its prose, every line of its code."""
    prints = {v for line in text.splitlines() if (v := line_print(line)) is not None}
    if (Path(name).suffix.lower() in {".md", ".rst", ".txt"}
            or is_license_text(Path(name).name)):
        # A license reads the same however each copy wraps its lines, so its runs are kept too.
        prints |= fingerprints(text)
    return prints


def public_table() -> Path:
    # Kept in the folder of the key: public text printed another way is never mistaken for the old table.
    return PRINTS / "background.bin"


def public_id_path() -> Path:
    return PRINTS / "background.id"


def read_public_id() -> str:
    """The name the table of public text on disk goes by: a hash of what it holds ("" when there
    is no table, or it was built before tables had a name). An area's tables are merged against
    one table of public text, and the summary keeps that table's name (`public`): when the two
    differ, what became public since is still in the area's tables."""
    try:
        return public_id_path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def publish_public(table: array, ident: str, heads: dict[str, str] | None = None, *,
                   keep_time: float | None = None) -> None:
    """Put a built table in place, then its name beside it, then the heads it was read at. Stopped
    between the two, the old name stays beside the new table: the areas' tables are then not merged
    again until the next rebuild, which only leaves flagged what the new table would have cleared.
    A table that only had text added (`extend_public`) keeps the time of its last full build
    (`keep_time`): its week, and the edits of the settings since, are counted from that build."""
    atomic_write(public_table(), table.tobytes(), keep_time=keep_time)
    atomic_write(public_id_path(), ident)
    if heads is not None:
        atomic_write(public_heads_path(), json.dumps(heads, sort_keys=True))


def public_heads_path() -> Path:
    return PRINTS / "background.heads"


def published_heads(source: Path) -> dict[str, str]:
    """The commit each published repository's remote default branch is at (= what `published_files`
    reads), by repository. A head that moved since the table was built is text made public since."""
    heads: dict[str, str] = {}
    for entry in read_lines(source):
        if entry.startswith("published "):
            for repo in published_repos(expand(entry.split(None, 1)[1])):
                if head := remote_head(repo):
                    heads[repo] = head[1]
    return heads


def public_roots(source: Path) -> list[Path]:
    """The folders the table of public text is read from (= `public_files`): a folder background.txt
    lists, and each repository under a `published` one."""
    roots: list[Path] = []
    for entry in read_lines(source):
        if entry.startswith("published "):
            roots += [Path(repo) for repo in published_repos(expand(entry.split(None, 1)[1]))]
        else:
            roots.append(expand(entry))
    return roots


def public_is_behind(source: Path) -> bool:
    """A published repository moved since the table was built (= its words are public and the table
    does not hold them yet). Waiting out the week, an area that took up such words stopped the very
    repository that had published them."""
    heads = published_heads(source)
    if not heads:
        return False
    try:
        kept = json.loads(public_heads_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return kept != heads


def public_is_edited(cached: Path, source: Path) -> bool:
    """background.txt, or a file of areas that decides which published files are an area's, was
    written after the table was built: what is public changed."""
    lines = [guard_places.setting("areas.txt"), *(folder / "areas.txt" for _, folder in area_folders()),
             *tier_files.files()]
    built = cached.stat().st_mtime
    return source.stat().st_mtime >= built or any(f.is_file() and f.stat().st_mtime >= built for f in lines)


def public_is_aged(cached: Path) -> bool:
    """Past its week since the last full build."""
    return time.time() - cached.stat().st_mtime >= BACKGROUND_MAX_AGE


def public_is_old(cached: Path) -> bool:
    """Past its week, or behind what the published repositories carry now (= `public_is_behind`)."""
    return public_is_aged(cached) or public_is_behind(guard_places.setting("background.txt"))


def build_public(source: Path) -> tuple[array, str]:
    """Build the table of public text, reading only the files that changed since the last build.
    Returns the table and the name it goes by (`read_public_id`); `publish_public` puts it in place.

    Each file's prints are kept, with the stamp they were taken at, in one pack beside an index
    (key -> stamp, where its prints start in the pack, how many). A file whose stamp holds is
    copied from the old pack; only a new or changed one is read and printed. The table is the
    union of them all, put together from sorted runs of at most PUBLIC_RUN prints so that the
    whole of it is never held as one set."""
    kept_in = PRINTS / "public"
    kept_in.mkdir(parents=True, exist_ok=True)
    index_path = kept_in / "index.json"
    try:
        old = json.loads(index_path.read_text()) if index_path.is_file() else {}
    except ValueError:
        old = {}
    old_pack = kept_in / old.get("pack", "") if old.get("pack") else None
    if old_pack is None or not old_pack.is_file():
        old, old_pack = {}, None
    known = old.get("files", {})
    files: dict = {}
    runs: list[array] = []
    pending: set[int] = set()
    fd, tmp = tempfile.mkstemp(dir=kept_in, prefix="pack.", suffix=".bin")
    try:
        with os.fdopen(fd, "wb") as out, (open(old_pack, "rb") if old_pack else contextlib.nullcontext()) as before:
            position = 0
            for key, stamp, name, read in public_files(source):
                chunk, was = array("Q"), known.get(key)
                if was and was[0] == stamp:
                    before.seek(was[1] * chunk.itemsize)
                    chunk.frombytes(before.read(was[2] * chunk.itemsize))
                if not was or was[0] != stamp or len(chunk) != was[2]:
                    text = read()
                    prints = public_prints(name, text) if text is not None else set()
                    chunk = array("Q", prints)       # in no order: the table is sorted from the runs
                    pending |= prints
                else:
                    pending.update(chunk)
                out.write(chunk.tobytes())
                files[key] = [stamp, position, len(chunk)]
                position += len(chunk)
                if len(pending) >= PUBLIC_RUN:
                    runs.append(array("Q", sorted(pending)))
                    pending = set()
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    runs.append(array("Q", sorted(pending)))
    table, last = array("Q"), None
    for value in heapq.merge(*runs):
        if value != last:
            table.append(value)
        last = value
    # The index names its pack, so the two are replaced as one: until the index is written the
    # old index still points at the old pack, whole.
    atomic_write(index_path, json.dumps({"pack": Path(tmp).name, "files": files}))
    for stale in kept_in.glob("pack.*.bin"):
        if stale.name != Path(tmp).name:
            stale.unlink(missing_ok=True)
    return table, hashlib.blake2b(table.tobytes(), digest_size=8).hexdigest()


def extend_public(source: Path, areas: dict[str, list[Path]]) -> tuple[array, str, dict[str, str], array] | None:
    """The table of public text with what the published repositories made public since it was
    built added to it: (table, its name, the heads it is read at, the prints it gained).

    Only the files that changed between the head the table was read at and the head now are read
    (a repository the table has not seen is read whole). What was public stays public: a sentence
    once published lies in the history of the remote, so a file that was removed or rewritten takes
    nothing out of the table until the next full build (`build_public`), and the table is the old
    one with the new prints put in place, however many files the table was built from. None when
    that is not so: no table or no head kept beside it, a head the history does not lead on from."""
    before = read_public_id()
    try:
        kept = json.loads(public_heads_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    table = read_table(public_table())
    if not before or not table or not isinstance(kept, dict):
        return None
    heads = published_heads(source)
    printed: set[int] = set()
    seen: set[tuple[str, str]] = set()      # a worktree of a published repository carries the same files
    for repo, commit in heads.items():
        if kept.get(repo) == commit:
            continue
        files = tree_files(repo, commit, areas) if repo not in kept else changed_files(repo, kept[repo], commit, areas)
        if files is None:
            return None
        for _key, stamp, name, read in files:
            if (stamp, name) in seen:
                continue
            seen.add((stamp, name))
            text = read()
            if text is not None:
                printed |= public_prints(name, text)
    added = new_to(table, printed)
    if not added:
        return table, before, heads, added
    table = inserted(table, added)
    return table, hashlib.blake2b(table.tobytes(), digest_size=8).hexdigest(), heads, added


def publish_extended(step: tuple[array, str, dict[str, str], array], areas: dict[str, list[Path]],
                     built_at: float) -> None:
    """Put the table `extend_public` gave in place, and take what it gained out of the areas' tables.
    They were merged against the table before it, so each is that table less the new prints: the
    areas are not walked or merged anew. An area table that is not in step with the table before
    (a walk that did not finish) is merged anew, as when the table was built anew."""
    table, ident, heads, added = step
    before = read_public_id()
    if not added:
        atomic_write(public_heads_path(), json.dumps(heads, sort_keys=True))
        return
    # The build lock is taken before the new table shows: a scan never finds it beside tables
    # nobody is merging.
    _PUBLIC[:] = [(table, ident)]
    with lock_file(wait=True):
        summary = built_summary()
        if not areas or summary is None:
            publish_public(table, ident, heads, keep_time=built_at)
        elif summary.get("public", "") != before:
            publish_public(table, ident, heads, keep_time=built_at)
            _build_locked(areas, full=True)
        else:
            for name, counted in summary["areas"].items():
                for path in (PRINTS / f"{name}.bin", PRINTS / f"{name}.delta.bin"):
                    if path.is_file():
                        kept = read_table(path)
                        left = without(kept, added)
                        if left is not kept:
                            atomic_write(path, left.tobytes())
                        if path.name == f"{name}.bin":
                            counted["fingerprints"] = len(left)
            publish_public(table, ident, heads, keep_time=built_at)
            summary["public"] = ident
            atomic_write(SUMMARY, json.dumps(summary, indent=1))


def rebuild_public(source: Path, areas: dict[str, list[Path]]) -> None:
    """Build the table of public text anew (`build_public`), and merge the areas' tables anew
    against it when what is public changed."""
    before = read_public_id()
    heads = published_heads(source)
    table, ident = build_public(source)
    if ident == before or not areas or not SUMMARY.is_file():
        publish_public(table, ident, heads)
        return
    # What is public changed, and the areas' tables were merged against the old table.
    # They are merged anew here, so that no scan has to do it. The build lock is taken
    # before the new table shows: a scan never finds it beside tables nobody is merging.
    _PUBLIC[:] = [(table, ident)]
    with lock_file(wait=True):
        publish_public(table, ident, heads)
        _build_locked(areas, full=True)


def refresh_public(source: Path, cached: Path) -> None:
    """Bring the table of public text up to date, holding the lock of the table (the caller takes
    it). A table that is only behind a published repository is extended with what that repository
    made public since (`extend_public`); one that is past its week, older than a setting that
    decides what is public, or that cannot be extended is built anew (`rebuild_public`). The heads
    are looked at again after each step, so a repository that moved while it ran is caught up with
    here, by this process, and the scan that sees the table current starts none."""
    try:
        areas = load_areas()
    except ValueError:
        areas = {}
    rebuilt = False
    for _ in range(CATCH_UP_ROUNDS):
        built = cached.is_file() and not public_is_edited(cached, source)
        if built and not public_is_old(cached):
            return
        started = time.time()
        step = extend_public(source, areas) if built and not public_is_aged(cached) else None
        if step is None:
            if rebuilt:
                return      # built anew a moment ago and still not current: the next scan looks into it
            rebuild_public(source, areas)
            rebuilt = True
            continue
        publish_extended(step, areas, cached.stat().st_mtime)
        say(f"table of public text extended by {len(step[3])} prints in {time.time() - started:.1f}s")


def rebuild_public_apart() -> None:
    """Start the refresh of the public table as a process of its own, unless one is at it or has
    just been started. The process outlives the scan that started it: a commit that ends, or is
    given up on, does not stop the refresh half way."""
    started = PRINTS / "background.started"
    with contextlib.suppress(OSError):
        if time.time() - started.stat().st_mtime < SPAWN_GRACE:
            return      # a scan started one a moment ago, and it has not taken the lock yet
    with lock_file(wait=False, name=PUBLIC_LOCK) as free:
        if not free:
            return
    started.touch()
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--refresh-public"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


#: The table of public text, once this process has it: a scan asks for it more than once (to take
#: public runs out of an area's table, then to judge a line), and reads it from disk one time.
_PUBLIC: list[tuple[array, str]] = []


def background_prints(wait: bool = False) -> array:
    """The table of public text, as this process first found it (`current_public`)."""
    if not _PUBLIC:
        _PUBLIC.append(current_public(wait))
    return _PUBLIC[0][0]


def public_id() -> str:
    """The name of the table `background_prints` gives this process."""
    background_prints()
    return _PUBLIC[0][1]


def current_public(wait: bool = False) -> tuple[array, str]:
    """Runs of public text, sorted, and the name the table goes by. Public text changes rarely,
    so it keeps for a week.

    A table past its week is used as it is while a process of its own rebuilds it
    (`rebuild_public_apart`): a commit does not wait for text that almost never changes, and an
    old table only fails to clear what became public since it was built. A table older than
    background.txt is rebuilt here and now -- the operator changed what is public and expects the
    next scan to know -- and so is one that does not exist yet, or any that is not current when
    the caller asks to wait (`--refresh`). One process builds at a time; another that needs the
    table waits for it rather than build beside it."""
    cached, source = public_table(), guard_places.setting("background.txt")
    if not source.is_file():
        return array("Q"), ""
    if cached.is_file() and not public_is_edited(cached, source):
        if not public_is_old(cached):
            return read_table(cached), read_public_id()
        if not wait:
            days = int((time.time() - cached.stat().st_mtime) // 86400)
            why = f"{days} days old" if days * 86400 >= BACKGROUND_MAX_AGE else "behind a published repository"
            say(f"the table of public text is {why}: this scan uses it as it is, and it is "
                "being rebuilt apart from the scan (text made public since may still be flagged)")
            rebuild_public_apart()
            return read_table(cached), read_public_id()
    with lock_file(wait=True, name=PUBLIC_LOCK):
        # Whoever held the lock may have built it while this process waited.
        if cached.is_file() and not public_is_edited(cached, source) and not public_is_old(cached):
            return read_table(cached), read_public_id()
        say("reading the public text (files unchanged since the last time are not read again)...")
        started = time.time()
        heads = published_heads(source)
        table, ident = build_public(source)
        publish_public(table, ident, heads)
        say(f"table of public text built in {time.time() - started:.1f}s: {len(table)} prints")
        return table, ident


def present(table: array, value: int) -> bool:
    at = bisect.bisect_left(table, value)
    return at < len(table) and table[at] == value


def read_table(path: Path) -> array:
    table = array("Q")
    if path.is_file():
        table.frombytes(path.read_bytes())
    return table


def inner_roots(areas: dict[str, list[Path]], name: str) -> list[tuple[str, Path]]:
    """(name, root) of every other line of the areas whose folder lies inside one of `name`'s."""
    return [(other, r) for other, rs in areas.items() if other != name for r in rs
            if any(holds_below(root, r) for root in areas[name])]


def area_root(areas: dict[str, list[Path]], path: Path) -> tuple[str, Path] | None:
    """(area, root) of the innermost area holding path (= the one whose root is longest), the root
    itself included; None inside `_outside`."""
    best = max(((len(r.parts), n, r) for n, rs in areas.items() for r in rs if line_holds(n, r, path)),
               default=None)
    return (best[1], best[2]) if best and best[1] != NO_AREA else None


def document_prints(path: Path, stamp: str, read, known: dict, index: dict, area: str) -> tuple[bool, str | None]:
    """Make sure one document's runs are on disk; reuse them while its stamp holds.
    (False, why) = unreadable, why said plainly enough that --status / --summary can group by it
    without naming the document (a time-out, a missing extractor, or its exit code)."""
    key = str(path)
    fid = hashlib.sha1(key.encode()).hexdigest()
    cached = known.get(key)
    if not (cached and cached[0] == stamp and (DOCS / f"{fid}.bin").is_file()):
        kind, reader = read
        try:
            units = reader()
        except subprocess.TimeoutExpired:
            return False, "timed out"
        except FileNotFoundError:
            return False, "the extractor is not installed"
        except zipfile.BadZipFile:
            return False, "not a valid Office document"
        except (OSError, ValueError) as error:
            return False, str(error) or error.__class__.__name__
        prints: set[int] = set()
        for unit in units:
            if kind == "runs":
                prints |= fingerprints(unit)
            elif (value := line_print(unit, "row" if kind == "rows" else "line")) is not None:
                prints.add(value)
        atomic_write(DOCS / f"{fid}.bin", array("Q", sorted(prints)).tobytes())
    index[key] = [stamp, fid, area]
    return True, None


def merged(fids: list[str], allowed: set[int], public: array) -> array:
    """The union of many documents' sorted runs, minus what is fine to send or public."""
    out, last = array("Q"), None
    for value in heapq.merge(*(read_table(DOCS / f"{f}.bin") for f in fids)):
        if value != last and value not in allowed and not present(public, value):
            out.append(value)
        last = value
    return out


def build(areas: dict[str, list[Path]], full: bool = True, wait: bool = False) -> dict:
    """_build_locked, but only one process at a time walks and writes: the lock is taken first, and
    a process that cannot take it right away uses the summary already on disk instead of waiting or
    walking beside whoever holds it. Waiting is only worth it when there is nothing on disk yet to
    fall back to (a fresh machine, or the cache wiped by --refresh), or when the build was asked
    for by hand (`wait`): a walk under way may be keeping the tables it found."""
    have_index = SUMMARY.is_file()
    with lock_file(wait=wait or not have_index) as acquired:
        if acquired:
            return _build_locked(areas, full)
    existing = built_summary()
    if existing is not None:
        return existing
    # have_index was true a moment ago and yet nothing is there now, and the non-blocking try
    # above lost the race anyway: vanishingly rare, and waiting properly is the safe way out.
    with lock_file(wait=True):
        return _build_locked(areas, full)


def tables_mark(areas: dict[str, list[Path]]) -> str:
    """A mark of the settings an area's table is made with besides its documents: the folders kept
    out of the walk and the phrases allowed. A table made under another mark holds what they now
    leave out (a folder put in ignore.txt, a phrase added to allow.txt) until it is merged anew."""
    import hashlib   # loaded where it is used: the agent's entry guard reads this file on every call
    allowed = sorted(read_lines(guard_places.setting("allow.txt")))
    ignored = sorted(str(p) for p in ignored_folders(areas))
    return hashlib.sha256(json.dumps([allowed, ignored]).encode()).hexdigest()[:16]


def remove_old_stores() -> None:
    """Drop the stores of other print keys that nothing has written to for STORE_KEEP_SECONDS. A
    version that is still running keeps its summary written (a walk at least every MAX_AGE), so a
    store that was touched within the time is one that two versions are still sharing the machine with.
    Only a folder named as a key names (STORE_NAME) is a store: CACHE may be pointed at a folder that
    holds other things."""
    now = time.time()
    for folder in CACHE.glob("prints-*"):
        if folder == PRINTS or not STORE_NAME.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        try:
            touched = (folder / "summary.json" if (folder / "summary.json").is_file() else folder).stat().st_mtime
        except OSError:
            continue
        if now - touched > STORE_KEEP_SECONDS:
            shutil.rmtree(folder, ignore_errors=True)


def _build_locked(areas: dict[str, list[Path]], full: bool) -> dict:
    """Walk every area and reuse the runs of every document whose stamp holds. A full build merges
    each area's table anew; otherwise the documents that changed go to the area's delta table and
    the merge waits until the delta grows past MAX_DELTA (= a walk costs the walk, not the merge).
    The table is merged anew all the same when it holds prints no document gives any more: a
    document of it gone from disk, rewritten, moved out of the area or into an ignored folder (seen
    here, or by catch_up() before: `stale` in the summary), or the table made under other settings
    (tables_mark)."""
    started = time.time()
    tier_files.walk()       # the list of the tiers' boundary.txt files is made anew with the tables
    public = background_prints()
    allowed: set[int] = set()
    for phrase in read_lines(guard_places.setting("allow.txt")):
        allowed |= fingerprints(phrase)
    DOCS.mkdir(parents=True, exist_ok=True)
    old = json.loads(INDEX.read_text()) if INDEX.is_file() else {}
    previous = json.loads(SUMMARY.read_text()) if SUMMARY.is_file() else {}
    index: dict = {}
    ignored = ignored_folders(areas)
    repos = Repos()
    mark = tables_mark(areas)
    summary = {"built": started, "checked": started, "run": [RUN, LATIN_RUN], "areas": {}, "unreadable": [],
               "settings": mark}
    folders: dict = {}
    merged_all = True       # every area's table was merged anew against this table of public text
    for name, roots in areas.items():
        if name in UNSCANNED:
            continue
        fids, changed = [], []
        for path, stamp, read in documents(roots, inner_roots(areas, name), ignored, repos, folders):
            key = str(path)
            fresh = key not in old or old[key][0] != stamp or old[key][2] != name
            ok, why = document_prints(path, stamp, read, old, index, name)
            if not ok:
                summary["unreadable"].append([key, why])
                continue
            fids.append(index[key][1])
            if fresh or (not full and old[key][-1] == "delta"):
                index[key].append("delta")
                changed.append(index[key][1])
        base = PRINTS / f"{name}.bin"
        # Prints in the table that no document gives now: the document left it or changed.
        stale = name in previous.get("stale", []) or any(
            entry[2] == name and entry[-1] != "delta"
            and (key not in index or index[key][0] != entry[0] or index[key][2] != name)
            for key, entry in old.items())
        keep_base = (not full and base.is_file() and name in previous.get("areas", {})
                     and len(changed) <= MAX_DELTA and not stale and previous.get("settings") == mark)
        if keep_base:
            merged_all = False
            atomic_write(PRINTS / f"{name}.delta.bin", merged(changed, allowed, public).tobytes())
            count = len(read_table(base))
        else:
            table = merged(fids, allowed, public)
            atomic_write(base, table.tobytes())
            (PRINTS / f"{name}.delta.bin").unlink(missing_ok=True)
            for key, entry in index.items():
                if entry[2] == name and entry[-1] == "delta":
                    entry.pop()
            count = len(table)
        summary["areas"][name] = {"documents": len(fids), "fingerprints": count}
    kept = {v[1] for v in index.values()}
    for stale in {v[1] for v in old.values()} - kept:
        (DOCS / f"{stale}.bin").unlink(missing_ok=True)
    atomic_write(INDEX, json.dumps(index))
    atomic_write(FOLDERS, json.dumps(folders))
    # A table kept from before was merged against the table of public text of that time.
    summary["public"] = public_id() if merged_all else previous.get("public", "")
    summary["seconds"] = round(time.time() - started, 1)
    atomic_write(SUMMARY, json.dumps(summary, indent=1))
    if full:
        remove_old_stores()
    return summary


def spotlight_changes(roots: list[Path], since: float, known: dict) -> dict[Path, list[Path] | None]:
    """Per outermost root (one not inside another of roots), the files under it whose content
    changed since `since`, as Spotlight knows them -- or None for a root Spotlight cannot be trusted
    to answer for: its volume's indexing is off, a question about it failed or was not answered within
    SPOTLIGHT_WAIT of the questions being asked, or it is not indexed (= Spotlight cannot find a document already known to be
    there). A failure tied to no root (not macOS: the tools do not start) is every root's.

    A root that holds no document known yet gives Spotlight nothing to be checked against, and
    Spotlight answers nothing for a folder it does not index: such a root is walked instead
    (unvouched_changes), so a document created in a new area is read at the next scan."""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(since - 60))   # a minute of slack for the indexer
    tops = [r for r in dict.fromkeys(roots) if not any(o != r and o in r.parents for o in roots)]
    mount_of: dict[Path, Path] = {}
    for root in tops:
        mount = root
        while not os.path.ismount(mount) and mount != mount.parent:
            mount = mount.parent
        mount_of[root] = mount
    answers: dict[Path, list[Path] | None] = {root: [] for root in tops}
    # Every question at once: each is a separate indexer round trip. Each names the roots it answers for.
    asks: list[tuple[str, list[Path], Path | None, subprocess.Popen]] = []
    try:
        for mount in dict.fromkeys(mount_of.values()):
            asks.append(("state", [r for r in tops if mount_of[r] == mount], None, subprocess.Popen(
                ["mdutil", "-s", str(mount)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)))
        for root in tops:
            # Known paths and roots are both absolute and normalised, so a prefix is the parent test
            # (building a Path per known document costs a second on tens of thousands of them). The keys
            # are matched in C (map, compress) and only a match is looked for on disk, in the same order.
            inside = f"{root}{os.sep}"
            under = itertools.compress(known, map(str.startswith, known, itertools.repeat(inside)))
            probe = next((Path(k) for k in under if os.path.isfile(k)), None)
            if probe is None:
                answers[root] += unvouched_changes(root, known)
                continue
            asks.append(("probe", [root], probe, subprocess.Popen(
                ["mdfind", "-onlyin", str(probe.parent), "-name", probe.name],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)))
            asks.append(("changed", [root], root, subprocess.Popen(
                ["mdfind", "-onlyin", str(root), f"kMDItemFSContentChangeDate >= $time.iso({stamp})"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)))
    except OSError:
        for _, _, _, ask in asks:
            ask.kill()
            ask.communicate()
        return dict.fromkeys(tops)
    deadline = time.monotonic() + SPOTLIGHT_WAIT
    for kind, owners, subject, ask in asks:
        if all(answers[r] is None for r in owners):
            # A root already found not answered: its later questions are not waited for.
            ask.kill()
            ask.communicate()
            continue
        try:
            out, _ = ask.communicate(timeout=max(SPOTLIGHT_READ, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            ask.kill()
            ask.communicate()
            answers.update(dict.fromkeys(owners))
            continue
        if (ask.returncode != 0 or (kind == "state" and "Indexing enabled" not in out)
                or (kind == "probe" and str(subject) not in out.splitlines())):
            answers.update(dict.fromkeys(owners))
        elif kind == "changed":
            answers[subject] += [Path(p) for p in out.splitlines() if p]
    return answers


def unvouched_changes(root: Path, known: dict) -> list[Path]:
    """Files under a root that the index does not know or whose content moved since it read
    them: a root Spotlight cannot be checked for, walked by itself. It holds no document yet, so
    the walk is short; a file in it that is no document is listed and passed over by the caller."""
    found = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            path = Path(folder, name)
            entry = known.get(str(path))
            try:
                moved = entry is None or stamp_stat(entry[0]) != content_stat(path, path.stat())
            except OSError:
                continue
            if moved:
                found.append(path)
    return found


def stamp_stat(stamp: str) -> tuple[int, int] | None:
    """(mtime_ns, size) a document's stamp holds, or None when this cannot parse it (made with another
    PRINT_KEY, or something malformed) -- then it is safest read as changed, not trusted."""
    parts = stamp.split(":")
    if len(parts) != 4 or parts[0] != PRINT_KEY:
        return None
    try:
        return int(parts[2]), int(parts[3])
    except ValueError:
        return None


def stat_changes(index: dict) -> tuple[list[Path], list[Path]]:
    """(changed, removed) among the documents the index already knows, found by comparing the
    size and modification time it recorded with what `stat` gives now -- no folder is listed and
    no file is opened. This is the fallback for when Spotlight cannot answer (disabled, or an
    area it does not index): it catches every one of them edited or deleted since the last look; the documents
    created since then are folder_changes()'. A stamp this cannot parse counts as changed: its
    print is rebuilt rather than trusted on faith."""
    changed, removed = [], []
    # The index's keys are paths already normalised by str(Path): they are stat'ed as they are. Making a
    # Path of each and a string of it again cost as much as the stat itself on a hundred thousand of them.
    databases = tuple(DATABASES)
    for key, entry in index.items():
        known = stamp_stat(entry[0])
        try:
            st = os.stat(key)
        except OSError:
            removed.append(Path(key))
            continue
        # content_stat adds a write-ahead log to a database alone: a name that does not end like one
        # has no suffix in DATABASES, and its content_stat is the stat's own two values.
        if key.lower().endswith(databases):
            now = content_stat(Path(key), st)
        else:
            now = (st.st_mtime_ns, st.st_size)
        if known is None or now != known:
            changed.append(Path(key))
    return changed, removed


def folder_changes(index: dict, within: list[Path] | None = None) -> list[Path] | None:
    """Files the index does not know yet in the folders whose modification time moved since the
    last look -- the documents created since then, which stat_changes() cannot see (creating,
    removing or renaming a file changes its folder's time). Only those folders are listed; a new
    folder is walked whole. The folder list is brought up to date. `within`: only the folders at or
    under these roots are looked at (the rest of the list is kept as it is). None when there is no
    folder list yet (a cache from before it was kept): the caller then walks everything once."""
    if not FOLDERS.is_file():
        return None
    folders = json.loads(FOLDERS.read_text())
    looked = list(folders.items())
    if within is not None:
        tops = {str(root) for root in within}
        prefixes = tuple(f"{top}{os.sep}" for top in tops)
        looked = [(folder, mtime) for folder, mtime in looked if folder in tops or folder.startswith(prefixes)]
    new: list[Path] = []
    moved = False
    # The folders' keys are the normalised paths os.walk gave: they are stat'ed as strings and what is
    # in one is named by its DirEntry's path (= folder/name). A Path is made only of what is returned.
    for folder, mtime in looked:
        try:
            now = os.stat(folder).st_mtime_ns
        except OSError:
            folders.pop(folder)
            moved = True
            continue
        if now == mtime:
            continue
        folders[folder] = now
        moved = True
        with contextlib.suppress(OSError):
            for entry in os.scandir(folder):
                if entry.name.startswith(".") or entry.name in SKIP_DIRS:
                    continue
                path = entry.path
                if entry.is_dir(follow_symlinks=False):
                    if path in folders:
                        continue
                    for sub, dirs, files in os.walk(path):
                        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
                        with contextlib.suppress(OSError):
                            folders[sub] = os.stat(sub).st_mtime_ns
                        new += [Path(sub, f) for f in files]
                elif entry.is_file(follow_symlinks=False) and path not in index:
                    new.append(Path(path))
    if moved:
        atomic_write(FOLDERS, json.dumps(folders))
    return new


def found_changes(roots: list[Path], since: float, index: dict) -> tuple[list[Path], list[Path]] | None:
    """(changed, removed) under roots since `since`: what Spotlight answers for each root it answers
    for, and what the stat fallback finds under the others (stat_changes, folder_changes, and a walk of
    each of their roots that holds no known document). Only the fallback finds a document removed.
    None = a full walk is needed first: a root Spotlight does not answer for, and no folder list yet."""
    answers = spotlight_changes(roots, since, index)
    blind = [root for root, answer in answers.items() if answer is None]
    changed = [path for answer in answers.values() if answer is not None for path in answer]
    if not blind:
        return changed, []
    if len(blind) == len(answers):
        # No root answered: the whole index and folder list, as when Spotlight cannot answer at all.
        within, part, walked = None, index, roots
    else:
        # The known documents and the roots under the roots not answered for, by their prefix (matched in C).
        within = blind
        prefixes = tuple(f"{root}{os.sep}" for root in blind)
        part = dict(itertools.compress(index.items(), map(str.startswith, index, itertools.repeat(prefixes))))
        walked = [root for root in roots if root in blind or str(root).startswith(prefixes)]
    created = folder_changes(index, within)
    if created is None:
        return None
    stat_changed, removed = stat_changes(part)
    changed += stat_changed + created
    # A root made after the last walk is in no folder list: one holding no known document is walked.
    # The test runs over every known path for each root: its prefix is made once, and the loop
    # over the keys stays in C (map) rather than a generator step per key.
    for root in walked:
        inside = f"{root}{os.sep}"
        if not any(map(str.startswith, part, itertools.repeat(inside))):
            changed += unvouched_changes(root, index)
    return changed, removed


def catch_up(areas: dict[str, list[Path]], summary: dict) -> dict | None:
    """Add the documents changed since the last look to per-area delta tables. Past MAX_DELTA of
    them the summary says a full walk is due (`walk_due`). None = a full walk is needed first (a
    root Spotlight could not answer for, and no folder list yet to fall back to: found_changes). A
    document whose prints are in an area's table and that was rewritten or deleted since leaves its
    old prints in that table, and a sentence taken out of a draft went on being the area's text for hours: a small
    area's table is merged anew here from the prints kept per document (no document is read again),
    and a larger one gets a full walk started apart (`walk_soon`) that this scan does not wait for.
    One the stat fallback finds gone is also dropped from the index at once (it can name no folder
    to have missed a new document in).

    Skipped, unchanged, when another process already holds the build lock: its own update (or
    the fuller one under way) is used instead of two processes walking or writing together."""
    with lock_file(wait=False) as acquired:
        if not acquired:
            return summary
        began = time.time()
        index = json.loads(INDEX.read_text()) if INDEX.is_file() else {}
        roots = [r for n, rs in areas.items() if n not in UNSCANNED for r in rs]
        found = found_changes(roots, summary["checked"], index)
        if found is None:
            return None
        changed, removed = found
        started = time.time()
        found_in = started - began
        # Many documents, or a long read, before the scan answers: say so with the time the reads so
        # far give it, then how long they took and on what.
        try:
            rates = json.loads(READ_RATES.read_text())
        except (OSError, ValueError):
            rates = {}
        expected = estimate(Counter(p.suffix.lower() or "(no extension)" for p in changed), rates)
        loud = len(changed) > MAX_DELTA or (expected is not None and expected > LOUD_SECONDS)
        if loud:
            about = f", about {expected:.0f}s by the reads so far" if expected is not None else ""
            say(f"reading {len(changed)} documents changed since the last look before this scan{about}...")
        spent: Counter = Counter()
        counted: Counter = Counter()
        ignored = ignored_folders(areas)
        repos = Repos()
        touched: set[str] = set()
        dropped = False
        # The areas a document whose old prints are in their table was rewritten or deleted in.
        replaced: set[str] = set()
        for path in removed:
            stale = index.pop(str(path), None)
            if stale is None:
                continue
            dropped = True
            if stale[-1] != "delta":
                replaced.add(stale[2])
            if not any(v[1] == stale[1] for v in index.values()):
                (DOCS / f"{stale[1]}.bin").unlink(missing_ok=True)
        # A database's write-ahead log is read with the database: its change is the database's.
        resolving = time.time()
        changed = list(dict.fromkeys(database_read_with(expand(str(c))) for c in changed))
        passing = time.time()
        for path in changed:
            found = area_root(areas, path)
            if found is None or found[0] == EXEMPT or is_ignored(path, ignored):
                continue
            area, root = found
            if len(path.parts) == len(root.parts):
                # An area's root folder: Spotlight lists folders whose content moved, and asked
                # under an outer area it lists a nested area's root among them. It is no document.
                continue
            if any(p in SKIP_DIRS or p.startswith(".") for p in path.parts[len(root.parts):-1]):
                continue
            # Its prints are in the area's table when the last walk read it (no delta mark).
            before = index.get(str(path))
            in_table = before is not None and before[-1] != "delta"
            read_began = time.time()
            found = document(path, repos, root=root)
            ok = found and document_prints(path, *found, index, index, area)[0]
            kind = path.suffix.lower() or "(no extension)"
            spent[kind] += time.time() - read_began
            counted[kind] += 1
            if ok:
                index[str(path)].append("delta")
                touched.add(area)
            if in_table and (not path.exists() or index[str(path)][0] != before[0]):
                replaced.add(area)
        passed = time.time()
        if counted:
            atomic_write(READ_RATES, json.dumps(updated(rates, spent, counted)))
        if loud:
            # The reads are timed one by one; the steps around them are timed too, so a long pass
            # whose reads were short names the step that took it.
            slowest = ", ".join(f"{kind} {seconds:.0f}s ({counted[kind]})" for kind, seconds in spent.most_common(3))
            reads = sum(spent.values())
            say(f"read {len(changed)} changed documents in {time.time() - started:.0f}s; most of it on {slowest}; "
                f"outside the reads: getting ready {resolving - started:.0f}s, resolving the names "
                f"{passing - resolving:.0f}s, placing each in its area {max(passed - passing - reads, 0):.0f}s, "
                f"keeping the read rates {time.time() - passed:.0f}s")
        read_in = time.time() - started
        deltas = {n: [v[1] for v in index.values() if v[2] == n and v[-1] == "delta"] for n in touched}
        if sum(len(f) for f in deltas.values()) > MAX_DELTA:
            # The delta is written all the same (= what changed is seen now); the full walk that
            # folds it into the area's table is due, and kept due until a walk writes a new summary.
            summary["walk_due"] = True
        if touched or replaced:
            allowed: set[int] = set()
            for phrase in read_lines(guard_places.setting("allow.txt")):
                allowed |= fingerprints(phrase)
            public = background_prints()
            for name, fids in deltas.items():
                atomic_write(PRINTS / f"{name}.delta.bin", merged(fids, allowed, public).tobytes())
            for name in replaced:
                fids = [v[1] for v in index.values() if v[2] == name]
                if len(fids) > SMALL_AREA:
                    # The walk merges this table anew: the index no longer tells it what is stale.
                    summary["walk_soon"] = True
                    summary["stale"] = sorted(set(summary.get("stale", [])) | {name})
                    continue
                table = merged(fids, allowed, public)
                atomic_write(PRINTS / f"{name}.bin", table.tobytes())
                (PRINTS / f"{name}.delta.bin").unlink(missing_ok=True)
                for entry in index.values():
                    if entry[2] == name and entry[-1] == "delta":
                        entry.pop()
                summary["areas"][name] = {"documents": len(fids), "fingerprints": len(table)}
                dropped = True
        if touched or dropped:
            atomic_write(INDEX, json.dumps(index))
        summary["checked"] = started
        atomic_write(SUMMARY, json.dumps(summary, indent=1))
        took = time.time() - began
        if took > SLOW_SAY:
            read = sum(counted.values())
            say(f"brought the tables up to date in {took:.0f}s: finding what changed {found_in:.0f}s, "
                f"reading {read} document{'' if read == 1 else 's'} {read_in:.0f}s, "
                f"merging {max(took - found_in - read_in, 0):.0f}s")
        return summary


def say_built(summary: dict) -> None:
    documents = sum(a["documents"] for a in summary["areas"].values())
    say(f"built in {summary['seconds']}s: {documents} documents in {areas_count(summary['areas'])}"
        " (--status names them)")
    if summary["unreadable"]:
        say(unreadable_line(summary["unreadable"]))


def walk_apart(summary: dict, wait: float = WALK_WAIT, *,
               unwaited: str = "this scan has no time left to wait for a walk") -> dict:
    """A full walk is due (the tables are past MAX_AGE, or the delta past MAX_DELTA). Start it as a
    process of its own -- unless one is at it -- and wait for it up to `wait`: a walk done by then
    is used as if walked here. Past that, this scan goes on with the tables on disk, which catch_up()
    has just brought up to date, and the walk finishes apart: a scan given up on by its caller does
    not stop it half way, and the next scan finds it done. `unwaited` is why, when `wait` is 0."""
    with lock_file(wait=False) as free:
        if not free:
            return summary
    say("walking the private documents (unchanged ones are reused)...")
    walk = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--walk"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        code = walk.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        if wait:
            say(f"the walk takes longer than {wait:g}s: it goes on apart from this scan, which uses the "
                "tables brought up to date just now")
        else:
            say(f"{unwaited}: its walk goes on apart from this scan, which uses the tables brought up to "
                "date just now")
        return summary
    built = built_summary()
    if code != 0 or built is None or built["built"] <= summary["built"]:
        say(f"the walk did not finish (exit {code}): this scan uses the tables brought up to date just now")
        return summary
    say_built(built)
    return built


class NotBuilt(Exception):
    """No tables on disk fit the areas, and the build started apart did not finish while the scan waited."""


def walk_wait(deadline: float | None) -> float:
    """How long this scan may wait for a walk: WALK_WAIT, or less when the caller gave the scan a
    time (`deadline`) and LOOKUP_ROOM of it is all that is left after bringing the tables up to date."""
    if deadline is None:
        return WALK_WAIT
    return max(0.0, min(WALK_WAIT, deadline - time.time() - LOOKUP_ROOM))


def fits(summary: dict, areas: dict[str, list[Path]]) -> bool:
    """Whether the tables a summary describes were built for these areas, by this way of printing."""
    return bool(summary.get("checked") and summary["run"] == [RUN, LATIN_RUN]
                and set(summary["areas"]) == {n for n in areas if n not in UNSCANNED})


def build_apart(areas: dict[str, list[Path]], wait: float = WALK_WAIT) -> dict:
    """No tables on disk fit these areas (a fresh cache, or areas.txt changed): start the build as a
    process of its own (= the `--walk` walk_apart starts) and wait for tables that fit up to WALK_WAIT.
    Built here instead, a build of tens of thousands of documents outlasts the time a send gives its
    scan, is killed with it, and the next scan starts it over: no send is judged until something
    without a time limit builds the tables. Raises NotBuilt when they are not there by then."""
    say("walking the private documents (unchanged ones are reused)...")
    walk = None
    deadline = time.time() + wait
    while True:
        built = built_summary()
        if built is not None and fits(built, areas):
            say_built(built)
            return built
        if walk is None or walk.poll() is not None:
            # Whoever holds the lock may be building them; once nobody does, this scan starts it.
            with lock_file(wait=False) as free:
                pass
            if free and walk is not None:
                break       # the walk this scan started ended without tables that fit
            if free:
                walk = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--walk"],
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, start_new_session=True)
        if time.time() >= deadline:
            break
        time.sleep(BUILD_POLL)
    raise NotBuilt(f"the tables of the private documents are being built apart from this scan and were "
                   f"not ready in the {wait:.0f}s it could wait: nothing is judged until they are "
                   "(try again in a few minutes)")


def load(areas: dict[str, list[Path]], refresh: bool, deadline: float | None = None) -> dict[str, list[array]]:
    """Per area, the tables a sent line is looked up in: the full build and what changed since.
    `deadline` is when the caller gives up on the scan (none: it waits WALK_WAIT for a walk or a build
    that tables which cannot judge call for, and does not wait for a walk that is only due)."""
    summary = None
    # The table of public text first: an edited background.txt is read before the areas' tables
    # are held against it.
    public_now = public_id()
    if SUMMARY.is_file() and not refresh:
        summary = json.loads(SUMMARY.read_text())
        if not fits(summary, areas):
            # Nothing on disk fits these areas: nothing to judge with until they are built anew.
            summary = None
        elif summary.get("public", "") != public_now or summary.get("settings") != tables_mark(areas):
            # The areas' tables were merged against another table of public text, or under other
            # settings: what became public or was kept out since is still in them, and what is
            # public no longer is still missing. They are merged anew apart; the tables on disk
            # answer meanwhile.
            summary = walk_apart(summary, walk_wait(deadline))
        else:
            summary = catch_up(areas, summary)
            if summary is not None and (summary.get("walk_due") or time.time() - summary["built"] >= MAX_AGE):
                summary = walk_apart(summary, min(DUE_WALK_WAIT, walk_wait(deadline)),
                                     unwaited="a full walk is due" if not DUE_WALK_WAIT else
                                     "this scan has no time left to wait for a walk")
            elif summary is not None and summary.get("walk_soon"):
                # A large area's document was rewritten: its old prints go with a walk this scan
                # does not wait for.
                summary = walk_apart(summary, wait=0, unwaited="a document of a large area was rewritten")
    if summary is None and refresh:
        say("walking the private documents (unchanged ones are reused)...")
        summary = build(areas, full=True, wait=True)
        say_built(summary)
    elif summary is None:
        summary = build_apart(areas, walk_wait(deadline))
    return {name: [read_table(PRINTS / f"{name}.bin"), read_table(PRINTS / f"{name}.delta.bin")]
            for name in summary["areas"]}


# --- where the text is going --------------------------------------------------

def github_repo(url: str) -> str | None:
    """owner/repo (lower case) of a GitHub remote URL or slug; None for anything else."""
    url = url.strip()
    if not url or url.startswith(("/", ".", "~", "file:")):
        return None
    for shape in GITHUB_URL:
        m = shape.match(url)
        if m:
            return f"{m.group(1)}/{m.group(2)}".lower()
    return None


def remote_repos(folder: Path) -> set[str]:
    out = git_in(folder, "remote", "-v", text=True).stdout
    return {slug for line in out.splitlines() if len(line.split()) >= 2
            and (slug := github_repo(line.split()[1]))}


def authenticated_visibility(slug: str) -> str:
    """Ask as every account gh holds: a token in the environment (often scoped to a few
    repositories) first, then the accounts in gh's own store."""
    plain = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
    for env in (dict(os.environ), plain):
        try:
            r = subprocess.run(["gh", "api", f"repos/{slug}", "--jq", ".private"], capture_output=True,
                               text=True, timeout=15, env={**env, "GH_GUARD_SKIP": "1"})
        except (OSError, subprocess.TimeoutExpired):
            continue
        seen = {"true": "private", "false": "public"}.get(r.stdout.strip())
        if r.returncode == 0 and seen:
            return seen
    return "unknown"


def visibility(slug: str) -> str:
    """public / private / unknown. Asked without credentials first: only a public repository answers that."""
    path = CACHE / "visibility.json"
    try:
        known = json.loads(path.read_text())
    except (OSError, ValueError):
        known = {}
    hit = known.get(slug)
    if hit and time.time() - hit[1] < VISIBILITY_TTL:
        return hit[0]
    # Loaded here, not at the top: every hook call loads this module to read the areas, and the
    # network stack (urllib, http.client, ssl) was half of that call's time.
    import urllib.request
    request = urllib.request.Request(f"https://api.github.com/repos/{slug}",
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "guard"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            answer = "private" if json.load(response).get("private") else "public"
    except (OSError, ValueError):
        # 404 = private or not there at all; anything else = no answer. Only credentials can tell.
        answer = authenticated_visibility(slug)
    if answer != "unknown":
        known[slug] = [answer, time.time()]
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(known))
    return answer


def clones(areas: dict[str, list[Path]]) -> dict[str, list[str]]:
    """owner/repo -> the local clones under every area, rebuilt hourly."""
    path = CACHE / "clones.json"
    try:
        cached = json.loads(path.read_text())
        if time.time() - cached["built"] < CLONES_TTL:
            return cached["map"]
    except (OSError, ValueError, KeyError):
        pass
    found: dict[str, list[str]] = {}
    for root in {r for n, rs in areas.items() if n != NO_AREA for r in rs}:
        for folder, dirs, _ in os.walk(root):
            here = Path(folder)
            if (here / ".git").is_dir():
                for slug in remote_repos(here):
                    found.setdefault(slug, []).append(str(here))
            deep = len(here.parts) - len(root.parts) >= 5
            dirs[:] = [] if deep else [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"built": time.time(), "map": found}))
    return found


def outer(name: str, inner: str, areas: dict[str, list[Path]]) -> bool:
    """A root of `name` holds a root of `inner` (the company around one of its clients)."""
    return any(holds_below(r, i) for r in areas.get(name, []) for i in areas.get(inner, []))


def innermost(place: Path, areas: dict[str, list[Path]]) -> set[str]:
    """The areas holding a place (holding) whose root holding it is the deepest: a client inside
    the company is the client's. Only the roots that hold this place count, so two areas that each
    hold a root of the other elsewhere (mutually_around) still leave the place its owner."""
    held = holding(place, areas)
    depth = {n: max(len(r.parts) for r in areas[n] if line_holds(n, r, place)) for n in held}
    deepest = max(depth.values(), default=0)
    return {n for n, d in depth.items() if d == deepest}


def mutually_around(areas: dict[str, list[Path]]) -> list[tuple[str, str]]:
    """Pairs of areas that each hold a root of the other: neither lies around the other, so what
    is said of an area around another (its text checked in what goes to the inner one, a session
    in the inner one reaching it) does not hold for them."""
    names = sorted(n for n in areas if not n.startswith("_"))
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if outer(a, b, areas) and outer(b, a, areas)]


def holding(place: Path, areas: dict[str, list[Path]]) -> frozenset[str]:
    """Every area place is inside (a client inside the company is inside both), less those an
    `_outside` folder cuts it off from: an area whose root holds that folder."""
    cut = max((len(r.parts) for r in areas.get(NO_AREA, []) if line_holds(NO_AREA, r, place)), default=0)
    return frozenset(n for n, roots in areas.items() if n != NO_AREA
                     and any(len(r.parts) > cut and line_holds(n, r, place) for r in roots))


def repo_rules() -> list[tuple[str, str, bool]]:
    """(`<owner>/<name>` pattern, where it sits, whether a push that rewrites its history needs the
    operator's approval) of the `repo:` lines of destinations.txt: where a GitHub repository sits
    whatever its visibility and wherever it is cloned (`repo:my-account/* outside`: a personal account
    is outside every area even for a private repository, which its owner may publish tomorrow). A
    line send-scan.py refuses as written (an unknown third word, a `+<area>`) keeps the place it
    declares here, and an `order` anywhere after that place still holds a forced push: a push is
    not let through meanwhile."""
    path = guard_places.setting("destinations.txt")
    out = []
    for line in read_lines(path):
        words = line.split("#", 1)[0].split()
        if len(words) >= 2 and words[0].lower().startswith("repo:"):
            out.append((words[0][5:].lower(), words[1], ORDER in words[2:]))
    if area_folders():
        out += [(pattern[5:].lower(), target, ordered) for pattern, target, ordered, _ in kept_destinations(load_areas())
                if pattern.lower().startswith("repo:")]
    return out


def forced_push_needs_order(dest: str) -> bool:
    """Whether the first `repo:` line that fits the GitHub repository a push goes to is marked
    `order`: a push that rewrites its history waits for the operator's approval."""
    slug = github_repo(dest)
    rule = next(((target, ordered) for pattern, target, ordered in repo_rules()
                 if slug and fnmatch.fnmatchcase(slug, pattern)), None)
    return bool(rule and rule[1])


#: The areas a `repo:` line of destinations.txt names as the owner of the repository a push goes
#: to (see destination): their text is the place's own, as the innermost area's is.
OWNERS: set[str] = set()


def destination(slugs: set[str], sender: Path, areas: dict[str, list[Path]]) -> Path | None:
    """Where the destination lives; None = outside every area.

    A repository GitHub answers is public sits outside every area, whatever a line declares.
    A `repo:<pattern> <area>` line names the area a repository belongs to. A private one cloned
    inside that area sits where its clone is, and the declared area is its owner (OWNERS): a
    client's repository in the company's own GitHub organization takes the client's text and the
    company's. Otherwise the repository sits in the declared area."""
    if not slugs:
        say("destination could not be told -- checked against every area")
        return None
    declared = repo_rules()
    for slug in sorted(slugs):
        target = next((t for pattern, t, _ in declared if fnmatch.fnmatchcase(slug.lower(), pattern)), None)
        if target == "outside":
            say(f"destination {slug} is declared outside every area -- checked against every area")
            return None
        if target in areas and areas[target]:
            if shown := next((s for s in sorted(slugs) if visibility(s) == "public"), None):
                say(f"destination {shown} is public on GitHub -- checked against every area, whatever is declared")
                return None
            clone = cloned_place(slugs, sender, areas)
            if clone is not None and target in holding(clone, areas):
                OWNERS.add(target)
                return clone
            return areas[target][0]
    return cloned_place(slugs, sender, areas, say_why=True)


def cloned_place(slugs: set[str], sender: Path, areas: dict[str, list[Path]], say_why: bool = False) -> Path | None:
    """Where the clones of private repositories sit, when they all agree; None otherwise."""
    tell = say if say_why else (lambda _line: None)
    places: set[Path] = set()
    for slug in sorted(slugs):
        seen = visibility(slug)
        if seen != "private":
            tell(f"destination {slug} is {seen} on GitHub -- checked against every area")
            return None
        if slug in remote_repos(sender):
            places.add(sender)
            continue
        local = [Path(p) for p in clones(areas).get(slug, [])]
        if not local:
            tell(f"destination {slug} has no clone on this machine -- checked against every area")
            return None
        places.update(local)
    # Clones that sit in different areas may carry different things: only agreement decides.
    if len({holding(p, areas) for p in places}) != 1:
        tell(f"destination {', '.join(sorted(slugs))} has clones in different areas -- checked against every area")
        return None
    return sorted(places)[0]


def gh_destinations(argv: list[str], cwd: Path) -> set[str]:
    """owner/repo a gh call sends to, the way gh picks it; empty when it cannot be told."""
    named = None
    for i, arg in enumerate(argv):
        if arg in ("-R", "--repo") and i + 1 < len(argv):
            named = argv[i + 1]
        elif arg.startswith("--repo="):
            named = arg.split("=", 1)[1]
        elif arg.startswith("-R") and len(arg) > 2:
            named = arg[2:]
    named = named or os.environ.get("GH_REPO")
    if named:
        slug = github_repo(named)
        return {slug} if slug else set()
    words = [a for a in argv if not a.startswith("-")]
    if words[:1] == ["api"]:
        slugs = {f"{m.group(1)}/{m.group(2)}".lower() for a in argv if (m := GH_API_REPO.match(a))}
        return slugs
    if words[:1] == ["gist"] or words[:2] == ["repo", "create"]:
        return set()
    # Otherwise gh sends to the repository of the folder it runs in.
    return remote_repos(cwd)


# --- what is being sent -------------------------------------------------------

def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, errors="replace",
                          check=True).stdout


def written_from(group: str, sender: Path) -> Path:
    """The folder a scanned line is written from: that of its file for an added line
    (`<sha> <path>`, `staged <path>`), the sending repository for a commit message or a payload."""
    _, _, path = group.partition(" ")
    return (sender / path).parent if path and path != "message" else sender


HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def added_lines(diff: str) -> list[tuple[str, str, str]]:
    """(group, where, line) for every line a diff adds (`git diff --cached --no-prefix`, what a
    commit adds): the group is `staged <path>` of the file it is added to, where is `<path>:<n>`.
    A hunk is read for as many lines as its header counts, so an added line that opens with
    `++ ` is not taken for the next file's header."""
    out: list[tuple[str, str, str]] = []
    path, old, new, at = "", 0, 0, 0
    for row in diff.split("\n"):
        if old > 0 or new > 0:
            if row.startswith("+"):
                out.append((f"staged {path}", f"{path}:{at}", row[1:]))
                new, at = new - 1, at + 1
            elif row.startswith("-"):
                old -= 1
            elif not row.startswith("\\"):
                old, new, at = old - 1, new - 1, at + 1
            continue
        if row.startswith("+++ "):
            path = row[4:].strip('"')
        elif hunk := HUNK.match(row):
            old, at, new = int(hunk.group(1) or 1), int(hunk.group(2)), int(hunk.group(3) or 1)
    return out


def sending_repo() -> str:
    """Where the pushing repository lives: its work tree, or for a bare repository its git dir."""
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode == 0 and top.stdout.strip():
        return top.stdout.strip()
    return git("rev-parse", "--absolute-git-dir").strip()


def dest_known():
    """scanners/destinations/dest-known.py, the one place that decides what a push sends."""
    spec = importlib.util.spec_from_file_location("dest_known", Path(__file__).resolve().parents[1] / "destinations/dest-known.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def outgoing(span: str) -> tuple[list[tuple[str, str]], int]:
    """((where, line) for every added line and message line in a push range
    (`<from>..<to>`, or `<to> ^<from> [^<from>...]` when it has several bases), the count of lines left out
    because a remote of the destination's boundary already holds them), as dest-known.py says it is sent:
    of a rewrite, pre-push names in GUARD_DEST_KNOWN what the destination holds and in GUARD_DEST_KIN the
    commits a remote of its boundary holds under another hash."""
    folder = os.environ.get("GUARD_DEST_KNOWN")
    lines = []
    rows, skipped = dest_known().history(Path(folder) if folder else None, span.split())
    for sha, text, added, _ in rows:
        if text is not None:
            for line in (text + "\n").splitlines():
                lines.append((f"{sha[:7]} message", line))
        lines.extend((f"{sha[:7]} {path}", line) for path, line in added)
    return lines, skipped


def hit(line: str, tables: list[array], allowed: list[str] = (), public: array = array("Q"),
        relayed: array = array("Q")) -> tuple[str, str] | None:
    """("line", text) when a sent line is a whole line of an area's code or data, ("run", run) when
    it holds a run of the area's prose, else None.

    A run or a line whose print is among `relayed` (what the sessions of the area the line goes to passed
    on to other sessions, relayed_text.py) is that area's own words, whoever copied it into a document
    since: it is no hit.

    Phrases that are fine to send are taken out of the line first, so a run reaching one character
    past an allowed phrase is not a hit either. A whole line all of whose runs are public text (a
    license wrapped differently in each copy) is not the area's, nor is a line a published file holds
    as it is: a public file gives only whole lines of its code (public_prints), so a run of it that an
    area's prose also holds -- the tool's error message pasted into the area's notes -- is not cleared
    from the area's table, and the line moving to another file of the same tool would carry it."""
    # normalize() is idempotent, so the line is folded again only after a phrase came out of it.
    folded = False
    for phrase in allowed:
        if not folded:
            line, folded = normalize(line), True
        if phrase in line:
            line, folded = line.replace(phrase, " "), False
    if (whole := line_print(line)) is not None and present(public, whole):
        return None

    def is_public() -> bool:
        # A comment marker is how a file holds the text, not the text: `# THIS SOFTWARE IS ...`
        # is still the license.
        runs = [digest(w) for w in windows(COMMENT_MARKS.sub("", normalize(line)))]
        return bool(runs) and all(present(public, r) for r in runs)

    for kind in ("row", "line"):
        whole = line_print(line, kind)
        if (whole is not None and any(present(t, whole) for t in tables) and not present(relayed, whole)
                and not is_public()):
            return kind, normalize(line)
    run = next((w for w in windows(line) if len(CONTENT.findall(w)) >= RUN_CONTENT
                and any(present(t, digest(w)) for t in tables) and not present(relayed, digest(w))), None)
    return ("run", run) if run else None


def keep_blocks(results: list, lines_in_a_row: int) -> list:
    """Drop whole-line hits that are not part of `lines_in_a_row` consecutive hit lines of one
    file or message: a single common line (an import, an idiom) is written by the same people in
    every code base, while copied code arrives as a block."""
    if lines_in_a_row <= 1:
        return results
    kept = list(results)
    start = 0
    while start < len(results):
        end = start
        while (end + 1 < len(results) and results[end + 1][0] == results[start][0]
               and results[end + 1][3] and results[end + 1][3][0] == "line"
               and results[end][3] and results[end][3][0] == "line"):
            end += 1
        if results[start][3] and results[start][3][0] == "line" and end - start + 1 < lines_in_a_row:
            for i in range(start, end + 1):
                kept[i] = (*results[i][:3], None)
        start = end + 1
    return kept


def patterns(name: str, areas: dict[str, list[Path]] | None = None) -> list[re.Pattern]:
    """The identifier shapes of the area `name`: the machine's patterns/<name>.txt, then the ones
    the areas it lies within keep (a shape there that does not compile is skipped and named)."""
    compiled = []
    for line in read_lines(guard_places.setting("patterns") / f"{name}.txt"):
        try:
            compiled.append(re.compile(line, re.IGNORECASE))
        except re.error as error:
            say(f"patterns/{name}.txt: {line!r} does not compile ({error})")
            sys.exit(2)
    for path, line in kept_patterns(name, areas) if areas else []:
        try:
            compiled.append(re.compile(line, re.IGNORECASE))
        except re.error as error:
            skip(path, line, f"does not compile ({error})")
    return compiled


def main(argv: list[str] | None = None) -> int:
    started = time.time()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--range", dest="span")
    parser.add_argument("--text", type=Path)
    parser.add_argument("--diff", type=Path, help="a file holding `git diff --cached --no-prefix`: "
                        "the lines a commit adds, each read from the folder of its file")
    parser.add_argument("--settings", action="store_true",
                        help="name every line of the areas' own settings (areas/<area>/) that is not read, and why")
    parser.add_argument("--repo", type=Path, help="where the sending repository lives (default: here)")
    parser.add_argument("--dest", help="the remote URL (or owner/repo) the text is sent to")
    parser.add_argument("--gh-argv", type=Path, help="a file holding the NUL-separated arguments of a gh call")
    parser.add_argument("--dest-area", help=f"the area the text is sent into, or {OUTSIDE} "
                        "(a service a tool sends to, declared in destinations.txt); several areas "
                        "joined by commas are a session that has read in all: a place inside each when "
                        "they nest into one, and the text of each when they do not")
    parser.add_argument("--takes", help="areas within --dest-area whose text the place takes too, joined by "
                        "commas (the `+<area>` words of a destination line, send-scan.py)")
    parser.add_argument("--where", action="store_true", help=f"print where the destination lives, or {OUTSIDE}")
    parser.add_argument("--force-order", action="store_true",
                        help=f"print `{ORDER}` when a push that rewrites history to --dest needs the "
                             "operator's approval (its `repo:` line says so), and nothing otherwise")
    parser.add_argument("--checked", action="store_true",
                        help=f"print the areas a send to the destination is checked against, comma-joined "
                             f"(empty: none; {EXEMPT}: never scanned)")
    parser.add_argument("--commit", action="store_true",
                        help="the text is what a commit adds to the repository at --repo: it stays on this "
                        f"machine, so the areas a `{CARRIES}` line lets that repository hold are not checked")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--refresh-public", action="store_true")
    parser.add_argument("--walk", action="store_true", help="the full walk a scan found due (walk_apart)")
    parser.add_argument("--budget", type=float, help="the seconds the caller gives this whole scan before it "
                        "gives up on it (send-scan.py): a walk is waited for only in what is left of them")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args(argv)

    if args.refresh_public:
        # Started by a scan that found the table past its week or behind a published repository,
        # or by hand. Whoever holds the lock is already at it: this one leaves.
        cached, source = public_table(), guard_places.setting("background.txt")
        try:
            with lock_file(wait=False, name=PUBLIC_LOCK) as mine:
                if mine and source.is_file():
                    refresh_public(source, cached)
        finally:
            (PRINTS / "background.started").unlink(missing_ok=True)
        return 0
    if args.force_order:
        # Only the `repo:` lines are read, so a machine with no area still holds its forced pushes.
        if forced_push_needs_order(args.dest or ""):
            print(ORDER)
        return 0
    if args.walk:
        # Started by a scan that found a full walk due or no tables that fit (build_apart), or by
        # hand. Whoever holds the lock is already at it: this one leaves -- unless nothing is on
        # disk yet, when the holder may be a scan of before that builds in its own process.
        try:
            areas = load_areas()
        except ValueError:
            return 2
        with lock_file(wait=built_summary() is None) as mine:
            if mine and areas:
                summary = built_summary()
                _build_locked(areas, full=summary is None or not fits(summary, areas)
                              or summary.get("public", "") != public_id())
        return 0
    try:
        areas = load_areas()
        carries = load_carries(areas)
    except ValueError as error:
        say(f"REFUSED — {error} (fix {guard_places.setting('areas.txt')})")
        return 2
    if not areas:
        say(f"NOT CHECKED — no areas defined in {guard_places.setting('areas.txt')} on this machine")
        return 0
    if args.settings:
        skipped = skipped_settings()
        for note in skipped:
            print(f"not read: {note}")
        for a, b in mutually_around(areas):
            print(f"around each other: {a} and {b} each hold a root of the other, so neither is around "
                  f"the other; keep the inner folder in one of them (an ignore.txt line for the other)")
        say(f"{len(area_folders())} area(s) keep settings of their own; {len(skipped)} line(s) not read")
        return 0
    if args.refresh or args.status or args.summary:
        if args.refresh:
            background_prints(wait=True)
            load(areas, refresh=True)
        summary = json.loads(SUMMARY.read_text()) if SUMMARY.is_file() else None
        if summary:
            age = (time.time() - summary["built"]) / 3600
            built = f"fingerprints built {age:.1f}h ago (run {summary['run']}): "
            # Only --status names areas and files: every other mode prints into whatever runs it
            # -- doctor under an agent -- and a name says what the area holds.
            if args.status:
                say(built + ", ".join(f"{n} {a['documents']} documents / {a['fingerprints']} prints"
                                      for n, a in summary["areas"].items()))
            else:
                areas_built = summary["areas"].values()
                say(built + f"{sum(a['documents'] for a in areas_built)} documents / "
                    f"{sum(a['fingerprints'] for a in areas_built)} prints in {areas_count(summary['areas'])}")
            unreadable = summary.get("unreadable", [])
            if args.status:
                for entry in unreadable:
                    path = entry[0] if isinstance(entry, list) else entry
                    reason = unreadable_reason(entry)
                    say(f"could not read (not checked): {path}" + (f" ({reason})" if reason else ""))
            elif unreadable:
                say(unreadable_line(unreadable))
        else:
            say("fingerprints not built yet")
        return 0
    if not (args.span or args.text or args.diff or args.where or args.checked or args.force_order):
        parser.error("give --range, --text, --diff, --where, --checked, --force-order, --refresh, "
                     "--refresh-public, --status or --summary")

    sender = expand(str(args.repo or (sending_repo() if args.span else os.getcwd())))
    here: Path | None = sender
    also: list[Path] = []
    names: list[str] = []
    if args.gh_argv:
        gh_args = [a for a in args.gh_argv.read_bytes().decode("utf-8", "replace").split("\0")]
        here = destination(gh_destinations(gh_args[:-1] if gh_args[-1:] == [""] else gh_args, sender),
                           sender, areas)
    elif args.dest and (slug := github_repo(args.dest)):
        here = destination({slug}, sender, areas)
    elif args.dest and (place := push_place(args.dest)):
        try:
            area = remote_area(*place, load_remote_areas())
        except ValueError as error:
            say(f"REFUSED — {error}")
            return 2
        if area is not None:
            # A folder on another machine has no text here: the area stands in by its folder here.
            here = areas[area][0]
    elif args.dest_area:
        # A service has no folder: the area it sits in is declared, and stands in by its first
        # root. Several areas (`a,b`) are a session that has read in all.
        names = [n for n in args.dest_area.split(",") if n]
        if names == [OUTSIDE]:
            here = None
        elif names and all(n in areas and areas[n] for n in names):
            here, also = areas[names[0]][0], [areas[n][0] for n in names[1:]]
        else:
            missing = next((n for n in names if not (n in areas and areas[n])), args.dest_area)
            say(f"REFUSED — no area named {missing!r} (areas.txt)")
            return 2
    if args.where:
        print(here or OUTSIDE)
        return 0
    held = holding(here, areas) if here is not None else frozenset()
    for place in also:
        held |= holding(place, areas)
    if held == {EXEMPT}:
        if args.checked:
            print(EXEMPT)
        return 0
    # A place carries its own areas' text; an area holding one of them (the company around a
    # client) is still checked: what goes to a client does not take the company's own text.
    # Each place's innermost areas, less an area that lies around another at any of the places (the
    # company read beside its client): that area's text still does not go to the client.
    places = ([here] if here is not None else []) + also
    own = set().union(*(innermost(p, areas) for p in places))
    own -= {n for p in places for n in holding(p, areas) - innermost(p, areas)}
    own |= OWNERS & held
    if names and len(own) > 1:
        # Several areas that do not nest into one (two clients) are a session that has read inside
        # each: it can write inside none of them, so no client takes what it is told, and the text
        # of every area it has read (the company's too) is its own.
        own |= set(names)
    # Added after the above: what a destination also takes does not make the area around it
    # any less its own, as naming both in --dest-area would.
    taken = [n for n in (args.takes or "").split(",") if n]
    if missing := next((n for n in taken if n not in areas), None):
        say(f"REFUSED — no area named {missing!r} (areas.txt)")
        return 2
    own |= set(taken)
    checked = [n for n in areas if n not in UNSCANNED and n not in own]
    if args.checked:
        print(",".join(sorted(checked)))
        return 0
    # A commit stays on this machine. Where areas.txt lets a repository of this area hold other
    # areas' text, those are not checked -- while the repository has no remote to send it to.
    holds: list[str] = []
    could_hold: list[str] = []
    if args.commit:
        named = [n for n in checked if any(fnmatch.fnmatchcase(n, pattern) for o in own for pattern in carries.get(o, ()))]
        if named and has_remote(sender):
            could_hold = named
        elif named:
            holds, checked = named, [n for n in checked if n not in named]
    if not checked:
        if holds:
            say(f"not checked: this repository may hold the text of the {areas_count(holds)} it is outside of "
                f"({CARRIES} in {guard_places.setting('areas.txt')})")
        return 0

    # (group, where, line): a group is one file of one commit, or one payload -- a block of copied
    # code is consecutive lines of one group.
    by_kin = 0
    if args.text:
        lines = [(args.text.name, f"{args.text.name}:{n}", line) for n, line in enumerate(
            args.text.read_text(encoding="utf-8", errors="replace").splitlines(), start=1)]
    elif args.diff:
        lines = added_lines(args.diff.read_text(encoding="utf-8", errors="replace"))
        if not lines:
            return 0
    else:
        sent, by_kin = outgoing(args.span)
        lines = [(where, where, line) for where, line in sent]

    try:
        prints = load(areas, refresh=False, deadline=started + args.budget if args.budget else None)
    except NotBuilt as not_built:
        say(f"NOT JUDGED — {not_built}")
        return 2
    allowed = shared_places(areas) + [normalize(p) for p in read_lines(guard_places.setting("allow.txt"))]
    public = background_prints()
    own_roots = [root for n in own if n not in UNSCANNED for root in areas.get(n, [])]
    # The id of a conversation of this machine's Claude Code is the machine's own record, whoever the line goes to.
    own_ids = own_conversation_ids([line for _, _, line in lines], Path.home())
    # The words the sessions of the areas this goes to relayed are those areas' own, wherever a receiver copied them.
    relayed = relayed_text.load(n for n in own if n not in UNSCANNED)
    shaped = [without_own_conversation_ids(without_own_paths(line, written_from(group, sender), own_roots), own_ids)
              for group, _, line in lines]
    # A place of an `_exempt` folder or of a public clone that no area holds is nobody's text, whoever the
    # line goes to: its path is no copy of an area's documents. An identifier shape in it is still an
    # area's identifier.
    left_out = areas.get(EXEMPT, []) + public_roots(guard_places.setting("background.txt"))
    area_roots = [root for n, rs in areas.items() if n not in UNSCANNED for root in rs]
    compared = [without_own_conversation_ids(
                    without_own_paths(line, written_from(group, sender), own_roots, left_out, area_roots), own_ids)
                for group, _, line in lines]
    found = []
    for name in checked:
        shapes = patterns(name, areas)
        tables = [t for t in prints.get(name, []) if len(t)]
        fine = allowed + [normalize(p) for p in kept_allowed(name, areas)]
        results = []
        for (group, where, line), text, shape_text in zip(lines, compared, shaped):
            match = next((m.group(0) for p in shapes if (m := p.search(shape_text))), None)
            found_here = ("shape", match) if match else (hit(text, tables, fine, public, relayed) if tables else None)
            results.append((group, where, line, found_here))
        for _, where, line, what in keep_blocks(results, CODE_LINES):
            if what:
                label = "shape" if what[0] == "shape" else "text"
                found.append(f"{where}: {name} {label} {what[1]!r} in {normalize(line)[:80]!r}")
    if found:
        say(f"this carries text from a private area that {here or 'the destination'} is outside of:")
        for line in found:
            print(f"    {line}", file=sys.stderr)
        if could_hold:
            say(f"areas.txt lets a repository here hold the text of {', '.join(could_hold)}, but only one with no "
                "remote: this one has somewhere to send it")
        say(f"replace it with made-up text, or add a phrase that is fine to {guard_places.setting('allow.txt')}"
            f" (scanned in {time.time() - started:.1f}s)")
        return 1
    also_held = f"; it may hold the text of {areas_count(holds)} more" if holds else ""
    if by_kin:
        also_held += f"; {by_kin} lines a remote of the destination's boundary already holds"
    say(f"clean ({len(lines)} lines against {areas_count(checked)}{also_held}) in {time.time() - started:.1f}s")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:   # a scan that breaks has judged nothing: never read as a hit (= exit 1)
        where = error.__traceback__
        while where.tb_next:
            where = where.tb_next
        say(f"could not judge: {type(error).__name__} in {where.tb_frame.f_code.co_name}() at line "
            f"{where.tb_lineno}: {error}")
        sys.exit(2)
