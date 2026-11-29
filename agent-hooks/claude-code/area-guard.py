#!/usr/bin/env python3
"""Keep an AI agent from carrying what it read out of an area (Claude Code PreToolUse hook).

Areas are defined in `areas.txt` among the guard's settings (`_common/guard_places.py` holds where:
`~/.config/guard/`, or `<root>/config/guard/boundaries/` under a platform root), the same file
the private-document scan reads, through the same parser (`scanners/corpus/corpus-scan.py`). A session
that reads inside an area is marked with the area's name. A marked session may not write into a
git repository outside its marks, nor commit, push or send through `gh` to a destination outside
them.

- Marking: the target of Read / Grep / Glob, a Bash cwd, an area path a Bash command names
           standing by itself -- a word of the command line, a string of inline code, a line of
           what a program is fed; inside a sentence it is text, which nothing opens (see said) --
           unless the command only checks it: a lone test / [ / stat / realpath / readlink /
           ls -d with every argument literal; a folder on another machine (a `host:<host>:<path>`
           root) that an ssh / scp / rsync names; and a reading call to a service an area's
           `reads.txt` places in it (a mail search, a channel's history, a browser tab at the
           service's site; see service_reads), refused before it runs, like a folder, for a
           session that may not read there
- Refused: Edit / Write / NotebookEdit on a file inside a git repository outside the marks, and
           a Bash command that names one as written (see named);
           a Bash `git commit` / `git push` / sending `gh` call (reads pass) whose destination is
           outside the marks
- Destination: a commit lands in its repository. A push or `gh` call lands in the GitHub
           repository it names, judged by the private-document scan (`corpus-scan.py --where`):
           a public repository is outside every area wherever it is cloned, a private one sits
           where its local clone is, and an unknown one is outside
- Several marks allow writing only inside all of them (company > client means inside the client)
- `_exempt` is never refused (the operator's own notes; their commits are scanned by the hooks)
- A handoff folder (`$GUARD_CONFIG_DIR/handoff.txt`) is where a session leaves notes for the next
  one, whatever it read: an Edit / Write there passes when what it writes holds no copy of a private
  document of an area the folder is outside of (`corpus-scan.py --dest-area`, as a send into the
  folder's area is judged), and a commit in its repository passes when every change there lies in a
  handoff folder and passes the same scan. One line per folder; `~` and `$VARIABLE` / `${VARIABLE}`
  expand from the session's environment, and a line naming a variable the session does not have
  gives no folder (so each session gets its own: `~/notes/$TEAM/journal`). Everything else in the
  area stays refused as above
- `_outside` folders are in no area, whatever holds them: reading there marks nothing, and a
  marked session may not write a repository there

What a call sends out -- a tool that sends to a service, a `curl` / `wget` with a body -- is
found by `outgoing.py` (next to this file) and judged like a push by `scanners/destinations/send-scan.py`: its
payload is scanned against the areas its destination (declared in `destinations.txt`) is outside
of, on every machine.

Separately, and on every machine, a Bash command that switches the guards off or around
(skip variables, `--no-verify`, a hooksPath / exempt setting, clearing the marks, sending from a
repository the hooks do not reach) is refused. Taking a repository's own hooksPath away is not
such a command: the machine's hooks cover the repository again.

What the guard judges from is kept the same way: the agent writes nothing in the guard's settings
folder (`$GUARD_CONFIG_DIR`: where the areas are, what is public, what is fine to send, where a
destination sits, what counts as an order), nor removes it, nor writes a session's transcript
(`~/.claude*/projects/**/*.jsonl`), through Edit / Write or the shell. Reading the settings, and
copying them out, pass. The operator may hand some of the settings to the agent
(`agent-writes.txt`, one name per line, `*` for all): a session that has read inside no area,
counting the call itself, writes those.

Both pass on the operator's yes, with no command for the operator to type (`approval`): the agent
shows the very call in a ```guard block and asks, and the operator's next message says yes
(order.py). It passes only for a session that may read where the call acts: a repository or a
folder inside an area, or a setting of `areas/<area>/`, from a session that reads inside that
area. Rewriting the marks or a transcript never passes: the marks keep areas apart, and a
transcript is what the yes is read from.

A message relayed from a session on another machine holds the session it came into, on every
machine (`order.py`, the `>>` lines of `orders.txt`): until the operator types a message of their
own, only Read / Grep / Glob and a question to the operator run. Whoever sits at the other machine
can have such a message written, so nothing in it moves the agent's hands before the operator has
seen it.

A session may hand work to a child of its own (`children/`): the client registers the child's tab,
and the child is held to the places its parent declared, to the areas its parent had read, and to
talking to its parent only. A child that mends a tool, a repository that publishes outside every
area, starts with nothing but its task.

    area-guard.py child add --child TAB --parent TAB [--writes FILE]
    area-guard.py child check --parent TAB [--writes FILE] --text FILE
    area-guard.py marks SESSION

Nothing is printed when a call passes, so nothing lands in the agent's context. A refusal is one
line. Marks are kept in `<marks>/<session_id>.json` (`~/.cache/area-guard/`, or
`<root>/state/guard/marks/` under a platform root), so they outlive compaction.

A script the agent runs from a file is read as the same code written into the command
(script_files): what it writes, reads and sends is judged. Where the words handed to it go is not
known, so a script that writes where its arguments say asks before it writes:

    area-guard.py may-write <session_id> <path>...

It exits 0 when the session may write every path (the same judgement an Edit of the path gets),
and 1 with one line per refused path on stderr. It only answers: it marks nothing and changes
nothing.
"""

from __future__ import annotations

import fnmatch
import functools
import glob
import importlib.util
import itertools
import json
import os
import re
import shlex
import sys
import urllib.parse
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "git-hooks" / "_internal"))
import agent_roots  # noqa: E402
import area_roles  # noqa: E402
import children  # noqa: E402
import code_writes  # noqa: E402
import credentials  # noqa: E402
import commit_options  # noqa: E402
import commit_scope  # noqa: E402
import word_table  # noqa: E402
import force_push  # noqa: E402
import guard_places  # noqa: E402
import monitor_calls  # noqa: E402
import push_options  # noqa: E402
import records  # noqa: E402
import script_arguments  # noqa: E402
import script_files  # noqa: E402
import search_call  # noqa: E402
from path_forms import resolved  # noqa: E402
import orders_edit  # noqa: E402
import service_reads  # noqa: E402
import syntax_checks  # noqa: E402
import ticket_places  # noqa: E402
import work_reads  # noqa: E402
from shell_commands import _tokens as shell_tokens, program_of, with_inner_first  # noqa: E402
from shell_lines import CONTINUES, with_line_breaks  # noqa: E402

CONFIG = guard_places.settings_folder()
AREAS = guard_places.setting("areas.txt")
HANDOFF = guard_places.setting("handoff.txt")
STATE = guard_places.marks_folder()
# The operator's approvals of forced pushes (git-hooks' force_push.py): what lets a push that rewrites
# history through the pre-push hook. Kept like the marks: an agent that wrote it would approve its own push.
GRANTS = force_push.grants_folder()
# The operator's switch: while this file exists the entry guard passes every call. Installing or
# updating the guard leaves it as it is, so switching off holds until the operator removes it.
OFF = guard_places.setting("agent-off")
# The operator's grant: the settings an agent that has read inside no area may write, one name per
# line (a file, a folder, a glob; `*` for all). Never the grant itself, what orders a send, or the
# switch: an agent that wrote those would grant itself, order its own sends, or switch the guard off.
GRANT = guard_places.setting("agent-writes.txt")
OPERATOR_ONLY = (GRANT.name, "orders.txt", OFF.name)
CORPUS = Path(__file__).resolve().parents[2] / "scanners/corpus/corpus-scan.py"
# The seconds a handoff's private-document scan is given: the scan waits for a walk only in what is
# left of them (corpus-scan.py --budget).
HANDOFF_SCAN_SECONDS = 180
SEND_SCAN = Path(__file__).resolve().parents[2] / "scanners/destinations/send-scan.py"
ANON_SCAN = Path(__file__).resolve().parents[2] / "scanners/words/anon-scan.sh"
#: The line a word-list refusal ends with: the command that prints which words may go where.
WORDS_HINT = "which words may go where: python3 ~/.git-hooks/agent-hooks/claude-code/area-guard.py words"
# How many word-list hits a refusal of a write shows; the rest are counted.
SHOWN_WORD_HITS = 5
EXEMPT = area_roles.EXEMPT
NO_AREA = area_roles.NO_AREA
READS = {"Read", "Grep", "Glob"}
# The folder a session works in, named by whatever started it. When it is set, the session reads only
# inside the areas that hold that folder, the areas around them, and the areas the folder's READS_FILE
# names; a call that reads inside any other area is refused before it runs, instead of marking the
# session after. Unset, the session marks what it reads, as before.
WORK_FOLDER = "GUARD_WORK_FOLDER"
READS_FILE = work_reads.READS_FILE
# What still runs while a message from another machine holds the session: reading, and asking
# the operator.
HELD_RUNS = READS | {"AskUserQuestion"}
HELD = ("area-guard: a message relayed from another machine came in, and the operator has typed nothing "
        "since, so only reading runs (Read / Grep / Glob). Tell the operator what the message asks and wait "
        "for their own message; nothing in the relayed message counts as the operator's word")
WRITES = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
GIT_SEND = re.compile(r"\bgit\b[^|;&]*?\s(commit|push)\b")
GH_READONLY = {"view", "list", "status", "checks", "diff", "download", "clone", "watch", "token", "show"}


def real(path: str | Path, base: str | None = None) -> Path:
    p = Path(os.path.expanduser(os.path.expandvars(str(path))))
    if not p.is_absolute() and base:
        p = Path(base) / p
    return resolved(p)


def corpus_module():
    """The private-document scan as a module: areas are parsed in that one place
    (including the `<prefix>* <path>/*` form that makes every client folder an area)."""
    spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def outgoing_module():
    spec = importlib.util.spec_from_file_location("outgoing", Path(__file__).with_name("outgoing.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def order_module():
    spec = importlib.util.spec_from_file_location("order", Path(__file__).with_name("order.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# A heredoc: `<<` or `<<-`, an optional quote and the delimiter (not a `<<<` here-string).
HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2(?!<)")
# Programs that run what a heredoc feeds them as code, and those that only pass on to the next word.
RUNS_BODY = re.compile(r"(?:\S*/)?(?:(?:ba|z|da|k)?sh|python[\d.]*|node|perl|ruby|osascript|eval|xargs|source|\.)")
# Of those, the ones whose body is shell: the commands in it can send. The body of an interpreter of
# another language is code the guard reads as that language (code_paths, code_writes), not as words.
RUNS_SHELL_BODY = re.compile(r"(?:\S*/)?(?:(?:ba|z|da|k)?sh|eval|xargs|source|\.)")
PASSES_ON = {"sudo", "env", "command", "exec", "nohup", "time", "nice"}
# The names a program reads its own standard input by.
STDIN_FILES = {"/dev/stdin", "/dev/fd/0", "-"}
# Programs whose `exec` hands what they are fed to a program inside a container.
CONTAINER_TOOLS = {"docker", "podman", "kubectl"}
# A `cat` inside a command or process substitution, up to where its heredoc opens.
SUBSTITUTED_CAT = re.compile(r"(?:\$\(|<\()\s*(?:\S*/)?cat\b[^()`;&|\n]*$")
# A word ahead of a substitution, cut at what ends a command or redirects and at the quote around it.
OUTER_WORD = re.compile(r"""[^\s;&|()<>"\\]+""")
# Stands for a heredoc's opening while the words of its command are read.
OPENING_MARK = "__GUARD_HEREDOC__"
# The time a crontab line begins with: five fields, or one `@reboot` and its kind.
CRON_FIELD = r"(?:\*|\d+|[A-Za-z]{3})(?:[-/,](?:\*|\d+|[A-Za-z]{3}))*"
CRON_TIME = re.compile(rf"(?m)^[ \t]*(?:@[A-Za-z]+|(?:{CRON_FIELD}[ \t]+){{4}}{CRON_FIELD})[ \t]+")


class Heredoc(NamedTuple):
    """A heredoc of a command line, and who runs its body."""

    opening_start: int
    opening_end: int
    line_end: int
    body_end: int
    program: str    # the program it feeds; `sh` when `runner` runs the body as shell
    runner: str     # what runs the body as shell though the program fed is not named one, or ""
    runs_at: int    # for a runner, where the body is read as run: its opening, or the word ahead of `$(cat`


def marked_command(line: str) -> list[str] | None:
    """The other words of the command that holds the word OPENING_MARK in `line` (a command with its
    earlier heredoc bodies taken out). None when the mark is no word there: inside quotes or a
    comment, or in a line that cannot be split."""
    try:
        for words, _, _, _ in split_steps(line):
            if OPENING_MARK in words:
                return [word for word in words if word != OPENING_MARK]
    except ValueError:
        pass
    return None


def crontab_reads_stdin(args: list[str]) -> bool:
    """Whether crontab is handed no file but its standard input (`-`, or no file at all)."""
    files, takes_user = [], False
    for word in args:
        if takes_user:
            takes_user = False
        elif word == "-u":
            takes_user = True
        elif word == "-" or not word.startswith("-"):
            files.append(word)
    return files in ([], ["-"])


def xargs_place(words: list[str]) -> int | None:
    """Where `xargs` stands as the program of a command, past what runs it, or None."""
    return next((at for at, word in enumerate(words)
                 if os.path.basename(word) == "xargs" and not program_of(words[:at + 1])[0]), None)


def fed_program(words: list[str], ahead: str) -> str:
    """The program a heredoc feeds: the one of the command that holds its opening (`words`), past
    what runs it (`sudo -u root`, `timeout 5`: program_of). `xargs` is that program itself: what it
    is fed are the words of the command it runs. Where the words tell no program (none could be
    split off, or `eval` hands them on), it is the first word after the last break in `ahead` (the
    line up to the opening) that is no assignment and passes nothing on."""
    if (at := xargs_place(words)) is not None:
        return words[at]
    if program := program_of(words)[0]:
        return program[0]
    segment = re.split(r"[;&|(\n]", ahead)[-1].split()
    return next((word for word in segment if "=" not in word and word not in PASSES_ON), "")


def stdin_runner(words: list[str]) -> str:
    """The program of a command that runs what it is fed as shell though it is not named a shell
    (`source /dev/stdin`, `at`, `crontab -`, `xargs sh -c`, `docker exec ... sh`), or ""."""
    names = [os.path.basename(word) for word in words]
    if (at := xargs_place(words)) is not None:
        shell = next((i for i in range(at + 1, len(names)) if SHELL_CODE.fullmatch(names[i])), len(names))
        return names[at] if any(re.fullmatch(r"-[A-Za-z]*c", word) for word in words[shell + 1:]) else ""
    program = program_of(words)[0]
    if not program:
        return ""
    tool, args = os.path.basename(program[0]), program[1:]
    if tool in ("source", "."):
        files = args[1:] if args[:1] == ["--"] else args
        runs = bool(files) and files[0] in STDIN_FILES
    elif tool == "crontab":
        runs = crontab_reads_stdin(args)
    elif tool in CONTAINER_TOOLS:
        runs = "exec" in args and any(SHELL_CODE.fullmatch(os.path.basename(word))
                                      for word in args[args.index("exec") + 1:])
    else:
        runs = tool in ("at", "batch")
    return tool if runs else ""


def substitution_runner(before: str) -> int | None:
    """Where in `before` (a command up to a heredoc's opening) the word stands that runs what a
    substituted `cat` writes: `eval "$(cat`, `source <(cat`, `bash -c "$(cat`. None otherwise."""
    cat = SUBSTITUTED_CAT.search(before)
    if not cat:
        return None
    words = list(OUTER_WORD.finditer(before[:cat.start()]))
    if words and words[-1].group() == "--":
        words.pop()
    if words and words[-1].group() in RUNS_SHELL:
        return words[-1].start()
    while words and words[-1].group().startswith("-"):
        words.pop()
    return words[-1].start() if words and SHELL_CODE.fullmatch(os.path.basename(words[-1].group())) else None


def read_heredocs(command: str) -> Iterator[Heredoc]:
    """Each heredoc of the command as a Heredoc, in order. Who runs a body is told here alone. A `<<`
    in a quote or a comment opens none: the lines after it are code (opens_outside_quotes)."""
    pos = search_from = 0
    outside: list[str] = []     # the command before `pos`, its heredoc bodies taken out
    while (m := HEREDOC.search(command, search_from)):
        if not opens_outside_quotes("".join(outside) + command[pos:m.start()]):
            search_from = m.end()
            continue
        line_end = command.find("\n", m.end())
        if line_end < 0:
            return
        tabs = r"\t*" if m.group(1) else ""
        end = re.compile(rf"^{tabs}{re.escape(m.group(3))}[ \t]*$", re.M).search(command, line_end + 1)
        body_end = end.start() if end else len(command)
        before = "".join(outside)
        word_at = substitution_runner(command[pos:m.start()])
        # code is written ahead of that word only where a word of the line can stand
        if word_at is not None and marked_command(f"{before}{command[pos:pos + word_at]} {OPENING_MARK}") is not None:
            program, runner, runs_at = "sh", "cat", pos + word_at
        else:
            line = f"{before}{command[pos:m.start()]} {OPENING_MARK} {command[m.end():line_end]}"
            words = marked_command(line) or []
            runner, runs_at = stdin_runner(words), m.start()
            program = "sh" if runner else fed_program(words, command[:m.start()])
        yield Heredoc(m.start(), m.end(), line_end, body_end, program, runner, runs_at)
        outside.append(command[pos:line_end + 1])
        pos = search_from = body_end


def heredocs(command: str) -> Iterator[tuple[int, int, str]]:
    """Each heredoc of the command, in order: (where the line that opens it ends, where its body
    ends, the program it feeds, or `sh` when another runs the body as shell: read_heredocs)."""
    for found in read_heredocs(command):
        yield found.line_end, found.body_end, found.program


def body_of(command: str, found: Heredoc) -> str:
    """A heredoc's body as what reads it takes it: a crontab's lines without the times they begin with."""
    body = command[found.line_end + 1:found.body_end]
    return CRON_TIME.sub("", body) if found.runner == "crontab" else body


def strip_heredocs(command: str, *, shell_only: bool = False) -> str:
    """The command without the bodies of its heredocs, unless the program they feed runs them as
    code (a shell, python, ...; with `shell_only`, a shell). A commit message or a file's text written
    through a heredoc is not the command's own words: read as words, `-n` in a message was a
    `git commit -n`."""
    runs = RUNS_SHELL_BODY if shell_only else RUNS_BODY
    out, pos = [], 0
    for line_end, body_end, program in heredocs(command):
        out.append(command[pos:body_end] if runs.fullmatch(program) else command[pos:line_end + 1])
        pos = body_end
    out.append(command[pos:])
    return "".join(out)


def shell_words(command: str, *, shell_only: bool = False) -> list[str]:
    """The command's words, split in one place for every judgement (outgoing.shell_words):
    a `;` glued to a word is still a break, and a heredoc's body is not words of the command
    unless the program it feeds runs it (strip_heredocs; `shell_only`: unless it is a shell).
    Falls back to plain spaces on an unclosed quote."""
    return list(split_words(command, shell_only))


@functools.lru_cache(maxsize=None)
def split_words(command: str, shell_only: bool = False) -> tuple[str, ...]:
    """shell_words, split once a call of the hook for each command line. A line shlex cannot split
    is read as read_steps reads it, each control operator a word of its own."""
    stripped = strip_heredocs(command, shell_only=shell_only)
    try:
        return tuple(outgoing_module().shell_words(stripped))
    except ValueError:
        return tuple(word for words, _, _, ended_by in read_steps(stripped, written=command)
                     for word in [*words, *([ended_by] if ended_by else [])])


def service_areas(tool: str, args: dict, cwd: str, tabs: dict) -> tuple[set[str], list[str]]:
    """The areas a call to a service reads inside, by the lines the areas keep in `reads.txt`
    (service_reads): a reading MCP call, any call to a browser tab at the site, a curl with no body,
    an rclone that takes files from a remote. A call that sends or drafts reads nothing there; its
    send is judged apart. A call that a list of Drive files (`fileId=@meetings`) cannot be checked
    against reads inside the line's area; the second value says why, one line each, for the refusal."""
    corpus = corpus_module()
    try:
        areas = corpus.load_areas(AREAS)
        lines = service_reads.list_files.located(corpus.kept_reads(areas), corpus.kept_lines("reads.txt", areas))
    except Exception:  # noqa: BLE001 — a broken checkout must not stop the agent, as in load_areas
        return set(), []
    if not lines:
        return set(), []
    out = outgoing_module()
    lists = service_reads.drive_lists.DriveLists()
    found: set[str] = set()
    if tool == "Bash":
        found = {area for send in out.sends(tool, args, cwd, SEND_SCAN, tabs) if send.reading
                 for area in service_reads.rules.areas_read(lines, send.dest, send.arguments, lists)}
    else:
        destination = out.destination_of(tool, args, tabs)
        if destination.startswith("browser:") or (tool.startswith("mcp__") and out.reads_only(tool, args)):
            found = service_reads.rules.areas_read(lines, destination, args, lists)
    return found, lists.unverified


def load_areas() -> list[tuple[str, Path]]:
    """(name, real path), longest path first so the innermost area wins. Empty when unreadable."""
    if not AREAS.is_file():
        return []
    try:
        areas = corpus_module().load_areas(AREAS)
    except Exception:  # noqa: BLE001 — a broken checkout must not stop the agent; the push-time scan still refuses
        return []
    out = [(name, real(root)) for name, roots in areas.items() for root in roots]
    return sorted(out, key=lambda a: len(str(a[1])), reverse=True)


@functools.cache
def load_carries() -> dict[str, list[str]]:
    """area -> the names (or globs over names) of the areas whose text a repository inside it may
    hold (the `_carries` lines, read where the scan reads them). Empty when the file cannot be
    read: nothing is carried on a guess."""
    try:
        module = corpus_module()
        return module.load_carries(module.load_areas(AREAS), AREAS)
    except Exception:  # noqa: BLE001 — a broken line refuses the commit in the scan; here it carries nothing
        return {}


def area_of(path: Path, areas) -> str | None:
    for name, root in areas:
        if path == root or root in path.parents:
            return None if name == NO_AREA else name
    return None


def inside(path: Path, name: str, areas) -> bool:
    """A root of name holds path, and no `_outside` folder inside that root holds it too."""
    held = [(n, r) for n, r in areas if path == r or r in path.parents]
    cut = max((len(r.parts) for n, r in held if n == NO_AREA), default=0)
    return any(n == name and len(r.parts) > cut for n, r in held)


def repo_root(path: Path) -> Path | None:
    d = path if path.is_dir() else path.parent
    while not d.exists() and d != d.parent:
        d = d.parent
    import subprocess   # loaded where it is used, here and below: most calls ask git nothing
    r = subprocess.run(["git", "-C", str(d), "rev-parse", "--show-toplevel"],
                       capture_output=True, text=True)
    return real(r.stdout.strip()) if r.returncode == 0 else None


#: `$(cd "$(mktemp -d)" && pwd)`, with or without `-P` and the inner quotes: a longer way to name the
#: folder mktemp has just made.
CD_MKTEMP = re.compile(r"""\$\(\s*cd\s+(?:-P\s+)?("?)(\$\(\s*mktemp\b[^()`$;&|]*\))\1\s*&&\s*pwd(?:\s+-P)?\s*\)""")


def plain_mktemp(text: str) -> str:
    """`text` with each way of naming a folder `mktemp` has just made written as `$(mktemp …)`, so
    every reading of a fresh folder takes the same forms."""
    return CD_MKTEMP.sub(r"\2", text)


#: A variable set to a folder mktemp makes, at the head of a command: `T="$(mktemp -d)"`.
FRESH_VARIABLE = re.compile(r"""(?:^|(?<=[;&|\n]))\s*(?:export\s+|local\s+)?([A-Za-z_][A-Za-z0-9_]*)=(["']?)\$\(\s*(mktemp\b[^()`$"';&|]*)\)\2(?=[\s;&|]|$)""")
#: `HOME` set from such a folder: `export HOME="$(mktemp -d)/home"`, `export HOME="${T}/home"`.
FRESH_HOME = re.compile(r"""(?:^|(?<=[;&|\n]))\s*(?:export\s+)?HOME=(["']?)(?:\$\(\s*(mktemp\b[^()`$"';&|]*)\)|\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?)([^\s"';&|$`]*)\1(?=[\s;&|]|$)""")
#: A command that runs what it reads, or starts a program with a home of its own choosing: after one
#: of these anywhere in the command, HOME may be back on the real home without the word HOME written.
HOME_RESETS = re.compile(
    r"(?:^|[;&|\n(){`!]|\b(?:then|do|else|elif|time)\b)\s*"
    r"(?:\.|source|eval|sudo|su|doas|runuser|login|exec\s+-[a-z]*c)(?=\s|$)"
    r"|\benv\b(?:\s+(?:-[a-zA-Z]*[iu]|-|--ignore-environment|--unset)(?=[\s=]|$))", re.M)
#: A name built from a variable where a builtin sets one: `export "${a}${b}=…"`, `read "$v"`.
BUILT_NAME = re.compile(r"\b(?:export|declare|typeset|readonly|local|read|printf\s+-v|mapfile|readarray)\b[^;&|\n]*?\s[\"']?[$`]")


def spell_home(command: str) -> str:
    """The command with ~/, $HOME and ${HOME} written out as the home folder. Where the command, at
    its top level, sets HOME to a folder `mktemp -d` makes (a test's throwaway home), what follows the
    setting is spelled with that folder instead, but only while nothing in the command can put HOME
    back without saying so (`_holds_fresh_home`): otherwise the real home is read throughout."""
    home = str(Path.home())

    def spelled(text: str, folder: str) -> str:
        text = text.replace("${HOME}", folder).replace("$HOME", folder)
        return re.sub(r"(?<![\w/])~(?=/)", folder, text)

    plain = plain_mktemp(command)
    m = FRESH_HOME.search(plain)
    if m is None or _nesting(plain[:m.start()]) != 0 or not _holds_fresh_home(plain, m):
        return spelled(command, home)
    if m.group(2) is not None:
        folder = fresh_folder(f"$({m.group(2)})")
    else:
        # A variable that holds a fresh folder, set so once at the top level before.
        sets = [v for v in FRESH_VARIABLE.finditer(plain[:m.start()]) if v.group(1) == m.group(3)]
        fresh = sets[0] if len(sets) == 1 and _nesting(plain[:sets[0].start()]) == 0 else None
        folder = fresh_folder(f"$({fresh.group(3)})") if fresh else None
    if folder is None:
        return spelled(command, home)
    return spelled(plain[:m.end()], home) + spelled(plain[m.end():], folder + m.group(4))


def _holds_fresh_home(command: str, setting: re.Match) -> bool:
    """Whether HOME, once the command sets it to a fresh folder, stays that folder to the end. Read over
    the whole command with its comments left out and its quotes and backslashes taken away (so `H\\OME`
    is HOME): the bare word HOME is written at the setting only (no `unset HOME`, `read HOME`,
    `env -u HOME`, or a function that sets it); no command runs what it reads or picks a home
    (`HOME_RESETS`); no builtin sets a name it builds from a variable; the path added after the
    folder has no `..`; and a variable the setting reads is written as a name at its own setting
    only (no `T+=…`, `read T`)."""
    if ".." in setting.group(4):
        return False
    code = _without_comments(command)
    if HOME_RESETS.search(code) or BUILT_NAME.search(code):
        return False
    plain = re.sub(r"[\\'\"]", "", code)
    names = ["HOME"] + ([setting.group(3)] if setting.group(3) else [])
    return all(len(re.findall(rf"(?<![$\w{{]){re.escape(name)}\b", plain)) == 1 for name in names)


def _without_comments(text: str) -> str:
    """`text` with each shell comment (a `#` that starts a word outside quotes, to the end of its
    line) left out."""
    out, quote, i = [], None, 0
    while i < len(text):
        char = text[i]
        if char == "\\" and quote != "'":
            out.append(text[i:i + 2])
            i += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and (i == 0 or text[i - 1] in " \t\n;&|()"):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        out.append(char)
        i += 1
    return "".join(out)


def _nesting(text: str) -> int:
    """How many subshells, substitutions and groups are open at the end of `text`, quotes left out."""
    depth, quote = 0, None
    for char in text:
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in "({":
            depth += 1
        elif char in ")}":
            depth = max(0, depth - 1)
    return depth


GLOB = re.compile(r"[*?\[]")
# A brace the shell expands (one with no brace inside it, so the innermost first), a range in one
# (`1..3`, `a..c`, with a step), and how many words a word may stand for before the rest is left.
BRACE = re.compile(r"\{([^{}]*)\}")
BRACE_RANGE = re.compile(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?|([A-Za-z])\.\.([A-Za-z])")
BRACE_LIMIT = 256


def brace_expanded(word: str) -> list[str]:
    """The words a word stands for once the shell expands its braces (`a/{b,c}.txt` is `a/b.txt` and
    `a/c.txt`, `{1..3}` is 1 2 3), or the word itself when it has none. Past BRACE_LIMIT words, the
    rest stay as they are spelled."""
    done: list[str] = []
    waiting = [word]
    while waiting and len(done) + len(waiting) < BRACE_LIMIT:
        current = waiting.pop(0)
        found = next((m for m in BRACE.finditer(current)
                      if "," in m.group(1) or BRACE_RANGE.fullmatch(m.group(1))), None)
        if found is None:
            done.append(current)
            continue
        inside = found.group(1)
        if span := BRACE_RANGE.fullmatch(inside):
            if span.group(4):
                first, last = ord(span.group(4)), ord(span.group(5))
                items = [chr(c) for c in range(first, last + (1 if last >= first else -1), 1 if last >= first else -1)]
            else:
                first, last = int(span.group(1)), int(span.group(2))
                step = abs(int(span.group(3) or 1)) or 1
                items = [str(n) for n in range(first, last + (1 if last >= first else -1), step if last >= first else -step)]
        else:
            items = inside.split(",")
        waiting += [current[:found.start()] + item + current[found.end():] for item in items]
    return done + waiting


# Where a path begins when a stretch of a command names it by itself: at the start of the stretch,
# or after what joins it to an option, a variable, a remote or an upload (`--file=/a`, `A=/a:/b`,
# `host:/a`, `-d @/a`), a short flag (`-C/a`), a file mode (`</a`) or `file://`.
STANDS = re.compile(r"(?:^|[=:,@]|^-\w|^[<>|+]+|^file://)(?=/)")


def standing(stretch: str) -> list[str]:
    """The paths a stretch of a command names standing by themselves (STANDS), home already written
    out (spell_home). Each is given twice: as far as the stretch runs (a path may hold spaces) and as
    far as its first word, cut at a list separator. A path further inside -- after other words, in the
    middle of a sentence -- is text: nothing opens it, so it is not a name."""
    stretch = stretch.strip()
    if "/" not in stretch:
        return []
    head = stretch.split(None, 1)[0]
    found = []
    for m in STANDS.finditer(head):
        found += [stretch[m.end():], re.split(r"[:,]", head[m.end():], maxsplit=1)[0]]
    return found


# A string literal of inline code, whatever the language: one in triple quotes or backticks may run
# over lines, one in single or double quotes ends on its line (so an apostrophe in a comment does not
# pair with a quote lines below).
STRING = re.compile(r"""(\"{3}|'{3})((?:\\.|(?!\1).)*)\1|(["'])((?:\\.|(?!\3)[^\n])*)\3|`((?:\\.|[^`])*)`""", re.S)
CODE_BREAK = re.compile(r"[\s()\[\]{},;]+")


# A call that joins its arguments into one path, the opening parenthesis included.
PATH_JOINS = re.compile(r"(?:\bos\.path\.join|\bposixpath\.join|\bPure(?:Posix)?Path|\bPath|\.joinpath"
                        r"|\bpath\.(?:join|resolve)|\bFile\.join)\s*\(")
# What code says the home folder with, whatever the language: Python's `Path.home()`, `expanduser("~")`
# and `HOME` from the environment, Node's `os.homedir()` and `process.env.HOME`, Ruby's `Dir.home` and
# `ENV["HOME"]`, Perl's `$ENV{HOME}`. A path glued to it (`Path.home() / "a"`, `HOME + "/a"`,
# `os.path.join(Path.home(), "a")`) is a path under the home folder.
# A name imported out of its module (`from os import environ`, `const {homedir} = require("os")`) says
# it as well, so the module before it is optional, and a call wrapped in `str(...)` is the same folder.
HOME_SAID = re.compile(r"""(?P<wrap>\b(?:str|String|os\.fspath)\(\s*)?"""
                       r"""(?:\b(?:pathlib\.)?Path\.home\(\s*\)"""
                       r"""|\b(?:(?:os\.path|posixpath)\.)?expanduser\(\s*(?P<q1>['"])~(?P=q1)\s*\)"""
                       r"""|\b(?:pathlib\.)?Path\(\s*(?P<q2>['"])~(?P=q2)\s*\)\.expanduser\(\s*\)"""
                       r"""|\b(?:os\.)?environ\[\s*(?P<q3>['"])HOME(?P=q3)\s*\]"""
                       r"""|\b(?:os\.)?environ\.get\(\s*(?P<q4>['"])HOME(?P=q4)\s*\)"""
                       r"""|\b(?:os\.)?getenv\(\s*(?P<q5>['"])HOME(?P=q5)\s*\)|\bhomedir\(\s*\)|\bprocess\.env\.HOME\b"""
                       r"""|\bDir\.home\b|\bENV\[\s*(?P<q6>['"])HOME(?P=q6)\s*\]|\$ENV\{HOME\})"""
                       r"""(?(wrap)\s*\))""")
# A word that tells code speaks of the home folder in a way the spellings above may miss (an f-string,
# a name it was given): a path in such code that lies under a folder of the home folder is that path.
HOME_HINT = re.compile(r"home|HOME|homedir|expanduser")
# A run of path pieces inside a string, after its start, a `}` or a separator: at least two pieces.
PATH_PIECES = re.compile(r"""(?:^|(?<=[}\s=:'"]))/?([A-Za-z0-9_.][A-Za-z0-9_.\-]*(?:/[A-Za-z0-9_.\-]+)+)""")
# What glues a piece onto a path: `/` (pathlib), `+` and `.` (strings), and a `joinpath` call.
GLUE = re.compile(r"\s*[/+.]\s*")
JOINPATH = re.compile(r"\s*\.joinpath\s*\(")
# What tells a string is a template filled in when the code runs: `{name}` in an f-string or a
# format string, `%s` and its kind.
TEMPLATE = re.compile(r"\{[^{}]*\}|%[-+ #0-9.]*[sdrif]")


def _closing(code: str, opening: int) -> int:
    """Where the parenthesis opened at `opening` closes (strings skipped), or -1."""
    depth, pos = 0, opening
    while pos < len(code):
        m = STRING.match(code, pos)
        if m:
            pos = m.end()
            continue
        if code[pos] in "([{":
            depth += 1
        elif code[pos] in ")]}":
            depth -= 1
            if depth == 0:
                return pos
        pos += 1
    return -1


def _joins(code: str) -> tuple[list[str], list[tuple[int, int]]]:
    """The calls of `code` that join their arguments into a path (PATH_JOINS), and the paths glued
    onto the home folder (HOME_SAID): (the paths that can be told, the stretches of code their
    pieces take). A call whose arguments are all strings, or the home folder and strings, names the
    path they join into; one with a variable among them names a path this line cannot know. A path
    glued onto the home folder is told as far as its pieces are strings: `Path.home() / "a" /
    f"{x}.json"` names the folder `~/a` the code works in."""
    told, spans = [], []
    home = str(Path.home())
    for m in PATH_JOINS.finditer(code):
        end = _closing(code, m.end() - 1)
        if end < 0:
            continue
        spans.append((m.end(), end))
        pieces = [piece.strip() for piece in code[m.end():end].split(",") if piece.strip()]
        at_home = bool(pieces) and bool(HOME_SAID.fullmatch(pieces[0]))
        parts = _string_pieces(pieces[at_home:])
        if parts and not m.group(0).startswith(".joinpath"):
            told.append(os.path.join(home, *(p.strip("/") for p in parts)) if at_home else os.path.join(*parts))
    for pos in _home_ends(code):
        parts = []
        while True:
            if joined := JOINPATH.match(code, pos):
                end = _closing(code, joined.end() - 1)
                pieces = [piece.strip() for piece in code[joined.end():end].split(",") if piece.strip()] \
                    if end >= 0 else []
                more = _string_pieces(pieces)
                if not more:
                    break
                spans.append((joined.end(), end))
                pos = end + 1
            elif (glue := GLUE.match(code, pos)) and (piece := STRING.match(code, glue.end())):
                more = _string_pieces([piece.group(0)])
                if not more:
                    break
                spans.append((glue.end(), piece.end()))
                pos = piece.end()
            else:
                break
            parts += [part.strip("/") for part in more]
        if parts:
            told.append(os.path.join(home, *parts))
    return told, spans


def _home_ends(code: str) -> list[int]:
    """Where each saying of the home folder in `code` ends: a spelling of HOME_SAID, or a name one of
    them was given (`h = Path.home()` and later `h / "a"`)."""
    ends = [m.end() for m in HOME_SAID.finditer(code)]
    given = {m.group(1) for m in re.finditer(rf"\b([A-Za-z_]\w*)\s*=\s*(?:{HOME_SAID.pattern})", code)}
    for name in given:
        ends += [m.end() for m in re.finditer(rf"(?<![\w.]){re.escape(name)}\b(?!\s*[(=])", code)]
    return sorted(ends)


def _string_pieces(pieces: list[str]) -> list[str]:
    """The text of each piece when every one is a plain string on one line (no template filled in
    as the code runs), else []."""
    strings = [STRING.fullmatch(piece) for piece in pieces]
    if not pieces or not all(strings):
        return []
    parts = [next(g for g in (s.group(2), s.group(4), s.group(5)) if g is not None) for s in strings]
    return [] if any("\n" in part or TEMPLATE.search(part) for part in parts) else parts


def _alone(code: str, m: re.Match) -> bool:
    """Whether a string literal stands for a whole path: not one piece glued to another (`H + 'x'`,
    `base / 'x'`, `'%s/x' % H`), not a template filled in when the code runs (an f-string, `{}`)."""
    prefix = re.search(r"[A-Za-z]*$", code[:m.start()]).group(0).lower()
    body = next(g for g in (m.group(2), m.group(4), m.group(5)) if g is not None)
    if "f" in prefix or TEMPLATE.search(body):
        return False
    before, after = code[:m.start() - len(prefix)].rstrip(), code[m.end():].lstrip()
    return not (before.endswith(("+", "/")) or after.startswith(("+", "/", "%")))


def literals(code: str):
    """Inline code as the stretches that can name a file: (text, whether it is a whole string).
    A string literal on one line is one stretch, whole -- unless it is a piece of a path the code
    puts together (`H + 'todo.md'`, `os.path.join(H, 'todo.md')`, an f-string): then it is text,
    since the path it ends up in is not the string. A join of strings alone is given as the path it
    makes. One that runs over lines gives a stretch per line, and the code outside the strings gives
    its words. What is quoted inside a string -- a `name` in a sentence -- is part of that string,
    not a string of the code."""
    told, spans = _joins(code)
    yield from ((path, True) for path in told)
    pos = 0
    for m in STRING.finditer(code):
        yield from ((word, False) for word in CODE_BREAK.split(code[pos:m.start()]) if word)
        body = next(g for g in (m.group(2), m.group(4), m.group(5)) if g is not None)
        if "\n" in body:
            yield from ((line, False) for line in body.splitlines())
        else:
            joined = any(start <= m.start() and m.end() <= end for start, end in spans)
            yield body, not joined and _alone(code, m)
        pos = m.end()
    yield from ((word, False) for word in CODE_BREAK.split(code[pos:]) if word)


def glued(token: str) -> list[str]:
    """Control operators the lexer hands over as one token (`);` `)&&`), one by one."""
    out, rest = [], token
    while rest:
        op = next((o for o in ("&&", "||", ";;", "|&") if rest.startswith(o)), rest[0])
        out.append(op)
        rest = rest[len(op):]
    return out


class CaseLabels:
    """Where the labels of a `case` statement stand as a command line is stepped, so that the `)` that
    ends a label (and the `(` that may open it) is no subshell closing or opening: `(cd d; case $x in
    a) rm f ;; esac)` runs `rm f` in `d`."""

    def __init__(self) -> None:
        self._depth = 0
        self._expecting = False

    def step(self, words: list[str], ended_by: str) -> str:
        """What ends the command `words`: `ended_by`, or `;` when it ends a label."""
        lead = list(words)
        while lead and lead[0] in KEYWORDS:
            lead = lead[1:]
        if lead[:1] == ["case"] and "in" in lead:
            self._depth += 1
            self._expecting = True
        elif lead[:1] == ["esac"]:
            self._depth = max(self._depth - 1, 0)
            self._expecting = False
        if self._expecting and ended_by == ")":
            self._expecting = False
            return ";"
        if self._expecting and ended_by == "(" and (not words or words[-1] == "in"):
            return ";"
        if self._depth and ended_by in (";;", ";&", ";;&"):
            self._expecting = True
        return ended_by


def distinct(found: list) -> tuple:
    """Each thing found once, in the order it was first found: a line written once more ahead of what
    holds it, or a script reached by several ways, names the same thing again."""
    return tuple({repr(item): item for item in found}.values())


@functools.lru_cache(maxsize=256)
def in_run_order(command: str) -> str:
    """The command with what runs inside its words written ahead of them (shell_commands), for the
    readers here, which take quoted text as one word: what it writes, sends and switches off."""
    return with_inner_first(command)


def program_words(words: list[str]) -> tuple[list[str], list[str], list[list[str]]]:
    """(the words of a command from its program on, the command lines its leading words hand on to
    run, the commands they hand on as words), as the shell reads them (shell_commands.program_of):
    past keywords, assignments and every program that runs the words after it (`sudo -u root`,
    `timeout 5`, `ionice -c3`, `xargs`, ...). `eval`, `trap`, `env -S` and `watch` hand on a command
    line, `find -exec` the words up to its `;`. The program's words are the ones of `words`, as the
    readers here hold them."""
    program, lines, nested = program_of(list(words))
    at = next((i for i in range(len(words) + 1) if list(words[i:]) == list(program[:len(words) - i])), len(words))
    return list(words[at:]), list(lines), [list(inner) for inner in nested]


#: A command of a line as stepped_commands gives it: (words, redirections, here-string, the operator
#: that ends it).
Step = tuple[list[str], list[tuple[str, str]], str | None, str]


@functools.lru_cache(maxsize=None)
def line_tokens(line: str) -> tuple[str, ...]:
    """The tokens of a command line, split once a call of the hook however many judgements read it.
    Raises ValueError on an unclosed quote."""
    lexer = shlex.shlex(with_line_breaks(line), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""      # with_line_breaks left the comments out: a `#` inside a word (`$#`) is no comment
    return tuple(lexer)


# A word that, with the `(` after it, opens the list an array is set to (`F=(a b)`, `F+=(c)`).
ARRAY_SET = re.compile(r"[A-Za-z_]\w*\+?=")


def lists_joined(tokens: list[tuple]) -> list[tuple]:
    """The tokens of the reader of shell_commands, the list an array is set to joined to its
    assignment as one word: its elements run nothing."""
    out: list[tuple] = []
    listing = False
    for token in tokens:
        if listing:
            if token == ("control", ")"):
                listing = False
                out[-1] = ("word", f"{out[-1][1]})")
            elif token[0] == "word":
                out[-1] = ("word", f"{out[-1][1]} {token[1]}")
        elif token == ("control", "(") and out and out[-1][0] == "word" and ARRAY_SET.fullmatch(out[-1][1]):
            listing = True
            out[-1] = ("word", f"{out[-1][1]}(")
        else:
            out.append(token)
    return out


def reread_tokens(line: str) -> list[str]:
    """The tokens of a line shlex cannot split, read by the reader of shell_commands, which reads
    the quotes as the shell does (`$'don\\'t'`, a quote inside `"$( ... )"`), given as line_tokens
    gives them: what runs inside a word stands ahead of the command that holds it, a heredoc's body
    is words of the line that opens it, cut at blanks, and an array's list is one word with its
    assignment (lists_joined). Raises ValueError where that reader cannot read the line either."""
    out: list[str] = []
    bodies: list[list] = []
    waits = True        # a line break here ends no command
    for token in lists_joined(shell_tokens(with_inner_first(line))):
        kind = token[0]
        if kind == "inner":
            continue
        if kind == "word":
            out.append(str(token[1]))
        elif kind == "heredoc":
            out.append("")      # where the delimiter stood
            bodies.append(token[1])
        elif kind != "break":
            out.append("<<" if token[1] == "<<-" else token[1])
        else:
            for body in bodies:
                out += (body[0] or "").split()
            if bodies or not waits:
                out.append(";")
            bodies = []
        waits = kind == "break" or (kind == "control" and token[1][-1] in CONTINUES)
    return out


def stepped_commands(line: str):
    """The simple commands of a command line whose heredoc bodies are taken out, in order:
    (its words, its redirections as (operator, word), its here-string or None, the control operator
    that ends it, "" for the last). `2>&1` names no file and is left out. Raises ValueError on an
    unclosed quote, as `shlex.split` does. A line break that ends a command is a `;`."""
    yield from steps_of(line_tokens(line), line)


#: The words that open a process substitution, an argument of the command it stands in.
PROCESS_SUBSTITUTIONS = ("<(", ">(")


def quotes_a_bracket(line: str) -> bool:
    """Whether a word of the line, once its quotes and backslashes are taken away, reads as a bracket
    or an operator that opens one (`'<('`, `\\(`, `")"`): tokens that have lost their quoting cannot
    tell it from the shell's own. True also where the line cannot be read."""
    try:
        tokens = shell_tokens(line)
    except ValueError:
        return True
    return any(token[0] == "word" and re.search(r"[()]", token[1]) and re.fullmatch(r"[;&|()<>]+", token[1])
               for token in tokens)


def substitutions_aside(tokens: Iterable[str], line: str) -> list[str]:
    """The tokens of a command line with each process substitution set ahead of the command it stands
    in, as a subshell of its own. The word that opens it stays among that command's words, and what
    follows its `)` is that command's words too, not a command. A line that opens one and holds a
    `case`, whose labels end in `)`, or quotes a bracket (quotes_a_bracket) is left as it stands."""
    tokens = list(tokens)
    if not set(PROCESS_SUBSTITUTIONS) & set(tokens) or "case" in tokens or quotes_a_bracket(line):
        return tokens
    breaks = outgoing_module().SHELL_BREAK
    rest = iter([piece for token in tokens
                 for piece in (glued(token) if token and set(token) <= set(";&|()") else [token])])

    def read(inside: bool) -> list[str]:
        """The tokens up to the end of the line, or with `inside` up to the `)` of this substitution."""
        done: list[str] = []
        command: list[str] = []
        depth = 0
        for token in rest:
            if token in PROCESS_SUBSTITUTIONS:
                done += ["(", *read(True), ")"]
                command.append(token)
            elif token in breaks or (token and set(token) <= set(";&|()")):
                if inside and token == ")" and not depth:
                    break
                depth += (token == "(") - (token == ")")
                done += [*command, token]
                command = []
            else:
                command.append(token)
        return done + command

    return read(False)


def steps_of(tokens: Iterable[str], line: str) -> Iterator[Step]:
    """The tokens of `line` as the commands stepped_commands gives."""
    breaks = outgoing_module().SHELL_BREAK
    words: list[str] = []
    redirects: list[tuple[str, str]] = []
    here = operator = None
    labels = CaseLabels()
    for token in substitutions_aside(tokens, line):
        if operator is not None:
            if operator == "<<<":
                here = token
            elif not operator.endswith("&"):
                redirects.append((operator, token))
            operator = None
        elif token in breaks or (token and set(token) <= set(";&|()")):
            for ended_by in glued(token):
                yield words, redirects, here, labels.step(words, ended_by)
                words, redirects, here = [], [], None
        elif token and set(token) <= set("<>&|") and set(token) & set("<>"):
            if words and words[-1].isdigit():   # the fd of `2>`
                words.pop()
            operator = token
        else:
            words.append(token)
    yield words, redirects, here, ""


def simple_commands(line: str):
    """stepped_commands without the operator that ends each command."""
    for words, redirects, here, _ in stepped_commands(line):
        yield words, redirects, here


# Where the rough reading of a line that cannot be split breaks it into commands.
ROUGH_BREAK = re.compile(r"[\n;&|]")


def rough_commands(line: str) -> list[Step]:
    """The commands of a line that cannot be split into words (an unclosed quote), shaped as
    stepped_commands gives them and read with no regard to quotes: the line broken at each line
    break, `;`, `&` and `|`, each part cut at blanks. It can take text inside quotes for a command,
    so it is for a judgement that must not pass a line it cannot read."""
    return [(part.split(), [], None, ";") for part in ROUGH_BREAK.split(line)]


#: The opening of a `$'…'` string. shlex takes its `\'` for the end of the quote and, where the count of
#: quotes comes out even, splits the line wrong without an error, so such a line is read by the reader
#: of shell_commands first.
ANSI_C_OPENING = "$'"


def split_steps(line: str) -> list[Step]:
    """The commands of a line as stepped_commands gives them, a line shlex cannot split read by
    the reader of shell_commands (reread_tokens). A line with a `$'…'` string is read by that reader
    first, and by shlex where that reader cannot. Raises ValueError where neither reads it (a quote
    really left open)."""
    readers = (reread_tokens, line_tokens) if ANSI_C_OPENING in line else (line_tokens, reread_tokens)
    try:
        return list(steps_of(readers[0](line), line))
    except ValueError:
        return list(steps_of(readers[1](line), line))


def read_steps(line: str, *, written: str, rough_line: str | None = None) -> list[Step]:
    """split_steps, for a judgement that must not pass a line it cannot read. `line` was made from
    `written` (its heredoc bodies taken out, a shell's body written as its code). Where `line`
    cannot be split, `written` is: a `<<` inside quotes, taken for a heredoc, takes the closing
    quote out with its body. Where neither can (a quote really left open), `line` is read roughly
    (rough_commands; `rough_line` when given)."""
    for candidate in (line, written):
        try:
            return split_steps(candidate)
        except ValueError:
            pass
    return rough_commands(line if rough_line is None else rough_line)


def split_heredocs(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(the command line without the bodies of its heredocs, each body with the program it feeds)."""
    line, fed, pos = [], [], 0
    for found in read_heredocs(text):
        line.append(text[pos:found.line_end + 1])
        fed.append((os.path.basename(found.program), body_of(text, found)))
        pos = found.body_end
    line.append(text[pos:])
    return "".join(line), fed


#: What bash runs in a heredoc body it expands (an unquoted delimiter): a command substitution.
SUBSTITUTION_OPENING = re.compile(r"\$\(|`")


def opens_outside_quotes(text: str) -> bool:
    """Whether the end of `text` (shell code up to a `<<`) stands where bash reads code: not inside a
    quote (`'…'`, `"…"`, `$'…'`) or a comment. A `$( … )` opens code again, inside double quotes too."""
    stack: list[str] = []       # the open contexts: `'`, `"`, `$'`, `(` (a substitution); empty = code
    i = 0
    while i < len(text):
        c, top = text[i], stack[-1] if stack else ""
        if top == "'":
            if c == "'":
                stack.pop()
        elif top in ('"', "$'"):
            if c == "\\":
                i += 1
            elif c == top[-1]:
                stack.pop()
            elif top == '"' and text.startswith("$(", i):
                stack.append("(")
                i += 1
        else:
            if c == "\\":
                i += 1
            elif text.startswith("$'", i):
                stack.append("$'")
                i += 1
            elif c in "'\"":
                stack.append(c)
            elif text.startswith("$(", i):
                stack.append("(")
                i += 1
            elif c == ")" and top == "(":
                stack.pop()
            elif c == "#" and (i == 0 or text[i - 1] in " \t\n;&|()"):
                line_end = text.find("\n", i)
                if line_end < 0:
                    return False
                i = line_end
        i += 1
    return not stack or stack[-1] == "("


def heredoc_bodies_as_words(command: str) -> str:
    """The command with the body of each heredoc moved onto its opening line as one quoted word: the
    body is read as words handed to the program it feeds (`ssh host <<EOF` hands its lines on), and a
    `)`, `;` or `|` inside it does not end a command of the line. The terminator line stays.

    The command is returned as it stands when a heredoc's delimiter is unquoted and its body holds a
    command substitution: bash runs it. A `<<` in a quote or a comment is no heredoc (read_heredocs)."""
    found = list(read_heredocs(command))
    for heredoc in found:
        opening = HEREDOC.match(command, heredoc.opening_start)
        body = command[heredoc.line_end + 1:heredoc.body_end]
        if opening and not opening.group(2) and SUBSTITUTION_OPENING.search(body):
            return command
    out, pos = [], 0
    for heredoc in found:
        out.append(command[pos:heredoc.line_end] + " " + shlex.quote(command[heredoc.line_end + 1:heredoc.body_end]) + "\n")
        pos = heredoc.body_end
    out.append(command[pos:])
    return "".join(out)


def shell_heredocs_as_code(command: str) -> str:
    """The command with each heredoc that feeds a shell written as that shell's `-c` string
    (`bash <<'SH' ... SH` is `bash -c '...'`), so what it runs is read where the command stands
    when it reaches it, as a `-c` string is. A body another runs as shell (read_heredocs) is
    written as an `sh -c` of its own: after the command fed (`at now ; sh -c '...'`), or ahead of
    the word that runs a substituted `cat`, outside the quotes around it (`sh -c '...'; eval
    "$(cat ...)"`). The terminator line stays and reads as a word."""
    out, kept_to = [], 0
    for found in read_heredocs(command):
        if not SHELL_CODE.fullmatch(os.path.basename(found.program)):
            continue
        code = "-c " + shlex.quote(body_of(command, found))
        out.append(command[kept_to:found.runs_at])
        if not found.runner:
            out.append(code)
        elif found.runs_at == found.opening_start:
            out.append("; sh " + code)
        else:
            out.append(f"sh {code}; " + command[found.runs_at:found.opening_start])
        out.append(command[found.opening_end:found.line_end + 1])
        kept_to = found.body_end
    out.append(command[kept_to:])
    return "".join(out)


# Builtins that run their words, or the file they are handed, as shell.
RUNS_SHELL = {"eval", "source", "."}
# A command substitution written inside a word: `$( ... )` (one level of parentheses inside) or
# backticks. What is inside is a command line of its own.
SUBSTITUTION = re.compile(r"\$\(((?:[^()]|\([^()]*\))*)\)|`([^`]*)`")
NESTED = 4      # how deep a command line inside a command line is followed


def said(command: str, depth: int = 0):
    """Each stretch of a Bash command that can name a file by itself, home written out:

    - a word of the command line, a redirection's file, and the same inside a command substitution,
      a shell's `-c` string, `eval`, or a heredoc or here-string fed to a shell;
    - a string of code written into the command for an interpreter (`python3 -c`, `node -e`, a
      heredoc or a here-string fed to one), a line of a string that runs over lines, and a word of the
      code outside its strings (literals);
    - a line of a heredoc or here-string fed to anything else: text the program reads, which may
      list files (`xargs cat`, `while read f`).

    A sentence that mentions a path -- a message, a line of a note being written, a replacement
    string -- is one stretch that does not begin with the path, so the path in it names nothing
    (standing). A command line written as one string inside other code (`os.system("cat <path>")`)
    is such a sentence too, and is not read."""
    line, fed = split_heredocs(spell_home(command))

    def handed(tool: str, text: str):
        """What a program is handed to run, or to read."""
        if SHELL_CODE.fullmatch(tool) or tool in RUNS_SHELL:
            if depth < NESTED:
                yield from said(text, depth + 1)
        elif code_flags(tool):
            yield from (stretch for stretch, _ in literals(text))
        else:
            yield from text.splitlines()

    try:
        commands = list(simple_commands(line))
    except ValueError:
        # An unclosed quote: the words cannot be told from the sentences, so every run of the line
        # between spaces and quotes is taken as a word.
        yield from re.split(r"""[\s'"`]+""", line)
        commands = []
    for words, redirects, here in commands:
        yield from (target for _, target in redirects)
        rest, lines, nested = program_words(words)
        tool = os.path.basename(rest[0]) if rest else ""
        shell, flags = bool(SHELL_CODE.fullmatch(tool)), code_flags(tool)
        first = len(words) - len(rest) + 1      # where the tool's own arguments begin
        code = False
        for at, word in enumerate(words):
            if code:                            # the code after `-c` / `-e`: read as what it is
                yield from handed(tool, word)
            else:
                yield word
                for m in SUBSTITUTION.finditer(word) if depth < NESTED else []:
                    yield from said(m.group(1) or m.group(2) or "", depth + 1)
            code = not code and at >= first and (word in flags or (shell and bool(re.fullmatch(r"-[A-Za-z]*c", word))))
        for code in [*lines, *map(shlex.join, nested)] if depth < NESTED else []:
            yield from said(code, depth + 1)
        if here is not None:
            yield from handed(tool, here)
    for program, body in fed:
        yield from handed(program, body)


# How many of the files a glob matches are looked at (a pattern such as `/*/*/*` matches a disk).
GLOB_MATCHES = 64


def mentioned_paths(command: str, areas, cwd: str) -> list[Path]:
    """Area paths a Bash command names standing by themselves (said, standing): spelled with ~,
    $HOME or absolute, through a shortcut symlink whose target is inside an area, or by a glob
    that matches one (`ls ~/or*` names ~/org)."""
    return [path for path in named_paths(command, cwd) if area_of(path, areas)]


@functools.lru_cache(maxsize=None)
def named_paths(command: str, cwd: str, depth: int = 0) -> tuple[Path, ...]:
    """Every path a Bash command names standing by themselves, globs matched (mentioned_paths), and
    every path the code of a file it runs names (ran_scripts), as that code written into the command.
    A call of the hook reads each command line from each folder once, and names each path once."""
    stretches = list(said(command))
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        if SHELL_CODE.fullmatch(program):
            stretches += [str(path) for path in named_paths(code, here, depth + 1)]
        else:
            stretches += [stretch for stretch, _ in literals(code)]
    found = []
    for stretch in dict.fromkeys(stretches):
        for name in standing(stretch):
            try:
                matches = list(itertools.islice(glob.iglob(name), GLOB_MATCHES)) if GLOB.search(name) else []
                found += [real(match) for match in [name, *matches]]
            except (OSError, ValueError, re.error):
                continue
    return tuple(dict.fromkeys(found))


def record_areas(tool: str, args: dict, cwd: str) -> set[str]:
    """The areas the sessions read inside whose conversation records this call reads (records):
    a record named, or every record under a folder read recursively."""
    homes = {Path.home(), real(Path.home())}
    files: list[Path] = []
    folders: list[Path] = []
    if tool in READS - {"Glob"}:      # Glob lists names: it reads no record's words
        files += [real(args[key], cwd) for key in ("file_path", "path", "notebook_path") if args.get(key)]
        if tool == "Grep":
            folders.append(real(args.get("path") or cwd, cwd))
    elif tool == "Bash":
        command = args.get("command", "")
        files += [] if path_only(command) else named_paths(command, cwd)
        folders += [folder for folder, _ in recursive_reads(command, cwd)]
    sessions = {s for f in files if (s := records.session_of(f, homes))}
    for folder in folders:
        if folder.is_dir():
            sessions |= records.sessions_under(folder, homes)
    return set().union(*(children.registry.marks_of(s, set(load_state(s)["areas"])) for s in sessions)) \
        if sessions else set()


# A command that says whether a path exists and what it is, never what it holds, reads
# nothing when it runs alone: one command, each argument taken literally.
JOINS = re.compile(r"[;&|<>()`\n\r]")      # a second command, pipe, redirect, subshell, substitution
EXPANDS = re.compile(r"[*?\[\]{}$]")       # a glob, brace expansion or variable turns into other paths
ATTRIBUTES_ONLY = {"test", "stat", "realpath", "readlink"}
LS_FLAGS = re.compile(r"-[dlaAhFG1]+|--directory")


def ls_names_only(args: list[str]) -> bool:
    """`ls` prints what a folder holds unless -d makes it print the named paths themselves."""
    flags = [a for a in args if a.startswith("-")]
    return (all(LS_FLAGS.fullmatch(f) for f in flags)
            and any(f == "--directory" or (not f.startswith("--") and "d" in f) for f in flags))


def path_only(command: str) -> bool:
    """True when the command only checks the paths it names (see ATTRIBUTES_ONLY and ls -d).
    Any doubt is False, and then a named area path marks the session."""
    text = spell_home(command)
    if JOINS.search(text):
        return False
    try:
        words = shlex.split(text)
    except ValueError:
        return False
    if words[:1] == ["["]:                     # `[ ... ]` is `test ...`
        if words[-1] != "]":
            return False
        words = ["test", *words[1:-1]]
    if not words or any(EXPANDS.search(a) for a in words[1:]):
        return False
    name, args = words[0], words[1:]
    return name in ATTRIBUTES_ONLY or (name == "ls" and ls_names_only(args))


# Commands that write the files they name, those that remove them, and programs that run code
# written into the command line.
CREATES = {"tee", "touch", "truncate"}
COPIES = {"cp", "mv", "install", "ln", "gcp", "gmv"}
MOVES = {"mv", "gmv"}
REMOVES = {"rm", "unlink", "rmdir", "shred", "trash"}
IN_PLACE = {"sed", "gsed", "perl"}
SHELL_CODE = re.compile(r"(?:ba|z|da|k)?sh")
# The option that hands each interpreter its code.
CODE_FLAGS = {"python": {"-c"}, "node": {"-e", "--eval", "-p", "--print"}, "perl": {"-e", "-E"},
              "ruby": {"-e"}, "bun": {"-e", "--eval"}, "php": {"-r"}, "osascript": {"-e"}}
# Words of the shell that stand before a command and run it (`do rm x`, `then rm x`, `! rm x`, `{ rm x; }`).
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "time"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
# Builtins that set the variables written after them, a variable as a word spells it (`$D`, `${D}`),
# and what makes a value one this command line cannot know.
DECLARES = {"export", "local", "declare", "typeset", "readonly"}
# A test of one variable being set (`[ -n "${X:-}" ]`, `[[ -z $X ]]`, `test -n "$X"`): (the test, the name).
VARIABLE_TEST = re.compile(r"\$(?:\{([A-Za-z_]\w*)(?::?-)?\}|([A-Za-z_]\w*))")


# Commands that run other code in this shell, where any variable may change: what they run is not read.
RUNS_HERE = {"source", ".", "eval", "exec"}
# Variables that make a shell read a file of code before the script: the script is then not all it runs.
STARTUP_FILES = ("BASH_ENV", "ENV")
STARTUP_NAMED = re.compile(r"(?<![\w$])(?:BASH_)?ENV(?!\w)")
# What makes the test of an if mean something else than the shell's own: an alias, a function named so.
REDEFINES_TEST = re.compile(r"(?m)^\s*(?:alias\b|function\s+(?:test|\[)(?:\s|\()|(?:test|\[)\s*\(\s*\))")
# A value the test reads the same quoted or not: not empty, no blank, no glob.
PLAIN_VALUE = re.compile(r"[^\s*?\[\]]+")


def rebinds(code: str, name: str) -> bool:
    """Whether shell code may give `name` another value than the one it came with. Rather than know every
    way (an assignment, unset, read, wait -p, a nameref, an arithmetic one, a builtin put before any of
    them), it may whenever the name stands anywhere but inside an expansion (`$X`, `${X:-…}`) or among
    the words echo prints, whenever it runs other code in this shell (source, `.`, eval, exec, put
    after builtin or command too), and when a default assigns it (`${X:=…}`). Code that cannot be
    split may."""
    word = re.escape(name)
    if re.search(rf"\$\{{{word}:?=", code):
        return True
    try:
        commands = list(stepped_commands(split_heredocs(code)[0]))
    except ValueError:
        return True
    expansion = re.compile(rf"\$\{{{word}(?:[^}}]*)\}}|\${word}(?!\w)")
    bare = re.compile(rf"(?<![\w$]){word}(?!\w)")
    for words, redirects, _, _ in commands:
        rest = words
        while rest and (rest[0] in KEYWORDS or ASSIGNMENT.fullmatch(rest[0]) or rest[0] in ("builtin", "command")):
            if bare.search(expansion.sub("", rest[0].partition("=")[0])):
                return True
            rest = rest[1:]
        if any(word_ in RUNS_HERE for word_ in rest[:1]):
            return True
        checked = rest[:1] if rest[:1] == ["echo"] else rest
        if any(bare.search(expansion.sub("", part)) for part in [*checked, *(target for _, target in redirects)]):
            return True
    return False


def tested(condition: list[str], given: dict[str, str]) -> bool | None:
    """Whether an if's condition holds, when it is one test of whether a variable the command line gave
    is set (`[ -n "${X:-}" ]`, `[[ -z $X ]]`, `test -n "$X"`); None when that cannot be told."""
    if condition[:1] == ["["] and condition[-1:] == ["]"] or condition[:1] == ["[["] and condition[-1:] == ["]]"]:
        inside = condition[1:-1]
    elif condition[:1] == ["test"]:
        inside = condition[1:]
    else:
        return None
    if len(inside) != 2 or inside[0] not in ("-n", "-z") or not (m := VARIABLE_TEST.fullmatch(inside[1])):
        return None
    name = m.group(1) or m.group(2)
    if name not in given or not PLAIN_VALUE.fullmatch(given[name]):
        return None
    return inside[0] == "-n"


class Branches:
    """Which commands of a script run, as far as its ifs test only what the command line gave: a
    branch whose condition is told (`tested`) is read only when it runs; an if any of whose
    conditions cannot be told, or that holds more than its one test, is read whole."""

    def __init__(self, given: dict[str, str]) -> None:
        self._given = given
        self._frames: list[dict] = []

    def live(self) -> bool:
        """Whether the command at this point may run."""
        return all(frame["reading"] for frame in self._frames)

    def step(self, words: list[str]) -> list[str]:
        """Follow the if keywords at the head of a command; the words left are the command, which
        runs only while `live()`."""
        while words and words[0] in ("if", "elif", "then", "else", "fi"):
            keyword, words = words[0], words[1:]
            frame = self._frames[-1] if self._frames and keyword != "if" else None
            if keyword == "if":
                self._frames.append({"reading": True, "condition": True, "told": tested(words, self._given),
                                     "whole": False, "taken": False})
                return words
            if frame is None:
                continue
            if keyword == "fi":
                self._frames.pop()
            elif keyword == "then":
                frame["condition"] = False
                if frame["told"] is None:
                    frame["whole"] = True
                frame["reading"] = frame["whole"] or (bool(frame["told"]) and not frame["taken"])
                frame["taken"] = frame["taken"] or frame["reading"]
            elif keyword == "elif":
                frame["condition"] = True
                frame["reading"] = frame["whole"] or not frame["taken"]
                frame["told"] = tested(words, self._given) if frame["reading"] else False
                return words
            elif keyword == "else":
                frame["reading"] = frame["whole"] or not frame["taken"]
        if self._frames and self._frames[-1]["condition"] and self._frames[-1]["reading"] and words:
            # More than the one test before `then` (`&&`, a pipe, another line): it cannot be told.
            # An elif after a branch that ran is not tested at all, whatever it holds.
            self._frames[-1]["told"] = None
        return words
VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
UNKNOWN = re.compile(r"[$`]")
# A string of inline code that may be a relative path: one word, with no quote inside.
CODE_WORD = re.compile(r"""[^'"`\s]+""")
# A media type (`application/json`, the value of a header): one of the registered top-level types
# and a subtype (RFC 6838). It names a file only where a folder of that first name is there to hold it.
MEDIA_TYPE = re.compile(r"(?:application|audio|example|font|haptics|image|message|model|multipart|text|video)"
                        r"/[A-Za-z0-9][A-Za-z0-9!#$&^_.+-]*")


def code_flags(tool: str) -> set[str]:
    name = "python" if tool.startswith("python") else tool
    return CODE_FLAGS.get(name, set())


def code_paths(code: str, cwd: str, *, relative: bool = True, known_writes: str = "") -> list[str]:
    """Every path inline code names (literals): an absolute or home path that stands by itself
    (standing), and, unless `relative` is False, a whole string that reads as a relative path (one
    word that holds a `/`, ends in an extension, or names something that exists in the command's
    folder). Whether the code reads or writes it cannot be told. A word quoted inside a longer
    string is that string's text, and a media type is a path only when its first name is a folder
    of the command's folder. A string with no name in it (`/`, `./`) names no file.

    `known_writes` is more source, the names a call known to write is handed as they stand: its
    relative names count even where `relative` is False. A path named more than once is listed once."""
    found = []
    for source, counts_relative in ((code, relative), (known_writes, True)):
        hinted = bool(HOME_HINT.search(source))
        for text, whole in literals(source):
            found += [path for path in standing(text) if path.strip("/.")]
            if hinted:
                found += [path for m in PATH_PIECES.finditer(text)
                          if (path := os.path.join(str(Path.home()), m.group(1))) and Path(path).parent.is_dir()]
            if not counts_relative or not whole or text.startswith("/") or "://" in text or not text.strip("/.") \
                    or not CODE_WORD.fullmatch(text):
                continue
            if MEDIA_TYPE.fullmatch(text) and not (Path(cwd) / text.split("/")[0]).is_dir():
                continue
            if "/" in text or re.search(r"\.\w{1,8}$", text) or (Path(cwd) / text).exists():
                found.append(text)
    return list(dict.fromkeys(found))


class Standing:
    """Where a command line stands as it is read in order: `cd`, `pushd` / `popd` move it, and a
    `( ... )` subshell gives the place back when it closes.

    The writes (named), the sends (sends_of) and the recursive reads (recursive_reads) all follow it,
    so a relative name is judged from the same folder by all three."""

    def __init__(self, cwd: str, *, unknown_stays: bool = True) -> None:
        self.here = self.previous = str(real(cwd))
        self.dirs: list[str] = []
        self._subshells: list[tuple[str, str, list[str], object]] = []
        self._unknown_stays = unknown_stays

    def move(self, tool: str, args: list[str]) -> bool:
        """Follow `cd` / `pushd` / `popd` (= True when the command was one of them).

        Where `cd $X` goes cannot be read: with `unknown_stays` the command line is judged where it stood,
        without it the word is taken as written."""
        if tool in ("cd", "pushd"):
            target = next((a for a in args if not a.startswith("-") or a == "-"), None)
            if self._unknown_stays and target is not None and UNKNOWN.search(target):
                return True
            if tool == "pushd":
                self.dirs.append(self.here)
            new = self.previous if target == "-" else str(real(target or str(Path.home()), self.here))
            self.previous, self.here = self.here, new
            return True
        if tool == "popd":
            if self.dirs:
                self.previous, self.here = self.here, self.dirs.pop()
            return True
        return False

    def open(self, carried: object = None) -> None:
        """A subshell opens: remember the place, and whatever else the reader keeps per subshell."""
        self._subshells.append((self.here, self.previous, list(self.dirs), carried))

    def inside(self) -> bool:
        """Whether a subshell is open."""
        return bool(self._subshells)

    def close(self) -> object:
        """A subshell closes: the place it opened at comes back, with what was carried (= None when none is open)."""
        if not self._subshells:
            return None
        self.here, self.previous, self.dirs, carried = self._subshells.pop()
        return carried


# How far an order that takes a folder away, replaces it or fills it reaches into the folders that hold
# a session's transcripts (holds_transcripts): into the folders of transcripts alone, also the config folders
# (`~/.claude-work`) that hold them, or also the home and every folder above it.
RECORDS = "records"
CONFIG_HOMES = "config homes"
ABOVE_HOME = "above home"
# Programs that fill the folder they are given as their last word with what they copy (cp, mv and ln are COPIES).
FOLDER_COPIES = {"rsync", "ditto", "scp"}
REMOTE = re.compile(r"[^/]*:")


class FolderOrder(NamedTuple):
    """One place a command takes away, replaces or fills, spelled two ways: followed through its
    links (`resolved`) and as written (`spelled`, `~/linked/projects` stays that), with how far
    the order reaches (RECORDS, CONFIG_HOMES, ABOVE_HOME)."""

    resolved: Path
    spelled: Path
    reach: str


def target_directory(args: list[str]) -> str | None:
    """The folder `-t` / `--target-directory` gives cp, mv and install as where they put what they copy."""
    for at, word in enumerate(args):
        if word in ("-t", "--target-directory") and at + 1 < len(args):
            return args[at + 1]
        if word.startswith("--target-directory="):
            return word.partition("=")[2]
        if re.fullmatch(r"-t.+", word):
            return word[2:]
    return None


def find_deletes(args: list[str]) -> list[str]:
    """The folders a `find` takes away what it finds in (`-delete`, or `-exec rm ...`), else nothing."""
    roots = list(itertools.takewhile(lambda w: not w.startswith(("-", "(", "!")) or w in ("-H", "-L", "-P"), args))
    roots = [root for root in roots if root not in ("-H", "-L", "-P")] or ["."]
    deletes = "-delete" in args or any(
        word in FIND_RUNS and at + 1 < len(args) and os.path.basename(args[at + 1]) in REMOVES
        for at, word in enumerate(args))
    return roots if deletes else []


# Options that name the file a program writes its output, a log or a record to: the long ones any
# program means so, and the ones a program of these means so (a short `-o` means other things to
# others: `ssh -o` an option, `grep -o` a way to print).
OUTPUT_OPTIONS = frozenset({"--output", "--output-file", "--output-document", "--outfile", "--out-file", "--log-file"})
OUTPUT_OPTIONS_OF = {
    "curl": frozenset({"-o", "-D", "--dump-header", "-c", "--cookie-jar", "--trace", "--trace-ascii", "--stderr",
                       "--etag-save", "--libcurl", "--hsts", "--alt-svc"}),
    "wget": frozenset({"-O", "-o", "-a", "--append-output"}),
    "sort": frozenset({"-o"}),
    "pandoc": frozenset({"-o"}),
    "yt-dlp": frozenset({"-o"}),
    "openssl": frozenset({"-out"}),
    **{compiler: frozenset({"-o"}) for compiler in ("cc", "gcc", "g++", "clang", "clang++", "ld", "swiftc", "rustc")},
}


def output_options(tool: str, args: list[str]) -> list[str]:
    """The files the options of a command name as where it writes (OUTPUT_OPTIONS): the next word (after
    short flags run together too: `-sSo file`), the value after `=` of a long one, or what is glued to a
    short one (`-ofile`)."""
    options = OUTPUT_OPTIONS | OUTPUT_OPTIONS_OF.get(tool, frozenset())
    found: list[str] = []
    for at, word in enumerate(args):
        flag, eq, value = word.partition("=")
        if eq and flag.startswith("--") and flag in options:
            found.append(value)
        elif word in options and at + 1 < len(args):
            found.append(args[at + 1])
        elif re.fullmatch(r"-[A-Za-z]{2,}", word) and f"-{word[-1]}" in options and at + 1 < len(args):
            found.append(args[at + 1])      # short flags run together, the last one taking the next word (`-sSo f`)
        elif re.fullmatch(r"-[A-Za-z].+", word) and word[:2] in options:
            found.append(word[2:])
    return found


# A URL among a command's words, and the options of curl and wget that say how a download is named.
URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://\S+")
CURL_REMOTE_NAME = re.compile(r"--remote-name(?:-all)?|-[A-Za-z]*O[A-Za-z]*")
CURL_SERVER_NAME = re.compile(r"--remote-header-name|-[A-Za-z]*J[A-Za-z]*")
WGET_NAMED = re.compile(r"--output-document(?:=.*)?|-[A-Za-z]*O.*|--spider")
WGET_SERVER_NAME = re.compile(r"--content-disposition|--trust-server-names|--recursive|--mirror|-[A-Za-z]*[rm][A-Za-z]*")


def option_value(args: list[str], long: str, short: str | None = None) -> str | None:
    """The value of an option among a command's words (`--long v`, `--long=v`, `-s v`, `-sv`), or None."""
    for at, word in enumerate(args):
        if word == long or (short is not None and word == short):
            return args[at + 1] if at + 1 < len(args) else None
        if word.startswith(long + "="):
            return word.partition("=")[2]
        if short is not None and word.startswith(short) and len(word) > len(short) and not word.startswith("--"):
            return word[len(short):]
    return None


def downloaded(tool: str, args: list[str]) -> list[str]:
    """The files curl or wget writes a download to under the name its URL ends in (`curl -O`, `wget`
    with no `-O`), in the folder the command stands in or the one an option names (`--output-dir`,
    `-P`); that folder itself when the server names the file (`curl -J`, `wget --content-disposition`,
    a recursive fetch), since the name is not known before it runs."""
    if tool == "curl":
        if not any(CURL_REMOTE_NAME.fullmatch(word) for word in args):
            return []
        server = any(CURL_SERVER_NAME.fullmatch(word) for word in args)
        folder = option_value(args, "--output-dir")
        fallback = ""
    elif tool == "wget":
        if any(WGET_NAMED.fullmatch(word) for word in args):
            return []
        server = any(WGET_SERVER_NAME.fullmatch(word) for word in args)
        folder = option_value(args, "--directory-prefix", "-P")
        fallback = "index.html"
    else:
        return []
    base = folder or "."
    if server:
        return [base]
    names = [os.path.basename(urllib.parse.urlparse(word).path) or fallback for word in args if URL.fullmatch(word)]
    return [os.path.join(base, name) for name in names if name]


def unpacks_into(tool: str, args: list[str]) -> str | None:
    """The folder `tar -x` or `unzip` puts the files of an archive in (`-C`, `-d`; the folder the
    command stands in without), or None when the command does not unpack."""
    if tool == "tar":
        mode = args[0] if args and not args[0].startswith("-") else ""
        if not (re.search(r"x", mode) or any(re.fullmatch(r"-[A-Za-z]*x[A-Za-z]*|--extract|--get", a) for a in args)):
            return None
        for at, word in enumerate(args):
            if word in ("-C", "--directory") and at + 1 < len(args):
                return args[at + 1]
            if word.startswith("--directory="):
                return word.partition("=")[2]
            if re.fullmatch(r"-C.+", word):
                return word[2:]
        return "."
    if any(re.fullmatch(r"-[A-Za-z]*[lptvZz][A-Za-z]*", a) for a in args):
        return None
    for at, word in enumerate(args):
        if word == "-d" and at + 1 < len(args):
            return args[at + 1]
        if re.fullmatch(r"-d.+", word):
            return word[2:]
    return "."


def named(command: str, cwd: str, depth: int = 0) -> tuple[list[Path], list[Path]]:
    """(paths a Bash command names as a place it writes, paths it names as removed): see
    named_with_folders, which also tells what each order does to a folder."""
    written, removed, _ = named_with_folders(command, cwd, depth)
    return list(written), list(removed)


@functools.lru_cache(maxsize=None)
def named_with_folders(command: str, cwd: str,
                       depth: int = 0) -> tuple[tuple[Path, ...], tuple[Path, ...], tuple[FolderOrder, ...]]:
    """(paths a Bash command names as a place it writes, paths it names as removed, the orders that
    replace, empty or fill a folder: see FolderOrder).

    Written: a redirection's target (`>`, `>>`), the files of tee / touch / truncate, the
    destination of cp / mv / install / ln, the existing files sed -i edits, dd's of=, and the
    paths that code written into the command names (`python3 -c`, `node -e`, a heredoc or a
    here-string fed to an interpreter; see code_paths), relative ones included. Python code gives
    only the parts that reach a call that writes or that the guard does not know (code_writes);
    other code gives every path it names, since code that reads a file cannot be told apart from
    code that writes it. A shell's `-c` string, and a heredoc fed to
    a shell, is a command line of its own, read the same way. Removed: the files of rm / unlink / rmdir /
    shred, and what mv moves away. A glob stands for the files it matches now. What stands
    before a command (`sudo`, `env`, a variable) is skipped. A file of code the command hands to
    a program (`python3 fix.py`, `bash run.sh`, `./run.sh`; script_files) is read as that code
    written into the command. A heredoc's body fed to anything else is not read (it is text, not
    commands).

    A relative name is a file of the folder the command stands in when it reaches that word: `cd`,
    `pushd` / `popd` move it and a subshell gives the place back. A variable the command line set to
    a literal before (`D=/a/b; echo x > $D/out`) is written out. Where neither can be read (`cd $X`,
    a value from a substitution), the name is judged as it was written, from where the command stood.

    A call of the hook reads each command line from each folder once, and names each path once."""
    written_line = spell_home(in_run_order(command))
    line, fed = split_heredocs(written_line)
    commands = read_steps(line, written=written_line)
    written: list[tuple[str, str]] = []     # (the name as written, the folder the command stood in)
    removed: list[tuple[str, str]] = []
    folder_orders: list[tuple[str, str, str]] = []     # (the name as written, the folder the command stood in, reach)
    found: tuple[list[Path], list[Path], list[FolderOrder]] = ([], [], [])
    standing = Standing(cwd)
    values: dict[str, str] = {}
    handed: set[tuple[str, str, str, bool]] = set()

    def filled(word: str) -> str:
        """The word with the variables this command line set to a literal written out."""
        return VARIABLE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), word)

    def run(tool: str, code: str, base: str, *, from_file: bool = False) -> None:
        """Code handed to a program that runs it. Code read from a file (`python3 fix.py`) is a
        program the command only starts: a relative path in it is a file of the command's folder
        only where it reaches a call known to write it (`open(name, "w")`); handed to a call the
        guard does not know, that call places it (`setting("areas.txt")`). Its absolute and home
        paths count as in code written into the command. Each is read once, however often the line
        hands it on."""
        if (tool, code, base, from_file) in handed:
            return
        handed.add((tool, code, base, from_file))
        if SHELL_CODE.fullmatch(tool):
            if depth >= NESTED:
                return
            inner = named_with_folders(code, base, depth + 1)
            found[0].extend(inner[0])
            found[1].extend(inner[1])
            found[2].extend(inner[2])
        elif code_flags(tool):
            is_python = tool.startswith("python")
            parts = code_writes.python.written_code(code) if is_python else code
            known = code_writes.python.written_code(code, known_writes_only=True) if from_file and is_python else ""
            for path in code_paths(parts, base, relative=not from_file, known_writes=known):
                written.append((path, base))
                # code that only looks the config folders up (`glob(home / ".claude*")`) changes none of them
                folder_orders.append((path, base, RECORDS))
            for line in code_command_lines(tool, code) if depth < NESTED else []:
                inner = named_with_folders(line, base, depth + 1)
                found[0].extend(inner[0])
                found[1].extend(inner[1])
                found[2].extend(inner[2])

    def one(words: list[str], stdin: str | None, fed: list[str], piped: list[str] | None = None) -> None:
        if words and all(ASSIGNMENT.fullmatch(w) for w in words[words[0] in DECLARES:]):
            # `D=/a/b` alone on its command (or after export / local): later words may spell it $D.
            # A value this line cannot know (a substitution, a variable set elsewhere) is forgotten.
            for word in words[words[0] in DECLARES:]:
                name, _, value = word.partition("=")
                value = filled(value)
                if UNKNOWN.search(value):
                    values.pop(name, None)
                else:
                    values[name] = value
            return
        leading = words
        words, lines, nested = program_words(words)
        if piped and any(os.path.basename(word) == "xargs" for word in leading[:len(leading) - len(words)]):
            words = [*words, *piped]        # xargs adds the words it reads to the command
        for code in lines:
            run("bash", code, standing.here)
        for inner in nested:
            one(inner, None, [])
        if not words:
            return
        tool, args = os.path.basename(words[0]), [filled(a) for a in words[1:]]
        if standing.move(tool, args):
            return
        here = standing.here
        paths = [a for a in args if not a.startswith("-")]
        operands = _operands(args, set())       # what follows `--` is a name too, `-home-tool` included
        if tool in CREATES:
            written.extend((p, here) for p in paths)
        elif tool in COPIES and (target_directory(args) is not None or len(paths) >= 2):
            target = target_directory(args)
            sources = [o for o in operands if o != target] if target is not None else operands[:-1]
            destination = target if target is not None else operands[-1]
            written.append((destination, here))
            if tool in MOVES:
                removed.extend((p, here) for p in sources)
                folder_orders.extend((p, here, ABOVE_HOME) for p in sources)
            if tool == "ln":
                folder_orders.append((destination, here, RECORDS if destination.endswith("/") else ABOVE_HOME))
            else:
                folder_orders.append((destination, here, CONFIG_HOMES if _copy_recursive(tool, args) else RECORDS))
        elif tool in FOLDER_COPIES and len(operands) >= 2:
            if not REMOTE.match(operands[-1]):
                written.append((operands[-1], here))
                folder_orders.append((operands[-1], here, CONFIG_HOMES))
            if tool == "rsync" and "--remove-source-files" in args:
                gone = [o for o in operands[:-1] if not REMOTE.match(o)]
                removed.extend((o, here) for o in gone)
                folder_orders.extend((o, here, ABOVE_HOME) for o in gone)
        elif tool == "find" and (roots := find_deletes(args)):
            removed.extend((root, here) for root in roots)
            folder_orders.extend((root, here, ABOVE_HOME) for root in roots)
        elif tool in ("tar", "unzip") and (unpacked := unpacks_into(tool, args)) is not None:
            written.append((unpacked, here))
            folder_orders.append((unpacked, here, CONFIG_HOMES))
        elif tool in REMOVES:
            removed.extend((p, here) for p in paths)
            folder_orders.extend((p, here, ABOVE_HOME) for p in operands)
        elif tool in IN_PLACE and any(a.startswith(("-i", "--in-place")) for a in args):
            written.extend((p, here) for p in paths if Path(real(p, here)).is_file())
        elif tool == "dd":
            written.extend((a[3:], here) for a in args if a.startswith("of="))
        written.extend((value, here) for value in [*output_options(tool, args), *downloaded(tool, args)])
        shell = bool(SHELL_CODE.fullmatch(tool))
        flags = code_flags(tool)
        for flag, code in zip(args, args[1:]):
            # a shell takes its command line after -c, alone or among other letters (`-lc`)
            if flag in flags or (shell and re.fullmatch(r"-[A-Za-z]*c", flag)):
                run(tool, code, here)
        if stdin is not None:
            run(tool, stdin, here)
        if depth < NESTED:
            for script in script_files.ran([filled(words[0]), *args], here, [filled(f) for f in fed]):
                run(*script, here, from_file=True)

    # The command line is read in order, following where it stands, as sends_of does for a send:
    # `cd`, `pushd` / `popd` move it and a `( ... )` subshell gives the place back, so
    # `cd /a && echo x > out` writes /a/out and `(cd /a); echo x > out` writes where it started.
    # A heredoc's body is read from where the command it feeds stands (`cd /a && python3 - <<EOF`
    # runs the body in /a), in the order the heredocs open. One the line could not be read for is
    # read from where the command started.
    waiting = list(fed)
    for index, (words, redirects, stdin, ended_by) in enumerate(commands):
        written.extend((filled(target), standing.here) for operator, target in redirects if ">" in operator)
        one(words, stdin, fed_files(redirects, commands[index - 1] if index else None),
            echoed(commands[index - 1]) if index else [])
        for operator, _ in redirects:
            if operator in ("<<", "<<-") and waiting:
                run(*waiting.pop(0), standing.here)
        if ended_by == "(":
            standing.open(dict(values))
        elif ended_by == ")":
            carried = standing.close()
            if carried is not None:
                values = carried
    for program, body in waiting:
        run(program, body, str(real(cwd)))

    def matched(name: str, stood: str) -> list[str]:
        """The names a word stands for, written out from the folder the command stood in (a glob: its matches)."""
        if not name or name in ("-", "/dev/null"):
            return []
        base = os.path.expanduser(name)
        base = base if os.path.isabs(base) else os.path.join(stood, base)
        return [match for each in brace_expanded(base)
                for match in (glob.glob(each) if GLOB.search(each) else []) or [each]]

    def spelled(names: list[tuple[str, str]]) -> list[Path]:
        return [real(m) for name, stood in distinct(names) for m in matched(name, stood)]

    ordered = [FolderOrder(real(m), Path(os.path.normpath(m)), reach)
               for name, stood, reach in distinct(folder_orders) for m in matched(name, stood)]
    return distinct(spelled(written) + found[0]), distinct(spelled(removed) + found[1]), distinct(ordered + found[2])


# Programs that write their words to their standard output.
ECHOES = {"echo", "printf"}


def echoed(previous: tuple) -> list[str]:
    """The words a command piped into the next one writes out, when it is an `echo` or a `printf` of
    words the line spells (`previous` is a step as stepped_commands gives it): what an `xargs` after
    the pipe hands on as words."""
    words, _, _, ended_by = previous
    if ended_by not in ("|", "|&") or not words or os.path.basename(words[0]) not in ECHOES:
        return []
    return [word for word in words[1:] if not word.startswith("-")]


# Calls in another language's code that hand a string to a shell to run. Python's are read with
# its syntax (code_writes.python.commands_run).
RUNS_SHELL_IN_CODE = {
    "node": re.compile(r"child_process|\b(?:exec|execSync|spawn|spawnSync|execFile|execFileSync)\s*\("),
    "ruby": re.compile(r"\b(?:system|exec|spawn)\b|`|%x|IO\.popen|Open3"),
    "perl": re.compile(r"\b(?:system|exec|qx)\b|`|\bopen\b[^;]*\|"),
    "php": re.compile(r"\b(?:shell_exec|exec|system|passthru|popen|proc_open)\b|`"),
    "osascript": re.compile(r"do\s+shell\s+script", re.I),
}


def code_command_lines(program: str, code: str) -> list[str]:
    """The command lines code of an interpreter hands to a shell: for Python those its calls that run
    a command run (`os.system("…")`, `shell=True`, `["sh", "-c", "…"]`); for another language that
    calls a shell (RUNS_SHELL_IN_CODE), every whole string of the code, since which one reaches the
    shell is not read."""
    kind = script_files.kind_of(program)
    if kind == "python":
        return code_writes.python.commands_run(code)
    runs = RUNS_SHELL_IN_CODE.get(kind or "")
    return [text for text, whole in literals(code) if whole] if runs and runs.search(code) else []


def fed_files(redirects: list[tuple[str, str]], previous: tuple | None) -> list[str]:
    """The files a command's standard input comes from, where the line names them: a `<` redirection,
    or the files of a plain `cat` piped into it (`previous` is the step before, as stepped_commands
    gives it)."""
    files = [target for operator, target in redirects if operator in ("<", "<>")]
    if not files and previous is not None and previous[3] in ("|", "|&") and previous[0] \
            and os.path.basename(previous[0][0]) == "cat":
        files = [word for word in previous[0][1:] if not word.startswith("-")]
    return files


def ran_scripts(command: str, cwd: str, depth: int = 0, *, fed_only: bool = False) -> list[tuple[str, str, str]]:
    """(the program the code is read as, the code, the folder it runs in) for each file of code the
    command hands to a program (script_files), in order, following where the command stands (Standing),
    a shell's `-c` string and `eval` included. With `fed_only`, only the code a program reads from the
    files on its standard input (`bash < run.sh`, `cat run.sh | bash`)."""
    return [found[:3] for found in ran_scripts_with_arguments(command, cwd, depth, fed_only=fed_only)]


@functools.lru_cache(maxsize=None)
def ran_scripts_with_arguments(command: str, cwd: str, depth: int = 0, *,
                               fed_only: bool = False) -> tuple[tuple[str, str, str, list[str]], ...]:
    """ran_scripts, and the words the command hands each file as its arguments. A call of the hook
    reads each command line from each folder once, and names each file run the same way once."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    steps = read_steps(line, written=written)
    found: list[tuple[str, str, str, list[str]]] = []
    standing = Standing(cwd)
    for index, (words, redirects, _, ended_by) in enumerate(steps):
        rest, lines, nested = program_words(words)
        for code in [*lines, *map(shlex.join, nested)] if depth < NESTED else []:
            found += ran_scripts_with_arguments(code, standing.here, depth + 1, fed_only=fed_only)
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            tool, here = os.path.basename(rest[0]), standing.here
            fed = fed_files(redirects, steps[index - 1] if index else None)
            # `fed_only` keeps the code a program reads from files: it is handed none by its words.
            if not fed_only or (fed and script_files.ran_from_disk(rest, here) is None):
                found += [(*script[:2], here, script[2])
                          for script in script_files.ran_with_arguments(rest, here, fed)]
            if script_files.ran_from_disk(rest, here, fed) is None and depth < NESTED and SHELL_CODE.fullmatch(tool):
                codes = [rest[at + 1] for at, word in enumerate(rest[1:-1], 1) if re.fullmatch(r"-[A-Za-z]*c", word)][:1]
                for code in codes:
                    found += ran_scripts_with_arguments(code, here, depth + 1, fed_only=fed_only)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return distinct(found)


#: Programs that copy what files hold and print none of their names: the files `cat` is given, and
#: all but the last that `cp` and `mv` are given, are read.
COPIERS = {"cat", "cp", "mv"}


@functools.lru_cache(maxsize=None)
def read_or_run_paths(command: str, cwd: str, depth: int = 0) -> tuple[str, ...]:
    """The words of a command that stand where a path is only read or run, following where the
    command stands and the command lines it hands on, as ran_scripts does: each program, the file of
    code it runs and the files that code is handed, the file of a `<` redirection, and the files
    `cat`, `cp` and `mv` copy. The folder of a `cd` is not one: whatever the command runs there can
    print where it stands (`pwd`, `env`, `ls ..`). A program or a script that prints its own path or
    the names of the files it is handed is not told apart from one that does not."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    steps = read_steps(line, written=written)
    found: list[str] = []
    standing = Standing(cwd)
    for index, (words, redirects, _, ended_by) in enumerate(steps):
        rest, lines, nested = program_words(words)
        for code in [*lines, *map(shlex.join, nested)] if depth < NESTED else []:
            found += read_or_run_paths(code, standing.here, depth + 1)
        found += [target for operator, target in redirects if operator == "<"]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            tool, here = os.path.basename(rest[0]), standing.here
            found.append(rest[0])
            fed = fed_files(redirects, steps[index - 1] if index else None)
            if readings := script_files.ran_with_arguments(rest, here, fed):
                # Each reading takes the same words of the line as its arguments: they are counted once.
                arguments = readings[0][2]
                at = len(rest) - len(arguments) - 1
                handed = [rest[at]] if at > 0 else []
                found += [word for word in [*handed, *arguments] if os.path.isfile(os.path.join(here, word))]
            elif depth < NESTED and SHELL_CODE.fullmatch(tool):
                codes = [rest[at + 1] for at, word in enumerate(rest[1:-1], 1) if re.fullmatch(r"-[A-Za-z]*c", word)][:1]
                for code in codes:
                    found += read_or_run_paths(code, here, depth + 1)
            elif tool in COPIERS:
                files = [word for word in rest[1:] if not word.startswith("-")]
                found += files if tool == "cat" else files[:-1]
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return tuple(found)


def write_targets(command: str, cwd: str) -> list[Path]:
    """Paths a Bash command names as a place it writes (see named)."""
    return named(command, cwd)[0]


# What the guard judges from: the whole of its settings folder, and a session's transcript (an order
# for a send is read from it). They change on the operator's yes (`approval`), a transcript never. An
# agent that could write them on its own would draw an area around what it wants to send, call a
# phrase fine to send, or make an order itself.
SETTINGS_WHY = "what the guard lets through is judged from it"
OPENINGS_NAME = "openings.txt"
ADDS_ONLY = "an agent only adds openings to it, with an Edit or a Write"
TRANSCRIPT_WHY = "an order for a send is judged from it"
TRANSCRIPT = re.compile(r"\.claude[^/]*/projects/.+\.jsonl", re.I)


def same_file(a: Path, b: Path) -> bool:
    """One file under two spellings: a link, or another case on a file system that folds it."""
    try:
        if os.path.samefile(a, b):
            return True
    except OSError:
        pass
    return str(a).casefold() == str(b).casefold()


def in_settings(path: Path) -> bool:
    """The guard's settings folder or anything in it, under any spelling: through a link, or in
    another case on a file system that folds it."""
    folders = {str(f).casefold() for f in (CONFIG, real(CONFIG))}
    for spelled in {str(path).casefold(), str(real(path)).casefold()}:
        if any(spelled == folder or spelled.startswith(folder + os.sep) for folder in folders):
            return True
    return False


def settings_name(path: Path) -> str | None:
    """The path inside the settings folder (`patterns/client.txt`), folded to lower case, or None."""
    for folder in {str(CONFIG), str(real(CONFIG))}:
        for spelled in {str(path), str(real(path))}:
            if spelled.casefold().startswith(folder.casefold() + os.sep):
                return guard_places.flat_name(spelled[len(folder) + 1:].casefold())
    return None


def granted(path: Path, marks: set[str]) -> bool:
    """Whether the operator's grant lets an agent with these marks write this path of the settings.

    A line is `<setting>` (a name, a glob, a folder) or `<setting> <area>...`: the first a session
    that has read inside no area writes, the second also a session whose every mark is one of the
    areas named (a glob matches) or lies within one of them (`areas/company/ company hub`: the
    company's own settings, written by the session that gathers the company)."""
    name = settings_name(path)
    if not name or name.split(os.sep)[0] in {n.casefold() for n in OPERATOR_ONLY}:
        return False
    try:
        lines = GRANT.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    areas = load_areas() if marks else []
    for line in lines:
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        entry = words[0].rstrip("/").casefold()
        if not (entry == "*" or fnmatch.fnmatchcase(name, entry) or name.startswith(entry + os.sep)):
            continue
        owners = words[1:]
        if not marks or (owners and all(
                any(fnmatch.fnmatchcase(m, o) or outer(o, m, areas) for o in owners) for m in marks)):
            return True
    return False


@functools.lru_cache(maxsize=None)
def openings_files() -> tuple[Path, ...]:
    """openings.txt and the files it includes: what tells a relayed message from the operator's."""
    return (guard_places.setting(OPENINGS_NAME), *map(real, order_module().included_files()))


def only_takes_openings(path: Path) -> bool:
    """Whether a path is one of `openings_files`: an agent adds a line to those and takes none away."""
    return any(same_file(path, kept_file) for kept_file in openings_files())


def holds_openings(path: Path) -> bool:
    """Whether a folder holds one of `openings_files`, so taking it away takes their lines away."""
    above = {str(folder).casefold() for f in openings_files() for folder in (*f.parents, *real(f).parents)}
    return str(path).casefold() in above


def kept(path: Path, transcript: str | None, marks: set[str] | None = None) -> tuple[str, str] | None:
    """(what a path is, why the agent may not write it), or None. `marks` = the areas the session
    has read inside, this call included (None: not known, and no grant applies)."""
    if in_settings(path):
        if marks is not None and granted(path, marks):
            if only_takes_openings(path):
                return f"the guard's settings ({path.name})", f"{SETTINGS_WHY}, and {ADDS_ONLY}"
            return None
        if marks and settings_name(path) and granted(path, set()):
            return (f"the guard's settings ({path.name})",
                    f"{SETTINGS_WHY}, and the operator hands it only to a session that has read inside no area "
                    f"(this one has read inside {', '.join(sorted(marks))})")
        return f"the guard's settings ({path.name})", SETTINGS_WHY
    if transcript and same_file(path, real(transcript)):
        return "the session's transcript", TRANSCRIPT_WHY
    for home in {Path.home(), real(Path.home())}:
        if home in path.parents and TRANSCRIPT.fullmatch(path.relative_to(home).as_posix()):
            return "a session's transcript", TRANSCRIPT_WHY
    # Last: an agent adds include lines itself, so one only ever holds a file that nothing else holds.
    if only_takes_openings(path):
        return f"a file openings.txt includes ({path.name})", f"{SETTINGS_WHY}, and {ADDS_ONLY}"
    return None


def adds_relay_lines(path: Path, tool: str, args: dict) -> bool:
    """Whether an Edit or a Write of `orders.txt` only adds openings of relayed messages, which only
    take words out of what counts as the operator's (orders_edit). A shell command is not read: what
    it leaves in the file is not known before it runs."""
    if settings_name(path) != "orders.txt":
        return False
    try:
        before = path.read_text(encoding="utf-8") if path.exists() else ""
    except OSError:
        return False
    after = orders_edit.text_after(tool, args, before)
    return after is not None and orders_edit.only_adds_relay_lines(before, after)


def adds_openings(path: Path, tool: str, args: dict, marks: set[str]) -> bool:
    """Whether an Edit or a Write only adds to openings.txt, under the operator's grant, or to a file it
    includes (orders_edit)."""
    if not only_takes_openings(path) or (in_settings(path) and not granted(path, marks)):
        return False
    try:
        before = path.read_text(encoding="utf-8") if path.exists() else ""
    except (OSError, UnicodeDecodeError):
        return False
    after = orders_edit.text_after(tool, args, before)
    return after is not None and orders_edit.only_adds_relay_lines(
        before, after, may_include=settings_name(path) == OPENINGS_NAME)


def holds_transcripts(path: Path, reach: str) -> bool:
    """Whether an order that takes `path` away, replaces it or fills it (FolderOrder) touches the
    transcripts: the folder of transcripts (`~/.claude*/projects`, a folder in it, but for a
    project's `memory`), and as far as `reach` goes the config folder (`~/.claude-work`) and the
    home with every folder above it, which hold them too."""
    for home in {Path.home(), real(Path.home())}:
        if path == home or path in home.parents:
            if reach == ABOVE_HOME:
                return True
            continue
        if home not in path.parents:
            continue
        parts = path.relative_to(home).parts
        if not parts[0].startswith(".claude"):
            continue
        if len(parts) == 1:
            if reach != RECORDS and not path.is_file():
                return True
        elif parts[1] == "projects" and parts[3:4] != ("memory",) and (len(parts) == 2 or not path.is_file()):
            return True
    return False


def script_argument_orders(command: str, cwd: str, transcript: str | None, marks: set[str] | None = None,
                           depth: int = 0, *, refuses: Callable[[Path], bool] | None = None,
                           ) -> tuple[list[Path], list[FolderOrder]]:
    """(the paths, the orders on a folder) a file of code the command runs writes where its arguments say,
    when one of the words handed to it names what the agent may not write: a thing `kept` judges, or
    the folder of transcripts or one in it (`holds_transcripts`). A script that takes the path from its
    arguments is read again with them in place (script_arguments): a Python file by `sys.argv`, a shell
    script by `$1`, `$@`, a loop over them, a `shift` and a default, and what it runs in turn by the words
    it hands on. A script that uses its words where the text does not say, and writes, writes every one;
    so does the code of another interpreter that uses its arguments and spells a call that writes. A
    command that hands no such word is read as it always was. `refuses` (a path -> bool) names more
    places a word may name to have the script read so: where a session that has read inside an area
    may not write."""
    paths: list[Path] = []
    orders: list[FolderOrder] = []

    def spelled(word: str, here: str) -> tuple[Path, Path]:
        target = os.path.join(here, os.path.expanduser(word))
        return real(target), Path(os.path.normpath(target))

    def guarded(word: str, here: str) -> bool:
        resolved, written = spelled(word, here)
        return bool(kept(resolved, transcript, marks) or holds_transcripts(resolved, RECORDS)
                    or holds_transcripts(written, RECORDS) or (refuses is not None and refuses(resolved)))

    def writes_all(words: list[str], here: str) -> None:
        for word in script_arguments.candidates(words):
            resolved, written = spelled(word, here)
            paths.append(resolved)
            orders.append(FolderOrder(resolved, written, RECORDS))

    for program, code, here, words in ran_scripts_with_arguments(command, cwd):
        if not any(guarded(word, here) for word in script_arguments.candidates(words)):
            continue
        if SHELL_CODE.fullmatch(program):
            texts, unreadable = script_arguments.shell_variants(code, words)
            wrote = False
            for text in texts:
                written, removed, folders = named_with_folders(text, here)
                paths += [*written, *removed]
                orders += folders
                wrote = wrote or bool(written or removed or folders)
                if depth < NESTED:
                    inner_paths, inner_orders = script_argument_orders(text, here, transcript, marks, depth + 1,
                                                                       refuses=refuses)
                    paths += inner_paths
                    orders += inner_orders
            if unreadable and wrote:
                writes_all(words, here)
        elif program.startswith("python"):
            parts = code_writes.python.written_with_arguments(code, words)
            for name in code_paths(parts, here):
                resolved, written = spelled(name, here)
                paths.append(resolved)
                orders.append(FolderOrder(resolved, written, RECORDS))
            for line in code_writes.python.commands_run(code_writes.python.with_arguments(code, words)):
                written, removed, folders = named_with_folders(line, here)
                paths += [*written, *removed]
                orders += folders
        elif script_arguments.writes_where_told(program, code):
            writes_all(words, here)
    return paths, orders


def kept_by(command: str, cwd: str, transcript: str | None,
            marks: set[str] | None = None) -> tuple[str, str] | None:
    """What a Bash command writes or removes that the agent may not (and why), or None. Removing
    a setting counts: with no destinations.txt a destination held to an order is undeclared, and
    with no areas.txt nothing is an area. So does taking away, replacing or filling the folder of
    transcripts, or one that holds it, as writing a transcript does (each path is judged as it is
    written and as its links lead)."""
    written, removed, orders = named_with_folders(command, cwd)
    script_paths, script_orders = script_argument_orders(command, cwd, transcript, marks)
    for order in [*orders, *script_orders]:
        if holds_transcripts(order.resolved, order.reach) or holds_transcripts(order.spelled, order.reach):
            return "the folder holding a session's transcripts", TRANSCRIPT_WHY
    for path in [*written, *removed, *script_paths]:
        if what := kept(path, transcript, marks):
            if what[1].endswith(ADDS_ONLY) and search_call.searches_only(command):
                continue
            return what
    # A folder written as itself takes a file under a name the command does not say (`curl -OJ`), so
    # the folder of a setting only the operator writes is that setting's to keep.
    operator_folders = {real(guard_places.setting(name)).parent for name in OPERATOR_ONLY}
    for path in written:
        if path in operator_folders:
            return (f"the folder of a setting only the operator writes ({path})",
                    f"{SETTINGS_WHY}; a file written into it under a name not known may be that setting")
    for path in removed:
        if path in real(CONFIG).parents or path in CONFIG.parents:
            return "the folder holding the guard's settings", SETTINGS_WHY
        if holds_openings(path):
            return "a folder holding openings of relayed messages", f"{SETTINGS_WHY}, and {ADDS_ONLY}"
    if (handed := operator_file_handed(command, cwd)) is not None:
        return (f"the guard's settings ({handed.name})",
                f"{SETTINGS_WHY}; only the operator writes it, and a program the guard does not know may write a "
                f"file it is handed")
    return None


# Programs that only read the files they are handed, or name them: a file only the operator writes may
# be handed to these. A copy's file is judged as its destination or its source (named).
READS_ONLY = frozenset({"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "wc", "diff", "cmp",
                        "comm", "sha256sum", "shasum", "md5", "md5sum", "file", "stat", "ls", "realpath", "readlink",
                        "nl", "strings", "od", "hexdump", "xxd", "test", "[", "[[", "du", "bat"})


def operator_only(path: Path) -> bool:
    """Whether a path is a setting only the operator writes (OPERATOR_ONLY), under any spelling."""
    name = settings_name(path)
    return bool(name) and name.split(os.sep)[0] in {n.casefold() for n in OPERATOR_ONLY}


def operator_file_handed(command: str, cwd: str, depth: int = 0) -> Path | None:
    """A file only the operator writes that a command line hands as a word (alone, or after an option's
    `=`) to a program that may write it -- one not in READS_ONLY, no copy, and no file of code the
    guard reads, which is read again with the words in place (script_argument_orders) -- wherever it
    runs: a command line handed on, a shell's `-c` string, a heredoc fed to a shell. None when there is
    none. A file fed on the standard input (`< orders.txt`) is read, not handed."""
    written = spell_home(in_run_order(command))
    line, fed = split_heredocs(written)
    steps = read_steps(line, written=written)
    standing = Standing(cwd)
    inner: list[tuple[str, str]] = [(body, standing.here) for program, body in fed if SHELL_CODE.fullmatch(program)]
    for words, _, _, ended_by in steps:
        head, lines, nested = program_words(words)
        inner += [(code, standing.here) for code in [*lines, *map(shlex.join, nested)]]
        tool = os.path.basename(head[0]) if head else ""
        if head and not standing.move(tool, head[1:]):
            if SHELL_CODE.fullmatch(tool):
                inner += [(head[at + 1], standing.here) for at, word in enumerate(head[1:-1], 1)
                          if re.fullmatch(r"-[A-Za-z]*c", word)][:1]
            # A file of code the guard reads is read again with its words in place (script_argument_orders).
            if tool not in READS_ONLY | COPIES and script_files.ran_from_disk(head, standing.here) is None:
                for word in head[1:]:
                    for spelled in {each for part in {word, word.partition("=")[2]} - {""}
                                    for each in brace_expanded(part)}:
                        if operator_only(real(spelled, standing.here)):
                            return real(spelled, standing.here)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    for code, here in inner if depth < NESTED else []:
        if (found := operator_file_handed(code, here, depth + 1)) is not None:
            return found
    return None


def bash_marks(command: str, cwd: str, areas) -> list[Path]:
    """What a Bash command reads from: its folder always, the area paths it names unless
    it only checks them, and the roots of the areas inside a folder it reads recursively."""
    named = [] if path_only(command) else mentioned_paths(command, areas, cwd)
    return [*named, real(cwd), *roots_under(recursive_reads(command, cwd), areas)]


# The programs that read the contents of every file under the folders they are given. A program
# that lists names only (`ls -R`, `tree`, `du`, a `find` that runs nothing) reads no contents.
GREPS = {"grep", "egrep", "fgrep", "ggrep"}
ALWAYS_RECURSIVE = {"rg", "ag", "ack"}
RECURSIVE_COPIES = {"cp", "rsync", "scp", "zip", "tar", "ditto"}
# Options that take the next word as their value, by program: that word is no folder to read.
VALUED = {
    "grep": {"-e", "-f", "-m", "-A", "-B", "-C", "-d", "-D", "--regexp", "--file", "--max-count",
             "--after-context", "--before-context", "--context", "--directories", "--devices"},
    "rg": {"-e", "-f", "-g", "-t", "-T", "-m", "-A", "-B", "-C", "-j", "-M", "-E", "--regexp", "--file",
           "--glob", "--iglob", "--type", "--type-not", "--max-count", "--threads", "--encoding"},
    "find": set(),
    "copy": {"-e", "-f", "-C", "-T", "-x", "--exclude", "--include", "--files-from", "--rsh"},
}
FIND_RUNS = {"-exec", "-execdir", "-ok", "-okdir"}


def _grep_recursive(words: list[str]) -> bool:
    for at, word in enumerate(words):
        if word in ("--recursive", "--dereference-recursive", "--directories=recurse", "--recurse"):
            return True
        if word in ("-d", "--directories") and at + 1 < len(words) and words[at + 1] == "recurse":
            return True
        if re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*", word):
            return True
    return False


def _copy_recursive(tool: str, words: list[str]) -> bool:
    if tool in ("rsync", "ditto"):
        return True
    if tool == "tar":
        mode = next((w for w in words if not w.startswith("--")), "")
        return "c" in mode.lstrip("-") or "r" in mode.lstrip("-") or "u" in mode.lstrip("-")
    return any(re.fullmatch(r"-[A-Za-z]*[rRa][A-Za-z]*", w) or w in ("--recursive", "--archive") for w in words)


def _operands(words: list[str], valued: set[str]) -> list[str]:
    """The words of a program's arguments that are no option and no option's value (`--` ends options)."""
    found, skip, ended = [], False, False
    for word in words:
        if skip:
            skip = False
        elif ended or not word.startswith("-") or word == "-":
            found.append(word)
        elif word == "--":
            ended = True
        elif word in valued:
            skip = True
    return found


def _excluded_dirs(words: list[str]) -> list[str]:
    """The folder names `grep --exclude-dir` (and rg's `--glob '!<dir>'`) keeps out of the walk."""
    names = []
    for at, word in enumerate(words):
        if word.startswith("--exclude-dir="):
            names.append(word.split("=", 1)[1])
        elif word == "--exclude-dir" and at + 1 < len(words):
            names.append(words[at + 1])
    return [n.strip("'\"").rstrip("/") for n in names if n]


def recursive_reads(command: str, cwd: str, depth: int = 0) -> list[tuple[Path, list[str]]]:
    """The folders a Bash command reads every file under, each with the folder names its walk
    leaves out: what a recursive grep, rg, a `find` that runs a command on what it finds (or hands
    it to xargs), or a recursive copy is given, and the command's folder when it is given nothing.
    A shell's `-c` string, and a shell script the command runs from a file (script_files), is
    followed the same way. A relative folder is the one the command stands
    in when it reaches it (= `cd /b && grep -r x .` reads /b; see Standing)."""
    written = spell_home(command)
    line, _ = split_heredocs(written)
    steps = read_steps(line, written=written)
    found: list[tuple[Path, list[str]]] = []
    standing = Standing(cwd)
    for index, (words, _, _, ended_by) in enumerate(steps):
        found += _walked(words, steps, index, standing, depth)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return found


def _walked(words: list[str], steps: list, index: int, standing: Standing, depth: int) -> list[tuple[Path, list[str]]]:
    """The folders one command of a command line reads every file under (see recursive_reads), and
    those of the command lines it hands on (`eval`, `trap`, `env -S`, `watch`). What `find -exec`
    runs is read with the find."""
    rest, lines, _ = program_words(words)
    handed = [read for code in (lines if depth < NESTED else []) for read in recursive_reads(code, standing.here, depth + 1)]
    return handed + _program_walked(rest, steps, index, standing, depth)


def _program_walked(rest: list[str], steps: list, index: int, standing: Standing,
                    depth: int) -> list[tuple[Path, list[str]]]:
    """The folders a command reads every file under, its words taken from its program on."""
    if not rest:
        return []
    tool, args = os.path.basename(rest[0]), rest[1:]
    if standing.move(tool, args):
        return []
    cwd = standing.here
    ended_by = steps[index][3]
    found: list[tuple[Path, list[str]]] = []
    if depth < NESTED:
        fed = fed_files(steps[index][1], steps[index - 1] if index else None)
        for program, code in script_files.ran(rest, cwd, fed):
            if SHELL_CODE.fullmatch(program):
                found += recursive_reads(code, cwd, depth + 1)
        script = script_files.ran_from_disk(rest, cwd, fed)
        if script is not None and SHELL_CODE.fullmatch(script[0]):
            return found
    if SHELL_CODE.fullmatch(tool) and depth < NESTED:
        for at, word in enumerate(args[:-1]):
            if re.fullmatch(r"-[A-Za-z]*c", word):
                found += recursive_reads(args[at + 1], cwd, depth + 1)
                break
        return found
    given: list[str] | None = None
    if tool in GREPS and _grep_recursive(args):
        operands = _operands(args, VALUED["grep"])
        pattern_given = any(w in ("-e", "-f", "--regexp", "--file") or w.startswith(("--regexp=", "--file="))
                            for w in args)
        given = operands if pattern_given else operands[1:]
    elif tool in ALWAYS_RECURSIVE:
        operands = _operands(args, VALUED["rg"])
        pattern_given = any(w in ("-e", "-f", "--regexp", "--file") for w in args)
        given = operands if pattern_given else operands[1:]
    elif tool == "find":
        runs = any(w in FIND_RUNS for w in args)
        piped = ended_by == "|" and index + 1 < len(steps) and steps[index + 1][0][:1] == ["xargs"]
        if runs or piped:
            given = list(itertools.takewhile(lambda w: not w.startswith(("-", "(", "!")), args))
    elif tool in RECURSIVE_COPIES and _copy_recursive(tool, args):
        operands = _operands(args, VALUED["copy"])
        # The last word of cp / rsync / scp / ditto is where it copies to. An archive's name and
        # tar's mode word are no folders, so the folders among tar's and zip's words are what it reads.
        given = operands[:-1] if tool in ("cp", "rsync", "scp", "ditto") else operands
    if given is None:
        return found
    excluded = _excluded_dirs(args)
    for name in given or ["."]:
        folder = real(name, cwd)
        if folder.is_dir():
            found.append((folder, excluded))
    return found


def roots_under(folders: list[tuple[Path, list[str]]], areas) -> list[Path]:
    """The roots of the areas that lie inside the folders given, past the folder names each walk
    leaves out (an area the folder itself is inside is named by the folder already)."""
    found = []
    for folder, excluded in folders:
        for name, root in areas:
            if name in (EXEMPT, NO_AREA) or folder not in root.parents:
                continue
            between = root.relative_to(folder).parts
            if not any(fnmatch.fnmatchcase(part, pattern) for part in between for pattern in excluded):
                found.append(root)
    return found


def remote_marks(command: str, cwd: str) -> set[str]:
    """The areas of the folders on other machines a command names (scp / rsync / ssh): naming one
    marks the session as naming a folder here does."""
    try:
        roots = corpus_module().load_remote_areas(AREAS)
    except Exception:  # noqa: BLE001 — a broken line refuses every send in send-scan; here it marks nothing
        return set()
    if not roots:
        return set()
    found = outgoing_module().remote_paths(command, cwd, SEND_SCAN)
    return {a for host, path in found if (a := corpus_module().remote_area(host, path, roots))}


def upto_break(words: list[str]) -> list[str]:
    breaks = outgoing_module().SHELL_BREAK
    return words[:next((i for i, w in enumerate(words) if w in breaks), len(words))]


# git options that take a value before the subcommand (`git -C dir -c k=v push`).
GIT_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
SHELLS = {"bash", "sh", "zsh", "dash"}
WRAPPERS = {"sudo", "env", "command", "exec", "builtin", "nohup", "nice", "caffeinate", "xargs"}
# The options of a wrapper that take the next word as their value (`env -u NAME`, `sudo -u USER`,
# `nice -n 10`): that word is no command. `env -C DIR` also runs the command in DIR.
WRAPPER_VALUED = {
    "env": {"-u", "--unset", "-P", "-C", "--chdir", "-S", "--split-string"},
    "sudo": {"-u", "--user", "-g", "--group", "-C", "--close-from", "-D", "--chdir", "-h", "--host", "-p",
             "--prompt", "-r", "--role", "-t", "--type", "-U", "--other-user", "-T", "--command-timeout",
             "-R", "--chroot"},
    "nice": {"-n", "--adjustment"},
    "caffeinate": {"-t", "-w"},
    "exec": {"-a"},
    "xargs": {"-I", "-L", "-n", "-P", "-s", "-E", "-d", "-a", "--max-args", "--max-procs", "--max-chars",
              "--delimiter", "--arg-file", "--max-lines", "--replace", "--eof"},
}
ENV_CHDIR = {"-C", "--chdir"}
ENV_SPLIT = {"-S", "--split-string"}


def sends_of(command: str, cwd: str) -> list[tuple[Path, list[str]]]:
    """Every send in a command whose folder can be read (see send_places)."""
    return list(send_places(command, cwd)[0])


#: An assignment of mktemp's output left unquoted (`T=$(mktemp -d)`), which splits into words at its spaces.
UNQUOTED_MKTEMP = re.compile(r"(?<![\w\"'])([A-Za-z_][A-Za-z0-9_]*=)(\$\(\s*mktemp\b[^()`$\"']*\)|`\s*mktemp\b[^`$\"']*`)")
#: A word that is the whole of a command substitution running mktemp (`$(mktemp -d)`, `` `mktemp -d -t x` ``).
MKTEMP_WORD = re.compile(r"\$\(\s*(mktemp\b[^()`$]*)\)|`\s*(mktemp\b[^()`$]*)`")


def fresh_folder(value: str) -> str | None:
    """The folder a variable set to `$(mktemp -d ...)` names, or to that folder named through `cd`
    and `pwd` (plain_mktemp), as a path in the folder mktemp makes it in (the template's folder,
    `-p`/`--tmpdir`, else `$TMPDIR`), or None when the value is not that. The folder is new: no
    remote, nothing in it but what the command puts there."""
    m = MKTEMP_WORD.fullmatch(plain_mktemp(value).strip())
    if not m:
        return None
    try:
        words = shlex.split(m.group(1) or m.group(2))[1:]
    except ValueError:
        return None
    if not {"-d", "--directory"} & set(words) and not any(re.fullmatch(r"-[A-Za-z]*d[A-Za-z]*", w) for w in words):
        return None
    parent = os.environ.get("TMPDIR") or "/tmp"
    templates: list[str] = []
    valued = False
    for i, word in enumerate(words):
        if valued:
            valued = False
            if words[i - 1] in ("-p", "--tmpdir"):
                parent = word
        elif word in ("-p", "--tmpdir", "-t"):
            valued = True
        elif word.startswith("--tmpdir="):
            parent = word.split("=", 1)[1]
        elif not word.startswith("-"):
            templates.append(word)
    if templates and "/" in templates[-1]:
        parent = os.path.dirname(templates[-1])
    if UNKNOWN.search(parent):
        return None
    return str(Path(os.path.expanduser(parent)) / "mktemp.XXXXXX")


def names_one_of(options: set[str], names: frozenset[str]) -> bool:
    """Whether one of the options is one of `names`, or a long one shortened as git reads it."""
    return any(option == name or (option.startswith("--") and name.startswith(option))
               for option in options for name in names)


def operands_of(arguments: list[str], valued: frozenset[str]) -> tuple[list[str], set[str]]:
    """(the words of a git subcommand that are no option and no option's value, the options)."""
    operands, options, takes_next = [], set(), False
    for word in arguments:
        if takes_next:
            takes_next = False
        elif word.startswith("-") and word != "-":
            name, has_value, _ = word.partition("=")
            options.add(name)
            takes_next = name in valued and not has_value
        else:
            operands.append(word)
    return operands, options


@functools.cache
def repository_variables() -> tuple[str, ...]:
    """The variables that tell git where a repository's data or settings are (`GIT_CONFIG_*` aside:
    those name the settings of the machine, not of one repository)."""
    return tuple(name for name in corpus_module().REPOSITORY_GIT_VARS if not name.startswith("GIT_CONFIG_"))


#: The options of `git init`, `git clone` and `git remote add` that take the next word as their value.
INIT_VALUED = frozenset(("--template", "--separate-git-dir", "-b", "--initial-branch", "--object-format",
                         "--ref-format"))
CLONE_VALUED = frozenset(("-b", "--branch", "-o", "--origin", "-c", "--config", "--depth", "-j", "--jobs",
                          "--reference", "--reference-if-able", "--separate-git-dir", "--server-option",
                          "--shallow-since", "--shallow-exclude", "--filter", "-u", "--upload-pack",
                          "--template", "--bundle-uri", "--ref-format", "--revision"))
REMOTE_ADD_VALUED = frozenset(("-t", "-m"))
#: The keys of `git config` flags with which a write stays in the repository's own settings.
OWN_CONFIG_FLAGS = frozenset(("--local", "--add", "--unset", "--unset-all", "--replace-all"))


class Vouched(NamedTuple):
    """How far the repositories a line makes may be counted as its own (OwnRepositories)."""

    holds: bool     # a guard key written into one of them, a commit there, a folder a `for` names among them
    pushes: bool    # also a push between them: nothing on the line sets where git reads its settings

    def both(self, other: Vouched) -> Vouched:
        return Vouched(*(mine and theirs for mine, theirs in zip(self, other)))


VOUCHED = Vouched(True, True)
UNVOUCHED = Vouched(False, False)

# What follows is the whole of what such a line may hold. Anything else, and none of the repositories
# it makes counts as its own, for a guard key as for a commit or a push: a command not named here can
# put something of the outside where a repository stands, take the repository away, point git
# elsewhere or change what lies outside the fresh folders.

#: Programs that write no file by their words and set no variable.
PLAIN_COMMANDS = frozenset((":", "true", "false", "echo", "printf", "cat", "grep", "head", "tail", "cut", "tr",
                            "wc", "comm", "stat", "date", "sleep", "dirname", "basename", "pwd", "ls", "test",
                            "[", "[[", "sed", "sort", "return", "exit"))
#: What a function's `"$@"` may be handed to run: tests and a search, which write nothing whatever they get.
RUNNABLE_COMMANDS = frozenset((":", "true", "false", "grep", "test", "[", "[["))
#: What `env` may start. It starts a program of the machine: a word that is the shell's own (`cd`,
#: `shift`) or a function's name would not do in the shell what the reading takes it to do.
ENV_STARTS = frozenset(("git", "bash", "sh", "python", "python3", "env"))
#: The words `set` may take: options, never the words that become `"$@"`.
SET_WORDS = re.compile(r"[-+][euxo]+|pipefail|errexit|nounset|xtrace")
#: Programs and builtins read word by word (MadeLine); no function of the line may take one of their names.
READ_COMMANDS = frozenset(("cd", "git", "bash", "sh", "python", "python3", "env", "export", "local", "readonly",
                           "unset", "set", "shift", "trap", "mktemp", "mkdir", "chmod", "touch", "rm", "cp", "ln"))
#: The git subcommands such a line may run.
OWN_GIT_COMMANDS = frozenset(("init", "clone", "commit", "push", "add", "branch", "remote", "config", "rev-parse",
                              "cat-file", "ls-remote", "tag", "log", "status", "diff", "show"))
#: With one of these a git command that only reads writes a file or runs a program.
GIT_REACHES_OUT = ("--output", "--upload-pack", "--exec", "--ext-diff")
#: The guard keys such a line may write, each with the values it may give: neither runs a hook of its own.
OWN_KEY_VALUES = {"core.hookspath": ("/dev/null",), "guard.scope": ("corpus", "exempt")}
OWN_IDENTITY_KEYS = ("user.name", "user.email")
OWN_INIT_OPTIONS = frozenset(("-q", "--quiet", "--bare", "-b", "--initial-branch"))
OWN_CLONE_OPTIONS = frozenset(("-q", "--quiet", "--bare", "-b", "--branch"))
OWN_PUSH_OPTIONS = frozenset(("-q", "--quiet", "-f", "--force"))
#: Variables that change what a program, a folder name or git itself stands for.
BARRED_NAMES = re.compile(r"GIT_(?!(?:CONFIG_GLOBAL|CONFIG_NOSYSTEM|CEILING_DIRECTORIES)$)\w*"
                          r"|PATH|CDPATH|TMPDIR|IFS|BASH_ENV|ENV|SHELLOPTS|BASHOPTS|PS\d|PROMPT_COMMAND|BASH_XTRACEFD"
                          r"|EDITOR|VISUAL|PAGER|(?:LD|DYLD|PYTHON)_?\w*")
#: Variables that move the settings of the machine git reads for a push.
SETTINGS_NAMES = ("HOME", "XDG_CONFIG_HOME")
#: Files that hold a repository's settings or say where its data is.
SETTINGS_FILES = frozenset(("config", "config.worktree", "commondir", "gitdir", ".gitconfig", "gitconfig"))
#: A repository's own data folder, wherever a word names it (`origin.git` and `.gitignore` are other names).
GIT_DATA = re.compile(r"(?<![\w.-])\.git(?![\w.-])", re.I)
DEFAULT_ASSIGNED = re.compile(r"\$\{[A-Za-z_]\w*:?=")
NAMES_IN = re.compile(r"\$\{?[#!]?([A-Za-z_]\w*)")
TRAP_REMOVES = re.compile(r"rm -rf \"?\$\{?([A-Za-z_]\w*)\}?\"?")
#: The sed scripts such a line may run: a substitution with no flag but `g`, or an address that prints or
#: deletes. Another script may write a file or run a command.
SED_PLAIN = re.compile(r"s([#|/,])(?:(?!\1).)*\1(?:(?!\1).)*\1g?"
                       r"|(?:(?:\d+|\$|/[^/\n]*/)(?:,(?:\d+|\$|/[^/\n]*/))?)[pd]")
#: The options of `sort` such a line may give: none of them names a file or a program.
SORT_OPTIONS = re.compile(r"-[unr]+")
#: What an expansion may not hold: each of these has the shell evaluate a value as arithmetic or as a
#: prompt, which runs a command written inside it (`${!x}`, `${x@P}`, `$[x]`, `${x:n}`, `${a[n]}`), or
#: runs the command itself (`${ x; }`).
EVALUATES = re.compile(r"\$\[|\$\{[\s|]|\$\{![^}]|\$\{[A-Za-z_]\w*@"
                       r"|\$\{#?(?:[A-Za-z_]\w*|\d+|[@*])(?::(?![-+?=]|\d+(?::\d+)?\})|\[(?!(?:\d+|@|\*)\]))")
#: A command written in a subscript, as text: it runs where the shell reads the text as a variable's
#: name (`[ -v 'a[$(…)]' ]`, also where an expansion gives those words).
SUBSCRIPT_RUNS = re.compile(r"\w\[[^]\n]*(?:\$\(|`)")
#: `$((...))` of names, numbers and the four operations, which the reading takes where each name only
#: ever holds a number.
ARITHMETIC = re.compile(r"\$\(\(([\sA-Za-z_0-9+\-*/%]*)\)\)")
A_NUMBER = re.compile(r"\d+|\$\(\(.*\)\)")
#: The tests of `[[` that evaluate their operands as arithmetic.
ARITHMETIC_TESTS = frozenset(("-eq", "-ne", "-lt", "-le", "-gt", "-ge", "-v", "-t"))
#: Where a line may write that is no file of the machine.
SINKS = ("/dev/null", "/dev/stdout", "/dev/stderr")
#: The options of `git config` that only read.
CONFIG_ONLY_READS = frozenset(("--get", "--get-all", "--get-regexp", "--list", "-l", "--local", "--global"))
#: A character at which the shell may split what an expansion gives into several words.
BLANK = re.compile(r"[ \t\n]")
#: A positional parameter as a part of a path.
ONE_POSITIONAL = re.compile(r"\$(?:[1-9](?!\d)|\{[1-9]\})")
#: A word that is one variable, or one substitution, and nothing else.
ONE_VARIABLE = re.compile(r"\$\{?([A-Za-z_]\w*|[0-9@*#])\}?")
ONE_SUBSTITUTION = re.compile(r"\$\(.*\)|`.*`", re.S)
#: The one text a line may put into the settings git reads for every repository: who commits.
IDENTITY_TEXT = re.compile(r"\[user\](?:\\[nt]|(?:name|email) = [A-Za-z0-9._@-]+)*")
#: A `$'…'` string that spells a character by its code, which the reading takes as it is written.
SPELLED_BY_CODE = re.compile(r"\$'[^']*\\(?![nt])")
#: The options with which `git init` cannot fail on a folder `mktemp -d` just made.
SURE_INIT_OPTIONS = frozenset(("-q", "--quiet", "--bare"))
#: The mark a path starts with where it lies in a folder `mktemp -d` makes.
IN_FRESH = "\0"
#: The shell's own words that stand before a command, or open or close a compound one.
LEADING_WORDS = ("if", "then", "else", "elif", "do", "!", "{", "}", "fi", "done")
#: The operators after which a command starts whatever ran before it.
STATEMENT_STARTS = ("", ";", "(")
#: How many folders one word may stand for (a `for` over some, spelled into another) before it is left.
SPELLINGS = 64


class Unvouched(Exception):
    """The line holds something the reading of its own repositories does not vouch for."""


class Level:
    """The reading of one shell: the line, a `( ... )` or a substitution."""

    def __init__(self, stand: str | None = None, stood: int = 0) -> None:
        self.stand = stand          # the folder a `cd` certainly left this shell in, as written
        self.stood = stood          # when that `cd` was read
        self.chained = False        # it holds only to the end of this `&&` list
        self.guarded: str | None = None     # the folder of a `cd X ||` waiting for its `exit`
        self.frames: list[str] = []         # open `if`, `for`, `{`, function body
        self.opened: list[int] = []         # when each of them opened


class MadeLine:
    """One shell line or script, read for whether the repositories it makes stay what it made them:
    only the commands above, each in a form that cannot reach one of those repositories from outside;
    every file written, removed or linked and every git call that writes, in a fresh folder; and each
    such git call named with `-C` or run where a `cd` certainly stands. Raises Unvouched at the first
    thing it does not vouch for."""

    def __init__(self, code: str) -> None:
        self.settings_moved = False                     # text put into the settings git reads
        self._assigned: dict[str, list[list[str]]] = {}
        self._paths: list[str] = []                     # words that name a repository or a folder to stand in
        self._made: list[tuple[str, str]] = []          # (init or clone, the folder as written)
        self._made_certainly: set[str] = set()
        # (the word, only emptied, only who commits, the function it stands in) of each file written
        self._written: list[tuple[str, bool, bool, str | None]] = []
        self._changed: list[tuple[str, str | None]] = []    # what `rm`, `mkdir` and `chmod` are given
        self._sure_sites: dict[str, list[tuple]] = {}   # where each variable is set for certain
        self._context: tuple = ()                       # the shells and compounds the command being read is in
        self._firm = False                              # an assignment of that command is set wherever it goes on
        self._counted: set[str] = set()                 # variables an arithmetic expansion reads
        self._positional: dict[str, str | None] = {}    # variable set from `$1` -> the function it is set in
        self._positional_functions: set[str] = set()    # functions whose arguments are part of a path
        self._copies: list[tuple[str, str]] = []        # what `cp` and `ln` take, and where they put it
        self._filled: list[str] = []                    # words of the files the line puts text of its own in
        self._ran: list[str] = []                       # words of the files of code the line runs
        self._uncertain: set[str] = set()               # variables set where the line may not set them
        self._stood_bare = False                        # a `cd` was trusted for the repository made before it
        self._links: list[tuple[str, str | None]] = []  # (where `ln` puts a link, the function it stands in)
        self._remotes: list[tuple[str, str]] = []       # (the repository as written, the name of a remote)
        self._functions: set[str] = set()
        # function whose body has been read -> the variables it has set whenever it comes back
        self._defined: dict[str, set[str]] = {}
        self._body: tuple = ()                          # the context of the outermost part of the body being read
        self._local: set[str] = set()                   # variables that body keeps to itself
        self._set_on_return: set[str] | None = None     # what that body had set at its first `return`
        # (the function, its arguments, the functions defined by then)
        self._called: list[tuple[str, list[str], frozenset[str]]] = []
        self._runs_arguments: dict[str, set[int]] = {}  # function -> the shifts before each `"$@"`
        self._shifts: dict[str, int] = {}
        self._unset: set[str] = set()
        self._runs_here = False                         # the command being read runs, in this shell, if reached
        self._ahead: set[str] = set()                   # variables assigned ahead of that command, for it alone
        self._function: tuple[str, int] | None = None   # the body being read: (name, when it began)
        self._opening: str | None = None                # a function named, its `{` not yet read
        self._leans: list[int] = []                     # bodies that run git where the line stood
        self._moves: list[int] = []                     # when the line's own shell moved
        self._removed: tuple[str, tuple[str, ...]] | None = None   # a folder just removed, and where
        self._sure = False                              # the command being read runs whatever ran before it
        self._where: tuple[str, ...] = ()               # the compounds the command being read stands in
        self._now = 0
        if "mktemp.XXXXXX" in code or DEFAULT_ASSIGNED.search(code) or SPELLED_BY_CODE.search(code):
            raise Unvouched
        self._read(shell_tokens(plain_mktemp(code)), Level(), own_shell=True)
        if self._opening:
            raise Unvouched
        self._close()

    def _read(self, tokens: list[tuple], first: Level, *, own_shell: bool, outer: tuple = ()) -> None:
        levels = [first]
        words: list[str] = []
        redirects: list[tuple[str, str]] = []
        inner: list[str] = []       # the command lines inside the words, read with the command that holds them
        before, at = "", 0
        while at < len(tokens):
            token = tokens[at]
            if token[0] == "word":
                words.append(token[1])
            elif token[0] == "inner":
                inner.append(token[1])
            elif token[0] == "redirect" and at + 1 < len(tokens):
                at += 1
                if tokens[at][0] == "heredoc":
                    body = tokens[at][1][0]
                    if SUBSCRIPT_RUNS.search(str(body or "")):
                        raise Unvouched
                    if getattr(body, "expands", False):
                        self._expansion(body)
                redirects.append((token[1], tokens[at][1] if tokens[at][0] == "word" else ""))
            elif token[0] != "break" or words or redirects:
                operator = token[1] if token[0] == "control" else ";"
                # `((` has the shell evaluate what follows as arithmetic
                if operator in ("&", ";;") or (operator == "(" and tokens[at - 1:at] == [("control", "(")]):
                    raise Unvouched
                if operator == "(" and len(words) == 1 and not redirects \
                        and tokens[at + 1:at + 2] == [("control", ")")]:
                    if self._function or words[0] in PLAIN_COMMANDS | READ_COMMANDS:
                        raise Unvouched
                    self._opening = str(words[0])
                    self._functions.add(self._opening)
                    words, at = [], at + 2
                    continue
                if operator == "(":
                    # a function's body is read as one only where braces hold it
                    if (self._opening and not words) or redirects or any(word not in LEADING_WORDS for word in words):
                        raise Unvouched
                    self._command((words, [], inner), before, operator, levels, own_shell and len(levels) == 1, outer)
                    words, inner = [], []
                    levels.append(Level(levels[-1].stand, levels[-1].stood))
                    before = operator
                else:
                    self._command((words, redirects, inner), before, operator, levels,
                                  own_shell and len(levels) == 1, outer)
                    if operator == ")":
                        if len(levels) == 1 or levels.pop().frames:
                            raise Unvouched
                    before = operator
                    words, redirects, inner = [], [], []
            at += 1
        self._command((words, redirects, inner), before, "", levels, own_shell and len(levels) == 1, outer)
        if len(levels) != 1 or levels[0].frames:
            raise Unvouched

    def _command(self, command: tuple[list[str], list[tuple[str, str]], list[str]], before: str, after: str,
                 levels: list[Level], top: bool, outer: tuple) -> None:
        words, redirects, inner = command
        level = levels[-1]
        only_empties = words == [":"]
        names_who = len(words) == 2 and words[0] == "printf" and bool(IDENTITY_TEXT.fullmatch(words[1]))
        self._now += 1
        if any(GIT_DATA.search(word) for word in [*words, *(target for _, target in redirects)]):
            raise Unvouched
        for word in [*words, *(target for _, target in redirects)]:
            if isinstance(word, str) and SUBSCRIPT_RUNS.search(word):
                raise Unvouched
            if getattr(word, "expands", False):
                self._expansion(word)
        words, negated = list(words), False
        while words and words[0] in LEADING_WORDS:
            keyword = words.pop(0)
            if keyword == "if":
                level.frames.append("if")
                level.opened.append(self._now)
            elif keyword == "{":
                if self._opening:
                    # a call names the function only where its definition certainly ran, once, in this shell
                    if not top or level.frames or before not in STATEMENT_STARTS or self._opening in self._defined:
                        raise Unvouched
                    self._function = (self._opening, self._now)
                level.frames.append("function" if self._opening else "group")
                level.opened.append(self._now)
                if self._opening:
                    self._body = outer + tuple(part for one in levels for part in (id(one), *one.opened))
                    self._local, self._set_on_return = set(), None
                self._opening = None
            elif keyword in ("}", "fi", "done"):
                if not level.frames:
                    raise Unvouched
                level.opened.pop()
                if level.frames.pop() == "function":
                    if after in ("|", "|&"):
                        raise Unvouched
                    self._defined[self._function[0]] = self._set_by_body() \
                        if self._set_on_return is None else self._set_on_return
                    self._function = None
            negated = negated or keyword == "!"
        if self._opening and words:
            raise Unvouched
        self._context = outer + tuple(part for one in levels for part in (id(one), *one.opened))
        for code in inner:
            self._read(shell_tokens(code), Level(level.stand, level.stood), own_shell=False, outer=self._context)
        self._context = outer + tuple(part for one in levels for part in (id(one), *one.opened))
        guarded, level.guarded = level.guarded, None
        if guarded is not None and before == "||" and words[:1] == ["exit"] and after in (";", ""):
            level.stand, level.stood, level.chained = guarded, self._now, False
        if words[:1] == ["for"]:
            if len(words) < 4 or words[2] != "in":
                raise Unvouched
            self._sure = top and not level.frames and before in STATEMENT_STARTS
            level.frames.append("for")
            level.opened.append(self._now)
            self._context += (self._now,)
            self._firm = True
            self._assign(str(words[1]), [str(word) for word in words[3:]])
            words = []
        for operator, target in redirects:
            if operator in (">", ">>", ">|", "&>", "&>>", "<>") or (operator == ">&" and not target.isdigit()):
                emptied = only_empties and operator == ">"
                self._write(target, emptied, names_who)
                if not emptied:
                    self._filled.append(target)
        runs_always = top and not level.frames and before in STATEMENT_STARTS and after not in ("|", "|&")
        # words that are all assignments, or an export of them, stay set: an assignment ahead of a command does not
        stays = all(ASSIGNMENT.fullmatch(word) for word in words[words[:1] == ["export"]:])
        self._sure = runs_always and stays
        self._runs_here = before in STATEMENT_STARTS and after not in ("|", "|&")
        self._firm = stays and self._runs_here
        self._ahead = set()
        while words and ASSIGNMENT.fullmatch(words[0]):
            self._ahead.add(words[0].partition("=")[0].rstrip("+"))
            self._set(words.pop(0))
        if self._removed is not None and words:
            folder, where = self._removed
            if before != ";" or where != tuple(level.frames) or words[:2] != ["git", "init"] \
                    or not set(operands_of(words[2:], INIT_VALUED)[1]) <= SURE_INIT_OPTIONS \
                    or [self._plain(word) for word in operands_of(words[2:], INIT_VALUED)[0]] != [folder]:
                raise Unvouched
            self._removed = None
        if words:
            self._where = tuple(level.frames)
            self._program(words, redirects, (before, after, negated, top), level)
        if level.chained and after != "&&":
            level.stand, level.chained = None, False

    def _program(self, words: list[str], redirects: list[tuple[str, str]], place: tuple[str, str, bool, bool],
                 level: Level) -> None:
        name, args = words[0], words[1:]
        if name == "$@":
            if not self._function:
                raise Unvouched
            self._runs_arguments.setdefault(self._function[0], set()).add(self._shifts.get(self._function[0], 0))
            return
        if getattr(name, "expands", False) or "/" in name:
            raise Unvouched
        fed = [operator for operator, _ in redirects if operator in ("<", "<<", "<<-", "<<<")]
        if name == "cd":
            self._cd(args, place, level)
        elif name == "git":
            self._git(args, place, level)
        elif name in ("bash", "sh"):
            # a file of code is read by the hook as far as it can be: its own words say nothing here
            if args and not self._may_be_option(args[0]):
                self._ran.append(args[0])
            elif not args and fed == ["<"]:
                self._ran += [target for operator, target in redirects if operator == "<"]
            else:
                raise Unvouched
        elif name in ("python", "python3"):
            # code written on the line is not read: only a file of code is run
            if (fed and fed != ["<"]) or not args or self._may_be_option(args[0]):
                raise Unvouched
            self._ran.append(args[0])
        elif name == "env":
            while args[:1] == ["-u"] and len(args) > 1:
                args = args[2:]
            while args and ASSIGNMENT.fullmatch(args[0]):
                self._set(args.pop(0))
            if not args or args[0] not in ENV_STARTS:
                raise Unvouched
            self._program(args, redirects, place, level)
        elif name in ("export", "local", "readonly", "unset"):
            for word in args:
                if not re.fullmatch(r"[A-Za-z_]\w*(\+?=.*)?", word, re.S):
                    raise Unvouched
                if ASSIGNMENT.fullmatch(word):
                    self._set(word)
                elif name in ("local", "unset"):
                    self._assign(str(word), [""])
                if name == "local":
                    self._local.add(word.partition("=")[0].rstrip("+"))
                elif name == "unset":
                    self._unset.add(str(word))
        elif name in PLAIN_COMMANDS or name in READ_COMMANDS:
            self._file_command(name, args)
        elif name in self._functions:
            self._called.append((str(name), args, frozenset(self._defined)))
            # what the function sets whenever it comes back is set after a call that certainly runs
            if self._runs_here:
                for variable in self._defined.get(str(name), set()) - self._ahead:
                    self._sure_sites.setdefault(variable, []).append(self._context)
        else:
            raise Unvouched

    def _may_be_option(self, word: str, alone: bool = True, seen: frozenset[str] = frozenset()) -> bool:
        """Whether a word may reach its program as an option: written as one, or a variable or a
        substitution that is not known to start a path."""
        if word.startswith("-") or (seen and re.search(r"\s-", word) and not UNKNOWN.search(word)):
            return True
        leading = VARIABLE.match(word)
        if not leading:
            return alone and bool(ONE_SUBSTITUTION.fullmatch(word) or ONE_VARIABLE.fullmatch(word))
        name = leading.group(1) or leading.group(2)
        if name in seen or name not in self._assigned:
            return name != "HOME" and alone and leading.end() == len(word)
        return any(self._may_be_option(value, alone and leading.end() == len(word), seen | {name})
                   for site in self._assigned[name] for value in site)

    def _file_command(self, name: str, args: list[str]) -> None:
        """A command that writes no file but the ones its words name, in the forms that are read."""
        options = [word for word in args if word.startswith("-") and word != "-"]
        operands = [word for word in args if word not in options]
        # where an option changes what a program writes, a word that may turn into one is not read
        placed = args[2:] if name == "ln" else args     # what `ln` links to is only the text of the link
        if name in ("sed", "sort", "set", "chmod", "touch", "rm", "cp", "ln") \
                and any(not word.startswith("-") and self._may_be_option(word) for word in placed):
            raise Unvouched
        if name == "printf":
            refused = bool(args) and (args[0].startswith("-v") or
                                      (not args[0].startswith("-") and self._may_be_option(args[0])))
        elif name == "sed":
            refused = not set(options) <= {"-n", "-E", "-r"} or not operands or not SED_PLAIN.fullmatch(operands[0])
        elif name == "sort":
            refused = not all(SORT_OPTIONS.fullmatch(word) for word in options)
        elif name == "set":
            refused = not all(SET_WORDS.fullmatch(word) for word in args)
        elif name in ("[[", "[", "test"):
            refused = self._evaluates(name, args)
        elif name == "trap":
            removed = TRAP_REMOVES.fullmatch(args[0]) if len(args) == 2 and args[1] == "EXIT" else None
            refused = removed is None
            if removed:
                self._change(f"${removed[1]}")
                self._paths.append(f"${removed[1]}")
        elif name == "shift":
            # the words `"$@"` stands for are told only where every shift of a function is certain and takes one
            refused = bool(args) or bool(self._function) \
                and (self._where != ("function",) or not self._runs_here)
            if self._function:
                self._shifts[self._function[0]] = self._shifts.get(self._function[0], 0) + 1
        elif name == "mktemp":
            refused = any("/" in word for word in args) or not set(options) <= {"-d", "-q", "-t", "--directory"}
        elif name == "mkdir":
            refused = not set(options) <= {"-p"}
            for word in operands:
                self._change(word)
        elif name == "chmod":
            refused = args[:1] not in (["+x"], ["u+x"], ["a+x"])
            for word in [] if refused else args[1:]:
                self._change(word)
        elif name == "touch":
            refused = bool(options)
            for word in operands:
                self._write(word, False, False)
        elif name == "rm":
            refused = False
            for word in operands:
                self._change(word)
            if any(word.startswith("--") or set(word) & set("rRd") for word in options):
                refused = len(operands) != 1
                self._removed = None if refused else (self._plain(operands[0]), self._where)
        elif name == "cp":
            refused = bool(options) or len(operands) < 2
            for source in [] if refused else operands[:-1]:
                base = source.rstrip("/").rsplit("/", 1)[-1]
                refused = refused or "$" in base or base in ("", ".", "..") or getattr(source, "globs", False)
                inside = f"{operands[-1].rstrip('/')}/{base}"
                self._write(operands[-1], False, False)
                self._write(inside, False, False)
                self._copies += [(source, operands[-1]), (source, inside)]
        elif name == "ln":
            refused = len(args) != 3 or args[0] != "-s"
            if not refused:
                self._known(args[2])
                self._links.append((args[2], self._function_name()))
                self._copies.append((args[1], args[2]))
        elif name == "return":
            refused = False
            if self._function and self._set_on_return is None:
                self._set_on_return = self._set_by_body()
        else:
            refused = False
        if refused:
            raise Unvouched

    def _function_name(self) -> str | None:
        return self._function[0] if self._function else None

    def _set_by_body(self) -> set[str]:
        """The variables the body being read has set so far on every way through it, its own aside."""
        return {name for name, sites in self._sure_sites.items() if self._body in sites} - self._local

    def _is_sure(self, name: str) -> bool:
        """Whether a variable is set for certain by here: in this shell and compound, or one around it."""
        return any(self._context[:len(site)] == site for site in self._sure_sites.get(name, []))

    def _known(self, word: str) -> None:
        """A word that names what the line changes is spelled only with variables set for certain
        before it (`~` is HOME): else what it names as the line runs cannot be told."""
        names = NAMES_IN.findall(word) + (["HOME"] if word.startswith("~") else [])
        if not all(self._is_sure(name) for name in names):
            raise Unvouched

    def _write(self, word: str, emptied: bool, names_who: bool) -> None:
        if word not in SINKS:
            self._known(word)
            self._written.append((word, emptied, names_who, self._function_name()))

    def _change(self, word: str) -> None:
        self._known(word)
        self._changed.append((word, self._function_name()))

    def _expansion(self, text: str) -> None:
        """A word or a heredoc's body the shell fills in: nothing in it may have the shell evaluate a
        value (EVALUATES), and arithmetic only of the plain form (ARITHMETIC)."""
        plain = ARITHMETIC.findall(text)
        if EVALUATES.search(text) or text.count("$((") != len(plain):
            raise Unvouched
        self._counted |= {name for inside in plain for name in re.findall(r"\b[A-Za-z_]\w*", inside)}

    @staticmethod
    def _evaluates(name: str, args: list[str]) -> bool:
        """Whether a test may have the shell evaluate an operand: `[[ x -eq y ]]`, `test -v 'a[…]'`,
        or an expansion of `[` and `test` that may give the `-v` itself: one the shell splits, or one
        standing where an operator stands, ahead of another."""
        if name == "[[":
            return bool(set(args) & ARITHMETIC_TESTS)
        filled = [getattr(word, "expands", True) for word in args]
        return "-v" in args or any(getattr(word, "splits", True) for word in args) \
            or any(first and second for first, second in zip(filled, filled[1:]))

    def _cd(self, args: list[str], place: tuple[str, str, bool, bool], level: Level) -> None:
        before, after, negated, top = place
        if "function" in level.frames:
            raise Unvouched
        if top:
            self._moves.append(self._now)
        level.stand, level.chained = None, False
        if len(args) != 1 or args[0].startswith("-") or ".." in args[0].split("/") or level.frames or negated \
                or before in ("|", "|&", "||"):
            return
        if not self._names_a_folder(args[0]):
            return
        target = self._plain(args[0])
        if after == "&&":
            level.stand, level.stood, level.chained = target, self._now, True
        elif after == "||" and before in STATEMENT_STARTS:
            level.guarded = target
        elif after in (";", "") and before in STATEMENT_STARTS and target in self._made_certainly:
            level.stand, level.stood = target, self._now
            self._stood_bare = True
        else:
            return
        self._paths.append(args[0])

    def _names_a_folder(self, word: str) -> bool:
        """Whether a word, as the line has set its variables by here, is a folder from the root: not
        empty, not one read from where the command stands."""
        spelled = self._spelled(word)
        return bool(spelled) and all(path.startswith(("/", IN_FRESH)) for path in spelled)

    def _git(self, args: list[str], place: tuple[str, str, bool, bool], level: Level) -> None:
        before, after, _, top = place
        runs_always = top and not level.frames and before in STATEMENT_STARTS and after not in ("|", "|&")
        folder = ""
        while args and args[0].startswith("-"):
            if len(args) < 2 or not (args[0] == "-C" or (args[0] == "-c" and
                                                         args[1].split("=", 1)[0].lower() in OWN_IDENTITY_KEYS)):
                raise Unvouched
            if args[0] == "-C":
                if not args[1]:
                    raise Unvouched
                self._paths.append(args[1])
                folder = self._under(folder, args[1])
            args = args[2:]
        if not args or args[0] not in OWN_GIT_COMMANDS:
            raise Unvouched
        sub, rest = args[0], args[1:]
        if any(word.startswith(GIT_REACHES_OUT) or (sub == "ls-remote" and word.startswith("-u")) for word in rest):
            raise Unvouched
        moves_data = False
        if sub in ("init", "clone"):
            allowed, valued = (OWN_INIT_OPTIONS, INIT_VALUED) if sub == "init" else (OWN_CLONE_OPTIONS, CLONE_VALUED)
            operands, options = operands_of(rest, valued)
            if not options <= allowed or len(operands) > (1 if sub == "init" else 2) \
                    or (sub == "clone" and len(operands) != 2):
                raise Unvouched
            self._paths += operands
            made = self._under(folder, operands[-1]) if operands else folder
            if not made:
                raise Unvouched
            self._made.append((sub, made))
            if sub == "init" and not folder and options <= SURE_INIT_OPTIONS and top and not level.frames \
                    and before in STATEMENT_STARTS and after in (";", ""):
                self._made_certainly.add(self._plain(made))
        elif sub == "remote" and rest not in ([], ["-v"]):
            if len(rest) != 3 or rest[0] != "add" or any(word.startswith("-") for word in rest):
                raise Unvouched
            if not runs_always:
                raise Unvouched
            if "/" in rest[2]:
                self._paths.append(rest[2])
            self._remotes.append((folder or level.stand or "", str(rest[1])))
            moves_data = True
        elif sub == "config":
            if written := key_write(rest):
                flags, positional = written
                key = positional[0].lower() if positional else ""
                if not flags <= OWN_CONFIG_FLAGS or len(positional) != 2 \
                        or not (key in OWN_IDENTITY_KEYS or positional[1] in OWN_KEY_VALUES.get(key, ())):
                    raise Unvouched
                moves_data = True
            elif {"--unset", "--unset-all", "unset"} & set(rest):
                moves_data = True       # a repository's own hooks path taken away (returns_to_global_hooks)
            elif not {word for word in rest if word.startswith("-")} <= CONFIG_ONLY_READS:
                raise Unvouched
        elif sub == "push":
            operands, options = operands_of(rest, frozenset())
            if not options <= OWN_PUSH_OPTIONS:
                raise Unvouched
            self._paths += [word for word in operands[:1] if "/" in word or word.startswith((".", "~", "$"))]
            moves_data = True
        elif sub in ("commit", "add") or (sub == "branch" and any(not word.startswith("-") for word in rest)) \
                or (sub == "tag" and rest and not {"-l", "--list"} & set(rest)):
            moves_data = True
        if any(self._may_be_option(word) for word in rest if not word.startswith("-")):
            raise Unvouched
        # a call that writes names a fresh folder, or runs where a `cd` certainly left it in one
        if moves_data and not (folder and self._names_a_fresh_folder(folder)):
            if folder or level.stand is None or not self._names_a_fresh_folder(level.stand):
                raise Unvouched
            if self._function and level.stood < self._function[1]:
                self._leans.append(self._function[1])

    def _names_a_fresh_folder(self, word: str) -> bool:
        spelled = self._spelled(word)
        return bool(spelled) and all(path.startswith(IN_FRESH) for path in spelled)

    @staticmethod
    def _under(folder: str, path: str) -> str:
        """`path` as git reads it after `-C folder`."""
        return path if not folder or path.startswith(("/", "~", "$")) else f"{folder}/{path}"

    @staticmethod
    def _plain(word: str) -> str:
        return re.sub(r"\$\{([A-Za-z_]\w*)\}", r"$\1", word)

    def _set(self, assignment: str) -> None:
        name, _, value = assignment.partition("=")
        if name.endswith("+"):
            self._assign(name[:-1], ["$"])
        else:
            self._assign(name, [value])

    def _assign(self, name: str, values: list[str]) -> None:
        if BARRED_NAMES.fullmatch(name) and values != [""]:
            raise Unvouched
        if self._firm and all(self._is_sure(behind) for value in values for behind in NAMES_IN.findall(value)):
            self._sure_sites.setdefault(name, []).append(self._context)
        if any(ONE_POSITIONAL.search(value) for value in values):
            self._positional[name] = self._function_name()
        self._assigned.setdefault(name, []).append(values)
        if not self._sure:
            self._uncertain.add(name)

    def _spelled(self, word: str, seen: frozenset[str] = frozenset(), *,
                 parameters: bool = False) -> list[str] | None:
        """Every path a word may stand for, as the line sets its variables; a folder `mktemp -d`
        makes is IN_FRESH and the variable's name, and with `parameters` a `$1` is the part "\1". None
        where that cannot be told."""
        if parameters:
            word = ONE_POSITIONAL.sub("\1", word)
        if word.startswith("~/") or word == "~":
            word = "$HOME" + word[1:]
        found = VARIABLE.search(word)
        if found is None:
            return None if UNKNOWN.search(word) else [os.path.normpath(word) if word else word]
        name = found.group(1) or found.group(2)
        if name in seen:
            return None
        values: list[str] = []
        for value in [value for site in self._assigned.get(name, []) for value in site]:
            if value and fresh_folder(value) is not None:
                values.append(IN_FRESH + name)
                continue
            spelled = self._spelled(value, seen | {name}, parameters=parameters) if value else None
            if spelled is None:
                return None
            values += spelled
        if name not in self._assigned and name == "HOME":
            values = [str(Path.home())]
        out: list[str] = []
        for value in values:
            rest = self._spelled(word[:found.start()] + value + word[found.end():], seen, parameters=parameters)
            if rest is None or len(out) > SPELLINGS:
                return None
            out += rest
        return out or None

    def _in_fresh(self, word: str, function: str | None) -> list[str]:
        """Every path a word that names what the line changes stands for, all of them in fresh folders;
        raises Unvouched where one may lie elsewhere. A `$1` may be a part of it inside a function,
        whose arguments are then read too (_close)."""
        paths = self._spelled(word, parameters=True)
        # a path with a blank in it is split into several where its expansion is not quoted
        if getattr(word, "globs", False) or not paths \
                or not all(path.startswith(IN_FRESH) and ".." not in path.split("/") and not BLANK.search(path)
                           for path in paths):
            raise Unvouched
        if any("\1" in path for path in paths):
            named = {self._positional[name] for name in self._names_behind([word]) if name in self._positional}
            named |= {function} if ONE_POSITIONAL.search(word) else set()
            if None in named:
                raise Unvouched
            self._positional_functions |= named
        return paths

    def _names_behind(self, words: list[str]) -> set[str]:
        """The variables the words are spelled with, and those their values are spelled with."""
        found: set[str] = set()
        waiting = [name for word in words for name in NAMES_IN.findall(word)]
        while waiting:
            name = waiting.pop()
            if name not in found:
                found.add(name)
                waiting += [behind for site in self._assigned.get(name, []) for value in site
                            for behind in NAMES_IN.findall(value)]
        return found

    def _close(self) -> None:
        """What is told only once the whole line is read."""
        if self._removed is not None:
            raise Unvouched
        # `unset` takes a function away where no variable has its name: the call then starts a program
        if self._unset & self._functions:
            raise Unvouched
        handed: list[tuple[str, list[str]]] = [(name, args) for name, args, _ in self._called]
        for name, args, defined in self._called:
            for shifts in self._runs_arguments.get(name, ()):
                # which word runs is told only where each word shifted away stays one word
                if any(getattr(word, "splits", True) or getattr(word, "globs", False) for word in args[:shifts]):
                    raise Unvouched
                run = args[shifts:]
                if run and (run[0] in self._runs_arguments or run[0] not in RUNNABLE_COMMANDS | defined
                            or (run[0] in ("[[", "[", "test") and self._evaluates(run[0], run[1:]))):
                    raise Unvouched
                if run:
                    handed.append((str(run[0]), run[1:]))
        if self._leans and any(moved > min(self._leans) for moved in self._moves):
            raise Unvouched
        # a folder named by a variable is the one the walker reads only while the line sets it once
        for name in self._names_behind([*self._paths, *(made for _, made in self._made),
                                        *(word for word, _ in self._links)]):
            if len(self._assigned.get(name, [])) > 1 or name in self._uncertain:
                raise Unvouched
        if self._stood_bare and set(self._assigned) & {"GIT_CONFIG_GLOBAL", *SETTINGS_NAMES}:
            raise Unvouched
        for name in self._counted:
            values = [value for site in self._assigned.get(name, []) for value in site]
            if not values or not all(A_NUMBER.fullmatch(value) for value in values):
                raise Unvouched
        for word in self._paths:
            if ".." in word.split("/") or getattr(word, "globs", False) \
                    or any(".." in path.split("/") for path in self._spelled(word) or []):
                raise Unvouched
        made: list[tuple[str, str]] = []
        for kind, word in self._made:
            spelled = self._spelled(word)
            if spelled is None or not all(path.startswith(IN_FRESH) for path in spelled):
                raise Unvouched
            made += [(kind, path) for path in spelled]
        folders = [path for _, path in made]
        # a clone is made once: `git clone` gives its remote, which a second making would not replace
        if any(kind == "clone" and folders.count(path) > 1 for kind, path in made):
            raise Unvouched
        remotes: list[tuple[str, str]] = []
        for word, name in self._remotes:
            spelled = self._spelled(word)
            if spelled is None:
                raise Unvouched
            remotes += [(path, name) for path in spelled]
        if len(set(remotes)) != len(remotes):
            raise Unvouched
        self._close_written(folders)
        # what a function is handed as a part of a path climbs out of no folder and stays one word
        for name, args in handed:
            for word in args if name in self._positional_functions else []:
                spelled = self._spelled(word)
                if getattr(word, "globs", False) or spelled is None \
                        or any(".." in path.split("/") or BLANK.search(path) for path in spelled):
                    raise Unvouched
        # a file the line fills with text of its own and runs is code the hook has not read
        filled = {self._file_name(word) for word in self._filled if word != "/dev/null"}
        for _ in self._copies:
            filled |= {self._file_name(end) for source, end in self._copies if self._file_name(source) in filled}
        for word in self._ran:
            name = self._file_name(word)
            if filled and (name is None or name in filled):
                raise Unvouched

    def _file_name(self, word: str) -> str | None:
        """The last part of the path a word names, through the variables that stand for all of it."""
        for _ in range(len(self._assigned) + 1):
            whole = VARIABLE.fullmatch(word)
            sites = self._assigned.get(whole.group(1) or whole.group(2), []) if whole else []
            if len(sites) != 1 or len(sites[0]) != 1:
                break
            word = sites[0][0]
        name = word.rsplit("/", 1)[-1]
        return None if not name or "$" in name or "`" in name else name

    def _close_written(self, folders: list[str]) -> None:
        """Every file written, removed, made or linked lies in a fresh folder, none where a repository
        is made, above it, in its settings or under a link."""
        shared = [value for site in self._assigned.get("GIT_CONFIG_GLOBAL", []) for value in site if value]
        settings = [path for value in shared for path in self._in_fresh(value, None)]
        links = [path for word, function in self._links for path in self._in_fresh(word, function)]
        touched = [path for word, function in self._changed for path in self._in_fresh(word, function)]
        for word, emptied, names_who, function in self._written:
            for path in self._in_fresh(word, function):
                folder, name = os.path.dirname(path), os.path.basename(path).lower()
                if GIT_DATA.search(path) or (folder in folders and name in SETTINGS_FILES) \
                        or any(made == path or made.startswith(path + "/") for made in folders) \
                        or any(path.startswith(made + "/") and "hooks" in path[len(made):].lower().split("/")
                               for made in folders):
                    raise Unvouched
                if path in settings or name == ".gitconfig" or path.endswith("/git/config"):
                    if not (emptied or names_who):
                        raise Unvouched
                    self.settings_moved = self.settings_moved or not emptied
                touched.append(path)
        touched += [path for word in self._paths for path in self._spelled(word) or []]
        for at, link in enumerate(links):
            if any(path == link or path.startswith(link + "/")
                   for path in [*touched, *folders, *links[:at], *links[at + 1:]]) \
                    or any(link.startswith(made + "/") for made in folders):
                raise Unvouched

    def vouched(self) -> Vouched:
        moved = any(name in self._assigned and any(site != [""] for site in self._assigned[name])
                    for name in SETTINGS_NAMES)
        return Vouched(True, not (moved or self.settings_moved))


@functools.lru_cache(maxsize=None)
def vouched_for(command: str, cwd: str) -> Vouched:
    """How far the repositories made by a command line and the shell scripts it runs may count as its
    own (MadeLine). A line that makes no folder with `mktemp` makes none, and is not read."""
    codes = [command]
    waiting = [(command, cwd, 0)]
    while waiting:
        code, here, depth = waiting.pop()
        for program, script, folder in ran_scripts(code, here) if depth < NESTED else []:
            if SHELL_CODE.fullmatch(program) and script not in codes:
                codes.append(script)
                waiting.append((script, folder, depth + 1))
    if not any("mktemp" in code for code in codes):
        return VOUCHED
    if set(repository_variables()) & set(os.environ):
        return UNVOUCHED
    try:
        lines = [MadeLine(code) for code in codes]
    except Exception:  # noqa: BLE001 — a hook that dies lets the call through: what cannot be read is not vouched for
        return UNVOUCHED
    return functools.reduce(Vouched.both, (line.vouched() for line in lines), VOUCHED)


class OwnRepositories:
    """The repositories a command line makes for itself in a folder `mktemp -d` made: with `git init`,
    or `git clone` from one of them. What it commits, configures and pushes between them stays in that
    folder, as far as the whole line is vouched for (Vouched)."""

    def __init__(self, folders: set[str], vouched: Vouched) -> None:
        self.vouched = vouched
        self._folders = folders     # the walker's fresh folders, filled as it reads
        # a repository the line made -> its remotes (name -> path, None for one not known); None for a
        # clone of something the line did not make
        self._made: dict[str, dict[str, Path | None] | None] = {}

    def _fresh(self, path: Path) -> bool:
        return any(str(path) == folder or str(path).startswith(folder + "/") for folder in self._folders)

    def _key(self, path: Path) -> str | None:
        """`path` as a repository the line made, or None. The folder itself, not one under it: a `cd`
        to a folder that is not there leaves git in the repository it stood in."""
        if not self._made or not self.vouched.holds or not self._fresh(path):
            return None
        return str(path) if str(path) in self._made else None

    def stand_in(self, name: str, words: list[str]) -> str | None:
        """The one folder a name stands for that a `for` sets to each of `words` in turn, where every
        word is a folder written out inside a fresh folder; else None. It is a name of its own in
        that fresh folder: a repository made under it is made in each."""
        places = [real(word) for word in words
                  if word.startswith(("/", "~")) and not UNKNOWN.search(word) and not GLOB.search(word)]
        if not self.vouched.holds or not words or len(places) != len(words) \
                or not all(self._fresh(place) for place in places):
            return None
        return f"{next(f for f in sorted(self._folders) if str(places[0]).startswith(f))}/for.{name}"

    def holds(self, path: Path) -> bool:
        """Whether `path` is a repository the line made, and no clone of something from outside."""
        key = self._key(path)
        return key is not None and self._made[key] is not None

    def follow(self, repo: Path, subcommand: str, arguments: list[str]) -> None:
        """Note what a `git` call run in `repo` makes: a repository, a clone, a remote, a worktree."""
        if subcommand == "init":
            operands, options = operands_of(arguments, INIT_VALUED)
            target = real(operands[0], str(repo)) if operands else repo
            if self._fresh(target) and names_one_of(options, frozenset(("--separate-git-dir",))):
                self._made[str(target)] = None
            elif self._fresh(target):
                self._made.setdefault(str(target), {})
        elif subcommand == "clone":
            self._follow_clone(repo, arguments)
        elif subcommand == "remote":
            self._follow_remote(repo, arguments)

    def _follow_clone(self, repo: Path, arguments: list[str]) -> None:
        operands, options = operands_of(arguments, CLONE_VALUED)
        if not operands:
            return
        source = self._local(operands[0], repo)
        folder = operands[1] if len(operands) > 1 else os.path.basename(operands[0].rstrip("/")).removesuffix(".git")
        target = real(folder, str(repo))
        if not self._fresh(target):
            return
        if source is None or not self.holds(source) or not options <= OWN_CLONE_OPTIONS:
            self._made[str(target)] = None
            return
        named = next((arguments[at + 1] for at, word in enumerate(arguments[:-1]) if word in ("-o", "--origin")),
                     next((word.partition("=")[2] for word in arguments if word.startswith("--origin=")), "origin"))
        self._made.setdefault(str(target), {named: source})

    def _follow_remote(self, repo: Path, arguments: list[str]) -> None:
        key = self._key(repo)
        remotes = self._made[key] if key is not None else None
        operands, _ = operands_of(arguments, REMOTE_ADD_VALUED)
        if remotes is None or len(operands) < 2:
            return
        if operands[0] == "add" and len(operands) > 2:
            # the first definition stands: git refuses to add a name that is there
            remotes.setdefault(operands[1], self._local(operands[2], repo))
        elif operands[0] in ("set-url", "rename", "remove", "rm"):
            remotes.update(dict.fromkeys(operands[1:]))

    @staticmethod
    def _local(address: str, repo: Path) -> Path | None:
        """The path an address of a repository names on this machine, or None (a URL, `host:path`, a
        word still to be written out)."""
        if "://" in address or REMOTE.match(address) or UNKNOWN.search(address):
            return None
        return real(address, str(repo))

    def push_stays(self, repo: Path, arguments: list[str]) -> bool:
        """Whether a `git push` run in `repo` sends to a repository the line made: named by its path,
        or by a remote the line gave a repository it made (`git remote add`, a clone's `origin`)."""
        if not self._made or not self.vouched.pushes:
            return False
        named = push_options.remote(arguments)
        if named is None:
            return False
        key = self._key(repo)
        remotes = (self._made[key] or {}) if key is not None else {}
        if named in remotes:
            place = remotes[named]
        elif named.startswith(("/", "./", "../", "~")):
            place = self._local(named, repo)
        else:
            return False
        return place is not None and self.holds(place)


class Walk(NamedTuple):
    """What send_places reads of a command line, and what the line keeps to the repositories it makes."""

    sends: tuple[tuple[Path, list[str]], ...]
    unread: tuple[str, ...]
    skipping: tuple[str, ...]
    forcing: tuple[tuple[Path, str, str], ...]
    outside: tuple[tuple[Path, list[str]], ...]     # the sends not made in a repository the line made
    kept_pushes: int        # pushes to a repository the line made: no sends
    own_key_writes: int     # guard key writes of this line itself, into a repository it made
    other_key_writes: int   # its other guard key writes


def send_places(command: str, cwd: str, depth: int = 0, given: tuple[tuple[str, str], ...] = ()) -> tuple[
        tuple[tuple[Path, list[str]], ...], tuple[str, ...], tuple[str, ...], tuple[tuple[Path, str, str], ...]]:
    """(every send in a command -- git commit / push, a sending gh call -- as (repository it runs
    in, arguments naming its destination for corpus-scan), the words that leave a send's folder
    to be known only as the command runs, the commits whose options switch their hooks off
    (commit_options), the pushes that force their refs (push_options) as (repository it runs in,
    the URL it sends to, the form that forces it), wherever they stand). A commit stays local, so
    its arguments are empty.

    The command is read in order, following where it stands: `cd`, `pushd` / `popd` and a
    `( ... )` subshell move it, and each git runs where the command stands at that point, moved
    again by its own `-C`. So `cd a; cd b && git push` pushes from b, and `(cd a); git commit`
    commits where it started. A shell's -c string, and a shell script the command runs from a file
    (script_files), is read the same way from where it runs.

    A variable the command line set to a literal before (`W=/a/b; cd $W`) is written out, and one
    of the session's environment (`$HOME`) too. A folder still spelled with a variable or a
    substitution after that (`cd $W` with W set elsewhere, `git -C "$(...)"`) cannot be read: a
    send that stands there goes to the second list, until a `cd` to a folder written out.

    A push to a repository the line itself made in a folder of `mktemp -d` (OwnRepositories) is no
    send: it leaves nothing outside that folder.

    A call of the hook reads each command line from each folder once, and names each send once."""
    return walked(command, cwd, depth, given, VOUCHED)[:4]


@functools.lru_cache(maxsize=None)
def walked(command: str, cwd: str, depth: int, given: tuple[tuple[str, str], ...], outer: Vouched) -> Walk:
    """send_places, with what the line keeps to the repositories it makes (Walk). `outer`: how far
    the line that runs this one is vouched for."""
    vouched = outer.both(vouched_for(command, cwd))
    command = in_run_order(plain_mktemp(command))
    try:
        # Python written into the command is no command line: a quote it leaves open turns the words
        # into plain spaces, and a shell line quoted inside it would be read as a send.
        words = shell_words(UNQUOTED_MKTEMP.sub(r'\1"\2"', shell_heredocs_as_code(command)), shell_only=True)
    except ValueError:
        return Walk((), (), (), (), (), 0, 0, 0)
    breaks = outgoing_module().SHELL_BREAK
    found: list[tuple[Path, list[str]]] = []
    outside: list[tuple[Path, list[str]]] = []
    kept_pushes = own_key_writes = other_key_writes = 0
    unread: list[str] = []
    skipping: list[str] = []
    forcing: list[tuple[Path, str, str]] = []
    # A shell script read from standard input (`bash < run.sh`): the words below drop redirections.
    for program, code, here in ran_scripts(command, cwd, fed_only=True) if depth < NESTED else []:
        if SHELL_CODE.fullmatch(program):
            read = walked(code, here, depth + 1, (), vouched)
            found += read.sends
            outside += read.outside
            kept_pushes += read.kept_pushes
            unread += read.unread
            skipping += read.skipping
            forcing += read.forcing
    standing = Standing(cwd, unknown_stays=False)
    # What the command that runs this code gave its variables (`X=/a bash s.sh`), unless the code may change it.
    # A shell that reads a file of code first (BASH_ENV, ENV) may change any of them before the script runs.
    starts_elsewhere = any(name in STARTUP_FILES for name, _ in given) or any(os.environ.get(n) for n in STARTUP_FILES)
    head = {} if starts_elsewhere else {name: value for name, value in given if not rebinds(command, name)}
    redefined = bool(REDEFINES_TEST.search(command))
    values: dict[str, str] = dict(head)
    # Folders a variable was set to by `$(mktemp -d)`: a commit there is judged where the folder lies;
    # a push from one has no remote the command shows, so its destination is not known before it runs.
    fresh: set[str] = set()
    own = OwnRepositories(fresh, vouched)
    # Names once given a value not known: a branch read before may have left it there, so a fresh
    # folder given later does not stand for it. Nor does it for a name that holds a value already.
    once_unknown: set[str] = set()
    looped: set[str] = set()    # names a `for` set to folders in fresh ones (OwnRepositories.stand_in)
    branches = Branches({} if redefined else head)
    lost: str | None = None            # the word that took the command where it cannot be read
    pushed: list[str | None] = []

    def filled(word: str) -> str:
        """The word with the variables this command line set to a literal, and the environment's, written out."""
        return os.path.expandvars(VARIABLE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), word))

    def unknown(place: str, before: str | None) -> str | None:
        """What leaves a folder unread once the command goes to `place` from where `before` left it."""
        if UNKNOWN.search(place):
            return place
        return None if place.startswith(("/", "~")) else before

    def loop_over(name: str, words: list[str]) -> None:
        """Follow `for name in words` where every word lies in a fresh folder; a later `for` of the same
        name over anything else leaves it unknown."""
        stands = own.stand_in(name, words) if not lost else None
        if stands is not None and name not in once_unknown and (name in looped or name not in values):
            values[name] = stands
            looped.add(name)
        elif name in looped:
            looped.discard(name)
            values.pop(name, None)
            once_unknown.add(name)

    def run(argv: list[str]) -> None:
        nonlocal lost, kept_pushes, own_key_writes, other_key_writes
        argv = branches.step(argv)
        if not branches.live():
            return
        argv = [filled(w) for w in argv]
        if argv[:1] == ["for"] and argv[2:3] == ["in"]:
            loop_over(argv[1], argv[3:])
        assigned = argv[argv[0] in DECLARES:] if argv else []
        if assigned and all(ASSIGNMENT.fullmatch(w) for w in assigned):
            # `W=/a/b` alone on its command (or after export / local): later words may spell it $W.
            for word in assigned:
                name, _, value = word.partition("=")
                folder = fresh_folder(value)
                if folder is not None and name not in once_unknown and name not in values:
                    values[name] = folder
                    fresh.update({folder, str(real(folder))})
                elif UNKNOWN.search(value):
                    values.pop(name, None)
                    once_unknown.add(name)
                else:
                    values[name] = value
            return
        # Skip what stands before the command: shell keywords (`do git push`), assignments
        # (`FOO=1 git ...`) and commands that run the next one (`sudo`, `env`, `nohup`, ...).
        chdir = None
        gives: dict[str, str] = {}
        while argv:
            if argv[0] in KEYWORDS or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", argv[0]):
                name, is_assignment, value = argv[0].partition("=")
                if is_assignment and argv[0] not in KEYWORDS and not UNKNOWN.search(value):
                    gives[name] = value
                argv = argv[1:]
            elif (wrapper := os.path.basename(argv[0])) in WRAPPERS:
                argv = argv[1:]
                while argv and argv[0].startswith("-") and argv[0] != "-":
                    flag, eq, value = argv[0].partition("=")
                    if flag in WRAPPER_VALUED.get(wrapper, ()) and not eq and len(argv) > 1:
                        value, argv = argv[1], argv[1:]
                    if wrapper == "env" and flag in ENV_CHDIR and value:
                        chdir = value
                    argv = argv[1:]
                    if wrapper == "env" and flag in ENV_SPLIT and value:
                        # `env -S "git push"` splits its value into the words it runs.
                        try:
                            argv = shlex.split(value) + argv
                        except ValueError:
                            argv = value.split() + argv
                if wrapper == "env" and argv[:1] == ["-"]:
                    argv = argv[1:]
            else:
                break
        if not argv:
            return
        if chdir is not None:
            # `env -C DIR cmd` runs cmd in DIR and leaves the line where it stood: `( cd DIR; cmd )`.
            standing.open(lost)
            run(["cd", chdir])
            run(argv)
            lost = standing.close()
            return
        argv, lines, nested = program_words(argv)     # past the programs the loop above does not know
        name, args = (os.path.basename(argv[0]), argv[1:]) if argv else ("", [])
        if name in ("cd", "pushd"):
            target = next((a for a in args if not a.startswith("-") or a == "-"), None)
            if name == "pushd":
                pushed.append(lost)
            lost = None if target is None else lost if target == "-" else unknown(target, lost)
        elif name == "popd" and pushed:
            lost = pushed.pop()
        if standing.move(name, args):
            return
        here = Path(standing.here)

        def inner(code: str) -> None:
            nonlocal kept_pushes
            if depth >= NESTED:
                return
            # A line that names BASH_ENV or ENV anywhere (`export BASH_ENV=…; X=… bash s.sh`) may have the
            # shell read a file of code first: the script is then not all it runs, and gets no value.
            handed = () if STARTUP_NAMED.search(command) else tuple(sorted(gives.items()))
            read = walked(code, str(here), depth + 1, handed, vouched)
            found.extend([] if lost else read.sends)
            outside.extend([] if lost else read.outside)
            kept_pushes += 0 if lost else read.kept_pushes
            unread.extend([lost] * (len(read.sends) + read.kept_pushes) if lost else [])
            unread.extend(read.unread)
            skipping.extend(read.skipping)
            forcing.extend([] if lost else read.forcing)

        for code in [*lines, *map(shlex.join, nested)]:
            inner(code)
        if not argv:
            return
        for program, code in script_files.ran(argv, str(here)):
            if SHELL_CODE.fullmatch(program):
                inner(code)
        script = script_files.ran_from_disk(argv, str(here))
        if script is not None and SHELL_CODE.fullmatch(script[0]):
            pass                        # the words run that file: they are not read as a command of their own
        elif name in SHELLS and "-c" in args[:-1]:
            inner(args[args.index("-c") + 1])
        elif name == "git":
            repo, i, place = here, 0, lost
            hooks_off = None
            elsewhere = False       # the call names its repository or its work tree apart from where it stands
            while i < len(args) and args[i].startswith("-"):
                flag, eq, value = args[i].partition("=")
                if flag in GIT_VALUED and not eq:
                    value, i = (args[i + 1] if i + 1 < len(args) else ""), i + 1
                elif flag.startswith("-c") and not flag.startswith("--") and len(flag) > 2:
                    flag, value = "-c", args[i][2:]
                if flag in ("-c", "--config-env") and value.lower().startswith(ONE_CALL_KEYS):
                    hooks_off = f"git {flag} {value.split('=', 1)[0]}"
                if flag == "-C" and value:
                    repo, place = real(value, str(repo)), unknown(value, place)
                elif flag == "--work-tree" and value:
                    repo, place = real(value, str(here)), unknown(value, lost)
                elsewhere = elsewhere or flag in ("--work-tree", "--git-dir")
                i += 1
            sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
            if sub in ("commit", "push") and hooks_off:
                skipping.append(hooks_off)
            if sub == "commit" and commit_options.skips_hooks(rest):
                skipping.append("git commit -n (= --no-verify)")
            if sub == "push" and push_options.skips_hooks(rest):
                skipping.append("git push --no-verify")
            in_fresh = any(str(repo) == f or str(repo).startswith(f + "/") for f in fresh)
            known = not place and not elsewhere
            if sub == "config" and any(GUARD_KEYS.search(a) for a in rest) and (written := key_write(rest)):
                if known and written[0] <= OWN_CONFIG_FLAGS and own.holds(repo):
                    own_key_writes += 1
                else:
                    other_key_writes += 1
            if known:
                own.follow(repo, sub, rest)
            if sub in ("commit", "push") and place:
                unread.append(place)
            elif sub == "push" and not elsewhere and own.push_stays(repo, rest):
                kept_pushes += 1
            elif sub == "push" and in_fresh:
                unread.append(str(repo))
            elif sub == "commit":
                found.append((repo, []))
                if elsewhere or not own.holds(repo):
                    outside.append((repo, []))
            elif sub == "push":
                url = push_url(repo, push_options.remote(rest))
                found.append((repo, ["--dest", url]))
                outside.append((repo, ["--dest", url]))
                if form := push_options.forces(rest):
                    forcing.append((repo, url, form))
        elif name == "gh":
            rest = [a for a in args if not a.startswith("-")]
            if rest[:1] == ["api"]:   # GET by default; it sends only with a body or a method
                sends = any(re.match(r"-[XfF]|--(method|field|raw-field|input)(=|$)", a) for a in args)
            else:
                sends = len(rest) >= 2 and rest[0] != "search" and rest[1] not in GH_READONLY
            if sends and lost:
                unread.append(lost)
            elif sends:
                found.append((here, ["--gh-argv-inline", *args]))
                outside.append((here, ["--gh-argv-inline", *args]))

    def pieces(word: str) -> list[str]:
        """Control operators glued together by the lexer (`);` `)&&`) as separate words."""
        if not word or word in breaks or not set(word) <= set(";&|()"):
            return [word]
        out, rest = [], word
        while rest:
            op = next((o for o in ("&&", "||", ";;", "|&") if rest.startswith(o)), rest[0])
            out.append(op)
            rest = rest[len(op):]
        return out

    current: list[str] = []
    labels = CaseLabels()
    for w in substitutions_aside([p for word in words for p in pieces(word)], command) + [";"]:
        if w not in breaks:
            current.append(w)
            continue
        run(current)
        w = labels.step(current, w)
        current = []
        if w == "(":
            standing.open(lost)
        elif w == ")" and standing.inside():
            lost = standing.close()
    return Walk(distinct(found), distinct(unread), distinct(skipping), distinct(forcing), distinct(outside),
                kept_pushes, own_key_writes, other_key_writes)


def push_url(repo: Path, named: str | None) -> str:
    """Where `git push` sends: a named remote's push URL, else the upstream, else origin."""
    if named and (":" in named or "/" in named):
        return named
    import subprocess

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()
    branch = "" if named else git("branch", "--show-current")
    name = named or git("config", f"branch.{branch}.pushRemote") or git("config", "remote.pushDefault") \
        or git("config", f"branch.{branch}.remote") or "origin"
    return git("remote", "get-url", "--push", name)


def destination(target: Path, dest_args: list[str]) -> tuple[Path | None, str | None]:
    """(where a send lands, why that is only a guess). None = outside every area (a public
    repository, say). When the private-document scan cannot answer -- including a time-out, not
    that it found the destination outside every area -- the sending repository stands in, and the
    second element says so (so a deny a guess like this leads to can tell the operator it was one,
    not a real determination)."""
    if not dest_args:
        return target, None
    import subprocess
    import tempfile   # loaded only for a push or a gh send: most hook calls never get here
    with tempfile.NamedTemporaryFile() as argv_file:
        args = dest_args
        if dest_args[0] == "--gh-argv-inline":
            argv_file.write(b"".join(a.encode() + b"\0" for a in dest_args[1:]))
            argv_file.flush()
            args = ["--gh-argv", argv_file.name]
        try:
            r = subprocess.run(["python3", str(CORPUS), "--where", "--repo", str(target), *args],
                               capture_output=True, text=True, timeout=60,
                               env=dict(os.environ))
        except subprocess.TimeoutExpired:
            return target, "where the destination sits did not finish within 60s, not that it was found outside every area"
        except OSError:
            return target, None
    out = r.stdout.strip().splitlines()[-1:] if r.returncode == 0 else []
    if not out:
        return target, None
    return (None, None) if out[0] == "OUTSIDE" else (real(out[0]), None)


def load_state(session: str) -> dict:
    """A session's marks and the pages its browser tabs were opened at:
    {"areas": [...], "tabs": {tabId: host}}. A bare list is the older file (marks only)."""
    try:
        data = json.loads((STATE / f"{session}.json").read_text())
    except (OSError, ValueError):
        data = []
    if isinstance(data, list):
        return {"areas": sorted(data), "tabs": {}}
    return {"areas": sorted(data.get("areas") or []), "tabs": dict(data.get("tabs") or {})}


def add_marks(session: str, names: set[str]) -> None:
    """Add areas to a session's own marks (a conversation carried over from a session that read there)."""
    if not names:
        return
    state = load_state(session)
    state["areas"] = sorted(set(state["areas"]) | names)
    save_state(session, state)


def save_state(session: str, state: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{session}.json").write_text(json.dumps(state))


outer = area_roles.outer


def carried(target: Path, areas) -> list[str]:
    """The names (or globs) of the areas whose text a repository at this place may hold: what the
    `_carries` lines give the place's own areas, the innermost ones holding it."""
    own = area_roles.innermost(target, areas)
    lines = load_carries()
    return [pattern for name in sorted(own) for pattern in lines.get(name, ())]


def allowed(target: Path, marks: set[str], areas, held_here: list[str] | tuple = ()) -> bool:
    """Whether a session with these marks may write or send to a place it resolved to (a public or
    personal destination is None and never reaches here). A place in no area passes: the guard stops
    what it knows leaves an area, not what is unlisted. A place in areas passes when it is inside
    every mark and in no other area, but an area around a mark (the company around its client).
    A mark that `held_here` names is one the place may hold the text of (see carried): it does not
    count against the place."""
    if area_of(target, areas) == EXEMPT:
        return True
    held = {n for n, _ in areas if n not in (EXEMPT, NO_AREA) and inside(target, n, areas)}
    if not held:
        return True
    if held_here:
        import fnmatch   # loaded where it is used: most calls carry nothing
        marks = {m for m in marks if not any(fnmatch.fnmatchcase(m, pattern) for pattern in held_here)}
        if not marks:
            return True
    return (all(inside(target, m, areas) for m in marks)
            and all(h in marks or any(outer(h, m, areas) for m in marks) for h in held))


HANDOFF_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
WRITTEN_TEXT = {"Write": ("content",), "Edit": ("new_string",), "NotebookEdit": ("new_source",)}


@functools.cache
def handoff_folders() -> tuple[Path, ...]:
    """This session's handoff folders: the lines of handoff.txt, `~` and variables expanded from the
    session's environment. A line naming an unset or empty variable, or climbing with `..`, gives none."""
    try:
        lines = HANDOFF.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ()
    out = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        values = [os.environ.get(a or b, "") for a, b in HANDOFF_VARIABLE.findall(line)]
        if not all(values) or any(".." in Path(v).parts for v in values):
            continue
        path = HANDOFF_VARIABLE.sub(lambda m: os.environ[m.group(1) or m.group(2)], line)
        out.append(real(os.path.expanduser(path)))
    return tuple(out)


def handoff_unset() -> list[str]:
    """The variables handoff.txt names that this session does not have (unset or empty): a line
    naming one opens no handoff folder, and a refusal says so instead of leaving it unseen."""
    try:
        lines = HANDOFF.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    names = [a or b for line in lines if not line.strip().startswith("#")
             for a, b in HANDOFF_VARIABLE.findall(line)]
    return sorted({name for name in names if not os.environ.get(name)})


def handoff_unset_note() -> str:
    """What a write refusal adds when a handoff.txt line opened no folder for want of a variable."""
    unset = handoff_unset()
    if not unset:
        return ""
    return (f" (handoff.txt names {', '.join('$' + name for name in unset)}, which this session does "
            f"not have, so the handoff folder of that line is not open to it)")


def handoff_of(target: Path) -> Path | None:
    return next((f for f in handoff_folders() if target == f or f in target.parents), None)


def handoff_refusal(folder: Path, text: str, areas) -> str | None:
    """Why this text may not go into the handoff folder (a copy of a private document of an area the
    folder is outside of), or None. Judged as a send into the folder's innermost areas."""
    own = sorted(area_roles.innermost(folder, areas))
    if not own or not text.strip():
        return None
    import subprocess
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8",
                                     dir=os.environ.get("TMPDIR") or None) as fh:
        fh.write(text)
    try:
        r = subprocess.run(["python3", str(CORPUS), "--dest-area", ",".join(own), "--text", fh.name,
                            "--budget", str(HANDOFF_SCAN_SECONDS)],
                           capture_output=True, text=True, timeout=HANDOFF_SCAN_SECONDS)
    except (subprocess.TimeoutExpired, OSError):
        return "the private-document scan could not run, so what it holds could not be judged"
    finally:
        os.unlink(fh.name)
    if r.returncode == 0:
        return None
    lines = r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["the private-document scan refused it"]
    return lines[-1].removeprefix("corpus-scan: ") + "".join(f"\n  {x.strip()}" for x in lines if x.startswith("    "))


def written_text(tool: str, args: dict) -> str:
    if tool == "MultiEdit":
        return "\n".join(str(e.get("new_string") or "") for e in args.get("edits") or [] if isinstance(e, dict))
    return "\n".join(str(args.get(k) or "") for k in WRITTEN_TEXT.get(tool, ()))


def area_word_lists(targets: list[Path], areas) -> dict[str, tuple[Path, Path]]:
    """area -> (its word list, the first target inside it) for the areas whose folders hold a
    target and that keep a list of their own beside the operator's (`company.txt`): the words that
    area's readers must not meet. A target in an agent's own folder is the agent's notes, which
    hold its own names, and is left out."""
    lists = guard_places.words_folder()
    agents = guard_places.agents_folder()
    found: dict[str, tuple[Path, Path]] = {}
    for target in targets:
        if agents is not None and (target == agents or agents in target.parents):
            continue
        for name, folder in areas:
            if name not in found and (target == folder or folder in target.parents) \
                    and (words := lists / f"{name}.txt").is_file():
                found[name] = (words, target)
    return found


# Words at the head of a command that open and close a compound command. What feeds a loop or a group
# is written after its close (`done <<< x`, `} < f`), so a write inside one is read up to the close.
COMPOUND_OPENS = {"if", "while", "until", "for", "select", "case", "{"}
COMPOUND_CLOSES = {"fi", "done", "esac", "}"}
# Commands whose effect comes later in the line than where they stand: a trap runs when the shell
# ends, a coprocess reads what is written to it afterwards, and the others leave what they run behind
# them (detached, scheduled, handed to a service).
DEFERRED = {"trap", "coproc", "disown", "setsid", "screen", "tmux", "at", "batch", "launchctl"}
# What in the code of another language starts a process that may outlive the line's next commands.
SPAWNS = re.compile(r"\b(?:subprocess|Popen|os\.(?:system|popen|fork\w*|spawn\w*|exec\w*|posix_spawn\w*)"
                    r"|multiprocessing|threading|child_process|setTimeout|setInterval|daemon|nohup)\b")


def compound_nesting(words: list[str]) -> int:
    """How many compound commands the head of a command opens (> 0) or closes (< 0)."""
    change = 0
    for word in words:
        if word in COMPOUND_OPENS:
            change += 1
        elif word in COMPOUND_CLOSES:
            change -= 1
        elif word not in KEYWORDS:
            break
        if word in ("for", "select", "case"):
            break
    return change


def step_acts_later(steps: list, at: int) -> bool:
    """Whether a command of a line (a step as stepped_commands gives it) acts later in the line than
    where it stands: sent to the background, a function defined, an `exec` that only opens a file, a
    trap, a coprocess, or a program that leaves what it runs behind it (DEFERRED)."""
    words, redirects, _, ended_by = steps[at]
    head = program_words(words)[0]
    defines = bool(words) and ended_by == "(" and at + 1 < len(steps) \
        and not steps[at + 1][0] and steps[at + 1][3] == ")"
    opens_only = not head and bool(redirects) and any(os.path.basename(word) == "exec" for word in words)
    return ended_by == "&" or defines or opens_only or "function" in words[:1] \
        or any(os.path.basename(word) in DEFERRED for word in words[:len(words) - len(head) + 1])


def acts_later(command: str, cwd: str, depth: int = 0) -> bool:
    """Whether a command line holds a command that acts later (step_acts_later), at any depth of what
    it runs (code_acts_later). A line that cannot be split is taken to."""
    line, _ = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return True
    return any(step_acts_later(steps, at) for at in range(len(steps))) or code_acts_later(command, cwd, depth)


def code_acts_later(command: str, cwd: str, depth: int = 0) -> bool:
    """Whether what a command line hands on to run acts later: a command line it hands on (`eval`,
    `trap`, `env -S`, `watch`, `find -exec`), a shell's `-c` string, a heredoc or a here-string fed to a
    shell, or a shell script it runs, that holds a command that acts later (acts_later); or the code
    of another language it runs, that starts a process (SPAWNS). Deeper than NESTED it is taken to."""
    if depth >= NESTED:
        return True
    line, fed = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return True
    shells = [body for program, body in fed if SHELL_CODE.fullmatch(program)]
    for words, _, here_string, _ in steps:
        head, lines, nested = program_words(words)
        shells += [*lines, *map(shlex.join, nested)]
        if head and SHELL_CODE.fullmatch(os.path.basename(head[0])):
            shells += [head[i + 1] for i, word in enumerate(head[1:-1], 1) if re.fullmatch(r"-[A-Za-z]*c", word)][:1]
            shells += [here_string] if here_string is not None else []
    shells += [code for program, code, _ in ran_scripts(command, cwd) if SHELL_CODE.fullmatch(os.path.basename(program))]
    others = [code for _, code, _ in handed_code(command, cwd)]
    return any(SPAWNS.search(code) for code in others) or any(acts_later(code, cwd, depth + 1) for code in shells)


# Programs that write what the files they are handed hold, and never their names (GNU sed's `F` writes
# a name, so gsed is not one). head and tail name each file when handed several or told to (`-v`), so
# only one file, unnamed, is theirs.
WRITES_CONTENT = {"cat", "tac", "sed", "sort", "uniq", "cut", "rev", "fold", "iconv", "base64"}
WRITES_CONTENT_OF_ONE = {"head", "tail"}
NAMES_FILES = re.compile(r"--verbose|-[A-Za-z0-9]*v[A-Za-z0-9]*")
# A redirection of the standard error (`2>`, `2>&1`, `&>`, `|&`): a program's error names the file it
# could not read, so the files it is handed may then be written as names.
ERRORS_REDIRECTED = re.compile(r"(?<![\w$])2>|&>|>&|\|&")


def put_words(words: list[str], head: list[str], here: str, *, errors_redirected: bool = False) -> list[str]:
    """The words of a command that can be put where it writes. A copy (cp, mv, install, ln) puts the
    last name of each path it is handed, not the folders above it. A program that writes what a file
    holds (WRITES_CONTENT) puts none of the files it is handed that are there now: what it writes of
    them is not seen, as what any program reads is not -- unless the line redirects the standard error
    (`errors_redirected`), where an error names the file, or a sed script holds an `F` (GNU sed writes
    the file's name). Any other command puts its words whole (an `echo /x` writes `/x`)."""
    tool = os.path.basename(head[0]) if head else ""
    lead = words[:len(words) - len(head)]
    if tool in COPIES:
        return lead + [head[0]] + [word if word.startswith("-") else os.path.basename(word.rstrip("/"))
                                   for word in head[1:]]
    if tool in WRITES_CONTENT | WRITES_CONTENT_OF_ONE and not errors_redirected:
        files = [word for word in head[1:] if not word.startswith("-") and Path(real(word, here)).is_file()]
        names = tool == "sed" and any("F" in word for word in head[1:] if word not in files)
        if not names and (tool in WRITES_CONTENT
                          or (len(files) == 1 and not any(NAMES_FILES.fullmatch(word) for word in head[1:]))):
            return lead + [word for word in head if word not in files]
    return list(words)


def writing_parts(command: str, cwd: str, holds, *, mask: Callable[[str], str] | None = None) -> list[str]:
    """What a command line puts where `holds` says yes, read command by command as the shell runs
    them (a `cd` moves the rest, a subshell gives the place back): every command from the head of the
    line up to the last one that writes there, and up to the close of the loop or group around it.
    What is written comes in through those commands: a variable set before, an earlier stage of a
    pipe, a file written first and then moved. Of each, its words (a copy's paths by their last name,
    the files a program that writes what they hold reads not at all, a `cd` by the folder it goes to, which `pwd` writes), the heredocs and here-strings fed to it and the code of the scripts it runs.
    The commands after are not what is written. The whole line and the code it runs are read when the
    line cannot be split, when nothing in it is seen to write there command by command, when its
    loops and groups do not close, and when a command within that stretch acts later in the line
    (one sent to the background, a trap, a function defined, an `exec` that only opens a file), or
    hands on to run what does, at any depth (code_acts_later). `mask` is put over what comes from the
    line itself (its words, heredocs and here-strings), not over the code of the scripts it runs."""
    mask = mask or (lambda line: line)
    whole = [mask(command), *(code for _, code, _ in ran_scripts(command, cwd))]
    line, fed = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return whole
    standing = Standing(cwd)
    bodies = list(fed)
    errors_redirected = bool(ERRORS_REDIRECTED.search(line))
    puts: list[list[str]] = []
    writes: list[bool] = []
    acts_later_at: list[bool] = []
    depths: list[int] = []
    depth = 0
    for at, (words, redirects, here_string, ended_by) in enumerate(steps):
        count = sum(1 for operator, _ in redirects if operator in ("<<", "<<-"))
        mine, bodies = bodies[:count], bodies[count:]
        head = program_words(words)[0]
        later = step_acts_later(steps, at)
        put: list[str] = []
        writing = False
        if head and standing.move(os.path.basename(head[0]), head[1:]):
            # Where the line stands can be written from there on (`pwd`, `env`, `ls ..`): the folder is put.
            put = [mask(word) for word in words]
        elif words or redirects or mine or here_string is not None:
            step = " ".join(shlex.quote(word) for word in words) + "".join(
                f" {operator} {shlex.quote(target)}" for operator, target in redirects if operator not in ("<<", "<<-"))
            step += "".join(f" <<'GUARD_BODY_{n}'\n{body}\nGUARD_BODY_{n}" for n, (_, body) in enumerate(mine))
            if here_string is not None:
                step += f" <<< {shlex.quote(here_string)}"
            writing = any(holds(target) for target in write_targets(step, standing.here))
            later = later or code_acts_later(step, standing.here)
            put = [mask(part) for part in put_words(words, head, standing.here, errors_redirected=errors_redirected)] \
                + [mask(body) for _, body in mine] \
                + ([mask(here_string)] if here_string is not None else []) \
                + [code for _, code, _ in ran_scripts(step, standing.here)]
        puts.append(put)
        writes.append(writing)
        acts_later_at.append(later)
        depth += compound_nesting(words) + (ended_by == "(") - (ended_by == ")")
        depths.append(depth)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    last = max((at for at, writing in enumerate(writes) if writing), default=None)
    end = None if last is None else next((at for at in range(last, len(steps)) if depths[at] == 0), None)
    # What ends a subshell stands after its `)` with no words of its own (`( … ) &`, `( … ) > f`).
    while end is not None and end + 1 < len(steps) and not steps[end + 1][0]:
        end += 1
    if end is None or min(depths) < 0 or any(acts_later_at[:end + 1]):
        return whole
    return [part for put in puts[:end + 1] for part in put]


def area_words_refusal(tool: str, args: dict, cwd: str, areas) -> str | None:
    """Why what a call writes into an area's folders may not go there, or None: it holds a word of
    that area's own list (area_word_lists), as a send to that area would. What is read is what the
    call puts there: the text an Edit or a Write writes, and for a command its line up to the last
    command that writes there (writing_parts: their words, what is fed to them, the code of the
    scripts they run). What a program reads from elsewhere and writes is not seen."""
    if tool in WRITES:
        targets = [real(args.get("file_path") or args.get("notebook_path") or "", cwd)]
        text = written_text(tool, args)
    elif tool == "Bash":
        command = args.get("command", "")
        targets = write_targets(command, cwd)
        held = area_word_lists(targets, areas)
        held_targets = {target for _, target in held.values()}
        # A path into an agent's folder that the command only reads or runs names the folder, not
        # what is written: the folder's name is left out of the line there (agent_roots).
        spellings = agent_roots.pattern(guard_places.agents_folder())
        read_or_run = agent_roots.inside(spellings, read_or_run_paths(command, cwd))
        masks = agent_roots.masked(command, spellings, read_or_run) != command
        text = "\n".join(writing_parts(
            command, cwd, lambda path: bool(area_word_lists([path], areas)),
            mask=(lambda line: spellings.sub(agent_roots.PLACEHOLDER, line)) if masks else None)) \
            if held_targets else ""
    else:
        return None
    lists = area_word_lists(targets, areas) if text.strip() else {}
    if not lists or not ANON_SCAN.is_file():
        return None
    import subprocess
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        fh.write(text)
    try:
        for area, (words, target) in lists.items():
            try:
                r = subprocess.run(["bash", str(ANON_SCAN)], capture_output=True, text=True, timeout=60,
                                   env={**os.environ, "ANON_WORDS_FILE": str(words), "ANON_SHOW_MATCH": "1",
                                        "ANON_SCAN_PATHS": fh.name})
            except (OSError, subprocess.TimeoutExpired) as error:
                return (f"area-guard: what this call writes into {target} could not be held to {area}'s word list "
                        f"({error}), so it is not written")
            if r.returncode == 0:
                continue
            hits = []
            for line in r.stdout.splitlines():
                if line.startswith(f"{fh.name}:"):
                    where, _, rest = line[len(fh.name) + 1:].partition(":")
                    word, _, around = rest.partition("\t")
                    hits.append(f"line {where}: {word!r} in {around[:80]!r}")
            shown = hits[:SHOWN_WORD_HITS] + ([f"... and {len(hits) - SHOWN_WORD_HITS} more"]
                                              if len(hits) > SHOWN_WORD_HITS else [])
            return (f"area-guard: this call writes into {target}, in {area}, a word {area}'s readers must not "
                    f"meet ({words.name}): rewrite it" + "".join(f"\n    {hit}" for hit in shown)
                    + f"\n  {WORDS_HINT}")
    finally:
        os.unlink(fh.name)
    return None


def has_head(repo: Path) -> bool:
    import subprocess
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", "HEAD"],
                          capture_output=True).returncode == 0


def status_paths(top: Path, here: Path, untracked: str, pathspecs: tuple[str, ...] = ()) -> list[Path] | None:
    """The changed files `git status` lists from `here` (limited to `pathspecs` when given), as paths
    under the repository's top, a rename or copy with its source; None when git fails."""
    import subprocess
    r = subprocess.run(["git", "-C", str(here), "status", "--porcelain", "-z", f"--untracked-files={untracked}",
                        *(["--", *pathspecs] if pathspecs else [])], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    entries = [e for e in r.stdout.split("\0") if e]
    paths, i = [], 0
    while i < len(entries):
        code, name = entries[i][:2], entries[i][3:]
        paths.append(top / name)
        if "R" in code or "C" in code:   # a rename or copy names its source next
            i += 1
            paths.append(top / entries[i])
        i += 1
    return paths


def commit_takes(top: Path, here: Path, scope: commit_scope.CommitScope | None) -> list[Path] | None:
    """The changed files a commit run at `here` takes: what is staged, what the command's `git add`
    names, every tracked change with `-a`, and the paths named on the commit. With no scope (the
    command does not tell) every change counts, untracked files too. None when git fails."""
    import subprocess
    if scope is None:
        return status_paths(top, top, "all")
    staged = subprocess.run(["git", "-C", str(top), "diff", "--cached", "--name-only", "-z", "--no-renames"],
                            capture_output=True, text=True)
    if staged.returncode != 0:
        return None
    found = [top / name for name in staged.stdout.split("\0") if name]
    parts = [status_paths(top, here, "all", scope.added) if scope.added else [],
             status_paths(top, top, "no") if scope.tracked else [],
             status_paths(top, here, "no", scope.named) if scope.named else []]
    if any(part is None for part in parts):
        return None
    return list(dict.fromkeys(found + [p for part in parts for p in part]))


def handoff_commit_refusal(repo: Path, areas, scope: commit_scope.CommitScope | None = None) -> str | None:
    """Why a commit in this repository is not a handoff (a change it takes outside every handoff
    folder, or a changed text the scan refuses), or None. The changes it takes come from `scope`
    (commit_takes); a change left in the working tree that the commit does not take is not read."""
    import subprocess
    top = repo_root(repo)
    if top is None:
        return "it is not a repository"
    paths = commit_takes(top, repo, scope)
    if paths is None:
        return "git status failed"
    folders: dict[Path, list[Path]] = {}
    for path in paths:
        folder = handoff_of(real(path))
        if folder is None:
            return f"{path} is outside every handoff folder"
        folders.setdefault(folder, []).append(path)
    for folder, changed in folders.items():
        diff = subprocess.run(["git", "-C", str(top), "diff", "HEAD", "--", *map(str, changed)],
                              capture_output=True, text=True).stdout if has_head(top) else ""
        text = "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
        for path in changed:
            tracked = subprocess.run(["git", "-C", str(top), "ls-files", "--error-unmatch", str(path)],
                                     capture_output=True).returncode == 0
            if path.is_file() and not tracked:
                text += "\n" + path.read_text(encoding="utf-8", errors="replace")
        if why := handoff_refusal(folder, text, areas):
            return why
    return None


def publishes_outside(place: Path, areas) -> bool:
    """Whether the repository at this place, in no area, publishes outside every area: a public
    repository, or one `destinations.txt` declares outside."""
    root = repo_root(place)
    if root is None or area_of(place, areas) is not None:
        return False
    url = push_url(root, None)
    return bool(url) and destination(root, ["--dest", url])[0] is None


def may_write(target: Path, marks: set[str], areas) -> bool:
    """A marked session may write a file inside a git repository when the repository is allowed
    where it sits, and -- for one in no area -- when what it pushes to is not outside every area
    (a public repository, or one declared outside such as a personal account's).

    A repository with no remote, in an area whose `_carries` line names other areas, may hold their
    text: a session that read them writes and commits there. It sends nothing anywhere, and what
    leaves it later (a push once it has a remote, a `gh` call, a message) is judged as before."""
    root = repo_root(target)
    if root is None:
        return True
    if not allowed(target, marks, areas):
        held_here = carried(target, areas)
        if not held_here or has_remote(root) or not allowed(target, marks, areas, held_here):
            return False
    return area_of(target, areas) is not None or not publishes_outside(target, areas)   # in an area, or the exempt notes


BYPASS_ENV = re.compile(r"(?<![\w-])(GH_GUARD_SKIP|GUARD_[A-Z_]+|ANON_WORDS_FILE|HUSKY"
                        r"|GIT_CONFIG_(?:PARAMETERS|COUNT|KEY_\d+|VALUE_\d+|GLOBAL|SYSTEM|NOSYSTEM))=")
#: The names among them that say where git, or the guard, finds its settings: a command may set them
#: while every send stays in a repository it made itself (OwnRepositories).
SETTINGS_ENV = re.compile(r"GIT_CONFIG_\w+|GUARD_CONFIG_DIR|GUARD_CORPUS_CACHE")
# A repository's own hooks run only where the machine trusts them (`guard.localHooks`, `guard.hookOwners`):
# writing either widens that trust, so it is a guard key as `guard.scope` is.
GUARD_KEYS = re.compile(r"\b(core\.hookspath|guard\.scope|guard\.exemptprefix|guard\.localhooks|guard\.hookowners)\b", re.I)


# `git config` reads with one of these, or with a key alone; it writes with one of the others,
# or with a key and a value. The options in CONFIG_TAKES_VALUE consume the next word.
CONFIG_READS = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool",
                "--list", "-l", "get", "list"}
CONFIG_WRITES = {"--unset", "--unset-all", "--add", "--replace-all", "--rename-section", "--remove-section",
                 "--edit", "-e", "set", "unset", "rename-section", "remove-section", "edit"}
CONFIG_TAKES_VALUE = {"-f", "--file", "--blob", "--type", "--default", "--comment", "--value"}
CONFIG_UNSETS = {"--unset", "--unset-all", "unset"}
# Where a write lands other than the repository's own config: the machine's guard itself lives there.
CONFIG_ELSEWHERE = {"--global", "--system", "-f", "--file", "--blob"}
HOOKS_PATH = "core.hookspath"
#: The keys a `git -c` may not set for one call: the hooks path, and the trust in a repository's own hooks.
ONE_CALL_KEYS = (HOOKS_PATH, "guard.localhooks", "guard.hookowners")


def returns_to_global_hooks(flags: set[str], positional: list[str]) -> bool:
    """Whether a `git config` takes a repository's own core.hooksPath away and nothing else, so the
    repository falls back to the machine's hooks: the guard covers it again."""
    verb = positional[:1]
    keys = positional[1:] if set(verb) & CONFIG_UNSETS else positional
    return bool((flags | set(verb)) & CONFIG_UNSETS) and not flags & CONFIG_ELSEWHERE \
        and bool(keys) and keys[0].casefold() == HOOKS_PATH


def config_writes_guard_key(command: str) -> bool:
    """True when any `git config` in the command writes core.hooksPath, guard.scope or
    guard.exemptPrefix. Each invocation is judged on its own words, so a read beside a write
    does not excuse the write. Taking a repository's own core.hooksPath away is no such write
    (`returns_to_global_hooks`)."""
    return bool(guard_key_writes(command))


#: The one guard key write whose value the place already gives: `guard.scope corpus` in a
#: repository inside an agent's own folder (the git hooks read such a repository as `corpus`).
DERIVED_SCOPE = ["guard.scope", "corpus"]


#: The scopes a repository may hold before `guard.scope corpus` is written without a yes: none (what
#: the hooks already read in an agent's folder), `exempt` (corpus checks more) and corpus itself.
#: A stricter one (`enforced`, named here or by an include) is lowered only on the operator's yes.
SCOPES_BELOW_CORPUS = {"", "exempt", "corpus"}
#: Words that change which repository a command reaches or which config it writes: the move into
#: another folder, and the setting of the environment git reads (`GIT_DIR=...`, `env`, `export`).
REDIRECTS = re.compile(r"^(?:cd|pushd|popd|env|export|[A-Za-z_][A-Za-z0-9_]*=.*)$")


def writes_own_repositories(command: str, cwd: str, outer: Vouched) -> bool:
    """True when every guard key the command writes goes into the own settings of a repository the
    command made in a folder of `mktemp -d` (OwnRepositories): no repository outside it is touched."""
    read = walked(command, cwd, 0, (), outer)
    return not read.other_key_writes and read.own_key_writes == len(guard_key_writes(in_run_order(command)))


def writes_derived_scope(command: str, cwd: str) -> bool:
    """True when every guard key the command writes is `guard.scope corpus` in the repository's own
    config, of a repository inside an agent's own folder that holds no stricter scope: it writes
    what the hooks already read there, so it needs no yes. Only `git config ...` and
    `git -C <folder> config ...` as they stand are read, with nothing that moves to another folder
    or sets what git reads (`cd`, `GIT_DIR=...`, `--git-dir`, `--work-tree`): the repository judged
    is then the one written. The environment of the session names no repository either."""
    writes = guard_key_writes(command)
    agents = guard_places.agents_folder()
    if not writes or agents is None or not agents.is_dir():
        return False
    if any(REDIRECTS.match(w) for w in shell_words(command)) or corpus_module().REPOSITORY_GIT_VARS & set(os.environ):
        return False
    agents = real(str(agents))
    for before, flags, positional in writes:
        if flags - {"--local"} or [positional[0].casefold(), *positional[1:]] != DERIVED_SCOPE:
            return False
        if before == ["git"]:
            folder = cwd
        elif len(before) == 3 and before[:2] == ["git", "-C"]:
            folder = before[2]
        else:
            return False
        top = repo_root(real(folder, cwd))
        if top is None or agents not in top.parents:
            return False
        if git_config(top, "--get", "guard.scope") not in SCOPES_BELOW_CORPUS:
            return False
    return True


def guard_key_writes(command: str) -> list[tuple[list[str], set[str], list[str]]]:
    """(the words of the command before `config`, the options, the other words) of every
    `git config` in the command that writes a guard key (see config_writes_guard_key)."""
    found = []
    words = shell_words(command)
    start = 0
    for i, w in enumerate(words):
        if w in outgoing_module().SHELL_BREAK:
            start = i + 1
            continue
        if w != "config" or "git" not in words[start:i]:
            continue
        args = upto_break(words[i + 1:])
        if any(GUARD_KEYS.search(a) for a in args) and (written := key_write(args)):
            found.append((words[start:i], *written))
    return found


def key_write(args: list[str]) -> tuple[set[str], list[str]] | None:
    """(the options, the other words) of the words after `config` when that call writes, or None for a
    read and for taking a repository's own core.hooksPath away (returns_to_global_hooks)."""
    flags, positional, skip = set(), [], False
    for a in args:
        if skip:
            skip = False
        elif a in CONFIG_TAKES_VALUE:
            flags.add(a)
            skip = True
        elif a.startswith("-"):
            flags.add(a.split("=", 1)[0])
        else:
            positional.append(a)
    verb = positional[:1]
    if returns_to_global_hooks(flags, positional):
        return None
    if flags & CONFIG_WRITES or set(verb) & CONFIG_WRITES:
        return flags, positional
    if flags & CONFIG_READS or set(verb) & CONFIG_READS:
        return None
    return (flags, positional) if len(positional) >= 2 else None


def git_config(repo: Path, *args: str) -> str:
    import subprocess
    return subprocess.run(["git", "-C", str(repo), "config", *args], capture_output=True, text=True).stdout.strip()


def unguarded(repo: Path, scope: bool = True) -> str | None:
    """Why the git hooks do not reach this repository, or None (also when it is not a repository).
    `scope=False` leaves out the operator's own opt-outs (guard.scope, guard.exemptPrefix): they stand
    against the areas, and a machine with none has no area text to keep out of an exempt repository."""
    top = repo_root(repo)
    if top is None:
        return None
    if git_config(top, "--local", "--get", "core.hooksPath"):
        return "the repository overrides core.hooksPath (husky and the like switch the hooks off)"
    armed = git_config(top, "--global", "--get", "core.hooksPath")
    if not armed or not (real(armed, str(top)) / "pre-push").exists():
        return "no global core.hooksPath points at the guard hooks"
    # `--local` does not follow includes, and a worktree config or GIT_CONFIG_* sits outside it too:
    # what git will run is the value it resolves, and that has to be the global one.
    hooks = git_config(top, "--get", "core.hooksPath")
    if not hooks or real(hooks, str(top)) != real(armed, str(top)):
        return "core.hooksPath is set again past the global config (an include, a worktree config or the environment)"
    if not scope:
        return None
    if git_config(top, "--get", "guard.scope") == "exempt":
        return "guard.scope = exempt"
    prefix = git_config(top, "--get", "guard.exemptPrefix")
    if prefix and (top == real(prefix) or real(prefix) in top.parents):
        return "inside guard.exemptPrefix"
    return None


def has_remote(repo: Path) -> bool:
    """Whether the repository names any remote (a push needs one or a URL typed out)."""
    top = repo_root(repo)
    if top is None:
        return False
    import subprocess
    r = subprocess.run(["git", "-C", str(top), "remote"], capture_output=True, text=True)
    return r.returncode != 0 or bool(r.stdout.strip())


def marks_names() -> set[str]:
    """How a path to the folder of marks, or to the one of forced-push grants beside it, may be spelled:
    the usual tails, and this machine's folders themselves."""
    return {".cache/area-guard", "state/guard/marks", str(STATE), str(real(STATE)),
            f".cache/{force_push.GRANTS_FOLDER}", f"state/guard/{force_push.GRANTS_FOLDER}",
            str(GRANTS), str(real(GRANTS))}


MARKS_REWRITE = "removes or rewrites the entry guard's marks"


def setting_area(path: Path) -> str | None:
    """The area a path of the guard's settings belongs to (`areas/<area>/...`), or None."""
    name = settings_name(path)
    parts = name.split(os.sep) if name else []
    return parts[1] if len(parts) > 2 and parts[0] == "areas" else None


def approval(tool: str, args: dict, event: dict, places: list[Path], areas) -> str | None:
    """None when the operator said yes to this very call and every place it acts on lies where
    this session may read; else why it does not pass. The agent shows the call in a ```guard block
    and asks (order.py): the operator answers in the chat, and types no command."""
    reachable = reach(areas)
    acted = {a for p in places if (a := setting_area(p) or area_of(real(p), areas)) and a != EXEMPT}
    if reachable is not None and (beyond := acted - reachable):
        return (f"it acts inside {', '.join(sorted(beyond))}, which this session does not read "
                f"(it works in {work_folder()}). "
                f"{ask_whom(beyond, areas, set(load_state(event.get('session_id', 'unknown'))['areas']))}")
    why, found = order_module().ordered(tool, args, event, kind=order_module().CHANGE)
    return why or order_module().spend(found, event, STATE)


def handed_code(command: str, cwd: str) -> list[tuple[str, str, str]]:
    """(the program, the code, the folder it runs in) for the code a command hands to an interpreter
    that is not a shell: a file of code (ran_scripts), a `-c` / `-e` string, a heredoc or a
    here-string fed to it. Code given on the line is read from the folder the command started in."""
    found = [(program, code, here) for program, code, here in ran_scripts(command, cwd)
             if not SHELL_CODE.fullmatch(program)]
    line, fed = split_heredocs(command)
    found += [(program, body, cwd) for program, body in fed if script_files.kind_of(program) not in (None, "shell")]
    for words, _, here_string, _ in read_steps(line, written=command):
        rest, lines, nested = program_words(words)
        for code in [*lines, *map(shlex.join, nested)]:
            found += [handed for handed in handed_code(code, cwd) if handed not in found]
        tool = os.path.basename(rest[0]) if rest else ""
        if script_files.kind_of(tool) in (None, "shell"):
            continue
        flags = code_flags(tool)
        found += [(tool, code, cwd) for flag, code in zip(rest[1:], rest[2:]) if flag in flags]
        if here_string is not None:
            found.append((tool, here_string, cwd))
    return found


# Programs that may turn text they are fed into commands or their words: what is piped or written
# into them, or handed to them later in the line, can run.
RUNS_TEXT = frozenset({"xargs", "parallel", "source", ".", "eval", "watch"})


def runs_text(words: list[str], head: list[str]) -> bool:
    """Whether a command may run text: a shell, an interpreter, a file run by its path (`./s.sh`, one a
    heredoc may have just written), or a program of RUNS_TEXT among the words that lead to it."""
    leading = [os.path.basename(word) for word in words[:len(words) - len(head) + 1]]
    tool = os.path.basename(head[0]) if head else ""
    return any(word in RUNS_TEXT for word in leading) or bool(SHELL_CODE.fullmatch(tool)) \
        or script_files.kind_of(tool) is not None or (bool(head) and "/" in head[0])


def command_texts(command: str, depth: int = 0) -> list[str]:
    """Each simple command of a line as one text, home written out: its words and its redirections
    (`> file`), so a check matched on text reads one command at a time. A heredoc's body or a
    here-string is no command of its own unless it is fed to a shell; that, a shell's `-c` string and
    a command line handed on (`eval`, `trap`, `find -exec`) are read as commands of their own. A line
    that feeds text and holds a command that may run text (runs_text: a shell it is piped to, a file
    it wrote and runs, `xargs`) is also read whole, as one text. A line that cannot be split is one
    text."""
    line, fed = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return [spell_home(command)]
    texts: list[str] = []
    inner = [body for program, body in fed if SHELL_CODE.fullmatch(program)]
    feeds = bool(fed) or any(here_string is not None for _, _, here_string, _ in steps)
    runs = False
    for words, redirects, here_string, _ in steps:
        texts.append(" ".join([*words, *(f"{operator} {target}" for operator, target in redirects)]))
        head, lines, nested = program_words(words)
        inner += [*lines, *map(shlex.join, nested)]
        runs = runs or runs_text(words, head)
        if head and SHELL_CODE.fullmatch(os.path.basename(head[0])):
            inner += [head[at + 1] for at, word in enumerate(head[1:-1], 1) if re.fullmatch(r"-[A-Za-z]*c", word)][:1]
            inner += [here_string] if here_string is not None else []
    if feeds and runs:
        texts.append(spell_home(command))
    for code in inner if depth < NESTED else []:
        texts += command_texts(code, depth + 1)
    return texts


# Any interpreter's code that names git together with a way to switch its hooks off. Only Python is
# read for the command lines it runs; another language's code is held by these words alone.
CODE_GIT_BYPASS = re.compile(r"--no-ver(?:i|if|ify)?\b|core\.hookspath|GIT_CONFIG_(?:PARAMETERS|COUNT|GLOBAL|SYSTEM)"
                             r"|\bHUSKY\b", re.I)


def bypass(command: str, cwd: str, areas, depth: int = 0, outer: Vouched = VOUCHED) -> str | None:
    """Why a command switches the guards off or around, or None. It passes on the operator's yes
    (`approval`), but for the marks. A shell script the command runs from a file (ran_scripts) is
    held to the same lines, its comment lines left out: they are matched as text here. So is a
    command line Python code runs (code_writes.python.commands_run); another language's code that
    names git and a way to switch its hooks off is held as it stands. `outer`: how far the line
    that runs this one is vouched for (Vouched)."""
    vouched = outer.both(vouched_for(command, cwd))
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        lines = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
        if SHELL_CODE.fullmatch(program) and (reason := bypass(lines, here, areas, depth + 1, vouched)):
            return reason
    for program, code, here in handed_code(command, cwd) if depth < NESTED else []:
        if script_files.kind_of(program) == "python":
            for line in code_writes.python.commands_run(code):
                if reason := bypass(line, here, areas, depth + 1, vouched):
                    return f"{reason}, in a command the Python code runs"
            if found := code_writes.python.git_skip(code):
                return f"Python code that runs git with {found}"
        elif re.search(r"\bgit\b", code) and (m := CODE_GIT_BYPASS.search(code)):
            return f"{program} code that runs git with {m.group(0)} (only Python's commands are read)"
    texts = command_texts(command)
    marks = "|".join(re.escape(name) for name in sorted(marks_names()))
    if any(re.search(rf"\b(rm|mv|cp|truncate|tee|touch|ln)\b[^|;&]*(?:{marks})|>\s*\S*(?:{marks})", text)
           for text in texts):
        return MARKS_REWRITE
    if any(re.search(r"\b(mv|cp|tee|touch|ln|install)\b[^|;&]*agent-off|>\s*\S*agent-off", text) for text in texts):
        return "switches the entry guard off"
    if any(re.search(r"\b(rm|mv|unlink|ln)\b[^|;&]*\.git-hooks(/agent-hooks)?/?(\s|$|[;&|])", text) for text in texts):
        return "removes the guards' installed hooks"
    ordered_line = in_run_order(command)
    if config_writes_guard_key(ordered_line) and not writes_derived_scope(ordered_line, cwd) \
            and not writes_own_repositories(command, cwd, outer):
        return "a git config that switches the hooks off"
    read = walked(command, cwd, 0, (), outer)
    sends, skipping = read.sends, read.skipping
    if not sends and not skipping and not read.kept_pushes:
        return None
    for m in BYPASS_ENV.finditer(command):
        if read.outside or not SETTINGS_ENV.fullmatch(m.group(1)):
            return f"sends with {m.group(1)} set"
    if skipping:
        return skipping[0]
    for target, dest_args in sends:
        # A machine with no areas still has the hooks' word scan to keep, so it is held to them too.
        if dest_args[:1] == ["--gh-argv-inline"] or (areas and area_of(target, areas) == EXEMPT):
            continue
        # A commit stays in its repository; with no remote there is nowhere for it to go. A push
        # (to a remote or a URL typed out) is still held to the hooks.
        if not dest_args and not has_remote(target):
            continue
        if reason := unguarded(target, scope=bool(areas)):
            return f"{repo_root(target)}: {reason}"
    return None


def credential_change(command: str, cwd: str, depth: int = 0) -> str | None:
    """What a Bash command changes of how the operator signs in (credentials.change: a password,
    a key, a token, a login), or None. Every simple command is read past what runs it, inside
    command substitutions, `-c` strings, `eval` and `trap`; a shell script it runs from a file and
    the command lines Python code runs are held to the same lines, as `bypass` holds them, and so are
    the command lines a command hands on as text (`su -c`, `ssh <host> …`, `tmux send-keys`, `expect`,
    `do shell script`: credentials.handed_lines). A file it writes, takes away, moves away or opens up
    that keeps a password, a key or a token changes one too, and so does a folder that holds one.
    A line that cannot be split into words is read as read_steps reads it, never passed unread."""
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        lines = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
        if SHELL_CODE.fullmatch(program) and (reason := credential_change(lines, here, depth + 1)):
            return reason
    for program, code, here in handed_code(command, cwd) if depth < NESTED else []:
        if script_files.kind_of(program) == "python":
            for line in code_writes.python.commands_run(code):
                if reason := credential_change(line, here, depth + 1):
                    return f"{reason}, in a command the Python code runs"
    line = in_run_order(heredoc_bodies_as_words(shell_heredocs_as_code(command)))
    for words, _, _, _ in read_steps(line, written=command, rough_line=command):
        rest, lines, nested = program_words(words)
        for found in (credentials.change(rest), *(credentials.change(program_words(inner)[0]) for inner in nested)):
            if found:
                return found
        ran = credentials.past_runners(rest)
        tool = os.path.basename(ran[0]) if ran else ""
        if SHELL_CODE.fullmatch(tool):
            flagged = [i for i, w in enumerate(ran[1:], 1) if re.fullmatch(r"-[A-Za-z]*c", w)]
            lines = [*lines, *(ran[flagged[0] + 1:flagged[0] + 2] if flagged else [])]
        lines = [*lines, *credentials.handed_lines(ran)]
        for line in lines if depth < NESTED else []:
            if reason := credential_change(line, cwd, depth + 1):
                return reason
        home = real(str(Path.home()))
        for word in credentials.changed_paths(ran):
            if credentials.holds_credentials(real(os.path.expanduser(word), cwd), home):
                return f"{tool} {word} takes away, moves or opens up what keeps a password, a key or a token"
    home = real(str(Path.home()))
    for target in write_targets(command, cwd):
        if credentials.credential_file(real(target), home):
            return f"writes {target}, which keeps a password, a key or a token"
    return None


def forced_push_needs_order(url: str) -> bool:
    """Whether the repository a push goes to is one whose forced pushes wait for the operator
    (`repo:` line ending `order`, corpus-scan.py --force-order). A scan that cannot answer holds
    the push: a forced push is let through only on a clear answer."""
    import subprocess
    try:
        r = subprocess.run(["python3", str(CORPUS), "--force-order", "--dest", url],
                           capture_output=True, text=True, timeout=60, env=dict(os.environ))
    except (subprocess.TimeoutExpired, OSError):
        return True
    return r.returncode != 0 or r.stdout.strip() == corpus_module().ORDER


def forced_push_refusal(tool: str, args: dict, event: dict, cwd: str, areas,
                        approved: bool) -> tuple[str | None, list[tuple[Path, str]]]:
    """(why a command's forced push does not pass, or None; the grants it earns). A push that forces
    its refs (push_options) to a repository marked `order` passes on the operator's yes to this very
    call, shown in a ```guard block (`approval`, which `approved` says the call has had already), and
    that yes is kept for the pre-push hook as a grant of each such repository (force_push.give): the
    hook stops a rewrite the command line did not show. The caller gives the grants only once every
    other judgement has passed the call, so a call refused later leaves none behind."""
    held = [(repo, url, form) for repo, url, form in send_places(args.get("command", ""), cwd)[3]
            if forced_push_needs_order(url)]
    if not held:
        return None, []
    if not approved and (why := approval(tool, args, event, [repo for repo, _, _ in held], areas)):
        named = ", ".join(f"{form} to {url}" for _, url, form in held)
        return (f"area-guard: an agent does not push with {named}: the destination's history is held to the "
                f"operator's approval (`order` on its repo: line in destinations.txt): {why}"), []
    return None, [(repo_root(repo) or repo, url) for repo, url, _ in held]


def ask(argv: list[str]) -> int:
    """`may-write <session_id> <path>...`: whether the session may write each path, judged as the hook
    judges an Edit of it. For a script that writes where its arguments say -- the hook reads the
    script, not where the words handed to it go, and a relative path it is handed resolves where
    the script runs, not where the session stands. A relative path here resolves from the caller's
    working directory. Exit 0: every path may be written (also with the entry guard off, with no
    areas, and for a session with no marks, but for the guard's own settings and a transcript, judged as
    an Edit of them is). Exit 1: one line per refused path on stderr. Exit 2: usage.

    `words`: the table of the words the word lists hold and where each may go, for the areas a
    session of `GUARD_WORK_FOLDER` may read (words_table). Exit 0.

    `reach`: the areas a session of `GUARD_WORK_FOLDER` may read inside, one name per line in name
    order; nothing when no work folder is named. Exit 0."""
    if argv[:1] == ["words"]:
        print(words_table(), end="")
        return 0
    if argv[:1] == ["reach"]:
        names = reach(load_areas()) or set()
        if names:
            print("\n".join(sorted(names)))
        return 0
    if len(argv) < 3 or argv[0] != "may-write" or not argv[1]:
        print("usage: area-guard.py may-write <session_id> <path>... | reach | words", file=sys.stderr)
        return 2
    if OFF.exists():
        return 0
    areas = load_areas()
    marks = set(load_state(argv[1])["areas"]) if areas else set()
    targets = [real(path, os.getcwd()) for path in argv[2:]]
    # What the guard judges from, as an Edit of it is judged, with marks or none.
    kept_here = [(t, what) for t in targets if (what := kept(t, None, marks))]
    for target, (what, why) in kept_here:
        print(f"area-guard: an agent does not write {what}: {why}", file=sys.stderr)
    if not marks:
        return 1 if kept_here else 0
    targets = [t for t in targets if t not in {k for k, _ in kept_here}]
    refused = [t for t in targets if not may_write(t, marks, areas) and handoff_of(t) is None]
    for target in targets:
        if target not in refused and not may_write(target, marks, areas):
            print(f"area-guard: {target} is in a handoff folder: it may be written, and what is written "
                  f"there is scanned for copies of private documents of other areas", file=sys.stderr)
    for target in refused:
        print(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
              f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}", file=sys.stderr)
    return 1 if refused or kept_here else 0


def words_table() -> str:
    """The table of the words the machine's lists hold and where each may go (word_table), for the
    areas a session of `GUARD_WORK_FOLDER` may read: the lists, the destination lines and the area
    names of the others are left out."""
    spec = importlib.util.spec_from_file_location("send_scan", SEND_SCAN)
    send = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(send)
    corpus = corpus_module()
    named = corpus.load_areas(AREAS) if AREAS.is_file() else {}
    visible = reach(load_areas())
    shown = {name: roots for name, roots in named.items() if visible is None or name in visible}
    every = send.rules()
    # rules() puts the lines each area keeps after the machine's own: those of the areas the
    # session may read are taken again on their own.
    kept_all = corpus.kept_destinations(named) if corpus.area_folders() else []
    machine = every[:len(every) - len(kept_all)]
    kept = corpus.kept_destinations(shown) if corpus.area_folders() else []
    destinations = [(pattern, where) for pattern, where, _ in [*machine, *kept]
                    if where in (word_table.OUTSIDE, word_table.BLOCK) or where in shown]
    folder = guard_places.words_folder()
    lists = {}
    if (master := guard_places.master_words()).is_file():
        lists[word_table.MASTER] = word_table.words_of(master.read_text(encoding="utf-8").splitlines())
    for name in shown:
        if (path := folder / f"{name}.txt").is_file():
            lists[name] = word_table.words_of(path.read_text(encoding="utf-8").splitlines())
    names = sorted(set(named) - corpus.UNSCANNED)
    roots = {name: [real(root) for root in named[name]] for name in names}
    enclosing = {inner: {outer for outer in names if outer != inner and all(
        any(o == r or o in r.parents for o in roots[outer]) for r in roots[inner])} for inner in names}
    return word_table.table(lists, destinations, names, visible, enclosing)


def child_guard() -> children.command.Guard:
    """What `child add`, `child check` and `marks` ask of this guard."""
    areas = load_areas()
    peers = outgoing_module().peers_module()
    return children.command.Guard(
        is_off=OFF.exists,
        has_areas=lambda: bool(areas),
        own_marks=lambda session: set(load_state(session)["areas"]),
        may_write=lambda place, marks: may_write(place, marks, areas),
        publishes=lambda place: publishes_outside(place, areas),
        scan=lambda text, marks: peers.scan("session:child", text, sorted(marks)),
        add_marks=add_marks,
        real=real)


def child_refusal(child: dict, tool: str, args: dict, cwd: str, written: str, transcript: str | None) -> str | None:
    """The one-line refusal for a call of a registered child that writes outside the places its
    parent declared, or reaches a tab or a session other than its parent."""
    command = args.get("command", "")
    files = [Path(written)] if tool in WRITES else write_targets(command, cwd) if tool == "Bash" else []
    repos = [target for target, _ in sends_of(command, cwd)] if tool == "Bash" else []
    note = os.environ.get("PWA_NOTE")
    if why := children.rules.place_refusal(child, files, repos, repo_root, real(note) if note else None):
        return why
    peers = outgoing_module().peers_module()
    parent_session = children.registry.session_of(child["parent"])
    return children.rules.contact_refusal(
        child, tool, args, command,
        is_parent=lambda to: parent_session is not None and parent_session in peers.receivers(to),
        is_own=lambda to: peers.subagent(to, transcript))


def work_folder() -> Path | None:
    folder = os.environ.get(WORK_FOLDER)
    return real(folder) if folder else None


def reach(areas) -> set[str] | None:
    """The areas this session may read inside, or None when no work folder is named."""
    home = work_folder()
    if home is None:
        return None
    return area_roles.reach_from(home, areas, work_reads.named(home))


def ask_whom(wanted: set[str], areas, marks: set[str]) -> str:
    """Whom to ask for what this session may not do inside `wanted`: the roles (`roles.txt`) this
    session may see whose folder reaches all of it, each with the command that asks it; a session
    that works there, when no role does."""
    try:
        corpus = corpus_module()
        named_areas = corpus.load_areas(AREAS)
        roles = corpus.kept_roles(named_areas)
        outward = corpus.outward_roles(named_areas)
    except Exception:  # noqa: BLE001 — a broken checkout names no role; the refusal stands as it is
        return "Ask a session that works there"
    seen = (reach(areas) or set()) | marks
    shown = area_roles.visible(roles, seen, lambda name, owner: corpus.within(name, owner, named_areas), outward)
    names = area_roles.asked(shown, wanted, lambda folder: area_roles.reach_from(folder, areas, work_reads.named(folder)))
    if not names:
        return "Ask a session that works there"
    return "Ask " + " or ".join(f"the tab of {n} (`tabs send {n} <a file with what to do>`)" for n in names)


def written_ticket_place(tool: str, args: dict, cwd: str, written: str, areas) -> Path | None:
    """The folder of tickets this call writes into or removes from, or None. Only the client's backend
    writes a ticket (`tabs ticket`): a file an agent could write there could carry the operator's
    answer, which only the client may put in."""
    if tool in WRITES:
        targets = [Path(written)] if written else []
    elif tool == "Bash":
        targets = [path for found in named(args.get("command", ""), cwd) for path in found]
    else:
        return None
    if not targets:
        return None
    places = ticket_places.all_places(areas)
    return next((place for place in places for target in targets if ticket_places.holds(place, target)), None)


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": reason}}, ensure_ascii=False))


def main() -> int:
    if len(sys.argv) > 1:
        if sys.argv[1] in children.command.COMMANDS:
            return children.command.run(sys.argv[1:], child_guard())
        return ask(sys.argv[1:])
    event = json.load(sys.stdin)
    if OFF.exists():
        return 0
    areas = load_areas()
    tool, args, cwd = event.get("tool_name", ""), event.get("tool_input", {}), event.get("cwd", os.getcwd())
    session = event.get("session_id", "unknown")
    shown = monitor_calls.as_shell(tool, args)[1]       # what the operator is shown, and says yes to
    if tool == "Bash" and "command" in args:
        args = {**args, "command": syntax_checks.as_reads(args["command"])}
    # A message from another machine holds the session until the operator types, areas or none.
    if tool not in HELD_RUNS and order_module().held(event.get("transcript_path")):
        deny(HELD)
        return 0
    tool, args = monitor_calls.as_shell(tool, args)
    if tool == "Bash":
        script_files.judging(args.get("command", ""), cwd)
    tab = os.environ.get("PWA_SID")
    if areas:
        children.registry.save_session(tab, session)
    child = children.registry.registration_of(tab) if areas else None
    state = load_state(session) if areas else {"areas": [], "tabs": {}}
    read_marks = set(state["areas"])
    marks = children.registry.held_marks(child, read_marks)
    # A send whose folder is only known as the command runs cannot be held to that folder's hooks
    # or areas: the agent writes the folder out.
    if tool == "Bash" and (unread := send_places(args.get("command", ""), cwd)[1]):
        deny(f"area-guard: this command sends from a folder only known as it runs ({unread[0]}): write the "
             f"folder out (`cd /path/to/repo && git ...` or `git -C /path/to/repo ...`), or set the variable "
             f"to it earlier in the same command (`W=/path/to/repo; cd $W`)")
        return 0
    # Switching the guards off or around is refused even on a machine with no areas, but on the
    # operator's yes to this very call: the marks, which keep areas apart, never.
    approved = False
    if tool == "Bash" and (reason := bypass(args.get("command", ""), cwd, areas)):
        command = args.get("command", "")
        places = [real(cwd), *mentioned_paths(command, areas, cwd), *(t for t, _ in sends_of(command, cwd))]
        if reason == MARKS_REWRITE or (why := approval(tool, shown, event, places, areas)):
            deny(f"area-guard: an agent does not switch the guards off or around ({reason})"
                 + ("" if reason == MARKS_REWRITE else f": {why}"))
            return 0
        approved = True
    # A push that rewrites the history of a repository whose destination line says `order` is the
    # operator's to approve, on every machine, as a change of the guards is.
    why, grants = forced_push_refusal(tool, args, event, cwd, areas, approved) if tool == "Bash" else (None, [])
    if why:
        deny(why)
        return 0

    def passed() -> int:
        """The call passes every judgement: the forced pushes it was approved for are granted now."""
        for repo, url in grants:
            force_push.give(repo, url)
        return 0

    if tool == "Bash" and children.rules.runs_registration(in_run_order(args.get("command", ""))):
        deny("area-guard: an agent does not register a child: the client does, once it has opened the child's tab")
        return 0
    written = str(real(args.get("file_path") or args.get("notebook_path") or "", cwd)) if tool in WRITES else ""
    if written.endswith("/agent-off") and (why := approval(tool, args, event, [Path(written)], areas)):
        deny(f"area-guard: an agent does not switch the entry guard off: {why}")
        return 0
    if tool in WRITES and any(name in written for name in marks_names()):
        deny("area-guard: an agent does not rewrite the entry guard's marks")
        return 0
    if (home := work_folder()) is not None:
        own = home / READS_FILE
        targets = [Path(written)] if tool in WRITES else \
            write_targets(args.get("command", ""), cwd) if tool == "Bash" else []
        if any(same_file(t, own) or t == own for t in targets):
            deny(f"area-guard: a session does not widen what it may read: {own} is the operator's, "
                 f"or another session's to write")
            return 0
    # What the guard judges from is the operator's to write, on every machine, but for what the operator
    # grants a session that has read inside no area. The call's own reading counts: marks are kept after it.
    transcript = event.get("transcript_path")
    writer = set(marks)
    if tool == "Bash" and areas and GRANT.is_file():
        command = args.get("command", "")
        writer |= {a for a in (area_of(p, areas) for p in bash_marks(command, cwd, areas)) if a and a != EXEMPT}
        writer |= remote_marks(command, cwd)
    what = kept(Path(written), transcript, writer) if tool in WRITES else \
        kept_by(args.get("command", ""), cwd, transcript, writer) if tool == "Bash" else None
    if what and tool in WRITES and ((what[1].endswith(ADDS_ONLY) and adds_openings(Path(written), tool, args, writer))
                                    or (not writer and adds_relay_lines(Path(written), tool, args))):
        what = None
    # The guard's settings change on the operator's yes; a transcript, which judges that yes, never.
    if what:
        is_setting = what[1].startswith(SETTINGS_WHY)
        if tool in WRITES:
            paths = [Path(written)]
        else:
            paths = [p for found in named(args.get("command", ""), cwd) for p in found if in_settings(p)]
        why = approval(tool, shown, event, paths or [real(cwd)], areas) if is_setting else None
        if not is_setting or why:
            deny(f"area-guard: an agent does not write or remove {what[0]}: {what[1]} "
                 f"(code written into a command counts as writing every path it names)"
                 + (f": {why}" if why else ""))
            return 0

    # A password, a key, a token or a login is the operator's to change (after the settings and the
    # transcripts, whose own reasons come first): an agent's call that changes
    # one passes on the operator's yes to that very call, as a change of the guards does.
    changed = credential_change(args.get("command", ""), cwd) if tool == "Bash" else \
        f"writes {written}, which keeps a password, a key or a token" \
        if tool in WRITES and credentials.credential_file(Path(written), real(str(Path.home()))) else None
    if changed and (why := approval(tool, shown, event, [real(cwd)], areas)):
        deny(f"area-guard: an agent does not change how the operator signs in ({changed}): {why}")
        return 0

    if areas and (why := area_words_refusal(tool, args, cwd, areas)):
        deny(why)
        return 0

    if tool == "Bash" and ticket_places.lists_every_place(args.get("command", "")):
        deny("area-guard: `peers.py --places` without `--session` prints the folder of every area's tickets, "
             "and a folder carries the name of its area: ask with `--session <your session>`")
        return 0
    if tool == "Bash" and (option := ticket_places.names_another_session(args.get("command", ""), session)):
        deny(f"area-guard: `peers.py {option}` names another session, and what it prints (a tickets folder, a "
             f"role) carries the names of the areas that session has read inside: name your own session, {session}")
        return 0
    if ticket_place := written_ticket_place(tool, args, cwd, written, areas):
        deny(f"area-guard: an agent does not write into the tickets folder {ticket_place}: "
             f"a ticket is written with `tabs ticket`")
        return 0

    if child is not None and (why := child_refusal(child, tool, args, cwd, written, transcript)):
        deny(why)
        return 0

    def private_area(path: Path) -> str | None:
        area = area_of(real(path), areas)
        return area if area != EXEMPT else None

    tabs = state.setdefault("tabs", {})
    try:
        reason = outgoing_module().check(tool, args, cwd, SEND_SCAN, frozenset(marks), private_area, tabs,
                                         event, STATE, shown=shown)
    except Exception as error:  # noqa: BLE001 — a hook that fails lets the call run: a check that breaks sends nothing
        where = error.__traceback__
        while where.tb_next:
            where = where.tb_next
        reason = (f"outgoing: the send check broke on this call ({type(error).__name__} in "
                  f"{where.tb_frame.f_code.co_name}() at line {where.tb_lineno}: {error}), so nothing is sent. "
                  f"Tell the guard's tab with the command")
    if reason:
        deny(reason)
        return 0
    # A browser call that opens a tab at a page names that page for the tab's later calls.
    if areas and (host := outgoing_module().opened_host(tool, args)):
        tabs.update({tab: host for tab in outgoing_module().tab_ids(args)})
        save_state(session, state)
    if not areas:
        return passed()
    touched: list[Path] = []
    remote: set[str] = set()

    if tool in READS:
        for key in ("file_path", "path", "notebook_path"):
            if args.get(key):
                touched.append(real(args[key], cwd))
        if tool == "Grep":
            # Grep walks the folder it is given (its own folder when none): every area inside it is read.
            folder = real(args.get("path") or cwd, cwd)
            if folder.is_dir():
                touched += roots_under([(folder, [])], areas)
    elif tool == "Bash":
        command = args.get("command", "")
        touched += bash_marks(command, cwd, areas)
        remote = remote_marks(command, cwd)
        def refuses(path: Path) -> bool:
            return not may_write(path, marks, areas)

        argument_writes = script_argument_orders(command, cwd, None, marks, refuses=refuses)[0] if marks else []
        for target in [*write_targets(command, cwd), *argument_writes] if marks else []:
            if not may_write(target, marks, areas):
                deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                     f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}")
                return 0
        for target, dest_args in sends_of(command, cwd) if marks else []:
            if area_of(target, areas) == EXEMPT:
                # The operator's own notes: their commits and pushes are scanned by the git hooks.
                continue
            if not dest_args:
                # A commit lands in its repository: judged as writing a file there.
                place, guess_why = target, None
                refused = not may_write(target, marks, areas)
                if refused and handoff_folders():
                    why = handoff_commit_refusal(target, areas, commit_scope.scope_of(
                        shell_words(command), outgoing_module().SHELL_BREAK))
                    if why is None:
                        refused = False
                    elif repo_root(target) in {repo_root(f) for f in handoff_folders()}:
                        deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so a commit in "
                             f"{repo_root(target)} passes only as a handoff, and it is not one: {why}")
                        return 0
            else:
                place, guess_why = destination(target, dest_args)
                refused = place is None or not allowed(place, marks, areas)
            if refused:
                where = "a public repository or another place outside every area" if place is None \
                    else str(repo_root(place) or place)
                caveat = f" ({guess_why})" if guess_why else ""
                deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                     f"send to {where}{caveat} (areas: {AREAS}). Do it in another session")
                return 0
    elif tool in WRITES:
        target = real(args.get("file_path") or args.get("notebook_path") or "", cwd)
        if marks and not may_write(target, marks, areas) and (folder := handoff_of(target)):
            if why := handoff_refusal(folder, written_text(tool, args), areas):
                deny(f"area-guard: {target} is in a handoff folder, but what is written there may not hold "
                     f"a copy of another area's private documents: {why}")
            return 0
        if marks and not may_write(target, marks, areas):
            deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                 f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}")
            return 0

    read, unchecked = service_areas(tool, args, cwd, tabs)
    remote |= read
    recorded = record_areas(tool, args, cwd) - {EXEMPT, NO_AREA}
    new = {a for a in (area_of(p, areas) for p in touched) if a and a != EXEMPT} | remote | recorded
    if (reachable := reach(areas)) is not None and (beyond := new - reachable):
        deny(f"area-guard: this session reads only inside {', '.join(sorted(reachable)) or 'no area'} "
             f"(it works in {work_folder()}), and this call reads inside {', '.join(sorted(beyond))}"
             f"{' (it cannot be checked: ' + '; '.join(unchecked) + ')' if unchecked else ''}"
             f"{' (a conversation record holds what its session read inside)' if beyond & recorded else ''}. "
             f"{ask_whom(beyond, areas, marks)}")
        return 0
    if new - marks:
        state["areas"] = sorted(read_marks | new)
        save_state(session, state)
    return passed()


if __name__ == "__main__":
    sys.exit(main())
