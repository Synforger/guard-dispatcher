"""What an agent sends out through a tool: the Claude Code side of the send guard.

Called by `area-guard.py` before each tool call. This file only reads Claude Code's calls: it
finds the sends in them and what each carries, and hands each (destination, payload) to the
judgement in `scanners/destinations/send-scan.py`, which decides as for a push (see there for
`destinations.txt`).

- A tool that sends to a service (an MCP tool, the Artifact tools) is named by the tool; its
  payload is every string of the call and the contents of the local files it uploads (the text
  of an Office document or a PDF is taken out of it). A file whose text cannot be taken out
  (too large, or not text) is refused once the session has read inside an area or when the file
  sits inside one; otherwise it passes unscanned.
- RemoteTrigger, DesignSync, SendToProject and PushNotification are named by the tool; their
  payload is every string of the call. PushNotification goes to the operator's own devices and has
  no default line: it is judged once a line of destinations.txt names it. A DesignSync upload
  names its files by a `localPath` under the plan's `localDir`, which the upload does not repeat:
  the guard reads them from the folder the call is typed in, so a plan with another `localDir`, an
  upload whose file is not there and encoded contents are bodies it cannot know. The `paths` of a
  DesignSync call name remote files.
- WebFetch and WebSearch are named by the tool; their payload is the URL, the prompt and the query.
  A WebFetch whose host a `host:` line of destinations.txt names is named `host:<host>` instead, as
  a `curl` reading it is: a site sits where its line puts it.
- A browser tool (an MCP call naming a `tabId`) types into the page its tab shows, so it is named
  `browser:<host>` once this session has opened that tab at a page (an MCP call carrying both the
  `tabId` and an http(s) `url`, a navigate); until then it is named by the tool. The tab keeps the
  host it was opened at: a page reached later by a click inside it is not seen.
- A `curl` / `wget` with a body or an upload (`-d`, `--data*`, `--json`, `-F`, `-T`, `--post-*`,
  or `-X POST|PUT|PATCH`) is named `host:<host>`; its payload is the body and the files it sends.
  One without a body is a reading call whose payload is its URLs (a query string reaches the host).
- Code written into the command (`python -c`, `node -e`, a heredoc fed to an interpreter) is named
  `host:<host>` for each URL it names, and its payload is the code. Python code that can only
  compute and read or write this machine's files (code_writes.python.stays_here: every call one the
  reader knows) sends nothing, and a URL in it is text. A shell's `-c` string is read as a command
  line of its own. A file of code the command hands to a program (`python3 fix.py`, `bash run.sh`,
  `./run.sh`, `osascript x.applescript`; script_files) is read as that code written into the command.
- A script for `osascript` (its `-e` lines, standard input, or the text file it names) sends
  Apple events to each application it names, `app:<name>` in lower case (`tell application
  "Calendar"`, `Application("com.apple.iCal")`); its payload is the script.

Only a destination declared in destinations.txt (or outside by send-scan's defaults) is judged: an
undeclared one passes, with nothing scanned or refused (see send-scan.py).

A destination declared with `order` takes a send only on the operator's order (`order.py`, next to
this file): the call must be one the agent showed and the operator then ordered. A reading call
and a tool that drafts need none. A command (`curl` and the like) cannot be matched against what
was shown, so it never sends there. What a send there carries gets the word list and not the
private-document scan: the operator reads it before it reaches people (see send-scan.py).

A reading call (a tool whose name says it reads: the first verb among its words is get / list /
search / read / fetch / query / view / find / export / ..., not create / update / send / ...; or a
reading action of the Artifact tools, RemoteTrigger or DesignSync) still hands the service its own
strings -- a search term, a query, a URL -- so those are scanned, but the files it names are not
read, and a destination blocked for sending still takes reads. A local path in a call's arguments
(a file to upload, a folder to save into) is not what the service receives: the files' text is. A network command without a body
is not a send.

An argument whose name says id (`id`, `file_id`, `fileId`, `ids`) names an object the service
already holds -- the file to read, the page to write to. Its value, when it is one word of ASCII,
is that object's name and not text the call carries: an id a private document links to is long
enough to be a run of that document, and reading the file by it would be refused as a copy. It is
left out of the private-document scan and still read against the word list. The same id as a
search term, and the link it was taken from, are text like any other.

What stays on this machine is named apart: `local:<port><path>` for a call to the loopback host,
`tmux:<session>` for tmux typing into a pane. Neither leaves the machine, so both pass unless a
line of destinations.txt names the kind (see send-scan.py): the operator blocks the endpoints that
type into a terminal as the operator would, and those that serve what an agent must not read
without the guard (a list of every area's requests). A blocked `local:` name is closed to reads
too: a fetch, a client that only listens, a WebFetch of the address.

A file tool's write (Write, Edit, MultiEdit, NotebookEdit) into a file left for the operator to
hand to people is named `file:<path>` when a line names such files (`file:~/handout/*`); its
payload is the text written, and for an edit the file's text too. Other calls write there in ways
a command line does not tell (a program writes its own output), so the files they leave are
judged after the call (handed.py, next to this file).

An `rclone` command that takes files or a listing from a remote is a reading call to `rclone:<remote>`
(service_reads/rclone_reads.py): the id or the path it names is the argument a line of an area's
reads.txt can match (`id=@meetings`), as an MCP call's argument is. A copy toward a remote is a send.

A message to another agent session (`SendMessage`) is named `session:<receiver>` and judged by
where that session has read, not by a line of destinations.txt (`peers.py`, next to this file).
"""

from __future__ import annotations

import functools
import importlib.util
import os
import re
import shlex
import sys
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote_plus, urlsplit

# This file is loaded by path (area-guard.py, handed.py): the parts beside it are found from here.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apple_events  # noqa: E402
import code_writes  # noqa: E402
import curl_options  # noqa: E402
import destination_words  # noqa: E402
import local_names  # noqa: E402
import path_checks  # noqa: E402
import script_files  # noqa: E402
from command_folder import CommandFolder  # noqa: E402
from service_reads import rclone_reads  # noqa: E402
from path_forms import resolved  # noqa: E402
from shell_commands import NESTED, expands, globs, simple_commands  # noqa: E402
from shell_lines import with_line_breaks  # noqa: E402

# The words of a tool's own name (`mcp__server__slack_read_channel` -> slack, read, channel), however
# they are joined: `_`, `-` (`notion-get-users`) or case (`getUsers`). The first word that is a verb
# says what the call does: READING only reads, WRITING changes or sends. The words before it name
# the service (`slack`, `notion-calendar`), the words after it the object: `slack_update_list`
# writes a list, `notion-update-view` a view. A name with neither verb sends.
TOOL_WORD = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])")
READING = frozenset({"get", "list", "search", "read", "fetch", "query", "view", "find", "describe", "lookup",
                     "guide", "export", "download", "authenticate", "authentication", "open", "status",
                     "whoami", "help"})
WRITING = frozenset({"create", "update", "delete", "remove", "add", "send", "post", "put", "patch", "set",
                     "move", "duplicate", "copy", "restore", "upload", "share", "edit", "write", "insert",
                     "append", "archive", "unarchive", "spawn", "stop", "start", "invite", "reply", "react",
                     "schedule", "draft", "publish", "rename", "modify", "replace", "mark", "assign",
                     "resolve", "submit", "trigger", "run", "execute", "cancel", "close", "merge", "enable",
                     "disable", "apply", "import", "save", "label", "unlabel", "star", "unstar", "trash",
                     "untrash", "respond", "forward", "accept", "decline", "sync", "push", "commit", "pin",
                     "unpin", "subscribe", "unsubscribe", "transfer", "approve", "reject", "comment"})
# Verbs that read only when every word after them in the name is one of their objects that reads:
# `suggest_time` returns free slots, while `suggest_edits`, `suggest_insertion` or `suggest_fix`
# put a suggestion into what the service holds. A word not listed, or no word, is a send.
READS_WITH = {"suggest": frozenset({"time", "times", "slot", "slots", "availability"})}
# Tools of the host (not MCP) that send to a service. WebFetch and WebSearch fetch, but the URL,
# the prompt and the query they carry reach the search or fetch service, so they are sends.
HOST_SENDERS = {"Artifact", "ArtifactData", "ArtifactComments", "WebFetch", "WebSearch", "RemoteTrigger",
                "DesignSync", "SendToProject", "PushNotification"}
# The file tools that write, and the input keys holding the text they write (MultiEdit's is a list).
FILE_WRITES = {"Write": ("content",), "Edit": ("new_string",), "MultiEdit": (), "NotebookEdit": ("new_source",)}
ARTIFACT_READING = {"read", "list", "open", "quickstart"}
# A tool of the host whose call says what it does in one argument: (that argument, its values that
# only read). A call without one of them sends.
READING_VALUES = {
    "ArtifactData": ("action", frozenset({"get", "list", "query"})),
    "ArtifactComments": ("action", frozenset({"read", "list", "watch", "unwatch"})),
    "RemoteTrigger": ("action", frozenset({"list", "get", "list_runs", "get_run_log"})),
    "DesignSync": ("method", frozenset({"list_projects", "get_project", "list_files", "get_file"})),
}
# Why a DesignSync call's files cannot be known, and what to do about it.
UPLOAD_ELSEWHERE = "an upload's localPath is not a file under the folder the call is typed in, so the plan's " \
                   "localDir is not known"
PLAN_ELSEWHERE = "the plan's localDir is not the folder the call is typed in, and its uploads do not repeat it"
UPLOAD_ENCODED = "a file's contents are given encoded"
UPLOAD_REMEDY = "Run from the folder that holds the files, leave localDir out, and name each file by localPath"
# The name of an argument whose value names an object the service holds: its last word is `id`
# or `ids` (`id`, `file_id`, `file-ID`, `fileId`, `documentIDs`). A name that only ends in those
# letters (`valid`, `android`) is not one.
ID_KEY = re.compile(r"(?:^|[_-])(?i:ids?)$|[a-z0-9]I[Dd]s?$")
# What such a name looks like: one word of printable ASCII. A sentence holds a space, or Japanese.
HANDLE = re.compile(r"[!-~]+")
# Keys of a tool's input that name local files whose contents are uploaded.
FILE_KEYS = {"file_path", "file_paths", "files", "path", "paths", "attachment", "attachments"}
MAX_FILE = 8 * 1024 * 1024
# git's own test of a binary: a NUL in this many bytes at the head of the file.
TEXT_PROBE = 8192
LOOPBACK = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
CURL_BODY = {"-d", "--data", "--data-ascii", "--data-binary", "--data-raw", "--data-urlencode",
             "-F", "--form", "--form-string", "--json", "-T", "--upload-file", "--url-query"}
CURL_TAKES_VALUE = CURL_BODY | {"-X", "--request", "-H", "--header", "-o", "--output", "-u", "--user",
                                "-A", "--user-agent", "-e", "--referer", "-b", "--cookie", "-c", "--cookie-jar",
                                "--url", "-x", "--proxy", "-m", "--max-time", "-w", "--write-out",
                                "-K", "--config"} | curl_options.VALUED
# curl options whose value reaches the destination besides the body: a header, the user, the agent,
# the referer, a cookie, the URL. A substitution or a variable there sends what is only known when
# the command runs, except in a credential (`-u`, an `Authorization:` header), which the service
# takes and keeps nowhere.
CURL_SENT = {"-H", "--header", "-u", "--user", "-A", "--user-agent", "-e", "--referer", "-b", "--cookie", "--url"}
CURL_CREDENTIALS = {"-u", "--user"}
CREDENTIAL_HEADER = "authorization:"
# curl options that read more options (a body, headers, the URL) from a file.
CURL_CONFIG = {"-K", "--config"}
CURL_PATTERNS_OFF = {"-g", "--globoff"}
WGET_BODY = {"--post-data", "--post-file", "--body-data", "--body-file"}
SENDING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# Words of a shell command that end one command and start the next.
SHELL_BREAK = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")"}


# The destination of an address that cannot be listed or read: judged like a send whose destination
# the command only names as it runs, which it takes no body to.
UNREAD = "host:?"
UNREAD_WHY = "an address with more hosts than can be listed, or with a host that cannot be read"
RUNTIME_WORD = "a substitution or a variable"
# What stands for the host of a browser call's address that cannot be read. Where such a call
# sends cannot be told, so it is refused whatever the destinations declare.
UNREAD_HOST = "?"
UNREAD_PAGE = f"browser:{UNREAD_HOST}"
MACHINE_UNKNOWN = "the machine it names is only known when the command runs"


def place_of(url: str, send_scan: Path) -> str:
    """The first of `places_of` the address names, or "" when it names none or cannot be read."""
    return next((name for name in places_of(url, send_scan) if name != UNREAD), "")


def places_of(word: str, send_scan: Path, *, globbing: bool = False) -> list[str]:
    """The destination names an address stands for: `host:<host>`, or `local:<port><path>` when it
    names this machine. A service on this machine is not a send out of it, so no line of
    destinations.txt reaches a `local:` name unless it names one (see send-scan.py): the operator
    declares the local endpoints an agent must not reach, such as one that types into a terminal as
    the operator would. Those it blocks are blocked by every name the endpoint answers to
    (local_names); an address no line blocks keeps the name it is written with.

    With `globbing` the patterns curl expands stand for every address they expand to. UNREAD stands
    for an address that cannot be read; so does one on this machine whose path cannot be listed."""
    expansion = destination_words.expand(word) if globbing else destination_words.Expansion([word], True)
    if expansion is None:
        return [UNREAD]
    names = []
    for url in expansion.urls:
        for name in names_of(url, send_scan):
            names.append(UNREAD if name.startswith("local:") and not expansion.exact else name)
    return list(dict.fromkeys(names))


def names_of(url: str, send_scan: Path) -> list[str]:
    """The destination names of one address, one for each way its host reads."""
    if name := blocked_here(url, send_scan):
        return [name]
    if (readings := destination_words.read(url)) is None:
        return [UNREAD]
    return [f"host:{reading.host}" if reading.host not in LOOPBACK else
            f"local:{reading.port or (443 if reading.scheme in ('https', 'wss') else 80)}{reading.path or '/'}"
            for reading in readings]


@functools.cache
def blocked_here(url: str, send_scan: Path) -> str | None:
    """The name a line blocks, of those the address answers to on this machine, else None. Each address,
    and the destination lines, are read once a call of the hook."""
    readings = destination_words.read(url) or []
    if not (candidates := tuple(dict.fromkeys(
            [*local_names.names(url), *(name for reading in readings for name in local_names.names(reading.plain))]))):
        return None
    judged = destinations_read_once(send_scan)
    try:
        return next((name for name in candidates if judged.where(name) == judged.BLOCK), None)
    except judged.Broken:
        return candidates[0]        # the check then refuses it for the file that cannot be read


@functools.cache
def destinations_read_once(send_scan: Path):
    """send_scan_module's module, shared with the check, made to read the destination lines once: the
    hook is one process a call, and the lines do not change within it."""
    judged = send_scan_module(send_scan)
    judged.rules = functools.cache(judged.rules)
    return judged


def reads_by_path(url: str) -> bool:
    """Whether a POST to `url` only reads, as its path says: a word of the path is a verb that
    reads and none is a verb that writes, the words split as a tool's name is (`/v1/search`,
    `/v1/databases/<id>/query`, `search.messages`). An API that searches or queries with a body
    takes it by POST, so the method alone cannot tell. A path with no such verb sends
    (`/v1/pages`, `/graphql`), and so does one with a verb of both kinds."""
    words = [word.lower() for word in TOOL_WORD.findall(destination_words.path_of(url))]
    return any(word in READING for word in words) and not any(word in WRITING for word in words)


def shell_words(command: str) -> list[str]:
    """The words of a shell command, with each control operator (SHELL_BREAK) a word of its own
    and each redirection (`> f`, `2>&1`, `< f`) left out. `shlex.split` keeps `a;` as one word, so
    a break glued to a word was read as an argument of the command before it. Raises ValueError
    on an unclosed quote, as `shlex.split` does. A line break that ends a command is a `;`."""
    lexer = shlex.shlex(with_line_breaks(command), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""      # with_line_breaks left the comments out: a `#` inside a word (`$#`) is no comment
    words: list[str] = []
    target = False
    for word in lexer:
        if target:
            target = False
            continue
        if word and set(word) <= set("<>&") and set(word) & set("<>"):
            if words and words[-1].isdigit():   # the fd of `2>`: split off by the lexer
                words.pop()
            target = True
            continue
        words.append(word)
    return words


def reads_only(tool: str, args: dict) -> bool:
    if tool == "Artifact":
        return (args.get("action") or "publish") in ARTIFACT_READING or args.get("action") in {"delete", "pin", "unpin"}
    if tool in READING_VALUES:
        argument, reading = READING_VALUES[tool]
        value = args.get(argument)
        return isinstance(value, str) and value in reading
    words = [word.lower() for word in TOOL_WORD.findall(tool.rsplit("__", 1)[-1])]
    for at, word in enumerate(words):
        if word in READING:
            return True
        if word in READS_WITH:
            objects = words[at + 1:]
            return bool(objects) and all(w in READS_WITH[word] for w in objects)
        if word in WRITING:
            return False
    return False


def strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def is_local_path(text: str) -> bool:
    """An absolute or ~ path on this machine (its folder exists): a name for a local file, not text sent."""
    if not text.startswith(("/", "~")) or "\n" in text:
        return False
    return path_checks.is_dir(Path(os.path.expanduser(text)).parent, untold=False)


def carried(args: dict) -> tuple[list[str], list[str]]:
    """(texts, handles) of a call's arguments: the strings the service receives as text, and the
    ones that name an object it holds (one word of ASCII under an argument whose name says id; a
    list under such a name holds several). A local path is neither."""
    texts: list[str] = []
    handles: list[str] = []

    def walk(value, key: str = "") -> None:
        if isinstance(value, str):
            if not is_local_path(value):
                (handles if ID_KEY.search(key) and HANDLE.fullmatch(value) else texts).append(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(v, k if isinstance(k, str) else "")
        elif isinstance(value, list):
            for v in value:
                walk(v, key)

    walk(args)
    return texts, handles


def local_files(args: dict, cwd: str) -> list[Path]:
    """Existing local files the call names under a file key (the Artifact `files` map included)."""
    found = []
    for key, value in args.items():
        if key not in FILE_KEYS:
            continue
        candidates = strings(value)
        if isinstance(value, dict):
            candidates += [k for k in value if isinstance(k, str)]
        for c in candidates:
            p = Path(os.path.expanduser(c))
            p = p if p.is_absolute() else Path(cwd) / p
            if path_checks.is_file(p, untold=True):      # one that cannot be read goes unscanned
                found.append(p)
    return found


def design_uploads(args: dict, cwd: str) -> tuple[list[Path], str | None]:
    """(the local files a DesignSync call uploads, why they cannot all be known). Only `finalize_plan`
    names the folder uploads are read from (`localDir`); each `localPath` of a later upload is read
    from the folder the call is typed in, so a plan may read from that folder alone."""
    here = resolved(Path(cwd))
    folder = args.get("localDir")
    if isinstance(folder, str) and resolved(here / os.path.expanduser(folder)) != here:
        return [], PLAN_ELSEWHERE
    found: list[Path] = []
    entries = args.get("files")
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        if entry.get("encoding"):
            return found, UPLOAD_ENCODED
        if isinstance(local := entry.get("localPath"), str):
            if not path_checks.is_file(path := here / os.path.expanduser(local), untold=False):
                return found, UPLOAD_ELSEWHERE
            found.append(path)
    return found, None


class Send(NamedTuple):
    dest: str                            # the destination's name (a tool name, or host:<name>)
    payload: str                         # every text the send carries, files' text included
    unreadable: list[tuple[Path, str]]   # files it uploads whose text cannot be taken out, and why
    unknown: str | None = None          # why the body is only known when the command runs, if it is
    reading: bool = False                # a reading call: only its own strings reach the service
    handles: str = ""                    # the ids it names objects of the service by: not text it carries
    arguments: dict = {}                 # a reading call's arguments by name, matched by reads.txt (read only)
    because: str = ""                    # why the guard counts it as a send, when the call does not say it
    remedy: str = ""                     # what to do about an `unknown` body, when a command's advice is not it
    moved_by: str = ""                   # what keeps a send to a machine from landing where it is written to, if anything


@functools.lru_cache(maxsize=None)
def corpus_module(send_scan: Path):
    """The private-document scan as a module: Office and PDF text is taken out in that one place."""
    spec = importlib.util.spec_from_file_location("corpus_scan", send_scan.parents[1] / "corpus/corpus-scan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.lru_cache(maxsize=None)
def order_module():
    """order.py as a module: whether the operator ordered a call is decided there, in one place."""
    spec = importlib.util.spec_from_file_location("order", Path(__file__).with_name("order.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.lru_cache(maxsize=None)
def send_scan_module(send_scan: Path):
    """send-scan.py as a module: where a destination sits is decided there, in one place."""
    spec = importlib.util.spec_from_file_location("send_scan", send_scan)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def file_text(path: Path, send_scan: Path) -> tuple[str | None, str]:
    """(text, why) for a file a call uploads. The text of an Office document or a PDF is taken out
    of it. text is None when the file cannot be read as text, and why then says why."""
    suffix = path.suffix.lower()
    try:
        corpus = corpus_module(send_scan)
        if suffix in corpus.OFFICE:
            return "\n".join(corpus.office_units(path)), ""
        if suffix == ".pdf":
            return "\n".join(corpus.pdf_units(path)), ""
        if path.stat().st_size > MAX_FILE:
            with path.open("rb") as fh:
                binary = b"\0" in fh.read(TEXT_PROBE)
            return None, "not a text file" if binary else f"larger than {MAX_FILE // (1024 * 1024)} MB"
        data = path.read_bytes()
    except Exception:  # noqa: BLE001 — whatever stops the reading, the file counts as unscanned
        return None, "its text could not be taken out"
    if b"\0" in data[:TEXT_PROBE]:
        return None, "not a text file"
    return data.decode("utf-8", "replace"), ""


def tab_ids(value) -> set[str]:
    """Every `tabId` a tool's input names, at any depth (a batch of browser actions names several)."""
    if isinstance(value, dict):
        found = {str(v) for k, v in value.items() if k == "tabId" and isinstance(v, (int, str))}
        return found.union(*(tab_ids(v) for k, v in value.items() if k != "tabId"))
    if isinstance(value, list):
        return set().union(*(tab_ids(v) for v in value))
    return set()


def opened_host(tool: str, args: dict) -> str | None:
    """The host a browser call opens its tab at (an MCP call with a `tabId` and an http(s) `url`);
    UNREAD_HOST when the address cannot be read."""
    url = args.get("url")
    if not tool.startswith("mcp__") or not isinstance(url, str) or not tab_ids(args):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return UNREAD_HOST
    return parts.hostname if parts.scheme in ("http", "https") else None


def destination_of(tool: str, args: dict, tabs: dict | None) -> str:
    """A tool's destination name: `browser:<host>` for a browser call whose tabs this session has
    opened at one host (or that opens its tab now), else the tool's own name."""
    if not tool.startswith("mcp__") or not (ids := tab_ids(args)):
        return tool
    if host := opened_host(tool, args):
        return f"browser:{host}"
    hosts = {(tabs or {}).get(i) for i in ids}
    return f"browser:{hosts.pop()}" if len(hosts) == 1 and None not in hosts else tool


def fetched_host(args: dict, send_scan: Path) -> str | None:
    """`host:<host>` of a WebFetch's URL when a `host:` line names that host, `local:<port><path>`
    when its URL is on this machine and a `local:` line names it, else None. A destinations.txt
    that cannot be read leaves the tool's name, which then stops the call."""
    url = args.get("url")
    name = place_of(url, send_scan) if isinstance(url, str) else ""
    if not name.startswith(("host:", "local:")):
        return None
    judged = send_scan_module(send_scan)
    try:
        if name.startswith("local:"):
            return name if judged.where(name) != judged.UNDECLARED else None
        return name if judged.host_named(name) else None
    except judged.Broken:
        return None


def tool_send(tool: str, args: dict, cwd: str, send_scan: Path, tabs: dict | None = None) -> Send | None:
    """The send of a tool call that sends, else None."""
    if not (tool.startswith("mcp__") or tool in HOST_SENDERS):
        return None
    name = fetched_host(args, send_scan) if tool == "WebFetch" else None
    name = name or destination_of(tool, args, tabs)
    texts, handles = carried(args)
    named = "\n".join(handles)
    if reads_only(tool, args):
        # A search term, a query or a URL still reaches the service; the files named are not uploaded.
        return Send(name, "\n".join(texts), [], reading=True, handles=named)
    files, unknown = design_uploads(args, cwd) if tool == "DesignSync" else (local_files(args, cwd), None)
    unreadable = []
    for p in files:
        text, why = file_text(p, send_scan)
        if text is None:
            unreadable.append((p, why))
        else:
            texts.append(text)
    return Send(name, "\n".join(texts), unreadable, unknown, handles=named,
                remedy=UPLOAD_REMEDY if unknown else "")


def body_text(tool: str, flag: str, value: str, folder: CommandFolder,
              send_scan: Path) -> tuple[str, list[tuple[Path, str]], str | None]:
    """(text, unreadable, unknown) of what one body option sends: its text, or the contents of the
    file it points at, read from each folder the command may stand in that holds it (with the file
    itself when its text cannot be taken out; a relative name when the folders are not all known is
    unknown)."""
    def contents(ref: str) -> tuple[str, list[tuple[Path, str]], str | None]:
        if (paths := folder.paths_of(ref)) is None:
            return "", [], FOLDER_UNKNOWN
        texts, unreadable = [], []
        for path in [path for path in paths if path_checks.exists(path, untold=True)] or paths:
            text, why = file_text(path, send_scan)
            if text is not None:
                texts.append(text)
            else:
                unreadable.append((path, why))
        return "\n".join(texts), unreadable, None
    if (tool, flag) in {("curl", "-T"), ("curl", "--upload-file"), ("wget", "--post-file"), ("wget", "--body-file")}:
        return contents(value)
    if flag == "--data-raw" or tool == "wget":
        return value, [], None
    # -d @file, --json @file, --data-urlencode [name]@file, -F name=@file / name=<file
    ref = value.split("=", 1)[1] if flag in ("-F", "--form") and "=" in value else value
    if flag == "--data-urlencode" and "@" in value and "=" not in value.split("@", 1)[0]:
        ref = "@" + value.split("@", 1)[1]
    if ref[:1] in ("@", "<") and ref[1:] != "-":
        return contents(form_file(ref[1:]) if flag in ("-F", "--form") else ref[1:])
    return value, [], None


def form_file(ref: str) -> str:
    """The file name of a form part, as curl reads it: up to the first `;` that starts the part's
    attributes (`body.txt;type=text/plain`), or the text in double quotes when it opens with one."""
    if ref.startswith('"'):
        end = ref.find('"', 1)
        return ref[1:end] if end > 0 else ref[1:]
    return ref.split(";", 1)[0]


# Body values that send the command's standard input.
STDIN_REFS = {"@-", "-", "<-"}
# Options whose value is a file the command sends, and why a file named by a pattern is not known.
FILE_BODY = {"-T", "--upload-file", "--post-file", "--body-file"}
EXPANDED_NAME = "a file name the shell expands"
# Why a relative file name cannot be read: the folder a `cd` moved to is only known as the command
# runs, or the file is not there until the command line makes it.
FOLDER_UNKNOWN = "a file named from a folder only known when the command runs"
FILE_ABSENT = "a file that is not there before the command runs"
FOLDER_REMEDY = "Write the folder out in the command (`cd /path/to/folder`), or run the file by its absolute path"
# A folder nothing is in: a file the words run is relative when it is looked for there.
NOWHERE = "/nonexistent-guard-folder"
# What the shell fills in: a name holding it is not known until the command runs.
EXPANDED = re.compile(r"[$`]")
# A program named by a path from the folder: plain names joined by slashes (a word with a space, a colon or a
# star in it is text the reader took for a command, not a file to run).
RELATIVE_PROGRAM = re.compile(r"[\w.+@-]+(?:/[\w.+@-]+)+")
# The endings of a program's name that make it a file of code the reader would read when it is there; a
# program with none (a build's output, a `.venv/bin/python`) may be machine code, which is never read.
SCRIPT_SUFFIXES = frozenset({".sh", ".bash", ".zsh", ".command", ".py", ".rb", ".pl", ".php", ".js", ".cjs",
                             ".mjs", ".ts", ".applescript", ".scpt"})
# Bash's own sockets: a redirection to /dev/tcp/<host>/<port> (or udp) writes to that host.
DEV_SOCKET = re.compile(r"""[<>]&?\s*["']?/dev/(?:tcp|udp)/([^/\s"']+)/\d+""")


def curl_sends(command: str, cwd: str | CommandFolder, send_scan: Path) -> list[Send]:
    """The send of each curl / wget in the command that sends a body or a file.

    A body known only when the command runs (a substitution or a variable, or standard input
    from a pipe or a heredoc) cannot be scanned; its send carries `unknown`, and when the shell
    split the substitution off and took the URL with it, the destination is `host:?`."""
    try:
        commands = simple_commands(command)
    except ValueError:
        return []
    out = []
    for (words, stdin), folder in zip(commands, CommandFolder.along(commands, cwd)):
        tool = os.path.basename(words[0])
        if tool not in ("curl", "wget"):
            continue
        body_flags = CURL_BODY if tool == "curl" else WGET_BODY
        takes_value = CURL_TAKES_VALUE if tool == "curl" else WGET_BODY
        j, body, unreadable, urls, method, unknown = 1, [], [], [], None, None
        patterns_off = next_transfer = False
        if tool == "curl":
            config = curl_options.default_config(words)
            words, unknown = curl_options.curl_words(words)
            if config is not None:
                unknown = f"options curl reads from {config}"
        while j < len(words):
            w = words[j]
            flag, eq, inline = w.partition("=") if w.startswith("--") else (w, "", "")
            takes = flag in takes_value and not eq
            value = inline if eq else (words[j + 1] if takes and j + 1 < len(words) else None)
            if flag in body_flags and value is not None:
                ref = value.split("=", 1)[1] if flag in ("-F", "--form") and "=" in value else value
                if expands(value):
                    unknown = "a substitution or a variable"
                elif globs(value) and (flag in FILE_BODY or ref[:1] in ("@", "<")):
                    unknown = EXPANDED_NAME
                elif ref in STDIN_REFS or (tool == "wget" and value == "-"):
                    kind, source = stdin or ("text", "")
                    if kind == "unknown":
                        unknown = source
                    elif kind == "text":
                        body.append(source)
                    else:
                        text, files, why = body_text(tool, "-T" if tool == "curl" else "--post-file", source,
                                                     folder, send_scan)
                        body.append(text)
                        unreadable += files
                        unknown = unknown or why
                else:
                    text, files, why = body_text(tool, flag, value, folder, send_scan)
                    body.append(text)
                    unreadable += files
                    unknown = unknown or why
            elif flag in ("-X", "--request") and value:
                method = value.upper()
            elif tool == "curl" and flag in CURL_CONFIG and value is not None:
                # A config holds options as a command line does, and may name more files to send.
                unknown = "options read from a config file"
            elif tool == "curl" and flag in CURL_SENT and value is not None:
                if flag == "--url":
                    urls.append(value)
                from_file = (flag in ("-H", "--header") and value.startswith("@")) or \
                    (flag in ("-b", "--cookie") and "=" not in value)
                if from_file and globs(value):
                    unknown = EXPANDED_NAME
                elif from_file and value.lstrip("@") not in STDIN_REFS:
                    text, files, why = body_text(tool, "-d", "@" + value.lstrip("@"), folder, send_scan)
                    body.append(text)
                    unreadable += files
                    unknown = unknown or why
                elif from_file:
                    unknown = "headers read from the standard input"
                elif expands(value) and flag not in CURL_CREDENTIALS and \
                        not value.strip().lower().startswith(CREDENTIAL_HEADER):
                    unknown = "a substitution or a variable"
            elif tool == "curl" and w in CURL_PATTERNS_OFF:
                patterns_off = True
            elif tool == "curl" and w == "--next":
                next_transfer = True
            elif not w.startswith("-"):
                urls.append(w)
                if expands(w):
                    unknown = "a substitution or a variable"
            j += 2 if takes else 1
        # curl expands the patterns of an address unless told not to (and a later transfer of the
        # same command line may not be told): wget does not.
        readings = (False,) if tool != "curl" or (patterns_off and not next_transfer) else \
            (True,) if not patterns_off else (True, False)
        places = list(dict.fromkeys(name for u in urls for globbing in readings
                                    for name in places_of(u, send_scan, globbing=globbing)))
        # A POST whose path reads (a search, a query) to a service out of this machine: its body
        # and its URL still reach the service and are scanned, but it changes nothing there. An
        # endpoint of this machine is an action here whatever its path says.
        reads = (method in (None, "POST") and bool(places) and UNREAD not in places
                 and all(p.startswith("host:") for p in places) and all(reads_by_path(u) for u in urls))
        if not (body or unknown or method in SENDING_METHODS):
            # A fetch: its URL -- the path and the query -- still reaches the host.
            # Decoded as well: `+` and `%20` hide the words a query carries.
            text = "\n".join(urls + [unquote_plus(u) for u in urls])
            out += [Send(p, text, [], UNREAD_WHY if p == UNREAD else None, reading=True) for p in places]
            continue
        if unknown and not places:
            out.append(Send("host:?", "", unreadable, unknown))
        for place in places:
            carried = body + (urls + [unquote_plus(u) for u in urls] if reads else [])
            out.append(Send(place, "\n".join(carried), unreadable,
                            UNREAD_WHY if place == UNREAD and not unknown else unknown, reading=reads))
    return out


# --- network commands other than curl / wget --------------------------------------------------
# Each reader takes one simple command and returns its sends. What it sends is scanned like a
# curl body: the text it carries, the files it uploads (a folder counts as a file that cannot be
# scanned), and its standard input.

# Options that take a value, per command (the value is not a path or a destination).
VALUED = {
    "scp": set("cFiJloPS"),
    "ssh": set("bcDEeFIiJLlmOopQRSWw"),
    "rsync": {"e", "f", "B", "M", "T"},
    "nc": set("epsiwxXqTOIVc"),
    "mail": {"s", "c", "b", "r", "a"},
    "http": {"a", "o"},
    "osascript": {"e", "l", "s"},
}
RSYNC_VALUED = {"--rsh", "--exclude", "--include", "--filter", "--exclude-from", "--include-from",
                "--files-from", "--password-file", "--port", "--log-file", "--temp-dir", "--chmod",
                "--chown", "--rsync-path", "--timeout", "--bwlimit"}
HTTP_VALUED = {"--auth", "--session", "--session-read-only", "--output", "--verify", "--cert",
               "--cert-key", "--auth-type", "--proxy", "--timeout", "--print", "--style", "--format-options"}
SOCKET_ADDRESS = re.compile(r"(?i)^(tcp|tcp4|tcp6|udp|udp4|udp6|ssl|openssl|sctp)[\w-]*:([^:,]+)")


def split_options(words: list[str], short_valued: set[str], long_valued: set[str] = frozenset()):
    """(options, positionals) of a command's arguments; an option's value is kept with it."""
    options, positional, j = [], [], 0
    while j < len(words):
        w = words[j]
        if w == "--":
            positional += words[j + 1:]
            break
        if w.startswith("--"):
            takes = w in long_valued
            options.append((w, words[j + 1] if takes and j + 1 < len(words) else None))
            j += 2 if takes else 1
        elif w.startswith("-") and len(w) > 1:
            last = w[-1]
            takes = last in short_valued and len(w) == 2
            value = words[j + 1] if takes and j + 1 < len(words) else (w[2:] if w[1] in short_valued and len(w) > 2 else None)
            options.append((w[:2], value))
            j += 2 if takes else 1
        else:
            positional.append(w)
            j += 1
    return options, positional


def machine_unknown(arg: str) -> bool:
    """Whether the machine a remote argument names is only known when the command runs: it is written
    as a remote path (a `:` before the first `/`, as scp and rsync read one), and a variable or a
    substitution stands before that `:`. An argument with no such `:` (`"$d/"`, `"$DEST"`) is read
    as a path on this machine."""
    if not expands(arg):
        return False
    head, colon, _ = destination_words.without_expansions(arg).partition(":")
    return bool(colon) and "/" not in head and expands(head)


# A remote path whose host is written in brackets (`[host]:path`, `user@[host]:path`), as scp and rsync
# read one, so that an address with colons of its own can stand before the path's `:`.
BRACKETED_HOST = re.compile(r"^(?:[^@/\[\]]+@)?\[([^\[\]]+)\]:(.*)$", re.S)


def remote_host(arg: str) -> str | None:
    """The host of a remote path (`user@host:path`, `user@[host]:path`, `host::module`, `scp://`/`rsync://`
    URLs), or None for a local path."""
    if destination_words.SCHEME.match(arg):
        return next((reading.host for reading in destination_words.read(arg) or []), None)
    if bracketed := BRACKETED_HOST.match(arg):
        return bracketed.group(1)
    head, colon, _ = arg.partition(":")
    if not colon or "/" in head or not head:
        return None
    return head.rsplit("@", 1)[-1] or None


def remote_path(arg: str) -> str | None:
    """The path a remote argument names on its host: absolute (`host:/srv/x`, `scp://host/srv/x`), or
    under the remote home as `~/…` (`host:~/x`, and `host:x`, which scp and rsync read from the home),
    or None (an rsync module, a local path)."""
    if destination_words.SCHEME.match(arg):
        path = destination_words.path_of(arg)
    elif "::" in arg or remote_host(arg) is None:
        return None
    else:
        path = bracketed.group(2) if (bracketed := BRACKETED_HOST.match(arg)) else arg.partition(":")[2]
        if not path.startswith(("/", "~")):
            path = "~/" + path if path else "~"
    return path if path.startswith("/") or path == "~" or path.startswith("~/") else None


# An absolute path standing in a remote command or the script fed to it.
ABS_PATH = re.compile(r"(?<![\w.~$/-])/[^\s'\"`;|&<>(){}]+")
# A path under the home of the machine a command runs on (`~/data`): an ssh command's home is the
# remote one, and areas.txt names roots there the same way.
HOME_PATH = re.compile(r"(?<![\w.~$/-])~(?:/[^\s'\"`;|&<>(){}]*)?(?![\w.-])")


def remote_roots(send_scan: Path) -> list[tuple[str, str, str]]:
    """The roots on other machines areas.txt names (corpus-scan's load_remote_areas). A file that
    cannot be read gives none: the send is then judged by its machine's line, and the scan that
    reads the same file refuses."""
    try:
        return corpus_module(send_scan).load_remote_areas()
    except Exception:  # noqa: BLE001
        return []


def remote_paths(command: str, cwd: str, send_scan: Path) -> list[tuple[str, str]]:
    """(host, absolute path) for every path on another machine a command names: the remote
    arguments of scp / rsync, and the absolute paths of an ssh command and of what it is fed."""
    try:
        commands = simple_commands(command)
    except ValueError:
        return []
    found = []
    values = destination_words.known_values(command)
    for (words, stdin), folder in zip(commands, CommandFolder.along(commands, cwd)):
        tool, args = os.path.basename(words[0]), words[1:]
        if tool in ("scp", "rsync"):
            _, paths = split_options(args, VALUED[tool], RSYNC_VALUED if tool == "rsync" else frozenset())
            paths = [destination_words.filled(a, values) for a in paths]
            found += [(h, p) for a in paths if (h := remote_host(a)) and (p := remote_path(a))]
        elif tool == "ssh":
            _, positional = split_options(args, VALUED["ssh"])
            if positional:
                text = stdin_payload(stdin, folder, send_scan)[0]
                host = destination_words.filled(positional[0], values).rsplit("@", 1)[-1]
                said = "\n".join([*positional[1:], text])
                found += [(host, p) for p in ABS_PATH.findall(said) + HOME_PATH.findall(said)]
    return found


def local_payload(ref: str, folder: CommandFolder,
                  send_scan: Path) -> tuple[str, list[tuple[Path, str]], str | None]:
    """(text, unreadable, unknown) of sending a local path, a relative one read from each folder the
    command may stand in: a file's text, or the path itself when it cannot be scanned (a folder, or a
    file whose text cannot be taken out). A path that is not there in any of them, or that folders not
    all known put out of reach, is a body that is only known when it runs: the command line may make
    the file before it sends it."""
    if (paths := folder.paths_of(ref)) is None:
        return "", [], FOLDER_UNKNOWN
    return paths_payload(paths, send_scan)


FOLDER_WHY = "a folder"
UNJUDGED_WHY = "a path that cannot be read"


def paths_payload(paths: list[Path], send_scan: Path) -> tuple[str, list[tuple[Path, str]], str | None]:
    """(text, unreadable, unknown) of sending every one of `paths` that is there; FILE_ABSENT when none is."""
    texts: list[str] = []
    unreadable: list[tuple[Path, str]] = []
    for path in paths:
        try:
            found = path_checks.kind(path)
        except path_checks.Unjudged:
            unreadable.append((path, UNJUDGED_WHY))
            continue
        if found == path_checks.FOLDER:
            unreadable.append((path, FOLDER_WHY))
        elif found == path_checks.FILE:
            text, why = file_text(path, send_scan)
            if text is not None:
                texts.append(text)
            else:
                unreadable.append((path, why))
    if not texts and not unreadable:
        return "", [], FILE_ABSENT
    return "\n".join(texts), unreadable, None


def stdin_payload(stdin, folder: CommandFolder, send_scan: Path) -> tuple[str, list[tuple[Path, str]], str | None]:
    """(text, unreadable, unknown) for a command's standard input, a file's name read from each folder
    the command may stand in."""
    if stdin is None:
        return "", [], None
    kind, source = stdin
    if kind == "unknown":
        return "", [], source
    if kind == "text":
        return source, [], None
    if (paths := folder.paths_of(source)) is None:
        return "", [], FOLDER_UNKNOWN
    # The shell cannot open a file that is not there, unless the command line makes it before this command runs.
    return paths_payload([path for path in paths if path_checks.exists(path, untold=False)], send_scan)


# What in a command that copies to a machine can take it to another machine than the one its destination
# names: a short option, alone or in a bundle (`-rF`), that hands ssh its own settings (-o), a configuration
# file (-F), a program that holds the connection (-S, scp's -D), a jump host (-J) or rsync's remote shell
# (-e); and rsync's `--rsh`.
MOVING_LETTERS = frozenset("oFSJeD")
MOVING_LONG = frozenset({"--rsh"})
# What moves it when no option does: the variable rsync takes its remote shell from, a home other than the
# one ssh reads its configuration in, and ssh's own folder, which a command may write a `Host` line into.
# A key named with `-i` is read from there, not written.
MOVING_TEXT = re.compile(r"RSYNC_RSH|(?<![\w$])HOME=|\.ssh\b|ssh_config")
KEY_OPTION = re.compile(r"(?<![\w-])-i\s+[^\s;&|<>()`]*\.ssh[^\s;&|<>()`]*")
QUOTING = re.compile(r"[\"'\\]")
# A path on another machine that is the path it is written as: a root (`/`, `~`, `~/`) or none, and plain
# names. A `..` or `.` step, a variable, a glob, a quote, a `~` that is not the home's own leave it to the
# other machine's shell to say where it lands.
WRITTEN_PATH = re.compile(r"(?:~(?=/|$)|/)?[\w.+@,=%/-]*")
REMOTE_WORD = re.compile(r"[\s;&|<>()]+")


def moving_word(words: list[str], context: str) -> str:
    """Why the command cannot be taken to land at the machine its destination names, or "" when nothing
    in it can move it: an option of `words` (MOVING_LETTERS, MOVING_LONG), or a word of `context`, the
    command line and the lines around it (MOVING_TEXT). The text is read without its quotes."""
    options = [word.split("=", 1)[0] for word in words if word.startswith("--")]
    bundles = [word[1:] for word in words if word.startswith("-") and not word.startswith("--")]
    hit = MOVING_TEXT.search(KEY_OPTION.sub("", QUOTING.sub("", context)))
    found = next((name for name in options if name in MOVING_LONG),
                 next((f"-{min(letters)}" for bundle in bundles if (letters := MOVING_LETTERS.intersection(bundle))),
                      hit.group(0) if hit else ""))
    return f"the command carries `{found}`, which can change where it lands" if found else ""


def under_a_root(host: str, path: str, roots: list[tuple[str, str, str]]) -> bool:
    """Whether `path` is a root on `host`, or under one, as machines that fold letters read it: a root
    is compared with the path in lower case."""
    folded = path.lower()
    return any(root_host == host.lower() and (folded == root.lower() or folded.startswith(root.lower().rstrip("/") + "/"))
               for _, root_host, root in roots)


def holds_a_root(host: str, path: str, roots: list[tuple[str, str, str]]) -> bool:
    """Whether a root on `host` is `path` or under it: a folder sent there may hold a folder of that root."""
    folded = path.lower().rstrip("/")
    return any(root_host == host.lower() and (root.lower() == folded or root.lower().startswith(folded + "/"))
               for _, root_host, root in roots)


def landing_fault(host: str, landing: str | None, sources: list[tuple[Path, str]],
                  roots: list[tuple[str, str, str]]) -> str:
    """Why the files `sources` (path, why they cannot be scanned) sent to `landing` on `host` may not
    land where it is written, or "": the path is not one that is settled by what is written, it is a root
    of another area on that machine or under one, a file's name there is, or a folder is sent to a
    folder that holds one."""
    if landing is None:
        return "where it lands is a module the other machine names"
    if not WRITTEN_PATH.fullmatch(landing) or {".", ".."} & set(landing.split("/")):
        return f"where it lands ({landing}) is not settled by what is written"
    base = landing.rstrip("/")
    for path, why in sources:
        if under_a_root(host, landing, roots) or under_a_root(host, f"{base}/{path.name}", roots) \
                or (why == FOLDER_WHY and holds_a_root(host, landing, roots)):
            return f"it lands in a folder of an area on {host} ({landing})"
    return ""


def carried_fault(host: str, carried: list[str], roots: list[tuple[str, str, str]]) -> str:
    """Why what an ssh command runs on `host` may write somewhere other than where it is written, or "":
    a word of it that is not a path settled by what is written, or that names a root of an area (a name
    with no root is under the home)."""
    for word in REMOTE_WORD.split(" ".join(carried)):
        if not word or word.startswith("-"):
            continue
        if not WRITTEN_PATH.fullmatch(word) or {".", ".."} & set(word.split("/")):
            return f"where the remote command writes ({word}) is not settled by what is written"
        if under_a_root(host, word if word.startswith(("/", "~")) else f"~/{word}", roots):
            return f"the remote command names a folder of an area on {host} ({word})"
    return ""


def copy_sends(tool: str, words: list[str], folder: CommandFolder, send_scan: Path, values: dict[str, str],
               moving: str = "") -> list[Send]:
    """scp / rsync: local sources copied to a remote destination (the last path). `values` are the
    variables whose value the command line leaves in no doubt: they are written out in the paths.
    `moving` is what in the command line can take it to another machine than the destination's (moving_word)."""
    options, paths = split_options(words, VALUED[tool], RSYNC_VALUED if tool == "rsync" else frozenset())
    paths = [destination_words.filled(path, values) for path in paths]
    if len(paths) < 2:
        return []
    unknown_machine = machine_unknown(paths[-1])
    if not unknown_machine and (host := remote_host(paths[-1])) is None:
        return []
    texts, unreadable, unknown = [], [], None
    local = [source for source in paths[:-1] if remote_host(source) is None]
    for source in local:
        text, files, why = local_payload(source, folder, send_scan)
        texts.append(text)
        unreadable += files
        unknown = unknown or why
    unknown = EXPANDED_NAME if any(globs(source) for source in local) else unknown
    unknown = unknown or (RUNTIME_WORD if any(expands(source) for source in local) else None)
    if unknown_machine:
        return [Send(UNREAD, "\n".join(texts), unreadable, unknown or MACHINE_UNKNOWN)]
    # The path it lands at decides where it sits when a root on that machine holds it (send-scan)
    landing = remote_path(paths[-1])
    moved = (moving or landing_fault(host, landing, unreadable, remote_roots(send_scan))) if unreadable else ""
    return [Send(f"host:{host}:{landing}" if landing else f"host:{host}", "\n".join(texts), unreadable, unknown,
                 moved_by=moved)]


def shell_sends(tool: str, words: list[str], stdin, folder: CommandFolder, send_scan: Path,
                values: dict[str, str], moving: str = "") -> list[Send]:
    """ssh host [command] / nc host port: the command's words and standard input. `values` are the
    variables whose value the command line leaves in no doubt: the host is written out. `moving` is
    what in the command line can take it to another machine than the one named (moving_word)."""
    options, positional = split_options(words, VALUED["ssh" if tool == "ssh" else "nc"])
    flags = {o for o, _ in options}
    if not positional or (tool != "ssh" and ("-l" in flags)):
        return []
    host_word = destination_words.filled(positional[0], values)
    host = host_word.rsplit("@", 1)[-1]
    text, unreadable, unknown = stdin_payload(stdin, folder, send_scan)
    carried = positional[1:] if tool == "ssh" else []
    if tool != "ssh" and ({"-e", "-c"} & flags):
        unknown = unknown or "a program nc runs"
    if any(expands(w) for w in carried):
        unknown = unknown or "a substitution or a variable"
    if not (carried or stdin):
        return []
    # ssh sends its remote command as one line, its words joined by spaces.
    payload = "\n".join([" ".join(carried), text]) if carried else text
    if expands(host):
        return [Send(UNREAD, payload, unreadable, unknown or MACHINE_UNKNOWN)]
    # A command that names folders of areas on that machine is judged as sent into them; one that
    # names none, by the machine's own line.
    roots = remote_roots(send_scan) if tool == "ssh" else []
    corpus = corpus_module(send_scan) if roots else None
    places = sorted({f"host:{host}:{p}" for p in ABS_PATH.findall(payload)
                     if corpus and corpus.remote_area(host, p, roots)}) or [f"host:{host}"]
    moved = (moving or carried_fault(host, carried, roots)) if unreadable else ""
    return [Send(place, payload, unreadable, unknown, moved_by=moved) for place in places]


def mail_sends(tool: str, words: list[str], stdin, folder: CommandFolder, send_scan: Path) -> list[Send]:
    """mail / mailx / sendmail: each recipient's domain; the subject, attachments and body."""
    options, positional = split_options(words, VALUED["mail"])
    recipients = [p for p in positional if "@" in p] + [v for o, v in options if o in ("-c", "-b") and v]
    text, unreadable, unknown = stdin_payload(stdin, folder, send_scan)
    texts = [v for o, v in options if o == "-s" and v] + [text]
    for o, v in options:
        if o == "-a" and v:
            t, files, why = local_payload(v, folder, send_scan)
            texts.append(t)
            unreadable += files
            unknown = unknown or why
    if not recipients:
        return [Send("mail:?", "\n".join(texts), unreadable, unknown or "recipients read from the message")]
    domains = dict.fromkeys(r.rsplit("@", 1)[-1].strip(">,").lower() for r in recipients)
    return [Send(f"mail:{d}", "\n".join(texts), unreadable, unknown) for d in domains]


def osascript_sends(words: list[str], stdin, command: str, folder: CommandFolder, send_scan: Path) -> list[Send]:
    """osascript: each application its script names; the script is the payload. The script is its
    `-e` lines, or standard input when there are none and no script file is named (a text file it
    names is read by code_sends). A script only known when it runs is sent to `app:?`."""
    options, positional = split_options(words, VALUED["osascript"])
    codes = [v for o, v in options if o == "-e" and v]
    unknown = None
    # A heredoc's lines reach the shell reader as words after the command: they name no script file.
    if not codes and stdin and stdin[1] == "a heredoc":
        codes = [m.group(3) for m in HEREDOC.finditer(command)]
    elif not codes and not positional:
        text, _, unknown = stdin_payload(stdin, folder, send_scan)
        codes = [text]
    code = "\n".join(codes)
    if unknown:
        return [Send("app:?", code, [], unknown)]
    return [Send(f"app:{name}", code, []) for name in apple_events.applications(code)]


def http_sends(words: list[str], stdin, folder: CommandFolder, send_scan: Path) -> list[Send]:
    """HTTPie (`http` / `https` / `xh`): the request items after the URL, and standard input."""
    options, positional = split_options(words, VALUED["http"], HTTP_VALUED)
    if positional and positional[0].isupper():
        method, positional = positional[0], positional[1:]
    else:
        method = None
    if not positional:
        return []
    url, items = positional[0], positional[1:]
    places = places_of(f"http://localhost{url}" if url.startswith(":") else url, send_scan)
    texts, unreadable, unknown_file = [], [], None
    for item in items:
        m = re.match(r"^([^=:@]*)(:=@|=@|@|:=|==|=|:)(.*)$", item)
        if m and m.group(2) in (":=@", "=@", "@"):
            t, files, why = local_payload(m.group(3), folder, send_scan)
            texts.append(t)
            unreadable += files
            unknown_file = unknown_file or why
        else:
            texts.append(item)
    text, files, unknown = stdin_payload(stdin, folder, send_scan)
    unknown = unknown or unknown_file
    unknown = unknown or ("a substitution or a variable" if any(expands(i) for i in items) else None)
    unknown = unknown or (EXPANDED_NAME if any(globs(i) and "@" in i for i in items) else None)
    if not (items or stdin or method in SENDING_METHODS):
        # A fetch, as curl's: its URL still reaches the host, and an endpoint of this machine
        # that a line closes is closed to it.
        return [Send(place, "\n".join([url, unquote_plus(url)]), [], UNREAD_WHY if place == UNREAD else None,
                     reading=True) for place in places]
    return [Send(place, "\n".join([*texts, text]), unreadable + files,
                 UNREAD_WHY if place == UNREAD and not unknown else unknown) for place in places]


def bucket_sends(tool: str, words: list[str], stdin, folder: CommandFolder, send_scan: Path) -> list[Send]:
    """aws s3 / gcloud storage / gsutil / rclone: local sources copied to a bucket or a remote."""
    verbs = {"cp", "mv", "sync", "rsync", "copy", "copyto", "move", "moveto", "rcat"}
    rest = words[1:]
    if tool == "aws":
        if rest[:1] != ["s3"]:
            return []
        rest = rest[1:]
    elif tool == "gcloud":
        if rest[:1] != ["storage"]:
            return []
        rest = rest[1:]
    if not rest or rest[0] not in verbs:
        return []
    verb, (_, paths) = rest[0], split_options(rest[1:], set())
    if not paths:
        return []
    target = paths[-1]
    scheme = re.match(r"^(s3|gs)://([^/]+)", target)
    if scheme:
        dest = f"{scheme.group(1)}:{scheme.group(2)}"
    elif tool == "rclone" and ":" in target and not target.startswith(("/", ".", "~")):
        dest = f"rclone:{target.split(':', 1)[0]}"
    else:
        return []   # a download to this machine
    if verb == "rcat":
        text, unreadable, unknown = stdin_payload(stdin, folder, send_scan)
        return [Send(dest, text, unreadable, unknown)]
    texts, unreadable, unknown = [], [], None
    local = [source for source in paths[:-1]
             if not re.match(r"^(s3|gs)://", source) and not (tool == "rclone" and remote_host(source))]
    for source in local:
        t, files, why = local_payload(source, folder, send_scan)
        texts.append(t)
        unreadable += files
        unknown = unknown or why
    return [Send(dest, "\n".join(texts), unreadable, EXPANDED_NAME if any(globs(p) for p in local) else unknown)]


def rclone_read_sends(words: list[str]) -> list[Send]:
    """rclone: what it takes from a remote is a reading call to `rclone:<remote>` (service_reads.rclone_reads).
    The path it names is text the call carries; the id of a Drive file names an object the remote holds."""
    return [Send(f"rclone:{remote}", arguments.get("path", ""), [], reading=True, handles=arguments.get("id", ""),
                 arguments=arguments)
            for remote, arguments in rclone_reads.reads(words)]


def socat_sends(words: list[str]) -> list[Send]:
    """socat relays whatever it reads to a network address: its payload cannot be named."""
    hosts = [m.group(2) for w in words[1:] if (m := SOCKET_ADDRESS.match(w))]
    return [Send(f"host:{h}", "", [], "socat relays whatever it reads") for h in hosts if h not in LOOPBACK]


# WebSocket clients: a `ws://` or `wss://` address among the words, and wscat's message to send.
WS_ADDRESS = re.compile(r"(?i)^wss?://\S+$")
WS_MESSAGE = {"-x", "--execute"}


def ws_sends(words: list[str], stdin, folder: CommandFolder, send_scan: Path) -> list[Send]:
    """websocat / wscat: standard input, and the message wscat is given to send (`-x`), go to the
    address it connects to. With neither, the client only listens: a reading call, whose address
    still reaches the host."""
    addresses = [w for w in words if WS_ADDRESS.match(w)]
    places = list(dict.fromkeys(p for a in addresses for p in places_of(a, send_scan)))
    said = [words[i + 1] for i, w in enumerate(words[:-1]) if w in WS_MESSAGE]
    text, unreadable, unknown = stdin_payload(stdin, folder, send_scan)
    if any(expands(w) for w in said):
        unknown = unknown or "a substitution or a variable"
    if not (said or stdin):
        return [Send(place, "\n".join(addresses), [], UNREAD_WHY if place == UNREAD else None, reading=True)
                for place in places]
    return [Send(place, "\n".join([*said, text]), unreadable,
                 UNREAD_WHY if place == UNREAD and not unknown else unknown) for place in places]


# tmux commands that type into a pane, as whoever sits at that terminal would.
TMUX_TYPES = {"send-keys", "send", "send-prefix", "paste-buffer", "pasteb", "pipe-pane", "pipep"}
TMUX_TYPES_INSIDE = re.compile(r"(?<![\w-])(send-keys|send-prefix|paste-buffer|pasteb|pipe-pane|pipep)(?![\w-])")
TMUX_SERVER_VALUED = {"-L", "-S", "-f", "-c", "-T"}
TMUX_VALUED = {"-t", "-N", "-c", "-b", "-s"}


def tmux_session(server: list[str], target: str | None) -> str:
    """The name of the tmux session a target is in, asked of tmux itself (a target may be a
    prefix, a pattern or a pane id; none is the pane the command runs in). `?` when tmux cannot
    say and the target does not spell a session's name."""
    import subprocess   # loaded where it is used: most calls run no other program
    target = target or os.environ.get("TMUX_PANE")
    try:
        r = subprocess.run(["tmux", *server, "display-message", "-p", *(["-t", target] if target else []),
                            "#{session_name}"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    if not target or target[0] in "%@${":
        return "?"
    return target.lstrip("=").split(":", 1)[0] or "?"


def tmux_sends(words: list[str]) -> list[Send]:
    """tmux typing into a pane (`send-keys`, `paste-buffer`, `pipe-pane`), named `tmux:<session>`:
    the keys land in that terminal as if typed there. Like a `local:` name it stays on this
    machine, so only a line of destinations.txt that names `tmux:` reaches it. A typing command
    wrapped in another (`run-shell`, `if-shell`) is named `tmux:?`. A `;` word (`\\;` to the shell)
    ends one tmux command and starts the next."""
    server, j = [], 0
    while j < len(words) and words[j].startswith("-"):
        take = 2 if words[j] in TMUX_SERVER_VALUED else 1
        server += words[j:j + take]
        j += take
    out, command = [], []
    for word in [*words[j:], ";"]:
        if word == ";":
            out += tmux_command(server, command) if command else []
            command = []
        else:
            command.append(word)
    return out


def tmux_command(server: list[str], words: list[str]) -> list[Send]:
    """The send of one tmux command, after the server's options (tmux_sends)."""
    verb, rest = words[0], words[1:]
    if verb not in TMUX_TYPES:
        inside = [w for w in rest if TMUX_TYPES_INSIDE.search(w)]
        return [Send("tmux:?", "\n".join(inside), [])] if inside else []
    target, keys, k = None, [], 0
    while k < len(rest):
        w = rest[k]
        if w in TMUX_VALUED and k + 1 < len(rest):
            target = rest[k + 1] if w == "-t" else target
            k += 2
            continue
        if w.startswith("-t") and len(w) > 2:
            target = w[2:]
        elif not w.startswith("-") or keys:
            keys.append(w)
        k += 1
    return [Send(f"tmux:{tmux_session(server, target)}", "\n".join(keys), [])]


INTERPRETERS = {"python", "python3", "node", "ruby", "perl", "deno", "bun", "php"}
SHELLS = {"bash", "sh", "zsh", "dash"}
CODE_FLAGS = {"-c", "-e", "--eval", "-E", "-r"}
URL = re.compile(r"(?i)\b(?:https?|wss?|ftp)://[A-Za-z0-9.-]+(?::\d+)?(?:/[^\s'\"`\\)<>]*)?")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n\s*\2\s*(?:\n|$)", re.S)


# ssh options whose value is a command line ssh runs on this machine (`-o ProxyCommand=...`).
LOCAL_COMMAND = re.compile(r"(?is)^\s*(?:ProxyCommand|LocalCommand|KnownHostsCommand)\s*[=\s]\s*(.+)$")


def local_commands(tool: str, args: list[str]) -> list[str]:
    """The command lines ssh, scp, sftp or rsync runs on this machine: an ssh option that runs one
    (`-o ProxyCommand=...`), and rsync's remote shell (`-e`, `--rsh`), itself a command line."""
    if tool == "rsync":
        options, _ = split_options(args, VALUED["rsync"], RSYNC_VALUED)
        return [v for o, v in options if v and o in ("-e", "--rsh")] + \
            [o.split("=", 1)[1] for o, _ in options if o.startswith("--rsh=")]
    options, _ = split_options(args, VALUED["scp" if tool in ("scp", "sftp") else "ssh"])
    return [m.group(1) for o, v in options if o == "-o" and v and (m := LOCAL_COMMAND.match(v))]


def fed_files(stdin, previous) -> list[str]:
    """The files a command's standard input comes from, where the line names them: a `<` redirection,
    or the files of a plain `cat` piped into it (`previous` is the command before, as simple_commands
    gives it)."""
    if stdin and stdin[0] == "file":
        return [stdin[1]]
    if stdin == ("unknown", "a pipe") and previous is not None and previous[0] \
            and os.path.basename(str(previous[0][0])) == "cat":
        return [str(word) for word in previous[0][1:] if not str(word).startswith("-")]
    return []


def code_sends(command: str, cwd: str | CommandFolder, send_scan: Path, depth: int = 0,
               context: str = "") -> list[Send]:
    """Code written into the command line: a shell's `-c` string is a command line of its own; an
    interpreter's `-c` / `-e` code, or a heredoc fed to one, sends to each host a URL in it names,
    unless it is Python that stays on this machine. A file of code the command hands to a program
    (script_files) is that code: a shell script is a command line of its own, an osascript file
    sends to the applications it names, and an interpreter's file is read as its `-c` code. A
    relative file is looked for in every folder the command may stand in after the `cd`s before it
    that are written out (CommandFolder), and each file found is read; a file run by a relative
    name after a `cd` to a folder only known as it runs is read in the folders known, and refused
    when none of them holds it. A file of that name in the folder the `cd` goes to, with other
    contents, is not read, and a name the shell fills in (`"$ROOT/lib.sh"`) is not taken as relative.
    A `cd` to the git root is a `cd` to the root of the repository the command stands in; in the code
    of a file read, a `cd` only known as it runs may go to the folder of the file or one above it up to
    its repository's root, so those folders are looked in too (CommandFolder.with_script_in).
    A command line handed to a shell or to ssh's own commands is read in those folders. `context` is
    the text of the command and the lines it stands in, which the sends of code it runs are handed."""
    try:
        commands = simple_commands(command)
    except ValueError:
        return []
    bodies = [m.group(3) for m in HEREDOC.finditer(command)]
    out = []
    for index, ((words, stdin), folder) in enumerate(zip(commands, CommandFolder.along(commands, cwd))):
        forms: list[tuple[str, str] | None] = [None]
        heard: list[Send] = []
        read_in = folder
        if depth < NESTED:
            fed = fed_files(stdin, commands[index - 1] if index else None)
            forms = []
            for here in folder.paths:
                forms += [form for form in script_files.ran(list(words), here, fed) if form not in forms]
            on_disk = [script_files.ran_from_disk(list(words), here, fed) for here in folder.paths]
            # The words are read as they are typed unless the disk holds the file they run in every folder.
            if None in on_disk:
                forms.append(None)
            # After a `cd` to a folder only known as it runs, a file run by a relative name is read in the
            # folders known; where none of them holds it, nothing of it is read, and that is refused.
            if folder.is_unknown and all(reading is None for reading in on_disk) and runs_relative_file(words, fed):
                heard.append(Send(UNREAD, "", [], FOLDER_UNKNOWN, remedy=FOLDER_REMEDY))
            # The code of a file found is read where it is: a `cd` in it that is only known as it runs may go
            # to the folder of the file, or above it up to the root of its repository.
            scripts = [file for here, reading in zip(folder.paths, on_disk) if reading is not None
                       and (file := script_files.file_of(list(words), here, fed)) is not None]
            read_in = folder.with_script_in(scripts) if scripts else folder
        for script in forms:
            # A send two readings of one file both find is one send.
            heard += [send for send in _code_form_sends(words, stdin, script, bodies, read_in, send_scan, depth, context)
                      if send not in heard]
        out += heard
    return out


def runs_relative_file(words: list[str], fed: list[str] | None) -> bool:
    """Whether the words run a file of code (script_files) by a relative name: `bash run.sh`,
    `source env.sh`, `./run.sh`, `scripts/run.sh`. A name the shell expands (`"$ROOT/lib.sh"`) is not
    one: it is as likely to be absolute, and no folder can be searched for it. An interpreter named by a
    path (`.venv/bin/python`) runs the file handed to it, not itself, and a program named by a path
    counts only with the ending of a file of code (SCRIPT_SUFFIXES): one without may be machine code,
    which is not read wherever it is."""
    file = script_files.file_of(list(words), NOWHERE, fed)
    if file is not None and file.is_relative_to(NOWHERE):
        return not EXPANDED.search(str(file))
    program = os.path.expanduser(words[0])
    if script_files.kind_of(program) is not None:
        return False
    return RELATIVE_PROGRAM.fullmatch(program) is not None and Path(program).suffix in SCRIPT_SUFFIXES


def _code_form_sends(words: list[str], stdin, script: tuple[str, str] | None, bodies: list[str],
                     folder: CommandFolder, send_scan: Path, depth: int, context: str) -> list[Send]:
    """The sends of one command of code_sends read one way: as the file of code `script` (the program,
    its text) read in the folder the command stands in, or, with no script, as its words are typed."""
    tool = os.path.basename(words[0])
    out: list[Send] = []
    if script is not None:
        program, text = script
        if program in SHELLS:
            out += sends("Bash", {"command": text}, folder, send_scan, depth=depth + 1, outer=context)
            return out
        if program == "osascript":
            out += [Send(f"app:{name}", text, []) for name in apple_events.applications(text)]
            return out
        tool, words = program, [program, "-c", text]
    codes = [words[i + 1] for i, w in enumerate(words[:-1]) if w in CODE_FLAGS]
    if tool in SHELLS and depth < NESTED:
        for code in codes:
            out += sends("Bash", {"command": code}, folder, send_scan, depth=depth + 1, outer=context)
        return out
    if tool in ("ssh", "scp", "sftp", "rsync") and depth < NESTED:
        for code in local_commands(tool, words[1:]):
            out += sends("Bash", {"command": code}, folder, send_scan, depth=depth + 1, outer=context)
        return out
    if tool not in INTERPRETERS and not tool.startswith("python"):
        return out
    if stdin and stdin[0] == "text":
        codes.append(stdin[1])
    elif stdin and stdin[1] == "a heredoc":
        codes += bodies
    for code in codes:
        if tool.startswith("python"):
            why = code_writes.python.reaches_out(code)
            if why is None:
                continue
            because = f"the Python code counts as sending to each URL it names, because {why}"
        else:
            because = f"{tool}'s code counts as sending to each URL it names: only Python is read"
        found = [place_of(u, send_scan) for u in URL.findall(code)]
        # An address URL cuts short or does not match counts only where a line blocks what it reaches.
        found += [blocked_here(u, send_scan) for u in local_names.in_code(code)]
        for place in dict.fromkeys(p for p in found if p):
            out.append(Send(place, code, [], because=because))
    return out


def other_sends(command: str, cwd: str | CommandFolder, send_scan: Path, context: str) -> list[Send]:
    """The sends of network commands other than curl / wget. A command with no reader here is
    not seen (see the README). A script in a file is read by code_sends. A file a command names
    is looked for in the folder it stands in after the `cd`s before it (CommandFolder). `context`
    is the command line and the lines that hold it (the shell or script that ran it): what moves
    a copy to another machine may be written in any of them."""
    try:
        commands = simple_commands(command)
    except ValueError:
        return []
    out = []
    values = destination_words.known_values(command)
    for (words, stdin), folder in zip(commands, CommandFolder.along(commands, cwd)):
        tool = os.path.basename(words[0])
        args = words[1:]
        if tool in ("scp", "rsync"):
            out += copy_sends(tool, args, folder, send_scan, values, moving_word(args, context))
        elif tool in ("ssh", "nc", "ncat", "netcat"):
            out += shell_sends("ssh" if tool == "ssh" else "nc", args, stdin, folder, send_scan, values,
                               moving_word(args, context))
        elif tool in ("mail", "mailx", "sendmail"):
            out += mail_sends(tool, args, stdin, folder, send_scan)
        elif tool in ("http", "https", "xh", "xhs"):
            out += http_sends(args, stdin, folder, send_scan)
        elif tool in ("aws", "gcloud", "gsutil", "rclone"):
            out += bucket_sends(tool, words, stdin, folder, send_scan)
            if tool == "rclone":
                out += rclone_read_sends(words)
        elif tool == "socat":
            out += socat_sends(words)
        elif tool in ("websocat", "wscat"):
            out += ws_sends(args, stdin, folder, send_scan)
        elif tool == "tmux":
            out += tmux_sends(args)
        elif tool == "sftp":
            hosts = [p.rsplit("@", 1)[-1].split(":", 1)[0] for p in split_options(args, VALUED["scp"])[1]]
            out += [Send(f"host:{h}", "", [], "sftp takes its commands as it runs") for h in hosts[:1]]
        elif tool == "osascript":
            out += osascript_sends(args, stdin, command, folder, send_scan)
    out += [Send(f"host:{host}", "", [], "what the shell writes to its socket")
            for host in dict.fromkeys(DEV_SOCKET.findall(command))]
    # `host:<host>` or `host:<host>:<path>`: the host is what is checked
    return [s for s in out
            if (s.dest.split(":", 2)[1] if s.dest.startswith("host:") else s.dest.split(":", 1)[-1]) not in LOOPBACK]


# A message to another agent session: named `session:<receiver>`, judged by where that session
# has read (peers.py), not by a line of destinations.txt.
SESSION = "session:"
PEER_SENDERS = {"SendMessage"}


def peers_module():
    spec = importlib.util.spec_from_file_location("peers", Path(__file__).with_name("peers.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def peer_send(args: dict) -> list[Send]:
    to, message = args.get("to"), args.get("message")
    if not (isinstance(to, str) and to.strip() and isinstance(message, str) and message.strip()):
        return []   # no text travels: a subscription to the receiver going idle
    return [Send(SESSION + to.strip(), message, [])]


def file_send(tool: str, args: dict, cwd: str, send_scan: Path) -> Send | None:
    """The send of a file tool's write into a file left for the operator (a `file:` destination),
    else None. A write that edits the file carries the file's text as well: all of it is handed on."""
    judged = send_scan_module(send_scan)
    if not (patterns := judged.file_patterns()):
        return None
    raw = args.get("file_path") or args.get("notebook_path") or ""
    path = Path(os.path.expanduser(raw))
    path = resolved(path if path.is_absolute() else Path(cwd) / path)
    name = judged.file_name(path)
    if not judged.file_matches(name, patterns):
        return None
    if tool == "MultiEdit":
        texts = [str(e.get("new_string") or "") for e in args.get("edits") or [] if isinstance(e, dict)]
    else:
        texts = [str(args.get(k) or "") for k in FILE_WRITES[tool]]
    unreadable = []
    if tool != "Write" and path_checks.is_file(path, untold=True):
        text, why = file_text(path, send_scan)
        if text is None:
            unreadable.append((path, why))
        else:
            texts.append(text)
    return Send(name, "\n".join(texts), unreadable)


def sends(tool: str, args: dict, cwd: str | CommandFolder, send_scan: Path, tabs: dict | None = None,
          depth: int = 0, outer: str = "") -> list[Send]:
    """Every send the call makes. A Bash call nested in another (a shell's `-c` string, a script file)
    comes with the folder the outer command stood in, and with `outer`, the text of the lines it is
    nested in."""
    if tool in PEER_SENDERS:
        return peer_send(args)
    if tool in FILE_WRITES:
        s = file_send(tool, args, cwd, send_scan)
        return [s] if s is not None else []
    if tool == "Bash":
        command = args.get("command", "")
        context = f"{outer}\n{command}"
        return (curl_sends(command, cwd, send_scan) + other_sends(command, cwd, send_scan, context)
                + code_sends(command, cwd, send_scan, depth, context))
    s = tool_send(tool, args, cwd, send_scan, tabs)
    return [s] if s is not None else []


def to_session(to: str, payload: str, event: dict | None) -> str | None:
    """The one-line refusal for a message to another session, or None. `main` and one of this
    session's own subagents (named by its agent id) are inside the session: nothing leaves it."""
    peers = peers_module()
    if to == "main" or peers.subagent(to, (event or {}).get("transcript_path")):
        return None
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8",
                                     dir=os.environ.get("TMPDIR") or None) as fh:
        fh.write(payload)
        path = fh.name
    try:
        status, why = peers.judge(to, Path(path))
    finally:
        os.unlink(path)
    return f"outgoing: {why}" if status else None


def written_in(payload: str, command: str) -> bool:
    """Whether every line a command sends is written in the command as it is, so the operator who
    reads the shown command reads what goes: a body read from a file or made as the command runs
    is not."""
    return all(line.strip() in command for line in payload.splitlines() if line.strip())


def machine_of_areas(name: str, where: str, read_areas: set[str], judged) -> bool:
    """Whether a file that cannot be scanned may go to `name`: a machine a destination line declares
    as `where`, an area, when `read_areas` (what the session read inside, and where the file sits)
    is that one area and no other. It goes as a file goes to a folder of the same area on this
    machine. A path under a root of areas.txt on that machine is not the machine's line, and is
    refused as before."""
    return (name.lower().startswith("host:") and read_areas == {where} and where in judged.area_names()
            and judged.remote_place(name)[1] is None)


# The most entries a folder sent to a machine is looked through for links: a bigger one cannot be judged.
WALK_LIMIT = 100_000


def link_outside(folder: Path, where: str, area_of) -> str:
    """Why the folder `folder` is not wholly in the folder of the area `where`, or "": a link under it
    (found without following any) that leads outside that folder, or too many entries to look through."""
    pending, seen = [str(folder)], 0
    try:
        while pending:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    seen += 1
                    if seen > WALK_LIMIT:
                        return f"{folder} holds more than {WALK_LIMIT} entries to look through for links"
                    if entry.is_symlink():
                        if area_of(Path(os.path.realpath(entry.path))) != where:
                            return f"{entry.path} points outside the folder of {where}"
                    elif entry.is_dir(follow_symlinks=False):
                        pending.append(entry.path)
    except OSError:
        return f"{folder} cannot be looked through for links"
    return ""


def outside_area(path: Path, why: str, where: str, area_of) -> str:
    """Why a file or folder that cannot be scanned is not wholly in the folder of the area `where`, or
    "". What sits in the folder of an area can be written by a session that read that area or
    none, and by none that read another area; a file outside every folder, or a link out of the folder
    to one, can be written by a session that read any."""
    if why == UNJUDGED_WHY:
        return f"{path} cannot be read to see where it sits"
    if area_of(path) != where:
        return f"{path} does not sit in the folder of {where}"
    return link_outside(path, where, area_of) if why == FOLDER_WHY else ""


def check(tool: str, args: dict, cwd: str, send_scan: Path,
          marks: frozenset[str] = frozenset(), area_of=lambda path: None, tabs: dict | None = None,
          event: dict | None = None, state: Path | None = None, *, shown: dict | None = None) -> str | None:
    """The one-line refusal for this call, or None when every send in it passes.

    A file whose text cannot be taken out (too large, or not text) cannot be scanned. It is
    refused when the session has read inside an area (`marks`) or the file itself sits inside
    one (`area_of`); a file a session that read nothing private sends from outside the areas —
    an image it made — passes. So does one to a machine declared as the one area it read in, when the
    file sits in that area's folder and nothing in the command can change where it lands
    (`machine_of_areas`, `Send.moved_by`, `outside_area`). A send to an undeclared destination passes
    before any of this.

    A send to a destination declared with `order` is first held to the operator's order, read
    from the hook's `event` (its transcript); once everything else has passed it takes one of
    the order's shown blocks, kept under `state`. The order is held against `shown`, the call as it
    is typed, where `args` is the call as the guard reads it."""
    judged = send_scan_module(send_scan)
    typed = args if shown is None else shown

    def refusal(send: Send) -> str | None:
        name, payload, unreadable, unknown, reading, handles = send[:6]
        if name == UNREAD_PAGE:
            return ("outgoing: not sent: the address this call opens cannot be read, so where it sends cannot "
                    "be told. Write an address that can be read")
        if name.startswith(SESSION):
            if why := to_session(name[len(SESSION):], payload, event):
                return why
            return None
        try:
            where, needs_order = judged.find(name)
        except judged.Broken as broken:
            return f"outgoing: not sent to {name}: {broken}; nothing is sent until it is fixed"
        if where == judged.UNDECLARED:
            return None
        ordered = None
        if needs_order and not reading and not order_module().is_draft(tool):
            if tool == "Bash" and (unreadable or not written_in(payload, typed.get("command") or "")):
                return (f"outgoing: not sent to {name}: a send there needs the operator's order, and a command "
                        f"is matched against a shown call only when what it sends is written in the command "
                        f"itself: put the body in the command (`-d '...'`, or a heredoc whose delimiter is quoted), not in a file")
            why, ordered = order_module().ordered(tool, typed, event)
            if why:
                return f"outgoing: not sent to {name}: {why}"
        if unknown:
            instead = send.remedy or (
                "Write the body in the command (`-d '...'`), where the shown call holds it" if ordered
                else "Write the body to a file and send that file instead")
            return (f"outgoing: not sent to {name}: its body is only known when the command runs ({unknown}), "
                    f"so it cannot be scanned. {instead}")
        for path, why in unreadable:
            area = area_of(path)
            if not (marks or area):
                continue
            if not machine_of_areas(name, where, {*marks, area} - {None}, judged):
                because = (f"this session has read inside {', '.join(sorted(marks))}" if marks
                           else f"the file sits inside {area}")
            elif not (because := send.moved_by or outside_area(path, why, where, area_of)):
                continue
            return f"outgoing: not sent to {name}: {path} cannot be scanned ({why}), and {because}"
        import subprocess
        import tempfile   # loaded only when a call sends: most hook calls never get here
        written = []
        for text in (payload, handles) if handles else (payload,):
            with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8",
                                             dir=os.environ.get("TMPDIR") or None) as fh:
                fh.write(text)
                written.append(fh.name)
        try:
            r = subprocess.run(["python3", str(send_scan), "--dest", name, "--text", written[0],
                                *(["--handles", written[1]] if handles else []),
                                *(["--reading"] if reading else [])],
                               capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return (f"outgoing: not sent to {name}: the send scan did not finish within 180s -- "
                    f"refused because it could not be judged in time, not because of what it found")
        except OSError:
            return f"outgoing: not sent to {name}: the send scan could not run"
        finally:
            for path in written:
                os.unlink(path)
        if r.returncode != 0:
            why = (r.stderr.strip().splitlines() or ["the send scan refused it"])[-1]
            if name == tool and tab_ids(args):
                why += (". The guard does not know which page this tab shows: open it with a navigate call "
                        "in this session first, so the page's host names the destination")
            hits = [line.strip() for line in r.stderr.splitlines() if line.startswith("    ")]
            return "outgoing: " + why.removeprefix("send-scan: ") + "".join(f"\n  {hit}" for hit in hits)
        if ordered is not None:
            why = order_module().spend(ordered, event, state) if state is not None \
                else "the guard has nowhere to keep what the order lets through"
            if why:
                return f"outgoing: not sent to {name}: {why}"
        return None

    for send in sends(tool, args, cwd, send_scan, tabs):
        if why := refusal(send):
            return why + (f"\n  ({send.because})" if send.because else "")
    return None
