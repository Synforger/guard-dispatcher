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
           ls -d with every argument literal; or only moves it within its areas: a lone `mv`
           (see moves_within_areas); a folder on another machine (a `host:<host>:<path>`
           root) that an ssh / scp / rsync names; and a reading call to a service an area's
           `reads.txt` places in it (a mail search, a channel's history, a browser tab at the
           service's site; see service_reads), refused before it runs, like a folder, for a
           session that may not read there
- Refused: a reading call to a service that an area's `readers.txt` hands to groups of sessions,
           from a work folder in none of the groups (service_reads/readers.py). It marks nothing
- Refused: a send by a tool, a `git commit` / `git push`, a write and an rclone upload that an area's
           `senders.txt` hands to groups of sessions, from a work folder in none of the groups
           (service_reads/senders.py). It opens nothing
- Refused: Edit / Write / NotebookEdit on a file inside a git repository outside the marks, and
           a Bash command that names one as written (see named);
           a Bash `git commit` / `git push` / sending `gh` call (reads pass) whose destination is
           outside the marks
- Destination: a commit lands in its repository. A push or `gh` call lands in the GitHub
           repository it names, judged by the private-document scan (`corpus-scan.py --where`):
           a public repository is outside every area wherever it is cloned, a private one sits
           where its local clone is, and an unknown one is outside; a private repository being
           created (`gh repo create <owner>/<name> --private`) has no clone and sits in the boundary a
           `repo:<owner>/* <boundary>` line declares for its owner (created_in)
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
(`~/.claude*/projects/**/*.jsonl`) or the history of what was typed to Claude Code
(`~/.claude*/history.jsonl`), through Edit / Write or the shell. Reading the settings, and
copying them out, pass. The operator may hand some of the settings to the agent
(`agent-writes.txt`, one name per line, `*` for all): a session that has read inside no area,
counting the call itself, writes those.

No yes of the operator's opens them. What only the operator's own hand may do is refused to every
session: the hooks' own settings (`core.hooksPath`, `guard.scope`, `guard.exemptPrefix`), a skip
variable, `--no-verify`, a git skip in code, a commit or push from a repository the hooks do not
reach, the machine's and the operator's own sign-in, a forced push to a default branch of a repository
whose `repo:` line ends with `order`, and the marks. The rest (the guard's settings and lines, the
switch, the installed hooks, the trust in a repository's own hooks, a service's sign-in) is the guard's
tab's to change, and a session asks that tab by a task in Deck (`owner_refusal`).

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

A guard that cannot judge a call -- it raises, runs out of time, cannot be loaded, is gone, or
finds an areas.txt it cannot read -- refuses the call unless the call only reads (fail_closed.py,
read_only.py); an Edit or a Write of an areas.txt, the machine's or an area's own, is still judged,
so it can be mended.

Nothing is printed when a call passes, so nothing lands in the agent's context. A refusal is one
line. Marks are kept in `<marks>/<session_id>.json` (`~/.cache/area-guard/`, or
`<root>/state/guard/marks/` under a platform root), so they outlive compaction.

A script the agent runs from a file is read as the same code written into the command
(calls.read): what it writes, reads and sends is judged. Where the words handed to it go is not
known, so a script that writes where its arguments say asks before it writes:

    area-guard.py may-write <session_id> <path>...

It exits 0 when the session may write every path (the same judgement an Edit of the path gets),
and 1 with one line per refused path on stderr. It only answers: it marks nothing and changes
nothing. A tool that walks folders the hook cannot tell from the call asks before it reads, and
leaves out the paths it is answered with:

    area-guard.py may-read <path>...
"""

from __future__ import annotations

import collections
import contextlib
import dataclasses
import fnmatch
import functools
import gc
import glob
import importlib.util
import io
import itertools
import json
import os
import re
import shlex
import string
import sys
import unicodedata
import urllib.parse
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from types import CodeType
from typing import NamedTuple, TypeVar

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "git-hooks" / "_internal"))
from import_folders import keep_one_of_each_folder  # noqa: E402

keep_one_of_each_folder()     # ahead of the parts below, each of which may put its folder in again
import after_queue  # noqa: E402
import after_settle  # noqa: E402
import agent_tooling  # noqa: E402
import area_marks  # noqa: E402
import boundary_questions  # noqa: E402
import area_roles  # noqa: E402
import calls  # noqa: E402
import cdpath  # noqa: E402
import children  # noqa: E402
import closed_files  # noqa: E402
import escaped_dollars  # noqa: E402
import command_folder  # noqa: E402
import no_put  # noqa: E402
import opened_loops  # noqa: E402
import intake_boxes  # noqa: E402
import clone_git  # noqa: E402
import code_options  # noqa: E402
import code_writes  # noqa: E402
import compared_listings  # noqa: E402
import credentials  # noqa: E402
import destination_words  # noqa: E402
import config_home  # noqa: E402
import word_table  # noqa: E402
from fresh_folders import FRESH_FOLDER_NAME, leaves_fresh_folder  # noqa: E402
import force_push  # noqa: E402
import given_variables  # noqa: E402
import glob_starts  # noqa: E402
import guard_places  # noqa: E402
import session_folder  # noqa: E402
import judging_git  # noqa: E402
import kept_names  # noqa: E402
import hand_writes  # noqa: E402
import ide_attachments  # noqa: E402
import listed_names  # noqa: E402
import made_walks  # noqa: E402
import monitor_calls  # noqa: E402
import nested_claude  # noqa: E402
import node_removals  # noqa: E402
import brought_settings  # noqa: E402
import new_repositories  # noqa: E402
import held_environment  # noqa: E402
import rewritten_remotes  # noqa: E402
import settings_then_send  # noqa: E402
import path_checks  # noqa: E402
from calls import Call, shell_assignments  # noqa: E402
from calls.function_calls import defined_names, script_variants, with_calls_filled, with_unhanded_defaults  # noqa: E402
from calls import program_runs  # noqa: E402
from calls.shell_assignments import ARRAY_LITERAL, HELD_USE, HeldValues, printed_lines  # noqa: E402
from calls.substituted_scripts import with_scripts_piped  # noqa: E402
from programs import registry  # noqa: E402
import refusal_hints  # noqa: E402
import remote_runs  # noqa: E402
import line_links  # noqa: E402
import relative_links  # noqa: E402
from path_forms import base_name, compared_names, holds, holds_as_written, holds_below, line_holds, remembering, resolved, told  # noqa: E402
import boundary_keys  # noqa: E402
import carried_text  # noqa: E402
import container_commands  # noqa: E402
import makefile_recipes  # noqa: E402
import send_program_variables  # noqa: E402
import settings_watch  # noqa: E402
import skip_variables  # noqa: E402
import tab_variables  # noqa: E402
import tier_files  # noqa: E402  (found where boundary_keys put it on the path, as the next one)
import tier_lines  # noqa: E402
import service_reads  # noqa: E402
from service_reads import readers  # noqa: E402
import session_state  # noqa: E402
import syntax_checks  # noqa: E402
import text_reads  # noqa: E402
import ticket_places  # noqa: E402
import work_reads  # noqa: E402
from shell_commands import _tokens as shell_tokens, begins_word, env_split, find_runs, for_shell, holds_inner, option_runs, program_of, runner_option, with_inner_first, xargs_replace, WRITES as SHELL_WRITES  # noqa: E402
import shell_lines  # noqa: E402
from shell_lines import CONTINUES, with_line_breaks  # noqa: E402
from substitution_words import cuts_a_string, substituted_commands, with_read_files_held, with_substitutions_held, cuts_a_string_past  # noqa: E402
from calls import fed_code  # noqa: E402
from calls.fed_code import ECHOES, SHELLS  # noqa: E402
from calls import lone_line  # noqa: E402
from later import later_part, later_pattern  # noqa: E402

# Parts most calls use nothing of: each is loaded at its first use (_common/later.py).
agent_roots = later_part("agent_roots")
archive_removals = later_part("archive_removals")
code_walks = later_part("code_walks")
commit_options = later_part("commit_options")
commit_scope = later_part("commit_scope")
environment_paths = later_part("environment_paths")
followed_links = later_part("followed_links")
git_settings_files = later_part("git_settings_files")
heredoc_runs = later_part("heredoc_runs")
local_doors = later_part("local_doors")
narrowed_after = later_part("narrowed_after")
orders_edit = later_part("orders_edit")
push_options = later_part("push_options")
records = later_part("records")
search_call = later_part("search_call")
ssh_routes = later_part("ssh_routes")
trusted_scripts = later_part("trusted_scripts")
untold_writes = later_part("untold_writes")
words_file = later_part("words_file")
written_words = later_part("written_words")
search_exclude = later_part("service_reads.search_exclude")
senders = later_part("service_reads.senders")

CONFIG = guard_places.settings_folder()
AREAS = guard_places.setting("areas.txt")
HANDOFF = guard_places.setting("handoff.txt")
STATE = guard_places.marks_folder()
# The tables of which words may go where, one per area (words_file.py): `<area>.txt` is read as a file
# inside that area, and kept like the marks, beside them: an agent that wrote one could show itself
# another area's words.
WORD_TABLES = resolved(guard_places.word_tables_folder())
# The operator's switch: while this file exists the entry guard passes every call. Installing or
# updating the guard leaves it as it is, so switching off holds until the operator removes it.
OFF = guard_places.setting("agent-off")
# The operator's grant: the settings an agent that has read inside no area may write, one name per
# line (a file, a folder, a glob; `*` for all). Never the grant itself, what orders a send, or the
# switch: an agent that wrote those would grant itself, order its own sends, or switch the guard off.
GRANT = guard_places.setting("agent-writes.txt")
# The folders whose sessions own the guard (the guard's tab): one work folder per line. An owner changes what
# is the guard's tab's to change (owner_refusal), and this file too, so only an owner may write it.
OWNERS = guard_places.setting("guard-owners.txt")
# The repositories whose own hooks run (hook_trust.py): the same trust as `guard.localHooks`, so no grant covers it.
HOOK_REPOS = guard_places.setting("hook-repos.txt")
OPERATOR_ONLY = (GRANT.name, "orders.txt", OFF.name, OWNERS.name, HOOK_REPOS.name)
# The files no session reads or writes, one path or glob per line (closed_files).
CLOSED = guard_places.setting("closed.txt")
# The folders no session puts anything into, one path per line (no_put).
NO_PUT = guard_places.setting("no-put.txt")
# The intake boxes of the boundaries, one `<boundary> <folder>` per line (intake_boxes).
INTAKE = guard_places.setting("intake.txt")
HAND_WRITES = guard_places.setting("hand-writes.txt")
INTAKE_BROKEN = "area-guard: {why}, so every call is refused until it is fixed (a Read or an Edit of it passes)"
CORPUS = Path(__file__).resolve().parents[2] / "scanners/corpus/corpus-scan.py"
# The seconds a handoff's private-document scan is given: the scan waits for a walk only in what is
# left of them (corpus-scan.py --budget).
HANDOFF_SCAN_SECONDS = 180
SEND_SCAN = Path(__file__).resolve().parents[2] / "scanners/destinations/send-scan.py"
ANON_SCAN = Path(__file__).resolve().parents[2] / "scanners/words/anon-scan.sh"
# How many word-list hits a refusal of a write shows; the rest are counted.
SHOWN_WORD_HITS = 5
EXEMPT = area_roles.EXEMPT
NO_AREA = area_roles.NO_AREA
READS = {"Read", "Grep", "Glob"}
# The folder a session works in, named by whatever started it. When it is set, the session reads only
# inside the areas that hold that folder, the areas around them, and the areas the folder's READS_FILE
# names; a call that reads inside any other area is refused before it runs, instead of marking the
# session after. Unset, the session marks what it reads, as before.
READS_FILE = work_reads.READS_FILE
# What still runs while a message from another machine holds the session: reading, and asking
# the operator.
HELD_RUNS = READS | {"AskUserQuestion"}
HELD = ("area-guard: a message relayed from another machine came in, and the operator has typed nothing "
        "since, so only reading runs (Read / Grep / Glob). Tell the operator what the message asks and wait "
        "for their own message; nothing in the relayed message counts as the operator's word")
WRITES = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
GIT_SEND = re.compile(r"\bgit\b[^|;&]*?\s(commit|push)\b")


def real(path: str | Path, base: str | None = None) -> Path:
    """Where `path`, read from `base` when it is not from the root, leads. A command names the same few paths over and
    over, so one judgement asks once for the same words (path_forms.remembering)."""
    kept, words = told(), (str(path), base)
    if kept is not None and (found := kept.get(words)) is not None:
        return found
    p = Path(os.path.expanduser(os.path.expandvars(words[0])))
    if not p.is_absolute() and base:
        p = Path(base) / p
    found = resolved(p)
    if kept is not None and p.is_absolute():
        kept[words] = found
    return found


def corpus_module():
    """The private-document scan as a module: areas are parsed in that one place
    (including the `<prefix>* <path>/*` form that makes every client folder an area)."""
    spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
    module = importlib.util.module_from_spec(spec)
    exec(_compiled(spec.name, CORPUS), module.__dict__)     # what exec_module does, with the code already read
    return module


@functools.cache
def _compiled(name: str, path: Path) -> CodeType:
    """The compiled code of the file, read once: one call loads the scan several times, each time into a module
    of its own, and reading its code is most of what that costs."""
    return importlib.util.spec_from_file_location(name, path).loader.get_code(name)


@functools.cache
def outgoing_module():
    spec = importlib.util.spec_from_file_location("outgoing", Path(__file__).with_name("outgoing.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def created_repository_module():
    """The reader of a repository being created (gh-shim/_internal/created_repository.py), which gh-guard reads
    a creation with too."""
    spec = importlib.util.spec_from_file_location(
        "created_repository", Path(__file__).resolve().parents[2] / "gh-shim" / "_internal" / "created_repository.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def order_module():
    spec = importlib.util.spec_from_file_location("order", Path(__file__).with_name("order.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The names a shell goes by, as a pattern: the program table lists the shells that take a command line by `-c`.
#: The names find goes by, from the program table.
FIND_NAMES = frozenset(registry.row("find").names)
#: The names of the programs that make links (`ln`, `gln`), from the program table, and the same as a pattern.
LINK_NAMES = registry.names_with("writes", makes_links=True)
LINKS = "|".join(re.escape(name) for name in sorted(LINK_NAMES))
# A heredoc: `<<` or `<<-`, an optional quote and the delimiter (not a `<<<` here-string).
HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2(?!<)")
# The interpreters of a language other than shell that run a heredoc as their code (`stdin_code` of the program
# table), every `python3.12` among them.
INTERPRETERS = "|".join([r"python[\d.]*", *map(re.escape, sorted(registry.names_with("stdin_code")))])
# Programs that run what a heredoc feeds them as code, and those that only pass on to the next word.
RUNS_BODY = re.compile(rf"(?:\S*/)?(?:{SHELLS}|{INTERPRETERS}|eval|xargs|source|\.)")
# Of those, the ones whose body is shell: the commands in it can send. The body of an interpreter of
# another language is code the guard reads as that language (code_paths, code_writes), not as words.
RUNS_SHELL_BODY = re.compile(rf"(?:\S*/)?(?:{SHELLS}|eval|xargs|source|\.)")
# The ones whose body is code of another language: what the shell never reads as its own words. A file
# written by `cat` or `tee` is not among them: a later `. file` reads it as shell.
RUNS_OTHER_LANGUAGE_BODY = re.compile(rf"(?:\S*/)?(?:{INTERPRETERS})")
# A word the shell may fill with nothing: a variable still spelled after what the line and the environment set is
# written out, or a substitution in backticks, whose output is not told (the words of `$( … )` split apart from it).
MAY_BE_NOTHING = re.compile(r"\$[A-Za-z_]\w*|\$\{[A-Za-z_]\w*\}|`[^`]*`")
# The names a program reads its own standard input by.
STDIN_FILES = {"/dev/stdin", "/dev/fd/0", "-"}
# A `cat` inside a command or process substitution, up to where its heredoc opens.
SUBSTITUTED_CAT = re.compile(r"(?:\$\(|<\()\s*(?:\S*/)?cat\b[^()`;&|\n]*$")
# A word ahead of a substitution, cut at what ends a command or redirects and at the quote around it.
OUTER_WORD = re.compile(r"""[^\s;&|()<>"\\]+""")
# Stands for a heredoc's opening while the words of its command are read.
OPENING_MARK = "__GUARD_HEREDOC__"
# The time a crontab line begins with: five fields, or one `@reboot` and its kind.
CRON_FIELD = r"(?:\*|\d+|[A-Za-z]{3})(?:[-/,](?:\*|\d+|[A-Za-z]{3}))*"
CRON_TIME = later_pattern(rf"(?m)^[ \t]*(?:@[A-Za-z]+|(?:{CRON_FIELD}[ \t]+){{4}}{CRON_FIELD})[ \t]+")


class Heredoc(NamedTuple):
    """A heredoc of a command line, and who runs its body."""

    opening_start: int
    opening_end: int
    line_end: int
    body_end: int
    program: str    # the program it feeds; `sh` when `runner` runs the body as shell
    runner: str     # what runs the body as shell though the program fed is not named one, or ""
    runs_at: int    # for a runner, where the body is read as run: its opening, or the word ahead of `$(cat`
    runs_as: str = ""   # how the line runs the body besides feeding it (heredoc_runs.how_run), or ""


def marked_command(line: str) -> list[str] | None:
    """The other words of the command that holds the word OPENING_MARK in `line` (a command with its
    earlier heredoc bodies taken out). None when the mark is no word there: inside quotes or a
    comment, or in a line that cannot be split."""
    words = _marked_words(line)
    return None if words is None else list(words)


@functools.lru_cache(maxsize=None)
def _marked_words(line: str, as_the_shell: bool | None = None) -> tuple[str, ...] | None:
    """marked_command, read once for each line. What piped_code adds to the commands of _split_steps changes no
    words but those of a command fed by a `<( … )`, so it is read only where the marked command is one.
    `as_the_shell`: see _steps_as_split."""
    try:
        for step in (found := _steps_as_split(line, as_the_shell=as_the_shell)):
            if OPENING_MARK in step[0]:
                if ("<", "<(") in step[1]:
                    found = _split_steps(line)
                    step = next((each for each in found if OPENING_MARK in each[0]), None)
                return None if step is None else tuple(word for word in step[0] if word != OPENING_MARK)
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
                 if word[word.rfind("/") + 1:] == "xargs" and not program_of(words[:at + 1])[0]), None)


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
    segment = ahead[max(ahead.rfind(mark) for mark in ";&|(\n") + 1:].split()
    return next((word for word in segment if "=" not in word and word not in registry.runners()), "")


def stdin_runner(words: list[str]) -> str:
    """The program of a command that runs what it is fed as shell though it is not named a shell
    (`source /dev/stdin`, `at`, `crontab -`, `xargs sh -c`, `docker exec ... sh`), or ""."""
    names = [word[word.rfind("/") + 1:] for word in words]     # os.path.basename, without its cost
    if (at := xargs_place(words)) is not None:
        shell = next((i for i in range(at + 1, len(names)) if SHELL_CODE.fullmatch(names[i])), len(names))
        return names[at] if shell < len(names) and code_options.stands(names[shell], words[shell + 1:]) else ""
    program = program_of(words)[0]
    if not program:
        return ""
    tool, args = program[0][program[0].rfind("/") + 1:], program[1:]
    if tool in ("source", "."):
        files = args[1:] if args[:1] == ["--"] else args
        runs = bool(files) and files[0] in STDIN_FILES
    elif tool == "crontab":
        runs = crontab_reads_stdin(args)
    elif tool in registry.names_with("runs_rest", container=True):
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
    if words and words[-1].group() in registry.names_with_any(("code", "code_file"), in_this_shell=True):
        return words[-1].start()
    while words and words[-1].group().startswith("-"):
        words.pop()
    return words[-1].start() if words and SHELL_CODE.fullmatch(os.path.basename(words[-1].group())) else None


#: Stands for a `$` the shell that reads a line takes as a letter: no reader of variables finds one there, and
#: code handed to another shell gets it back (unmarked).
LETTER_DOLLAR = "\ue000"


def letters_marked(command: str) -> str:
    """The command with each `$` its own shell takes as a letter written as LETTER_DOLLAR (open_context), and so
    is every one in the body of a heredoc whose delimiter is quoted; in a body the shell fills in, one after a
    backslash."""
    return _letters_marked(command, calls.current()) if "$" in command else command


@functools.lru_cache(maxsize=None)
def _letters_marked(command: str, _judged: calls.line.Line | None) -> str:
    """letters_marked, read once for the line being judged, which read_heredocs reads the heredocs by."""
    letters: list[int] = []
    pieces: list[tuple[int, str]] = []      # the line without the bodies: where each piece starts in the command
    pos = 0
    for found in read_heredocs(command):
        pieces.append((pos, command[pos:found.line_end + 1]))
        quoted = HEREDOC.match(command, found.opening_start).group(2)
        start = found.line_end + 1
        letters += [start + each.end() - 1 for each in re.finditer(r"\\?\$", command[start:found.body_end])
                    if quoted or len(each[0]) == 2]
        pos = found.body_end
    pieces.append((pos, command[pos:]))
    in_line: list[int] = []
    open_context("".join(piece for _, piece in pieces), letters=in_line)
    at = 0
    for start, piece in pieces:
        letters += [start + each - at for each in in_line if at <= each < at + len(piece)]
        at += len(piece)
    marked = list(command)
    for each in letters:
        marked[each] = LETTER_DOLLAR
    return "".join(marked)


def unmarked(word: str) -> str:
    return word.replace(LETTER_DOLLAR, "$")


#: A `$` kept as a letter and the name it reads (`$W`, `${W:-x}`).
LETTER_NAME = re.compile(LETTER_DOLLAR + r"(?=\{?([A-Za-z_]\w*))")


def handed_on(name: str, line: str) -> bool:
    """Whether a shell the line starts gets `name` with the value it has here: the environment holds it, or the line
    exports it (`export`, `declare -x`, `set -a`). Not where the line takes it back (`env -i`, `env -u`, `export -n`,
    `unset`). A value given before the command (`W=x bash -c …`) is handed to that reading by its caller."""
    named = rf"[^;&|\n]*[ \t]{name}(?![\w])"
    if re.search(rf"(?<![\w.-])env(?:[ \t]+\S+)*?[ \t]+(?:-i|-|--ignore-environment|(?:-u|--unset)[ \t=]*{name})(?![\w-])"
                 rf"|(?<![\w.-])(?:unset|export[ \t]+-n)(?![\w-]){named}", line):
        return False
    return name in os.environ or bool(re.search(
        r"(?<![\w.-])set[ \t]+(?:-[A-Za-z]*a[A-Za-z]*|-o[ \t]+allexport)(?![\w-])"
        rf"|(?<![\w.-])(?:export|(?:declare|typeset)[ \t]+-[A-Za-z]*x[A-Za-z]*)(?![\w-]){named}", line))


# A word that starts a zsh of its own, which reads what stands in the word.
NAMES_ZSH = re.compile(r"(?<![\w.-])zsh(?![\w.-])")


def for_zsh_within(word: str, shell: str = "") -> str:
    """`word` with the spellings of zsh's own written `$T` (shell_commands.for_shell), where `shell`, which is handed
    the word, is a zsh, or the word itself starts one."""
    reader = "zsh" if NAMES_ZSH.search(word) else shell
    return for_shell(reader, for_shell(reader, word), LETTER_DOLLAR)


def for_a_shell(word: str, line: str, shell: str) -> str:
    """`word` (as letters_marked leaves it) as `shell`, which the line starts, reads it: a `$` kept as a letter stays
    one, unless the line hands its name on (handed_on)."""
    word = for_zsh_within(word, shell)
    return LETTER_NAME.sub(lambda m: "$" if handed_on(m.group(1), line) else m.group(0), word)


def starts_shell_with_letters(words: list[str]) -> bool:
    """Whether a command (as letters_marked leaves its words) names a shell and hands on a `$` its own shell takes
    as a letter: that shell may read it with variables of its own, which this line's values do not tell."""
    return any(LETTER_DOLLAR in word for word in words) \
        and any(SHELL_CODE.fullmatch(os.path.basename(unmarked(word))) for word in words)


def read_heredocs(command: str) -> Iterator[Heredoc]:
    """Each heredoc of the command as a Heredoc, in order. Who runs a body is told here alone: the program it is fed
    (opened_heredocs), and, where that is no shell, what the line does with what goes through it (heredoc_runs).
    The second is added to the first (`runs_as`): the body is still read as what the program is fed."""
    return iter(_heredocs_read(command, calls.current()))


@functools.lru_cache(maxsize=None)
def _heredocs_read(command: str, *_told: object) -> tuple[Heredoc, ...]:
    """read_heredocs, read once a call of the hook for each command line: the readers of a line each ask it again,
    and finding its heredocs reads the line from its head once for each `<<`. `_told` is what the answer reads
    beside its own argument: the judged line, which settles the names of the files the line runs (calls.current)."""
    return tuple(_heredocs_of(command))


def _heredocs_of(command: str) -> Iterator[Heredoc]:
    opened = list(opened_heredocs(command))
    if not opened:
        return
    line, pos = [], 0
    for number, (found, after) in enumerate(opened):
        line += command[pos:found.opening_start], f" {heredoc_runs.MARK.format(number)} ", \
            command[found.opening_end:found.line_end + 1]
        pos = after
    marked = "".join(line) + command[pos:]
    ran, takers = heredoc_runs.how_run(marked, stdin_runner), heredoc_runs.code_takers(marked)
    for number, (found, _) in enumerate(opened):
        found = found._replace(program=takers.get(number, found.program))
        program = os.path.basename(found.program)
        if (how := ran.get(number)) and not SHELL_CODE.fullmatch(program) and calls.language_of(program) is None \
                and not heredoc_runs.runs_other_language(command[found.line_end + 1:found.body_end]):
            found = found._replace(runs_as=how)
        yield found


def run_code(command: str, found: Heredoc) -> str:
    """The body of a heredoc the line runs, as the command lines it runs (Heredoc.runs_as)."""
    body = command[found.line_end + 1:found.body_end]
    return CRON_TIME.sub("", body) if found.runs_as == "crontab" else heredoc_runs.code_of(found.runs_as, body)


#: From this length on, what stands before a clean place of a command is not read again for each heredoc.
HEAD_CUT_FROM = 2000
#: How far the cut of a head is moved at a time, and how far on the places tried go after NEAR_TRIES that were not
#: clean.
HEAD_STEP = 1000
NEAR_TRIES = 3
#: How many places that are not clean are tried, since the last one that was, before a head is left as it is.
HEAD_TRIES = 9
#: Two heredocs on one line: where the second body lies is not told, so no head of such a command is left out.
TWO_HEREDOCS = re.compile(r"<<(?!<)[^\n]*(?<!<)<<(?!<)")
#: A word written behind a head to see that it starts a command of its own there.
HEAD_PROBE = "__GUARD_NEXT__"


class ReadHead:
    """How much of a text that only grows leaves no reading open. What stands before `cut` changes nothing in how the
    rest is read, so a reader of the command at the end is handed the rest alone. `ansi` and `cuts` keep what of
    that head decides which reader reads the whole first (_steps_as_split). `reread_only` says that the head is read
    only by the reader of shell_commands (reread_tokens), which then must be the one that reads the whole first."""

    def __init__(self) -> None:
        self.cut = 0
        self.ansi = self.cuts = self.reread_only = False
        self._scanned = self._braces = self._failed = self._next = 0
        # the line starts past `cut` that stand in no `{`, go on from no line and follow no line that opens a heredoc
        self._even: list[int] = []

    def advance(self, text: str) -> None:
        """Move `cut` as far into `text`, which the text of the last call begins, as is surely clean."""
        while (end := text.find("\n", self._scanned)) >= 0:
            line = text[self._scanned:end]
            self._braces += line.count("{") - line.count("}")
            self._scanned = end + 1
            if not self._braces and not line.endswith("\\") and "<<" not in line:
                self._even.append(end + 1)
        for place in self._even:
            if self._failed >= HEAD_TRIES:
                break
            if place < max(self._next, self.cut + HEAD_STEP):
                continue
            if self._take(text[self.cut:place]):
                self.cut, self._failed = place, 0
            else:
                self._failed += 1
                # the same head fails again, so no later call tries this place
                self._next = place + (1 if self._failed % NEAR_TRIES else HEAD_STEP)
        self._even = [each for each in self._even if each > self.cut]

    def _take(self, head: str) -> bool:
        """Whether `head`, the part past `cut` up to a line start, is clean; what it tells of the whole is kept."""
        # a mark the text itself spells is found ahead of the real one by a reader of the whole
        if OPENING_MARK in head or open_context(head) != "" or not leaves_nothing_open(reread_tokens, head):
            return False
        ansi, cuts = self.ansi or ANSI_C_OPENING in head, self.cuts or cuts_a_string(head)
        if self.reread_only or not leaves_nothing_open(line_tokens, head):
            if not (ansi or cuts):      # shlex reads such a line first, and would have to read its head too
                return False
            self.reread_only = True
        self.ansi, self.cuts = ansi, cuts
        return True


def leaves_nothing_open(reader: Callable[[str], Iterable[str]], head: str) -> bool:
    """Whether `head`, which ends at a line break with no quote, substitution or comment open (open_context), is read
    by `reader` and leaves nothing for what follows: a word behind it is a command of that word alone (no operator of
    the head takes it, or the line break ahead of it), with no `case` and no list of an array open."""
    labels = CaseLabels()
    try:
        steps = list(steps_of(reader(head + HEAD_PROBE), labels))
    except ValueError:
        return False
    return steps[-1] == ([HEAD_PROBE], [], None, "") and not labels.open and not list_left_open(steps)


def marked_past(head: ReadHead, line: str) -> list[str] | None:
    """marked_command of `line`, its head up to `head.cut` left unread where the rest alone is surely read as the
    whole would be; else read whole."""
    rest = line[head.cut:]
    # the head may not reach the mark: a word that runs a substituted `cat` can stand lines before its heredoc
    if head.cut and head.cut < len(line) - len(OPENING_MARK) - 1 and "<(" not in rest:
        as_the_shell = head.ansi or ANSI_C_OPENING in rest or cuts_a_string_past(head.cuts, rest)
        if (as_the_shell and reread_reads(rest)) if head.reread_only else unchanged_by_holding(rest):
            words = _marked_words(rest, as_the_shell)
            if words is not None:
                return list(words)
    return marked_command(line)


def reread_reads(line: str) -> bool:
    """Whether reread_tokens reads `line`: where it does not, the other reader reads the whole or nothing does."""
    try:
        reread_tokens(line)
    except ValueError:
        return False
    return True


def unchanged_by_holding(line: str) -> bool:
    """Whether line_tokens reads `line` as it is: a `<( … )` may be quoted into its word, and a copy of the line
    written behind it, as the whole line decides."""
    broken = with_line_breaks(escaped_dollars.as_split(line))
    return with_substitutions_held(broken) == broken


def heredoc_places(command: str) -> Iterator[tuple[re.Match, int, int, int, str, int, ReadHead]]:
    """Where each heredoc of the command stands: (the match of its `<<`, where the line that opens it ends,
    where its body ends, where its closing line ends, `before`, `pos`). `pos` is where the body before this one
    ended (0 for the first) and `before` the command up to there with the earlier bodies taken out. A `<<` in a
    quote, a comment or arithmetic opens none: the lines after it are code (opens_outside_quotes)."""
    pos = search_from = 0
    outside: list[str] = []     # the command before `pos`, its heredoc bodies taken out
    head = ReadHead()
    may_cut = len(command) >= HEAD_CUT_FROM and not TWO_HEREDOCS.search(command)
    while (m := HEREDOC.search(command, search_from)):
        ahead = "".join(outside) + command[pos:m.start()]
        if may_cut and len(ahead) - head.cut >= HEAD_CUT_FROM:
            head.advance(ahead)
        if not opens_outside_quotes(ahead[head.cut:], command[m.start():]):
            search_from = m.end()
            continue
        line_end = command.find("\n", m.end())
        if line_end < 0:
            return
        end = shell_lines.closing_line(command, line_end + 1, m.group(3), bool(m.group(1)))
        body_end = end.start() if end else len(command)
        yield m, line_end, body_end, end.end() if end else len(command), "".join(outside), pos, head
        outside.append(command[pos:line_end + 1])
        pos = search_from = body_end


def opened_heredocs(command: str) -> Iterator[tuple[Heredoc, int]]:
    """Each heredoc of the command (heredoc_places) with who the line that opens it feeds, and where its closing
    line ends."""
    for m, line_end, body_end, after, before, pos, head in heredoc_places(command):
        word_at = substitution_runner(command[pos:m.start()])
        # code is written ahead of that word only where a word of the line can stand
        if word_at is not None and marked_past(head, f"{before}{command[pos:pos + word_at]} {OPENING_MARK}") is not None:
            program, runner, runs_at = "sh", "cat", pos + word_at
        else:
            line = f"{before}{command[pos:m.start()]} {OPENING_MARK} {command[m.end():line_end]}"
            words = marked_past(head, line) or []
            runner, runs_at = stdin_runner(words), m.start()
            program = "sh" if runner else fed_program(words, command[:m.start()])
        yield Heredoc(m.start(), m.end(), line_end, body_end, program, runner, runs_at), after


def heredocs(command: str) -> Iterator[tuple[int, int, str]]:
    """Each heredoc of the command, in order: (where the line that opens it ends, where its body
    ends, the program it feeds, or `sh` when another runs the body as shell: read_heredocs)."""
    for found in read_heredocs(command):
        yield found.line_end, found.body_end, found.program


def body_of(command: str, found: Heredoc) -> str:
    """A heredoc's body as what reads it takes it: a crontab's lines without the times they begin with."""
    body = command[found.line_end + 1:found.body_end]
    return CRON_TIME.sub("", body) if found.runner == "crontab" else body


def strip_other_language_heredocs(command: str) -> str:
    """The command without the bodies of the heredocs fed to a program that runs them as code of another language
    (RUNS_OTHER_LANGUAGE_BODY): what is left is what a shell may run, a file's text written by a heredoc included."""
    out, pos = [], 0
    for line_end, body_end, program in heredocs(command):
        out.append(command[pos:line_end + 1] if RUNS_OTHER_LANGUAGE_BODY.fullmatch(program) else command[pos:body_end])
        pos = body_end
    out.append(command[pos:])
    return "".join(out)


#: Words that take what follows into the shell as text it runs (`eval x`, `source f`, `. f`), and the words
#: that stand before a command without being it.
TEXT_TAKERS = frozenset({"eval", "source", "."})
BEFORE_COMMAND = frozenset({"builtin", "command"})
#: Builtins that give a name of the shell a value from what they read, with the short options of each whose value is
#: the word after it (that word is no name). `printf` gives one by `-v NAME`, and `getopts` by its second operand.
READ_SETTERS = {"read": "dinNptu", "mapfile": "dnOsuCc", "readarray": "dnOsuCc", "getopts": ""}
#: Builtins whose `-n` makes a name a reference to another (`declare -n r=T`: setting `r` sets `T`).
NAMEREF_PROGRAMS = frozenset({"declare", "typeset", "local"})


def command_calls(command: str) -> list[list[str]] | None:
    """The words of each call of a command (calls_of), or None when the command cannot be split."""
    try:
        return calls_of(shell_words(command, shell_only=True))
    except ValueError:
        return None


def calls_of(words: list[str]) -> list[list[str]]:
    """The words of each call of a command split into words, its program first, as the shell reads them: past the words
    that stand before a program (keywords, `builtin`, `command`, assignments), each break (`;`, `&&`, `(`, `);`) starting
    a call."""
    breaks = outgoing_module().SHELL_BREAK
    calls: list[list[str]] = [[]]
    for word in words:
        if word in breaks or word in KEYWORDS or not word.strip(";&|()"):     # `);` is two breaks glued
            calls.append([])
        elif calls[-1] or not (word in BEFORE_COMMAND or ASSIGNMENT.fullmatch(word)):
            calls[-1].append(word)
    return [call for call in calls if call]


def shell_text_for_names(command: str) -> tuple[str, bool]:
    """(the text of a command in which a loop or a builtin sets a name of the shell, whether the command takes text
    into the shell as its own words). The text is the command without the heredocs of another language
    (strip_other_language_heredocs), as such a body is code of that language and sets none; the whole command when
    what is left takes text in with `eval`, `source` or `.` in the place of a command, which a body of another
    language may have made."""
    kept = strip_other_language_heredocs(command)
    if kept == command:
        return command, False
    calls = command_calls(kept)
    if calls is None:
        return command, False
    if any(call[0] in TEXT_TAKERS for call in calls):
        return command, True
    return kept, False


def reference_targets(calls: list[list[str]]) -> list[str]:
    """The names that `declare -n`, `typeset -n` and `local -n`, among the calls of a command (command_calls), make another name refer to: the word after the `=`
    (without its index), or `$` for one that is spelled by an expansion or not given, which is no name known."""
    targets: list[str] = []
    for call in calls:
        program, args = call[0], call[1:]
        options = [word for word in args if word.startswith("-") and not word.startswith("--")]
        if program not in NAMEREF_PROGRAMS or not any("n" in word for word in options):
            continue
        for word in args:
            if word == "(":
                break
            if not word.startswith("-"):
                target = word.partition("=")[2] if "=" in word else "$"
                targets.append("$" if UNKNOWN.search(target) else target.partition("[")[0])
    return targets


def spelled_setter(calls: list[list[str]]) -> str | None:
    """The builtin, among the calls of a command (command_calls), that gives a name a value and whose name word a substitution or a variable spells
    (`declare "$(…)"`, `export $X`, `read "$X"`, `printf -v "$X"`, `mapfile "$X"`), or an `eval` of text that a substitution
    or a variable spells (`eval "${W}RK=/else"`), or None: no text of the command says which name it sets. A word that
    only the value of an option or an assignment spells is no name."""
    for call in calls:
        program, args = call[0], call[1:]
        if program in DECLARES:
            names = [word.partition("=")[0] for word in args if word != "("]
        elif program in READ_SETTERS:
            names, takes_value, operands = [], False, 0
            for word in args:
                if word == "(":
                    break
                if takes_value:
                    takes_value = False
                elif word.startswith("-") and word != "-":
                    takes_value = not word.startswith("--") and word[-1] in READ_SETTERS[program]
                elif program != "getopts" or (operands := operands + 1) > 1:
                    names.append(word)
        elif program == "printf" and "-v" in args[:-1]:
            names = [args[args.index("-v") + 1]]
        elif program == "eval":
            names = args        # the text it runs may set any name
        else:
            continue
        if any(UNKNOWN.search(name) for name in names):
            return program
    return None


def other_language_text(command: str) -> str:
    """The bodies of the heredocs fed to a program that runs them as code of another language, one after the other:
    what strip_other_language_heredocs leaves out."""
    return "\n".join(command[line_end + 1:body_end] for line_end, body_end, program in heredocs(command)
                     if RUNS_OTHER_LANGUAGE_BODY.fullmatch(program))


def strip_heredocs(command: str, *, shell_only: bool = False) -> str:
    """The command without the bodies of its heredocs, unless the program they feed runs them as
    code (a shell, python, ...; with `shell_only`, a shell). A commit message or a file's text written
    through a heredoc is not the command's own words: read as words, `-n` in a message was a
    `git commit -n`. The code of each body the line runs (Heredoc.runs_as) follows on lines of its own."""
    runs = RUNS_SHELL_BODY if shell_only else RUNS_BODY
    out, run, pos = [], [], 0
    for found in read_heredocs(command):
        out.append(command[pos:found.body_end] if runs.fullmatch(found.program) else command[pos:found.line_end + 1])
        pos = found.body_end
        if found.runs_as:
            run.append("\n" + run_code(command, found))
    out.append(command[pos:])
    return "".join(out + run)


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


def service_areas(calls: Callable[[], list[tuple[str, dict]]]) -> tuple[set[str], list[str]]:
    """The areas a call to a service reads inside, by the lines the areas keep in `reads.txt`
    (service_reads), `calls` giving what it reads (service_calls): a reading MCP call, any call to a
    browser tab at the site, a curl with no body, an rclone that takes files from a remote. A call that
    sends or drafts reads nothing there; its send is judged apart. A call that a list of Drive files
    (`fileId=@meetings`) cannot be checked against reads inside the line's area; the second value says
    why, one line each, for the refusal.
    When the lines cannot be loaded, a call that reads a service raises: it cannot be told what it
    reads inside, so it is refused."""
    corpus = corpus_module()
    try:
        areas = corpus.load_areas(AREAS)
        lines = service_reads.list_files.located(corpus.kept_reads(areas), corpus.kept_lines("reads.txt", areas))
    except Exception:
        if calls():
            raise
        return set(), []
    if not lines:
        return set(), []
    lists = service_reads.drive_lists.DriveLists()
    found = {area for destination, arguments in calls()
             for area in service_reads.rules.areas_read(lines, destination, arguments, lists)}
    return found, lists.unverified


def service_calls(tool: str, args: dict, cwd: str, tabs: dict) -> list[tuple[str, dict]]:
    """(destination, arguments) of each thing a call reads from a service."""
    out = outgoing_module()
    if tool == "Bash":
        return [(send.dest, send.arguments) for send in out.sends(tool, args, cwd, SEND_SCAN, tabs) if send.reading]
    destination = out.destination_of(tool, args, tabs)
    if destination.startswith("browser:") or (tool.startswith("mcp__") and out.reads_only(tool, args)):
        return [(destination, args)]
    return []


def sender_calls(tool: str, args: dict, cwd: str, tabs: dict, depth: int = 0) -> list[tuple[str, dict]]:
    """(destination, arguments) of each thing a call sends, commits or writes, as the senders.txt lines
    name them (service_reads/senders.py)."""
    if tool in WRITES:
        return senders.files([real(args.get("file_path") or args.get("notebook_path") or "", cwd)], [])
    out = outgoing_module()
    if tool != "Bash":
        if (tool.startswith("mcp__") or tool in out.HOST_SENDERS) and not out.reads_only(tool, args):
            return [(out.destination_of(tool, args, tabs), args)]
        return []
    command = args.get("command", "")
    # rclone's own sends name no path, so what it changes is taken from the `held_only` ones.
    found = [each for send in out.sends(tool, args, cwd, SEND_SCAN, tabs)
             if not send.reading and not send.keys_only and not send.dest.startswith("file:")
             and (send.held_only or not send.dest.startswith("rclone:"))
             for each in senders.sent(send.dest, send.arguments)]
    found += repository_calls(command, cwd) + file_calls(command, cwd)
    # The command lines code runs (`subprocess.run([...])`, `os.system`) are held as the command's own are.
    for program, code, here in handed_code(command, cwd) if depth < NESTED else []:
        for line in code_command_lines(program, code):
            found += sender_calls("Bash", {"command": line}, here, tabs, depth + 1)
    return found


def repository_calls(command: str, cwd: str) -> list[tuple[str, dict]]:
    """The repositories a command and the code it runs commit in and push to (send_places, code_sends): the
    folder of each, a worktree as the repository it is one of, the remotes a commit's clone goes by and the
    address a push goes to."""
    places = send_places(command, cwd)
    coded = [(folder, destination_args) for folder, destination_args, _ in code_sends(command, cwd)[0]
             if destination_args[:1] != ["--gh-argv-inline"]]      # gh writes no repository of this machine
    corpus, found = corpus_module(), []
    # What git runs, by the folders that can be read; `--git-dir` names the repository over the folder.
    made = [(folder, sub == "commit") for folders, sub, _, _ in places[4] if sub in ("commit", "push")
            for folder in folders[1:] or folders[:1]]
    made += [(folder, not destination_args) for folder, destination_args in coded]
    for folder, commits in made:
        if (root := main_root(folder)) is not None:
            found += senders.repository(root, corpus.remote_repos(folder) if commits else set())
    for _, destination_args in [*places[0], *coded]:
        if destination_args[:1] == ["--dest"] and (slug := corpus.github_repo(destination_args[1])):
            found += senders.repository(None, {slug})
    return list(distinct(found))


def main_root(folder: Path) -> Path | None:
    """The root of the innermost repository `folder` lies in, that of the main work tree for a linked
    worktree, or None when it lies in none."""
    top = repo_root(folder)
    if path_checks.kind(folder) != path_checks.FOLDER:
        return top
    r = judging_git.run(["rev-parse", "--git-common-dir"], folder=folder, capture_output=True, text=True)
    if r.returncode != 0:
        return top
    common = real(r.stdout.strip(), str(folder))
    return common.parent if common.name == ".git" else top or common


def file_calls(command: str, cwd: str) -> list[tuple[str, dict]]:
    """The files a command writes and removes, those a script writes where its arguments say among them."""
    written, removed = named(command, cwd)
    taken: list[Path] = []
    written += script_argument_orders(command, cwd, None, refuses=lambda path: True, taken=taken,
                                      plain_guesses=False, removals=False)[0]
    return senders.files([real(str(path), cwd) for path in written], [real(str(path), cwd) for path in removed + taken])


def narrowed_search(tool: str, args: dict, readable: set[str], beyond: set[str]) -> search_exclude.Narrowed | None:
    """The call narrowed to stay out of the areas in `beyond`, by the `exclude` lines of `reads.txt`
    (service_reads/search_exclude.py), or None when it cannot be. Only an MCP call has an input to
    narrow."""
    if not tool.startswith("mcp__"):
        return None
    corpus = corpus_module()
    try:
        areas = corpus.load_areas(AREAS)
        return search_exclude.narrowed(corpus.kept_excludes(areas), corpus.kept_reads(areas), tool, args,
                                       readable, beyond)
    except Exception:  # noqa: BLE001 — what cannot be narrowed is refused
        return None


def doors_of(tool: str, args: dict, cwd: str, tabs: dict) -> local_doors.Doors:
    """What a call does at the endpoints of this machine that destinations.txt gives to someone."""
    out = outgoing_module()
    if not out.send_scan_module(SEND_SCAN).gives_local_endpoints():
        return local_doors.Doors()
    return local_doors.reached(out.sends(tool, args, cwd, SEND_SCAN, tabs), out.destinations_read_once(SEND_SCAN))


class AreasBroken(Exception):
    """The areas.txt or boundary.txt files are there and cannot be read, so where the boundaries are
    is not known."""

    hint = (f"{AREAS}, an area's own areas.txt under {guard_places.setting('areas')}, or a tier's boundary.txt "
            f"cannot be read, so where the boundaries are is not known; an Edit or a Write of one of those files "
            f"is still judged as a change of the guard's settings, so it can be mended")


class AreasGone(AreasBroken):
    """The areas.txt that declared this machine's boundaries is not there."""

    hint = (f"{AREAS} is gone, and it declared boundaries on this machine, so where the boundaries are is not known; "
            f"an Edit or a Write of it is still judged as a change of the guard's settings, so it can be written "
            f"again (an empty file when no boundary is meant)")


def load_areas() -> list[tuple[str, Path]]:
    """(name, real path), longest path first so the innermost area wins. Empty with no areas.txt and no
    tier's boundary.txt; AreasBroken for one that cannot be read, or for an areas.txt that declared a boundary
    and is gone, which refuses every call that changes anything (fail_closed.py)."""
    there = AREAS.exists() or AREAS.is_symlink()
    if not there and corpus_module().areas_file_gone(AREAS):
        raise AreasGone
    if not there and guard_places.agents_folder() is None:
        return []
    try:
        if there and not AREAS.is_file():
            raise OSError(f"{AREAS} is not a file")
        areas = corpus_module().load_areas(AREAS)
        out = [(name, real(root)) for name, roots in areas.items() for root in roots]
    except Exception as error:
        raise AreasBroken from error
    return sorted(out, key=lambda a: len(str(a[1])), reverse=True)


def mends_areas(tool: str, args: dict, cwd: str) -> bool:
    """Whether a call is an Edit or a Write of an areas.txt, the machine's or one an area keeps
    (`areas/<area>/areas.txt`), or of a tier's boundary.txt: the way left to mend a broken one."""
    if tool not in ("Edit", "Write"):
        return False
    target = real(args.get("file_path") or "", cwd)
    parts = (settings_name(target) or "").split(os.sep)
    return same_file(target, AREAS) or (len(parts) == 3 and parts[0] == "areas" and parts[2] == "areas.txt") \
        or boundary_keys.boundary_file(target) is not None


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
    """The innermost area holding path, or None. A file among WORD_TABLES lies in the area its name
    begins with (`<area>.txt`, and `.<area>.txt.<pid>` while it is written), wherever the folder is
    and in whatever case it is spelled (`holds`), and `_none.txt` in none: the table of an area that is
    gone names no area a session may read."""
    if len(path.parts) == len(WORD_TABLES.parts) + 1 and holds(WORD_TABLES, path):
        if path.name == f"{words_file.NONE}.txt":
            return None
        return path.name.lstrip(".").partition(".txt")[0] or path.name
    for name, root in areas:
        if line_holds(name, root, path):
            return None if name == NO_AREA else name
    return None


def starts_new_area(path: Path, areas) -> bool:
    """Whether path is not there yet and lies in an area while the nearest folder above it that is there
    lies in another (or none): the first folder of an area whose line was just added, and what lies
    under it. Nothing of the area is written there yet, so naming it reads nothing inside the area.
    A new file in a folder the area already holds is not this, nor is a word table, nor a path the file
    system cannot tell about: those still count. Nor is a path under a folder of its area that is there,
    however the path spells it: a file system that tells case apart says another spelling is not there."""
    if path_checks.exists(path, untold=True) or holds(WORD_TABLES, path):
        return False
    here = area_of(path, areas)
    if not here or here == EXEMPT:
        return False
    if any(name == here and holds(folder, path) and path_checks.exists(folder, untold=True) for name, folder in areas):
        return False
    above = path.parent
    while above != above.parent and not path_checks.exists(above, untold=True):
        above = above.parent
    return area_of(above, areas) != here


def area_as_written(path: Path, areas) -> str | None:
    """area_of by the letters alone, for what lets a repository go unasked whether it publishes
    outside every area: a folder spelled in another case than the line is asked."""
    return area_of(path, [(name, root) for name, root in areas if holds_as_written(root, path)])


def inside(path: Path, name: str, areas) -> bool:
    """A root of name holds path, and no `_outside` folder inside that root holds it too."""
    held = [(n, r) for n, r in areas if line_holds(n, r, path)]
    cut = max((len(r.parts) for n, r in held if n == NO_AREA), default=0)
    return any(n == name and len(r.parts) > cut for n, r in held)


Answer = TypeVar("Answer")

#: While `main` judges a call: what was asked of git and of the scans about a place (asked_once), kept for the rest
#: of the call. Empty otherwise, and then each is asked every time, as the answer may change between two askings.
ANSWERS: list[dict[tuple[str, Path], object]] = []


def asked_once(about: str, place: Path, ask: Callable[[], Answer]) -> Answer:
    """What `ask` answers about `place`, asked once in the judging of a call for each `about`."""
    if not ANSWERS:
        return ask()
    if (about, place) not in ANSWERS[-1]:
        ANSWERS[-1][about, place] = ask()
    return ANSWERS[-1][about, place]


def repo_root(path: Path) -> Path | None:
    """The git repository `path` lies in, or None when it lies in none; path_checks.Unjudged when the
    file system cannot say, as no repository is the answer under which anything may be written."""
    d = path if path_checks.kind(path) == path_checks.FOLDER else path.parent
    while path_checks.kind(d) is None and d != d.parent:
        d = d.parent
    return asked_once("repository", d, lambda: _toplevel(d))


def _toplevel(folder: Path) -> Path | None:
    """The repository git says `folder` lies in, None for none."""
    r = judging_git.run(["rev-parse", "--show-toplevel"], folder=folder, capture_output=True, text=True)
    return real(r.stdout.strip()) if r.returncode == 0 else None


#: A variable set to a folder mktemp makes, or to a path under a variable that holds one:
#: `T="$(mktemp -d)"`, `export HOME="${T}/home"`, `HOME=$(mktemp -d)/home`.
FRESH_SETTING = later_pattern(r"""(?:^|(?<=[;&|\n]))\s*(?:export\s+|local\s+)?([A-Za-z_][A-Za-z0-9_]*)=(["']?)(?:\$\(\s*(mktemp\b[^()`$"';&|]*)\)|\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?)([^\s"';&|$`]*)\2(?=[\s;&|]|$)""")
#: The `$(mktemp ...)` a setting may hold: one word to the reader of statements, quoted or not.
MKTEMP_CALL = later_pattern(r"""\$\(\s*mktemp\b[^()`$"';&|]*\)""")
#: An `env` and the words handed to it, up to what ends the command.
ENV_CALL = later_pattern(r"(?<![\w.$-])env(?![\w.-])([^;&|\n()`]*)")
#: What may stand between where a command starts and its program: `builtin`, `command` and `time` with
#: their options, and `NAME=value` words, in any order.
BEFORE_PROGRAM = r"(?:(?:builtin|command|time)\s+(?:-\S*\s+)*|[A-Za-z_]\w*=\S*\s+)*"
#: A command that runs what it reads, or starts a program with a home of its own choosing: after one
#: of these anywhere in the command, HOME may be back on the real home without the word HOME written.
HOME_RESETS = later_pattern(
    r"(?:^|[;&|\n(){`!]|-c\s+[\"']|\b(?:then|do|else|elif|time|while|until|if)\b)\s*" + BEFORE_PROGRAM
    + r"(?:\.|source|eval|sudo|su|doas|runuser|login|exec\s+-[a-z]*c)(?=\s|$)", re.M)
#: A name built from a variable where a builtin sets one: `export "${a}${b}=…"`, `read "$v"`. The builtin
#: stands where a command starts (after `;`, `&`, `|`, a newline, a bracket, a keyword, or the quote of a
#: `bash -c` payload, and after `builtin`, `command` or `time` with their options, and `NAME=value` words), not in a sentence a quoted
#: word says (`"the session read is the cache read" ... "$v"`).
BUILT_NAME = later_pattern(
    r"(?:^|[;&|\n(){`!\"']|\b(?:then|do|else|elif|time|while|until|if)\b)\s*"
    + BEFORE_PROGRAM +
    r"(?:export|declare|typeset|readonly|local|read|printf\s+-v|mapfile|readarray|unset)\b[^;&|\n]*?\s[\"']?[$`]", re.M)


#: Blank lines after a line that does not go on with `\`: they end nothing the line break before them had not.
#: Gone once the bodies are out, a text whose comment lines were left empty and one whose were dropped are one
#: line to split, and are split once (line_tokens).
BLANK_LINES = re.compile(r"(?<!\\)\n(?:[ \t]*\n)+")


#: Words that open what the count of _standing_names cannot close (a coproc and its loop, zsh's
#: `repeat` and `foreach ... end`): nothing from there on is counted.
UNCOUNTED_OPENERS = frozenset({"coproc", "repeat", "foreach"})


@functools.lru_cache(maxsize=None)
def spell_home(command: str) -> str:
    """The command with ~/, $HOME and ${HOME} written out as the home folder. Where the command sets
    HOME to a folder `mktemp -d` makes (a test's throwaway home), `$HOME` after each such setting is
    spelled with that folder instead, but only where every setting of HOME reads so (_fresh_homes):
    otherwise the real home is read throughout. `~` is the real home wherever it stands: bash 5.3
    opens it at the home the shell started with, also after HOME is set anew. A `$HOME` that a shell the line
    starts is to read (`\\$HOME` in double quotes) is written out with its backslash still ahead of it, so the
    second judgement takes the backslash out first (escaped_dollars.as_split)."""
    command = escaped_dollars.as_split(command)
    home = str(Path.home())

    def spelled(text: str, folder: str) -> str:
        text = text.replace("${HOME}", folder).replace("$HOME", folder)
        return re.sub(r"(?<![\w/])~(?=/)", home, text)

    settings = [found for found in FRESH_SETTING.finditer(command) if found.group(1) == "HOME"] \
        if "HOME=" in command else []
    folders = _fresh_homes(command, settings)
    if folders is None:
        return spelled(command, home)
    ends = [found.end() for found in settings]
    return "".join(spelled(command[start:end], folder)
                   for start, end, folder in zip([0, *ends], [*ends, len(command)], [home, *folders]))


def _fresh_homes(command: str, settings: list[re.Match]) -> list[str] | None:
    """The folder each of `settings` gives HOME, or None where HOME may somewhere be another than these say.

    A setting counts where it gives a folder mktemp makes (_set_folder), through variables set the same
    way. Every place the whole command, its comments left out and its quotes and backslashes taken away
    (so `H\\OME` is HOME), writes the bare word HOME or such a variable's name is one of those settings
    and a statement the shell always reaches (_standing_names): so no `unset HOME`, `read HOME`,
    `env -u HOME` or `T+=...`, no setting in a condition, a loop, a pipeline or before a command, and
    none that is only text. No command runs what it reads or picks a home (`HOME_RESETS`), no builtin
    sets a name it builds from a variable, and no path after a folder has a `..`."""
    if not settings:
        return None
    code = _without_comments(command)
    plain = re.sub(r"[\\'\"]", "", code)
    if HOME_RESETS.search(code) or BUILT_NAME.search(code) or _env_may_reset_home(plain):
        return None
    names = ["HOME"]        # HOME and the variables its folders are read through
    folders = [_set_folder(command, setting, names) for setting in settings]
    if None in folders:
        return None
    expected = {name: 1 for name in names} | {"HOME": len(settings)}
    if any(len(re.findall(rf"(?<![$\w{{]){re.escape(name)}\b", plain)) != count for name, count in expected.items()):
        return None
    # the statements are those of the text as written: what in_run_order writes ahead and after is no statement
    # the shell runs, and one reading answers every text made from it
    while command in WRITTEN_FROM:
        command = WRITTEN_FROM[command]
    standing = _standing_names(_without_comments(command))
    if any(standing[name] != count for name, count in expected.items()):
        return None
    return folders


def _env_may_reset_home(plain: str) -> bool:
    """Whether an `env` of `plain` (quotes and backslashes taken away) may run its command with another
    HOME: it clears the environment (`-i`, `-`), splits a string into more options (`-S`), or takes away
    HOME or a name the line does not write out (`-u`, `-uNAME`, `--unset`)."""
    for found in ENV_CALL.finditer(plain):
        words = iter(found.group(1).split())
        for word in words:
            if word in ("-", "--ignore-environment") or word.startswith("--split-string"):
                return True
            if word.startswith("--unset"):
                name = word.partition("=")[2] or next(words, "")
            elif word.startswith("--"):
                if word == "--chdir":
                    next(words, "")
                continue
            elif word.startswith("-"):
                taking = next((at for at in range(1, len(word)) if word[at] in "uCP"), len(word))
                if "i" in word[1:taking] or "S" in word[1:taking]:
                    return True
                if taking == len(word):
                    continue
                name = word[taking + 1:] or next(words, "")
                if word[taking] != "u":
                    continue
            elif "=" in word:
                continue
            else:
                break
            if name == "HOME" or not (name.isascii() and name.isidentifier()):
                return True
    return False


def _set_folder(command: str, setting: re.Match, names: list[str]) -> str | None:
    """The folder a setting (FRESH_SETTING) gives: what its `$(mktemp ...)` makes, or the folder of the one
    earlier setting of the variable it reads (that variable's name goes into `names`), with the path
    written after it. None for any other, and for a path after it with a `..`."""
    made, through, rest = setting.group(3), setting.group(4), setting.group(5)
    if ".." in rest:
        return None
    if made is not None:
        folder = fresh_folder(f"$({made})")
    else:
        earlier = [found for found in FRESH_SETTING.finditer(command[:setting.start()]) if found.group(1) == through]
        names.append(through)
        folder = _set_folder(command, earlier[0], names) if len(earlier) == 1 else None
    return None if folder is None else folder + rest


@functools.lru_cache(maxsize=None)
def _standing_names(code: str) -> collections.Counter:
    """The names set by statements the shell always reaches and keeps: outside every compound command and
    subshell, after nothing or a statement that ended (`;`, a new line), made of assignments alone
    (`export` before them or not), and sent to no pipeline or job. `code` has its comments left out; the
    bodies of its heredocs are no statements of it. None counted where it cannot be split."""
    found: collections.Counter = collections.Counter()
    # each heredoc's body out, its closing line kept: without it what follows would read as more of the body
    statements, at = [], 0
    for _, line_end, body_end, *_ in heredoc_places(code):
        statements.append(code[at:line_end + 1])
        at = body_end
    try:
        line = MKTEMP_CALL.sub("made", "".join([*statements, code[at:]]))
        steps = list(stepped_commands(BLANK_LINES.sub("\n", line).strip("\n")))
    except ValueError:
        return found
    depth, before = 0, ""
    for words, redirects, _, ended_by in steps:
        if not UNCOUNTED_OPENERS.isdisjoint(words):
            break
        change = compound_nesting(words[2:] if words[:1] == ["function"] else words)
        if not (depth or change or redirects) and before in ("", ";") and ended_by in ("", ";", "&&", "||"):
            assigned = words[1:] if words[:1] == ["export"] else words
            if all("=" in word for word in assigned):
                found.update(word.partition("=")[0] for word in assigned)
        depth += change + (ended_by == "(") - (ended_by == ")")
        if depth < 0:       # something closes what was not counted as opened: no statement is told
            return collections.Counter()
        before = ended_by
    return found


#: A character that may escape, quote or begin a comment; _without_comments takes the rest in one piece.
MAY_QUOTE_OR_COMMENT = re.compile(r"""[\\'"#]""")


def _without_comments(text: str) -> str:
    """`text` with each shell comment (a `#` that starts a word outside quotes, to the end of its
    line) left out."""
    out, quote, i = [], None, 0
    while i < len(text):
        char = text[i]
        if char not in "\\'\"#":
            found = MAY_QUOTE_OR_COMMENT.search(text, i + 1)
            end = found.start() if found else len(text)
            out.append(text[i:end])
            i = end
            continue
        if char == "\\" and quote != "'":
            out.append(text[i:i + 2])
            i += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and begins_word(text, i):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        out.append(char)
        i += 1
    return "".join(out)


GLOB = re.compile(r"[*?\[]")
# A brace the shell expands (one with no brace inside it, so the innermost first), a range in one
# (`1..3`, `a..c`, with a step), and how many words a word may stand for before the rest is left.
BRACE = re.compile(r"\{([^{}]*)\}")
BRACE_RANGE = re.compile(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?|([A-Za-z])\.\.([A-Za-z])")
BRACE_LIMIT = 256


def brace_expanded(word: str) -> list[str]:
    """The words a word stands for once the shell expands its braces (`a/{b,c}.txt` is `a/b.txt` and
    `a/c.txt`, `{1..3}` is 1 2 3), or the word itself when it has none. Past BRACE_LIMIT words, the
    rest stay as they are spelled: a range longer than that gives its first BRACE_LIMIT words and the
    word as spelled, and is never counted through (`{1..1000000000}` costs what `{1..256}` does)."""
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
                counted = range(first, last + (1 if last >= first else -1), 1 if last >= first else -1)
                items = [chr(c) for c in counted[:BRACE_LIMIT]]
            else:
                first, last = int(span.group(1)), int(span.group(2))
                step = abs(int(span.group(3) or 1)) or 1
                counted = range(first, last + (1 if last >= first else -1), step if last >= first else -step)
                items = [str(n) for n in counted[:BRACE_LIMIT]]
            if len(counted) > BRACE_LIMIT:
                done.append(current)        # the rest of the range stays as it is spelled
        else:
            items = inside.split(",")
        waiting += [current[:found.start()] + item + current[found.end():] for item in items]
    return done + waiting


def with_braces(word: str) -> list[str]:
    """A word of a command line as written, and each word the shell makes of it when it expands its
    braces (brace_expanded, as for a write). A word longer than a name may be (NAME_LIMIT) is taken
    as written alone: it is data."""
    if len(word) > NAME_LIMIT:
        return [word]
    return list(dict.fromkeys([word, *brace_expanded(word)]))


# Where a path begins when a stretch of a command names it by itself: at the start of the stretch,
# or after what joins it to an option, a variable, a remote or an upload (`--file=/a`, `A=/a:/b`,
# `host:/a`, `-d @/a`), a short flag (`-C/a`), a file mode (`</a`) or `file://`. A variable whose value is
# not told, and `..` after it, go up to wherever the value lies: what follows is a path from the root
# for as many `..` as the folder is deep (`"$T/../../../../a/b"`), so it is named as one.
STANDS = re.compile(r"(?:^|[=:,@]|^-\w|^[<>|+]+|^file://|(?:^|[=:,@])\$\{?[A-Za-z_]\w*\}?(?:/\.\.)+)(?=/)")
# The scheme of a URL that names a host (`https://host`, `s3://bucket`, `git+https://host`): what follows
# its `:` is an address on the network, no path of this machine, though it opens with `//` (`https://**/*`
# is no glob from the root). `file:` names a path here, and so does a URL with no host
# (`sqlite:////a`, `unix:///a`): both are read as paths.
URL_WITH_HOST = later_pattern(r"(?<![A-Za-z0-9+.-])(?!file:)[A-Za-z][A-Za-z0-9+.-]*:(?=//[^/])", re.IGNORECASE)


def standing(stretch: str) -> list[str]:
    """The paths a stretch of a command names standing by themselves (STANDS), home already written
    out (spell_home). Each is given twice: as far as the stretch runs (a path may hold spaces) and as
    far as its first word, cut at a list separator. A path further inside -- after other words, in the
    middle of a sentence -- is text: nothing opens it, so it is not a name. Nor is the address of a
    URL (URL_WITH_HOST); what such a URL carries after a `=`, `:`, `,` or `@` further in is read."""
    stretch = stretch.strip()
    if "/" not in stretch:
        return []
    head = stretch.split(None, 1)[0]
    addresses = {m.end() for m in URL_WITH_HOST.finditer(head)}
    found = []
    for m in STANDS.finditer(head):
        if m.end() not in addresses:
            found += [stretch[m.end():], re.split(r"[:,]", head[m.end():], maxsplit=1)[0]]
    return found


def _quoted(plain: str, closing: str) -> str:
    """The body of a string literal as a regular expression: `plain` characters, and each run of backslashes
    with the character after it. A backslash takes the character after it, or stands alone and leaves it, so a
    run can be read two ways: the last backslash takes the next character, or the next character is left to the
    string. The two matches differ only where the next character is one `closing` ends the string at, or a line
    break, so only there are both offered. A run read a backslash at a time, each as a pair or alone, takes
    twice as long with every backslash when the string never closes."""
    return (rf"(?:{plain}"
            r"|(?:\\\\)+(?=[^\\]|\Z)"                       # an even run in pairs: the next character is left
            r"|(?:\\\\)*\\[^\\]"                            # an odd run: its last backslash takes the next one
            rf"|\\(?:\\\\)*\\(?={closing})[^\\]"             # an even run, one alone: the last takes the next one
            rf"|\\(?:\\\\)*(?={closing}|\Z))*")              # an odd run, one alone: the next one is left


# A string literal of inline code, whatever the language: one in triple quotes or backticks may run
# over lines, one in single or double quotes ends on its line (so an apostrophe in a comment does not
# pair with a quote lines below).
STRING = later_pattern(r"""(\"{3}|'{3})(""" + _quoted(r"(?!\1)[^\\]", r"\1") + r""")\1"""
                    r"""|(["'])(""" + _quoted(r"(?!\3)[^\n\\]", r"\n|\3") + r""")\3"""
                    r"""|`(""" + _quoted(r"[^`\\]", "`") + r""")`""", re.S)
CODE_BREAK = re.compile(r"[\s()\[\]{},;]+")


# A call that joins its arguments into one path, the opening parenthesis included.
PATH_JOINS = re.compile(r"(?:\bos\.path\.join|\bposixpath\.join|\bPure(?:Posix)?Path|\bPath|\.joinpath"
                        r"|\bpath\.(?:join|resolve)|\bFile\.join)\s*\(")
# What code says the home folder with, whatever the language: Python's `Path.home()`, `expanduser("~")`
# and `HOME` from the environment, Node's `os.homedir()` and `process.env.HOME`, Ruby's `Dir.home` and
# `ENV["HOME"]`, Perl's `$ENV{HOME}`. A path glued to it (`Path.home() / "a"`, `HOME + "/a"`,
# `os.path.join(Path.home(), "a")`) is a path under the home folder.
# A name imported out of its module (`from os import environ`, `const {homedir} = require("os")`) says
# it as well, so the module before it is optional, and a call wrapped in `str(...)` or `Path(...)` is the same folder.
# The first look, at the letters a spelling below can start with, changes no match: without it the engine tries
# the optional wrapping and every spelling at each character of the code.
HOME_SAID = later_pattern(r"""(?=[sSopPeghDE$])"""
                       r"""(?P<wrap>\b(?:str|String|os\.fspath|(?:pathlib\.)?(?:Pure|PurePosix|Posix)?Path)\(\s*)?"""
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
# A path's `.glob(` / `.rglob(`, past the parentheses that close the chain it is called on.
GLOBBED = re.compile(r"[\s)]*\.(?P<deep>r?)glob\s*\(")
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


def _joins(code: str, *, globs: bool = False) -> tuple[list[str], list[tuple[int, int]]]:
    """The calls of `code` that join their arguments into a path (PATH_JOINS), and the paths glued
    onto the home folder (HOME_SAID): (the paths that can be told, the stretches of code their
    pieces take). A call whose arguments are all strings, or the home folder and strings, names the
    path they join into; one with a variable among them names a path this line cannot know. A path
    glued onto the home folder is told as far as its pieces are strings: `Path.home() / "a" /
    f"{x}.json"` names the folder `~/a` the code works in. With `globs` (the readers of what a command
    reads: a pattern finds files, it names none the code writes), the pattern such a path is globbed
    with is told joined to it too (`(Path.home() / "a").rglob("*.md")` names `~/a/**/*.md`), unless
    the path starts at a name given a path under the home folder, which this does not spell out."""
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
    for pos, bare in _home_ends(code):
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
            elif globs and bare and (globbed := GLOBBED.match(code, pos)):
                end = _closing(code, globbed.end() - 1)
                if end >= 0 and (pattern := _string_pieces([code[globbed.end():end].split(",")[0].strip()])):
                    deeper = ["**"] if globbed["deep"] else []
                    told.append(os.path.join(home, *parts, *deeper, *pattern))
                    spans.append((globbed.end(), end))
                break
            else:
                break
            parts += [part.strip("/") for part in more]
        if parts:
            told.append(os.path.join(home, *parts))
    return told, spans


@functools.lru_cache(maxsize=None)
def _home_ends(code: str) -> tuple[tuple[int, bool], ...]:
    """Where each saying of the home folder in `code` ends: a spelling of HOME_SAID, or a name one of
    them was given (`h = Path.home()` and later `h / "a"`). Each comes with whether what ends there is
    the home folder itself: not so for a name given anything glued onto it (`d = Path.home() / "a"`)."""
    ends = [(m.end(), True) for m in HOME_SAID.finditer(code)]
    if not ends:
        return ()       # a name is given the home folder only by a spelling of it
    given: dict[str, bool] = {}
    for m in re.finditer(rf"\b([A-Za-z_]\w*)\s*=\s*(?:{HOME_SAID.pattern})", code):
        given[m.group(1)] = given.get(m.group(1), True) and not GLUE.match(code, m.end())
    if given:       # every name at once: the code is read once however many names it gives
        names = "|".join(map(re.escape, given))
        ends += [(m.end(), given[m.group(1) or m.group(2)]) for m in re.finditer(
            rf"(?<![\w.])(?:(?:pathlib\.)?Path\(\s*({names})\s*\)|({names})\b(?!\s*[(=]))", code)]
    return tuple(sorted(ends))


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
    # The letters just before the quote, those before a line end that stands there too. Walked back
    # from the quote: a search from the start of the code, once for each string, takes tens of seconds
    # on a file of a few thousand lines.
    end = m.start() - (code[m.start() - 1:m.start()] == "\n")
    start = end
    while start and code[start - 1] in string.ascii_letters:
        start -= 1
    prefix = code[start:end].lower()
    body = next(g for g in (m.group(2), m.group(4), m.group(5)) if g is not None)
    if "f" in prefix or TEMPLATE.search(body):
        return False
    # step over the blanks on both sides in place: cutting the code off at each string costs its whole length
    before, after = m.start() - len(prefix), m.end()
    while before and code[before - 1].isspace():
        before -= 1
    while after < len(code) and code[after].isspace():
        after += 1
    return not (code.endswith(("+", "/"), 0, before) or code.startswith(("+", "/", "%"), after))


@functools.lru_cache(maxsize=None)
@text_reads.kept("literals", variants=({}, {"globs": True}), encode=lambda found: [list(each) for each in found],
                 decode=lambda kept: tuple((text, whole) for text, whole in kept))
def literals(code: str, *, globs: bool = False) -> tuple[tuple[str, bool], ...]:
    """Inline code as the stretches that can name a file: (text, whether it is a whole string).
    A string literal on one line is one stretch, whole -- unless it is a piece of a path the code
    puts together (`H + 'todo.md'`, `os.path.join(H, 'todo.md')`, an f-string): then it is text,
    since the path it ends up in is not the string. A join of strings alone is given as the path it
    makes. One that runs over lines gives a stretch per line, and the code outside the strings gives
    its words. What is quoted inside a string -- a `name` in a sentence -- is part of that string,
    not a string of the code. `globs` is _joins'.

    The code, `globs` and the home folder alone decide it, so a call of the hook cuts each code up
    once however many readers ask."""
    return tuple(_cut_stretches(code, globs=globs))


def _cut_stretches(code: str, *, globs: bool) -> Iterator[tuple[str, bool]]:
    """The stretches of literals, in the order it gives them."""
    told, spans = _joins(code, globs=globs)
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

    @property
    def open(self) -> bool:
        """Whether a `case` is still open, or a label of one awaited."""
        return bool(self._depth) or self._expecting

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


def labels_from(steps: list) -> list[int]:
    """For each command of a line, as stepped_commands gives them, where in its words the labels of
    a `case` begin (the number of its words where it holds none): the patterns a word is held
    against, up to the `)` that stepping reads as the end of the command."""
    found: list[int] = []
    depth, expecting = 0, False
    for words, _, _, ended_by in steps:
        lead = list(itertools.dropwhile(lambda word: word in KEYWORDS, words))
        first = len(words)
        if lead[:1] == ["case"] and "in" in words:
            depth += 1
            first = words.index("in") + 1
            expecting = first == len(words) or ended_by == "|"
        elif lead[:1] == ["esac"]:
            depth, expecting = max(depth - 1, 0), False
        elif expecting and words:
            first, expecting = 0, ended_by == "|"
        if depth and ended_by in (";;", ";&", ";;&"):
            expecting = True
        found.append(first)
    return found


def distinct(found: list) -> tuple:
    """Each thing found once, in the order it was first found: a line written once more ahead of what
    holds it, or a script reached by several ways, names the same thing again."""
    return tuple({repr(item): item for item in found}.values())


#: A text in_run_order made longer, to the text it made it from.
WRITTEN_FROM: dict[str, str] = {}


@functools.lru_cache(maxsize=256)
def in_run_order(command: str) -> str:
    """The command with what runs inside its words written ahead of them (shell_commands), for the
    readers here, which take quoted text as one word: what it writes, sends and switches off. A new
    folder spelled with its links followed is read as the folder (plain_mktemp), a shell handed
    `<( ... )` as its script is followed by the pipe that runs the same code (calls.substituted_scripts),
    and a call of a function the judged command line defines, or a file it sources, is followed by its
    body with the call's words (calls.function_calls)."""
    judged = calls.line.current()
    names = None if judged is None else defined_names(judged.command)
    plain = plain_mktemp(command)
    sourced = () if judged is None else tuple(
        text for name in SOURCED_FILE.findall(plain) if (text := text_of(name, judged.here)) is not None)
    ordered = with_calls_filled(with_scripts_piped(with_inner_first(plain)), names, sourced)
    if len(ordered) > len(plain):
        WRITTEN_FROM[ordered] = plain
    return ordered


#: The types of the words that hold nothing beside their letters (a Word of shell_commands does).
PLAIN_TYPES = frozenset({str})


def program_words(words: list[str]) -> tuple[list[str], list[str], list[list[str]]]:
    """(the words of a command from its program on, the command lines its leading words hand on to
    run, the commands they hand on as words), as the shell reads them (shell_commands.program_of):
    past keywords, assignments and every program that runs the words after it (`sudo -u root`,
    `timeout 5`, `ionice -c3`, `xargs`, ...). `eval`, `trap`, `env -S` and `watch` hand on a command
    line, `find -exec` the words up to its `;`. The program's words are the ones of `words`, as the
    readers here hold them.

    Plain words are read once a call of the hook: many judgements ask of the same commands. A word of the reader of
    shell_commands says how the shell fills it in beside its letters, so such words are read each time."""
    read = _words_read if PLAIN_TYPES.issuperset(map(type, words)) else _words_read.__wrapped__
    rest, lines, nested = read(tuple(words))
    return list(rest), list(lines), [list(inner) for inner in nested]


@functools.lru_cache(maxsize=None)
def _words_read(words: tuple[str, ...]) -> tuple[tuple[str, ...], tuple[str, ...], tuple[tuple[str, ...], ...]]:
    """program_words, as values no reader can change."""
    program, lines, nested = program_of(list(words))
    at = next((i for i in range(len(words) + 1) if list(words[i:]) == list(program[:len(words) - i])), len(words))
    rest = words[at:]
    if rest and base_name(rest[0]) in MOVING and in_substitution_of(list(words[:at])):
        rest = ()
    return rest, (*lines, *fed_code.files_handed(rest, lines)), tuple(tuple(inner) for inner in nested)


#: The commands that move where a command line stands.
MOVING = frozenset({"cd", "popd", "pushd"})


# A word before `env` that names no file, the name of a program that runs the rest aside: an option of one letter, a
# number or a length of time (`nice -n 5`, `timeout 10s`).
NAMES_NO_FILE = re.compile(r"-[A-Za-z]|-?\d+(?:\.\d+)?[smhd]?")


def env_runs_elsewhere(words: list[str]) -> bool:
    """Whether `env`, standing in front of the call's program, is given one folder to run it in (`env -C DIR cmd`,
    `timeout 5 env --chdir=DIR cmd`): the program and the words handed to it then stand there and nowhere else. A
    second folder, an `env` that is a word of the program (`grep env -C 3`), or a word before `env` that may name a
    file (`xargs -a FILE env -C DIR cmd` reads it where the line stands) narrows nothing."""
    program, _, _ = program_words(words)
    leading = words[:len(words) - len(program)]
    envs = [at for at, word in enumerate(leading) if os.path.basename(word) == "env"]
    if not program or len(envs) != 1:
        return False
    if not all(word in KEYWORDS or ASSIGNMENT.fullmatch(word) or NAMES_NO_FILE.fullmatch(word)
               or os.path.basename(word) in registry.runners() for word in leading[:envs[0]]):
        return False
    return sum(word.partition("=")[0] in chdir_options_of("env") for word in leading[envs[0] + 1:]) == 1


def names_folder_left(line: str) -> bool:
    """Whether the line being read, or the command line judged, spells a folder it stands or stood in (`$PWD`,
    `$(pwd)`, `~+`, `cd -`): the shell fills `$PWD` before `env` moves. Quoted text and heredocs count too."""
    judged = calls.line.current()
    return any(written_words.TELLS_FOLDER.search(text) for text in (line, judged.command if judged else ""))


def in_substitution_of(leading: list[str]) -> bool:
    """Whether the words that stand before a program open a `<( ... )` the program is inside of, taken as an
    option's value (`xargs -a <(cd a && ...)`): a `cd` there is the substitution's own, and the line stays."""
    return "<(" in leading or ">(" in leading


#: A command of a line as stepped_commands gives it: (words, redirections, here-string, the operator
#: that ends it).
Step = tuple[list[str], list[tuple[str, str]], str | None, str]


@functools.lru_cache(maxsize=None)
def line_tokens(line: str) -> tuple[str, ...]:
    """The tokens of a command line, split once a call of the hook however many judgements read it.
    Raises ValueError on an unclosed quote."""
    judged = calls.line.current()
    read = with_substitutions_held(with_read_files_held(with_line_breaks(escaped_dollars.as_split(line)),
                                                        None if judged is None else judged.command))
    # with_line_breaks left the comments out: a `#` inside a word (`$#`) is no comment
    return tuple(shell_lines.split_punctuated(read))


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
    yield from steps_of(line_tokens(line))


def steps_of(tokens: Iterable[str], labels: CaseLabels | None = None) -> Iterator[Step]:
    """The tokens of a command line as the commands stepped_commands gives. `labels`, where given, is left holding
    the `case` statements still open at the end."""
    breaks = outgoing_module().SHELL_BREAK
    words: list[str] = []
    redirects: list[tuple[str, str]] = []
    here = operator = None
    labels = labels or CaseLabels()
    for token in tokens:
        if operator is not None:
            if operator == "<<<":
                here = token
            elif not operator.endswith("&"):
                redirects.append((operator, token))
            operator = None
        elif token in breaks or (token and not token.strip(";&|()")):
            for ended_by in glued(token):
                yield words, redirects, here, labels.step(words, ended_by)
                words, redirects, here = [], [], None
        elif token and not token.strip("<>&|") and ("<" in token or ">" in token):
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


def piped_code(steps: list[Step]) -> list[Step]:
    """The steps, where an interpreter takes its code from standard input and the line spells what reaches it
    there (HeldValues.input_of), with those lines as its here-string: they are its code."""
    taking = {at for at, (words, redirects, here, _) in enumerate(steps)
              if here is None and fed_code.takes_code_from_input(words, ("<", "<(") in redirects)}
    if not taking:
        return steps        # most lines feed no code: the values they hold are then not followed
    held = HeldValues(steps)
    for at, (words, redirects, here, ended_by) in enumerate(steps[:max(taking) + 1]):
        held.begin(at)
        if at in taking:
            if lines := held.input_of(at):
                steps[at] = (words, redirects, "\n".join(lines), ended_by)
            elif ("<", "<(") in redirects and not fed_code.parses_only(words):   # `bash < <(cat x.sh)` reads x.sh
                made = list(itertools.dropwhile(lambda word: word.startswith("-"), program_words(words)[0][1:]))
                if made and os.path.basename(made[0]) not in ECHOES:
                    given = [("<", word) for word in made[1:] if not word.startswith("-")]
                    steps[at] = (words[:len(words) - len(made)],
                                 [*(each for each in redirects if each != ("<", "<(")), *given], None, ended_by)
        held.read(at)
        held.end(at)
    return steps


def split_steps(line: str) -> list[Step]:
    """The commands of a line as stepped_commands gives them, a line shlex cannot split read by
    the reader of shell_commands (reread_tokens). A line with a `$'…'` string is read by that reader
    first, and by shlex where that reader cannot. Raises ValueError where neither reads it (a quote
    really left open)."""
    return [(list(words), list(redirects), here, ended_by)
            for words, redirects, here, ended_by in _split_steps(line)]


@functools.lru_cache(maxsize=None)
def _split_steps(line: str) -> tuple[Step, ...]:
    """split_steps, read once a call of the hook for each line: it reads nothing but the line. Each caller of
    split_steps gets lists of its own."""
    return tuple(_steps_as_split(line, piped_code))


def _steps_as_split(line: str, finish: Callable[[list[Step]], list[Step]] = lambda steps: steps,
                    as_the_shell: bool | None = None) -> list[Step]:
    """The commands of a line as one of the two readers splits them, `finish` then run over them. Raises ValueError
    where neither reads it. `as_the_shell`, which of the two reads first, is given where `line` is the end of a
    longer one, and the whole decides it."""
    # as the shell reads them first: a `$'…'` string, and a `"…"` that shlex cuts at the quotes of a `$( )` in it
    if as_the_shell is None:
        as_the_shell = ANSI_C_OPENING in line or cuts_a_string(line)
    readers = (reread_tokens, line_tokens) if as_the_shell else (line_tokens, reread_tokens)
    try:
        return finish(elements_emptied(list(steps_of(readers[0](line)))))
    except ValueError:
        return finish(elements_emptied(list(steps_of(readers[1](line)))))


def list_left_open(steps: list[Step]) -> bool:
    """Whether the list of an array is still open past `steps`, as elements_emptied follows it."""
    listing, depth = False, 0
    for words, _, _, ended_by in steps:
        if not listing:
            listing = ended_by == "(" and opens_array_list(words)
        elif ended_by == "(":
            depth += 1
        elif ended_by == ")":
            if depth:
                depth -= 1
            else:
                listing = False
    return listing


def elements_emptied(steps: list[Step]) -> list[Step]:
    """`steps` with the words of an array's list taken out (`F=(a.md b.md)`, one element a line
    too): shlex reads the list as commands of a subshell, and its elements run nothing. What runs
    inside the list (a substitution, which stands there in a group of its own) is kept."""
    out: list[Step] = []
    listing, depth = False, 0
    for words, redirects, here, ended_by in steps:
        if not listing:
            out.append((words, redirects, here, ended_by))
            listing = ended_by == "(" and opens_array_list(words)
            continue
        if depth:
            out.append((words, redirects, here, ended_by))
        else:
            out.append(([], redirects, here, ended_by))
        if ended_by == "(":
            depth += 1
        elif ended_by == ")":
            if depth:
                depth -= 1
            else:
                listing = False
    return out


def opens_array_list(words: list[str]) -> bool:
    """Whether the `(` after `words` opens the list an array is set to (`F=(`, `X=1 F=(`,
    `local -a F=(`): the words before the name are assignments, or a declaring command and its
    options. After any other word the `(` is code that runs (`function F= ( ... )` is a body)."""
    if not words or not ARRAY_SET.fullmatch(words[-1]):
        return False
    declared = words[0] in DECLARES and len(words) > 1
    before = words[1:-1] if declared else words[:-1]
    return all(ARRAY_SET.match(w) or (declared and w[:1] in ("-", "+")) for w in before)


class SubstitutionTails:
    """Follows the pieces of a line cut at its brackets, and says what the words after a `)` go on from: they are
    words of the command that holds the substitution, though the line as written is cut there."""

    def __init__(self, line: str) -> None:
        self._redefined = defined_names(line)
        self._aliased = False
        self._held: str | None = None   # the program whose `$( … )` the piece at hand goes on from
        # of each bracket still open: (the program it goes on for, whether a process substitution opened it), or None
        self._opened: list[tuple[str, bool] | None] = []

    def past(self, words: list[str], ended_by: str) -> str | None:
        """Take the next piece, its `words` and what ended it. The answer is about the piece after it: "", it goes on
        after a `<( … )` or a `>( … )`; a program, it holds that program's words; None, it is read as a command of
        its own.

        A program is answered after `$( … )` only for one that runs nothing it is handed (lone_line.RUNS_NOTHING):
        after any other, what stands there is also read as a command of its own, since what the substitution prints
        may be an option that leaves the next word the one to run (`sudo $(…) ./x`). Nor inside a substitution or a
        subshell, where what the holder prints may be the code that runs, nor for a name the line may have made
        another thing, by a function or an alias."""
        holder, self._held = self._held, None
        self._aliased = self._aliased or words[:1] == ["alias"]
        for word in words:
            if word.startswith(("<(", ">(")) and re.fullmatch(r"[<>]\(+", word):
                self._opened += [("", True), *[None] * (len(word) - 2)]
        if ended_by == "(":
            substituted = bool(words) and words[-1].endswith("$")
            self._opened.append((holder or words[0], False) if substituted else None)
        elif ended_by == ")" and self._opened and (closed := self._opened.pop()):
            program, by_process = closed
            if by_process:
                return ""
            self._held = program
            # `cd` takes the first of its words, not these
            if program in lone_line.RUNS_NOTHING - {"cd"} and program not in self._redefined \
                    and not self._aliased and not self._opened:
                return program
        return None


def as_their_holders_words(words: list[str], program: str | None) -> list[str]:
    """`words` with `program`, that of the command they go on from (SubstitutionTails.past), written ahead, so they
    are read as that program's; as they are where there is none, or where they begin with a redirection."""
    if program and words and not words[0].startswith(("<", ">")):
        return [program, *words]
    return words


def with_holders_words(steps: list[Step], line: str) -> list[Step]:
    """The `steps` of `line`, each that goes on past a `$( … )` read as its holder's words (SubstitutionTails)."""
    tails, program, read = SubstitutionTails(line), None, []
    for words, redirects, here, ended_by in steps:
        read.append((as_their_holders_words(words, program), redirects, here, ended_by))
        program = tails.past(words, ended_by)
    return read


def read_steps(line: str, *, written: str, rough_line: str | None = None) -> list[Step]:
    """split_steps, for a judgement that must not pass a line it cannot read. `line` was made from
    `written` (its heredoc bodies taken out, a shell's body written as its code). Where `line`
    cannot be split, `written` is: a `<<` inside quotes, taken for a heredoc, takes the closing
    quote out with its body. Where neither can (a quote really left open), `line` is read roughly
    (rough_commands; `rough_line` when given)."""
    return [(list(words), list(redirects), here, ended_by)
            for words, redirects, here, ended_by in _read_steps(line, written, rough_line)]


@functools.lru_cache(maxsize=None)
def _read_steps(line: str, written: str, rough_line: str | None) -> tuple:
    for candidate in (line, written):
        try:
            return tuple(with_holders_words(split_steps(candidate), candidate))
        except ValueError:
            pass
    return tuple(rough_commands(line if rough_line is None else rough_line))


def split_heredocs(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(the command line without the bodies of its heredocs, each body with the program it feeds; then, once more as
    `sh`, the code of each body the line runs: Heredoc.runs_as)."""
    line, fed, run, pos = [], [], [], 0
    for found in read_heredocs(text):
        line.append(text[pos:found.line_end + 1])
        fed.append((os.path.basename(found.program), for_shell(found.program, body_of(text, found))))
        if found.runs_as:
            run.append(("sh", run_code(text, found)))
        pos = found.body_end
    line.append(text[pos:])
    return "".join(line), fed + run


#: What bash runs in a heredoc body it expands (an unquoted delimiter): a command substitution.
SUBSTITUTION_OPENING = re.compile(r"\$\(|`")


def opens_outside_quotes(text: str, rest: str = "") -> bool:
    """Whether the end of `text` (shell code up to a `<<`) stands where bash reads code: not inside a
    quote (`'…'`, `"…"`, `$'…'`), a comment or arithmetic (`(( 1 << n ))`, whose end may stand in the
    `rest` of the line). A `$( … )` opens code again, inside double quotes too."""
    return open_context(text, rest) in ("", "(")


# The next character that opens, closes or escapes something, by what is open (open_context): the others are
# passed over at once.
NEXT_IN_CONTEXT = {"": re.compile(r"""[\\$'"(\[)#]"""), "(": re.compile(r"""[\\$'"(\[)#]"""),
                   "'": re.compile("'"), '"': re.compile(r"""[\\"$]"""), "$'": re.compile(r"""[\\']""")}


DOLLAR = re.compile(r"\$")


def open_context(text: str, rest: str = "", letters: list[int] | None = None) -> str:
    """What is open where `text` (shell code, which goes on in `rest`) ends: `'`, `"`, `$'`, `(` (a substitution),
    `#` (a comment), `((` (arithmetic), or "" for code. `letters` is given the place of each `$` the shell takes
    as a letter on the way: in `'…'` or `$'…'`, or after a backslash."""
    whole = text + rest
    stack: list[str] = []       # the open contexts: `'`, `"`, `$'`, `(` (a substitution); empty = code
    i = 0
    while i < len(text):
        top = stack[-1] if stack else ""
        found = NEXT_IN_CONTEXT[top].search(text, i)
        if letters is not None and top in ("'", "$'"):      # the ones stepped over: letters, all of them
            letters += [each.start() for each in DOLLAR.finditer(text, i, found.start() if found else len(text))]
        if found is None:
            break
        i = found.start()
        c = text[i]
        if letters is not None and top != "'" and c == "\\" and text.startswith("$", i + 1):
            letters.append(i + 1)
        if top == "'":
            if c == "'":
                stack.pop()
        elif top in ('"', "$'"):
            if c == "\\":
                i += 1
            elif c == top[-1]:
                stack.pop()
            elif top == '"' and c == "$" and (end := shell_lines.arithmetic_at(whole, i)):
                if end > len(text):
                    return "(("
                i = end - 1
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
            elif c in "($[" and (end := shell_lines.arithmetic_at(whole, i)):
                if end > len(text):
                    return "(("
                i = end - 1
            elif text.startswith("$(", i):
                stack.append("(")
                i += 1
            elif c == ")" and top == "(":
                stack.pop()
            elif c == "#" and begins_word(text, i):
                line_end = text.find("\n", i)
                if line_end < 0:
                    return "#"
                i = line_end
        i += 1
    return stack[-1] if stack else ""


#: The opening line of a `cat` that writes what its heredoc feeds it into one file and does nothing else with it:
#: `cat > body.md <<E`, `cat <<E >> body.md`, at the start of the line or after `;` or `&`.
CAT_INTO_FILE = later_pattern(r"""(?:^|[;&])[ \t]*cat[ \t]*(?:>>?[ \t]*(?P<before>[^\s;&|<>()]+))?[ \t]*"""
                           r"""<<-?[ \t]*[\w.-]+[ \t]*(?:>>?[ \t]*(?P<after>[^\s;&|<>()]+))?[ \t]*(?=$|;|&&|\|\|)""")
#: A word of a command line that may run a file or its input as shell, or make a file one that runs.
MAY_RUN_TEXT = re.compile(r"(?<![\w.-])(?:bash|sh|zsh|dash|ksh|source|eval|xargs|parallel|chmod)(?![\w.-])"
                          r"|(?:^|[;&|({\n])[ \t]*\.[ \t]")


def writes_a_document(command: str, heredoc: Heredoc) -> bool:
    """Whether a heredoc's body only ends up in a document (DOCUMENT_SUFFIXES): a `cat` writes it there and
    nothing on the line may run it."""
    line_start = command.rfind("\n", 0, heredoc.opening_start) + 1
    found = CAT_INTO_FILE.search(command[line_start:heredoc.line_end])
    targets = [target.strip("\"'") for target in found.groups() if target] if found else []
    return len(targets) == 1 and Path(targets[0]).suffix.casefold() in DOCUMENT_SUFFIXES \
        and not MAY_RUN_TEXT.search(split_heredocs(command)[0])


def heredoc_bodies_as_words(command: str) -> str:
    """The command with the body of each heredoc moved onto its opening line as one quoted word: the
    body is read as words handed to the program it feeds (`ssh host <<EOF` hands its lines on), and a
    `)`, `;` or `|` inside it does not end a command of the line. The terminator line stays.

    Where a heredoc's delimiter is unquoted and its body holds a command substitution, bash runs what the
    substitution says. A body that only ends up in a document (writes_a_document) is text but for that: the
    command line of each substitution stands ahead of the command, on lines of their own. Any other such
    command is returned as it stands, body and all read as lines of code; so is one where the end of a
    substitution cannot be found. A `<<` in a quote or a comment is no heredoc (read_heredocs)."""
    out, ran, pos = [], [], 0
    for heredoc in read_heredocs(command):
        opening = HEREDOC.match(command, heredoc.opening_start)
        body = command[heredoc.line_end + 1:heredoc.body_end]
        if opening and not opening.group(2) and SUBSTITUTION_OPENING.search(body):
            if not writes_a_document(command, heredoc):
                return command
            try:
                ran += substituted_commands(body)
            except ValueError:
                return command
        out.append(command[pos:heredoc.line_end] + " " + shlex.quote(body) + "\n")
        pos = heredoc.body_end
    out.append(command[pos:])
    return "".join([*(line + "\n" for line in ran), *out])


def shell_heredocs_as_code(command: str) -> str:
    """The command with each heredoc that feeds a shell written as that shell's `-c` string
    (`bash <<'SH' ... SH` is `bash -c '...'`), so what it runs is read where the command stands
    when it reaches it, as a `-c` string is. A body another runs as shell (read_heredocs) is
    written as an `sh -c` of its own: after the command fed (`at now ; sh -c '...'`), or ahead of
    the word that runs a substituted `cat`, outside the quotes around it (`sh -c '...'; eval
    "$(cat ...)"`). The terminator line stays and reads as a word.

    A body the line runs besides feeding it (Heredoc.runs_as) is written once more, as an `sh -c` after the whole
    command, which stays as it is."""
    out, run, kept_to = [], [], 0
    for found in read_heredocs(command):
        if found.runs_as:
            if found.body_end == len(command):     # no line closes it: close it, or what follows is read as its body
                run.insert(0, "\n" + HEREDOC.match(command, found.opening_start).group(3))
            run.append("\nsh -c " + shlex.quote(run_code(command, found)))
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
    return "".join(out + run)


# A command substitution written inside a word: `$( ... )` (one level of parentheses inside) or
# backticks. What is inside is a command line of its own.
SUBSTITUTION = re.compile(r"\$\(((?:[^()]|\([^()]*\))*)\)|`([^`]*)`")
NESTED = 4      # how deep a command line inside a command line is followed
#: What a command has on its standard input, where the line tells: (the texts, the files).
Input = tuple[tuple[str, ...], tuple[str, ...]]


def substitutions(word: str) -> list[str]:
    """The command lines the substitutions of a word run: what SUBSTITUTION cuts, which follows one bracket inside,
    and what each closing bracket cuts however deep they stand; where the end of one cannot be told (the `)` of a
    `case` pattern), all that follows the first opening."""
    found = [m.group(1) or m.group(2) or "" for m in SUBSTITUTION.finditer(word)]
    try:
        found += substituted_commands(word)
    except ValueError:
        found.append(word.partition("$(")[2])
    return [line for line in dict.fromkeys(found) if line]


#: How a stretch of a command may name a file by a relative name (relative_standing): a word of the
#: command line, a whole string of code written into it, a line of text a program is fed.
WORD, STRING_OF_CODE, FED_LINE = "word", "string", "line"
#: Options whose value is held against the names a walk meets (`--exclude-dir=x`, `--include x`), and
#: those of `find` (`-name x`, `-path x`): nothing is read by such a value as a name.
MATCHED_AGAINST = frozenset({"--exclude", "--exclude-dir", "--include"})


class Said(NamedTuple):
    """A stretch of a command that can name a file (said)."""

    text: str
    here: str                   # the folder the command stands in when it reaches the stretch
    kind: str | None = None     # how it may name a file by a relative name; None: it names none that way


@functools.cache
def chdir_options_of(program: str) -> frozenset[str]:
    """registry.chdir_options of a word of a call, asked once however many calls and readers of the line meet it."""
    return registry.chdir_options(os.path.basename(program))


def moved_by_options(words: list[str], here: str, line: str) -> list[str]:
    """The folders the options of a call run it in (`git -C DIR`, `make -C DIR`, `env -C DIR`; registry.chdir_options),
    each from the one before it, the folder `here` the command stands in left out. The option may stand anywhere
    among the call's words (`make -f x -C DIR`), so the whole call is read from each of them as well as from
    `here`. A folder spelled from a variable that `line` does not settle is none. Each reader of a line asks
    for each of its calls, so one call is answered once (moved_by_words)."""
    return list(moved_by_words(tuple(words), here, line))


@functools.lru_cache(maxsize=None)
def moved_by_words(words: tuple[str, ...], here: str, line: str) -> tuple[str, ...]:
    """moved_by_options of one call, as the words of the call it is asked of."""
    folders: list[str] = []
    for at, program in enumerate(words):
        options = chdir_options_of(program)
        if not options:
            continue                # no option of this word moves a call: its words after it are not read
        folder = here
        words_after = words[at + 1:]
        for place, word in enumerate(words_after):
            flag, eq, value = word.partition("=")
            if flag in options:
                value = value if eq else (words_after[place + 1] if place + 1 < len(words_after) else "")
            elif re.fullmatch(r"-[A-Za-z].+", word) and word[:2] in options:
                value = word[2:]
            else:
                continue
            if UNKNOWN.search(value):
                value = with_values_held(value, line)
            if value and not UNKNOWN.search(value):
                folder = str(real(value, folder))
                folders.append(folder)
    return tuple(folder for folder in dict.fromkeys(folders) if folder != here)


def said(command: str, cwd: str, depth: int = 0) -> Iterator[Said]:
    """Each stretch of a Bash command that can name a file by itself, home written out, with the
    folder the command stands in when it reaches it (Standing):

    - a word of the command line, a redirection's file, and the same inside a command substitution,
      a shell's `-c` string, `eval`, or a heredoc or here-string fed to a shell; with it each word
      its braces make (with_braces). A file an archive program packs stands in the folder `-C` has
      moved it to by then (packed_from);
    - a string of code written into the command for an interpreter (`python3 -c`, `node -e`, a
      heredoc or a here-string fed to one), a line of a string that runs over lines, and a word of the
      code outside its strings (literals);
    - a line of a heredoc or here-string fed to anything else: text the program reads, which may
      list files (`xargs cat`, `while read f`).

    A sentence that mentions a path -- a message, a line of a note being written, a replacement
    string -- is one stretch that does not begin with the path, so the path in it names nothing
    (standing). A command line written as one string inside other code (`os.system("cat <path>")`)
    is such a sentence too, and is not read.

    Code handed to a shell or an interpreter is read once more with the values the line holds written
    out, and Python code also for the paths it composes from a value of the environment the line holds
    (environment_paths)."""
    line, fed = split_heredocs(spell_home(command))
    standing = Standing(cwd, line=line)

    def handed(tool: str, text: str, here: str) -> Iterator[Said]:
        """What a program is handed to run, or to read."""
        if SHELL_CODE.fullmatch(tool) or tool in registry.names_with_any(("code", "code_file"), in_this_shell=True):
            if depth < NESTED:
                yield from said(text, here, depth + 1)
        elif code_options.hands_code(tool):
            yield from (Said(stretch, here, STRING_OF_CODE if whole else None)
                        for stretch, whole in literals(text, globs=True))
            if tool in registry.names_with("code", reads_shell_calls=True) and depth < NESTED:
                for command_line in code_command_lines(tool, text):
                    yield from said(command_line, here, depth + 1)
        else:
            yield from (Said(each, here, FED_LINE) for each in text.splitlines())

    def given(tool: str, text: str, here: str, environment: dict[str, list[str]]) -> Iterator[Said]:
        """`handed`, and what the program makes of `text` with the values the line holds."""
        yield from handed(tool, text, here)
        if SHELL_CODE.fullmatch(tool) or code_options.hands_code(tool) \
                or tool in registry.names_with_any(("code", "code_file"), in_this_shell=True):
            for filled in with_held_written(text, environment):
                yield from handed(tool, filled, here)
            if tool.startswith("python"):
                yield from (Said(path, here, WORD) for path in environment_paths.composed(text, environment))

    try:
        commands = list(stepped_commands(line))
    except ValueError:
        # An unclosed quote: the words cannot be told from the sentences, so every run of the line
        # between spaces and quotes is taken as a word.
        yield from (Said(each, standing.here, WORD) for word in re.split(r"""[\s'"`]+""", line)
                    for each in with_braces(word))
        commands = []
    # what an `echo` or a `printf` pipes into an interpreter that has no code of its own is its here-string
    commands = [(words, redirects, piped[2], ended_by)
                for (words, redirects, _, ended_by), piped in zip(commands, piped_code(list(commands)))]
    waiting = list(fed)         # a heredoc's body is read where the command it feeds stands
    held = HeldValues(commands, command, fed)
    for index, ((words, redirects, here_string, ended_by), labels) in enumerate(zip(commands, labels_from(commands))):
        held.begin(index)
        here = standing.here
        yield from (Said(each, here, WORD) for _, target in redirects for each in with_braces(target))
        yield from (Said(each, here, WORD) for _, target in redirects for shown in held.variants([target])
                    for filled in shown if filled != target for each in with_braces(filled))
        rest, lines, nested = program_words(words)
        tool = os.path.basename(rest[0]) if rest else ""
        first = len(words) - len(rest) + 1      # where the tool's own arguments begin
        handed_at = {first + each.at: each for each in code_options.code_words(tool, rest[1:])}
        # A command that begins with a dash is what a `\\(` of a find's expression cut off.
        find = tool in FIND_NAMES or tool.startswith("-")
        matched = MATCHED_AGAINST | (registry.value_arguments("find") if find else frozenset())
        # `tabs open projects/<tier>` reads nothing: from the agent's root a tier's name is spelled as the
        # relative path of its folder.
        tiers = len(rest) > 1 and any(entry.get("subcommand") == rest[1] and entry.get("operands_are_values")
                                      for entry in registry.entries(tool, "reads"))
        moved = {first + place: folder for place, folder in packed_from(tool, rest[1:], here, line)}
        stands = standing.of_call(words)
        environment = held_for(held, words[:first - 1])
        # the words that use a value the line holds, and those `xargs` reads, once more as what they stand for
        for shown in [*held.variants(words, keep=list(handed_at)),
                      *held.xargs_calls(index, words[:len(words) - len(rest)], rest)]:
            yield from (Said(each, stood, WORD) for word in shown if word not in words
                        for stood in stands for each in with_braces(word))
        for at, word in enumerate(words):
            if at in handed_at and not handed_at[at].attached:      # the code after `-c` / `-e`: read as what it is
                for stood in stands:
                    yield from given(tool, word, stood, environment)
            else:
                pattern = word.split("=", 1)[0] in matched or (at > 0 and words[at - 1] in matched)
                kind = None if pattern or at >= labels or (tiers and at >= first) else WORD
                for stood in [moved[at]] if at in moved else stands:
                    yield from (Said(each, stood, kind) for each in with_braces(word))
                for inner in substitutions(word) if depth < NESTED else []:
                    yield from said(inner, here, depth + 1)
                if at in handed_at:             # code joined to its option (`-c'print(1)'`) is read as the word too
                    for stood in stands:
                        yield from given(tool, handed_at[at].text, stood, environment)
        for code in [*lines, *map(shlex.join, nested)] if depth < NESTED else []:
            for each in [code, *with_held_written(code, environment)]:
                yield from said(each, here, depth + 1)
        # `eval` runs its words, joined, in this shell, which holds every value
        for each in with_held_written(" ".join(rest[1:]), environment) if tool == "eval" and depth < NESTED else []:
            yield from said(each, here, depth + 1)
        if here_string is not None:
            for stood in stands:
                yield from given(tool, here_string, stood, environment)
        for operator, _ in redirects:
            if operator in ("<<", "<<-") and waiting:
                body = waiting.pop(0)
                for stood in stands:
                    yield from given(*body, stood, environment)
        if rest:
            standing.move(tool, rest[1:])
        held.read(index)
        unspell_sourced(held, rest, standing.here)
        if rest:
            held.called(index, rest[0])
        held.end(index)
        if ended_by == "(":
            standing.open(held.snapshot())
        elif ended_by == ")":
            carried = standing.close()
            if carried is not None:
                held.restore(carried)
    for program, body in waiting:
        yield from handed(program, body, str(real(cwd)))


# How many of the files a glob matches are looked at: a few stars from the root match a whole disk.
# No such pattern is spelled out in the guard's code: the comments of a file a command runs are read
# too, so running the guard would then read everything under the root.
GLOB_MATCHES = 64


def mentioned_paths(command: str, areas, cwd: str) -> list[Path]:
    """Area paths a Bash command names (named_paths): spelled with ~, $HOME or absolute, or by a
    relative name from the folder the command stands in, through a shortcut symlink whose target is
    inside an area, or by a glob that matches one (`ls ~/or*` names ~/org)."""
    return [path for path in named_paths(command, cwd) if area_of(path, areas)]


def held_for(held: HeldValues, ahead: list[str]) -> dict[str, list[str]]:
    """What each name may hold for the program a command starts: what the line held before the command, and what
    stands ahead of the program (`D=/a python3 x.py`)."""
    environment = {name: [value, *held.also.get(name, ())] for name, value in held.values.items()}
    for word in ahead:
        name, equals, value = word.partition("=")
        if equals and ASSIGNMENT.fullmatch(word) and (values := held.written_out(value)):
            environment[name] = values
    return environment


def with_held_written(code: str, environment: dict[str, list[str]]) -> list[str]:
    """`code`, handed to a program that runs it, once for each choice of what `environment` holds, with the
    names it uses as `$NAME` written out; none where it uses none of them."""
    uses = [found for found in HELD_USE.finditer(code) if (found[1] or found[3]) in environment and not found[2]]
    if not uses:
        return []
    names = {found[1] or found[3] for found in uses}
    choices = max(len(environment[name]) for name in names)
    return [HELD_USE.sub(lambda found: found[0] if found[2] or (found[1] or found[3]) not in names else
                         environment[found[1] or found[3]][min(at, len(environment[found[1] or found[3]]) - 1)], code)
            for at in range(choices)]


#: A substitution that only prints the words it spells (`$(echo /a/b)`, a `printf` in backticks).
PRINTING = r"""((?:echo|printf) [^$`'"\\;&|<>()*?#]*)"""
PRINTED = re.compile(rf"\$\({PRINTING}\)|`{PRINTING}`")


def as_printed(word: str) -> str:
    """`word` with each substitution that prints one word written as that word."""
    def one(found: re.Match) -> str:
        lines = printed_lines((found[1] or found[2]).split())
        return lines[0] if len(lines) == 1 and len(lines[0].split()) == 1 else found[0]
    return PRINTED.sub(one, word)


@functools.lru_cache(maxsize=None)
def named_stretches(command: str, cwd: str, depth: int = 0, relative: bool = True) -> tuple[Said, ...]:
    """Each stretch that can name a file, of a Bash command (said) and of the code of a file it runs
    (ran_scripts): a shell script's as a command's, other code's as code written into the command,
    but for its relative strings, which name a file only where its calls reach (walked_reads); a script
    the command writes and runs is code written into the command, and its strings are as a `-c` string's.
    Without `relative`, nothing the command itself writes names a file by a relative name: the code
    of a script of an agent's tools as that agent committed it (agent_tooling), which looks over
    where it is run. A file such a script runs is held to its own. A call of the hook reads each
    command line from each folder once, and gives each stretch once."""
    stretches = [each if relative else each._replace(kind=None) for each in said(command, cwd)]
    for source, here in ran_scripts_with_arguments(command, cwd) if depth < NESTED else []:
        if SHELL_CODE.fullmatch(source.program):
            committed = source.file is not None \
                and agent_tooling.is_committed_script(source.file, source.text, guard_places.agents_folder())
            stretches += named_stretches(source.text, here, depth + 1, not committed)
        else:
            stretches += [Said(stretch, here, STRING_OF_CODE if whole and source.written_by_command else None)
                          for stretch, whole in literals(source.text, globs=True)]
    if not depth:       # composed_paths goes down the command's shell lines and code itself
        # A file as it stood before the call names none by a relative name, as for its strings.
        stretches += [Said(path, here, None if on_disk else STRING_OF_CODE)
                      for path, here, on_disk, _ in composed_paths(command, cwd, writes=False)]
    return tuple(dict.fromkeys(stretches))


def composed_paths(command: str, cwd: str, *, writes: bool, launched: bool = False, handed: bool = False,
                   depth: int = 0) -> Iterator[tuple[str, str, bool, bool]]:
    """(path, folder the code runs in, whether the code is a file as it stood before the call, whether the path is the
    one value of its expression) for what the Python a command runs writes (`writes`) or reads, opened as the code
    composes it (code_git.python_paths); with `launched`, of the files that Python starts with a Python too; with
    `handed`, with `sys.argv[n]` written out as the word the call hands the code."""
    written = {source.text for source, _ in ran_scripts_with_arguments(command, cwd) if source.written_by_command}
    for code, words, here, read_from in python_runs(command, cwd):
        import code_git   # only a call that runs Python
        own_file = read_from is not None and read_from[1] == code
        file = str(read_from[0]) if own_file else None
        opened, untold = with_handed_words(code, words, command) if handed and words else (code, ())
        for path, sole in opened_paths(composed_of(opened, file=file, writes=writes)):
            if not any(word in path for word in untold):
                yield path, here, own_file and code not in written, sole
        if launched and depth < NESTED:
            with code_git.starts_read(code, file, here) as starts:
                for line, folder in starts:
                    yield from composed_paths(line, folder, writes=writes, launched=True, handed=handed, depth=depth + 1)


def with_handed_words(code: str, words: list[str], command: str, *,
                      ungiven: str = "") -> tuple[str, tuple[str, ...]]:
    """`code` with `sys.argv[n]` written out as the word the line hands it, each with what the line settles or
    spells for it, and the words it does not tell, of which no path is made. For where to look after the call, so a
    value that may not hold there is written out too, and a module the code registers changes no word. `ungiven`
    is written for a word the line does not hand."""
    # `python3 -I - a b`: the code's words start at `a`
    if "-" in words and all(word.startswith("-") for word in words[:words.index("-")]):
        words = words[words.index("-") + 1:]
    written = spell_home(in_run_order(command))
    steps = read_steps(split_heredocs(written)[0], written=written)
    held = HeldValues(steps, written)
    for at in range(len(steps)):
        held.begin(at)
        held.read(at)
        held.end(at)
    words = [destination_words.with_here(word, command) for word in words]
    words = [next(iter(held.written_out(word)), word) if "$" in word else word for word in words]
    opened = code_writes.python.with_arguments(code, words, looking=True, ungiven=ungiven)
    return opened, tuple(word for word in words if "$" in word or "`" in word)


def composed_text(code: str, file: str | None) -> str:
    """The paths `code` composes for what a call known to write writes, those that are the one value of their
    expression, as strings on lines of their own, to be read with the paths it spells (code_paths)."""
    composed = composed_of(code, file=file, writes=True)
    return "".join(f"\n{path!r}" for path, sole in opened_paths(composed) if sole)


@text_reads.kept("composed_paths", variants=(), late=True, unless=code_writes.python.holds_for_this_call,
                 encode=lambda found: [list(each) for each in found],
                 decode=lambda kept: [(path, sole) for path, sole in kept])
def composed_of(code: str, *, file: str | None, writes: bool) -> list[tuple[str, bool]]:
    """code_git.python_paths of what `code`, the text of `file`, writes (`writes`) or reads: the text and the file's
    name alone tell them, so they are kept with a file a call imports."""
    import code_git   # only a call that runs Python
    picks = code_writes.python.written_nodes if writes else code_writes.python.read_nodes
    return code_git.python_paths(code, file, picks(code))


def opened_paths(composed: list[tuple[str, bool]]) -> Iterator[tuple[str, bool]]:
    """The paths of composed_of as the guard judges them: of a `file:` URI the path it holds, and no folder that holds
    the home folder, which is no file the code means. Asked of the disk at each call."""
    for path, sole in composed:
        if found := FILE_URI.fullmatch(path):
            path = found[1]
        if not (os.path.isabs(path) and holds(real(path), Path.home())):
            yield path, sole


def from_folder(name: str, stood: str) -> str:
    """A name as written from the folder a command stands in: `~` written out, a relative one joined to it."""
    name = os.path.expanduser(name)
    return name if os.path.isabs(name) else os.path.join(stood, name)


# The path a `file:` URI holds: what stands between its head and its `?` or `#`.
FILE_URI = re.compile(r"file:(?://)?([^?#]+)(?:[?#].*)?")
# Where a relative path begins inside a word: where STANDS lets an absolute one begin.
JOINED = re.compile(r"[=:,@]|^-\w|^[<>|+]+|^file://")
#: The most of those places a word is followed from (a word of data with no blank in it holds hundreds),
#: and the longest a name is taken to be (a path of macOS and Linux is shorter).
JOINS_FOLLOWED = 16
NAME_LIMIT = 4096


def relative_standing(stretch: Said) -> list[str]:
    """The files a stretch names by a relative name, spelled from the folder the command stood in:
    the whole stretch and, for a word with no blank in it, what follows what joins it to an option,
    a variable or an upload (JOINED). A word's globs are expanded, as for a write (named_with_folders;
    its braces already are, see said). Only what is there now counts: a word that is no path names
    nothing."""
    text = stretch.text.strip()
    if stretch.kind is None or not text:
        return []
    word = stretch.kind == WORD
    parts = [text]
    if word and len(text.split()) == 1:
        for m in itertools.islice(JOINED.finditer(text), JOINS_FOLLOWED):
            rest = text[m.end():]
            parts += [rest, re.split(r"[:,]", rest, maxsplit=1)[0]]
    # A `file:` URI (sqlite3, `sqlite3.connect(..., uri=True)`) names the path between its head and its `?`.
    parts += [m.group(1) for part in parts if (m := FILE_URI.fullmatch(part.strip()))]
    found = []
    for part in dict.fromkeys(parts):
        if not part or part.startswith("/") or len(part) > NAME_LIMIT:      # an absolute path is standing's
            continue
        if os.path.lexists(spelled := from_folder(part, stretch.here)):
            found.append(spelled)
        elif word and GLOB.search(part) \
                and first_matches(pattern := from_folder(part, glob.escape(stretch.here)), 1):
            found.append(pattern)
    return found


@functools.lru_cache(maxsize=None)
def names_of(command: str, cwd: str) -> tuple[str, ...]:
    """Every file or glob a Bash command and the code it runs name (named_stretches), as an absolute
    path: standing by itself (standing), or by a relative name (relative_standing)."""
    return tuple(dict.fromkeys(name for stretch in named_stretches(command, cwd)
                               for name in [*standing(stretch.text), *relative_standing(stretch)]))


@functools.lru_cache(maxsize=None)
def named_paths(command: str, cwd: str) -> tuple[Path, ...]:
    """Every path a Bash command and the code it runs name (names_of), globs matched
    (mentioned_paths). A call of the hook names each path once."""
    return tuple(dict.fromkeys(path for name in names_of(command, cwd) for path in glob_paths(name)))


def first_matches(pattern: str, count: int) -> list[str]:
    """The first `count` files a glob matches; none for what is no glob or cannot be matched."""
    try:
        return list(itertools.islice(glob.iglob(pattern), count)) if GLOB.search(pattern) else []
    except (OSError, ValueError, re.error):
        return []


def matches_in_the_line(pattern: str) -> list[str]:
    """The first opened_loops.MOST_WORDS files a glob matches, looked for once while a command line is judged."""
    return calls.once_for_the_line(("matches", pattern), lambda: first_matches(pattern, opened_loops.MOST_WORDS))


def glob_paths(name: str) -> list[Path]:
    """The path a name spells and, for a glob, the first GLOB_MATCHES it matches."""
    try:
        return [real(match) for match in [name, *first_matches(name, GLOB_MATCHES)]]
    except (OSError, ValueError):
        return []


def overflows(pattern: str) -> bool:
    """Whether a glob matches more files than are looked at (GLOB_MATCHES)."""
    return len(first_matches(pattern, GLOB_MATCHES + 1)) > GLOB_MATCHES


def globs_past_looking(command: str, cwd: str) -> list[tuple[str, Path]]:
    """Each glob that matches more files than are looked at (GLOB_MATCHES), of those a command
    names and those its Python code globs by (walked_reads), once with each folder it reads under
    (read_under)."""
    named = [(name, start) for name in names_of(command, cwd) if overflows(name)
             for start in read_under(name, real(code_walks.fixed_front(name)))]
    return [*named, *walked_reads(command, cwd).overflowing]


def read_under(pattern: str, front: Path) -> list[Path]:
    """What an absolute glob that matches more files than are looked at reads under: the folders its names
    match and what the links among them lead to (glob_starts), or `front`, the folder it starts in, where
    they cannot be told."""
    found = glob_starts.starts(pattern)
    return [front] if found is None else [resolved(Path(path)) for path in found]


def overflowing_globs(command: str, cwd: str) -> list[tuple[Path, list[str]]]:
    """The folders those globs read under, shaped as recursive_reads gives folders: what lies
    past the files looked at is read too, so for the areas and the conversation records everything
    under them counts. The files closed to every session are compared with the glob itself
    (command_reaches_closed)."""
    return [(front, []) for front in dict.fromkeys(front for _, front in globs_past_looking(command, cwd))]


def record_areas(tool: str, args: dict, cwd: str) -> set[str]:
    """The areas the sessions read inside whose conversation records this call reads (records):
    a record named, or matched by a glob of the code (walked_reads), or every record under a folder
    read recursively (recursive_reads, walked_reads) or under what a glob that matches too much to
    look at reads under (overflowing_globs)."""
    homes = {Path.home(), real(Path.home())}
    files: list[Path] = []
    folders: list[Path] = []
    if tool in READS - {"Glob"}:      # Glob lists names: it reads no record's words
        files += [real(args[key], cwd) for key in ("file_path", "path", "notebook_path") if args.get(key)]
        if tool == "Grep":
            folders.append(real(args.get("path") or cwd, cwd))
    elif tool == "Bash":
        command = args.get("command", "")
        if lists_only_names(command):     # a listing writes out the names of records and opens none
            return set()
        walked = walked_reads(command, cwd)
        files += [*([] if path_only(command) else named_paths(command, cwd)), *walked.files]
        folders += [folder for folder, _ in [*recursive_reads(command, cwd), *walked.folders,
                                              *overflowing_globs(command, cwd)]]
    sessions = {s for f in files if (s := records.session_of(f, homes))}
    for folder in folders:
        if os.path.isdir(folder):
            sessions |= records.sessions_under(folder, homes)
        elif session := records.session_of(folder, homes):      # a walk that follows links names files too
            sessions.add(session)
    return set().union(*(children.registry.marks_of(s, set(load_state(s)["areas"])) for s in sessions)) \
        if sessions else set()


# A command that says whether a path exists and what it is, never what it holds, reads
# nothing when it runs alone: one command, each argument taken literally.
JOINS = re.compile(r"[;&|<>()`\n\r]")      # a second command, pipe, redirect, subshell, substitution
EXPANDS = re.compile(r"[*?\[\]{}$]")       # a glob, brace expansion or variable turns into other paths
LS_FLAGS = re.compile(r"-[dlaAhFG1]+|--directory")


def ls_names_only(args: list[str]) -> bool:
    """`ls` prints what a folder holds unless -d makes it print the named paths themselves."""
    flags = [a for a in args if a.startswith("-")]
    return (all(LS_FLAGS.fullmatch(f) for f in flags)
            and any(f == "--directory" or (not f.startswith("--") and "d" in f) for f in flags))


def path_only(command: str) -> bool:
    """True when the command only checks the paths it names (see the `attributes_only` programs and ls -d).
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
    return name in registry.names_with("reads", attributes_only=True) or (name == "ls" and ls_names_only(args))


def lists_only_names(command: str) -> bool:
    """True when the command line only lists names (listed_names): `ls` without -R, a glob or not, and the
    names it writes out piped to a program that takes no file. Any doubt is False."""
    text = NOWHERE.sub(" ", spell_home(command))
    try:
        steps = split_steps(text)
    except ValueError:
        return False
    return listed_names.only_lists_names(text, steps)


# The options of an `mv` that only moves: none of them has it open a file or names another path.
MOVE_FLAGS = re.compile(r"-[fniv]+")
# A `~` every shell writes the home folder out for: it opens a word, unquoted, with `/` or nothing after.
HOME_TILDE = re.compile(r"(?<![^ \t])~(?=/|[ \t]|$)")


def areas_holding(path: Path, areas: area_roles.Areas) -> frozenset[str]:
    """Every area a path lies in, `_exempt` among them."""
    return frozenset(name for name, _ in areas if name != NO_AREA and inside(path, name, areas))


def spelled_as_stored(path: Path) -> bool:
    """Whether each part of a path that is there is written as its folder lists it: a file system that
    takes either case opens `Org` for `org`, and the areas compare the letters. False where a folder
    cannot be listed."""
    try:
        return all(not os.path.lexists(part)
                   or part.name in (unicodedata.normalize("NFC", name) for name in os.listdir(part.parent))
                   for part in [path, *path.parents][:-1])
    except OSError:
        return False


def moves_within_areas(command: str, cwd: str, areas: area_roles.Areas) -> bool:
    """True for an `mv` that leaves what it moves in the very areas it was in: it opens no file and
    mixes no boundary, so the area paths it names are written down, not read. The command is one `mv`
    of literal words (nothing joins another command to it, nothing in it expands but a leading `~`),
    with no option but -f, -n, -i and -v, those before the paths. Every source and every place one
    lands (`<target>/<its name>` when the target is a folder that is there, else the target) lies in
    one and the same set of areas, not empty, `_exempt` counted; what lies at an area's root under
    either end is in the same areas at the other end; every source is there, and neither a source nor
    where it lands is a link or spelled in another case than stored. Any doubt is False."""
    if JOINS.search(command) or EXPANDS.search(command) or "#" in command \
            or command.count("~") != len(HOME_TILDE.findall(command)):
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    if words[:1] != ["mv"]:
        return False
    operands = list(itertools.dropwhile(MOVE_FLAGS.fullmatch, words[1:]))
    if len(operands) < 2 or any(not word or word.startswith(("-", "=")) for word in operands):
        return False
    *sources, target = [from_folder(word, cwd) for word in operands]
    into_folder = os.path.isdir(target)
    if len(sources) > 1 and not into_folder:
        return False
    held: set[frozenset[str]] = set()
    for source in sources:
        source = source.rstrip("/")
        name = os.path.basename(source)
        if name in ("", ".", "..") or not os.path.lexists(source):
            return False
        landing = os.path.join(target, name) if into_folder else target.rstrip("/")
        if os.path.islink(source) or os.path.islink(landing):
            return False
        before, after = resolved(source), resolved(landing)
        if not (spelled_as_stored(before) and spelled_as_stored(after)):
            return False
        under = {Path(*root.parts[len(end.parts):])
                 for _, root in areas for end in (before, after) if holds_below(end, root)}
        if any(areas_holding(before / part, areas) != areas_holding(after / part, areas) for part in under):
            return False
        held |= {areas_holding(before, areas), areas_holding(after, areas)}
    return len(held) == 1 and frozenset() not in held


SHELL_CODE = re.compile(SHELLS)
# Words of the shell that stand before a command and run it (`do rm x`, `then rm x`, `! rm x`, `{ rm x; }`).
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "time"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?=.*")
# A name a declaring builtin takes without a value (`local mark="$D/x" said`): it sets nothing the line could read.
DECLARED_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Builtins that set the variables written after them, a variable as a word spells it (`$D`, `${D}`),
# and what makes a value one this command line cannot know.
DECLARES = {"export", "local", "declare", "typeset", "readonly"}
#: Those of them that make the variable a function body's own (but for `declare -g`).
OWN_DECLARES = frozenset({"local", "declare", "typeset"})
#: The builtins Standing follows to another folder.
MOVES = frozenset({"cd", "popd", "pushd"})
# A test of one variable being set (`[ -n "${X:-}" ]`, `[[ -z $X ]]`, `test -n "$X"`): (the test, the name).
VARIABLE_TEST = re.compile(r"\$(?:\{([A-Za-z_]\w*)(?::?-)?\}|([A-Za-z_]\w*))")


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
    split may. Asked once for the same code and name while a line is judged: a script is split for each."""
    return calls.once_for_the_line(("rebinds", code, name), lambda: _rebinds(code, name))


#: What _commands_outside_heredocs gives for code that cannot be split.
UNSPLIT = "unsplit"


def _commands_outside_heredocs(code: str) -> tuple | str:
    """The commands of shell code, its heredoc bodies taken out, or UNSPLIT: split once for all the names asked of it."""
    try:
        return tuple(stepped_commands(split_heredocs(code)[0]))
    except ValueError:
        return UNSPLIT


def _rebinds(code: str, name: str) -> bool:
    """rebinds, worked out."""
    word = re.escape(name)
    if re.search(rf"\$\{{{word}:?=", code):
        return True
    commands = calls.once_for_the_line(("commands outside heredocs", code), lambda: _commands_outside_heredocs(code))
    if commands is UNSPLIT:
        return True
    expansion = re.compile(rf"\$\{{{word}(?:[^}}]*)\}}|\${word}(?!\w)")
    bare = re.compile(rf"(?<![\w$]){word}(?!\w)")
    for words, redirects, _, _ in commands:
        rest = words
        while rest and (rest[0] in KEYWORDS or ASSIGNMENT.fullmatch(rest[0]) or rest[0] in ("builtin", "command")):
            if bare.search(expansion.sub("", rest[0].partition("=")[0])):
                return True
            rest = rest[1:]
        if rest[:1] and rest[0] in registry.names_with_any(("runs_rest", "code", "code_file"), in_this_shell=True):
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
#: The names code may read of the environment: each string it spells that can name a variable.
CODE_NAMES = re.compile(r"[\"']([A-Za-z_]\w*)[\"']")
#: Stands for the folder a `cd` to a value the line does not show goes to, where only certain names are read.
UNTOLD_FOLDER = "$UNTOLD"
#: A read of a variable in a value (group 1: its name).
VARIABLE_NAME_READ = re.compile(r"\$\{?([A-Za-z_]\w*)")
#: A file a command line sources (`. x.sh`, `source x.sh`).
SOURCED_FILE = re.compile(r"(?:^|[;&|\n])\s*(?:\.|source)\s+([^\s;&|<>]+)")
#: A command line that moves what it takes away to the Trash.
TRASHES = re.compile(r"(?<![\w./-])trash(?![\w.-])|(?:~|\$HOME|\$\{HOME\})/\.Trash\b")
#: How the reader of command words writes a path found as the command runs (`find -exec`, `fd -x`,
#: `xargs -I{}`): a push that goes there, or is made from there, goes where only the run says.
FOUND_PATH = "{}"
#: The word put at the end of the line a program hands a shell where it adds what it reads there (GNU
#: `parallel` with no `{}`): the address of a `git push` that names none is then told only by the run.
ADDED_WORD = "${ADDED_INPUT}"


def found_after(place: str, before: str | None) -> str | None:
    """The word holding a found path that names the folder a command stands in once it goes to `place` from
    where `before` left it, None where no found path names it."""
    if FOUND_PATH in place:
        return place
    return None if place.startswith(("/", "~")) else before


@functools.lru_cache(maxsize=None)
def with_values_held(text: str, line: str, chained: bool = False) -> str:
    """`text`, a folder a command moves to, with each variable written out whose value `line`, the command
    line or script it stands in, leaves in no doubt (destination_words.known_values) and surely holds by
    then (destination_words.set_before_use, which reads `chained`). What the text and the line say alone decide it, and the readers of one line ask
    the same of it for each of its calls, so each answer is kept."""
    values = destination_words.known_values(line)

    def written_out(m: re.Match) -> str:
        name = m.group(1) or m.group(2)
        return values[name] if name in values and destination_words.set_before_use(name, line, chained) else m.group(0)

    return held_environment.written_out(VARIABLE.sub(written_out, text), (line, cdpath.judged_line()))


def startup_value_held(value: str, command: str) -> str:
    """`with_values_held` of a value of Python's startup variables. The bodies of heredocs are left out of the
    line: they set no variable of the shell that runs the command."""
    return with_values_held(value, split_heredocs(command)[0])


calls.python_imports.with_values_held = startup_value_held


def kept_from_unread(path: Path, text: str) -> str | None:
    """`kept_from_unread` of python_imports: a file inside a boundary this session's work folder does not reach (any
    boundary, where it names none), one kept from every tab, and one that spells what the guard keeps (its clone and
    settings, a boundary's folder, a closed file, the records, a switch of a check) is read or refused. The refusal
    reaches a session that may not know a boundary, so a boundary's name and folder are told by their kind and the
    line alone."""
    areas = load_areas()
    area = area_of(path, areas)
    if area not in (None, EXEMPT) and area not in (reach(areas) or ()):
        return "it lies inside a boundary"
    if kept(path, None) is not None:
        return "it is kept from every tab"
    try:
        closed = closed_files.ClosedFiles.load(CLOSED)
    except closed_files.ClosedFilesBroken:
        return "the table of closed files cannot be read"
    home = Path.home()
    roots = [root for name, root in areas if name not in (NO_AREA, EXEMPT)]
    # the boundaries first: a place told below may lie inside one, and would name it
    if of_boundary := kept_names.spelled(text, roots, [root.name for root in roots], home):
        return f"it spells the name or folder of a boundary (line {of_boundary[1]}), which the guard keeps"
    clones = deployed_clones(str(home))
    places = [*clones, CONFIG, real(CONFIG), *(closed.listed() if closed else ())]
    names = [*(clone.name for clone in clones), Path(records.COPIES_UNDER_ROOT).name,
             Path(guard_places.TAB_BINDINGS).stem]
    found = kept_names.spelled(text, places, names, home)
    what = found[0] if found else kept_names.switched(text)
    return None if what is None else f"it spells {what}, which the guard keeps"


calls.python_imports.kept_from_unread = kept_from_unread


def folder_value_held(folder: str, line: str) -> str:
    """The folder of a `cd` for the readers that follow one by its set of folders (command_folder), as
    startup_value_held writes it, a value set after `&&` included: they add it to the folders they read in, and take
    none away for it. One that says more than variables (`$(dirname "$0")`) is not known with their values either, so
    the line is not read for it."""
    if command_folder.expands(VARIABLE.sub("", folder)):
        return folder
    return with_values_held(folder, split_heredocs(line)[0], chained=True)


command_folder.values_held = folder_value_held


#: A read of TMPDIR: `$TMPDIR`, `${TMPDIR}`, `${TMPDIR:-<default>}` (group 1: the default).
TMPDIR_READ = re.compile(r"\$\{TMPDIR(?::-([^}$`]*))?\}|\$TMPDIR\b")
# The only variables read from the hook's environment: the platform's root, which the platform's own scripts build
# the paths they write from. Any other name a file or a string may set without spelling it (`export $(cat f)`,
# `BASH_ENV=f`), so it stays unknown.
ENVIRONMENT_NAMES = frozenset({"AGENT_PLATFORM_ROOT"})
# `source f`, `. f` and `eval s` run text the command line does not spell: it may set any variable.
SETS_UNSEEN = re.compile(r"(?<![\w.-])(?:source|eval)(?![\w-])|(?:^|[;&|({\n!]|\b(?:then|do|else|elif|if|while|until)\b)\s*\.\s")
# A string of inline code that may be a relative path: one word, with no quote inside.
CODE_WORD = re.compile(r"""[^'"`\s]+""")
# A media type (`application/json`, the value of a header): one of the registered top-level types
# and a subtype (RFC 6838). It names a file only where a folder of that first name is there to hold it.
MEDIA_TYPE = re.compile(r"(?:application|audio|example|font|haptics|image|message|model|multipart|text|video)"
                        r"/[A-Za-z0-9][A-Za-z0-9!#$&^_.+-]*")


@functools.lru_cache(maxsize=None)
def home_pieces(text: str) -> tuple[str, ...]:
    """The paths under the home folder that the runs of path pieces inside `text` may name: those
    whose folder is there. The text, the home folder and the folders on disk alone decide it, so a call of the hook
    asks each text once."""
    return tuple(path for path in spelled_pieces(text) if path_checks.is_dir(Path(path).parent, untold=True))


def spelled_pieces(text: str) -> tuple[str, ...]:
    """The paths under the home folder the runs of path pieces inside `text` spell, their folders there or not."""
    return tuple(os.path.join(str(Path.home()), m.group(1)) for m in PATH_PIECES.finditer(text))


def printed_only_pieces(code: str) -> set[str]:
    """The home_pieces of Python code that stand only inside text it prints."""
    def pieces(source: str) -> set[str]:
        return {path for text, _ in literals(source) for path in home_pieces(text)}
    return pieces(code) - pieces(code_writes.python.without_printed_text(code))


#: What an entry of path_words is: a path that stands by itself, one under the home folder, which counts where its
#: folder is there, or a whole string that may name a file of the command's folder (names_a_file).
STANDING_PATH, HOME_PIECE, RELATIVE_WORD = range(3)


@functools.lru_cache(maxsize=None)
@text_reads.kept("path_words", variants=(), late=True, encode=lambda words: [list(each) for each in words],
                 decode=lambda kept: tuple((kind, text) for kind, text in kept))
def path_words(source: str) -> tuple[tuple[int, str], ...]:
    """(what it is, the text) of each name the stretches of `source` (literals) may give, once each and in the order
    found. The text and the home folder alone tell them; what the disk says of one is asked by code_paths."""
    hinted = bool(HOME_HINT.search(source))
    found: list[tuple[int, str]] = []
    for text, whole in literals(source):
        found += [(STANDING_PATH, path) for path in standing(text) if path.strip("/.")]
        if hinted:
            found += [(HOME_PIECE, path) for path in spelled_pieces(text)]
        if whole and not text.startswith("/") and "://" not in text and text.strip("/.") and CODE_WORD.fullmatch(text):
            found.append((RELATIVE_WORD, text))
    return tuple(dict.fromkeys(found))


def names_a_file(word: str, cwd: str) -> bool:
    """Whether a whole string of code reads as a relative path from `cwd` (code_paths)."""
    if MEDIA_TYPE.fullmatch(word) and not path_checks.is_dir(Path(cwd) / word.split("/")[0], untold=True):
        return False
    return "/" in word or bool(re.search(r"\.\w{1,8}$", word)) or path_checks.exists(Path(cwd) / word, untold=True)


@functools.lru_cache(maxsize=None)
def code_paths(code: str, cwd: str, *, relative: bool = True, known_writes: str = "",
               printed_paths: bool = True) -> tuple[str, ...]:
    """Every path inline code names (literals): an absolute or home path that stands by itself
    (standing), and, unless `relative` is False, a whole string that reads as a relative path (one
    word that holds a `/`, ends in an extension, or names something that exists in the command's
    folder). Whether the code reads or writes it cannot be told. A word quoted inside a longer
    string is that string's text, and a media type is a path only when its first name is a folder
    of the command's folder. A string with no name in it (`/`, `./`) names no file.

    `known_writes` is more source, the names a call known to write is handed as they stand: its
    relative names count even where `relative` is False. A path named more than once is listed once.
    With `printed_paths` False, a path pieced out of a sentence that Python code only prints is left
    out (printed_only_pieces).

    The arguments, the folders on disk and the home folder alone decide it, so a call of the hook
    reads each code from each folder once however many readers ask."""
    found = []
    for source, counts_relative in ((code, relative), (known_writes, True)):
        printed = printed_only_pieces(source) if not printed_paths and HOME_HINT.search(source) else set()
        for kind, text in path_words(source):
            if kind == STANDING_PATH:
                found.append(text)
            elif kind == HOME_PIECE:
                if text not in printed and path_checks.is_dir(Path(text).parent, untold=True):
                    found.append(text)
            elif counts_relative and names_a_file(text, cwd):
                found.append(text)
    return tuple(dict.fromkeys(found))


class Standing:
    """Where a command line stands as it is read in order: `cd`, `pushd` / `popd` move it, and a
    `( ... )` subshell gives the place back when it closes.

    The writes (named), the sends (sends_of), the recursive reads (recursive_reads) and what a call takes
    whole (taken_whole) all follow it, so a relative name is judged from the same folder by all of them; a
    call that an option moves (of_call) is judged from the folder it is moved to as well. A reader that
    writes out no variable of its own gives the command line or script it steps through (`line`), and a
    `cd` to a variable goes where the value that line surely holds there says (with_values_held).

    A `cd` to a bare name goes where CDPATH takes it (cdpath.moved), read from `cdpath_line` (`line` where
    none is given). Where its value cannot be told, the folder moves as without it and `unread_name` holds
    the name until a `cd` to a folder written out: a send from there is one from a folder not told."""

    def __init__(self, cwd: str, *, line: str = "", unknown_stays: bool = True, cdpath_line: str = "",
                 whole: str = "") -> None:
        self.here = self.previous = str(real(cwd))
        self.stayed: tuple[str, ...] = ()       # where the shell may still stand, a `cd` not having moved it
        self.stood = [self.here]                # every folder the line has stood in (files_under)
        self.dirs: list[str] = []
        self._subshells: list[tuple[str, str, list[str], list[str | None], str | None, tuple[str, ...], object]] = []
        self._line = line
        self._cdpath_line = cdpath_line or line
        self._whole = whole or self._cdpath_line     # the command line, for whether a `cd` may leave the shell
        self._moves: collections.Counter[str] = collections.Counter()    # the `cd`s to each word so far
        self._unread_dirs: list[str | None] = []
        self.unread_name: str | None = None
        self._unknown_stays = unknown_stays

    def move(self, tool: str, args: list[str]) -> bool:
        """Follow `cd` / `pushd` / `popd` (= True when the command was one of them).

        Where `cd $X` goes cannot be read: with `unknown_stays` the command line is judged where it stood,
        without it the word is taken as written."""
        if tool in ("cd", "pushd"):
            target = next((a for a in args if not a.startswith("-") or a == "-"), None)
            if self._line and target is not None and UNKNOWN.search(target):
                target = with_values_held(target, self._own_folders(self._line))
            if target is not None and UNKNOWN.search(target):
                target = self._own_folders(target)
            if self._unknown_stays and target is not None and UNKNOWN.search(target):
                return True
            if tool == "pushd":
                self.dirs.append(self.here)
                self._unread_dirs.append(self.unread_name)
            searched = None
            if target is not None and target != "-":
                searched = cdpath.moved(target, self.here, self._cdpath_line, self._moves[target])
                self._moves[target] += 1
            if searched == cdpath.UNREAD:
                self.unread_name, searched = target, None
            elif searched or target is None or target.startswith(("/", "~")):
                self.unread_name = None
            new = self.previous if target == "-" else str(real(searched or target or str(Path.home()), self.here))
            if target is not None and target != "-" \
                    and (PIPED_CD.search(self._whole) or cd_finds_no_folder(target, target, self.here, self._whole)):
                self.stayed = tuple(dict.fromkeys((*self.stayed, self.here)))
            self.previous, self.here = self.here, new
            self.stood.append(new)
            return True
        if tool == "popd":
            if self.dirs:
                self.previous, self.here = self.here, self.dirs.pop()
                self.unread_name = self._unread_dirs.pop()
            return True
        return False

    def _own_folders(self, word: str) -> str:
        """`word` with the folders the shell keeps written out, a `\\` ahead of one that a shell the line starts is
        to read taken with it: where it stands (`$PWD`, `$(pwd)`), and where it stood (`$OLDPWD`) once it has moved.
        A line that sets the name keeps it as written."""
        if "PWD" not in word and "pwd" not in word:     # most words, some of them whole scripts
            return str(word)
        if not command_folder.sets_own("PWD", self._line):
            word = command_folder.HERE_KEPT.sub(lambda _: self.here, word)
        if self.previous != self.here and not command_folder.sets_own("OLDPWD", self._line):
            word = command_folder.LEFT_KEPT.sub(lambda _: self.previous, word)
        return word

    def handing(self, code: str) -> str:
        """`code`, handed to a shell started where this one stands, with the folder it left (`$OLDPWD`, which that
        shell inherits) set ahead of it."""
        if "OLDPWD" not in code or self.previous == self.here:
            return code
        return f"OLDPWD={shlex.quote(self.previous)}\n{code}"

    def of_call(self, words: list[str], line: str | None = None) -> list[str]:
        """The folders one call of the command line stands in, the one the line stands in first: the folders its
        options move it to (`env -C DIR`, `git -C DIR`; moved_by_options) stand beside it for that call only, and
        stand alone where `env` runs the program there (env_runs_elsewhere) and no word of the line can name the
        folder it left (names_folder_left).
        The next call stands where the line does, as no `cd` was made. A folder spelled from a variable is
        read from `line` (the command line the reader holds), the one this was made with when none is given."""
        read = self._line if line is None else line
        moved = moved_by_options(words, self.here, read)
        alone = moved and env_runs_elsewhere(words) and not names_folder_left(read)
        stands = moved if alone else [self.here, *moved]
        return [*stands, *(folder for folder in self.stayed if folder not in stands)]

    def open(self, carried: object = None) -> None:
        """A subshell opens: remember the place, and whatever else the reader keeps per subshell."""
        self._subshells.append((self.here, self.previous, list(self.dirs), list(self._unread_dirs),
                                self.unread_name, self.stayed, carried))

    def inside(self) -> bool:
        """Whether a subshell is open."""
        return bool(self._subshells)

    def close(self) -> object:
        """A subshell closes: the place it opened at comes back, with what was carried (= None when none is open)."""
        if not self._subshells:
            return None
        self.here, self.previous, self.dirs, self._unread_dirs, self.unread_name, self.stayed, carried = \
            self._subshells.pop()
        return carried


# How far an order that takes a folder away, replaces it or fills it reaches into the folders that hold
# a session's transcripts (holds_transcripts): into the folders of transcripts alone, also the config folders
# (`~/.claude-work`) that hold them, or also the home and every folder above it.
RECORDS = "records"
CONFIG_HOMES = "config homes"
ABOVE_HOME = "above home"
# An order of another kind: the mode, flags or owner of a place change. It takes nothing away and puts nothing there,
# so only the guard's own places are held against it (mode_change_refusal): that one alone, or all that lies in it.
MODE_ALONE = "mode"
MODE_BELOW = "mode below"
#: A change of mode a search runs on what it finds (`find <root> -exec chmod`): the root is no file it names.
MODE_FOUND = "mode found"
#: The orders of a change of mode on the files the command names itself.
MODE_NAMED = frozenset({MODE_ALONE, MODE_BELOW})
MODE_REACHES = MODE_NAMED | {MODE_FOUND}
REMOTE = re.compile(r"[^/]*:")


class Arrival(NamedTuple):
    """Files an order may put in place under names the line does not spell: at `place` (a name pattern may stand in
    it), and with `whole_tree` all that lies below it."""

    place: Path
    whole_tree: bool


class FolderOrder(NamedTuple):
    """One place a command takes away, replaces or fills, spelled two ways: followed through its
    links (`resolved`) and as written (`spelled`, `~/linked/projects` stays that), with how far
    the order reaches (RECORDS, CONFIG_HOMES, ABOVE_HOME) and what it may put there (Arrival)."""

    resolved: Path
    spelled: Path
    reach: str
    arrivals: tuple[Arrival, ...] = ()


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


def makes_symbolic_links(tool: str, args: list[str]) -> bool:
    """Whether the options of a command make the links it makes symbolic (`ln -s`, `cp -s`, a bundle such as
    `-sf`, a long option or the start of one): a symbolic link holds the path it leads to, as typed."""
    args = registry.long_forms(tool, "writes", args)
    letters = registry.letters_of(tool, "writes", "link_letters")
    long_options = registry.words_of(tool, "writes", "link_long")
    symbolic_letters = registry.letters_of(tool, "writes", "symbolic_letters") | (letters & {"s"})
    symbolic_long = registry.words_of(tool, "writes", "symbolic_long") | (long_options & {"--symbolic-link"})
    return any(a in symbolic_long or (re.fullmatch(r"-[A-Za-z]+", a) and symbolic_letters & set(a[1:]))
               for a in args if a.startswith("-") and a != "-")


def link_parts(tool: str, args: list[str], here: str, is_folder: Callable[[str], bool] = os.path.isdir,
               ) -> tuple[list[str], str, str | None, bool, list[str]] | None:
    """What an `ln`, or a `cp` with `-s`, `-l`, `--link` or `--symbolic-link` (the program table's `makes_links`,
    `link_letters` and `link_long`), makes when it runs from `here`: its sources, the folder the links are made in,
    the link itself where the command names it (`ln a b`), whether they are symbolic, and its options. None for a
    call that makes no link. A link named in no folder (`ln -s /a/b`, one operand) is made in `here`. A long option
    written as the start of one (`ln --sy`) is read as that one (registry.long_forms)."""
    args = registry.long_forms(tool, "writes", args)
    letters = registry.letters_of(tool, "writes", "link_letters")
    long_options = registry.words_of(tool, "writes", "link_long")
    options = [a for a in args if a.startswith("-") and a != "-"]
    if tool not in registry.names_with("writes", makes_links=True) and not any(
            a in long_options or (re.fullmatch(r"-[A-Za-z]+", a) and letters & set(a[1:])) for a in options):
        return None
    symbolic = makes_symbolic_links(tool, args)
    folder = target_directory(args)
    operands = [word for word in _operands(args, set(registry.words_of(tool, "writes", "options_with_value")))
                if word != folder]
    if folder is not None or len(operands) == 1:
        return operands, from_folder(folder, here) if folder is not None else here, None, symbolic, options
    if not operands:
        return None
    destination = from_folder(operands[-1], here)
    if is_folder(destination) or operands[-1].endswith("/"):
        return operands[:-1], destination, None, symbolic, options
    return operands[:-1], os.path.dirname(destination), destination, symbolic, options


def link_made(tool: str, args: list[str], here: str) -> list[tuple[str, str]]:
    """(the name as written, the folder it is read from) of what a command makes links to, the command standing in
    `here` (link_parts): each source, read in the folder the link is made in when the link is a symbolic one (a
    symbolic link leads from where it stands) and in `here` for a hard one, and a source of a symbolic link made
    with `-r` in both."""
    parts = link_parts(tool, args, here)
    if parts is None:
        return []
    sources, into, _, symbolic, options = parts
    named = [(source, into if symbolic else here) for source in sources]
    if symbolic and relative_links.is_relative(tool, options):
        named += [(source, here) for source in sources]       # with -r the source is named from where the command stands too
    return named


#: The options of an `ln` that make it replace a link to a folder, not write into the folder.
TAKES_THE_LINK = re.compile(r"-[A-Za-z]*[hn][A-Za-z]*|--no-dereference")


def links_of(tool: str, args: list[str], here: str, is_folder: Callable[[str], bool]) -> list[tuple[str, str]]:
    """(where each link a command run from `here` makes lies, what it leads to), both absolute: those of
    link_parts, `is_folder` saying what is a folder by the time the command runs. A pair whose words the line
    does not show is left out."""
    args = [line_links.PWD.sub(lambda _: here, word) for word in args]
    parts = link_parts(tool, args, here, is_folder)
    if parts is None:
        return []
    sources, into, named, symbolic, options = parts
    if named is None and tool in LINK_NAMES and os.path.islink(into) and any(map(TAKES_THE_LINK.fullmatch, options)):
        into, named = os.path.dirname(into), into
    relative = symbolic and relative_links.is_relative(tool, options)
    made: list[tuple[str, str]] = []
    for source in sources:
        name = os.path.basename(source.rstrip("/"))
        if named is None and name in ("", ".", ".."):
            continue
        place = named if named is not None else os.path.join(into, name)
        stood = [os.path.dirname(place) if symbolic else here, *([here] if relative else [])]
        made += [(place, from_folder(source, folder)) for folder in stood]
    return [(place, target) for place, target in made if not UNKNOWN.search(place + target)]


def copy_arrivals(tool: str, args: list[str], sources: list[str], destination: str, stood: str) -> tuple[Arrival, ...]:
    """What a copy, move or link of `sources` into `destination` puts there, the command standing in `stood`: each
    source under the name it brings. One whose words name no such name (`lib/.`, `lib/`, any for ditto) brings what it
    holds. A destination that is no folder yet may be the copy itself, or a folder the command makes first."""
    target = from_folder(destination, stood)
    walks = tool in ("mv", "ditto") or tool in LINK_NAMES or _copy_recursive(tool, args)
    places: list[str] = []
    for source in sources:
        name = os.path.basename(source.partition(":")[2] if REMOTE.match(source) else source)
        if tool == "ditto" or name in ("", ".", ".."):
            places.append(target)
            continue
        places.append(os.path.join(target, name))
        if not os.path.isdir(target):
            places.append(target)
    return tuple(Arrival(real(place), walks) for place in distinct(places))


def find_deletes(args: list[str]) -> list[str]:
    """The folders a `find` takes away what it finds in (`-delete`, or `-exec rm ...`), else nothing."""
    removes = registry.names_with("removes", operand="all")
    return find_roots(args) if "-delete" in args or find_executes(args, removes) else []


def find_roots(args: list[str]) -> list[str]:
    """The folders a `find` searches."""
    roots = list(itertools.takewhile(lambda w: not w.startswith(("-", "(", "!")) or w in ("-H", "-L", "-P"), args))
    return [root for root in roots if root not in ("-H", "-L", "-P")] or ["."]


def find_executes(args: list[str], programs: frozenset[str]) -> bool:
    """Whether a `find` runs one of `programs` on what it finds (`-exec`)."""
    return any(word in find_runs() and at + 1 < len(args) and os.path.basename(args[at + 1]) in programs
               for at, word in enumerate(args))


# Options that name the file a program writes its output, a log or a record to: the long ones any
# program means so, and the ones a program of these means so (a short `-o` means other things to
# others: `ssh -o` an option, `grep -o` a way to print).
OUTPUT_OPTIONS = frozenset({"--output", "--output-file", "--output-document", "--outfile", "--out-file", "--log-file"})


def option_letters_write(tool: str, args: list[str]) -> bool:
    """Whether a call of a program that writes only with some options (the `when_option_letters` of its `writes` row:
    `xattr -w`) is handed one, alone or in a bundle of short options (`-rw`)."""
    letters = registry.letters_of(tool, "writes", "when_option_letters")
    return bool(letters) and any(re.fullmatch(r"-[A-Za-z]+", word) and letters & set(word[1:]) for word in args)


def output_options(tool: str, args: list[str]) -> list[str]:
    """The files the options of a command name as where it writes (OUTPUT_OPTIONS): the next word (after
    short flags run together too: `-sSo file`), the value after `=` of a long one, or what is glued to a
    short one (`-ofile`)."""
    if not any(word.startswith("-") for word in args):      # every one of them starts with a dash
        return []
    options = set(OUTPUT_OPTIONS)
    for entry in registry.entries(tool, "writes"):
        # a row of a subcommand (`git archive -o`) counts for the calls of that subcommand alone
        if "subcommand" not in entry or entry["subcommand"] == git_subcommand([tool, *args]):
            options.update(entry.get("output_options", ()))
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
    try:
        names = [os.path.basename(urllib.parse.urlparse(word).path) or fallback for word in args if URL.fullmatch(word)]
    except ValueError:      # an address that cannot be read may end in any name
        return [base]
    return [os.path.join(base, name) for name in names if name]


class ArchiveUse(NamedTuple):
    """What a call of an archive program does (see archive_use)."""

    mode: str | None            # "write" (makes, adds to or changes an archive), "unpack", "read" (lists, tests), or None
    archive: str | None         # the archive a "write" names, None when it goes to the standard output
    folder: str | None          # where an "unpack" or a copy of a tree puts the files, None for where the command stands
    read: tuple[str, ...] = ()  # the words that name the archive an "unpack" opens, or what a copy takes
    members: tuple[str, ...] = ()       # the files an "unpack" names to be taken out, each under its folder


def archive_words(args: list[str], valued: frozenset[str]) -> list[tuple[str | None, str | None, int]]:
    """The words of a tar call in order: an option as (`-c` for a letter, `--create` for a long one; its value
    or None; its place among `args`), a word that is no option or value as (None, the word, its place).
    The mode may stand first without a dash (`cf a.tar dir`), and its letters that take a word (`valued`) take
    the words that follow it in turn; a dashed bundle's letter takes the rest of the bundle, or the next word.
    `--` is given as an option and what follows is read on: bsdtar still moves at a `-C` there."""
    found: list[tuple[str | None, str | None, int]] = []
    at = 0
    if args and not args[0].startswith("-"):
        at = 1
        for letter in args[0]:
            value = None
            if f"-{letter}" in valued and at < len(args):
                value, at = args[at], at + 1
            found.append((f"-{letter}", value, 0))
    while at < len(args):
        word, place = args[at], at
        at += 1
        if word.startswith("--"):
            flag, eq, value = word.partition("=")
            if flag in valued and not eq and at < len(args):
                value, at = args[at], at + 1
            found.append((flag, value if flag in valued else None, place))
        elif word.startswith("-") and len(word) > 1:
            for after, letter in enumerate(word[1:], 2):
                if f"-{letter}" in valued:
                    value = word[after:] or (args[at] if at < len(args) else None)
                    at += 0 if word[after:] or at >= len(args) else 1
                    found.append((f"-{letter}", value, place))
                    break
                found.append((f"-{letter}", None, place))
        else:
            found.append((None, word, place))
    return found


def _run_together(args: list[str], valued: frozenset[str], paired: frozenset[str],
                  closed: frozenset[str] = frozenset()) -> tuple[list[tuple[str, str | None]], list[str]]:
    """(the options with their values, the operands) of a call whose short options may be run together
    (`zip -rP word a.zip dir`): a word is read letter by letter, two at once where they spell one option (`paired`),
    up to an option that takes a value, which is the rest of the word (behind a `=`, if it opens with one: `-O=out.zip`)
    or else the next one. The values of an option in `closed` go on to a word `@`, where the call has one after
    them. `--` ends the options."""
    options: list[tuple[str, str | None]] = []
    operands, waiting, ended = [], None, False
    listing = None      # the option of `closed` whose list of values is open
    for at_word, word in enumerate(args):
        if listing is not None:
            if word == "@":
                listing = None
                continue
            if not word.startswith("-"):
                options.append((listing, word))
                continue
            listing = None
        if waiting is not None:
            options.append((waiting, word))
            if waiting in closed and "@" in args[at_word + 1:]:
                listing = waiting
            waiting = None
        elif ended or not word.startswith("-") or word == "-":
            operands.append(word)
        elif word == "--":
            ended = True
        elif word.startswith("--") or word in valued or word in paired:
            name, equals, value = word.partition("=")
            if word in valued:
                waiting = name
            else:
                options.append((name, value if equals else None))
        else:
            at = 1
            while at < len(word):
                two = f"-{word[at:at + 2]}"
                option = two if len(two) == 3 and (two in valued or two in paired) else f"-{word[at]}"
                at += len(option) - 1
                if option not in valued:
                    options.append((option, None))
                    continue
                if at < len(word):
                    options.append((option, word[at:].removeprefix("=")))
                else:
                    waiting = option
                break
    if waiting is not None:
        options.append((waiting, None))
    return options, operands


def archive_beside(tool: str, args: list[str]) -> tuple[list[str], list[str]]:
    """(what a call of an archive program writes besides the archive, the command lines it runs), from the values of
    the options its row lists (`also_written`, `command_options`): zip's log file, the folder it builds the archive
    in and the command it tests one with."""
    also, commands = (registry.words_of(tool, "archive", key) for key in ("also_written", "command_options"))
    if not also and not commands:
        return [], []
    options, _ = _run_together(args, registry.words_of(tool, "archive", "options_with_value"),
                               registry.words_of(tool, "archive", "two_letter_options"))
    return tuple([value for name, value in options if name in names and value] for names in (also, commands))


def archive_use(tool: str, args: list[str]) -> ArchiveUse:
    """What a call of a program with an `archive` row does, told in this one place; the row holds every name and
    form. A row with a `default_mode` is read by its words: a `read_options` one reads, else the option, or with
    `mode_words` the first operand, that stands in `unpack_modes` or `write_modes`, else the default. The archive a
    write names is its first or last operand (`archive_operand`), the folder of an unpack follows `folder_options`
    or is the last operand (`folder_operand_ends`). A row without reads tar's mode letters and long options, and its
    archive and folder follow `file_options` and `folder_options`; with `copy_modes` it copies a tree into its last
    operand, still a "write" since what is copied is read, and with `listing_modes` it only lists."""
    def listed(key: str) -> frozenset[str]:
        return registry.words_of(tool, "archive", key)

    folder_options, default = listed("folder_options"), next(iter(listed("default_mode")), None)
    if default is not None:
        reads, attached = listed("read_options"), listed("attached_value_options")

        def options_in(word: str) -> Iterable[str]:     # a bundle's letters, up to one whose value the rest is
            if not re.fullmatch(r"-[A-Za-z]{2,}", word):
                return ()
            return itertools.takewhile(lambda option: option not in attached, (f"-{c}" for c in word[1:]))

        def given(options: frozenset[str]) -> bool:
            return any(a in options or any(option in options for option in options_in(a)) for a in args)

        whole = tool in registry.names_with("archive", whole_words=True)      # no short options run together
        options, operands = _run_together(args, listed("options_with_value"),
                                          frozenset(args) if whole else listed("two_letter_options"),
                                          listed("closed_list_options"))
        words = {name for name, _ in options}
        if tool in registry.names_with("archive", mode_words=True) and operands:
            words.add(operands.pop(0))
        harmless = listed("test_options") | listed("test_companions")
        tests = len(operands) <= 1 and given(listed("test_options")) and all(name in harmless for name, _ in options)
        # where the values are told apart, a value spelled as an option is none (`-P -sf` is a password)
        shows = any(name in reads for name, _ in options) if listed("options_with_value") else given(reads)
        mode = "read" if shows or tests else next(
            (kind for kind in ("unpack", "write") if words & listed(f"{kind}_modes")), default)
        # one an option names (`zip -O out.zip in.zip`, `-qOout.zip`) is written, and the first operand is then read
        redirects = registry.words_of(tool, "writes", "output_options")
        named = [value for name, value in options if name in redirects and value]
        picked = slice(-1, None) if "last" in listed("archive_operand") else slice(1)
        archive = next(iter(named[-1:] or operands[picked]), None) if mode == "write" and listed("archive_operand") else None
        folder = next((args[at + 1] for at, word in enumerate(args[:-1]) if word in folder_options), None)
        folder = folder or next((word[len(option):].removeprefix("=") for word in args
                                 for option in folder_options & attached if word.startswith(option) and word != option), None)
        ends = tuple(listed("folder_operand_ends"))
        if folder is None and ends and len(operands) > 1 and operands[-1].endswith(ends):
            folder = operands[-1]
        by_option = tuple(value for name, value in options if name in listed("file_options") and value)
        members = tuple(each for each in operands[0 if by_option else 1:] if each != folder)
        return ArchiveUse(mode, archive, _opened_into(tool, mode, words, folder),
                          *((by_option or tuple(operands[:1]), members) if mode == "unpack" else ()))
    file_options = listed("file_options")
    mode = archive = folder = None
    if tool in registry.names_with("archive", dashed_modes=True):
        args = ["", *args]      # an empty word stands first, so that the one after it is no bundle of mode letters
    words = archive_words(args, file_options | folder_options | listed("valued_options"))
    given: set[str] = set()
    operands: list[str] = []
    for key, value, _ in itertools.takewhile(lambda each: each[0] != "--", words):
        if key is None:
            operands.append(value)
            continue
        given.add(key)
        name = key if key.startswith("--") else key[1:]
        mode = mode or next((kind for kind in ("write", "unpack", "read") if name in listed(f"{kind}_modes")), None)
        if key in file_options:
            archive = value
        elif key in folder_options:
            folder = value

    def has(form: str) -> bool:      # a long option, or letters that are all given
        return form in given if form.startswith("--") else all(f"-{letter}" in given for letter in form)

    if any(map(has, listed("listing_modes"))):
        mode = "read"
    elif operands and any(map(has, listed("copy_modes"))):
        return ArchiveUse("write", None, operands[-1], tuple(operands[:-1]))
    if mode == "write" and archive is None and listed("archive_operand"):
        archive = next(iter(operands), None)
    opened = ((archive,) if archive else tuple(operands[:1])) if mode == "unpack" else ()
    taken_out = mode == "unpack" and not given & listed("stdout_options")
    return ArchiveUse(mode, archive if mode == "write" and archive != "-" else None,
                      _opened_into(tool, mode, given, folder), opened, tuple(operands) if taken_out else ())


def _opened_into(tool: str, mode: str | None, given: set[str], folder: str | None) -> str | None:
    """The `folder` of archive_use for a call that copies no tree: where an unpack puts the files, UNTOLD_FOLDER where
    its members name their own places (`absolute_options`, `absolute_names`), None for any other mode."""
    if mode != "unpack":
        return None
    untold = given & registry.words_of(tool, "archive", "absolute_options") \
        or tool in registry.words_of(tool, "archive", "absolute_names")
    return UNTOLD_FOLDER if untold else folder


def _packing_words(tool: str, args: list[str], here: str, line: str) -> Iterator[tuple[str | None, str | None, int, str]]:
    """The words of a call that packs an archive in a mode of its own, each as archive_words tells it (the option or None,
    its value or the word, its place) with the folder it is read from: the command's folder `here`, moved by every
    `-C` / `--directory` before the word, each from where the one before left it. Nothing for any other call."""
    def listed(key: str) -> frozenset[str]:
        return registry.words_of(tool, "archive", key)

    if not listed("write_modes") or archive_use(tool, args).mode != "write":
        return
    folder_options = listed("folder_options")
    folder = here
    for option, value, place in archive_words(args, folder_options | listed("file_options") | listed("valued_options")):
        yield option, value, place, folder
        if option in folder_options and value:
            if UNKNOWN.search(value):
                value = with_values_held(value, line)
            if not UNKNOWN.search(value):
                folder = str(real(value, folder))
            elif value.startswith("$") and (down := standing(value)):
                folder = str(real(down[0]))


def packed_from(tool: str, args: list[str], here: str, line: str) -> list[tuple[int, str]]:
    """The files a call that packs an archive in a mode of its own (tar: `-c`, `-r`, `-u`, `--create`, ...)
    is handed, each as (its place among `args`, the folder it is read from): the command's folder `here`,
    moved by every `-C` / `--directory` before the word, each from where the one before left it. A variable
    in such a folder is the value `line`, the command line or script that holds the call, surely holds
    there (with_values_held, as for a `cd`). Where one is left, a folder spelled from a variable that
    goes up by `..` is the one it comes down to (standing), and any other leaves the command where it was.
    Nothing for any other call."""
    return [(place, folder) for option, _, place, folder in _packing_words(tool, args, here, line) if option is None]


def removal_lists(tool: str, args: list[str], here: str, line: str) -> tuple[list[tuple[str, str]], list[str]]:
    """What a call of tar that takes away what it packs (`--remove-files`, the option the table's `removes` row names)
    is handed to take away, as ((each name, the folder it is read from), the lists it names that the guard cannot
    read, as written): the files it is handed, and the names the files of its `-T` / `--files-from` options hold
    (archive_removals.listed_names), each from the folder `-C` has moved it to by then. Nothing when the call has no
    such option or does not pack."""
    args = archive_removals.with_lists_written_out(tool, args)

    def listed(key: str) -> frozenset[str]:
        return registry.words_of(tool, "archive", key)

    words = archive_words(args, listed("folder_options") | listed("file_options") | listed("valued_options"))
    if not archive_removals.removes_packed(tool, (option for option, _, _ in itertools.takewhile(lambda each: each[0] != "--", words))):
        return [], []
    names: list[tuple[str, str]] = []
    unread: list[str] = []
    for option, value, place, folder in _packing_words(tool, args, here, line):
        if option is None:
            names.append((args[place], folder))
        elif option in listed("add_file_options") and (name := args[place].partition("=")[2]):
            names.append((name, folder))
        elif option in listed("list_options") and value is not None:
            read = archive_removals.listed_names(value, [here, folder], null=archive_removals.NULL_OPTION in args)
            if read is None:
                unread.append(value)
            else:
                names.extend((name, folder) for name in read)
    return names, unread


def packed_removed(tool: str, args: list[str], here: str, line: str) -> list[tuple[str, str]]:
    """The files a call of tar takes away after it packs them, each as (the name, the folder it is read from): the
    ones it is handed and the ones its lists hold (removal_lists)."""
    return removal_lists(tool, args, here, line)[0]


def unread_removal_lists(command: str, cwd: str, depth: int = 0) -> str | None:
    """The first list file (`-T`, `--files-from`) a call of the command line that takes away what it packs names and
    the guard cannot read (removal_lists), as written, or None. The call may take away any file, so it is held. A
    line that holds no name of a program with such a `removes` row, quotes and backslashes taken out (`ta''r`), is
    not read."""
    spelled = re.sub(r"""[\\'"]""", "", command)
    if not any(name in spelled for name in registry.names_with("removes", operand="packed")):
        return None
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    standing = Standing(cwd, line=line)
    for words, _, _, ended_by in read_steps(line, written=written):
        rest, lines, nested = program_words(words)
        inner = [*lines, *map(shlex.join, nested)]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            tool, args = os.path.basename(rest[0]), rest[1:]
            if SHELL_CODE.fullmatch(tool):
                inner += code_options.first_code(tool, args)
            if tool in registry.names_with("archive"):
                for here in standing.of_call(words):
                    if unread := removal_lists(tool, args, here, line)[1]:
                        return unread[0]
        for code in inner if depth < NESTED else []:
            for here in standing.of_call(words):
                if (unread := unread_removal_lists(code, here, depth + 1)) is not None:
                    return unread
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return None


def unpacks_into(tool: str, args: list[str]) -> str | None:
    """The folder an archive program opens an archive into (`tar -C`, `unzip -d`; the folder the command stands
    in without) or copies a tree into (`pax -rw`, `cpio -p`), or None when the command does neither."""
    use = archive_use(tool, args)
    return use.folder or ("." if use.mode == "unpack" else None)


def archive_written(tool: str, args: list[str]) -> str | None:
    """The archive a call of tar or zip makes, adds to or changes, or None."""
    return archive_use(tool, args).archive


def named(command: str, cwd: str, depth: int = 0, *, certain: bool = False) -> tuple[list[Path], list[Path]]:
    """(paths a Bash command names as a place it writes, paths it names as removed): see
    named_with_folders, which also tells what each order does to a folder and what `certain` leaves out."""
    written, removed, _ = named_with_folders(command, cwd, depth, certain=certain)
    return list(written), list(removed)


def only_reads_tmpdir(command: str) -> bool:
    """Whether every TMPDIR a command names is a read of it (`$TMPDIR`, `${TMPDIR:-/tmp}`): then it is the
    environment's. A command that sets it (`TMPDIR=…`, `export TMPDIR`, code that assigns it) may move it."""
    return all(command[m.start() - 1:m.start()] in ("$", "{") for m in re.finditer(r"\bTMPDIR\b", command))


@functools.lru_cache(maxsize=None)
def only_reads_variable(name: str, text: str) -> bool:
    """Whether every place a command's text names the variable is a read of it (`$NAME`, `${NAME}`, `${NAME:-x}`):
    then the environment holds it. A bare word that is the name (`NAME=…`, `export NAME`, `for NAME in`, `read NAME`,
    `unset NAME`), `${NAME:=x}`, an `env -i` that clears the environment, or a `source`, `.` or `eval` that runs text
    the command does not spell, may move it, and a line of comment is no command."""
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    return not held_environment.cleared(code) and not SETS_UNSEEN.search(code) \
        and not re.search(rf"\$\{{{name}:?=", code) \
        and all(code[m.start() - 1:m.start()] in ("$", "{") for m in re.finditer(rf"\b{name}\b", code))


class Reached(NamedTuple):
    """What a command line reaches that the paths it writes or removes do not say (named_with_links)."""

    links: list[Path]       # what it makes a link to
    unplaced: list[str]     # the settings files it writes or removes as `<a word the line does not spell>/../<name>`
    may_take: list[Path]    # what code whose removals are not read names (removals_unread): it may take any away
    #: Given a list, the reading writes out no value the line no longer holds, and keeps here the names it writes or
    #: removes whose folder is then not told (unplaced_write), each with whether the call stays where it stood when
    #: the value at its head is empty (the word of a `cd`).
    unread: list[tuple[str, bool]] | None = None


def below_unspelled(name: str) -> bool:
    """Whether a name is a settings file's (nested_claude.is_settings_name) that goes by a `..` after a word the line
    does not spell (`${T}/../settings.json`): the `..` is taken out when the path is made even, and the folder it
    comes to is not told, so it may be a `.claude` folder."""
    parts = name.split("/")
    at = next((at for at, part in enumerate(parts) if UNKNOWN.search(part)), len(parts))
    return nested_claude.is_settings_name(parts[-1]) and ".." in parts[at + 1:]


#: The flags a reading of names was asked for with, innermost reading last: what each of them looked at (asks_flag).
_flags_asked: list[set[str]] = []


def asks_flag(flag: str) -> None:
    """Note that the reading of names under way comes to something `flag` decides. Asked wherever it may, whichever
    way the flag stands: a reading that asked for none of those another differs in reads the same."""
    if _flags_asked:
        _flags_asked[-1].add(flag)


@functools.lru_cache(maxsize=None)
def _names_kept(command: str, cwd: str, depth: int,
                *_told: object) -> list[tuple[dict[str, bool], set[str], tuple, Reached]]:
    """What _names_and_reached read of one line so far: (the flags, those it asked for, the names, what it reaches)
    of each reading."""
    return []


def named_with_folders(command: str, cwd: str, depth: int = 0, *, deployed_code: bool = True,
                       distribution_code: bool = True, fresh_temporary: bool = False, printed_paths: bool = True,
                       outer: tuple[str, ...] = (), operands: bool = True, put: bool = False,
                       certain: bool = False, led_by: tuple[tuple[str, str], ...] = (), of_file: bool = False,
                       inherited: Input = ((), ()), after_look: bool = False, again: bool = False,
                       ) -> tuple[tuple[Path, ...], tuple[Path, ...], tuple[FolderOrder, ...]]:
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
    a program (`python3 fix.py`, `bash run.sh`, `./run.sh`; calls.read) is read as that code
    written into the command; with `deployed_code` False, one of the guard's own programs as its
    deployment placed it (deployed_program) is not read, and with `distribution_code` False the
    distribution script and its test as the repository holds them (committed_settings_script) are not. With
    `fresh_temporary`, a variable set to `$(mktemp ...)` names a new file or folder where mktemp makes it, unless the code read names TMPDIR
    (which may move that place); otherwise its value is not known. `printed_paths` is handed to
    code_paths for the code read. A heredoc's body fed to anything else is not
    read (it is text, not commands). A variable of ENVIRONMENT_NAMES the command and the commands above it (`outer`:
    the texts of the command lines and scripts this one is read from) only read is the environment's, or its default's:
    `${NAME:-x}`, `${NAME-x}`, `${NAME}` and `$NAME` are written out (only_reads_variable).

    A relative name is a file of the folder the command stands in when it reaches that word: `cd`,
    `pushd` / `popd` move it and a subshell gives the place back. A variable the command line set to
    a literal before (`D=/a/b; echo x > $D/out`) is written out. Where neither can be read (`cd $X`,
    a value from a substitution), the name is judged as it was written, from where the command stood.

    Without `operands`, the words that Python code hands to a command it runs that the table does not know as
    one that only reads (`subprocess.run(["flake8", "scripts"])`) are not named: they are where that command may
    write, which the code does not say. The command line it runs is still read as a line (a `cp` in it names what it
    writes).

    With `put`, the command is read for the folders nothing is put into (no_put): what a `mkdir` and a `git`
    make counts as written, and code counts only what Python code is known to write.

    With `certain`, only what the command line says itself is given: the words and redirections of its own
    commands, a shell's `-c` string and a heredoc fed to a shell included. Nothing is read out of a file of
    code or of another language's code, and a name that holds a value the line does not show, or a relative
    name after a `cd` to such a value, is left out.

    A name that goes through a link the line made before it (`ln -s <target> zz && echo x >> zz`, links_of) is
    also named where the link leads (line_links); `led_by` are the links of the lines this one is read from.

    `inherited` is what the shell running this line has on its standard input (Input): a command of the line that
    takes its code from there and is given no input of its own reads it (`bash -c 'python3 -' <<E`).

    A line whose loops or functions can leave something behind for a later round is read once more as it runs
    (opened_loops.gone_round), and what that reading names is given too; with `again`, the reading is that one.

    With `after_look`, the reading is the one for the look after the call: Python code gives no pattern it only matches
    with (code_writes.python.without_matched_globs), and a module of the guard's own that it imports (guard_source)
    gives only what can reach a call that writes (code_writes.python.module_code).

    A call of the hook reads each command line from each folder once for the flags that line asks for (asks_flag), and
    names each path once: most scripts come to nothing a flag decides, and every judgement sets its own."""
    return _names_and_reached(command, cwd, depth, deployed_code=deployed_code, distribution_code=distribution_code,
                              fresh_temporary=fresh_temporary, printed_paths=printed_paths, outer=outer,
                              operands=operands, put=put, certain=certain, led_by=led_by, of_file=of_file,
                              inherited=inherited, after_look=after_look, again=again)[0]


def _names_and_reached(command: str, cwd: str, depth: int, *, deployed_code: bool, distribution_code: bool,
                       fresh_temporary: bool, printed_paths: bool, outer: tuple[str, ...] = (), operands: bool = True,
                       put: bool = False, certain: bool = False, led_by: tuple[tuple[str, str], ...] = (),
                       of_file: bool = False, inherited: Input = ((), ()), after_look: bool = False,
                       again: bool = False,
                       ) -> tuple[tuple[tuple[Path, ...], tuple[Path, ...], tuple[FolderOrder, ...]], Reached]:
    """(what named_with_folders gives, what the command reaches beside it), of one pass over the line."""
    flags = {"deployed_code": deployed_code, "distribution_code": distribution_code,
             "fresh_temporary": fresh_temporary, "printed_paths": printed_paths, "after_look": after_look}
    kept = _names_kept(command, cwd, depth, outer, operands, put, certain, led_by, of_file, inherited, again)
    for stood, asked, names, reached in kept:
        if all(stood[flag] == flags[flag] for flag in asked):
            break
    else:
        _flags_asked.append(asked := set())
        try:
            reached = Reached([], [], [])
            names = _names_read(command, cwd, depth, **flags, reached=reached, outer=outer, operands=operands, put=put,
                                certain=certain, led_by=led_by, of_file=of_file, inherited=inherited, again=again)
        finally:
            _flags_asked.pop()
        kept.append((flags, asked, names, reached))
    for flag in asked:
        asks_flag(flag)
    return names, reached


@functools.lru_cache(maxsize=None)
def named_with_links(command: str, cwd: str, depth: int = 0, *, deployed_code: bool = True,
                     distribution_code: bool = True, fresh_temporary: bool = False, printed_paths: bool = True,
                     ) -> tuple[tuple[tuple[Path, ...], tuple[Path, ...], tuple[FolderOrder, ...]], tuple[Path, ...],
                                tuple[str, ...]]:
    """named_with_folders, and with it what the command reaches that those paths do not say (Reached), read in the
    same pass: the paths it makes a link to (link_made: `ln`, `cp -s`, `cp -l`, `os.symlink`, `os.link`,
    `Path.symlink_to`, `hardlink_to`), a symbolic link's relative name read from the folder the link is made in, as
    the system leads it, a hard link's from the folder the command stands in; and the settings files it writes or
    removes by a name that goes back by a `..` from a word the line does not spell (below_unspelled)."""
    names, reached = _names_and_reached(
        command, cwd, depth, deployed_code=deployed_code, distribution_code=distribution_code,
        fresh_temporary=fresh_temporary, printed_paths=printed_paths)
    return names, distinct(reached.links), distinct(reached.unplaced)


def add_led_names(links: line_links.LineLinks, since: tuple[int, ...], written: list[tuple[str, str]],
                  removed: list[tuple[str, str]], unread: list[tuple[str, str]],
                  orders: list[tuple[str, str, str]], arriving: dict[tuple[str, str, str], list[Arrival]]) -> None:
    """Add, to the names listed past `since` (the lengths of `written`, `removed`, `unread` and `orders` before
    them), where each leads through a link the line made, beside the name as written. What is removed is the link
    itself where the name ends at one."""
    gone = set(removed[since[1]:])
    for names, start in ((written, since[0]), (removed, since[1]), (unread, since[2])):
        names.extend([(path, stood) for name, stood in names[start:]
                      for path in links.led_name(name, stood, final=(name, stood) not in gone)])
    for order in orders[since[3]:]:
        name, stood, reach = order
        for path in links.led_name(name, stood, final=(name, stood) not in gone):
            orders.append((path, stood, reach))
            arriving.setdefault((path, stood, reach), []).extend(
                Arrival(Path(place), arrival.whole_tree) for arrival in arriving.get(order, [])
                for place in links.led(str(arrival.place)) or [str(arrival.place)])


#: The head of a name whose folder is not told: a variable (group 1: its name) or a substitution.
UNREAD_HEAD = re.compile(r"\$\{?([A-Za-z_]\w*|\d)|\$\(|`")
#: What a line may set a variable from: an assignment (group 1: the name, group 2: the value), the words of a `for`,
#: what a `read` is fed as a string, and the default of a read of it.
SET_FROM = tuple(map(re.compile, (
    r"\b([A-Za-z_]\w*)=(\"(?:[^\"\\]|\\.)*\"|\$\((?:[^()]|\([^()]*\))*\)|[^\s;&|]*)",
    r"\bfor\s+([A-Za-z_]\w*)\s+in\s+([^;\n]+)",
    r"\bread\b[^;|&\n<]*?\b([A-Za-z_]\w*)\s*<<<\s*([^;|&\n]+)",
    r"\$\{([A-Za-z_]\w*):?[-=]([^}]*)\}")))
#: The variables the shell sets itself: a line that sets none of them does not read them empty.
SHELL_SETS = frozenset({"BASHPID", "BASH_SOURCE", "EPOCHSECONDS", "EUID", "HOSTNAME", "LINENO", "OLDPWD", "PPID",
                        "RANDOM", "SECONDS", "UID"})
#: What a word of a value names that is no place a variable is set to keep files in.
SYSTEM_FOLDERS = ("/usr/", "/bin/", "/sbin/", "/dev/", "/opt/", "/System/")
#: Stands for a word a script is handed whose folder is not told, while the script is read with it.
UNPLACED_WORD = "unplaced.word"


def names_set(text: str) -> set[str] | None:
    """The variables a text of shell code sets, or None where it may set any (`eval`, `source`, `read "$n"`)."""
    steps = list(shell_assignments.steps(text))
    if any(step.kind == "opaque" for step in steps):
        return None
    return {step.word.partition("=")[0] for step in steps if step.kind == "set"}


def text_of(name: str, folder: str) -> str | None:
    """The text of the file a command names from `folder`, or None where it cannot be read."""
    try:
        return Path(real(name, folder)).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def unspell_sourced(held: HeldValues, words: Sequence[str], folder: str, depth: int = 0) -> None:
    """After a `.` or `source` of `words`: a name the file sets may hold what the line does not spell, so it holds
    its own spelling beside the value held before, and a reader sees both. A file that cannot be read may set any.
    What the file spells a name to be, as it stands or as the line writes it, is held as well."""
    if len(words) < 2 or base_name(words[0]) not in (".", "source"):
        return
    text = text_of(words[1], folder)
    names = None if text is None else names_set(text)
    for name in held.values if names is None else names & held.values.keys():
        held.also[name] = tuple(dict.fromkeys((*held.also.get(name, ()), f"${name}")))
    if (read := calls.texts.text(words[1], folder, calls.line.current(), True)) is not None:
        held.sourced(spell_home(read))
        for name in SOURCED_FILE.findall(read) if depth < NESTED else []:      # a file it reads in itself, in turn
            unspell_sourced(held, [".", name], folder, depth + 1)


def set_from(name: str, texts: Sequence[str], seen: set[str]) -> list[str]:
    """What the texts set `name` from, and the names those values are built from in turn."""
    seen.add(name)
    values = [value for text in texts for pattern in SET_FROM for found, value in pattern.findall(text) if found == name]
    if any("mktemp" in value for value in values) and "TMPDIR" not in seen:
        values += set_from("TMPDIR", texts, seen)       # where mktemp makes it
    inner = {found[1] for value in values for found in VARIABLE_NAME_READ.finditer(value)}
    return values + [value for other in inner - seen for value in set_from(other, texts, seen)]


def unplaced_write(command: str, cwd: str, refuses: Callable[[Path], bool]) -> str | None:
    """A name typed on the line that it writes or removes, whose folder is not told and may be one `refuses`; else
    None. It may be where what the line or a file it sources sets the name at its head from spells such a folder,
    where the call already stands in one, and where nothing sets that name (it is empty: the name starts at the
    root). A name a file the line runs spells is that file's and is not one of them."""
    typed = split_heredocs(command)[0]
    shown = destination_words.QUOTED_STRETCH.sub(lambda m: m[0] if m[0][0] == '"' else "''", typed)
    if not UNKNOWN.search(shown):      # nothing is typed whose value could be untold: no second reading
        return None
    texts = [typed, *(text for name in SOURCED_FILE.findall(typed) if (text := text_of(name, cwd)) is not None)]
    known = names_set(typed)
    refuses = functools.cache(refuses)      # one answer costs a look at every boundary; names repeat their paths

    def spells_refused(text: str) -> bool:
        return any(path.parent != path and not str(path).startswith(SYSTEM_FOLDERS) and refuses(path)
                   for path in named_paths(text, cwd))

    def may_be_refused(word: str, empty_stays: bool = False) -> bool:
        word = os.path.expandvars(word)
        head = UNREAD_HEAD.match(word)
        if not head or head[0].replace("{", "") not in shown.replace("{", ""):
            return False
        values = [word] if head[1] is None else set_from(head[1], texts, set())
        if not values and not head[1].isdigit() and known is not None and head[1] not in known | SHELL_SETS:
            return not empty_stays or refuses(Path(cwd))
        return refuses(Path(cwd)) or any(spells_refused(value.strip('"')) for value in values)

    # The second reading is made only where a head typed on the line could be refused at all: a name's by what sets
    # it, a substitution's (its word is not at hand yet) by the paths the whole line names.
    heads = {head[0]: head[1] for head in UNREAD_HEAD.finditer(shown)}
    if not any(may_be_refused(head) if name else
               refuses(Path(cwd)) or spells_refused(os.path.expandvars(command)) for head, name in heads.items()):
        return None
    reached = Reached([], [], [], [])
    _names_read(command, cwd, 0, deployed_code=True, distribution_code=True, fresh_temporary=False,
                printed_paths=True, reached=reached)
    if name := next((name for name, stays in distinct(reached.unread) if may_be_refused(name, stays)), None):
        return name
    words = [word for source, _ in ran_scripts_with_arguments(command, cwd) for word in source.arguments]
    if untold := [word for word in words if may_be_refused(word)]:
        # the word that stands for one not told reads as a file's name and has no `/`: a write the script's text
        # makes of it counts, a guess that the script writes every word it is handed does not
        handed = script_argument_orders(
            command, cwd, None, refuses=lambda path: UNPLACED_WORD in path.parts,
            words_of=lambda word: UNPLACED_WORD if word in untold else word, plain_guesses=False)[0]
        if any(UNPLACED_WORD in path.parts for path in handed):
            return untold[0]
    return None


def removals_unread(program: str, code: str) -> bool:
    """Whether what `code` removes or moves away is not read: code of another language than Python, whose calls
    are not told apart, and Python that does not parse here, which another Python may still run."""
    if not program.startswith("python"):
        return True
    import code_git   # only a call that runs Python
    return not code_git.is_parsed(code)


def may_take_away(command: str, cwd: str) -> list[Path]:
    """The paths named by code a command runs whose removals are not read (removals_unread): each may be taken
    away, whatever the lists of named say of it."""
    reached = _names_and_reached(command, cwd, 0, deployed_code=True, distribution_code=True, fresh_temporary=False,
                                 printed_paths=True)[1]
    return list(distinct(reached.may_take))


@functools.lru_cache(maxsize=None)
def run_through(line: str, written: str, fed: tuple[tuple[str, str], ...], whole: bool) -> tuple[list, list] | None:
    """opened_loops.gone_round of a line as read_steps cuts it, made once a call however many readings ask."""
    return opened_loops.gone_round(read_steps(line, written=written), fed, whole=whole)


def _names_read(command: str, cwd: str, depth: int, *, deployed_code: bool, distribution_code: bool,
                fresh_temporary: bool, printed_paths: bool, reached: Reached,
                outer: tuple[str, ...] = (), operands: bool = True, put: bool = False,
                certain: bool = False, led_by: tuple[tuple[str, str], ...] = (), of_file: bool = False,
                inherited: Input = ((), ()), after_look: bool = False, again: bool = False,
                ) -> tuple[tuple[Path, ...], tuple[Path, ...], tuple[FolderOrder, ...]]:
    """What named_with_folders gives; what the command reaches that those paths do not say (named_with_links) is put
    into `reached`. Not kept: _names_and_reached keeps both."""
    # what the second reading writes out that the first leaves as written: a value a substitution spells, the words
    # `set` gives, a slice of an array
    spelled = command if certain else shell_assignments.spelled_out(command)
    values_differ = not certain and (spelled != command or shell_assignments.gives_words(command))
    written_line = spell_home(in_run_order(spelled if again else command))
    # the shell a line is typed in holds no positional parameter. The second judgement reads the line with its
    # backslashes out, where a `\\$1` kept for another shell looks like the line's own: the first has read those
    if not depth and not of_file and not os.environ.get(escaped_dollars.AGAIN):
        written_line = with_unhanded_defaults(written_line, ())
    if "mktemp" in command:
        asks_flag("fresh_temporary")
    fresh_temporary = fresh_temporary and not re.search(r"\bTMPDIR\b", command)
    follow = reached.unread is not None
    if fresh_temporary:
        # An unquoted `T=$(mktemp -d)` splits at its spaces: quoted, it stays one assignment (as send_places reads it).
        written_line = UNQUOTED_MKTEMP.sub(r'\1"\2"', written_line)
    line, fed = split_heredocs(written_line)
    commands = read_steps(line, written=written_line)
    run_on = None if certain else run_through(line, written_line, tuple(fed), values_differ)
    if again and run_on:
        commands, fed = run_on
    # The words of the line with a `$` their own shell takes as a letter, by how they read once split.
    marked = letters_marked(written_line)
    with_letters = {} if marked == written_line else {
        unmarked(word): word for words, *_ in read_steps(split_heredocs(marked)[0], written=marked)
        for word in words if LETTER_DOLLAR in word}
    lost: list[str] = []        # following: the words a `cd` was handed whose folder the line does not tell
    written: list[tuple[str, str]] = []     # (the name as written, the folder the command stood in)
    removed: list[tuple[str, str]] = []
    folder_orders: list[tuple[str, str, str]] = []     # (the name as written, the folder the command stood in, reach)
    arriving: dict[tuple[str, str, str], list[Arrival]] = {}     # what an order of folder_orders may put there
    found: tuple[list[Path], list[Path], list[FolderOrder]] = ([], [], [])
    standing = Standing(cwd, whole=command)
    held = HeldValues(commands, written_line, fed)
    held.follows = again
    values = held.values
    links = line_links.LineLinks(led_by)
    made_links: list[tuple[str, str]] = []  # the links of the command being read, for the commands after it
    fresh_places: set[str] = set()      # the new places `$(mktemp ...)` makes, with fresh_temporary
    link_names: list[tuple[str, str]] = []     # (the name as written, the folder it is read from) of what a link leads to
    unread_names: list[tuple[str, str]] = []   # (the name as written, the folder it is read from) of Reached.may_take
    kept_places: list[list[Path]] = []  # kept_roots, read once and only when a value has a literal head
    weigh = functools.cache(lambda value: held_weight(value, kept_places))
    held.weigh = weigh
    handed: set[tuple] = set()
    given_input = inherited     # what the command being read has on its standard input, for the code it hands on

    reads_tmpdir = only_reads_tmpdir(command)
    environment_reads: dict[str, bool] = {}     # a variable name: whether the command and what it is read from only read it

    def environment_read(match: re.Match) -> str:
        """The value of a variable the command only reads: the environment's, else the default the word spells.
        A word the environment cannot answer (no default, not set) stays as it is."""
        name = match.group(1) or match.group(4)
        if name not in environment_reads:
            environment_reads[name] = name in ENVIRONMENT_NAMES \
                and all(only_reads_variable(name, text) for text in (command, *outer))
        if not environment_reads[name]:
            return match.group(0)
        operator, default = match.group(2), match.group(3)
        value = os.environ.get(name)
        if operator is None:
            return value if value else match.group(0)
        return value if value or (value is not None and operator == "-") else default

    def filled(word: str) -> str:
        """The word with the variables this command line set to a literal written out, and TMPDIR, where the
        command only reads it (only_reads_tmpdir), as the environment holds it (as fresh_folder reads it)."""
        word = held.with_elements(word)
        word = held_environment.settled(word, values, held.also.keys() | held.unsure)
        word = VARIABLE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), word)
        if follow:      # a default of a name the line holds is that value
            word = held_environment.READ.sub(lambda m: values.get(m.group(1), m.group(0)) if m.group(1) else m.group(0), word)
        for _ in range(held_environment.NESTED_DEFAULTS):
            if (read := held_environment.READ.sub(environment_read, word)) == word:
                break
            word = read
        # Before the word is joined to the folder the command stands in. A file of code keeps its words: the paths
        # the environment gives its names are added beside them at the end.
        if not of_file:
            word = held_environment.written_out(word, (command, *outer))
        if follow:      # what the environment of the call holds, as the shell writes it out
            word = os.path.expandvars(word)
        if not reads_tmpdir:
            return word
        return TMPDIR_READ.sub(lambda m: os.environ.get("TMPDIR") or m.group(1) or m.group(0), word)

    def moved_links(sources: list[str], destination: str, stood: str) -> list[tuple[str, str]]:
        """(where it lies now, what it leads to) of each link among the moved `sources`, on disk or made by the line."""
        into = from_folder(destination, stood)
        moved: list[tuple[str, str]] = []
        for source in sources:
            old = from_folder(source, stood)
            place = os.path.join(into, os.path.basename(source.rstrip("/"))) if links.is_folder(into) else into
            led = links.led(old) or ([os.path.realpath(old)] if os.path.islink(old) else [])
            moved += [(place, target) for target in led if not UNKNOWN.search(place + target)]
        return moved

    lines_read: set[tuple[str, str, bool, Input]] = set()

    def inner_names(code: str, base: str, from_file: bool = False) -> tuple:
        """The names of a command line the code hands to a shell, one level down. Each line is read once from
        each folder: its names are in `found` and `reached` from then on."""
        in_file = of_file or from_file
        if (code, base, in_file, given_input) in lines_read:
            return (), (), ()
        lines_read.add((code, base, in_file, given_input))
        told = {"deployed_code": deployed_code, "distribution_code": distribution_code,
                "fresh_temporary": fresh_temporary, "printed_paths": printed_paths, "outer": (*outer, command),
                "operands": operands, "put": put, "certain": certain, "led_by": links.made(), "of_file": in_file,
                "inherited": given_input, "after_look": after_look, "again": again}
        if follow:      # what it leaves unread is told of this call alone, and is not kept
            return _names_read(code, base, depth + 1, reached=reached, **told)
        names, inner = _names_and_reached(code, base, depth + 1, **told)
        reached.links.extend(inner.links)
        reached.unplaced.extend(inner.unplaced)
        reached.may_take.extend(inner.may_take)
        return names

    def run(tool: str, code: str, base: str, *, from_file: bool = False, look_in: str | None = None,
            file: str | None = None, on_disk: bool = False, own_read: frozenset[str] | None = None) -> None:
        """Code handed to a program that runs it. Code read from a file (`python3 fix.py`) is a
        program the command only starts: a relative path in it is a file of the command's folder
        only where it reaches a call known to write it (`open(name, "w")`); handed to a call the
        guard does not know, that call places it (`setting("areas.txt")`). Its absolute and home
        paths count as in code written into the command. Each is read once, however often the line
        hands it on."""
        key = (tool, code, base, from_file, file, given_input, own_read is not None)
        if key in handed or certain and (from_file or not SHELL_CODE.fullmatch(tool)):
            return
        handed.add(key)
        if SHELL_CODE.fullmatch(tool):
            if depth >= NESTED:
                return
            inner = inner_names(code, base, from_file)
            found[0].extend(inner[0])
            found[1].extend(inner[1])
            found[2].extend(inner[2])
        elif code_options.hands_code(tool):
            is_python = tool.startswith("python")
            if put:
                if is_python:
                    written.extend((path, base) for path in no_put.python_writes(code, lambda source: code_paths(
                        source, base, relative=False, known_writes=source, printed_paths=False)))
                lines_run(tool, code, base, file)
                return
            if is_python:
                asks_flag("after_look")
                asks_flag("printed_paths")
            without = {} if operands else {"operands": False}
            read = code_writes.python.without_matched_globs(code) if after_look and is_python else code
            parts = code_writes.python.written_code(read, **without) if is_python else code
            if own_read is not None and (narrow := code_writes.python.module_code(read, own_read)) is not None:
                parts = narrow
            known = code_writes.python.written_code(read, known_writes_only=True, **without) \
                if from_file and is_python else ""
            # What code written into the command composes is judged as a path it spells; what a script on the disk
            # composes is looked at after the call (written_places).
            if is_python and not on_disk:
                composed = composed_text(code, file)
                parts += composed
                known += composed if from_file else ""
            if is_python:       # what is made of a file a call imports is kept as the file's readings are
                text_reads.derived(parts, of=code)
                text_reads.derived(known, of=code)
            unread = removals_unread(tool, code)
            makes_links = line_links.code_makes_links(tool, code)
            for path in code_paths(parts, base, relative=not from_file, known_writes=known,
                                   printed_paths=printed_paths or not is_python):
                written.append((path, base))
                if unread:
                    unread_names.append((path, base))
                if makes_links:     # which of its names the link leads to is not told
                    link_names.append((path, base))
                # code that only looks the config folders up (`glob(home / ".claude*")`) changes none of them
                folder_orders.append((path, base, RECORDS))
            written.extend((name, base) for name in links.quoted_in(known if from_file else parts, base))
            # only code that moves or removes something is read again for those paths
            if is_python and (taken := code_writes.python.taken_away_code(code)):
                removed.extend((path, base) for path in code_paths(
                    taken, base, relative=not from_file, known_writes=taken if from_file else "", printed_paths=printed_paths))
            if is_python:
                import code_git   # only a call that runs Python
                made_paths = [os.path.expanduser(path) for path in code_git.python_taken(code)]
                removed.extend((path, base) for path in made_paths)
                folder_orders.extend((path, base, RECORDS) for path in made_paths)
                # The home folder, or a config folder, may be named by no string (`rmtree(Path.home())`). It goes
                # with the transcripts and the settings in it, as `rm -rf ~` does.
                for path in code_writes.python.taken_away_paths(code):
                    at = real(from_folder(path, base))
                    if holds_transcripts(at, ABOVE_HOME):
                        removed.append((path, base))
                        folder_orders.append((path, base, ABOVE_HOME))
                    elif path and real(base).is_relative_to(at):
                        # the folder the code stands in, or one above, emptied by a loop: what it holds goes
                        removed.append((path, base))
                        folder_orders.append((path, base, RECORDS))
            elif tool in node_removals.RUNNERS:
                for path in node_removals.taken_away_paths(code):
                    if holds_transcripts(real(from_folder(path, base)), ABOVE_HOME):
                        removed.append((path, base))
                        folder_orders.append((path, base, ABOVE_HOME))
            if is_python and (made := code_writes.python.linked_code(code)):
                link_names.extend((path, base) for path in code_paths(
                    made, base, relative=not from_file, known_writes=made if from_file else "", printed_paths=printed_paths))
            lines_run(tool, code, base, file)
            if is_python and look_in != "":
                import imported_constants   # only a call that runs Python
                filled_in = imported_constants.written_in(code, look_in or base, command)
                if filled_in != code:       # read after the code as it is, never in its place
                    run(tool, filled_in, base, from_file=from_file, look_in=look_in, file=file, on_disk=on_disk)

    def run_given(given: dict[str, str], tool: str, code: str, base: str, **how) -> None:
        """`run` for code a call hands on with the variables `given` set in front of it; Python code written into the
        command also with the environment's paths written where it reads them. A shell's code is read once more with
        what the line holds set ahead of it: an export reaches the shell however the code is handed to it."""
        if tool.startswith("python") and not how.get("from_file"):
            read = {name: value for name in CODE_NAMES.findall(code)
                    if (value := held_environment.path_value(name, "", "/", (command, *outer))) is not None}
            read.update((name, value) for name, value in {**values, **given}.items() if not UNKNOWN.search(value))
            asked = code_writes.python.hook_names_asked(code)
            code = environment_paths.with_values(code, {name: value for name, value in read.items() if name not in asked})
        elif tool in SHELLS:
            def behind(names: dict[str, str]) -> str:
                return "".join(f"{name}={shlex.quote(value) if not UNKNOWN.search(value) else '$(:)'}\n"
                               for name, value in names.items() if re.search(rf"\$\{{?{name}\b", code)) + code
            run(tool, behind(given), base, **how)       # what it was refused for stays refused
            code = standing.handing(behind({**values, **given}))
        run(tool, code, base, **how)

    def lines_run(tool: str, code: str, base: str, file: str | None) -> None:
        """The command lines code runs, read as lines of their own, and the files Python starts with a Python
        (code_git.starts_read), `file` being the one the code was read from."""
        if depth >= NESTED:
            return
        lines = [(line, base) for line in code_command_lines(tool, code)]
        starting = contextlib.nullcontext([])
        if tool.startswith("python"):
            import code_git   # only a call that runs Python
            starting = code_git.starts_read(code, file, base)
        with starting as starts:
            for line, folder in [*lines, *(start for start in starts if start not in lines)]:
                inner = inner_names(line, folder)
                found[0].extend(inner[0])
                found[1].extend(inner[1])
                found[2].extend(inner[2])

    def in_environment(program: str, code: str, ahead: Sequence[str]) -> list[str]:
        """`code`, and Python code once more with what the line puts in its environment written where it reads it;
        `ahead`: the words before the program."""
        if not program.startswith("python"):
            return [code]
        asked = code_writes.python.hook_names_asked(code)
        return [code, *environment_paths.written_out(
            code, {name: values for name, values in held_for(held, ahead).items() if name not in asked})]

    def one(words: list[str], stdin: str | None, fed: list[str], at: int, *, fed_to: bool = False) -> bool:
        """Read one command: True where it set variables or moved, which is read once."""
        set_words = words
        while set_words[:1] == ["{"]:       # `{ D=/a/b; }` sets D in the shell that runs what follows
            set_words = set_words[1:]
        declares = bool(set_words) and set_words[0] in DECLARES
        if set_words and all(ASSIGNMENT.fullmatch(w) or (declares and DECLARED_NAME.fullmatch(w))
                             for w in set_words[declares:]):
            # `D=/a/b` alone on its command (or after export / local): later words may spell it $D.
            # A value this line cannot know (a substitution, a variable set elsewhere) is forgotten.
            own = declares and set_words[0] in OWN_DECLARES and "-g" not in set_words
            for word in set_words[declares:]:
                if word.startswith(("-", "+")):
                    continue
                name, equals, value = word.partition("=")
                if not equals:
                    if own:     # `local D`: the body's own D, holding nothing the line spells
                        held.writing(at, name, own=True)
                        values.pop(name, None)
                        held.settle(name)
                    continue
                others = held.other_fillings(value, filled)
                held.writing(at, name, own=own, maybe=True, weigh=weigh)     # one that may not run leaves the rest
                value = standing._own_folders(filled(value))        # `D=$PWD/d`: the folder it stands in as it is set
                untold = False
                if value.startswith("/") and UNKNOWN.search(value):     # literal_head_folder may tell its folder
                    asks_flag("fresh_temporary")
                if fresh_temporary and (fresh := fresh_folder(value, files_too=True)) is not None:
                    values[name] = fresh        # `T=$(mktemp)`: a new file or folder where mktemp makes it
                    fresh_places.add(fresh)
                elif fresh_temporary and not leaves_fresh_folder(value) and (place := next(
                        (place for place in fresh_places if value.startswith(f"{place}/")), None)):
                    # a name made under that folder (`f="$D/${n}.yml"`) lies in it, whatever the rest says
                    values[name] = f"{place}/{FRESH_FOLDER_NAME}"
                elif fresh_temporary and not leaves_fresh_folder(value) \
                        and (head := literal_head_folder(value)) is not None and not holds_kept_place(head, kept_places):
                    # a name made under a folder the line spells out (`L=/a/b/${TICKET}.log`) lies in that folder,
                    # unless a boundary or a place the guard keeps lies below it: the name may be there
                    values[name] = head if head.endswith(f"/{FRESH_FOLDER_NAME}") else f"{head}/{FRESH_FOLDER_NAME}"
                elif UNKNOWN.search(value):
                    values.pop(name, None)
                    untold = True
                else:
                    values[name] = value
                held.settle(name, [other for other in others if not UNKNOWN.search(other)], untold=untold)
            return True
        leading = words
        words, lines, nested = program_words(words)
        ahead = leading[:len(leading) - len(words)]     # what stands before the program: `D=/a python3 x.py`
        # `X=/a bash -c '...'`: the code reads X as set here, whatever the environment held
        given = {name: filled(value) for name, equals, value in
                 (word.partition("=") for word in ahead if ASSIGNMENT.match(word))}
        handed_code = functools.partial(run_given, given)
        if fed_to and any(os.path.basename(word) == "xargs" for word in ahead):
            words = [*words, *held.fed_words(at)]       # xargs adds the words it reads to the command
        if words[:1] == ["eval"]:       # `eval "$S"` runs what the line set S to
            lines = list(dict.fromkeys([*lines, " ".join(filled(for_zsh_within(word)) for word in words[1:])]))
        elif words[:1] == ["trap"]:     # its action, where the line holds every value it spells (`$tmp` unknown: not read)
            action = map(filled, words[1 + (words[1:2] == ["--"]):][:1])
            lines = list(dict.fromkeys([*lines, *(code for code in action if not UNKNOWN.search(code))]))
        for code in lines:
            handed_code("bash", code, standing.here)
        for inner in nested:
            one(inner, None, [], at)
        if not words:
            return False
        tool = os.path.basename(words[0])
        args = registry.long_forms(tool, "writes", [filled(a) for a in words[1:]])
        unspell_sourced(held, [tool, *args], standing.here)
        if standing.move(tool, args):
            if follow and not depth and tool in ("cd", "pushd"):
                lost.extend(word for word in args if UNKNOWN.search(word))
            if certain and tool in ("cd", "pushd") and any(map(UNKNOWN.search, args)):
                standing.here = os.path.join(standing.here, UNTOLD_FOLDER)     # leaves the names after it out
            return True
        for here in standing.of_call(leading, line):
            link_names.extend(link_made(tool, [line_links.PWD.sub(lambda _: here, a) for a in args], here))
            link_names.extend((path, here) for path in line_links.carried(tool, args, here))
            made_links.extend(links_of(tool, args, here, links.is_folder))
            if tool == "mkdir":
                for name in _operands(args, set()):
                    links.add_folder(from_folder(name, here))
            if put:
                written.extend((name, here) for name in no_put.made(tool, args, _operands, git_valued()))
            paths = [a for a in args if not a.startswith("-")]
            operands = _operands(args, set())       # what follows `--` is a name too, `-home-tool` included
            if tool in registry.names_with("writes", operand="all", when_option_prefix=None, when_option_letters=None) \
                    and not _has_option([re.sub(r"\d", "", a) for a in args if a.startswith("-")],
                                        registry.words_of(tool, "writes", "unless_options")):
                written.extend((p, here) for p in (written_words.ex_written(args) if tool == "ex" else paths))
            elif tool in registry.names_with("writes", operand="last", remote=None) \
                    and (target_directory(args) is not None or len(paths) >= 2):
                target = target_directory(args)
                sources = [o for o in operands if o != target] if target is not None else operands[:-1]
                destination = target if target is not None else operands[-1]
                written.append((destination, here))
                if tool in registry.names_with("moves", operand="all_but_last"):
                    removed.extend((p, here) for p in sources)
                    folder_orders.extend((p, here, ABOVE_HOME) for p in sources)
                    made_links.extend(moved_links(sources, destination, here))
                if tool in LINK_NAMES:
                    order = (destination, here, RECORDS if destination.endswith("/") else ABOVE_HOME)
                else:
                    order = (destination, here, CONFIG_HOMES if _copy_recursive(tool, args) else RECORDS)
                folder_orders.append(order)
                arriving.setdefault(order, []).extend(copy_arrivals(tool, args, sources, destination, here))
            elif tool in registry.names_with("writes", operand="last", remote=True) and len(operands) >= 2:
                if not REMOTE.match(operands[-1]):
                    written.append((operands[-1], here))
                    order = (operands[-1], here, CONFIG_HOMES)
                    folder_orders.append(order)
                    arriving.setdefault(order, []).extend(
                        copy_arrivals(tool, args, operands[:-1], operands[-1], here))
                if tool == "rsync" and "--remove-source-files" in args:
                    gone = [o for o in operands[:-1] if not REMOTE.match(o)]
                    removed.extend((o, here) for o in gone)
                    folder_orders.extend((o, here, ABOVE_HOME) for o in gone)
            elif (roots := find_deletes(args) if tool in FIND_NAMES else
                  search_runs_on(tool, args, registry.names_with("removes", operand="all"))
                  if tool in registry.names_with("walks", recursive_when="search") else []):
                removed.extend((root, here) for root in roots)
                folder_orders.extend((root, here, ABOVE_HOME) for root in roots)
            elif tool in registry.names_with("archive") and (unpacked := unpacks_into(tool, args)) is not None:
                written.append((unpacked, here))
                written.extend((os.path.join(unpacked, each), here) for each in archive_use(tool, args).members)
                order = (unpacked, here, CONFIG_HOMES)
                folder_orders.append(order)
                arriving.setdefault(order, []).append(Arrival(real(from_folder(unpacked, here)), True))
            elif tool in registry.names_with("archive") and (archive := archive_written(tool, args)) is not None:
                written.append((archive, here))
                folder_orders.append((archive, here, RECORDS))
                for name, folder in packed_removed(tool, args, here, line):
                    removed.append((name, folder))
                    folder_orders.append((name, folder, ABOVE_HOME))
            elif tool in registry.names_with("removes", operand="all"):
                removed.extend((p, here) for p in paths)
                folder_orders.extend((p, here, ABOVE_HOME) for p in operands)
            elif tool in registry.names_with("writes", changes_mode=True):
                reach = MODE_BELOW if credentials.changes_modes_below(args) else MODE_ALONE
                folder_orders.extend((p, here, reach) for p in credentials.mode_targets([tool, *args]))
            elif registry.edits_in_place(tool, args) or option_letters_write(tool, args):
                # Only a file that is there is rewritten. A name whose head is not told cannot be looked for, so it
                # stays for unplaced_write to judge; a word that is the program's code is no name.
                code = set(written_words.sed_scripts(args)[0]) if tool in ("sed", "gsed") \
                    else {handed.text for handed in code_options.code_words(tool, args)}
                written.extend((p, here) for p in paths if p not in code and UNREAD_HEAD.match(p) or any(
                    path_checks.is_file(Path(each), untold=True) for each in [real(p, here), *links.led_name(p, here)]))
            elif tool == "dd":
                written.extend((a[3:], here) for a in args if a.startswith("of="))
            modes = registry.names_with("writes", changes_mode=True)
            if tool in FIND_NAMES:
                if find_executes(args, modes):
                    folder_orders.extend((root, here, MODE_FOUND) for root in find_roots(args))
            elif tool in registry.names_with("walks", recursive_when="search"):
                folder_orders.extend((root, here, MODE_FOUND) for root in search_runs_on(tool, args, modes))
            beside, commands_run = archive_beside(tool, args)
            written.extend((value, here) for value in [*output_options(tool, args), *downloaded(tool, args), *beside])
            if tool == "mktemp" and not {"-u", "--dry-run"} & set(args):     # it makes a file or a folder where it says
                given = next((word[7:] for word in leading if word.startswith("TMPDIR=")), values.get("TMPDIR", ""))
                written.append((os.path.join(mktemp_parent(args, filled(given)), FRESH_FOLDER_NAME), here))
            # what a `sed` or `awk` script writes by itself (`w x`, `print > "x"`)
            written.extend((value, here) for value in (written_words.sed_written(args) if tool in ("sed", "gsed") else
                           listed_names.awk_written(args) if tool in listed_names.AWKS else []))
            for handed_text in code_options.code_words(tool, args):
                for text in in_environment(tool, handed_text.text, ahead):
                    handed_code(tool, text, here)
            # A shell reads what stands in single quotes with its own variables: its code is read so as well.
            # So is the code of a zsh that holds a spelling of its own, which the values are to fill as `$T`.
            if SHELL_CODE.fullmatch(tool) and any(word in with_letters or for_zsh_within(word, tool) != word
                                                  for word in words[1:]):
                kept = registry.long_forms(tool, "writes", [
                    unmarked(filled(for_a_shell(with_letters.get(word, word), written_line, tool))) for word in words[1:]])
                for handed_text in code_options.code_words(tool, kept):
                    handed_code(tool, handed_text.text, here)
            for command_line in commands_run:
                handed_code("sh", command_line, here)
            # a code word, or a here-string, that writes files out (`bash -c "$(cat "$f")"`, `bash <<< "$(cat f)"`)
            for command_line in [*fed_code.files_handed([tool, *args], []),
                                 *(fed_code.files_handed([tool, "-c", stdin], []) if stdin else [])]:
                handed_code("bash", command_line, here)
            if stdin is not None:
                for text in in_environment(tool, for_shell(tool, stdin), ahead):
                    handed_code(tool, text, here)
            if depth < NESTED:
                made = matched_calls([filled(words[0]), *args], words, [here], standing.stood)
                for call in (each for one_made in made for each in links.calls(tuple(one_made), here)):
                    reading = calls.read(Call(tuple(call), here, tuple(filled(f) for f in fed),
                                              calls.python_imports.pythonpath_of((command, *outer), here)))
                    for source in (*reading.sources, *reading.imported, *reading.startup):
                        if source.written_by_command and source.file:
                            written.extend((name, here) for name in filtered_names(
                                writers_of(commands, real(source.file), here), here))
                        if deployed := deployed_program(source):
                            asks_flag("deployed_code")
                        if settles := committed_settings_script(source):
                            asks_flag("distribution_code")
                        if (deployed_code or not deployed) and (distribution_code or not settles):
                            # a module the call imports ("") is read as it stands
                            look_in = "" if source in reading.imported \
                                else str(source.file.parent) if source.file else None
                            own_read = None
                            if source in reading.imported:
                                asks_flag("after_look")
                            if after_look and source in reading.imported and source.file and guard_source(source.file):
                                own_read = frozenset(name for each in reading.imported if each.file
                                                     for name in (each.file.stem, each.file.parent.name))
                            ran = with_unhanded_defaults(source.text, source.arguments) \
                                if SHELL_CODE.fullmatch(source.program) else source.text
                            for text in in_environment(source.program, ran, ahead):
                                handed_code(source.program, text, here, from_file=True, look_in=look_in,
                                            file=str(source.file) if source.file else None,
                                            on_disk=not source.written_by_command, own_read=own_read)
                    for command_line in reading.handed_lines:
                        handed_code("sh", command_line, here)
        return False

    # The command line is read in order, following where it stands, as sends_of does for a send:
    # `cd`, `pushd` / `popd` move it and a `( ... )` subshell gives the place back, so
    # `cd /a && echo x > out` writes /a/out and `(cd /a); echo x > out` writes where it started.
    # A heredoc's body is read from where the command it feeds stands (`cd /a && python3 - <<EOF`
    # runs the body in /a), in the order the heredocs open. One the line could not be read for is
    # read from where the command started.
    waiting = list(fed)
    for index, (words, redirects, stdin, ended_by) in enumerate(commands):
        held.begin(index)
        rest = program_words(words)[0]
        texts = [*words, *(target for _, target in redirects)]
        since = len(written), len(removed), len(unread_names), len(folder_orders)
        if index and commands[index - 1][3] in ("|", "|&") \
                and fed_code.takes_code_from_input(words, False) and not fed_code.parses_only(words):
            written.extend((name, standing.here)
                           for name in filtered_names(piped_into(commands, index), standing.here))
        own = False         # an assignment or a move, which `one` has taken in itself
        # Its standard input: its own (`<<<`, a heredoc, `<`, a pipe), else the one of the shell that runs the line.
        bodies = [body for _, body in waiting[:sum(operator in ("<<", "<<-") for operator, _ in redirects)]]
        files = fed_files(commands, index, standing.here)
        piped_in = index and commands[index - 1][3] in ("|", "|&")
        texts_in = [stdin] if stdin is not None else bodies or (
            ["\n".join(shell_assignments.printed_lines(commands[index - 1][0]))] if piped_in else [])
        if texts_in or files or piped_in:
            given_input = (tuple(texts_in), tuple(os.path.join(standing.here, name) for name in files))
        else:
            given_input = inherited
            if fed_code.takes_code_from_input(words, False) and not fed_code.parses_only(words):
                stdin, files = "\n".join(inherited[0]) or None, list(inherited[1])
        for _ in held.each_value(texts):    # once, and again for each other value a name it uses may hold
            written.extend((filled(target), folder) for operator, target in redirects if ">" in operator
                           for folder in dict.fromkeys((standing.here, *standing.stayed)))
            if one(words, stdin, files, index, fed_to=True):
                own = True
                break
        if not own:
            held.read(index)        # the variable of a `for`, the names `read` takes
        else:
            held.listed(index)      # `a=(` is taken for an assignment: its elements are held here
        held.defaulted(index)
        if rest:
            held.called(index, rest[0])
        for operator, _ in redirects:
            if operator in ("<<", "<<-") and waiting:
                program, body = waiting.pop(0)
                for text in in_environment(program, body, words[:len(words) - len(rest)]):
                    run(program, text, standing.here)
        add_led_names(links, since, written, removed, unread_names, folder_orders, arriving)
        for place, target in made_links:
            links.add(place, target)
        made_links.clear()
        held.end(index)
        if ended_by == "(":
            standing.open(held.snapshot())
        elif ended_by == ")":
            carried = standing.close()
            if carried is not None:
                held.restore(carried)
    since = len(written), len(removed), len(unread_names), len(folder_orders)
    for program, body in waiting:
        run(program, body, str(real(cwd)))
    add_led_names(links, since, written, removed, unread_names, folder_orders, arriving)
    written.extend((value, str(real(cwd))) for value in given_variables.values_set(command, OUTPUT_FILE_VARIABLES))
    if of_file:     # a file of code or its caller may set a name unseen, so its word stays and the path stands beside it
        for names in (written, removed):
            names += [(path, stood) for name, stood in names
                      if (path := held_environment.written_out(name, (command, *outer))) != name]
    # A default spelled for a name the line leaves in doubt is where the command may write: read beside the word.
    for names in (written, removed, link_names):
        names += [(path, stood) for name, stood in names for path in held_environment.spelled_defaults(name)]
    # What a substitution prints into a name is that name: read beside the word as it stands, never in its place.
    for names in (written, removed, link_names):
        names += [(path, stood) for name, stood in names if (path := as_printed(name)) != name]
    folder_orders += [(path, stood, reach) for name, stood, reach in folder_orders if (path := as_printed(name)) != name]

    def matched(name: str, stood: str) -> list[str]:
        """The names a word stands for, written out from the folder the command stood in (a glob: its matches)."""
        if not name or name in ("-", "/dev/null"):
            return []
        return [match for each in brace_expanded(from_folder(name, stood))
                for match in (glob.glob(each) if GLOB.search(each) else []) or [each]]

    def spelled(names: list[tuple[str, str]]) -> list[Path]:
        if certain:
            names = [(name, stood) for name, stood in names if not UNKNOWN.search(from_folder(name, stood))]
        return [real(m) for name, stood in distinct(names) for m in matched(name, stood)]

    if put:
        written = [(name, stood) for name, stood in written if not no_put.begins_as_it_runs(name)]
    ordered = [FolderOrder(real(m), Path(os.path.normpath(m)), reach, distinct(arriving.get((name, stood, reach), [])))
               for name, stood, reach in distinct(folder_orders) for m in matched(name, stood)]
    reached.links.extend(spelled(link_names))
    reached.may_take.extend(spelled(unread_names))
    reached.unplaced.extend(name for name, _ in distinct([*written, *removed]) if below_unspelled(name))
    if follow:
        # a file whose mode changes is no written content, but its folder must be told all the same
        changed = [(name, stood) for name, stood, reach in folder_orders if reach in MODE_NAMED]
        for name, _ in distinct([*written, *removed, *changed]):
            left = os.path.expandvars(os.path.expanduser(name))
            if UNREAD_HEAD.match(left):
                reached.unread.append((left, False))
            elif lost and not os.path.isabs(left) and name not in ("-", "/dev/null"):
                reached.unread.append((os.path.join(lost[0], left), True))
    names = distinct(spelled(written) + found[0]), distinct(spelled(removed) + found[1]), distinct(ordered + found[2])
    if again or not (run_on or values_differ):
        return names
    # the second reading only adds: what the line as it stands names is named whatever this one makes of it
    more = _names_read(command, cwd, depth, deployed_code=deployed_code, distribution_code=distribution_code,
                       fresh_temporary=fresh_temporary, printed_paths=printed_paths, reached=reached, outer=outer,
                       operands=operands, put=put, certain=certain, led_by=led_by, of_file=of_file,
                       inherited=inherited, after_look=after_look, again=True)
    return tuple(distinct([*first, *second]) for first, second in zip(names, more))


def calls_a_shell(program: str, code: str) -> bool:
    """Whether code of an interpreter other than Python hands a command to a shell: by the `shell_calls` of its
    program table row, for `awk` a pipe too."""
    if code_options.takes_program(program):
        return code_options.calls_shell(program, code)
    runs = registry.regex(calls.language_of(program) or "", "code", "shell_calls")
    return bool(runs and runs.search(code))


def code_command_lines(program: str, code: str) -> list[str]:
    """The command lines code of an interpreter hands to a shell: for Python those its calls that run
    a command run (`os.system("…")`, `shell=True`, `["sh", "-c", "…"]`); for another language that
    calls a shell (the `shell_calls` of its program table row), every whole string of the code, since which
    one reaches the shell is not read."""
    if calls.language_of(program) == "python":
        return code_writes.python.commands_run(code)
    # Python's are read with its syntax (code_writes.python.commands_run).
    return [text for text, whole in literals(code) if whole] if calls_a_shell(program, code) else []


def fed_files(steps: list[Step], at: int, here: str) -> list[str]:
    """fed_code.fed_files of the command `at`: what writes into it are the commands piped into it, a whole group
    before a pipe, and a `<( )` of its own."""
    words, redirects = steps[at][0], steps[at][1]
    if not (at and steps[at - 1][3] in ("|", "|&")) and all(operator not in ("<", "<>") for operator, _ in redirects):
        return []       # nothing the line names feeds it
    substituted = ("<", "<(") in redirects
    feeding = line_words = None
    if fed_code.takes_code_from_input(words, substituted) and not fed_code.parses_only(words):
        feeding = words_of([*piped_into(steps, at), *([steps[at]] if substituted else [])])
        line_words = words_of(steps)
    return fed_code.fed_files([target for operator, target in redirects if operator in ("<", "<>") and target != "<("],
                              steps[at - 1][0] if at and steps[at - 1][3] in ("|", "|&") else None,
                              feeding, line_words or (), here)


def piped_into(steps: list[Step], at: int) -> list[Step]:
    """The commands piped into the command `at`, a whole group before a pipe."""
    groups = HeldValues(steps)
    start = at
    while start and steps[start - 1][3] in ("|", "|&"):
        start = groups.group_start(start - 1)
    return steps[start:at]


#: The programs that hand on the text they are given as it is: what the others are told may end up in it.
HANDS_ON_AS_IS = ECHOES | {"cat", "tee"}
#: What stands between the names in the script of a filter: quotes, brackets, operators and the marks `s///` may
#: divide by.
BETWEEN_NAMES = re.compile(r"""[\s"'`(){}\[\];<>|&=,#@:]+""")


def filtered_names(steps: list[Step], here: str) -> Iterator[str]:
    """The names of files the words of the filters among `steps` hold (`sed 's/x/boundary.txt/'`): code that comes
    through one may name them though no file it came from does. A word that names a file there is what the filter
    reads, and holds none."""
    for words, *_ in steps:
        rest = program_words(words)[0]
        if not rest or os.path.basename(rest[0]) in HANDS_ON_AS_IS:
            continue
        for word in rest[1:]:
            if os.path.isfile(os.path.join(here, word)):
                continue
            for piece in BETWEEN_NAMES.split(word.replace("\\/", "\0").replace("\\", "")):
                whole = [piece] if piece.startswith(("/", "~")) else []
                for name in [*whole, *(part for part in piece.split("/") if "." in part.strip(".") or "\0" in part)]:
                    yield name.replace("\0", "/")


def writers_of(steps: list[Step], file: Path, here: str) -> list[Step]:
    """The commands of a line that write `file` by a redirection or `tee`, each with what is piped into it."""
    found: list[Step] = []
    for at, (words, redirects, _, _) in enumerate(steps):
        rest = program_words(words)[0]
        targets = [target for operator, target in redirects if ">" in operator]
        targets += rest[1:] if rest and os.path.basename(rest[0]) == "tee" else []
        if any(real(os.path.join(here, target)) == file for target in targets):
            found += [*piped_into(steps, at), steps[at]]
    return found


def words_of(steps: list[Step]) -> list[str]:
    """The words of the commands and the targets of their redirections."""
    return [word for step in steps for word in [*step[0], *(target for _, target in step[1])]]


def ran_scripts(command: str, cwd: str, depth: int = 0, *, fed_only: bool = False,
                every_form: bool = False, own_only: bool = False) -> list[tuple[str, str, str]]:
    """(the program the code is read as, the code, the folder it runs in) for each file of code the
    command hands to a program (calls.read), in order, following where the command stands (Standing),
    a shell's `-c` string and `eval` included. With `fed_only`, only the code a program reads from the
    files on its standard input (`bash < run.sh`, `cat run.sh | bash`). `every_form` and `own_only`: see
    ran_scripts_with_arguments."""
    return [(source.program, source.text, here) for source, here
            in ran_scripts_with_arguments(command, cwd, depth, fed_only=fed_only, every_form=every_form,
                                          own_only=own_only)]


#: A file named under a head no reading settles: `$D/x.py`, `$OLDPWD/x.py`, `$(git rev-parse --show-toplevel)/x.py`.
UNTOLD_HEAD = re.compile(r"(?:\$\{?\w+\}?|\$\([^()]*\)|`[^`]*`)/(?P<rest>[^$`*?\[\]]+)")


def files_under(word: str, folders: Sequence[str]) -> list[str]:
    """The files a word with such a head may name: the rest of it in each of `folders` and in the repository each
    stands in."""
    if not (found := UNTOLD_HEAD.fullmatch(word)):
        return []
    roots = [str(above) for folder in folders for above in (Path(folder), *Path(folder).parents)
             if (above / ".git").exists()]
    return [path for folder in dict.fromkeys([*folders, *roots])
            if os.path.isfile(path := os.path.join(folder, found["rest"]))]


def matched_calls(made: list[str], typed: Sequence[str], places: Sequence[str],
                  stood: Sequence[str] | None = None) -> list[list[str]]:
    """`made`, the call `typed` as the line's values write it out. Where a value put in is a pattern (`for s in
    ./*.py; do python3 "$s"`), the call once for each file it matches from the folders the command stands in, the
    first opened_loops.MOST_WORDS of each; else, or where it matches nothing, `made`. With `stood`, the folders the
    line has stood in, also the call with each file a word may name whose head is not told (files_under). Such a file
    is a guess: a reading of what is written asks for it, and ran_scripts does not, since what a file that may not
    run sends, or switches off, is no ground to refuse the line."""
    for at, word in enumerate(made):
        if word not in typed and GLOB.search(word):
            found = [match for here in places
                     for match in matches_in_the_line(from_folder(word, glob.escape(here)))]
            if found:
                return [[*made[:at], match, *made[at + 1:]] for match in sorted(set(found))]
    if stood is None:
        return [made]
    return [made, *([*made[:at], path, *made[at + 1:]] for at, word in enumerate(made)
                    for path in files_under(word, [*places, *stood]))]


def words_after_substitutions(steps: list[Step], line: str) -> frozenset[int]:
    """The places among the commands of `line` where the words go on past the `)` of a `<( … )` or `>( … )`: no word
    there names a program. None where the line was not read a second time with the substitution in its word
    (substitution_words), which is where such words are read."""
    if not any(word.startswith(("<(", ">(")) and word.endswith(")") for words, _, _, _ in steps for word in words):
        return frozenset()
    tails = SubstitutionTails(line)
    return frozenset(at + 1 for at, (words, _, _, ended_by) in enumerate(steps) if tails.past(words, ended_by) == "")


#: A file of code a command runs, as ran_scripts_with_arguments gives it: (the code read -- the program it is
#: read as, its text, the words it is handed, the file it was read from, None for code read from several --
#: and the folder it runs in).
Ran = tuple[calls.Source, str]


def ran_scripts_with_arguments(command: str, cwd: str, depth: int = 0, *, fed_only: bool = False,
                               every_form: bool = False, led_by: tuple[tuple[str, str], ...] = (),
                               own_only: bool = False, of_the_line: bool = False) -> tuple[Ran, ...]:
    """ran_scripts, and the words the command hands each file as its arguments and the file the code
    was read from. A word that goes through a link the line made before it is handed a second time written as
    where the link leads (line_links; `led_by` as for named_with_folders). A call of the hook reads each command
    line from each folder once, and names each file run the same way once. `every_form` reads each script as it
    stands as well as with its own place written out (CallReading.every_form): a judgement of what is sent asks
    for it. `own_only` leaves out the files a Python call imports: what is left is the code the line runs.
    `of_the_line` gives as well the code the line itself holds and hands words to (`python3 -c '...' a`,
    `node - a <<E`, `bash -c '...' _ a`), which only a reading of what those words come to asks for."""
    found = _ran_scripts(command, cwd, depth, fed_only, every_form, led_by, own_only, calls.current())
    return found if of_the_line else tuple(each for each in found if not each[0].of_the_line)


@functools.lru_cache(maxsize=None)
def _ran_scripts(command: str, cwd: str, depth: int, fed_only: bool, every_form: bool,
                 led_by: tuple[tuple[str, str], ...], own_only: bool, _judged: object) -> tuple[Ran, ...]:
    """ran_scripts_with_arguments, kept by one spelling of what was asked, however its caller wrote it. `_judged`
    is what calls.read reads beside the arguments: the line being judged."""
    written = spell_home(in_run_order(command))
    line, bodies = split_heredocs(written)
    steps = read_steps(line, written=written)
    found: list[Ran] = []
    if not fed_only and depth < NESTED:
        found += [(calls.Source("sh", code, (), None, True), here) for code, here in planted_lines(command, cwd)]
    standing = Standing(cwd, line=line)
    held = HeldValues(steps, written, bodies)
    links = line_links.LineLinks(led_by)
    gone_on = words_after_substitutions(steps, line)
    opened = iter(bodies)
    for index, (words, redirects, here_string, ended_by) in enumerate(steps):
        # each `<<` of the line opens the next heredoc's body
        given = [next(opened, ("", ""))[1] for operator, _ in redirects if operator == "<<"]
        given += [here_string] if here_string is not None else []
        held.begin(index)
        arguments = index in gone_on and words[:1] != [] and not words[0].startswith(("<", ">"))
        rest, lines, nested = program_words([] if arguments else words)
        places = standing.of_call(words)
        for code in [*lines, *map(shlex.join, nested)] if depth < NESTED else []:
            for here in places:
                found += ran_scripts_with_arguments(code, here, depth + 1, fed_only=fed_only, every_form=every_form,
                                                    led_by=links.made(), own_only=own_only, of_the_line=True)
        if rest and not standing.move(base_name(rest[0]), rest[1:]):
            fed = tuple(fed_files(steps, index, standing.here))
            made: list[tuple[str, str]] = []
            # a command line the line holds in a variable is a shell's line too, judged as one
            for code in calls.arguments.held_lines(held, words[:len(words) - len(rest)], rest) if depth < NESTED else []:
                found += [(calls.Source("sh", code, (), None, True), here) for here in places]
            handed_on = calls.arguments.handed_calls(held, index, words[:len(words) - len(rest)], rest)
            for typed in [each for made_call in handed_on for each in matched_calls(made_call, rest, places)]:
                tool = base_name(typed[0])
                for call, here in [(each, here) for here in places for each in links.calls(typed, here)]:
                    made += links_of(tool, call[1:], here, links.is_folder)
                    reading = calls.read(Call(tuple(call), here, fed))
                    # `fed_only` keeps the code a program reads from files: it is handed none by its words.
                    if not fed_only or (fed and calls.read(Call(tuple(call), here)).on_disk is None):
                        found += [(source, here) for source in (reading.every_form if every_form else reading.sources)]
                    if not fed_only:
                        # the module `-m` names is found as imports are, and is what the call runs
                        imported = [each for each in reading.imported
                                    if not own_only or calls.python_imports.runs_module(call, each.file)]
                        found += [(source, here) for source in (*imported, *reading.startup)]
                        found += [(source, here) for source in (*reading.option_code, *reading.stdin_code(given))]
                        for code in reading.handed_lines if depth < NESTED else ():
                            found += ran_scripts_with_arguments(code, here, depth + 1, every_form=every_form,
                                                                led_by=links.made(), own_only=own_only,
                                                                of_the_line=True)
                    if reading.on_disk is None and depth < NESTED and SHELL_CODE.fullmatch(tool):
                        codes = code_options.first_code(tool, call[1:])
                        for code in map(standing.handing, codes):
                            found += ran_scripts_with_arguments(code, here, depth + 1, fed_only=fed_only,
                                                                every_form=every_form, led_by=links.made(),
                                                                own_only=own_only, of_the_line=True)
            for place, target in made:
                links.add(place, target)
        held.read(index)
        unspell_sourced(held, rest, standing.here)
        if rest:
            held.called(index, rest[0])
        held.end(index)
        if ended_by == "(":
            standing.open(held.snapshot())
        elif ended_by == ")":
            carried = standing.close()
            if carried is not None:
                held.restore(carried)
    return distinct(found)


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
    standing = Standing(cwd, line=line)
    for index, (words, redirects, _, ended_by) in enumerate(steps):
        rest, lines, nested = program_words(words)
        for code in [*lines, *map(shlex.join, nested)] if depth < NESTED else []:
            found += read_or_run_paths(code, standing.here, depth + 1)
        found += [target for operator, target in redirects if operator == "<"]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            tool, here = os.path.basename(rest[0]), standing.here
            found.append(rest[0])
            fed = tuple(fed_files(steps, index, standing.here))
            if sources := calls.read(Call(tuple(rest), here, fed)).sources:
                # Each reading takes the same words of the line as its arguments: they are counted once.
                arguments = sources[0].arguments
                at = len(rest) - len(arguments) - 1
                handed = [rest[at]] if at > 0 else []
                found += [word for word in [*handed, *arguments] if os.path.isfile(os.path.join(here, word))]
            elif depth < NESTED and SHELL_CODE.fullmatch(tool):
                codes = code_options.first_code(os.path.basename(rest[0]), rest[1:])
                for code in codes:
                    found += read_or_run_paths(code, here, depth + 1)
            elif tool in registry.names_with("reads", copies=True):   # copy what files hold, print none of their names
                files = [word for word in rest[1:] if not word.startswith("-")]
                found += files if tool == "cat" else [] if makes_symbolic_links(tool, rest[1:]) else files[:-1]
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return tuple(found)


def write_targets(command: str, cwd: str, *, fresh_temporary: bool = False) -> list[Path]:
    """Paths a Bash command names as a place it writes (see named_with_folders; `fresh_temporary` is handed to it)."""
    return list(named_with_folders(command, cwd, fresh_temporary=fresh_temporary)[0])


# What the guard judges from: the whole of its settings folder, and a session's transcript (an order
# for a send is read from it). They change by the guard's tab (`owner_refusal`), a transcript never. An
# agent that could write them on its own would draw an area around what it wants to send, call a
# phrase fine to send, or make an order itself.
SETTINGS_WHY = "what the guard lets through is judged from it"
OPENINGS_NAME = "openings.txt"
ADDS_ONLY = "an agent only adds openings to it, with an Edit or a Write"
TRANSCRIPT_WHY = "an order for a send is judged from it"
COPIES_WHY = "a record that is lost is put back from it"
RENAMES_WHY = "the folder a running session works in is read from it"
INPUT_HISTORY = ("the history of what was typed to Claude Code",
                 "Claude Code alone writes it, and what changes in it is not looked at after a call")
OPENED_WHY = "a change of its mode counts, since a hook that may not run, or a mark that cannot be read, is as one removed"
UNREAD_LIST_WHY = ("the call takes away each file it packs and the list that names them cannot be read (the standard input, "
                   "a name the line does not spell, a file that is not there yet, or one with an option in it), so the "
                   "files it takes away are not known, and the settings and the transcripts may be among them: name the "
                   "files as words of the call, or pack them from a list that is already there")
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
    try:
        areas = load_areas() if marks else []
    except AreasBroken:     # a marked session mending areas.txt: no area holds another until it reads
        areas = []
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


STARTUP_WHY = ("the file a shell runs as it starts cannot be read, so what it writes, starts and sends cannot be told; "
               "the shell runs it whatever the rest of the line does")
CLONE_WHY = "the guard's clone is written only by the guard's own deployment (guard-update.sh)"
OWN_BOUNDARY_WHY = ("a session does not draw the boundary of the tier it works in: it is the operator's, or "
                    "another session's to write")


@functools.lru_cache(maxsize=None)
def deployed_clones(home: str) -> tuple[Path, ...]:
    """The clones of the guard this machine runs from: the folder over where the home's `~/.git-hooks/scripts`
    leads (the link the guard's bootstrap makes, as the deployment's `guard-update.sh` finds the clone).
    A worktree of the guard is a folder of its own and is not one of them."""
    try:
        return (Path(home, ".git-hooks/scripts").resolve(strict=True).parent,)
    except OSError:
        return ()


def in_guard_clone(path: Path) -> bool:
    """Whether a path is a deployed clone of the guard, or lies inside one, in whatever case and composition either
    is spelled (path_forms.holds): a question whose yes refuses. What lets a file pass as the guard's own
    (deployed_file, guard_source) is asked letter for letter."""
    path = real(path)
    return any(holds(clone, path) for clone in deployed_clones(str(Path.home())))


@functools.lru_cache(maxsize=None)
def deployed_file(path: Path) -> bool:
    """Whether a file is the guard's own as its deployment placed it: it lies in a deployed clone and holds
    what the clone's `refs/remotes/origin/develop` holds at the same path, as git reads both. So does a file the
    clone's HEAD holds while HEAD is in the history of origin/develop: a merge fetched (the startup check
    fetches) and not yet deployed (guard-update.sh) leaves the clone behind, and what it runs is still what
    origin/develop once held. A file changed by hand there, or one origin never held, is not.
    A call of the hook asks once a path: many readers ask, and no file changes while it is judged."""
    path = real(path)
    for clone in deployed_clones(str(Path.home())):
        if clone not in path.parents:
            continue
        relative = path.relative_to(clone).as_posix()
        return relative in held_as_origin(clone) or relative in held_as_head(clone)
    return False


calls.call_reading.is_deployed = deployed_file


@functools.lru_cache(maxsize=None)
def held_as_origin(clone: Path) -> frozenset[str]:
    """The files of a clone that hold what its `refs/remotes/origin/develop` holds. The clone is asked for all
    of them at once: a command may run many."""
    return held_as(clone, "refs/remotes/origin/develop")


@functools.lru_cache(maxsize=None)
def held_as_head(clone: Path) -> frozenset[str]:
    """The files of a clone that hold what its HEAD holds, while HEAD is in the history of origin/develop."""
    if clone_git_says(clone, "merge-base", "--is-ancestor", "HEAD", "refs/remotes/origin/develop") is None:
        return frozenset()
    return held_as(clone, "HEAD")


def held_as(clone: Path, commit: str) -> frozenset[str]:
    """The files of a clone's working tree that hold what `commit` holds at the same path."""
    listed = clone_git_says(clone, "ls-tree", "-r", "-z", commit) or ""
    placed = {name: entry.split()[2] for entry, _, name in (row.partition("\t") for row in listed.split("\0"))
              if entry.split()[1:2] == ["blob"]}
    # one path a line is what git takes: a name with a line break in it is left unheld
    there = [name for name in placed if "\n" not in name and os.path.isfile(clone / name)]
    held = clone_git_says(clone, "hash-object", "--stdin-paths", stdin="".join(f"{name}\n" for name in there))
    return frozenset(name for name, blob in zip(there, (held or "").split()) if placed[name] == blob)


def clone_git_says(clone: Path, *words: str, stdin: str | None = None) -> str | None:
    """What a git in a clone prints, or None when it does not end well."""
    done = judging_git.run(words, folder=clone, capture_output=True, text=True, input=stdin)
    return done.stdout if done.returncode == 0 else None


def deployed_program(source: calls.Source) -> bool:
    """Whether a file of code a command runs is one of the guard's own programs as the deployment placed it
    (deployed_file): what it writes as it runs is the guard's code at work, not the agent's writing. Code the
    command line writes into that file first is not, nor what is fed to a program on its standard input: a filter
    on the line may have changed it (`sed … | python3`)."""
    return source.file is not None and not source.written_by_command and not source.fed and deployed_file(source.file)


#: The variables that name a file a program appends its answer to (those of an Actions step, which
#: `.tooling/runners/same_tree.py` of the guard writes): a line that sets one writes that file.
OUTPUT_FILE_VARIABLES = frozenset({"GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY"})


#: The guard's own programs that only read the places their arguments name, by their path in the clone.
READS_ITS_ARGUMENTS = ("scanners/corpus/corpus-scan.py",)


def reads_its_arguments(source: calls.Source, command: str) -> bool:
    """Whether a file of code the line `command` runs is one of READS_ITS_ARGUMENTS as the deployment placed it
    (deployed_program). What such a program writes is its own tables, which the environment places: on a line
    that sets a variable it is not one."""
    return deployed_program(source) and any(
        real(source.file) == clone / name for clone in deployed_clones(str(Path.home())) for name in READS_ITS_ARGUMENTS
    ) and not given_variables.sets_one(command)


def deployed_name(script: str) -> str | None:
    """The path in its deployed clone of a file the deployment placed there (deployed_file), else None."""
    path = real(script)
    if not deployed_file(path):
        return None
    return next(path.relative_to(clone).as_posix() for clone in deployed_clones(str(Path.home()))
                if clone in path.parents)


def committed_script_named(source: calls.Source, names: tuple[str, ...]) -> bool:
    """Whether a file of code a command runs is one of `names` of an agent's tools as that agent committed it
    (agent_tooling), and one the guard's settings list (trusted_scripts): the agent commits to its own master, so
    its HEAD is no mark of the owner's hand. The same name changed since the commit, kept anywhere else, run with a
    variable given to it or with no line of the settings is not."""
    return source.file is not None and not source.written_by_command and source.file.name in names \
        and agent_tooling.is_committed_by_agent(source.file, source.text, guard_places.agents_folder()) \
        and trusted_scripts.is_listed(source.file, source.text)


def distribution_script(source: calls.Source) -> bool:
    """Whether a file of code a command runs is the distribution script (nested_claude.DISTRIBUTION_SCRIPT) as its
    agent committed it: the one script that writes Claude Code's settings for the operator, on the truths of its
    repository (distribution_refusal)."""
    return committed_script_named(source, (nested_claude.DISTRIBUTION_SCRIPT,))


def committed_settings_script(source: calls.Source) -> bool:
    """Whether a file of code a command runs is the distribution script or its test (nested_claude.DISTRIBUTION_SCRIPTS)
    as the agent committed it: the code that writes Claude Code's settings on purpose, which the settings guard does
    not read."""
    return committed_script_named(source, nested_claude.DISTRIBUTION_SCRIPTS)


def is_deployed_hook(path: str) -> bool:
    """Whether `path`, through the home folder and the links, is `area-guard.py` of a deployed clone that holds what
    origin/develop holds (deployed_file). Python code that runs that file with `may-read`, `may-write` or
    `reach` (code_writes.python) does not write it or what it asks about; code that runs another file or a hook changed by
    hand does."""
    found = real(path, str(Path.home()))
    return found.name == children.rules.GUARD_ENTRY and deployed_file(found)


def question_stands(reads: frozenset[str]) -> bool:
    """Whether the call being judged leaves a question to the hook as its code spells it
    (code_writes.python.question_stands), `reads` being the variables the hook's path is read from: none of them holds
    another file here, and nothing on the way to what asks changes what runs (hook_asked_as_it_is)."""
    judged = calls.line.current()
    if judged is None or any((held := os.environ.get(name)) is not None and not is_deployed_hook(held)
                             for name in reads):
        return False
    return bool(hook_asked_as_it_is(judged.command, judged.here, reads))


@functools.lru_cache(maxsize=None)
def hook_asked_as_it_is(command: str, cwd: str, reads: frozenset[str], depth: int = 0) -> bool | None:
    """Whether what a command line runs asks the hook with nothing on the way that changes what a run of the hook does:
    None where nothing read of it asks. On the way are the line, each file that starts what asks, and each file of code
    the line runs beside it (an import runs in the same process): none sets a variable of
    given_variables.changes_the_hook (an `env=` counts only in what asks or starts what asks), no folder a Python file
    of them is run from holds a file under the name of a standard module, and none is of a language other than the
    shell and Python. Read no deeper than NESTED."""
    if depth > NESTED:
        return None
    changes = functools.partial(given_variables.changes_the_hook, reads=reads)
    clean = not given_variables.sets_where(command, changes)
    asks = other = False
    below: list[bool | None] = []
    # the Python of the line, written into it or in a file (python_runs), and what the files it runs import
    pythons = {(code, here): read_from[0] if read_from and read_from[1] == code else None
               for code, _, here, read_from in python_runs(command, cwd)}
    for source, here in ran_scripts_with_arguments(command, cwd):
        if source.program.startswith("python"):
            pythons[source.text, here] = source.file
        elif SHELL_CODE.fullmatch(source.program):
            below.append(hook_asked_as_it_is(source.text, here, reads, depth + 1))
        else:
            other = True
    pythons = {key: file for key, file in pythons.items() if file is None or not is_deployed_hook(str(file))}
    asking = set()   # the Python that asks, or starts what asks
    for (code, here), file in pythons.items():
        import code_git   # only a call that runs Python
        own = code_writes.python.asks_the_hook(code)
        with code_git.starts_read(code, str(file) if file else None, here) as starts:
            inner = [*((line, here) for line in code_writes.python.commands_run(code)), *starts]
            started = [hook_asked_as_it_is(line, folder, reads, depth + 1) for line, folder in inner]
        asks = asks or own
        below += started
        if own or any(found is not None for found in started):
            asking.add((code, here))
    for found in below:
        if found is not None:
            asks, clean = True, clean and found
    if not asks:
        return None
    for (code, here), file in pythons.items():
        given = code_writes.python.environment_given(code, by_its_runs=(code, here) in asking)
        if given is None or any(map(changes, given)) \
                or holds_standard_name(real(file).parent if file else Path(here)):
            return False
    return clean and not other


code_writes.python.is_the_guard_hook = is_deployed_hook
code_writes.python.question_stands = question_stands


def kept(path: Path, transcript: str | None, marks: set[str] | None = None) -> tuple[str, str] | None:
    """(what a path is, why the agent may not write it), or None. `marks` = the areas the session
    has read inside, this call included (None: not known, and no grant applies)."""
    if in_guard_clone(path):
        return "the guard's clone", CLONE_WHY
    if (boundary := boundary_keys.boundary_file(path)) is not None:
        return boundary_refusal(boundary, marks)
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
        if holds_below(home, path) and TRANSCRIPT.fullmatch("/".join(path.parts[len(home.parts):])):
            return "a session's transcript", TRANSCRIPT_WHY
    if (table := guard_places.tab_bindings()) is not None and same_file(path, real(table)):
        return "the table of the tabs' conversations", TRANSCRIPT_WHY
    if (moves := guard_places.tier_moves()) is not None and same_file(path, real(moves)):
        return "the client's record of renamed folders", RENAMES_WHY
    if records.in_copies(path, {Path.home(), real(Path.home())}):
        return "a copy of the conversation records", COPIES_WHY
    if records.is_input_history(path, {Path.home(), real(Path.home())}):
        return INPUT_HISTORY
    # Last: an agent adds include lines itself, so one only ever holds a file that nothing else holds.
    if only_takes_openings(path):
        return f"a file openings.txt includes ({path.name})", f"{SETTINGS_WHY}, and {ADDS_ONLY}"
    return None


def boundary_refusal(file: Path, marks: set[str] | None, tool: str | None = None,
                     args: dict | None = None) -> tuple[str, str] | None:
    """(what, why) for a write of a tier's boundary.txt the session may not make, or None. `tool` and
    `args` are the call's when it is an Edit or a Write; else the write is a command's (boundary_keys)."""
    what = f"the boundary of a tier ({file})"
    if boundary_keys.works_in(file, work_folder()):
        return what, OWN_BOUNDARY_WHY
    try:
        corpus = corpus_module()
        boundaries, areas = corpus.tier_boundaries(), corpus.load_areas(AREAS)
    except Exception:  # noqa: BLE001 — a file that does not read is mended with the machine's key
        boundaries, areas = None, {}
    needed = boundary_keys.keys(file, tool, args or {}, boundaries, areas)
    if marks is not None and all(granted(key, marks) for key in needed):
        return None
    names = " and ".join(settings_name(key) or key.name for key in needed)
    return what, (f"{SETTINGS_WHY}: writing it takes the key of {names}, which agent-writes.txt does not hand "
                  f"this session")


def boundaries_touched(tool: str, args: dict, cwd: str, written: str, transcript: str | None) -> list[Path]:
    """The tiers' boundary.txt files a call writes, makes, removes or moves."""
    if guard_places.agents_folder() is None:
        return []
    if tool in WRITES:
        return boundary_keys.touched([Path(written)], [])
    if tool != "Bash":
        return []
    command = args.get("command", "")
    # what one of the guard's own programs writes as it runs is the guard at work; the files its words name are
    # judged below
    wrote, removed, _ = named_with_folders(command, cwd, deployed_code=False)
    by_argument, _ = script_argument_orders(command, cwd, transcript,
                                            refuses=lambda path: bool(boundary_keys.touched([path], [path])))
    wrote, removed = [*wrote, *by_argument], list(removed)
    by_git, gone_by_git = git_changed(command, cwd)
    wrote, removed = [*wrote, *by_git], [*removed, *gone_by_git]
    if takes_away_unknown(command, cwd):
        removed.append(guard_places.agents_folder())
    copies = [file for copy in copies_of(command, cwd) for file in boundary_keys.copied(*copy)]
    return list(dict.fromkeys([*boundary_keys.touched(wrote, removed), *copies]))


def takes_away_unknown(command: str, cwd: str) -> bool:
    """Whether Python code the command itself holds (`python3 -c`, a heredoc, a here-string) moves away or removes a
    path the code does not hold (`os.rename(os.environ["SRC"], dst)`): any tier's folder may be it, so it is judged
    as `mv` of the agents' folder is. A file of code is not asked: a stored program renames paths it takes in as it
    runs all the time (`os.replace(temporary, self.path)`), and the guard judges what it is handed by its words."""
    ran = ran_scripts_with_arguments(command, cwd)
    run_codes = {source.text for source, _ in ran}
    return any(code_writes.python.takes_away_where_unknown(code) for program, code, _ in handed_code(command, cwd)
               if code not in run_codes and calls.language_of(program) == "python")


def git_changed(command: str, cwd: str) -> tuple[list[Path], list[Path]]:
    """(the paths the git commands of a line write, the paths they remove) for the subcommands that
    name the files they change (boundary_keys.git_changes), each from the folder it runs in."""
    wrote: list[Path] = []
    removed: list[Path] = []
    for places, sub, rest, _ in send_places(command, cwd)[4]:
        by_git, gone_by_git = boundary_keys.git_changes(sub, rest)
        for place in places:
            wrote += [real(word, str(place)) for word in by_git]
            removed += [real(word, str(place)) for word in gone_by_git]
    return wrote, removed


def reads_file_puts(command: str, cwd: str) -> list[Path]:
    """The reads files a command puts in place without a write naming the path: a copy, move or link of
    a file of that name into a folder, and a git mv to that name."""
    wrote, _ = git_changed(command, cwd)
    copies = [file for destination, _, sources in copies_of(command, cwd)
              for file in boundary_keys.copied_named(destination, sources, READS_FILE)]
    return [*wrote, *copies]


#: The programs whose last operand is where they put the others.
COPIERS = frozenset({"cp", "mv", "rsync", "ditto", "install"}) | LINK_NAMES


def copies_of(command: str, cwd: str) -> list[tuple[Path, bool, list[Path]]]:
    """(destination, whether folders are copied whole, sources) of each command of a line that copies,
    moves or links files."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    standing = Standing(cwd, line=line)
    found = []
    for words, _, _, ended_by in read_steps(line, written=written):
        head = program_words(words)[0]
        tool = os.path.basename(head[0]) if head else ""
        if head and not standing.move(tool, head[1:]) and tool in COPIERS:
            operands = [real(word, standing.here) for word in head[1:] if not word.startswith("-")]
            if len(operands) > 1:
                whole = tool in ("mv", "ditto") or _copy_recursive(tool, head[1:])
                found.append((operands[-1], whole, operands[:-1]))
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return found


def boundary_text_refusal(file: Path, tool: str, args: dict, areas) -> str | None:
    """Why a marked session may not leave this text in a tier's boundary.txt that lies where it may not
    write, or None. Its key lets it declare the boundary, not carry text there: every line is one that
    is read, none holds a comment, and the whole is scanned as what goes into a handoff folder is."""
    after = boundary_keys.text_after(file, tool, args)
    if after is None:
        return "what the file would hold afterwards is not told before the call runs"
    if any(tier_lines.has_comment(line) for line in after.splitlines()):
        return "it holds a comment, and a comment is free text: write the lines of the boundary alone"
    try:
        unread = corpus_module().unread_in(file, after.splitlines())
    except ValueError as error:
        return f"what of it would be read cannot be told ({error})"
    if unread:
        return f"a line of it would not be read: {unread[0].removeprefix(f'{file}: ')}"
    if not area_roles.innermost(file.parent, areas):
        return "its tier lies in no area, so the text cannot be scanned for copies of private documents"
    return handoff_refusal(file.parent, [(file.parent, after)], areas)


def changed_boundaries(command: str, cwd: str, boundaries: list[Path]) -> set[Path]:
    """The paths a command names in order to change a boundary.txt: the files it writes or removes, and
    the folders holding one that it removes or moves. Naming them so reads nothing inside the boundary."""
    if not boundaries:
        return set()
    wrote, removed = named(command, cwd)
    files = {real(file) for file in boundaries}
    # Letter for letter: what is taken out of the reading is not widened by a spelling in doubt.
    return {real(path) for path in [*wrote, *removed] if real(path) in files} \
        | {real(path) for path in removed if any(holds_as_written(real(path), file) for file in files)}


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


def unread_addition(path: Path, tool: str, args: dict) -> str | None:
    """Why a line an Edit or a Write adds to orders.txt, openings.txt or a file openings.txt includes
    would not be read (order.line_fault), or None. Such a line is not added as an opening: the change
    is the guard's tab's to make."""
    try:
        before = path.read_text(encoding="utf-8") if path.exists() else ""
    except (OSError, UnicodeDecodeError):
        return None     # adds_openings and adds_relay_lines refuse a file they cannot read
    after = orders_edit.text_after(tool, args, before)
    for line in orders_edit.added_lines(before, after) if after is not None else []:
        if why := order_module().line_fault(line):
            return f"the added line {line.strip()[:80]!r} would not be read: it {why}"
    return None


def holds_transcripts(path: Path, reach: str) -> bool:
    """Whether an order that takes `path` away, replaces it or fills it (FolderOrder) touches the
    transcripts: the folder of transcripts (`~/.claude*/projects`, a folder in it, but for a
    project's `memory`), and as far as `reach` goes the config folder (`~/.claude-work`) and the
    home with every folder above it, which hold them too. So do the copies of the transcripts
    (records.in_copies), and, for an order that reaches above the home, the folders above those."""
    homes = {Path.home(), real(Path.home())}
    if records.in_copies(path, homes) or (reach == ABOVE_HOME and records.holds_copies(path, homes)):
        return True
    for home in homes:
        if holds(path, home):
            if reach == ABOVE_HOME:
                return True
            continue
        if not holds_below(home, path):
            continue
        parts, names = path.parts[len(home.parts):], compared_names(path)[len(home.parts):]
        if not names[0].startswith(".claude"):
            continue
        if len(parts) == 1:
            if reach != RECORDS and not path_checks.is_file(path, untold=False):
                return True
        elif names[1] == "projects" and parts[3:4] != ("memory",) \
                and (len(parts) == 2 or not path_checks.is_file(path, untold=False)):
            return True
    return False


def script_argument_orders(command: str, cwd: str, transcript: str | None, marks: set[str] | None = None,
                           depth: int = 0, *, refuses: Callable[[Path], bool] | None = None,
                           deployed_code: bool = True, plain_guesses: bool = True, fresh_temporary: bool = False,
                           printed_paths: bool = True, removals: bool = True,
                           put: bool = False, taken: list[Path] | None = None,
                           may_take: list[Path] | None = None,
                           words_of: Callable[[str], str] | None = None,
                           operands: bool = True) -> tuple[list[Path], list[FolderOrder]]:
    """(the paths, the orders on a folder) a file of code the command runs writes where its arguments say,
    when one of the words handed to it names what the agent may not write: a thing `kept` judges, or
    the folder of transcripts or one in it (`holds_transcripts`). A script that takes the path from its
    arguments is read again with them in place (calls.arguments): a Python file by `sys.argv`, a shell
    script by `$1`, `$@`, a loop over them, a `shift` and a default, and what it runs in turn by the words
    it hands on. A script that uses its words where the text does not say, and writes, writes every one;
    so does the code of another interpreter that uses its arguments and spells a call that writes. A
    command that hands no such word is read as it always was. `refuses` (a path -> bool) names more
    places a word may name to have the script read so: where a session that has read inside an area
    may not write. A program that only reads the places its arguments name (reads_its_arguments), run
    by the line itself, is not asked about those. With `deployed_code` False, one of the guard's own programs as its deployment placed
    it (deployed_program) is not read; with `plain_guesses` False, the guess that a script writes every
    word takes only a word that holds a `/` or names something there now, not a number or an option;
    `fresh_temporary`, `printed_paths` and `put` are handed to named_with_folders; with `put`, only what is
    known to be written is given, so no word is guessed at for code of another interpreter or for a shell
    script whose use of its words cannot be read. With `removals` False, what a script removes or moves away
    is left out of the paths. A `taken` list is given what a script removes or moves away, the words of a shell
    script that removes something and whose use of them cannot be read included. A `may_take` list is given
    the words code of another interpreter writes, whose removals are not read. Without `operands`
    (named_with_folders'), a word Python code hands to a command it runs is left to the reading of that command
    line: for the keys, which a command is handed to sign in with (`ssh -i`).

    The code the line itself holds and hands words to (`python3 -c '...' a`, `perl -e '...' a`, `node - a <<E`,
    `bash -c '...' _ a`) is read here as a file of code is."""
    paths: list[Path] = []
    orders: list[FolderOrder] = []

    def spelled(word: str, here: str) -> tuple[Path, Path]:
        target = os.path.join(here, os.path.expanduser(word))
        return real(target), Path(os.path.normpath(target))

    def guarded(word: str, here: str, clone_counts: bool, only_read: bool) -> bool:
        resolved, written = spelled(word, here)
        what = kept(resolved, transcript, marks)
        return bool((what and (clone_counts or what[1] != CLONE_WHY)) or holds_transcripts(resolved, RECORDS)
                    or holds_transcripts(written, RECORDS)
                    or (refuses is not None and not only_read and refuses(resolved)))

    def writes_all(words: tuple[str, ...], here: str) -> None:
        for word in calls.arguments.candidates(words):
            resolved, written = spelled(word, here)
            if not plain_guesses and "/" not in word and not os.path.lexists(written):
                continue
            paths.append(resolved)
            orders.append(FolderOrder(resolved, written, RECORDS))

    def filled_in(word: str, here: str) -> list[str]:
        """What the shell hands a program for an argument word: `$PWD` written out, a glob as the files it matches."""
        word = line_links.PWD.sub(lambda _: here, word)
        return first_matches(os.path.join(here, word), GLOB_MATCHES) or [word]

    for source, here in ran_scripts_with_arguments(command, cwd, of_the_line=True):
        if words_of:
            source = dataclasses.replace(source, arguments=tuple(map(words_of, source.arguments)))
        source = dataclasses.replace(source, arguments=tuple(
            each for word in source.arguments for each in filled_in(word, here)))
        words = source.arguments
        # What one of the guard's own programs writes in its clone is the guard at work (clone_writes_by_line):
        # a word naming the clone does not have such a program read again with its words.
        own = deployed_program(source)
        if own and not deployed_code:
            continue
        only_read = own and depth == 0 and reads_its_arguments(source, command)
        if not any(guarded(word, here, not own, only_read) for word in calls.arguments.candidates(words)):
            continue
        if SHELL_CODE.fullmatch(source.program):
            texts, unreadable = script_variants(source)
            wrote = took = False
            for text in texts:
                written, removed, folders = named_with_folders(text, here, deployed_code=deployed_code,
                                                               fresh_temporary=fresh_temporary,
                                                               printed_paths=printed_paths, put=put)
                paths += [*written, *(removed if removals else ())]
                orders += folders
                wrote = wrote or bool(written or removed or folders)
                took = took or bool(removed)
                if taken is not None:
                    taken += removed
                if depth < NESTED:
                    inner_paths, inner_orders = script_argument_orders(
                        text, here, transcript, marks, depth + 1, refuses=refuses, deployed_code=deployed_code,
                        plain_guesses=plain_guesses, fresh_temporary=fresh_temporary, printed_paths=printed_paths,
                        removals=removals, put=put, taken=taken, may_take=may_take,
                        operands=operands)
                    paths += inner_paths
                    orders += inner_orders
            if unreadable and wrote and not put:
                writes_all(words, here)
                if taken is not None and took:
                    taken += [spelled(word, here)[0] for word in calls.arguments.candidates(words)]
        elif source.program.startswith("python"):
            if put:
                names = no_put.python_writes(
                    code_writes.python.with_arguments(source.text, list(words)),
                    lambda part: code_paths(part, here, relative=False, known_writes=part, printed_paths=False))
            else:
                names = code_paths(calls.arguments.python_written(source, operands=operands),
                                   here, printed_paths=printed_paths)
            for name in names:
                resolved, written = spelled(name, here)
                paths.append(resolved)
                orders.append(FolderOrder(resolved, written, RECORDS))
            if taken is not None:
                code = code_writes.python.with_arguments(source.text, list(words))
                taken += [spelled(name, here)[0] for name in code_paths(
                    code_writes.python.taken_away_code(code), here, printed_paths=printed_paths)]
            for line in calls.arguments.python_runs(source):
                written, removed, folders = named_with_folders(line, here, deployed_code=deployed_code,
                                                               fresh_temporary=fresh_temporary,
                                                               printed_paths=printed_paths, put=put)
                paths += [*written, *(removed if removals else ())]
                orders += folders
                if taken is not None:
                    taken += removed
        elif not put and calls.arguments.writes_where_told(source):
            writes_all(words, here)
            if may_take is not None:
                may_take += [spelled(word, here)[0] for word in calls.arguments.candidates(words)]
    return paths, orders


def clone_writes_by_line(command: str, cwd: str, transcript: str | None, marks: set[str] | None) -> set[Path]:
    """The paths of a deployed clone of the guard a Bash command writes or removes by its own words, the code
    written into the line and the files of code it runs included, but for the guard's own programs as the
    deployment placed them (deployed_program): what one of them writes as it runs is the guard at work. With
    them every place the command changes the mode of by those words, in a clone or not.
    A plain word handed to a script whose use of its words cannot be read (`306`, `--squash`) is a guess at
    a file of the folder the command stands in, and is not counted here; a name holding a variable set to
    `$(mktemp ...)` is a new temporary place (`2> "$tmp"` after `tmp=$(mktemp)`), unless the command
    names TMPDIR. Any other value the command does not show is read from where the command stands."""
    fresh = not re.search(r"\bTMPDIR\b", command)
    written, removed, orders = named_with_folders(command, cwd, deployed_code=False, fresh_temporary=fresh)
    script_paths, script_orders = script_argument_orders(command, cwd, transcript, marks, deployed_code=False,
                                                         plain_guesses=False, fresh_temporary=fresh)
    return {path for path in [*written, *removed, *script_paths] if in_guard_clone(path)} \
        | {order.resolved for order in [*orders, *script_orders] if order.reach in MODE_REACHES}


def mode_change_refusal(order: FolderOrder, transcript: str | None,
                        marks: set[str] | None) -> tuple[str, str] | None:
    """What a change of mode, flags or owner reaches that the agent may not change (and why), or None: a place
    `kept` judges, the installed hooks, the guard's marks and word tables, and, for a change that goes on into
    folders, a folder holding one of these, a deployed clone or the guard's settings."""
    own = (Path.home() / ".git-hooks", STATE, guard_places.word_tables_folder())
    places = [*(Path(os.path.abspath(place)) for place in own), *map(real, own)]
    for path in (order.resolved, order.spelled):
        if what := kept(path, transcript, marks):
            return what
        if any(holds(place, path) for place in places):
            return "a place the guard runs from", OPENED_WHY
        if order.reach in (MODE_BELOW, MODE_FOUND) and any(
                holds(path, place) for place in [*places, *deployed_clones(str(Path.home())), real(CONFIG)]):
            return "a folder holding a place the guard runs from", OPENED_WHY
    return None


def kept_by(command: str, cwd: str, transcript: str | None,
            marks: set[str] | None = None) -> tuple[str, str] | None:
    """What a Bash command writes or removes that the agent may not (and why), or None. Removing
    a setting counts: with no destinations.txt a destination held to an order is undeclared, and
    with no areas.txt nothing is an area. So does taking away, replacing or filling the folder of
    transcripts, or one that holds it, as writing a transcript does (each path is judged as it is
    written and as its links lead), and a copy into a config folder that may bring a history of what was typed. A path of the guard's clone counts only when the line writes it
    (clone_writes_by_line), not when only a program of the guard's own does as it runs."""
    written, removed, orders = named_with_folders(command, cwd)
    # a name under a folder `$(mktemp ...)` makes lies where that folder does: judged there too
    under_new = named_with_folders(command, cwd, fresh_temporary=not re.search(r"\bTMPDIR\b", command))
    script_paths, script_orders = script_argument_orders(command, cwd, transcript, marks)
    opened: list[FolderOrder] = []
    for order in [*orders, *script_orders]:
        if order.reach in MODE_REACHES:
            opened.append(order)
        elif holds_transcripts(order.resolved, order.reach) or holds_transcripts(order.spelled, order.reach):
            return "the folder holding a session's transcripts", TRANSCRIPT_WHY
        elif any(records.may_be_input_history(arrival.place, {Path.home(), real(Path.home())})
                 for arrival in order.arrivals):
            return INPUT_HISTORY
    by_line: set[Path] | None = None
    for order in opened:
        if what := mode_change_refusal(order, transcript, marks):
            by_line = clone_writes_by_line(command, cwd, transcript, marks) if by_line is None else by_line
            if order.resolved in by_line:
                return f"{what[0]} ({order.spelled})", what[1]
    for path in distinct([*written, *removed, *under_new[0], *under_new[1], *script_paths]):
        if what := kept(path, transcript, marks):
            if what[1].endswith(ADDS_ONLY) and search_call.searches_only(command):
                continue
            if what[1] == CLONE_WHY:
                by_line = clone_writes_by_line(command, cwd, transcript, marks) if by_line is None else by_line
                if path not in by_line:
                    continue
                # the path as counted: a name the line does not tell (`$MASTER`) shows standing in the clone
                return f"{what[0]} ({path})", what[1]
            # a tier's boundary.txt that only the code of one of the guard's own programs names is the guard at
            # work, as in boundaries_touched: it counts where the line or the words of a program name it
            if boundary_keys.boundary_file(path) is not None and path not in script_paths \
                    and not any(path in named for named in named_with_folders(command, cwd, deployed_code=False)[:2]):
                continue
            return what
    # A folder written as itself takes a file under a name the command does not say (`curl -OJ`), so
    # the folder of a setting only the operator writes is that setting's to keep.
    operator_folders = {real(guard_places.setting(name)).parent for name in OPERATOR_ONLY}
    moves = guard_places.tier_moves()
    for path in written:
        if path in operator_folders:
            return (f"the folder of a setting only the operator writes ({path})",
                    f"{SETTINGS_WHY}; a file written into it under a name not known may be that setting")
        if moves is not None and same_file(path, real(moves).parent) \
                and may_be_put_at(path, command, cwd, transcript, marks):
            return (f"the folder of the client's record of renamed folders ({path})",
                    f"{RENAMES_WHY}; a file written into it under a name not known may be that record")
    for path in removed:
        if path in real(CONFIG).parents or path in CONFIG.parents:
            return "the folder holding the guard's settings", SETTINGS_WHY
        if holds_openings(path):
            return "a folder holding openings of relayed messages", f"{SETTINGS_WHY}, and {ADDS_ONLY}"
        if moves is not None and path in real(moves).parents:
            return "the folder holding the client's record of renamed folders", RENAMES_WHY
    if (unread := unread_removal_lists(command, cwd)) is not None:
        return f"a list of files an archive takes away ({unread})", UNREAD_LIST_WHY
    if (handed := operator_file_handed(command, cwd)) is not None:
        return (f"the guard's settings ({handed.name})",
                f"{SETTINGS_WHY}; only the operator writes it, and a program the guard does not know may write a "
                f"file it is handed")
    return None


#: Python that fills a folder it is handed under names the code does not say, or puts a link there: the reading of
#: known writes does not hold these.
FILLS_A_FOLDER = re.compile(r"\b(?:extract|extractall|unpack_archive|copy_into|move_into)\b"
                            r"|\b(?:symlink|symlink_to|hardlink_to)\b|\bos\.link\b")


def may_be_put_at(path: Path, command: str, cwd: str, transcript: str | None, marks: set[str] | None) -> bool:
    """Whether a command that names the folder `path` may put something at it, and not only read it or copy out of
    it. Asked of the shell's words and of Python code by what they are known to put where (the reading of no_put):
    the source of a copy or a move, and a name only read or handed to a call not known, are no destination. Code of
    another interpreter, and Python that fills a folder (FILLS_A_FOLDER), is not read that finely, so the folder it
    names stays one it may write."""
    if any(calls.language_of(program) != "python" or FILLS_A_FOLDER.search(code)
           for program, code, _ in handed_code_within(command, cwd)):
        return True
    return path in named_with_folders(command, cwd, put=True)[0] \
        or path in script_argument_orders(command, cwd, transcript, marks, put=True)[0]


def operator_only(path: Path) -> bool:
    """Whether a path is a setting only the operator writes (OPERATOR_ONLY), under any spelling."""
    name = settings_name(path)
    return bool(name) and name.split(os.sep)[0] in {n.casefold() for n in OPERATOR_ONLY}


#: What takes the output of a command of a line somewhere: a pipe, a redirect, a substitution.
CARRIES_OUTPUT = re.compile(r"(?<!\|)\|(?!\|)|>|<\(|\$\(|`")


#: The last word of the command before, which any command hands to the next (`echo x; rm $_`).
LAST_WORD = re.compile(r"\$(?:_(?!\w)|\{_\W)")


def only_shows_words(words: list[str], line: str) -> bool:
    """Whether a command of the line as it is typed only puts its words on the screen: an `echo` or a `printf`
    (carried_text) on a line that sends no output anywhere. What a line inside another prints may be read there."""
    return words[:1] in (["echo"], ["printf"]) and carried_text.carries_text(words) and not CARRIES_OUTPUT.search(line)


def operator_file_handed(command: str, cwd: str, depth: int = 0, *, handed_on: bool = False) -> Path | None:
    """A file only the operator writes that a command line hands as a word (alone, or after an option's
    `=`) to a program that may write it -- one that does not only read what it is handed, no copy, and no file of
    code the guard reads, which is read again with the words in place (script_argument_orders) -- wherever it
    runs: a command line handed on, a shell's `-c` string, a heredoc fed to a shell. None when there is
    none. A file fed on the standard input (`< orders.txt`) is read, not handed. Where a word of the line as it is typed
    is the last one of the command before (`$_`: `handed_on` for the lines inside it), a program that only reads or
    shows the file hands it on."""
    handed_on = handed_on or bool(LAST_WORD.search(command))
    written = spell_home(in_run_order(command))
    line, fed = split_heredocs(written)
    steps = read_steps(line, written=written)
    standing = Standing(cwd, line=line)
    inner: list[tuple[str, str]] = [(body, standing.here) for program, body in fed if SHELL_CODE.fullmatch(program)]
    for words, _, _, ended_by in steps:
        head, lines, nested = program_words(words)
        inner += [(code, standing.here) for code in [*lines, *map(shlex.join, nested)]]
        tool = os.path.basename(head[0]) if head else ""
        if head and not standing.move(tool, head[1:]):
            if SHELL_CODE.fullmatch(tool):
                inner += [(code, standing.here) for code in code_options.first_code(tool, head[1:])]
            # A file of code the guard reads is read again with its words in place (script_argument_orders).
            # A program that only reads the files it is handed, or names them, may be handed a file only the operator
            # writes; a copy's file is judged as its destination or its source (named).
            reads_only = registry.names_with("reads", only=True) | registry.names_with("writes", operand="last", remote=None)
            shows = tool in reads_only or not depth and only_shows_words(head, line)
            if (handed_on or not shows) \
                    and calls.read(Call(tuple(head), standing.here)).on_disk is None:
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
        if (found := operator_file_handed(code, here, depth + 1, handed_on=handed_on)) is not None:
            return found
    return None


#: The programs the names a walk writes out may be piped to and still only be shown: each passes on or
#: counts the lines it is handed. The options listed make one read what those lines name, or write them
#: to a file. Adding a program, or taking an option out, lets the names of word tables go further without
#: their words being counted as read: it loosens the guard.
NAME_SINKS: dict[str, tuple[str, ...]] = {
    "head": (),
    "tail": (),
    "wc": ("--files0-from",),
    "uniq": (),         # it writes its second operand: none is let through
    "sort": ("-o", "--output", "--files0-from", "--compress-program"),
    "grep": ("-r", "-R", "-d", "--recursive", "--dereference-recursive", "--directories"),
}
#: The options with which a walking program writes the names into a file.
NAMES_TO_FILE: dict[str, tuple[str, ...]] = {**dict.fromkeys(FIND_NAMES, ("-fprint", "-fls")), "tree": ("-o",)}
#: Redirections that put nothing anywhere: into /dev/null, or one stream into another.
NOWHERE = re.compile(r"(?:[0-9]|&)?>>?\s*/dev/null(?![\w/.])|[0-9]?>&[0-9-](?![\w/.])")
#: Words that run or gather the commands after them, beside KEYWORDS.
GATHERS = frozenset({"for", "case", "select", "function", "coproc", "exec", "source", "."})


def _gives(word: str, option: str) -> bool:
    """Whether a word gives an option: a long one, spelled out or cut short, or a letter in a bundle."""
    if option.startswith("--") or len(option) > 2:
        head = word.split("=", 1)[0]
        return word.startswith(option) or (len(head) > 2 and head.startswith("--") and option.startswith(head))
    return word.startswith("-") and not word.startswith("--") and option[1] in word[1:]


def passes_names(words: list[str]) -> bool:
    """Whether a command a listing is piped into (its `words`) only passes the names on: a program of
    NAME_SINKS, called so as to open none of them and write none to a file."""
    if not words or (sink := words[0]) not in NAME_SINKS \
            or any(_gives(w, option) for w in words[1:] for option in NAME_SINKS[sink]):
        return False
    return not (sink == "uniq" and any(not w.startswith("-") for w in words[1:]))


def names_only_shown(command: str) -> bool:
    """Whether what a command line's walks write out can only be seen: nothing on the line puts output
    into a file or takes it into the line (a redirection, a substitution, a heredoc), groups or loops
    commands, or hands one on (`eval`, a shell, a program run by its path or by another program), and every
    pipe leads to a program of NAME_SINKS. Anything else, and a line that cannot be split, is False."""
    text = NOWHERE.sub(" ", spell_home(command))
    if any(mark in text for mark in (">", "<<", "<(", "$(", "`")):
        return False
    try:
        steps = split_steps(text)
    except ValueError:
        return False
    piped = False
    for words, _, _, ended_by in steps:
        words = list(itertools.dropwhile(ASSIGNMENT.fullmatch, words))
        if ended_by not in ("", ";", "&&", "||", "&", "|", "|&"):
            return False
        if words:
            rest, lines, _ = program_words(words)
            name = rest[0] if rest else words[0]
            # A program standing before another (`nohup`, `script`) may write what that one says to a file.
            if lines or name != words[0] or name in KEYWORDS | GATHERS or "/" in name \
                    or SHELL_CODE.fullmatch(name) \
                    or any(word.startswith(option) for word in words[1:] for option in NAMES_TO_FILE.get(name, ())):
                return False
            if piped and not passes_names(words):
                return False
        piped = ended_by in ("|", "|&")
    return True


def bash_marks(command: str, cwd: str, areas) -> list[Path]:
    """What a Bash command reads from: its folder always, the area paths it names unless
    it only checks them, only moves them within their areas (moves_within_areas) or only asks where
    their boundary lies (boundary_questions), the files the
    globs of its Python code match (walked_reads), and each folder it reads every file under -- a
    recursive read, a walk of its Python code, what a glob that matches too much to look at reads
    under (overflowing_globs) -- with the roots of the areas inside it."""
    only_written = path_only(command) or moves_within_areas(command, cwd, areas)
    named = [] if only_written else mentioned_paths(command, areas, cwd)
    walked = walked_reads(command, cwd)
    # What a question about a boundary names is no read, by its words or as a folder its program's code walks.
    asked = boundary_questions.asked_places(command, cwd, deployed_name) if named or walked.folders else set()
    named = [path for path in named if str(path) not in asked]
    also = [*(each for each in walked.folders if str(each[0]) not in asked), *overflowing_globs(command, cwd)]
    under = [*recursive_reads(command, cwd, listings=True), *also]
    # Without the walks that only write out names, where nothing but the screen can take those names.
    read = [*recursive_reads(command, cwd), *also] if names_only_shown(command) else under
    return [*named, real(cwd), *walked.files, *(folder for folder, _ in under),
            *roots_under(under, areas, read=read)]


# The program table says which programs read the contents of every file under the folders they are given
# (`walks`), and the options of each that take the next word as their value: that word is no folder to
# read. A program that lists names only (`ls -R`, `tree`, `du`, a `find` that runs nothing) reads no contents.


def _grep_recursive(words: list[str]) -> bool:
    for at, word in enumerate(words):
        if word in ("--recursive", "--dereference-recursive", "--directories=recurse", "--recurse"):
            return True
        if word in ("-d", "--directories") and at + 1 < len(words) and words[at + 1] == "recurse":
            return True
        if re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*", word):
            return True
    return False


#: The options with which a copying program goes down into folders, where its table names none of its
#: own (`recursive_options`): a letter, alone or in a bundle, or a long option.
RECURSIVE_OPTIONS = frozenset({"r", "R", "a", "--recursive", "--archive"})


def _copy_recursive(tool: str, words: list[str]) -> bool:
    """Whether a copying or packing program, called so, reads every file under the folders it is given:
    one with a mode that packs (tar), in that mode; one that always goes down (`every_copy`); any other,
    with an option that says so."""
    if registry.words_of(tool, "archive", "write_modes"):
        return archive_use(tool, words).mode == "write"
    if tool in registry.names_with("walks", every_copy=True):
        return True
    return _has_option(words, registry.words_of(tool, "walks", "recursive_options") or RECURSIVE_OPTIONS)


def _has_option(words: list[str], marks: set[str] | frozenset[str]) -> bool:
    """Whether one of `marks` stands among the words: a letter, alone or in a bundle, or a long option."""
    return any(w in marks or (re.fullmatch(r"-[A-Za-z]+", w) is not None and not marks.isdisjoint(w[1:]))
               for w in words)


def _follows_links(tool: str, args: list[str]) -> bool:
    """Whether a walking program, called so, reads what the symlinks below its folders lead to: with an
    option that says so (`follow_options`), or always (`follows`) but with one that keeps them as links
    (`keep_options`)."""
    if tool in registry.names_with("walks", follows=True):
        return not _has_option(args, registry.words_of(tool, "walks", "keep_options"))
    if registry.words_of(tool, "archive", "write_modes") and args and not args[0].startswith("-"):
        args = [f"-{args[0]}", *args[1:]]       # tar's letters stand in its first word without a dash
    return _has_option(args, registry.words_of(tool, "walks", "follow_options"))


def _one_level(args: list[str], options: set[str]) -> bool:
    """Whether one of `options` holds a walk to one level: `-maxdepth 1`, `-d0`, `--max-depth=1`."""
    given = []
    for at, word in enumerate(args):
        for option in options:
            if word == option:
                given += args[at + 1:at + 2]
            elif word.startswith(f"{option}="):
                given.append(word[len(option) + 1:])
            elif len(option) == 2 and word.startswith(option):
                given.append(word[2:])
    return any(depth.isdigit() and int(depth) <= 1 for depth in given)


def _listed(tool: str, args: list[str]) -> list[str] | None:
    """The folders whose names a listing program writes out below their first level (a `[[walks]]` of
    `recursive_when = "names"`), or None when, called so, it writes one level or totals only: `ls`
    without -R, `tree -L 1`, `du -s`. A name below the first level may be one of an area's."""
    needed = registry.words_of(tool, "walks", "recursive_options")
    if (needed and not _has_option(args, needed)) \
            or _has_option(args, registry.words_of(tool, "walks", "total_options")) \
            or _one_level(args, registry.words_of(tool, "walks", "depth_options")):
        return None
    return _operands(args, registry.words_of(tool, "walks", "options_with_value"))


#: Heads an excluded entry that is the path of one folder, not a name: no word of a command holds a NUL,
#: so a path written to `grep --exclude-dir`, which matches names alone, keeps nothing out.
PRUNED_PATH = "\0"
#: The options find takes before its starting points.
FIND_OPTIONS = re.compile(r"-[EHLPXdsx]+|-O\d?")
#: The tests of find that pick a file by its name, and those that pick it by the path find spells.
FIND_NAME_TESTS = frozenset({"-name", "-iname"})
FIND_PATH_TESTS = frozenset({"-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex"})
#: The other primaries of find that take the next word as their value (`-newerXY` besides).
FIND_VALUED = frozenset({
    "-amin", "-atime", "-cmin", "-context", "-ctime", "-flags", "-fls", "-fprint", "-fprint0", "-fstype",
    "-gid", "-group", "-ilname", "-inum", "-links", "-lname", "-maxdepth", "-mindepth", "-mmin", "-mtime",
    "-anewer", "-cnewer", "-perm", "-printf", "-regextype", "-samefile", "-size", "-type", "-uid", "-used",
    "-user", "-xtype",
})


def _find_parts(args: list[str]) -> tuple[list[str], list[list[tuple]]]:
    """(the folders a find starts at, its expression as `-o` branches): each branch the terms it joins,
    a term being (primary, its value), ("!", term) or ("(", branches)."""
    words = list(itertools.dropwhile(FIND_OPTIONS.fullmatch, args))
    starts = list(itertools.takewhile(lambda w: not w.startswith(("-", "(", "!")), words))
    words, at = words[len(starts):], 0

    def branches() -> list[list[tuple]]:
        nonlocal at
        found: list[list[tuple]] = [[]]
        while at < len(words) and words[at] != ")":
            if words[at] in ("-o", "-or", ","):
                found.append([])
                at += 1
            elif words[at] in ("-a", "-and"):
                at += 1
            else:
                found[-1].append(term())
        return found

    def term() -> tuple:
        nonlocal at
        word = words[at]
        at += 1
        if word in ("!", "-not"):
            return ("!", term() if at < len(words) else None)
        if word == "(":
            inner = branches()
            at += 1
            return ("(", inner)
        if word in find_runs():
            while at < len(words) and words[at] not in (";", "+"):
                at += 1
            at += 1
            return (word, None)
        if word in FIND_NAME_TESTS | FIND_PATH_TESTS | FIND_VALUED or word.startswith("-newer"):
            at += 1
            return (word, words[at - 1] if at <= len(words) else "")
        return (word, None)

    expression = branches()
    while at < len(words):      # a `)` that closes nothing: the words after it are read on
        at += 1
        expression += branches()
    return starts, expression


def _find_words(args: list[str], steps: list, index: int) -> tuple[list[str], int]:
    """(the words of the find at `steps[index]`, the step it ends in): the split into steps takes the
    `\\(` and `\\)` of an expression for a subshell, so they are put back. A `)` that closes none of
    them ends the command."""
    words, opened = list(args), 0
    while index + 1 < len(steps):
        mark = steps[index][3]
        if mark == "(":
            opened += 1
        elif mark == ")" and opened:
            opened -= 1
        else:
            break
        index += 1
        words += [mark, *steps[index][0]]
    return words, index


def _terms(branches: list[list[tuple]]) -> Iterator[tuple]:
    for term in itertools.chain.from_iterable(branches):
        yield term
        if term[0] == "(":
            yield from _terms(term[1])
        elif term[0] == "!" and term[1]:
            yield from _terms([[term[1]]])


def _spells(pattern: str, wildcards: str) -> bool:
    """Whether a name pattern holds a letter of a name, beside its brackets and `wildcards`."""
    return any(c not in wildcards for c in re.sub(r"\[[^\]]*\]", "", pattern))


def _picks_by_name(term: tuple) -> bool:
    kind, value = term
    if kind == "(":
        return _narrowed(value)
    if kind in FIND_NAME_TESTS:
        return _spells(value, "*?.")
    if kind in FIND_PATH_TESTS:
        # The name itself must be spelled: `*/state/*` picks every name under a folder.
        return _spells(value.rsplit("/", 1)[-1], "*?.+|(){}^$\\" if kind.endswith("regex") else "*?.")
    return False


def _narrowed(branches: list[list[tuple]]) -> bool:
    """Whether a find writes out only names the command spelled a pattern of: every branch that writes
    picks by a name with letters in it. A branch that ends in `-prune` writes nothing where another
    action is named."""
    acts = any(term[0].startswith(("-print", "-fprint", "-ls", "-fls")) for term in _terms(branches))
    written = [terms for terms in branches if not (acts and terms and terms[-1][0] == "-prune")]
    return all(any(map(_picks_by_name, terms)) for terms in written)


def _spelled_by_find(value: str, start: str, cwd: str) -> Path | None:
    """The folder `find <start>` spells exactly `value`, or None: find writes the start, less one trailing
    `/`, then `/` and each name as its folder holds it, and `-path` compares letter for letter."""
    prefix = start.removesuffix("/") + "/"
    if not value.startswith(prefix):
        return None
    folder = real(start, cwd)
    for name in value[len(prefix):].split("/"):
        try:
            if name not in os.listdir(folder):      # `""`, `.` and `..` are never listed
                return None
        except OSError:
            return None
        folder /= name
    return folder


def _pruned(words: list[str], branches: list[list[tuple]], starts: list[str], cwd: str) -> list[str]:
    """What `-prune` keeps a find (its `words`) out of, as the excluded names of a walk (roots_under): the
    name of a folder pruned wherever it lies, or the path of one pruned as the start spells it. Only a
    prune find is sure to make keeps anything out: none in a walk from the bottom up (`-d`, `-depth`,
    `-delete`), none after a branch that may act first, none by a branch that prunes what two tests
    pick, and none by a path under more than one start."""
    if any("d" in word for word in itertools.takewhile(FIND_OPTIONS.fullmatch, words)) \
            or any(term[0] in ("-d", "-depth", "-delete") for term in _terms(branches)):
        return []
    found = []
    for terms in branches:
        if not terms or terms[-1][0] != "-prune":
            break       # a branch that acts may hold for a folder a later branch would prune
        picks = [term for term in terms[:-1] if term != ("-type", "d")]
        if len(picks) != 1:
            continue
        if picks[0][0] == "(":      # `( -name a -o -name b )`: each branch of one test alone
            picks = [joined[0] for joined in picks[0][1] if len(joined) == 1]
        for kind, value in picks:
            if kind == "-name":
                found.append(value)
            elif kind in ("-path", "-wholename"):
                if value.startswith("*/") and "/" not in value[2:]:
                    found.append(value[2:])
                elif len(starts) == 1 and not re.search(r"[*?\[\\]", value) \
                        and (folder := _spelled_by_find(value, starts[0], cwd)):
                    found.append(PRUNED_PATH + str(folder))
    return found


#: Programs that write out the words they are handed: they open nothing a link among them leads to.
PASSES_NAMES = frozenset({"basename", "dirname", "echo", "printf"})


def _opens_through(words: list[str]) -> str | None:
    """What a program handed a symlink's own path opens behind it: "files" (it prints what files hold,
    so a folder gives it nothing), "all" (it may walk a folder too), or None where it only looks at
    the name or the link, takes it away, or puts it elsewhere as a link."""
    rest, lines, _ = program_words(words)
    if not rest:
        return "all" if lines else None
    name, args = os.path.basename(rest[0]), rest[1:]
    if name in PASSES_NAMES | registry.names_with("reads", attributes_only=True) | registry.names_with("removes") \
            | registry.names_with("moves") | registry.names_with("links") | registry.names_with("writes", changes_mode=True) \
            | registry.names_with("walks", recursive_when="names"):
        return None
    if (name in registry.names_with("walks", keeps_links=True)
            or name in registry.names_with("walks", keeps_links="recursive") and _copy_recursive(name, args)) \
            and not _follows_links(name, args):
        return None
    return "files" if name in registry.names_with("reads", prints=("all", "one")) else "all"


def _never_a_link(term: tuple) -> bool:
    """Whether a term of find holds for no symlink (`-type f`, `! -type l`), links not followed."""
    kind, value = term
    if kind == "(":
        return all(any(map(_never_a_link, terms)) for terms in value)
    if kind == "!":
        return value == ("-type", "l")
    return kind == "-type" and "l" not in value.split(",")


def _name_patterns(term: tuple) -> list[tuple[str, bool]] | None:
    """The (pattern, whether case is left aside) one of which a name must match for the term to hold,
    or None where the term does not pick by name."""
    kind, value = term
    if kind in FIND_NAME_TESTS:
        return [(value, kind == "-iname")]
    if kind != "(":
        return None
    found = []
    for terms in value:
        one = next(filter(None, map(_name_patterns, terms)), None)
        if one is None:
            return None
        found += one
    return found


def _handed_links(readers: list[list[str]], expression: list[list[tuple]], starts: list[str],
                  cwd: str, pruned: list[str]) -> list[Path]:
    """What the symlinks a find hands to `readers` lead to. Without `-L` it goes through none, but it
    passes a link's own path on, and a program that opens that path reads what the link points at."""
    opened = {_opens_through(words) for words in readers} - {None}
    if not opened:
        return []
    acts = any(term[0] in find_runs() or term[0].startswith(("-print", "-fprint", "-ls", "-fls"))
               for term in _terms(expression))
    written = [terms for terms in expression if not (acts and terms and terms[-1][0] == "-prune")]
    if written and all(any(map(_never_a_link, terms)) for terms in written):
        return []
    names: list[tuple[str, bool]] | None = []
    for terms in written:
        one = next(filter(None, map(_name_patterns, terms)), None)
        names = None if one is None or names is None else names + one

    # find hands on nothing it prunes, nor anything below
    skipped = tuple(entry for entry in pruned if not entry.startswith(PRUNED_PATH))
    paths = tuple(entry[1:] for entry in pruned if entry.startswith(PRUNED_PATH))
    picked = None if names is None else tuple(names)
    depth = next((value for kind, value in _terms(expression) if kind == "-maxdepth"), "")
    if depth == "0":
        return []
    levels = int(depth) - 1 if depth.isdigit() else None
    found = []
    for start in starts:
        for word in brace_expanded(start):
            folder = real(word, cwd)
            if os.path.isdir(folder):
                found += [real(each) for each in followed_links.handed(folder, picked, levels, skipped, paths)
                          if opened != {"files"} or os.path.isfile(each)]
    return found


def _search_parts(tool: str, args: list[str],
                  runs: list[tuple[int, list[str]]]) -> tuple[list[str], list[str], list[str]]:
    """(the words of a search before the first command it runs, its operands among them, the folders it
    starts at): the first operand is the pattern (`recursive_when = "search"`)."""
    before = args[:runs[0][0] - 1] if runs else args      # option_runs counts from the program
    operands = _operands(before, registry.words_of(tool, "walks", "options_with_value"))
    return before, operands, operands[1:] or ["."]


def search_runs_on(tool: str, args: list[str], programs: frozenset[str]) -> list[str]:
    """The folders a search (`fd`) runs one of `programs` on what it finds in, else nothing."""
    runs = option_runs(tool, [tool, *args])
    hands_over = any(program_words(command)[0][:1] and os.path.basename(program_words(command)[0][0]) in programs
                     for _, command in runs)
    return _search_parts(tool, args, runs)[2] if hands_over else []


def _searched_by_subcommand(tool: str, args: list[str]) -> list[str] | None:
    """The folders a search that is a subcommand of its program (`git grep`, `recursive_when = "subcommand"`)
    reads every file under, `[]` when it is given none (it reads where it runs), or None when the call is no such
    subcommand. The options before the subcommand are the program's own (`git -C DIR -c k=v grep`)."""
    valued = git_valued() if tool == "git" else registry.value_arguments(tool)
    at = 0
    while at < len(args) and args[at].startswith("-"):
        at += 1 + (args[at] in valued)
    if at >= len(args) or args[at] not in registry.words_of(tool, "walks", "subcommands"):
        return None
    rest = args[at + 1:]
    operands = _operands(rest, registry.words_of(tool, "walks", "options_with_value"))
    pattern_given = any(w in ("-e", "-f", "--regexp", "--file") or w.startswith(("--regexp=", "--file=")) for w in rest)
    return operands if pattern_given else operands[1:]


def _sent_folders(tool: str, args: list[str]) -> list[str] | None:
    """The folders a service's tool sends every file under (`recursive_when = "send"`: `aws s3 sync`,
    `rclone copy`), or None when, called so, it sends no whole folder."""
    operands = _operands(args, registry.words_of(tool, "walks", "options_with_value"))
    commands = registry.words_of(tool, "walks", "subcommands")
    at = next((at for at, word in enumerate(operands) if word in commands), None)
    if at is None:
        return None
    needed = registry.words_of(tool, "walks", "recursive_options")
    if needed and operands[at] not in registry.words_of(tool, "walks", "every_subcommands") \
            and not _has_option(args, needed):
        return None
    given = operands[at + 1:]
    return (given[:-1] if len(given) > 1 else given) or None


def takes_piped_names(words: list[str]) -> bool:
    """Whether a command reads the files whose names are piped to it (`reads_piped_names`: `xargs`, `cpio`,
    `pax`, `tar -T -`), whatever runs it."""
    rest = program_words(words)[0]
    return any(os.path.basename(word) in registry.names_with("walks", reads_piped_names=True)
               for word in words[:len(words) - len(rest) + 1])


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


def taken_paths(word: str, folder: str) -> list[Path]:
    """The paths a word hands a program that takes folders whole, from the folder it is read from:
    the one it spells and, for a glob, those it matches (glob_paths), as the shell hands them on."""
    spelled = os.path.expanduser(os.path.expandvars(word))
    matched = glob_paths(os.path.join(glob.escape(str(folder)), spelled))
    return list(dict.fromkeys([real(word, folder), *matched]))


def taken_past_looking(word: str, folder: str) -> list[Path]:
    """What a glob that matches more than are looked at reads under (read_under), for a word a program
    takes folders whole by: none for any other word."""
    spelled = os.path.expanduser(os.path.expandvars(word))
    pattern = os.path.join(glob.escape(str(folder)), spelled)
    return read_under(pattern, real(code_walks.fixed_front(spelled), folder)) if overflows(pattern) else []


class Walk(NamedTuple):
    """A folder a command walks, and the folder names its walk leaves out."""

    folder: Path
    left_out: list[str]
    names_only: bool = False    # the command writes out every name under it and opens none


def recursive_reads(command: str, cwd: str, *, listings: bool = False) -> list[tuple[Path, list[str]]]:
    """The folders a Bash command reads every file under, each with the folder names its walk
    leaves out: what a recursive grep, rg, a `find` that runs a command on what it finds (or pipes it
    to a program that reads what is named so), or a recursive copy is given, and the command's folder
    when it is given nothing (but for a program that may take its names from a pipe). With `listings`,
    also the folders whose every name it writes out without picking by a name (`find` unnarrowed,
    `ls -R`, `tree`, `du`, `rg --files`): what an area's names are told by, and nothing of what a
    file holds. A walk that follows symlinks adds what they lead to, folders and files. A glob among
    the words gives the folders it matches (taken_paths).
    A shell's `-c` string, and a shell script the command runs from a file (calls.read), is
    followed the same way. A relative folder is the one the command stands
    in when it reaches it (= `cd /b && grep -r x .` reads /b; see Standing).

    What runs inside a word or a `<( ... )` is read a second time, as commands of their own
    (with_inner_first), and a folder the line makes from another one is read as that one too (made_walks)."""
    return [(walk.folder, walk.left_out) for walk in _walks(command, cwd) if listings or not walk.names_only]


def _walks(command: str, cwd: str, depth: int = 0) -> tuple[Walk, ...]:
    """The folders a command walks (recursive_reads), those it only lists among them."""
    return _walks_once(command, cwd, depth, calls.current(), cdpath.judged_line(), os.environ.get(cdpath.OFF))


@functools.lru_cache(maxsize=None)
def _walks_once(command: str, cwd: str, depth: int, *_told: object) -> tuple[Walk, ...]:
    """_walks, read once a call of the hook for each command line: a shell's `-c` string and a script
    are reached by several ways at every level. `_told` is what the answer reads beside its own arguments:
    the judged line, whose writes are read with the scripts it runs (calls.current), and what CDPATH is told."""
    written = spell_home(command)
    line, _ = split_heredocs(written)
    line = compared_listings.followed(line, nowhere=NOWHERE, passes_names=passes_names)
    found = _line_walked(line, written, cwd, depth)
    # Read once more with what runs inside words written ahead. Where that stands there already, the line is
    # read once more all the same if beside itself alone it may give other than the reading above.
    opened = with_inner_first(line)
    if opened != line or (not _reads_as_itself(line, written) and holds_inner(line)):
        found += _line_walked(opened, opened, cwd, depth)
    return tuple(found)


def _reads_as_itself(line: str, written: str) -> bool:
    """Whether _line_walked reads `line` the same beside `written` as beside itself. `written` gives it the array
    lists (HeldValues takes them in the order they stand, so one in a heredoc body is taken for a later one of
    the same name) and the reading of a line that cannot be split (read_steps)."""
    return line == written or (ARRAY_LITERAL.findall(line) == ARRAY_LITERAL.findall(written)
                               and read_steps(line, written=written) == read_steps(line, written=line))


#: The operators after which the next command runs only as the one before it came out.
CONDITIONAL = frozenset({"&&", "||"})


def _line_walked(line: str, written: str, cwd: str, depth: int) -> list[Walk]:
    """recursive_reads of one reading of a command line. A `cd` that runs only as the command before it came
    out may not have run once its list is over: what follows is read from the folder before the list too."""
    # a `for` over words written out is read once a word, so that a `cd` to the word goes where it says
    steps = opened_loops.opened(read_steps(line, written=written))
    found: list[Walk] = []
    standing = Standing(cwd, line=line)
    made = made_walks.made_by(line, cwd)
    held = HeldValues(steps, written)
    apart: list[tuple[int, str]] = []       # (the step to read on from, the folder the line may still stand in)
    before, conditional, ended = standing.here, False, ""
    for index, (words, _, _, ended_by) in enumerate(steps):
        held.begin(index)
        here = standing.here
        program = program_words(words)[0]
        made = made_walks.with_links(made, program, here)
        found += _walked(words, steps, index, standing, depth, line, made)
        for shown in held.variants(words):     # once more with the values the line holds written out
            if shown != words and (rest := program_words(shown)[0]) and base_name(rest[0]) not in MOVES:
                filled = [*steps[:index], (shown, *steps[index][1:]), *steps[index + 1:]]
                found += _walked(shown, filled, index, standing, depth, line, made)
        held.read(index)
        if program:
            held.called(index, program[0])
        held.end(index)
        conditional = conditional or (ended in CONDITIONAL and standing.here != here)
        ended = ended_by
        if ended_by not in CONDITIONAL | {"|", "|&"}:
            if conditional and standing.here != before:
                apart.append((index + 1, before))
            if ended_by == "(":
                standing.open(held.snapshot())
            elif ended_by == ")":
                carried = standing.close()
                if carried is not None:
                    held.restore(carried)
            before, conditional = standing.here, False
    for start, folder in apart:
        standing = Standing(folder, line=line)
        for index in range(start, len(steps)):
            found += _walked(steps[index][0], steps, index, standing, depth, line, made)
            if steps[index][3] == "(":
                standing.open()
            elif steps[index][3] == ")":
                standing.close()
    return found


def _walked(words: list[str], steps: list, index: int, standing: Standing, depth: int,
            line: str, made: dict[str, list[str]]) -> list[Walk]:
    """The folders one command of a command line (`line`) reads every file under (see recursive_reads),
    and those of the command lines it hands on (`eval`, `trap`, `env -S`, `watch`). What `find -exec`
    runs is read with the find."""
    rest, lines, _ = program_words(words)
    places = standing.of_call(words)
    handed = [read for code in (lines if depth < NESTED else []) for place in places
              for read in _walks(code, place, depth + 1)]
    return handed + _program_walked(rest, steps, index, standing, depth, line, made)


#: The commands that take the names another one writes out, to open them: what stands before them on their
#: command says nothing of that (`IFS= read`, `while read`).
TAKING = frozenset({"mapfile", "read", "readarray", "xargs"})
BEFORE_TAKING = frozenset({"!", "builtin", "command", "do", "if", "then", "time", "until", "while", "{"})
#: The programs that only show or test the words a substitution gives them, and open none of them (NAME_SINKS
#: is no such list: it names the programs a listing is piped into, and `grep` and `wc` open the files they are
#: given). `ls` walks them with `-R`. Any other program that holds a substitution may open what it hands on.
NAME_SHOWERS = frozenset({"[", "[[", "basename", "declare", "dirname", "echo", "export", "ls", "local", "printf",
                          "readonly", "test", "typeset", "unset"})
#: A word that holds a command substitution, whose output the program puts among its arguments: not a `<( )`,
#: which gives it a file to read, and not the names an assignment gives a variable.
SUBSTITUTED = re.compile(r"\$\(|`")
#: A word that sets a variable: its name, and whether the value is a substitution that goes on in the next step.
ASSIGNED = re.compile(r"(?:[A-Za-z_]\w*)\+?=")


def _program_opens(words: list[str]) -> bool:
    """Whether the program of a command may open the words it is given: it is none of NAME_SHOWERS (`ls` lists
    names, and walks them with `-R`). Only a bare name is one of them: `./echo` or `/bin/echo` is a script or a
    program by a path, which may open them."""
    program = next((word for word in words if word not in BEFORE_TAKING and "=" not in word), "")
    return bool(program) and (program not in NAME_SHOWERS or (
        program == "ls" and any(_gives(w, "-R") or _gives(w, "--recursive") for w in words[1:])))


def _opens_substituted(step: tuple) -> bool:
    """Whether the command that holds a substitution (its step, as split_steps gives it) may open what the
    substitution hands it: it has a word with one (`grep y "$(find …)"`, `--include-from=$(find …)`), or ends
    in the `$` before a `(` that split it off, and it is no program of NAME_SHOWERS."""
    words = step[0]
    return _program_opens(words) and (any(SUBSTITUTED.search(word) for word in words)
                                      or (step[3] == "(" and words[-1].endswith("$")))


def _assigned(step: tuple) -> set[str]:
    """The variables a step sets from a substitution: `x=$(`, `x="$(…)"`, a substitution in backticks, or `x=(`
    that opens an array of them, also after `export`, `local` or `declare`."""
    words, _, _, ended_by = step
    found = set()
    for at, word in enumerate(words):
        if (set_by := ASSIGNED.match(word)) and (SUBSTITUTED.search(word) or (
                at == len(words) - 1 and ended_by == "(" and word.endswith(("$", "=")))):
            found.add(set_by.group(0).rstrip("+="))
    return found


def _variable_opened(steps: list, end: int, holder: int | None) -> bool:
    """Whether the names the walk ending at `end` gives a variable are opened by a command after it that uses the
    variable (`x=$(find …); grep y $x`, `x=( $(find …) ); grep y "${x[@]}"`), a variable set from that one
    (`y="$x"`) included. The step that sets it is the `holder` after the walk, or the command before it (an
    array's list). A variable no later command uses, or only a program of NAME_SHOWERS, opens nothing."""
    before = next((step for step in reversed(steps[:end]) if step[0]), ([], None, None, ""))
    names = _assigned(before) | (_assigned(steps[holder]) if holder is not None else set())
    for step in steps[end + 1:]:
        if not names:
            return False
        used = re.compile(r"\$\{?(?:%s)(?![A-Za-z0-9_])" % "|".join(map(re.escape, names)))
        if not any(used.search(word) for word in step[0]):
            continue
        if _program_opens(step[0]):
            return True
        if all(ASSIGNED.match(word) for word in step[0]):       # `y="$x"`: y holds the names now
            names |= {ASSIGNED.match(word).group(0).rstrip("+=") for word in step[0]}
    return False


def _names_taken(steps: list, end: int) -> bool:
    """Whether a later command takes the names the walk ending at `end` writes out, however it picks them: a
    pipe into a `read`, or the substitution the walk stands in handed to a `read`, `mapfile`, `for`, `xargs`
    or a loop's `done` (the copy of it with_inner_first puts ahead of the command that holds it), to any
    other program that may open what it is handed (`grep -l y $(find …)`: _opens_substituted), or to a variable
    that a later program opens (`x=$(find …); grep y $x`: _variable_opened)."""
    def takes(words: list[str]) -> bool:
        program = next((word for word in words if word not in BEFORE_TAKING and "=" not in word), "")
        return os.path.basename(program) in TAKING

    at = end
    while steps[at][3] == "|" and at + 1 < len(steps):
        at += 1
        if takes(steps[at][0]):
            return True
        if not passes_names(steps[at][0]):
            return False
    if steps[at][3] != ")":
        at += 1                                 # a line break before the `)` leaves a command of no words
        if at >= len(steps) or steps[at][0] or steps[at][3] != ")":
            return False
    place = next((i for i in range(at + 1, len(steps)) if steps[i][0]), None)
    holder = steps[place] if place is not None else ([], None, None, "")
    return (holder[0][:1] in (["done"], ["for"]) or takes(holder[0]) or _opens_substituted(holder)
            or _variable_opened(steps, end, place))


def _program_walked(rest: list[str], steps: list, index: int, standing: Standing, depth: int,
                    line: str, made: dict[str, list[str]]) -> list[Walk]:
    """The folders a command reads every file under, its words taken from its program on: from each of the
    folders the call stands in (Standing.of_call), the one an option moves it to (`env -C DIR`) as well."""
    if not rest:
        return []
    if standing.move(base_name(rest[0]), rest[1:]):
        return []
    places = standing.of_call(steps[index][0], line)
    if base_name(rest[0]) in registry.names_with("walks", recursive_when="subcommand"):
        words = steps[index][0]
        places = _git_runs_in(rest, standing.of_call(words[:len(words) - len(rest)], line) if words[:-len(rest)]
                              else [standing.here], line) or places
    return [read for place in places
            for read in _program_walked_from(rest, steps, index, place, depth, line, made)]


def _git_runs_in(rest: list[str], standing_in: list[str], line: str) -> list[str]:
    """The folders a program that searches as a subcommand (`git grep`) runs in when an option before the
    subcommand moves it (`git -C DIR grep`, an option of its table's `global` position): each of `standing_in`, the
    folders the words ahead of the program stand in, moved by the option, each from the one before it. Nothing when
    no such option moves it: the search is read as any call is (Standing.of_call). Such a call runs only where it
    is moved to, so what stands before the option is no folder it reads."""
    name = os.path.basename(rest[0])
    moves = registry.chdir_options(name) & registry.words_of(name, "reads", "chdir_options", position="global")
    valued = registry.words_of(name, "reads", "option", position="global") | registry.value_arguments(name)
    places: list[str] = []
    for start in standing_in:
        folder, moved, at = start, False, 1
        while at < len(rest) and rest[at].startswith("-"):
            flag, eq, value = rest[at].partition("=")
            if flag in moves and not eq:
                value, at = (rest[at + 1] if at + 1 < len(rest) else ""), at + 1
            elif re.fullmatch(r"-[A-Za-z].+", rest[at]) and rest[at][:2] in moves:
                value = rest[at][2:]
            else:
                at += 1 + (flag in valued and not eq)
                continue
            if UNKNOWN.search(value):
                value = with_values_held(value, line)
            if value and not UNKNOWN.search(value):
                folder, moved = str(real(value, folder)), True
            at += 1
        if moved:
            places.append(folder)
    return places


def _program_walked_from(rest: list[str], steps: list, index: int, cwd: str, depth: int,
                         line: str, made: dict[str, list[str]]) -> list[Walk]:
    """The folders a command reads every file under (_program_walked), its relative names taken from `cwd`."""
    tool, args = base_name(rest[0]), rest[1:]
    ended_by = steps[index][3]
    found: list[Walk] = []
    if depth < NESTED:
        fed = tuple(fed_files(steps, index, cwd))
        reading = calls.read(Call(tuple(rest), cwd, fed))
        for source in (*reading.sources, *reading.startup):
            if SHELL_CODE.fullmatch(source.program):
                found += _walks(source.text, cwd, depth + 1)
        if reading.on_disk is not None and SHELL_CODE.fullmatch(reading.on_disk.program):
            return found
    if SHELL_CODE.fullmatch(tool) and depth < NESTED:
        for code in code_options.first_code(tool, args):
            found += _walks(code, cwd, depth + 1)
        return found
    given: list[str] | None = None      # the folders it reads every file under
    written: list[str] | None = None    # the folders it writes out every name of (Walk.names_only)
    pruned: list[str] = []              # what `find -prune` keeps out of those names
    linked: list[str] | None = None     # where links are looked for, when not every folder it walks
    through: list[Path] = []            # what the links it hands on by their own paths lead to
    tracked_only = False                # it reads only the files git tracks (`git grep`)
    piped = ended_by == "|" and index + 1 < len(steps) and takes_piped_names(steps[index + 1][0])
    if tool in registry.names_with("walks", recursive_when="option") and _grep_recursive(args):
        operands = _operands(args, registry.words_of(tool, "walks", "options_with_value"))
        pattern_given = any(w in ("-e", "-f", "--regexp", "--file") or w.startswith(("--regexp=", "--file="))
                            for w in args)
        given = operands if pattern_given else operands[1:]
    elif tool in registry.names_with("walks", recursive_when="always"):
        operands = _operands(args, registry.words_of(tool, "walks", "options_with_value"))
        if "--files" in args:       # rg --files takes no pattern: it lists what it is given
            written = operands
        else:
            pattern_given = any(w in ("-e", "-f", "--regexp", "--file") for w in args)
            given = operands if pattern_given else operands[1:]
    elif tool in FIND_NAMES:
        words, end = _find_words(args, steps, index)
        starts, expression = _find_parts(words)
        piped = steps[end][3] == "|" and end + 1 < len(steps) and takes_piped_names(steps[end + 1][0])
        linked = starts or ["."]        # find goes through links below where it starts, nowhere else
        if piped or _names_taken(steps, end) or any(w in find_runs() for w in words):
            given = starts      # what it finds and hands on is read
            if not _follows_links(tool, words):
                readers = program_words([rest[0], *words])[2] + ([steps[end + 1][0]] if piped else [])
                through = _handed_links(readers, expression, starts or ["."], cwd,
                                        _pruned(words, expression, starts, cwd))
        elif not (_one_level(words, {"-maxdepth"}) or _narrowed(expression)):
            # Names alone tell an area's where they are not picked.
            written, pruned = starts, _pruned(words, expression, starts, cwd)
    elif tool in registry.names_with("walks", recursive_when="subcommand"):
        given = _searched_by_subcommand(tool, args)
        tracked_only = not {"--untracked", "--no-index"}.intersection(args)
    elif tool in registry.names_with("walks", recursive_when="names"):
        written = _listed(tool, args)
    elif tool in registry.names_with("walks", recursive_when="send"):
        given = _sent_folders(tool, args)
    elif tool in registry.names_with("walks", recursive_when="search"):
        runs = option_runs(tool, rest)
        before, operands, starts = _search_parts(tool, args, runs)
        if runs or piped:
            given = starts
            if not _follows_links(tool, before):
                readers = [command for _, command in runs] or [steps[index + 1][0]]
                through = _handed_links(readers, [[]], starts, cwd, [])
        elif not operands or operands[0] in registry.words_of(tool, "walks", "all_patterns"):
            written = starts
    elif tool in registry.names_with("walks", recursive_when="copy") and _copy_recursive(tool, args):
        if registry.words_of(tool, "archive", "write_modes"):
            # tar: what it is handed, each from the folder `-C` has moved it to by then.
            given = [str(real(each, folder)) for place, folder in packed_from(tool, args, cwd, line)
                     for each in brace_expanded(args[place])]
        else:
            operands = [each for word in _operands(args, registry.words_of(tool, "walks", "options_with_value"))
                        for each in brace_expanded(word)]
            # The last word of cp / rsync / scp / ditto is where it copies to. An archive's name is no
            # folder, so the folders among zip's words are what it reads. rsync given one word, or
            # `--list-only`, lists where it reads.
            copies = tool in registry.names_with("walks", operand="all_but_last")
            if tool == "rsync" and (len(operands) == 1 or "--list-only" in args):
                written = operands[:-1] if len(operands) > 1 else operands
            else:
                given = operands[:-1] if copies else operands
    walks = []
    names_only = written is not None and not piped      # no branch above gives both `given` and `written`
    if given is not None and (given or tool not in registry.names_with("walks", reads_piped_names=True)):
        excluded = TrackedOnly(_excluded_dirs(args)) if tracked_only else _excluded_dirs(args)
        walks += [(name, excluded) for name in given or ["."]]
    if written is not None:
        walks += [(name, pruned) for name in written or ["."]]
    for word, left_out in walks:
        for name in brace_expanded(word):
            for folder in [place for path in taken_paths(name, cwd) for place in made_walks.places(path, made)]:
                # `os.path.isdir` takes a word too long to be a name for no folder, where `Path.is_dir` raises.
                if os.path.isdir(folder):
                    found.append(Walk(folder, left_out, names_only))
    if walks and _follows_links(tool, args):
        # A link may reach a pruned folder under a path the prune does not spell: only names carry over.
        left_out = [entry for entry in walks[0][1] if not entry.startswith(PRUNED_PATH)]
        for word in [name for name, _ in walks] if linked is None else linked:
            for name in brace_expanded(word):
                for folder in [*taken_paths(name, cwd), *taken_past_looking(name, cwd)]:
                    if os.path.isdir(folder):
                        found += [Walk(real(each), left_out, names_only) for each in followed_links.targets(folder)]
    return found + [Walk(each, []) for each in through]


# A path written from the home folder with a name after it, as code may spell it for `expanduser` or
# `expandvars`: `~/a`, `~/.a`, `$HOME/a`. The home folder alone (`"~"`, put in place of it for show,
# or spelled `~/.`) is none, nor is the folder over it (`~/..`).
UNDER_HOME = re.compile(r"(?:~|\$HOME|\$\{HOME\})/+(?!\.\.?(?:/|\s|$))(?=[^/\s])")


class WalkedReads(NamedTuple):
    """What the Python code a command runs reads by walking and globbing: the folders it reads every
    file under, shaped as recursive_reads gives them (nothing left out), the files its globs match,
    and the globs that match more than are looked at, once with each folder they read under."""

    folders: tuple[tuple[Path, list[str]], ...]
    files: tuple[Path, ...]
    overflowing: tuple[tuple[str, Path], ...]


@functools.lru_cache(maxsize=None)
def walked_reads(command: str, cwd: str) -> WalkedReads:
    """What the Python code a command runs reads where it walks folders (code_walks). The folders:
    those its walking calls are pointed at, those among the words the command hands it and, where
    what the calls are pointed at is not all told, every folder the code names (named_folders) and
    the folders of conversation records its pieces spell the way to (records.folders_spelled). The
    files: what each glob that goes down into no folder matches, as a glob a command names does
    (glob_paths); one that matches more than are looked at is given besides. The folder the
    code runs in, walked by itself, is left out for the committed code of an agent's own tools
    (agent_tooling). Where what the code walks is not all told, the folders a glob matches count as
    folders it names, as named_folders are."""
    folders: list[Path] = []
    files: list[Path] = []
    overflowing: list[tuple[str, Path]] = []
    for code, words, here, source in python_runs(command, cwd):
        if (walk := code_walks.walk_of(code)) is None:
            continue
        before = len(folders)
        overflowing_before = len(overflowing)
        handed = [name for word in words for name in (word, word.partition("=")[2])]
        walked = [folder for folder in walk.folders if not left_out(folder, source)]
        # `os.path.isdir` takes a word too long to be a name for no folder, where `Path.is_dir` raises.
        folders += [real(name, here) for name in [*walked, *handed]
                    if name and os.path.isdir(os.path.join(here, os.path.expanduser(name)))]
        if not walk.complete:
            folders += named_folders(code)
            pieces = code_walks.home_pieces(code_walks.running_code(code))
            folders += [real(folder) for folder in records.folders_spelled(pieces, Path.home())]
        for pattern in walk.patterns:
            spelled = os.path.join(glob.escape(here), pattern)
            matched = glob_paths(spelled)
            files += matched
            # Where what the code walks is not all told, a folder its glob matches is one it names.
            folders += [] if walk.complete else [path for path in matched if os.path.isdir(path)]
            front = code_walks.fixed_front(pattern)
            if overflows(spelled) and not left_out(front, source):
                overflowing += [(spelled, start) for start in read_under(spelled, real(front, here))]
        if walk.follows:
            # What a glob past what is looked at reads under is read as it was, for what its links lead to.
            started = [start for _, start in overflowing[overflowing_before:] if start.is_dir()]
            folders += [real(each) for folder in [*folders[before:], *started]
                        for each in followed_links.targets(folder)]
    return WalkedReads(tuple((folder, []) for folder in dict.fromkeys(folders)), tuple(dict.fromkeys(files)),
                       tuple(dict.fromkeys(overflowing)))


#: Where code was read from: (the file, the text read from it); None for code written into the command.
Source = tuple[Path, str] | None


def left_out(folder: str, source: Source) -> bool:
    """Whether a folder code walks is the folder it runs in, by itself, and the code is a script of
    an agent's tools as that agent committed it: such a script looks over where it is run."""
    return code_walks.is_run_folder(folder) and source is not None \
        and agent_tooling.is_committed_script(*source, guard_places.agents_folder())


def named_folders(code: str) -> list[Path]:
    """The folders Python code names standing by themselves (literals, standing), as named_paths
    reads them, what never runs left out. The file system's root is none (the `/` that joins two
    paths), nor is what a pattern open from the root matches (`"/*"`)."""
    found = []
    for stretch, _ in literals(code_walks.running_code(code), globs=True):
        for name in standing(spell_home(stretch) if UNDER_HOME.match(stretch) else stretch):
            if name.strip("/.") and not GLOB.search(name.split("/")[1]):
                found += [path for path in glob_paths(name) if os.path.isdir(path) and path != path.parent]
    return found


def python_runs(command: str, cwd: str, depth: int = 0, source: Source = None,
                filled: bool = False) -> Iterator[tuple[str, list[str], str, Source]]:
    """(the code, the words it is handed, the folder it runs in, where it was read from) for the
    Python code a command runs, following where the command stands (Standing): a file of code
    (calls.read), a `-c` string, a heredoc or a here-string fed to Python, and the same inside the
    command lines and the shell code the command runs. `source` is where `command` itself was read
    from: code written into it comes from there. With `filled`, a variable that a shell text decides by `mktemp` alone
    (mktemp_values) is written out in the words the code is handed. A call of the hook reads each command line from
    each folder once, and each caller gets lists of words of its own."""
    # what the reading reads beside its arguments: the line being judged (the files it names are read with what it
    # writes), and the line and the switch `cd` takes its CDPATH from (Standing)
    judged = (calls.current(), cdpath.judged_line(), os.environ.get(cdpath.OFF))
    return ((code, list(words), here, read_from)
            for code, words, here, read_from in _python_runs(command, cwd, depth, source, filled, judged))


@functools.lru_cache(maxsize=None)
def _python_runs(command: str, cwd: str, depth: int, source: Source, filled: bool,
                 _judged: tuple) -> tuple[tuple[str, list[str], str, Source], ...]:
    """python_runs, kept by what was asked and what is read beside it: a script that scripts call many times over is
    read once."""
    return tuple(_python_runs_of(command, cwd, depth, source, filled))


def _python_runs_of(command: str, cwd: str, depth: int, source: Source,
                    filled: bool) -> Iterator[tuple[str, list[str], str, Source]]:
    """python_runs, as this one line gives it: what it runs in turn is asked of python_runs."""
    if depth > NESTED:
        return
    written = spell_home(in_run_order(command))
    values = mktemp_values(written, cwd) if filled else {}

    def handed(words: list[str]) -> list[str]:
        return [VARIABLE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), word) for word in words] \
            if values else words

    line, fed = split_heredocs(written)
    bodies = iter(fed)
    steps = read_steps(line, written=written)
    standing = Standing(cwd, line=line)
    for index, (words, redirects, here_string, ended_by) in enumerate(steps):
        # Each `<<` of the line opens the next heredoc's body.
        opened = [next(bodies, ("", "")) for operator, _ in redirects if operator == "<<"]
        given = [body for _, body in opened]
        given += [here_string] if here_string is not None else []
        rest, lines, nested = program_words(words)
        places = standing.of_call(words)
        # a body a `cat` passes on to a Python is that Python's (read_heredocs)
        if rest and os.path.basename(rest[0]) in ("cat", "tee"):
            yield from ((body, [], here, source) for program, body in opened for here in places
                        if calls.language_of(program) == "python")
        for code in [*lines, *map(shlex.join, nested)]:
            for here in places:
                yield from python_runs(code, here, depth + 1, source, filled)
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            for here in places:
                files = tuple(fed_files(steps, index, standing.here))
                called = calls.read(Call(tuple(rest), here, files))
                readings = called.sources
                yield from ((each.text, [], here, (each.file, each.text)) for each in called.imported)
                for code in called.handed_lines:
                    yield from python_runs(code, here, depth + 1, source, filled)
                for each in called.startup:
                    if SHELL_CODE.fullmatch(each.program):
                        yield from python_runs(each.text, here, depth + 1, (each.file, each.text), filled)
                for reading in readings:
                    read_from = None if reading.file is None else (reading.file, reading.text)
                    if SHELL_CODE.fullmatch(reading.program):
                        yield from python_runs(reading.text, here, depth + 1, read_from, filled)
                    elif calls.language_of(reading.program) == "python":
                        yield reading.text, handed(list(reading.arguments)), here, read_from
                tool = os.path.basename(rest[0])
                inline = code_options.code_words(tool, rest[1:])[:1]
                if not readings and SHELL_CODE.fullmatch(tool):
                    for code in [*(each.text for each in inline), *given]:
                        yield from python_runs(code, here, depth + 1, source, filled)
                elif not readings and calls.language_of(tool) == "python":
                    for each in inline:
                        yield each.text, handed(rest[each.at + 2:]), here, source
                    for code in given:
                        yield code, handed(rest[1:]), here, source
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()


def _as_held(folder: Path, name: str) -> str:
    """`name` as `folder` holds it: another case or form of the same name on a file system that takes
    either for the one entry. As written where nothing there goes by it, or `folder` cannot be listed."""
    try:
        held = os.listdir(folder)
        if name not in held:
            entry = os.lstat(folder / name)
            return next((each for each in held if os.path.samestat(os.lstat(folder / each), entry)), name)
    except OSError:
        pass
    return name


class TrackedOnly(list):
    """The folder names a walk leaves out (like any such list), for a walk that reads only the files git tracks
    under its folder (`git grep` without `--untracked` and `--no-index`): what it meets there counts only where git
    tracks it (tracked_under)."""


#: Seconds `git ls-files` may take to tell what a folder tracks.
GIT_TRACKED_TIMEOUT_S = 5.0


#: What git says, in the C locale, of a folder that lies in no repository: `git grep` there reads nothing.
NO_REPOSITORY = b"not a git repository"


@functools.lru_cache(maxsize=None)
def tracked_files(folder: str) -> tuple[Path, ...] | None:
    """The files the repository of `folder` tracks under it, each as a whole path; none when the folder lies in no
    repository (`git grep` reads nothing there); None when git cannot say (it fails otherwise or takes too long):
    then what lies there counts, as it does for any walk."""
    import subprocess

    try:
        done = judging_git.run(["ls-files", "-z", "--", "."], folder=folder, capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=GIT_TRACKED_TIMEOUT_S, check=False,
                               env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return () if NO_REPOSITORY in done.stderr else None
    return tuple(Path(folder, name) for name in done.stdout.decode(errors="surrogateescape").split("\0") if name)


def tracked_under(folder: str | Path, excluded: list[str], reaches: Callable[[Path], bool]) -> bool:
    """Whether a walk that reached something under `folder` (`reaches` says whether a file is that) reads it. A walk
    of every file counts it; a walk that reads only what git tracks (TrackedOnly) counts it when git tracks a file
    that is, or cannot say what it tracks (a folder in no repository tracks none). git is asked only here, once a walk has met what it looks for."""
    if not isinstance(excluded, TrackedOnly):
        return True
    tracked = tracked_files(str(folder))
    return tracked is None or any(reaches(real(each)) for each in tracked)


def _keeps_out(folder: Path, root: Path, excluded: list[str]) -> bool:
    """Whether a walk of `folder` leaves `root` out. An excluded name is held against each name on the
    way as written for the area and as the disk holds it: find and grep tell names apart by case, so
    one that only areas.txt spells keeps nothing out."""
    if not excluded:
        return False
    way = []
    for part in root.parts[len(folder.parts):]:
        way.append((part, _as_held(folder, part)))
        folder /= part
    # An excluded entry is a folder's name (a glob), or the path of one folder (PRUNED_PATH).
    return any(holds(Path(pattern[1:]), root) if pattern.startswith(PRUNED_PATH)
               else any(fnmatch.fnmatchcase(part, pattern) and fnmatch.fnmatchcase(held, pattern)
                        for part, held in way)
               for pattern in excluded)


def roots_under(folders: list[tuple[Path, list[str]]], areas, *,
                read: list[tuple[Path, list[str]]] | None = None) -> list[Path]:
    """The roots of the areas that lie inside the folders given, past the folder names each walk
    leaves out (an area the folder itself is inside is named by the folder already), and the word
    table of each area when a folder whose files are read (`read`; all of `folders` when not given)
    holds WORD_TABLES (area_of places each file there in its area). A walk that only writes out names
    reads no words: the name of a table is its area's."""
    tables = []
    if WORD_TABLES.is_dir() and any(holds(folder, WORD_TABLES) and tracked_under(folder, excluded, tracks_word_table)
                                    for folder, excluded in (folders if read is None else read)):
        tables = [table for table in WORD_TABLES.iterdir() if table.name != f"{words_file.NONE}.txt"]
    found = []
    for folder, excluded in folders:
        for name, root in [*areas, *((None, table) for table in tables)]:
            if name in (EXEMPT, NO_AREA) or not holds_below(folder, root):
                continue
            if not _keeps_out(folder, root, excluded) and tracked_under(folder, excluded, lambda each: holds(root, each)):
                found.append(root)
    return found


def tracks_word_table(path: Path) -> bool:
    """Whether a file is one the word tables of the areas hold (WORD_TABLES)."""
    return holds(WORD_TABLES, path)


def read_places(tool: str, args: dict, cwd: str, areas) -> list[Path]:
    """The places a reading tool's call reads: the file or folder it names, and for a Grep every area
    inside the folder it walks."""
    places = [real(args[key], cwd) for key in ("file_path", "path", "notebook_path") if args.get(key)]
    if tool == "Grep":
        # Grep walks the folder it is given (its own folder when none).
        folder = real(args.get("path") or cwd, cwd)
        if os.path.isdir(folder):
            places += roots_under([(folder, [])], areas)
    return places


def closed_refusal(tool: str, args: dict, cwd: str) -> str | None:
    """Why a call is refused for the files closed to every session (closed.txt), or None. No marks and
    no owner change it. A table that cannot be read refuses every call but one on the table itself."""
    try:
        closed = closed_files.ClosedFiles.load(CLOSED)
    except closed_files.ClosedFilesBroken as broken:
        if mends_table(tool, args, cwd, CLOSED):
            return None
        return f"area-guard: {broken}, so every call is refused until it is fixed (a Read or an Edit of it passes)"
    if closed is None:
        return None
    if tool == "Bash":
        calls.judging(args.get("command", ""), cwd)
    if not reaches_closed(tool, args, cwd, closed):
        return None
    return (f"area-guard: this call reaches a file closed to every session: it is listed in {CLOSED}. No session "
            f"reads, writes, removes or hands it on, nor takes a whole folder that holds it: name the other "
            f"files you need one by one")


def mends_table(tool: str, args: dict, cwd: str, table: Path) -> bool:
    """Whether a call reads or edits a table that closes places: all that passes while it cannot be read."""
    target = args.get("file_path")
    return tool in {"Read", *WRITES} and bool(target) and same_file(real(target, cwd), real(table))


def no_put_refusal(tool: str, args: dict, cwd: str) -> str | None:
    """Why a call is refused for the folders nothing is put into (no-put.txt), or None."""
    return no_put.refusal(NO_PUT, tool, args, cwd, file_tools=WRITES, mends=mends_table(tool, args, cwd, NO_PUT),
                          resolve=real, command_places=put_places)


def put_places(command: str, cwd: str, holds: Callable[[Path], bool]) -> tuple[list[Path], list[Path]]:
    """(the places a Bash command is known to write, every place it names as written): what it names, and what
    a script writes where its arguments say (read again with them when `holds` one); what its git commands
    write is known. What is removed or moved away is in neither (no_put)."""
    calls.judging(command, cwd)

    def by_argument(put: bool) -> list[Path]:
        return script_argument_orders(command, cwd, None, refuses=holds, removals=False, put=put)[0]

    by_git = [path for path in git_changed(command, cwd)[0] if not no_put.holds_run_value(path)]
    known = [*named_with_folders(command, cwd, put=True)[0], *by_argument(True), *by_git]
    return known, [*write_targets(command, cwd), *by_argument(False)]


def reaches_closed(tool: str, args: dict, cwd: str, closed: closed_files.ClosedFiles) -> bool:
    """Whether a call reaches a closed file: a tool that names it, a Grep of a folder that holds it, a
    command (command_reaches_closed). A Glob lists names, so it reaches one only where it starts at it
    or spells it out."""
    if tool == "Bash":
        return command_reaches_closed(args.get("command", ""), cwd, closed)
    folder = real(args.get("path") or cwd, cwd)
    if tool == "Glob":
        spelled = code_walks.fixed_front(str(args.get("pattern") or ""))
        return closed.closes(folder) or closed.closes(real(spelled, str(folder)))
    if tool == "Grep":
        return closed.closes(folder) or closed.held_under(folder)
    if tool in READS or tool in WRITES or tool == "NotebookRead":
        return any(closed.closes(real(args[key], cwd)) for key in ("file_path", "notebook_path", "path")
                   if args.get(key))
    # Any other tool handed a file: an upload names it by its path.
    out = outgoing_module()
    written_out = [real(text, cwd) for text in out.strings(args)
                   if text.startswith(("/", "~")) and "\n" not in text and len(text) < NAME_LIMIT]
    return any(map(closed.closes, [*written_out, *out.local_files(args, cwd)]))


def command_reaches_closed(command: str, cwd: str, closed: closed_files.ClosedFiles) -> bool:
    """Whether a Bash command reaches a closed file: one it or the code it runs names, matches by a glob,
    writes or removes; or a folder holding one that it reads every file under, moves, removes, links or
    packs. A glob that matches more than are looked at reaches one by what it can match
    (ClosedFiles.reached_by). The line is read as written and again with the variables it sets to a
    literal written out."""
    values = destination_words.known_values(command)
    filled = VARIABLE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), command)
    for line in dict.fromkeys([command, filled]):
        walked = walked_reads(line, cwd)
        written, removed = named(line, cwd)
        taken, landed = taken_whole(line, cwd)
        spelled = [path for name in names_of(line, cwd) for each in [*brace_expanded(name), name.partition("?")[0]]
                   for path in glob_paths(each)]
        if any(map(closed.closes, [*spelled, *walked.files, *written, *removed, *landed])):
            return True
        if any(closed.reached_by(pattern) for pattern, _ in globs_past_looking(line, cwd)):
            return True
        folders = [*recursive_reads(line, cwd), *walked.folders,
                   *((folder, []) for folder in [*removed, *taken])]
        # A walk that follows links names the files they lead to beside its folders.
        if any(closed.held_under(folder, excluded) and tracked_under(folder, excluded, closed.closes)
               or os.path.isfile(folder) and closed.closes(folder)
               for folder, excluded in folders):
            return True
    return False


def taken_whole(command: str, cwd: str, depth: int = 0) -> tuple[list[Path], list[Path]]:
    """(the folders a command takes whole, besides those a walk is told of (recursive_reads): what `ln`
    links to, and what an archive program packs, from the folder `-C` has moved it to (packed_from);
    the files a copy or a move lands in a folder it is given, by their own names)."""
    written = spell_home(command)
    line, _ = split_heredocs(written)
    standing = Standing(cwd, line=line)
    folders: list[Path] = []
    files: list[Path] = []
    for words, _, _, ended_by in read_steps(line, written=written):
        rest, lines, nested = program_words(words)
        inner = [*lines, *map(shlex.join, nested)]
        places = standing.of_call(words)
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            tool, args = os.path.basename(rest[0]), rest[1:]
            operands = _operands(args, set())
            if SHELL_CODE.fullmatch(tool):
                inner += code_options.first_code(tool, args)
            for here in places:
                if tool in LINK_NAMES:
                    folders += [path for word in (operands[:-1] if len(operands) > 1 else operands)
                                for each in brace_expanded(word) for path in taken_paths(each, here)]
                folders += [path for place, folder in packed_from(tool, args, here, line)
                            for each in brace_expanded(args[place]) for path in taken_paths(each, folder)]
                if tool in registry.names_with("writes", operand="last", remote=None) and len(operands) > 1:
                    landing = real(operands[-1], here)
                    if os.path.isdir(landing):
                        files += [landing / os.path.basename(source.rstrip("/")) for source in operands[:-1]
                                  if os.path.basename(source.rstrip("/")) not in ("", ".", "..")]
        for code in inner if depth < NESTED else []:
            for here in places:
                found = taken_whole(code, here, depth + 1)
                folders += found[0]
                files += found[1]
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return folders, files


def mark_passed_reads(session: str, areas) -> None:
    """Mark the session with what it read while the guard could not judge: fail_closed.py keeps each
    read it passed then, one file each. One that cannot be counted now counts as a read inside every
    area."""
    # The folder is fail_closed.passed_reads, spelled again: the fail_closed.py that runs is a copy
    # outside the clone, which may be older than this file.
    records = sorted((STATE / "unjudged" / re.sub(r"[^\w-]", "_", session)).glob("*.json"))
    found: set[str] = set()
    for record in records:
        try:
            found |= areas_of_read(json.loads(record.read_text()), areas)
        except FileNotFoundError:
            continue        # a call running at the same time counted it, and saved its mark first
        except Exception:  # noqa: BLE001 — what cannot be counted may be anywhere
            found |= {name for name, _ in areas} - {EXEMPT, NO_AREA}
    if found:
        session_state.add(STATE, session, areas=found)
    for record in records:
        record.unlink(missing_ok=True)


def areas_of_read(event: dict, areas) -> set[str]:
    """The areas a call that only reads (read_only) reads inside, as the marks count them."""
    tool, args, cwd = event["tool_name"], event.get("tool_input") or {}, event.get("cwd") or os.getcwd()
    places: list[Path] = []
    remote: set[str] = set()
    if tool in READS:
        places = without_files(read_places(tool, args, cwd, areas), guard_tab_reads_files(tool, args, cwd))
    elif tool == "Bash":
        command = args.get("command", "")
        calls.judging(command, cwd)
        places = without_files(bash_marks(command, cwd, areas), guard_tab_reads_files(tool, args, cwd))
        remote = remote_marks(command, cwd)
    found = {area_of(p, areas) for p in places} | remote | record_areas(tool, args, cwd)
    return found - {None, EXEMPT, NO_AREA}


def remote_marks(command: str, cwd: str) -> set[str]:
    """The areas of the folders on other machines a command names (scp / rsync / ssh): naming one
    marks the session as naming a folder here does. When those folders cannot be loaded, a command
    that names one raises: which area it reads cannot be told, so it is refused."""
    try:
        roots = corpus_module().load_remote_areas(AREAS)
    except Exception:
        if outgoing_module().remote_paths(command, cwd, SEND_SCAN):
            raise
        return set()
    if not roots:
        return set()
    found = outgoing_module().remote_paths(command, cwd, SEND_SCAN)
    return {a for host, path in found if (a := corpus_module().remote_area(host, path, roots))}


def upto_break(words: list[str]) -> list[str]:
    breaks = outgoing_module().SHELL_BREAK
    return words[:next((i for i, w in enumerate(words) if w in breaks), len(words))]


def git_valued() -> frozenset[str]:
    """git options that take a value before the subcommand (`git -C dir -c k=v push`)."""
    return registry.words_of("git", "reads", "option", position="global") | registry.value_arguments("git")


def sends_of(command: str, cwd: str) -> list[tuple[Path, list[str]]]:
    """Every send in a command whose folder can be read (see send_places)."""
    return list(send_places(command, cwd)[0])


def program_folders(command: str, cwd: str) -> dict[str, list[str]]:
    """(by its name) the folders a command line stands in where it runs each program, following `cd`."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    standing = Standing(cwd, line=line)
    found: dict[str, list[str]] = {}
    for words, _, _, ended_by in read_steps(line, written=written):
        rest, _, _ = program_words(words)
        places = standing.of_call(words)
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            found.setdefault(os.path.basename(rest[0]), []).extend(places)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return found


@functools.lru_cache(maxsize=None)     # asked for the sends of git and for the rest
def code_lines(command: str, cwd: str) -> tuple[tuple[str, str], ...]:
    """(the command line, the folder the code is run from) for each command that code run by `command` runs, and each
    that those run in turn (code_git), each line once. A line the code runs from another folder starts with a `cd`."""
    found: dict[tuple[str, str], None] = {}
    asked = [(command, cwd)]
    read: set[tuple] = set()
    for _ in range(NESTED):
        lines = [each for line, here in asked for each in lines_of_code(line, here) if each not in found]
        found.update(dict.fromkeys(lines))
        asked = []
        for line, here in dict.fromkeys(lines):
            if (key := (here, *code_read_of(line))) not in read:
                read.add(key)
                asked.append((line, here))
    return tuple(found)


def one_line_a_read(lines: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    """The first of the lines of code_lines that have the same code read from the same folder (code_read_of)."""
    kept: dict[tuple, tuple[str, str]] = {}
    for line, here in lines:
        kept.setdefault((here, *code_read_of(line)), (line, here))
    return tuple(kept.values())


def code_read_of(line: str) -> tuple[str, ...]:
    """What tells the code a line runs apart from another's: the line, or, where an interpreter or a shell starts a file
    of code with words that tell nothing (code_git.words_tell), the words up to the file."""
    import code_git
    try:
        words = shlex.split(line)
    except ValueError:
        return (line,)
    at = next((at for at, word in enumerate(words) if word.endswith((".py", ".sh"))), None)
    if not at or calls.language_of(os.path.basename(words[at - 1])) not in ("python", "shell") \
            or code_git.words_tell(tuple(words[at + 1:])) \
            or any(word in outgoing_module().SHELL_BREAK for word in words[at + 1:]):
        return (line,)
    return tuple(words[:at + 1])


def lines_of_code(command: str, cwd: str) -> list[tuple[str, str]]:
    """code_lines, of the code `command` runs itself."""
    import code_git   # only a session with marks that runs code
    runs: list[tuple[code_git.Run, str]] = []
    for code, words, here, source in python_runs(command, cwd, filled=True):
        words = words[1:] if words[:1] == ["-"] else words      # `python3 - a b`: the code's words start at `a`
        if not code_git.is_parsed(code):        # Python that does not parse here, which another Python may still run
            said = code_git.unparsed_runs(code, [text for text, whole in literals(code) if whole], python=True)
        else:
            said = code_git.python_runs(code, str(source[0]) if source else None, tuple(words))
        runs += [(run, here) for run in said]
    others = [each for each in handed_code(command, cwd) if calls.language_of(each[0]) != "python"]
    stands = program_folders(command, cwd) if others else {}
    for program, code, start in others:
        said = code_git.unparsed_runs(code, code_command_lines(program, code))
        runs += [(run, here) for here in dict.fromkeys(stands.get(program) or [start]) for run in said]
    return [(code_git.command_line(run, here), here) for run, here in runs]


def code_sends(command: str, cwd: str) -> tuple[list[tuple[Path, list[str], str]], list[str]]:
    """(the commits, pushes and gh sends of the commands that code run by `command` runs, each as (the repository, the
    arguments naming its destination, the command line it was read from), what leaves the folder or the address of one
    untold): each line (code_lines) is read by send_places, as a typed line is."""
    found: list[tuple[Path, list[str], str]] = []
    unread: list[str] = []
    for line, here in code_lines(command, cwd):
        sends, unreadable, *_ = send_places(line, here)
        found += [(target, args, line) for target, args in sends]
        unread += unreadable
    return found, unread


def clone_of_worktree(place: Path, clones: tuple[Path, ...] | None = None, *,
                      as_written: bool = False) -> Path | None:
    """The deployed clone of the guard (or of `clones`) a folder lies in a worktree of, or None: the `.git` file
    at the top of the worktree leads into the clone's `.git/worktrees` (a worktree shares the clone's refs and
    settings). The two are compared in whatever case either is spelled, `as_written` letter for letter: for a yes
    that does not refuse."""
    clones = deployed_clones(str(Path.home())) if clones is None else clones
    for folder in (place, *place.parents):
        marker = folder / ".git"
        if marker.is_dir():
            return None
        if marker.is_file():
            try:
                text = marker.read_text(errors="replace")
            except OSError:
                return None
            if not text.startswith("gitdir:"):
                return None
            gitdir = real(text.partition(":")[2].strip(), str(folder))
            below = holds_as_written if as_written else holds_below
            return next((clone for clone in clones if below(real(clone / ".git" / "worktrees"), gitdir)), None)
    return None


@functools.lru_cache(maxsize=None)
def guard_source(path: Path) -> bool:
    """Whether a file lies in a deployed clone of the guard, or in a worktree git lists of one: the `.git` file at
    the top of the worktree leads to an entry of the clone that leads back to it."""
    path = real(path)
    if any(holds_as_written(clone, path) for clone in deployed_clones(str(Path.home()))):
        return True
    if clone_of_worktree(path.parent, as_written=True) is None:
        return False
    marker = next(folder / ".git" for folder in path.parents if (folder / ".git").is_file())
    gitdir = real(marker.read_text(errors="replace").partition(":")[2].strip(), str(marker.parent))
    try:
        return real((gitdir / "gitdir").read_text(errors="replace").strip(), str(gitdir)) == real(marker)
    except OSError:
        return False


def named_outside_clone(name: str, folders: Sequence[Path]) -> bool:
    """Whether the file a git call names lies outside every deployed clone of the guard, from each folder the call
    may run in: spelled out, with no variable and no glob."""
    if not name or UNKNOWN.search(name) or GLOB.search(name):
        return False
    return not any(in_guard_clone(real(os.path.expanduser(name), str(folder))) for folder in folders)


def named_in_clone(name: str, folders: Sequence[Path]) -> bool:
    """Whether the folder a git call names lies in a deployed clone of the guard from any folder the call may run
    in, read as a written path is: a substitution that only prints a word is that word, and a part not told is
    taken as a name, so the folders spelled ahead of it still count."""
    return any(in_guard_clone(real(os.path.expanduser(as_printed(name)), str(folder))) for folder in folders)


def clone_git_refusal(command: str, cwd: str) -> str | None:
    """Why a command's git changes a deployed clone of the guard (`deployed_clones`), or None: a `git clone` that
    names a folder in one, wherever it runs, a git that runs
    in one (`-C`, `--git-dir`, `--work-tree`, `GIT_DIR`, `GIT_WORK_TREE`, `cd`) and changes what the guard runs
    from or what its deployment reads, one that runs in a worktree of one and changes what the worktree
    shares with it (clone_git.clone_git_change), and a push whose destination is one or a worktree of one
    (clone_push_destination), whatever ref it writes."""
    clones = deployed_clones(str(Path.home()))
    if not clones:
        return None
    # A setting a variable of the line gives may name a program as `-c` may.
    injected = gives_git_config(command)
    for places, sub, rest, settings in send_places(command, cwd)[4]:
        folders = [real(place) for place in places]
        if sub == "clone" and (into := next((each for each in clone_git.clone_folders(rest)
                                             if named_in_clone(each, folders)), None)):
            return f"git clone into the guard's clone ({into})"
        if any(in_guard_clone(folder) for folder in folders):
            where, worktree = "the guard's clone", False
        elif any(clone_of_worktree(folder) for folder in folders):
            where, worktree = "a worktree of the guard's clone", True
        else:
            continue
        change = functools.partial(clone_git.clone_git_change, sub, rest, worktree=worktree,
                                   lands_outside=functools.partial(named_outside_clone, folders=folders))
        if what := change(configured=bool(settings) or injected):
            reason = what if what == clone_git.UNKNOWN_CHANGE else f"it changes {what}"
            hint = "" if change(configured=bool(settings)) else split_calls_hint(command)
            return f"git {sub} in {where} ({reason}){hint}"
    for target, arguments in sends_of(command, cwd):
        if (place := clone_push_destination(target, arguments)) is not None:
            return f"git push into the guard's clone ({place})"
    return None


#: Seconds `ssh -G` may take: it reads ssh's settings and connects nowhere.
SSH_SETTINGS_TIMEOUT_S = 1.0
#: A host name that can be handed to ssh: not read as an option, and nothing a `Match exec` of its settings,
#: which puts the name into a shell's line, would run.
SSH_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def ssh_hostname(host: str) -> str:
    """The host ssh connects to for a name (`Host gh-work` / `HostName github.com`), as `ssh -G` reads it out of
    ssh's settings, or the name as it is when ssh does not say."""
    import subprocess

    if not SSH_HOST.fullmatch(host):
        return host
    try:
        done = subprocess.run(["ssh", "-G", "--", host], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              timeout=SSH_SETTINGS_TIMEOUT_S)
    except (OSError, ValueError, subprocess.SubprocessError):
        return host
    names = [line.split(None, 1)[1] for line in done.stdout.splitlines() if line.startswith("hostname ")]
    return names[0] if done.returncode == 0 and names else host


#: The options of `command` that only say what a name stands for.
LOOKS_UP = re.compile(r"-p*[vV][pvV]*")


def only_looked_up(leading: list[str]) -> bool:
    """Whether the words before a program ask only what its name stands for (`command -v python3`), so that
    nothing is started."""
    return any(word == "command" and LOOKS_UP.fullmatch(option) for word, option in zip(leading, leading[1:]))


@functools.lru_cache(maxsize=None)
def python_imports_of(command: str, cwd: str, depth: int = 0,
                      outer: tuple[str, ...] = ()) -> tuple[calls.python_imports.Imported, ...]:
    """What each Python call a command makes runs beside its own code, following where the command stands, a shell's
    `-c` string and a shell script it runs included (as ran_scripts_with_arguments walks them). `outer`: the lines
    that hand `command` on, whose PYTHONPATH reaches it."""
    found: list[calls.python_imports.Imported] = []
    outer = (command, *outer)
    for handed, words, leading, places, fed in calls_of_line(command, cwd):
        for code in handed if depth < NESTED else []:
            for here in places:
                found += python_imports_of(code, here, depth + 1, outer)
        looked_up = only_looked_up(leading)
        for here in places if words else ():
            reading = calls.read(Call(tuple(words), here, fed, calls.python_imports.pythonpath_of(outer, here)))
            if reading.imports != calls.python_imports.NOTHING and not looked_up:
                found.append(reading.imports)
            for code in (*shells_of(reading, words, (*reading.sources, *reading.startup)),
                         *reading.handed_lines) if depth < NESTED else []:
                found += python_imports_of(code, here, depth + 1, outer)
    return distinct(found)


def calls_of_line(command: str, cwd: str) -> Iterator[tuple[list[str], list[str], list[str], tuple[str, ...],
                                                            tuple[str, ...]]]:
    """For each command of a line, following where the line stands: the command lines it hands on, its program and
    words (none where it only moves), the words before the program, the folders it stands in and what files feed it."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    steps = read_steps(line, written=written)
    standing = Standing(cwd, line=line)
    for index, (words, redirects, _, ended_by) in enumerate(steps):
        rest, lines, nested = program_words(words)
        places = standing.of_call(words)
        leading = words[:len(words) - len(rest)]
        if rest and standing.move(os.path.basename(rest[0]), rest[1:]):
            rest = []
        fed = tuple(fed_files(steps, index, standing.here)) if rest else ()
        yield [*lines, *map(shlex.join, nested)], rest, leading, places, fed
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()


def shells_of(reading: calls.CallReading, words: list[str], sources: tuple[calls.Source, ...]) -> list[str]:
    """The text of each shell script among `sources`, and the string a shell is handed as its code."""
    shells = [source.text for source in sources if SHELL_CODE.fullmatch(source.program)]
    if reading.on_disk is None and SHELL_CODE.fullmatch(os.path.basename(words[0])):
        shells += code_options.first_code(os.path.basename(words[0]), words[1:])
    return shells


@functools.lru_cache(maxsize=None)
def scripts_run(command: str, cwd: str, depth: int = 0) -> tuple[str, ...]:
    """The text of each shell script and `-c` string a command runs, and of what those run in turn. A variable one of
    them sets reaches the calls it makes, as one set on the line does. It asks for no imports: they ask for this."""
    found: list[str] = []
    for handed, words, _, places, fed in calls_of_line(command, cwd) if depth < NESTED else ():
        for code in handed:
            for here in places:
                found += [code, *scripts_run(code, here, depth + 1)]
        for here in places if words else ():
            reading = calls.read(Call(tuple(words), here, fed))
            for code in shells_of(reading, words, reading.sources):
                found += [code, *scripts_run(code, here, depth + 1)]
    return tuple(dict.fromkeys(found))


calls.line.scripts_run = scripts_run


def standard_imports_hold() -> bool:
    """Whether each standard module the Python calls of the line being judged import is the standard one
    (code_writes.python.standard_imports_hold); no when no line is judged."""
    judged = calls.line.current()
    return judged is not None and not stands_in_for_standard(judged.command, judged.here)


@functools.lru_cache(maxsize=None)
def stands_in_for_standard(command: str, cwd: str) -> bool:
    """Whether a Python call of a command may run a file of this machine where its code imports a standard module:
    a folder it looks in holds a file or package under such a name (`json.py`; `selectors.py`, which `import
    subprocess` imports), its startup or an import of it leads to a local file, or nothing tells where it looks.
    Read once a command: no file changes while it is judged."""
    if not stands_where_told(command, cwd):
        return True
    imported = python_imports_of(command, cwd)
    if not imported or any(found.files or found.unreadable for found in imported):
        return True
    folders = {spot.parent for found in imported for spot in found.candidates}
    # Python looks beside the file a link leads to, not beside the link
    folders |= {real(source.file).parent for source, _ in ran_scripts_with_arguments(command, cwd) if source.file}
    return any(holds_standard_name(folder) for folder in folders)


#: A `cd` to a folder written out, at the head of a command line.
LEADING_CD = re.compile(r"\s*cd[ \t]+([\w~./][\w~./+@-]*)[ \t]*(?:&&|;|\n)")
#: What moves a call to another folder, or has Python taken from elsewhere, where the reading may not follow it.
MAY_MOVE = later_pattern(r"(?<![\w-])(?:cd|chdir|pushd|popd|eval|source)(?![\w-])|(?:\A|[;&|(\n])\s*\.\s"
                      r"|(?<!\S)(?:-[A-Za-z]*C|--chdir|--directory|--cwd|-execdir|-okdir)"
                      r"|PYTHON(?:HOME|USERBASE|PYCACHEPREFIX|PLATLIBDIR)")


def stands_where_told(command: str, cwd: str) -> bool:
    """Whether every call of a command stands in a folder the reading is sure of: nothing moves it (MAY_MOVE), in
    the line or in a shell script it runs, but a `cd` at the head of the line to a folder that is there."""
    lead = LEADING_CD.match(command)
    if lead and not os.path.isdir(os.path.join(cwd, os.path.expanduser(lead[1]))):
        return False
    texts = [command[lead.end():] if lead else command,
             *(source.text for source, _ in ran_scripts_with_arguments(command, cwd)
               if SHELL_CODE.fullmatch(source.program))]
    return not any(MAY_MOVE.search(text) for text in texts)


def holds_standard_name(folder: Path) -> bool:
    """Whether a folder holds a module file or a package named as a module of the standard library, or cannot be
    listed (a zip on PYTHONPATH)."""
    try:
        entries = list(os.scandir(folder))
    except FileNotFoundError:
        return False
    except OSError:
        return True
    for entry in entries:
        name, _, rest = entry.name.partition(".")
        if name not in sys.stdlib_module_names:
            continue
        if rest.rpartition(".")[2] in ("py", "pyc", "so", "pyd"):
            return True
        if not rest and any(Path(entry.path).glob("__init__.*")):
            return True
    return False


code_writes.python.standard_imports_hold = standard_imports_hold


def arrives_on(candidate: Path, arrival: Arrival) -> bool:
    """Whether what `arrival` puts in place may be `candidate`, a file Python would run."""
    spots = (candidate, *candidate.parents) if arrival.whole_tree else (candidate,)
    place = str(arrival.place)
    return any(compared_names(spot) == compared_names(Path(place))
               or Path(str(spot).casefold()).match(place.casefold()) for spot in spots)


def unread_and_written(place: object) -> str:
    """The refusal of a command that writes where a file it runs unread was compared with what was installed."""
    return (f"python would run a large installed file unread, and the same command writes under its site-packages "
            f"({place}): write there in one command and run Python in the next, so the file is compared as it runs")


def unread_python_refusal(command: str, cwd: str) -> str | None:
    """Why Python code a command runs would run what the guard has not read, or None: a file it imports, or its startup
    reads, is one the command writes itself, or one that cannot be read."""
    candidates: set[Path] = set()
    sealed: set[Path] = set()
    for found in python_imports_of(command, cwd):
        if found.unreadable:
            why, _, remedy = found.unreadable[0].partition(": ")
            return f"python would run what cannot be read ({why})" + (f": {remedy}" if remedy else "")
        candidates.update(map(real, found.candidates))
        sealed.update(map(real, found.sealed))
    # what Python code runs (`subprocess.run(["python3", "-m", "x"])`) looks for its files where a typed line does.
    # A word the code does not hold reads as `_` (commands_run), and names no file: two of them are not one file.
    for program, code, here in handed_code(command, cwd):
        if calls.language_of(program) == "python":
            for line in code_writes.python.commands_run(code):
                for found in python_imports_of(line, here):
                    candidates.update(real(each) for each in found.candidates
                                      if all(part.partition(".")[0] != "_" for part in Path(each).parts))
                    sealed.update(map(real, found.sealed))
    if not candidates and not sealed:
        return None
    # a file written in another case is the file Python reads where one stands: compared as the disk would take them
    named = set(map(compared_names, candidates))
    written, _, orders = named_with_folders(command, cwd)
    certain: set[Path] | None = None
    for path in map(real, written):
        if any(holds(folder, path) for folder in sealed):
            return unread_and_written(path)
        if compared_names(path) in named:
            return (f"python would run a file the same command writes ({path}): write the file in one command "
                    f"and run it in the next, so what runs can be read")
        # A package's folder put in place brings its `__init__.py`; `*.pth` stands for every such file of the folder.
        # A folder that code only hands to a command it runs (`subprocess.run(["flake8", "scripts"])`) is not put in
        # place by it as far as the table says: the command may write there, which is not a write of the line.
        if compared_names(path / "__init__.py") in named \
                or (path.suffix.lower() == ".pth" and compared_names(path.parent / "*.pth") in named):
            if certain is None:
                certain = set(map(real, named_with_folders(command, cwd, operands=False)[0]))
            if path in certain:
                return (f"python would run a file the same command writes ({path}): write the file in one command "
                        f"and run it in the next, so what runs can be read")
    for arrival in (each for order in orders for each in order.arrivals):
        if any(holds_below(folder, Path(arrival.place)) or arrives_on(folder, arrival) for folder in sealed):
            return unread_and_written(arrival.place)
        if any(arrives_on(candidate, arrival) for candidate in candidates):
            return (f"python would run a file the same command may put in place ({arrival.place}): put the files in "
                    f"place in one command and run Python in the next, so what runs can be read")
    return None


def gives_git_config(command: str) -> bool:
    """Whether a variable the line sets gives git settings (GIT_CONFIG_*; NOSYSTEM gives none)."""
    return any(name.startswith("GIT_CONFIG_") and name != "GIT_CONFIG_NOSYSTEM" for name in variables_set(command))


def public_ref_refusal(command: str, cwd: str) -> str | None:
    """Why a command moves by hand what the table of public text is read at, or None: in a folder the table is read
    from (background.txt, corpus-scan.py public_roots) or a worktree of a repository there, a git that writes
    `refs/remotes/origin/*` or points origin at a folder of this machine (clone_git.public_ref_change), a push into
    its remote-tracking refs, a `git config -f` of its settings, and a write to a file that holds refs or settings. A fetch of the URL the repository there has for
    origin is a fetch of origin. The folders are read only for such a command."""
    roots = functools.cache(lambda: tuple(map(real, corpus_module().public_roots(guard_places.setting("background.txt")))))

    def read_from(folder: Path) -> bool:
        return any(holds(root, folder) for root in roots()) or bool(clone_of_worktree(folder, roots()))

    def changed(folder: Path, sub: str, rest: tuple[str, ...], settings: tuple[str, ...]) -> str | None:
        if not read_from(folder):
            return None
        origin = git_config(folder, "--get", "remote.origin.url")
        if what := clone_git.public_ref_change(sub, rest, origin=origin, settings=settings, ssh_hostname=ssh_hostname):
            return f"git {sub} in a repository the table of public text is read from (it changes {what})"
        return None

    injected = gives_git_config(command)
    for places, sub, rest, settings in send_places(command, cwd)[4]:
        # settings a variable gives may send a fetch anywhere, and the words do not show where
        if injected and sub in ("fetch", "pull") and any(map(read_from, map(real, places))):
            return (f"git {sub} in a repository the table of public text is read from, under settings a variable of "
                    "the line gives (GIT_CONFIG_*)")
        if sub == "push" and any(map(read_from, pushed_into_tracking(places, rest))):
            return "git push into the remote-tracking refs of a repository the table of public text is read from"
        if sub == "config" and (named := config_file_named(rest)):
            # `git config -f <repository>/.git/config` writes that repository's settings, wherever it runs
            file, words = named
            for folder in places:
                if (repo := holder_of_refs(real(file, str(folder)))) is not None \
                        and (why := changed(repo, sub, words, settings)):
                    return why
            continue
        if not clone_git.public_ref_change(sub, rest, settings=settings):
            continue
        if why := next((why for folder in map(real, places) if (why := changed(folder, sub, rest, settings))), None):
            return why
    if ".git" in command:
        for target in write_targets(command, cwd):
            if (repo := holder_of_refs(target)) is not None and read_from(repo):
                return f"a write to {target.name} in a repository the table of public text is read from"
    return None


def public_ref_file_refusal(args: dict, cwd: str) -> str | None:
    """Why an Edit or a Write of a file that holds refs may not go there, or None (public_ref_refusal)."""
    target = real(args.get("file_path") or args.get("notebook_path") or "", cwd)
    if (repo := holder_of_refs(target)) is None:
        return None
    roots = map(real, corpus_module().public_roots(guard_places.setting("background.txt")))
    if not any(holds(root, repo) for root in roots):
        return None
    return f"{target.name} in a repository the table of public text is read from"


def config_file_named(rest: tuple[str, ...]) -> tuple[str, tuple[str, ...]] | None:
    """(the file `-f` / `--file` of a `git config` names, the other words), or None where it names none."""
    for at, word in enumerate(rest):
        if word in ("-f", "--file") and at + 1 < len(rest):
            return rest[at + 1], (*rest[:at], *rest[at + 2:])
        if word.startswith("--file="):
            return word[7:], (*rest[:at], *rest[at + 1:])
    return None


def holder_of_refs(target: Path) -> Path | None:
    """The repository whose `.git/packed-refs`, `.git/refs/remotes/...` or settings file the path is, or None."""
    for folder in target.parents:
        if folder.name.casefold() == ".git":
            below = [part.casefold() for part in target.relative_to(folder).parts]
            held = below in (["packed-refs"], ["config"], ["config.worktree"]) or below[:2] == ["refs", "remotes"]
            return folder.parent if held else None
    return None


def pushed_into_tracking(places: Sequence, rest: Sequence[str]) -> list[Path]:
    """The folders of this machine whose remote-tracking refs a `git push` of these words may write: it mirrors, or a
    refspec's destination (its own name where no `:` gives one) is or may match `refs/remotes/...`, and the repository
    it names, read as git reads the words and the remotes, is a folder."""
    words = [str(word) for word in rest]
    kinds = list(push_options.words_of(words))
    written = [spec.removeprefix("+").partition(":") for kind, spec in kinds if kind == "refspec"]
    if ("option", "--mirror") not in kinds and not any(into_tracking(right if colon else left)
                                                       for left, colon, right in written):
        return []
    here = real(places[0])
    folders = []
    for url in push_urls(here, push_options.remote(words)):
        address = url.removeprefix("file://")
        if address and "://" not in address and not re.match(r"^(?:[\w.-]+@)?[\w.-]{2,}:", address):
            folders.append(real(address, str(here)))
    return folders


def into_tracking(name: str) -> bool:
    """Whether the destination of a refspec is a remote-tracking ref, or a pattern that may match one."""
    head, star, _ = name.partition("*")
    return name.startswith(("refs/remotes/", "remotes/")) or bool(star) and "refs/remotes/".startswith(head)


def clone_push_destination(target: Path, arguments: list[str]) -> Path | None:
    """The deployed clone of the guard, or the worktree of one, a push lands in, or None: its destination as
    send_places reads it (`--dest`, a remote's name already turned into its URL) is a path or a `file://` URL
    that leads there. A destination on a host lands in no folder of this machine."""
    if arguments[:1] != ["--dest"] or len(arguments) < 2:
        return None
    written = arguments[1].removeprefix("file://")
    if "://" in written or re.match(r"^[\w.-]+@[\w.-]+:", written):
        return None
    place = real(written, str(target))
    return place if in_guard_clone(place) or clone_of_worktree(place) is not None else None


#: An assignment of mktemp's output left unquoted (`T=$(mktemp -d)`), which splits into words at its spaces.
UNQUOTED_MKTEMP = re.compile(r"(?<![\w\"'])([A-Za-z_][A-Za-z0-9_]*=)(\$\(\s*mktemp\b[^()`$\"']*\)|`\s*mktemp\b[^`$\"']*`)")
#: A word that is the whole of a command substitution running mktemp (`$(mktemp -d)`, `` `mktemp -d -t x` ``).
MKTEMP_WORD = re.compile(r"\$\(\s*(mktemp\b[^()`$]*)\)|`\s*(mktemp\b[^()`$]*)`")


#: `$(cd -P "$(mktemp -d)" && pwd)`: the folder mktemp makes, spelled with its links followed.
RESOLVED_MKTEMP = re.compile(r"""\$\(\s*cd(?:\s+-P)?(?:\s+--)?\s+("?)\$\(\s*(mktemp\b[^()`$"';&|\n]*)\)\1\s*&&\s*pwd(?:\s+-P)?\s*\)""")


def plain_mktemp(command: str) -> str:
    """The command with each RESOLVED_MKTEMP of a new folder (`mktemp -d`) written as `$(mktemp -d)`,
    which names the same folder. One made where the command stands is left as written: the full path
    holds when the command moves, the name mktemp prints does not."""
    def plain(m: re.Match) -> str:
        made = f"$({m.group(2)})"
        return made if os.path.isabs(fresh_folder(made) or "") else m.group(0)
    return RESOLVED_MKTEMP.sub(plain, command)


#: A name a shell text gives a value (`D=`, `D+=`), and the value: a whole mktemp substitution, a quoted string or a word.
GIVEN_VALUE = later_pattern(r"""(?<![\w$.{-])([A-Za-z_]\w*)\+?="""
                         r"""("\$\(\s*mktemp\b[^()`$;&|<>\n]*\)"|\$\(\s*mktemp\b[^()`$;&|<>\n]*\)|"[^"\n]*"|[^\s;&|()<>"']*)""")
#: Where a command of a shell text starts.
_AT_COMMAND = r"(?:^|[;&|({]|\b(?:do|then|else|if|while|until)\b)[ \t]*"
#: The other ways a shell text sets a name, each where a command starts: a loop's, what a `read` and its like name,
#: `printf -v`, `${D:=x}` and arithmetic.
SET_OTHERWISE = later_pattern(
    _AT_COMMAND + r"(?:for|select)[ \t]+([A-Za-z_]\w*)"
    r"|" + _AT_COMMAND + r"(?:[A-Za-z_]\w*=\S*[ \t]+)*(?:read|mapfile|readarray|unset|getopts)\b([^\n;|&)<]*)"
    r"|\bprintf[ \t]+-v[ \t]+([A-Za-z_]\w*)|\$\{([A-Za-z_]\w*):?=|\(\(([^)\n]*)", re.M)
#: What may set a variable under another name, so that no count of its own assignments tells: `eval`, a name reference.
SETS_UNDER_ANOTHER_NAME = re.compile(r"\beval\b|\b(?:declare|local|typeset)[ \t]+-[A-Za-z]*n")
#: A variable and the words spelled after it (`"${D}/sub"`), and nothing else.
UNDER_VARIABLE = re.compile(r'"?\$\{?([A-Za-z_]\w*)\}?((?:/[\w.+-]*)*)"?')


def mktemp_values(command: str, cwd: str) -> dict[str, str]:
    """(by name) the new folder a variable of a shell text holds, for a variable the text decides once, by the output
    of `mktemp -d` alone (plain_mktemp's spelling with its links followed included), and the path under such a folder
    for one it decides once from that variable and words it spells. The folder is not there yet; it lies where mktemp
    makes it (fresh_folder). A name set twice, or also by a `read`, a `for` and their like, is none of them, and nor
    is any where the text runs `eval` or makes a name reference. A file the text reads with `source` is not looked in."""
    text = "\n".join(line for line in command.splitlines() if not line.lstrip().startswith("#"))
    text = split_heredocs(plain_mktemp(text))[0]
    if "mktemp" not in text or SETS_UNDER_ANOTHER_NAME.search(text):
        return {}
    otherwise = {name for found in SET_OTHERWISE.finditer(text)
                 for name in re.findall(r"[A-Za-z_]\w*", " ".join(filter(None, found.groups())))}
    given = list(GIVEN_VALUE.finditer(text))
    decided = collections.Counter(found[1] for found in given)
    values: dict[str, str] = {}
    for found in given:
        name, value = found[1], found[2]
        after = text[found.end():found.end() + 1]
        if decided[name] != 1 or name in otherwise or (after and after not in " \t\n;&|)"):
            continue
        if folder := fresh_folder(value.strip('"')):
            if os.path.isabs(folder):
                values[name] = folder
            elif not re.search(r"\b(?:cd|pushd)\b", text[:found.start()]):
                values[name] = os.path.normpath(os.path.join(cwd, folder))
        elif (under := UNDER_VARIABLE.fullmatch(value)) and under[1] in values and ".." not in under[2].split("/"):
            values[name] = values[under[1]] + under[2]
    return values


def literal_head_folder(value: str) -> str | None:
    """The folder an absolute value that holds a part not read (`/a/b/${TICKET}.log`, `/a/b/$(date)`) is
    spelled to lie in: what stands before the first such part, up to the last `/` of it; so the name the
    value makes is one under that folder, whatever the rest says (as fresh_places reads a new temporary
    folder). None for a value read whole, one that is not absolute (a relative name, one that starts with
    a variable or a substitution), one whose folder is only the root, and one that goes up by a `..` after the
    part not read (`/a/${X}/../../b`): where it comes out is not told."""
    unread = UNKNOWN.search(value)
    if unread is None or not value.startswith("/") or ".." in value[unread.start():].split("/"):
        return None
    return value[:unread.start()].rpartition("/")[0] or None


def kept_roots() -> list[Path]:
    """The folders a name made below a folder may not be taken to lie outside of: the root of each area (not
    `_outside`), the guard's deployed clones and settings, the folders it keeps its marks, word tables, audit
    logs and corpus in, and the agents' folder (a tier's boundary lies in one). AreasBroken when the areas
    cannot be read."""
    roots = [root for name, root in load_areas() if name != NO_AREA]
    roots += [*deployed_clones(str(Path.home())), real(CONFIG)]
    roots += [real(folder) for folder in (guard_places.marks_folder(), guard_places.word_tables_folder(),
                                          guard_places.audit_logs_folder(), guard_places.corpus_folder(),
                                          guard_places.agents_folder()) if folder is not None]
    return roots


def holds_kept_place(folder: str, cache: list[list[Path]]) -> bool:
    """Whether a boundary or a place the guard keeps (kept_roots), or the folder of transcripts, lies strictly
    below `folder`, in any case it is spelled, or is where a link directly in `folder` leads (the name made
    there may be that link: the place it leads to, a folder holding one, or one inside one). A name made there is
    not told to lie outside them (a new temporary folder has none below it, so what lies under it is told). A
    broken areas.txt holds the same. A link deeper down is not looked for. `cache` holds kept_roots once read."""
    where = real(folder)
    try:
        if not cache:
            cache.append(kept_roots())
    except AreasBroken:
        return True
    roots = cache[0]
    return any(lies_below(place, roots) for place in (where, *linked_from(where))) \
        or any(lies_in(place, roots) for place in linked_from(where))


def removal_may_lose(folder: str) -> bool:
    """Whether a removal the reader of Python would read at `folder` alone, not at every folder its names stand for,
    may lose a place the guard keeps: one of kept_roots, the table of the tabs' conversations or the installed hooks
    is `folder` or lies below it, or is where a link in it leads (holds_kept_place), or a file closed to every
    session lies below it (closed.txt). A folder not told from the root stands wherever the command runs, and may; so
    may any while areas.txt or closed.txt cannot be read."""
    if not os.path.isabs(os.path.expanduser(folder)):
        return True
    try:
        places = kept_roots()
        closed = closed_files.ClosedFiles.load(CLOSED)
    except (AreasBroken, closed_files.ClosedFilesBroken):
        return True
    table, root = guard_places.tab_bindings(), guard_places.platform_root()
    moves = guard_places.tier_moves()
    places += [*installed_hooks(), *(real(kept_file) for kept_file in (table, moves) if kept_file)]
    if root:    # the machine's own tables stand there, whatever place a variable names for this call
        places.append(real(root / guard_places.CORPUS))
    where = real(folder)
    return any(lies_in(place, [where]) for place in places) or holds_kept_place(folder, [places]) \
        or closed is not None and closed.held_under(where)


code_writes.python.folder_holds_kept_place = removal_may_lose


def held_weight(value: str, cache: list[list[Path]]) -> tuple[tuple[str, str | None], bool]:
    """What HeldValues.writing weighs a value a name held by (calls.shell_assignments.Weigh). Paths written in full
    that go the same way as far as anything is there stand for one another: a write below either meets the same
    boundary and repository. One in or over a boundary or a place the guard keeps (kept_roots, kept) is never let
    go. A word that is no such path (an option, a relative name, words) stands for itself. A broken areas.txt holds
    every path. `cache` holds kept_roots once read."""
    if not value.startswith("/") or re.search(r"[\s$`]", value):
        return (value, None), False
    path = real(value)
    there = next((str(each) for each in (path, *path.parents) if os.path.lexists(each)), os.sep)
    try:
        if not cache:
            cache.append(kept_roots())
    except AreasBroken:
        return (value, None), True
    held = kept(path, None)
    what = held[0] if held else None
    return (there, what), held is not None or lies_in(path, cache[0]) or lies_below(path, cache[0])


def linked_from(folder: Path) -> list[Path]:
    """Where each link directly in `folder` leads, as it is spelled once its links are followed; none for a
    folder that is not there (a link cannot be in it) or cannot be read."""
    try:
        with os.scandir(folder) as entries:
            return [real(Path(entry.path)) for entry in entries if entry.is_symlink()]
    except OSError:
        return []


def lies_below(folder: Path, roots: list[Path]) -> bool:
    """Whether one of `roots`, or the folder of transcripts, lies strictly below `folder` (or the folder holds
    the transcripts), in any case it is spelled."""
    if holds_transcripts(folder, ABOVE_HOME):
        return True
    above = [part.casefold() for part in folder.parts]
    return any(len(root.parts) > len(above) and [part.casefold() for part in root.parts[:len(above)]] == above
               for root in roots)


def lies_in(path: Path, roots: list[Path]) -> bool:
    """Whether `path` is one of `roots` or inside one, in any case it is spelled."""
    below = [part.casefold() for part in path.parts]
    return any(len(below) >= len(root.parts) and below[:len(root.parts)] == [part.casefold() for part in root.parts]
               for root in roots)


#: A redirection among the words of a command (`2>/dev/null`), and one whose file is the word after it.
REDIRECTION_WORD = re.compile(r"(?:\d*|&)[<>]")
BARE_REDIRECTION = re.compile(r"(?:\d*|&)(?:>>?|<)")


def fresh_folder(value: str, *, files_too: bool = False) -> str | None:
    """The folder a variable set to `$(mktemp -d ...)` names, as a path in the folder mktemp makes it in
    (mktemp_parent), or None when the value is not that. The folder is new: no remote, nothing in it but
    what the command puts there. With `files_too`, the file a `$(mktemp ...)` with no `-d` makes is
    named the same way. A path that is not absolute lies in the folder the command stands in, which may
    be inside a repository that was there."""
    m = MKTEMP_WORD.fullmatch(value.strip())
    if not m:
        return None
    try:
        words = shlex.split(m.group(1) or m.group(2))[1:]
    except ValueError:
        return None
    if not files_too and not {"-d", "--directory"} & set(words) \
            and not any(re.fullmatch(r"-[A-Za-z]*d[A-Za-z]*", w) for w in words):
        return None
    parent = mktemp_parent(words)
    if UNKNOWN.search(parent):
        return None
    return str(Path(os.path.expanduser(parent)) / FRESH_FOLDER_NAME)


def mktemp_parent(words: list[str], tmpdir: str = "") -> str:
    """The folder `mktemp` makes its file or folder in, given the words after it: the folder of a
    template that holds a `/`; else the one `-p` or `--tmpdir=` names; else `$TMPDIR` with `-t`, a bare
    `--tmpdir` or no template; else the folder the command stands in (an empty string). `tmpdir` is
    the TMPDIR the line gives the call, over the environment's. Short options
    may be written together (`-dt`, `-dp <folder>`)."""
    named = template = ""
    in_tmpdir = False
    rest = iter(words)
    for word in rest:
        if word in ("|", "||", "&", "&&", ";"):
            break
        if REDIRECTION_WORD.match(word):
            if BARE_REDIRECTION.fullmatch(word):
                next(rest, None)
        elif word.startswith("--tmpdir"):
            named = word.partition("=")[2]
            in_tmpdir = True
        elif word.startswith("-") and not word.startswith("--"):
            for at, letter in enumerate(word[1:], 1):
                if letter == "p":
                    named = word[at + 1:] or next(rest, "")
                    break
                in_tmpdir = in_tmpdir or letter == "t"
        elif not word.startswith("-"):
            template = word
    if "/" in template:
        return os.path.dirname(template)
    if named:
        return named
    if in_tmpdir or not template:
        return tmpdir or os.environ.get("TMPDIR") or "/tmp"
    return ""


class UnreadAddress(str):
    """The word of a `git push` that names where it goes and that the shell fills in as it runs: it stands in
    the second list of send_places among the words that leave a folder unread."""


class BroughtConfig(str):
    """Why what a command brings into a git config of its own may move a push; it stands in the second list of
    send_places in place of the folder the push is made from."""


#: A function, whose words are its own, and a file the script sources, which may set the script's words.
OWN_ARGUMENTS = re.compile(r"(?m)(?:^|[;&|{(])[ \t]*(?:function[ \t]+\S|[A-Za-z_][\w:.-]*[ \t]*\([ \t]*\)|(?:source|\.)[ \t])")
#: A `set` that stands as a command, and the words after it.
SET_COMMAND = re.compile(r"(?m)(?:^|[;&|{(]|\b(?:then|do|else))[ \t]*set[ \t]+([^\n;&|#<>)]*)")
#: Stands for a `$` another shell reads, while the words of the call are put into a script.
KEPT_DOLLAR = "\x01"


def sets_words(code: str) -> bool:
    """Whether a `set` of the script gives it words anew (`set a b`, `set -e -- x`), options apart."""
    for found in SET_COMMAND.finditer(code):
        words = found.group(1).split()
        at = 0
        while at < len(words) and len(words[at]) > 1 and words[at][0] in "-+" and words[at] != "--":
            at += 2 if words[at].endswith("o") else 1        # `-o pipefail`: the option takes a name
        if at < len(words):
            return True
    return False


def handed_texts(source: calls.Source) -> list[str]:
    """The text of a shell script as send_places reads it: with the words the call hands it in place of `$1`,
    `$@` and the rest (calls.arguments.shell_variants), once for every number of words a `shift` inside a
    block may have taken away, so that a send is judged in every folder it may stand in. A `$` in single
    quotes or in a heredoc is another shell's and stays. The script as it is written where the words cannot
    be placed for certain: one that needs quoting, words taken where the text does not say
    (calls.arguments.UNREADABLE, sets_words), or a `$1` that may not be a word of the call (OWN_ARGUMENTS)."""
    words, code = source.arguments, source.text
    if not words or not all(calls.arguments.PLAIN_WORD.fullmatch(word) for word in words) \
            or calls.arguments.UNREADABLE.search(code) or OWN_ARGUMENTS.search(code) or sets_words(code):
        return [code]
    bodies = [(found.line_end + 1, found.body_end) for found in read_heredocs(code)]
    shape = code
    for start, end in bodies:
        shape = shape[:start] + re.sub(r"[^\n]", " ", shape[start:end]) + shape[end:]
    kept = [at for start, end in bodies for at in range(start, end) if code[at] == "$"]
    kept += [found.start() for found in calls.arguments.POSITIONAL.finditer(shape)
             if open_context(shape[:found.start()]) in ("'", "$'")]
    masked = list(code)
    for at in kept:
        masked[at] = KEPT_DOLLAR
    handed = dataclasses.replace(source, text="".join(masked))
    texts, shifted = calls.arguments.shell_variants(handed)
    if shifted:
        texts = [text for taken in range(len(words) + 1)
                 for text in calls.arguments.shell_variants(dataclasses.replace(handed, arguments=words[taken:]))[0]]
    # A word the call does not give leaves `""`: `cd ""` stays where it stands, and an unquoted `cd $X` of the
    # same empty value goes HOME, so both are read.
    texts += [text.replace('""', '"."') for text in texts if text.count('""') > code.count('""')]
    return [text.replace(KEPT_DOLLAR, "$") for text in texts]


def own_tilde_written_out(name: str, value: str, values: dict[str, str]) -> str:
    """The value of `X="${X/#\\~/$HOME}"` when X holds a known word: that word, a leading `~` written out.
    Any other value is given as it is."""
    found = re.fullmatch(r"\$\{" + re.escape(name) + r"/#\\?~/(.*)\}", value)
    home = os.environ.get("HOME", "")
    if not found or name not in values or found.group(1) not in (home, "$HOME", "${HOME}"):
        return value
    held = values[name]
    return home + held[1:] if held.startswith("~") else held


def git_past_nothing(words: list[str]) -> list[str] | None:
    """`words` from their `git` on, where each word before it may be filled with nothing (MAY_BE_NOTHING), so that
    the shell takes `git` for the command; None where they are another command."""
    at = 0
    while at < len(words) and (not words[at] or MAY_BE_NOTHING.fullmatch(words[at])):
        at += 1
    return words[at:] if at and at < len(words) and os.path.basename(words[at]) == "git" else None


#: The variables that tell git which repository and work tree it uses, whatever folder it stands in.
GIT_PLACES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")
#: What may stand inside a name as code spells it, and is gone once a shell has read it.
UNQUOTING = re.compile(r"""\\\n|[\\'"]""")


def repository_at(git_dir: Path) -> Path:
    """The folder a send from `git_dir`'s repository is judged in: the work tree a `.git` lies in, that of the
    main work tree for the git dir of a linked one, else the git dir itself (a bare repository)."""
    linked = git_dir / "commondir"
    if path_checks.kind(linked) is not None:
        try:
            git_dir = real(linked.read_text().strip(), str(git_dir))
        except OSError:
            pass
    return git_dir.parent if git_dir.name == ".git" else git_dir


#: Where a command may start.
STARTS = r"(?:^|[;&|\n({!]|\b(?:then|do|else|time)\b)\s*"
#: What may set any variable anew.
SETS_ANEW = re.compile(STARTS + r"(?:\.|source|eval|read|mapfile|readarray|printf\s+-v)\s")
#: Where a block that may not run, or runs more than once, opens and closes. A closing word counts only where a
#: command starts, outside quotes and comments, so a doubt is read as a block still open.
OPENS_BLOCK = re.compile(STARTS + r"(?:if|for|while|until|case)\s")
CLOSES_BLOCK = re.compile(r"(?:^|[;&\n)}])\s*(?:fi|done|esac)(?=\s*(?:$|[;&|\n)<>]))")
#: An escaped letter or a quoted string.
SPELLED_APART = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*\"""", re.S)
#: `set -e`: a command that fails ends the shell, a `cd` among them.
ERREXIT = re.compile(r"(?:^|[;&\n])\s*set\s+(?:-[A-Za-z]*e[A-Za-z]*|-o\s+errexit)\b")
#: A `cd` with a pipe on either side of it runs in a shell of its own, and moves no other.
PIPED_CD = later_pattern(r"\bcd\b[^;&\n|]*\|(?!\|)|(?<!\|)\|&?[ \t]*cd\b")
#: A command that makes a folder, so that a `cd` to one not there yet finds it, up to where the command ends:
#: the `&` of a redirection (`2>&1`, `&>`) ends none.
MAKES_A_FOLDER = r"\b(?:mkdir|clone|init|worktree\s+add)\b(?:[^;\n&|]|(?<=>)&|&(?=>))*"
#: A `~` the shell writes out as the home folder: it starts a word or the value of a variable, outside quotes.
HOME_TILDE = re.compile(r"(?<![^\s=;&|(<>])~(?=/|[\s;&|)<>]|$)")


#: A substitution that gives a folder which is there as the command runs: one it has just made, the script's own,
#: or one a `cd` of its own has reached. Nothing may stand behind it in the same word.
SURE_FOLDER = re.compile(
    r"""["']?(?:\$\(|`)\s*(?:mktemp\b[^()`\n]*\s-[A-Za-z]*d\b[^()`\n]*"""
    r"""|dirname\s+(?:--\s+)?["']?\$\{?(?:0\b|BASH_SOURCE)[^()`\n]*"""
    r"""|cd\s[^\n;]*?&&\s*pwd(?:\s+-[LP])?\s*)(?:\)|`)["']?(?=[\s;&|)]|$)""")


def holds_a_sure_folder(written: str, command: str) -> bool:
    """Whether `written` is a variable, or folders above it, and every value `command` gives it is a SURE_FOLDER."""
    word = re.fullmatch(r"""["']?\$\{?([A-Za-z_]\w*)\}?["']?(?:/\.\.)*""", written)
    if not word:
        return False
    given = [found.end() for found in re.finditer(rf"(?<![\w$]){word[1]}=", command)]
    return bool(given) and all(SURE_FOLDER.match(command, at) for at in given)


@functools.lru_cache(maxsize=None)
def sets_unread(name: str, command: str) -> bool:
    """Whether `command` may give `name` a value no reading tells: by a builtin that writes into it (`read W`), in a
    line it hands on (`eval "W=/b"`), or where what is set cannot be followed (`source`, `read "$n"`). A builtin that
    names other variables (`read line`) does not. A command that cannot be read through may."""
    told = list(shell_assignments.steps(command))
    return not told or any(
        step.kind == "opaque" or step.kind == "set" and step.word.partition("=")[0] == name
        and (step.handed or step.removes or step.word.endswith(f"={shell_assignments.UNREAD_VALUE}")) for step in told)


@functools.lru_cache(maxsize=None)
def may_be_set_anew(name: str, command: str) -> bool:
    """Whether the value `command` gives `name` may not be the one it holds later: something behind the first may
    set it anew, or one of them stands in a block."""
    given = [found.start() for found in re.finditer(rf"(?<![\w$]){name}=", command)]
    return bool(given) and (bool(SETS_ANEW.search(command, given[0])) and sets_unread(name, command) or any(
        len(OPENS_BLOCK.findall(command[:at]))
        > len(CLOSES_BLOCK.findall(SPELLED_APART.sub("_", _without_comments(command[:at])))) for at in given))


def cd_may_stay(written: str, target: str, here: str, command: str) -> bool:
    """Whether the shell may still stand where it stood behind `cd written`, which reads as `target` from `here`:
    the folder is not there and the line makes none of that name, or it is spelled from a variable the line sets
    which may be set anew (may_be_set_anew). A line that ends where the `cd` fails (`set -e`, `|| exit`) is not
    in doubt for the first. A variable that holds nothing but folders that are there (holds_a_sure_folder) is in
    none."""
    if holds_a_sure_folder(written, command):
        return False
    names = [found[0] or found[1] for found in VARIABLE.findall(written)]
    if any(may_be_set_anew(name, command) for name in names):
        return True
    return cd_finds_no_folder(written, target, here, command)


def line_makes(written: str, command: str) -> bool:
    """Whether `command` makes a folder of the name `written`. Each side is searched as typed and with its `~`
    and variables written out, so one folder spelled two ways is one."""
    home = str(Path.home())
    whole = HOME_TILDE.sub(lambda _: home, command)
    words = {written, HOME_TILDE.sub(lambda _: home, written)}
    spelled = (command, whole, with_values_held(command, command), with_values_held(whole, whole))
    return any(re.search(rf"{MAKES_A_FOLDER}{re.escape(word)}(?![\w.-])", line) for word in words for line in spelled)


def cd_finds_no_folder(written: str, target: str, here: str, command: str) -> bool:
    """Whether `cd written` may fail and the line go on: the folder is not there, the line makes none of that name,
    and it does not end where the `cd` fails (`set -e`, `|| exit`). `written` may be the word as typed or with its
    variables written out, so the line is searched both ways. A word the line does not tell is not said to name
    nothing (the readers take a place not told on their own), and a folder `mktemp -d` makes is there."""
    if UNKNOWN.search(target) or os.path.basename(target.rstrip("/")) == FRESH_FOLDER_NAME:
        return False
    word = re.escape(written)
    spelled = (command, with_values_held(command, command))
    # `cd dir && …` to the end of the line: nothing runs where the `cd` fails.
    ends = (rf"\bcd[ \t]+[\"']?{word}[\"']?[ \t]*&&(?:&&|\|(?!\|)|[0-9]*>&[0-9-]*|&>|[^;\n&|])*$",
            rf"\bcd\s+[\"']?{word}[\"']?[^;\n&|]*\|\|\s*(?:exit|return|\{{[^}}]*\b(?:exit|return)\b)")
    if ERREXIT.search(command) or any(re.search(end, line) for end in ends for line in spelled):
        return False
    return not os.path.isdir(real(os.path.expanduser(target), here)) and not line_makes(written, command)


def given_that_counts(code: str, given: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    """Of the variables `given` to shell code, those its reading may hang on: git's places, those that make a shell
    read a file first, and each whose name stands in the code, or in the value of one of these, once the quotes and
    the joined lines that may cut it are out. A script run ten times beside other variables is then read once."""
    texts = [code, UNQUOTING.sub("", code)]
    kept: set[str] = set()
    while found := {name for name, _ in given if name not in kept
                    and (name in GIT_PLACES or name in STARTUP_FILES or any(name in text for text in texts))}:
        kept |= found
        texts = [value for name, value in given if name in found]
    return tuple(each for each in given if each[0] in kept)


@functools.lru_cache(maxsize=None)
def send_places(command: str, cwd: str, depth: int = 0, given: tuple[tuple[str, str], ...] = (),
                found_in: str | None = None,
                before: new_repositories.Handed = new_repositories.Handed()) -> tuple[
        tuple[tuple[Path, list[str]], ...], tuple[str, ...], tuple[str, ...], tuple[tuple[Path, str, str], ...],
        tuple[tuple[tuple[Path, ...], str, tuple[str, ...], tuple[str, ...]], ...], tuple[str, ...]]:
    """_send_places, and, where a `cd` of the command may leave the shell where it stood, a second reading added
    behind it in which it does."""
    if given and (told := given_that_counts(command, given)) != given:
        return send_places(command, cwd, depth, told, found_in, before)
    first, doubted = _send_places(command, cwd, depth, given, found_in, before, False)
    if not doubted:
        return first
    second, _ = _send_places(command, cwd, depth, given, found_in, before, True)
    return tuple(distinct([*one, *other]) for one, other in zip(first, second))


def _send_places(command: str, cwd: str, depth: int, given: tuple[tuple[str, str], ...], found_in: str | None,
                 before: new_repositories.Handed, stays: bool):
    """(every send in a command -- git commit / push, a sending gh call -- as (repository it runs
    in, arguments naming its destination for corpus-scan), the words that leave a send's folder
    to be known only as the command runs, the commits whose options switch their hooks off
    (commit_options), the pushes that force their refs (push_options) as (repository it runs in,
    the URL it sends to, the form that forces it), wherever they stand, and every git call whose folder
    can be read as (the folders it works in: where it runs, `--git-dir`, `GIT_DIR`, `GIT_WORK_TREE`; its
    subcommand; the words after it; the settings given for the call, `-c k=v`, `--config-env` or a moved
    variable of config_home.NAMES), for what
    it does to a repository (clone_git_refusal), and what of its git reaches past the repositories the
    command makes in new folders (new_repositories)). A commit
    stays local, so its arguments are empty. So are those of a push from a new folder when the command
    gives git a config of its own and nothing of its git reaches past what it makes: that push stays on
    this machine. Any other push from a new folder goes to the second list.

    The command is read in order, following where it stands: `cd`, `pushd` / `popd` and a
    `( ... )` subshell move it, and each git runs where the command stands at that point, moved
    again by its own `-C`. So `cd a; cd b && git push` pushes from b, and `(cd a); git commit`
    commits where it started. A shell's -c string, and a shell script the command runs from a file
    (calls.read), is read the same way from where it runs. A push to a remote of several push URLs is a send for each.

    A variable the command line set to a literal before (`W=/a/b; cd $W`) is written out, and one
    of the session's environment (`$HOME`) too. A folder still spelled with a variable or a
    substitution after that (`cd $W` with W set elsewhere, `git -C "$(...)"`) cannot be read: a
    send that stands there goes to the second list, until a `cd` to a folder written out. So does a commit
    or a push from a folder a found path names (`cd {}`, `find -execdir`; `found_in` for a command that
    starts there), and a push `xargs` adds the address to.

    With `stays`, a `cd` that may not take the shell (cd_may_stay) is undone where the list it begins ends. The
    second value is whether the command has one.

    A call of the hook reads each command line from each folder once, and names each send once."""
    command = in_run_order(command)
    doubted = False
    back: tuple[str, str, str | None, str | None] | None = None     # where the shell may stand after the list
    try:
        # Python written into the command is no command line: a quote it leaves open turns the words
        # into plain spaces, and a shell line quoted inside it would be read as a send.
        words = shell_words(UNQUOTED_MKTEMP.sub(r'\1"\2"', shell_heredocs_as_code(letters_marked(command))),
                            shell_only=True)
    except ValueError:
        return ((), (), (), (), (), ()), False
    breaks = outgoing_module().SHELL_BREAK
    found: list[tuple[Path, list[str]]] = []
    unread: list[str] = []
    skipping: list[str] = []
    forcing: list[tuple[Path, str, str, list[str] | None]] = []
    git_calls: list[tuple[tuple[Path, ...], str, tuple[str, ...], bool]] = []
    # Folders a variable was set to by `$(mktemp -d)`: a commit there is judged where the folder lies;
    # a push from one goes where only the commands before it say (new_repositories).
    fresh: set[str] = set()
    new = new_repositories.NewRepositories(fresh, real, before)
    fresh_pushes: list[Path] = []
    handed_outputs: list = []      # what the code the line hands on sends to files (brought_steps)
    places_in_words = tuple((name, value) for name, _, value in (word.partition("=") for word in words) if name in GIT_PLACES)
    # A shell script read from standard input (`bash < run.sh`): the words below drop redirections.
    for program, code, here in ran_scripts(command, cwd, fed_only=True, every_form=True) if depth < NESTED else []:
        if SHELL_CODE.fullmatch(program):
            sends, unreadable, skips, forces, calls_of_git, reaching = send_places(
                code, here, depth + 1, places_in_words, found_in)
            for reason in reaching:
                new.add_outside(reason)
            found += sends
            unread += unreadable
            skipping += skips
            forcing += forces
            git_calls += calls_of_git
    standing = Standing(cwd, unknown_stays=False, cdpath_line=command)
    # What the command that runs this code gave its variables (`X=/a bash s.sh`), unless the code may change it.
    # A shell that reads a file of code first (BASH_ENV, ENV) may change any of them before the script runs.
    starts_elsewhere = any(name in STARTUP_FILES for name, _ in given) or any(os.environ.get(n) for n in STARTUP_FILES)
    head = {} if starts_elsewhere else {name: value for name, value in given if not rebinds(command, name)}
    redefined = bool(REDEFINES_TEST.search(command))
    # GIT_PLACES as the line has set them, and those of them git gets: exported here, or handed to this code.
    places_set: dict[str, str] = {name: value for name, value in given if name in GIT_PLACES}
    exported: set[str] = set(places_set)
    # A line that names BASH_ENV or ENV anywhere (`export BASH_ENV=…; X=… bash s.sh`) may have the
    # shell read a file of code first: the script is then not all it runs, and gets no value.
    startup_named = bool(STARTUP_NAMED.search(command))
    # the config variables of the line that runs this code are exported to it
    values: dict[str, str] = {**dict(before.configs), **head}
    # Names once given a value not known: a branch read before may have left it there, so a fresh
    # folder given later does not stand for it. Nor does it for a name that holds a value already.
    once_unknown: set[str] = set()
    branches = Branches({} if redefined else head)
    lost: str | None = None            # the word that took the command where it cannot be read
    in_found = found_in                # the word holding a found path that names the folder stood in
    pushed: list[tuple[str | None, str | None]] = []
    # The variables of git's settings the line has moved (config_home), and what they were outside each `( ... )`.
    moved: frozenset[str] = frozenset()
    moved_outside: list[frozenset[str]] = []

    def held_as_moved(names: frozenset[str], places: Sequence[Path]) -> None:
        """A commit or a push under moved settings, from no folder the line makes anew."""
        if names and any(FRESH_FOLDER_NAME not in str(place) for place in places):
            skipping.append(f"sends with {' and '.join(sorted(names))} moved, so that neither the guard's hooks nor "
                            f"where git sends can be read; that passes only in a repository the command makes in a "
                            f"folder of `mktemp -d`")

    def filled(word: str) -> str:
        """The word with the variables this command line set to a literal, and the environment's, written out;
        as it was written when that leaves a new folder by a `..` (leaves_fresh_folder): a place not told."""
        written = os.path.expandvars(VARIABLE.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), word))
        return word if leaves_fresh_folder(written) else written

    def unknown(place: str, before: str | None) -> str | None:
        """What leaves a folder unread once the command goes to `place` from where `before` left it."""
        if UNKNOWN.search(place):
            return place
        return None if place.startswith(("/", "~")) else before

    def run(argv: list[str], letters_kept: bool = False) -> None:
        """Read one command of the line. With `letters_kept`, the second reading of one that starts a shell
        (starts_shell_with_letters): what that shell takes as its own is not written out."""
        nonlocal lost, in_found, moved, doubted, back
        if not letters_kept:    # an `if` is told from the words as the shell has them: the marks stay behind them
            argv = argv[len(argv) - len(branches.step([unmarked(w) for w in argv])):]
        if not branches.live():
            return
        if not letters_kept and starts_shell_with_letters(argv):
            run(argv, letters_kept=True)
        shell = os.path.basename(unmarked(argv[0])) if argv else ""
        written = [unmarked(w) for w in argv]
        argv = [unmarked(filled(for_a_shell(w, command, shell))) if letters_kept else filled(unmarked(w)) for w in argv]
        whole = argv
        if argv and (argv[0] in DECLARES or all(ASSIGNMENT.fullmatch(w) for w in argv)):
            exports = argv[0] == "export" or argv[0] in DECLARES \
                and any(w.startswith("-") and "x" in w for w in argv[1:])
            for word in argv:
                name, is_assignment, value = word.partition("=")
                if name in GIT_PLACES:
                    if is_assignment:
                        places_set[name] = fresh_folder(value) or value
                    if exports:
                        exported.add(name)
        assigned = argv[argv[0] in DECLARES:] if argv else []
        if assigned and all(ASSIGNMENT.fullmatch(w) for w in assigned):
            # `W=/a/b` alone on its command (or after export / local): later words may spell it $W.
            for word in assigned:
                name, _, value = word.partition("=")
                value = own_tilde_written_out(name, value, values)
                moved = config_home.after_setting(moved, name, value)
                folder = fresh_folder(value)
                if folder is not None and name not in once_unknown and name not in values:
                    values[name] = folder
                    # One made where the command stands may lie in a repository that was there, and git
                    # goes up into it: it is new only where the command stands in a new folder.
                    if os.path.isabs(folder):
                        fresh.update({folder, str(real(folder))})
                elif UNKNOWN.search(value):
                    values.pop(name, None)
                    once_unknown.add(name)
                else:
                    values[name] = value
                new.add_variable(name, values.get(name, value), standing.here)
            return
        # Skip what stands before the command: shell keywords (`do git push`), assignments
        # (`FOO=1 git ...`) and commands that run the next one (`sudo`, `env`, `nohup`, ...).
        chdir = None
        gives: dict[str, str] = {}
        prefixed: dict[str, str] = {}   # GIT_PLACES set for this command alone
        under = moved                   # what this command's git runs under
        appends = False                 # `xargs` adds what it reads after the words
        while argv:
            if argv[0] in KEYWORDS or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", argv[0]):
                name, is_assignment, value = argv[0].partition("=")
                if is_assignment and argv[0] not in KEYWORDS:
                    new.add_variable(name, value, standing.here)
                    under = config_home.after_setting(under, name, value)
                    if name in GIT_PLACES:
                        prefixed[name] = value
                    if not UNKNOWN.search(value):
                        gives[name] = value
                argv = argv[1:]
            elif (after := git_past_nothing(argv)) is not None:
                argv = after
            # A wrapper's options that take the next word as their value (`env -u NAME`, `sudo -u USER`,
            # `nice -n 10`): that word is no command. `env -C DIR` also runs the command in DIR.
            elif (wrapper := os.path.basename(argv[0])) in registry.runners() \
                    and (wrapper == "env" or not registry.words_of(wrapper, "code", "option")):
                argv = argv[1:]        # one that hands on a line (`script -c`) is read by program_words
                replace = None         # the string `xargs` writes what it reads in place of
                while argv and argv[0].startswith("-") and argv[0] != "-":
                    flag, value = runner_option(wrapper, argv[0])
                    if flag in registry.runner_options_with_value(wrapper) and value is None and len(argv) > 1:
                        value, argv = argv[1], argv[1:]
                    value = value or ""
                    if wrapper == "xargs":
                        replace = value if flag in xargs_replace() else FOUND_PATH if flag == "-i" else replace
                    if wrapper == "env":
                        under = config_home.after_env_option(under, flag, value)
                    if wrapper == "env" and flag in registry.words_of("env", "runs_rest", "chdir_options") and value:
                        chdir = value
                    argv = argv[1:]
                    if wrapper == "env" and flag in env_split() and value:
                        # `env -S "git push"` splits its value into the words it runs.
                        try:
                            argv = shlex.split(value) + argv
                        except ValueError:
                            argv = value.split() + argv
                if wrapper == "env" and argv[:1] == ["-"]:
                    under = config_home.after_env_option(under, "-", "")
                    argv = argv[1:]
                argv = argv[registry.runner_words_before(wrapper):]       # `timeout 10 cmd`
                if wrapper == "xargs":
                    appends = not replace
                    if replace:
                        argv = [word.replace(replace, FOUND_PATH) for word in argv]
            else:
                # What program_words reads past may hand on to an `xargs` (`direnv exec . xargs git push`).
                program, handed_lines, _ = program_words(argv)
                skipped = argv[:len(argv) - len(program)]
                xargs = next((i for i, word in enumerate(skipped) if os.path.basename(word) == "xargs"), None)
                if xargs is None or handed_lines:       # a line handed on is read as its own command below
                    break
                argv = argv[xargs:]
        if not argv:
            return
        if chdir is not None:
            # `env -C DIR cmd` runs cmd in DIR and leaves the line where it stood: `( cd DIR; cmd )`.
            standing.open((lost, in_found))
            # `env -C` is no `cd` of the shell: a bare name is spelled so that CDPATH has no say.
            run(["cd", chdir if chdir.startswith(("/", "~", "$")) else os.path.join(".", chdir)])
            outside, moved = moved, under
            run(argv)
            moved = outside
            lost, in_found = standing.close()
            return
        # Past the programs the loop above does not know, the assignments it stepped over put back: a program may run
        # the value of one (`GIT_EDITOR=<line> git commit`).
        argv, lines, nested = program_words([*(f"{name}={value}" for name, value in gives.items()), *argv])
        name, args = (os.path.basename(argv[0]), argv[1:]) if argv else ("", [])
        if name in DECLARES:
            # `declare -x GIT_DIR=…`: with an option before it, the setting is not read above.
            for word in args:
                if ASSIGNMENT.fullmatch(word):
                    new.add_variable(*word.split("=", 1), standing.here)
                    moved = config_home.after_setting(moved, *word.split("=", 1))
        if name == "unset":
            for word in args:
                moved = config_home.after_removing(moved, word)
        # Only the words before the command say it stands in a substitution: a `<( ... )` after `cd` is a spare
        # word of it, and bash 3.2 moves all the same.
        at = next((i for i, word in enumerate(whole) if os.path.basename(word) == name), 0)
        if name in MOVING and in_substitution_of(whole[:at]):
            return
        if name in ("cd", "pushd"):
            target = next((a for a in args if not a.startswith("-") or a == "-"), None)
            if name == "pushd":
                pushed.append((lost, in_found))
            typed = next((w for w, a in zip(written, whole) if a == target), target)
            if target is not None and target != "-" and not {"if", "elif", "while", "until", "!"} & set(whole[:at]) \
                    and cd_may_stay(typed, target, standing.here, command):
                doubted = True
                if stays and back is None:
                    back = (standing.here, standing.previous, lost, in_found)
            lost = None if target is None else lost if target == "-" else unknown(target, lost)
            in_found = None if target is None else in_found if target == "-" else found_after(target, in_found)
        elif name == "popd" and pushed:
            lost, in_found = pushed.pop()
        if standing.move(name, args):
            return
        here = Path(standing.here)
        if name not in ("", "git", "gh"):
            new.add_command(name, args, standing.here)

        handed = () if startup_named else tuple(sorted(gives.items()))
        aimed = {**places_set, **prefixed}      # GIT_PLACES as this command's git may get them
        # those git surely gets and no text tells: where it sends from is not told
        unaimed = next((value for name, value in aimed.items()
                        if UNKNOWN.search(value) and (name in prefixed or name in exported)), None)

        def inner(code: str, environment: tuple[tuple[str, str], ...] = handed,
                  starts_in: str | None = in_found) -> None:
            if depth >= NESTED:
                return
            # what the code is handed of GIT_PLACES: the exported ones, then the command's own
            passed = {name: value for name, value in places_set.items() if name in exported}
            environment = tuple(sorted({**passed, **dict(environment), **prefixed}.items()))
            if new.watches_config:      # what the code brings into a config, its words read with the line's values
                commands, outputs = brought_steps(in_run_order(code), str(here), filled)
                for program, words, stood in commands:
                    if program not in ("git", "gh"):
                        new.add_command(program, words, stood)
                handed_outputs.extend(outputs)
            sends, unreadable, skips, forces, calls_of_git, reaching = send_places(
                code, str(here), depth + 1, environment, starts_in, new.handed)
            for reason in reaching:
                new.add_outside(reason)
            if lost and (sends or calls_of_git):
                unplaced = f"git in a folder only known as it runs ({lost})"
                for reason in [unplaced] * bool(sends) + [new_repositories.with_kind(unplaced, sub, rest)
                                                          for _, sub, rest, _ in calls_of_git]:
                    new.add_outside(reason)
            stood = lost or standing.unread_name        # the word that leaves where the sends go from untold
            found.extend([] if stood else sends)
            unread.extend([stood] * len(sends) if stood else [])
            unread.extend(unreadable)
            skipping.extend(skips)
            forcing.extend([] if lost else forces)
            git_calls.extend([] if lost else [(places, sub, rest, (*settings, *sorted(under)))
                                              for places, sub, rest, settings in calls_of_git])
            for places, sub, _, _ in calls_of_git:
                if sub in ("commit", "push"):
                    held_as_moved(under, places[:1])

        if name in registry.names_with("code", appends_input=True):
            lines = [line if "${PARALLEL_ARGUMENT}" in line else f"{line} {ADDED_WORD}" for line in lines]
        for code in lines:
            inner(code)
        # `find -execdir` / `-okdir` run their command in the folder of what is found.
        in_folders = any(a in registry.words_of(name, "runs_rest", "in_found_folder") for a in args)
        for code in map(shlex.join, nested):
            inner(code, starts_in=FOUND_PATH if in_folders else in_found)
        if not argv:
            return
        reading = calls.read(Call(tuple(argv), str(here), environment=handed))
        for source in (*reading.sent_forms, *reading.startup):
            if SHELL_CODE.fullmatch(source.program):
                for text in handed_texts(source):
                    inner(text, source.environment)
        for code in reading.handed_lines:
            inner(code)
        script = reading.on_disk
        if script is not None and SHELL_CODE.fullmatch(script.program):
            pass                        # the words run that file: they are not read as a command of their own
        elif name in registry.names_with("code", shell_option="-c") and (typed := code_options.first_code(name, args)):
            inner(typed[0])
        elif name == "git":
            repo, i, place = here, 0, lost
            unread_at = standing.unread_name        # as `place`, for the sends alone
            ran_in, work_tree = here, False         # where git finds its repository; whether told another work tree
            common_dirs: list[Path] = []
            hooks_off = None
            git_dirs: list[Path] = []
            settings: list[str] = []
            moving: list[str] = []          # the call's settings that move a push, as git takes them
            untold = None                   # a setting that leaves where a push goes not told
            found_folder = None             # a repository named by a path found as the command runs
            stood_in = in_found             # the found folder stood in, which a `-C` written out leaves
            while i < len(args) and args[i].startswith("-"):
                flag, eq, value = args[i].partition("=")
                if flag in git_valued() and not eq:
                    value, i = (args[i + 1] if i + 1 < len(args) else ""), i + 1
                elif flag.startswith("-c") and not flag.startswith("--") and len(flag) > 2:
                    flag, value = "-c", args[i][2:]
                if flag in ("-c", "--config-env"):
                    settings.append(value if flag == "-c" else flag)
                    if value.lower().startswith(ONE_CALL_KEYS):
                        hooks_off = f"git {flag} {value.split('=', 1)[0]}"
                    key = value.partition("=")[0]
                    if flag == "-c" and PUSH_MOVING_KEYS.fullmatch(key) and not UNKNOWN.search(value):
                        moving += [flag, value]
                    elif PUSH_MOVING_KEYS.fullmatch(key) or INCLUDE_KEYS.fullmatch(key):
                        untold = f"git {flag} {key}"
                if flag in ("-C", "--work-tree", "--git-dir") and value:
                    unread_at = unknown(value, unread_at)
                if flag == "-C" and value:
                    repo, place = real(value, str(repo)), unknown(value, place)
                    ran_in = real(value, str(ran_in))
                elif flag == "--work-tree" and value:
                    work_tree = True
                    repo, place = real(value, str(here)), unknown(value, lost)
                elif flag == "--git-dir" and value:
                    git_dirs.append(real(value, str(repo)))
                    place = unknown(value, place)
                if flag in ("-C", "--git-dir") and value:
                    stood_in = found_after(value, stood_in)
                if flag in ("-C", "--work-tree", "--git-dir") and FOUND_PATH in value:
                    found_folder = value
                i += 1
            sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
            # The added word tells the address alone: everything else is judged on the words written.
            appends = appends or ADDED_WORD in rest
            rest = [word for word in rest if word != ADDED_WORD]
            # `GIT_DIR=… git …` and `export GIT_WORK_TREE=…` move git as its options do.
            for name in GIT_PLACES:
                given_to = aimed.get(name)
                if given_to and not UNKNOWN.search(given_to):
                    if FOUND_PATH in given_to:
                        found_folder = given_to
                    if name == "GIT_COMMON_DIR":
                        common_dirs.append(real(given_to, str(ran_in)))
                    elif name == "GIT_WORK_TREE":
                        work_tree = True
                        repo, place = real(given_to, str(here)), unknown(given_to, place)
                    else:
                        stood_in = found_after(given_to, stood_in)
                        git_dirs.append(real(given_to, str(here)))
                        place = unknown(given_to, place)
            if sub and not place:
                # a clone checks out into a work tree it is told, and writes the config of a common dir it is given
                told = ("a work tree or common dir",) if sub == "clone" and (work_tree or common_dirs) else ()
                git_calls.append(((repo, *git_dirs, *common_dirs), sub, tuple(rest),
                                  (*settings, *sorted(under), *told)))
                new.add_call((repo, *git_dirs), settings, sub, rest)
            elif sub:
                new.add_outside(new_repositories.with_kind(
                    f"git {sub} in a folder only known as it runs ({place})", sub, rest))
            if sub in ("commit", "push") and hooks_off:
                skipping.append(hooks_off)
            if sub == "push" and untold:
                skipping.append(untold)
            if sub == "commit" and commit_options.skips_hooks(rest):
                skipping.append("git commit -n (= --no-verify)")
            if sub == "push" and push_options.skips_hooks(rest):
                skipping.append("git push --no-verify")
            if sub in ("commit", "push"):
                held_as_moved(under, (repo,))
            if sub in ("commit", "push") and (place or unread_at or found_folder or stood_in or unaimed):
                unread.append(place or unread_at or found_folder or stood_in or unaimed)
            elif sub in ("commit", "push"):
                # the folder the words lead to, and beside it the repository git is told to use, or finds from
                # where it runs when it is told a work tree alone
                aside = [repository_at(folder) for folder in (*git_dirs, *common_dirs)]
                if work_tree and not git_dirs:
                    aside.append(ran_in)
                for target in dict.fromkeys([repo, *aside]):
                    if sub == "commit":
                        found.append((target, []))
                    elif any(str(target) == f or str(target).startswith(f + "/") for f in fresh):
                        fresh_pushes.append(target)
                    elif UNKNOWN.search(address := push_options.remote(
                            [*rest, FOUND_PATH] if appends else rest) or "") or FOUND_PATH in address:
                        unread.append(UnreadAddress(address))
                    else:
                        for url in push_urls(target, push_options.remote(rest), moving):
                            found.append((target, ["--dest", url]))
                            if form := push_options.forces(rest):
                                forcing.append((target, url, form, push_options.forced_branches(rest)))
                            if deleted := push_options.deletes(rest):
                                forcing.append((target, url, *deleted))
        elif name == "gh":
            args = [a for a in args if a != ADDED_WORD]
            sends = send_program_variables.gh_sends(args)
            if sends:
                new.add_outside("a gh call that sends")
            if sends and (lost or standing.unread_name or in_found or unaimed):
                unread.append(lost or standing.unread_name or in_found or unaimed)
            elif sends:
                # gh asks git for the repository, so a git dir moves it too
                aside = [repository_at(real(value, str(here))) for name, value in aimed.items()
                         if name != "GIT_WORK_TREE" and value and not UNKNOWN.search(value)]
                found.extend((target, ["--gh-argv-inline", *args]) for target in dict.fromkeys([here, *aside]))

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
    listing, inside = False, 0          # in an array's list, and how deep in a group inside it (elements_emptied)
    tails, goes_on = SubstitutionTails(command), None
    for w in [p for word in words for p in pieces(word)] + [";"]:
        if w not in breaks:
            current.append(w)
            continue
        if not listing or inside:
            run(as_their_holders_words(current, goes_on))
            if back and w in (";", "&", ";;"):      # the list of the `cd` has ended: it may not have moved
                standing.here, standing.previous, lost, in_found = back
                back = None
        opens_list = not listing and w == "(" and opens_array_list(current)
        w = labels.step(current, w)
        goes_on = tails.past(current, w)
        current = []
        if listing and w == "(":
            inside += 1
        elif listing and w == ")":
            listing, inside = (True, inside - 1) if inside else (False, 0)
        listing = listing or opens_list
        if w == "(":
            standing.open((lost, in_found))
            moved_outside.append(moved)
        elif w == ")" and standing.inside():
            lost, in_found = standing.close()
            moved = moved_outside.pop() if moved_outside else moved
    shell_text, takes_text_in = shell_text_for_names(command)
    split = calls_of([unmarked(word) for word in words])     # the words read above: the line is split once
    for target in reference_targets(split):
        new.add_reference(target)
    if spelling := spelled_setter(split):
        new.add_outside(f"`{spelling}` sets a name only known as it runs")
    new.check_code(_without_comments(command), _without_comments(shell_text),
                   other_language_text(command) if takes_text_in else "")
    brought = new.check_brought(brought_steps(command, cwd, filled)[1] + handed_outputs) if new.watches_config else []
    if new.has_own_config and not new.outside:
        found.extend((repo, []) for repo in fresh_pushes)
    else:
        unread.extend(BroughtConfig(brought[0]) if brought else str(repo) for repo in fresh_pushes)
    if depth == 0:      # the git calls of the whole line, in order, are known only here
        sends, untold, forced = rewritten_pushes(command, git_calls)
        found += sends
        unread += untold
        forcing += forced
    return (distinct(found), distinct(unread), distinct(skipping), distinct(forcing), distinct(git_calls),
            distinct(list(new.outside))), doubted


#: A remote no repository has: given a URL on the call, git shows what a push of that word would send to.
PROBE_REMOTE = "guard-push-probe"
#: Settings of one call that move where a push goes. The guard's own git is given these of a call's settings and no
#: other: some settings make git run a program.
PUSH_MOVING_KEYS = re.compile(r"remote\.(?:.+\.(?:push)?url|pushdefault)|branch\..+\.(?:push)?remote"
                              r"|url\..+\.(?:push)?insteadof", re.I)
#: Settings of one call that bring in a file of more settings, any of the above among them.
INCLUDE_KEYS = re.compile(r"include(?:if\..+)?\.path", re.I)


def push_urls(repo: Path, named: str | None, settings: Sequence[str] = ()) -> list[str]:
    """Every address a `git push` sends to, chosen as git chooses: the repository its words name, else the branch's
    pushRemote, remote.pushDefault, the branch's remote, the only remote, then origin. A remote gives each of its push
    URLs; any other word is a URL or a path, rewritten as `url.*.insteadOf` and `pushInsteadOf` say. `settings` are the
    call's own `-c` words that move a push (PUSH_MOVING_KEYS), as git takes them. [""] for a word that is no remote, no
    URL and no folder, and that nothing rewrites. Raises RuntimeError, which refuses the call, where a git in a
    repository fails: the answer it did not give reads as a push to nowhere."""

    def git(*args: str) -> str:
        done = judging_git.run([*settings, *args], folder=repo, capture_output=True, text=True)
        # `config --get` ends 1 for a key that is not set; a folder in no repository has no push to place
        if done.returncode not in ((0, 1) if args[0] == "config" else (0,)) and repo.is_dir() and any(
                os.path.lexists(folder / ".git") for folder in (repo, *repo.parents)):
            raise RuntimeError(f"git did not say where a push from {repo} goes")
        return done.stdout.strip()

    def pushed_to(remote: str, *more: str) -> list[str]:
        """The push URLs `remote -v` shows for a remote: every one git sends to."""
        return [line.partition("\t")[2].removesuffix(" (push)") for line in git(*more, "remote", "-v").splitlines()
                if line.startswith(f"{remote}\t") and line.endswith(" (push)")]
    remotes = git("remote").splitlines()
    branch = "" if named else git("branch", "--show-current")
    name = named or git("config", f"branch.{branch}.pushRemote") or git("config", "remote.pushDefault") \
        or git("config", f"branch.{branch}.remote") or (remotes[0] if len(remotes) == 1 else "origin")
    if name in remotes:
        return pushed_to(name) or [""]
    url = next(iter(pushed_to(PROBE_REMOTE, "-c", f"remote.{PROBE_REMOTE}.url={name}")), name)
    if url != name or ":" in name or "/" in name:
        return [url]
    top = repo_root(repo) or repo
    return [name if any((top / f"{name}{end}").exists() for end in ("", ".git")) else ""]


def rewritten_pushes(command: str, git_calls: list) -> tuple[list, list, list]:
    """(the sends, the addresses only known as the line runs, and the forced pushes) that the pushes of a line add by
    the settings of a remote the line writes ahead of them (rewritten_remotes): each such push is judged by those
    settings as well as by the ones there before it. Where the order cannot be told (settings_then_send), every
    setting the line writes counts for every push of that repository. A repository in a new folder is left out."""
    sends: list = []
    untold: list = []
    forced: list = []
    writes = [(at, places[0], "--global" in rest or "--system" in rest, key, value)
              for at, (places, sub, rest, _) in enumerate(git_calls) if FRESH_FOLDER_NAME not in str(places[0])
              for key, value in rewritten_remotes.written(sub, list(rest))]
    if not writes:
        return sends, untold, forced
    straight = not settings_then_send.OUT_OF_ORDER.search(command)
    for at, (places, sub, rest, settings) in enumerate(git_calls):
        if sub != "push" or FRESH_FOLDER_NAME in str(places[0]):
            continue
        repo, words = places[0], list(rest)
        named = push_options.remote(words)
        mine = [(key, value) for written_at, where, everywhere, key, value in writes
                if (not straight or written_at < at) and rewritten_remotes.concerns(key, named)
                and (everywhere or same_repository(where, repo))]
        if not mine:
            continue
        if unknown := next((value for key, value in mine if UNKNOWN.search(value) or UNKNOWN.search(key)), None):
            untold.append(UnreadAddress(unknown))
            continue
        moving = [word for setting in settings if PUSH_MOVING_KEYS.fullmatch(setting.partition("=")[0])
                  for word in ("-c", setting)]
        written = [word for key, value in mine if (key, value) != rewritten_remotes.TAKEN
                   for word in ("-c", f"{key}={value}")]
        urls = push_urls(repo, named, [*moving, *written])
        if rewritten_remotes.TAKEN in mine:
            urls = list(dict.fromkeys([*urls, *remote_addresses(repo)]))
        for url in urls:
            sends.append((repo, ["--dest", url]))
            if form := push_options.forces(words):
                forced.append((repo, url, form, push_options.forced_branches(words)))
            if deleted := push_options.deletes(words):
                forced.append((repo, url, *deleted))
    return sends, untold, forced


def remote_addresses(repo: Path) -> list[str]:
    """Every address a remote of the repository holds, for a fetch or for a push."""
    held = git_config(repo, "--get-regexp", r"^remote\..*url$") or ""
    return [address for _, _, address in (line.partition(" ") for line in held.splitlines()) if address]


def same_repository(one: Path, other: Path) -> bool:
    """Whether two folders are of one repository, which shares its settings."""
    if one == other:
        return True
    common = common_git_folder(one)
    return common is not None and common == common_git_folder(other)


#: The variables that change which host `gh` sends to, or which settings it reads its default host from (the
#: folder of its configuration, and the folders that stand for it): a line that sets one, or whose assignments
#: the reading cannot follow, may send somewhere the owner's `repo:` line says nothing about.
GH_HOST_VARIABLES = frozenset({"GH_HOST", "GH_CONFIG_DIR", "XDG_CONFIG_HOME", "HOME"})
#: The words after which a line may write a variable in a way the reading of assignments does not follow: a builtin
#: loaded from a shared object (`enable`), an alias, which a shell expands once `shopt` turns it on, and the
#: integer attribute, under which a later plain assignment is an arithmetic that may assign another variable.
UNFOLLOWED_WRITERS = frozenset({"enable", "alias", "shopt"})
DECLARING_WORDS = frozenset({"declare", "typeset", "local", "readonly", "export"})
INTEGER_ATTRIBUTE = re.compile(r"[-+][A-Za-z]*i[A-Za-z]*")
#: A substring expansion, whose offset and length are arithmetic (`${x:HOME=1}`), and the `:=` form beside it.
SUBSTRING_ARITHMETIC = re.compile(r"\$\{[^}]*:[^}]*=")


def brought_steps(command: str, cwd: str, filled: Callable[[str], str]) -> tuple[list, list]:
    """(each command of a line as (program, its words, the folder it stands in), every output the line sends to a
    file as brought_settings.Redirected), each word written out by `filled`, read as read_steps reads a line, a `cd`
    and a `( … )` moving where the line stands."""
    commands, outputs = [], []
    standing = Standing(cwd, unknown_stays=False, cdpath_line=command)
    piped, last = False, ""
    for words, redirects, _, ended_by in read_steps(split_heredocs(command)[0], written=command):
        head = program_words(words)[0]
        delimiters = {target for operator, target in redirects if operator in ("<<", "<<-")}     # stand among the words
        args = tuple(filled(word) for word in head[1:] if word not in delimiters)
        inputs = tuple(filled(target) for operator, target in redirects if operator == "<")
        program = os.path.basename(head[0]) if head else "()" if last == ")" and not words else ""
        outputs += [new_repositories.Redirected(program, args, inputs, filled(target), piped, standing.here)
                    for operator, target in redirects if ">" in operator]
        if not standing.move(program, list(args)) and head:
            commands.append((program, args, standing.here))
        if ended_by == "(":
            standing.open()
        elif ended_by == ")" and standing.inside():
            standing.close()
        piped, last = ended_by in ("|", "|&"), ended_by
    return commands, outputs


def created_in(command: str, dest_args: list[str], areas) -> Path | None:
    """The root of the boundary a gh call creates a private repository in, or None when the call is no creation
    that created_repository reads, or the `repo:` line that fits its owner declares no boundary of these areas
    (`outside` and a name that is no area included): what a repository that does not exist yet has no clone to
    tell, the owner declares. A line that sets what decides the host (GH_HOST_VARIABLES), or that may write a
    variable in a way the reading does not follow (_writes_unfollowed), is not read."""
    if dest_args[:1] != ["--gh-argv-inline"] or given_variables.sets_any(command, GH_HOST_VARIABLES) \
            or _writes_unfollowed(shell_words(command)):
        return None
    created = created_repository_module()
    slug = created.created_repository(dest_args[1:])
    boundary = created.declared_boundary(slug, corpus_module().repo_rules()) if slug else None
    return next((root for name, root in areas if name == boundary and name != NO_AREA), None)


def _writes_unfollowed(words: list[str]) -> bool:
    """Whether a command's words, unquoted, hold a way of writing a variable the reading of assignments does not
    follow (UNFOLLOWED_WRITERS, an integer attribute given by a declaring builtin, a substring expansion)."""
    for at, word in enumerate(words):
        if word in UNFOLLOWED_WRITERS or SUBSTRING_ARITHMETIC.search(word):
            return True
        if word in DECLARING_WORDS and any(INTEGER_ATTRIBUTE.fullmatch(option) for option in
                                           itertools.takewhile(lambda following: following[:1] in ("-", "+"),
                                                               words[at + 1:])):
            return True
    return False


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


def unnamed_api_hint(dest_args: list[str]) -> str:
    """What to write when a send was stopped for being a `gh api` call whose path names no repository."""
    words = [word for word in dest_args[1:] if not word.startswith("-")] \
        if dest_args[:1] == ["--gh-argv-inline"] else []
    if words[:1] != ["api"] or any(corpus_module().GH_API_REPO.match(word) for word in words):
        return ""
    return (". The path of this `gh api` call names no repository, and the folder it is typed in does not choose "
            "one: name it in the path (`repos/<owner>/<repo>/...`)")


def load_state(session: str) -> dict:
    """A session's marks and the pages its browser tabs were opened at (session_state), each mark of
    an area read under the area's name now (corpus-scan's load_renames: a renamed area's marks keep
    its old name, as no mark is taken away)."""
    state = session_state.load(STATE, session)
    state["areas"] = under_names_now(state["areas"])
    return state


def under_names_now(marks: list[str]) -> list[str]:
    """The marks, each read under the name its area has now."""
    if not marks:
        return marks
    try:
        module = corpus_module()
        if set(marks) - set(module.load_areas(AREAS)) - {EXEMPT, NO_AREA}:
            return module.renamed(marks, module.load_renames(AREAS))
    except Exception:  # noqa: BLE001 -- a broken areas.txt refuses every call through load_areas
        pass
    return marks


def add_marks(session: str, names: set[str]) -> None:
    """Add areas to a session's own marks (a conversation carried over from a session that read there)."""
    if names:
        session_state.add(STATE, session, areas=names)


outer = area_roles.outer


def carried(target: Path, areas) -> list[str]:
    """The names (or globs) of the areas whose text a repository at this place may hold: what the
    `_carries` lines give the place's own areas, the innermost ones holding it."""
    own = area_roles.innermost(target, areas)
    lines = load_carries()
    return [pattern for name in sorted(own) for pattern in lines.get(name, ())]


def allowed(target: Path, marks: set[str], areas, held_here: list[str] | tuple = (), around: bool = False) -> bool:
    """Whether a session with these marks may write or send to a place it resolved to (a public or
    personal destination is None and never reaches here). A place in no area passes: the guard stops
    what it knows leaves an area, not what is unlisted. A place in areas passes when it is inside
    every mark and in no other area, but an area around a mark (the company around its client).
    A mark that `held_here` names is one the place may hold the text of (see carried): it does not
    count against the place. With `around`, a place need not be inside every mark: one in the areas of
    the marks and the areas around them passes too (a folder no repository holds, see may_write)."""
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
    return ((around or all(inside(target, m, areas) for m in marks))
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


def handoff_refusal(folder: Path, parts: list[tuple[Path, str]], areas) -> str | None:
    """Why these texts may not go into the handoff folder (a copy of a private document of an area the
    folder is outside of), or None. Judged as a send into the folder's innermost areas. Each of `parts` is
    the folder of a file and the text that goes into it: a relative path of the text is read from there."""
    own = sorted(area_roles.innermost(folder, areas))
    lines: list[str] = []
    into = []
    for written_at, part in parts:
        found = part.splitlines()
        into.append([len(lines) + 1, len(lines) + len(found), str(written_at)])
        lines += found
    text = "\n".join(lines)
    if not own or not text.strip():
        return None
    import subprocess
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8",
                                     dir=os.environ.get("TMPDIR") or None) as fh:
        fh.write(text)
    folders = Path(f"{fh.name}.into")
    try:
        folders.write_text(json.dumps(into), encoding="utf-8")
        r = subprocess.run(["python3", str(CORPUS), "--dest-area", ",".join(own), "--text", fh.name,
                            "--into", str(folders), "--budget", str(HANDOFF_SCAN_SECONDS)],
                           capture_output=True, text=True, timeout=HANDOFF_SCAN_SECONDS)
    except (subprocess.TimeoutExpired, OSError):
        return "the private-document scan could not run, so what it holds could not be judged"
    finally:
        os.unlink(fh.name)
        folders.unlink(missing_ok=True)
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
    area's readers must not meet. A target in an agent's own folder (its notes, which hold its own
    names) or in the platform's settings (read by the tools, and naming the agents' folders) is left
    out (guard_places.own_folders)."""
    lists = guard_places.words_folder()
    found: dict[str, tuple[Path, Path]] = {}
    for target in targets:
        if guard_places.in_own_folder(target):
            continue
        for name, folder in areas:
            if name not in found and holds(folder, target) \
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
SPAWNS = later_pattern(r"\b(?:subprocess|Popen|os\.(?:system|popen|fork\w*|spawn\w*|exec\w*|posix_spawn\w*)"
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
            shells += code_options.first_code(os.path.basename(head[0]), head[1:])
            shells += [here_string] if here_string is not None else []
    shells += [code for program, code, _ in ran_scripts(command, cwd) if SHELL_CODE.fullmatch(os.path.basename(program))]
    others = [code for _, code, _ in handed_code(command, cwd)]
    return any(SPAWNS.search(code) for code in others) or any(acts_later(code, cwd, depth + 1) for code in shells)


# Programs that write what the files they are handed hold, and never their names (GNU sed's `F` writes
# a name, so gsed is not one). head and tail name each file when handed several or told to (`-v`), so
# only one file, unnamed, is theirs.
NAMES_FILES = re.compile(r"--verbose|-[A-Za-z0-9]*v[A-Za-z0-9]*")
# A redirection of the standard error (`2>`, `2>&1`, `&>`, `|&`): a program's error names the file it
# could not read, so the files it is handed may then be written as names.
ERRORS_REDIRECTED = re.compile(r"(?<![\w$])2>|&>|>&|\|&")
# What takes up what a command prints (a redirection, a pipe, a substitution, `script`) or the words of the one
# before (`$_`): a path a program prints or is handed may then be written.
OUTPUT_TAKEN = re.compile(r">|`|(?<!\|)\|(?!\|)|\$\(|\$\{?_\b|(?<![\w.-])script\s")


def put_words(words: list[str], head: list[str], here: str, *, errors_redirected: bool = False,
              output_taken: bool = False) -> list[str]:
    """The words of a command that can be put where it writes. A copy (cp, mv, install, ln) puts the
    last name of each path it is handed, not the folders above it, except the paths a symbolic link is made
    to (it holds them as typed). A call that opens an archive or copies a tree (`puts_read_names`) puts the last
    name alone of what it reads, unless the line takes up what it prints (`output_taken`). A program that writes what a file
    holds (`prints` all of a file) puts none of the files it is handed that are there now: what it writes of
    them is not seen, as what any program reads is not -- unless the line redirects the standard error
    (`errors_redirected`), where an error names the file, or a sed script holds an `F` (GNU sed writes
    the file's name). Any other command puts its words whole (an `echo /x` writes `/x`)."""
    tool = os.path.basename(head[0]) if head else ""
    lead = words[:len(words) - len(head)]
    if tool in registry.names_with("writes", operand="last", remote=None):
        # A symbolic link holds the path it leads to: the paths it is made to are put whole.
        leads_to = {source for source, _ in link_made(tool, head[1:], here)} \
            if makes_symbolic_links(tool, head[1:]) else set()
        return lead + [head[0]] + [word if word.startswith("-") or word in leads_to
                                   else os.path.basename(word.rstrip("/")) for word in head[1:]]
    if tool in registry.names_with("archive", puts_read_names=True) and not output_taken:
        read = archive_use(tool, head[1:]).read
        # a word that stands twice may be the folder it opens into as well
        return lead + [head[0]] + [os.path.basename(word.rstrip("/")) if word in read and head.count(word) == 1 else word
                                   for word in head[1:]]
    if tool in registry.names_with("reads", prints=("all", "one")) and not errors_redirected:
        files = [word for word in head[1:]
                 if not word.startswith("-") and path_checks.is_file(Path(real(word, here)), untold=False)]
        names = tool == "sed" and any("F" in word for word in head[1:] if word not in files)
        if not names and (tool in registry.names_with("reads", prints="all")
                          or (len(files) == 1 and not any(NAMES_FILES.fullmatch(word) for word in head[1:]))):
            return lead + [word for word in head if word not in files]
    return list(words)


# Commands that leave something behind for the commands after them (a variable, a function, a place, a trap, a
# shell option, what a script defines), so what one of them is handed may be written later.
STATE_SETTERS = frozenset({"export", "declare", "typeset", "local", "readonly", "read", "mapfile", "readarray", "alias",
                           "unalias", "eval", "source", ".", "set", "shopt", "trap", "pushd", "popd", "cd", "let",
                           "getopts", "exec", "hash", "unset", "umask", "enable", "builtin", "command"})
PIPES = ("|", "|&")
# Commands that run text or words the line does not show where they stand: a line with one is read whole where no
# command of it is seen to write.
RUNS_UNSEEN = frozenset({"eval", "source", ".", "alias", "exec"})
#: What a path a command only reads or runs is read as once it is taken out.
READ_PATH = "READ_PATH"


class Put(NamedTuple):
    """What one command of a line may put where the line writes (writing_parts)."""

    words: list[str]        # its words, a path it only reads or runs taken out (READ_PATH)
    fed: list[str]          # what is fed to it and the code of the scripts it runs, as read already
    alone: bool             # its output reaches no area (reaches_no_area)
    named: list[str]        # the files its redirections write, as the line spells them


def without_quoted_bodies(command: str) -> str:
    """The command without the bodies of the heredocs whose delimiter is quoted: what is left is what the shell
    expands."""
    out, pos = [], 0
    for found in read_heredocs(command):
        opening = HEREDOC.match(command, found.opening_start)
        if opening and opening.group(2):
            out.append(command[pos:found.line_end + 1])
            pos = found.body_end
    out.append(command[pos:])
    return "".join(out)


def reaches_no_area(steps: list, at: int, depth: int, writing: bool) -> bool:
    """Whether the command at `at` of a line (a step as stepped_commands gives it, standing `depth` groups deep) is one
    whose output reaches no area: it writes into none (`writing`), to no file at all and makes no symbolic link,
    takes no part in a pipe,
    stands in no group, subshell, loop or function, and leaves nothing behind for the commands after it
    (STATE_SETTERS, an assignment, `printf -v`). What such a command is handed is no word written where the line writes."""
    words, redirects, _, ended_by = steps[at]
    head, lines, nested = program_words(words)
    if writing or depth or compound_nesting(words) or ended_by in PIPES + ("(", ")") or (at and steps[at - 1][3] in PIPES):
        return False
    if any(">" in operator for operator, _ in redirects):     # a file it writes may be copied into an area later
        return False
    if head and makes_symbolic_links(os.path.basename(head[0]), head[1:]):   # so may a link, holding the path typed
        return False
    if not head or len(head) != len(words) or lines or nested or os.path.basename(head[0]) in STATE_SETTERS:
        return False
    return not (os.path.basename(head[0]) == "printf" and "-v" in head[1:])


def writing_parts(command: str, cwd: str, holds, *, written: list[Path], folders: list[Path],
                  fresh_temporary: bool = False, mask: Callable[[str], str] | None = None,
                  paths_mask: Callable[[str], str] | None = None) -> list[str]:
    """What a command line puts where `holds` says yes, read command by command as the shell runs
    them (a `cd` moves the rest, a subshell gives the place back): every command from the head of the
    line up to the last one that writes there, and up to the close of the loop or group around it.
    What is written comes in through those commands: a variable set before, an earlier stage of a
    pipe, a file written first and then moved. Of each, its words (a copy's paths by their last name,
    the files a program that writes what they hold reads not at all), the heredocs and here-strings fed
    to it and the code of the scripts it runs.

    Two kinds of path are left out, as no command puts them into what is written. The folder a `cd`
    goes to, when no command read can write where it stands (written_words.prints_no_folder: `pwd`
    can). And, of a command that reaches no area, the paths it only reads or runs
    (written_words.read_paths). A line that holds `$_` or `$BASH_EXECUTION_STRING` writes its own words again: none
    is left out of it, and each command's words are put whole.

    The commands after the last write are not what is written, unless one of them may write there
    unseen (untold_writes.py: `written`, what reading the whole line sees it write, `folders`, the
    areas' folders, `fresh_temporary`, as `written` was read). Then every command is read, and so is
    every command when none by itself is seen to write there, with the files their redirections write.

    The whole line and the code it runs are read when the line cannot be split, when no command is seen
    to write there and one runs what the line does not show (RUNS_UNSEEN), when its loops and groups do
    not close, and when a command within the stretch read acts later in the line (one sent to the
    background, a trap, a function defined, an `exec` that only opens a file), or hands on to run what
    does, at any depth (code_acts_later).

    `mask` is put over what comes from the line itself (its words, heredocs and here-strings), not over
    the code of the scripts it runs; `paths_mask` over the words of each command that reaches no area
    (reaches_no_area), one by one, when a command by itself is seen to write there."""
    mask = mask or (lambda line: line)
    paths_mask = paths_mask or (lambda word: word)
    whole = [mask(command), *(code for _, code, _ in ran_scripts(command, cwd))]
    line, fed = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return whole
    standing = Standing(cwd, line=line)
    bodies = list(fed)
    errors_redirected, output_taken = bool(ERRORS_REDIRECTED.search(line)), bool(OUTPUT_TAKEN.search(line))
    puts: list[Put] = []
    commands: list[written_words.Command] = []
    line_is_written = written_words.writes_the_line(command)
    writes: list[bool] = []
    acts_later_at: list[bool] = []
    depths: list[int] = []
    described: list[untold_writes.Step] = []
    depth = 0
    for at, (words, redirects, here_string, ended_by) in enumerate(steps):
        count = sum(1 for operator, _ in redirects if operator in ("<<", "<<-"))
        mine, bodies = bodies[:count], bodies[count:]
        head = program_words(words)[0]
        later = step_acts_later(steps, at)
        put = Put([], [], False, [])
        writing = False
        targets: list[Path] = []
        if head and standing.move(os.path.basename(head[0]), head[1:]):
            # Where the line stands can be written from there on (`pwd`, `env`): the folder is put here, and
            # left out below when nothing read can write it.
            put = put._replace(words=list(words))
        elif words or redirects or mine or here_string is not None:
            step = " ".join(shlex.quote(word) for word in words) + "".join(
                f" {operator} {shlex.quote(target)}" for operator, target in redirects if operator not in ("<<", "<<-"))
            step += "".join(f" <<'GUARD_BODY_{n}'\n{body}\nGUARD_BODY_{n}" for n, (_, body) in enumerate(mine))
            if here_string is not None:
                step += f" <<< {shlex.quote(here_string)}"
            targets = write_targets(step, standing.here)
            writing = any(holds(target) for target in targets)
            later = later or code_acts_later(step, standing.here)
            alone = reaches_no_area(steps, at, depth, writing)
            read = written_words.read_paths(
                head, standing.here, fed_files(steps, at, standing.here),
                system=SYSTEM_BINARIES, writes_no_file=reads_only) if alone and not line_is_written else frozenset()
            lead = len(words) - len(head)
            kept = [READ_PATH if at - lead in read else word for at, word in enumerate(words)]
            put = Put(list(kept) if line_is_written
                      else put_words(kept, kept[lead:], standing.here, errors_redirected=errors_redirected,
                                     output_taken=output_taken),
                      [mask(body) for _, body in mine]
                      + ([mask(here_string)] if here_string is not None else [])
                      + [code for _, code, _ in ran_scripts(step, standing.here)], alone,
                      [target for operator, target in redirects
                       if untold_writes.writes_a_file([(operator, target)])])
        commands.append(written_words.Command(words, head, redirects, ended_by))
        described.append(untold_writes.Step(head, targets, untold_writes.writes_a_file(redirects)))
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
    to_last_write = end is not None and not untold_writes.any_unseen(
        described, line, written=written, folders=folders, holds=holds,
        written_from_root=lambda: write_targets(command, os.sep, fresh_temporary=fresh_temporary),
        filled=lambda word: with_values_held(word, line),
        chained=lambda word: with_values_held(word, line, chained=True))
    none_seen = end is None      # no name of a file it makes there is seen either: they are read too
    if none_seen and any(os.path.basename(word) in RUNS_UNSEEN
                         for each in commands for word in each.words[:len(each.words) - len(each.program) + 1]):
        return whole
    codes: list[str] = []
    if not to_last_write:
        end, codes = len(steps) - 1, whole[1:]     # a script run by a name in a variable is read from the whole line
    if not steps or min(depths) < 0 or any(acts_later_at[:end + 1]):
        return whole
    no_folder = written_words.prints_no_folder(without_quoted_bodies(command), commands[:end + 1],
                                               system=SYSTEM_BINARIES)
    parts: list[str] = []
    for each, put in zip(commands[:end + 1], puts):
        folder: frozenset[str] = frozenset()
        if no_folder and each.program and os.path.basename(each.program[0]) == "cd":
            folder = frozenset(word for word in each.program[1:] if not word.startswith("-"))
        parts += [mask(READ_PATH if word in folder else paths_mask(word) if put.alone and not none_seen else word)
                  for word in put.words]
        parts += put.fed
        if none_seen:
            parts += [mask(name) for name in put.named]
    return parts + codes


def area_words_refusal(tool: str, args: dict, cwd: str, areas) -> str | None:
    """Why what a call writes into an area's folders may not go there, or None: it holds a word of
    that area's own list (area_word_lists), as a send to that area would. What is read is what the
    call puts there: the text an Edit or a Write writes, and for a command its line up to the last
    command that writes there (writing_parts: their words, what is fed to them, the code of the
    scripts they run), and the names of the files and folders it makes there. What a program reads
    from elsewhere and writes is not seen."""
    if tool in WRITES:
        targets = [real(args.get("file_path") or args.get("notebook_path") or "", cwd)]
        text = written_text(tool, args)
    elif tool == "Bash":
        command = args.get("command", "")
        fresh_temporary = names_new_temporary_places(command, cwd)
        targets = write_targets(command, cwd, fresh_temporary=fresh_temporary)
        held = area_word_lists(targets, areas)
        held_targets = {target for _, target in held.values()}
        # A path into an agent's folder that the command only reads or runs, or that a command reaching no area
        # is handed, names the folder, not what is written: the folder's name is left out of the line there
        # (agent_roots), all of them when each stands where a path is read or run, else one command's words by one.
        # None of them is left out of a line that writes its own words again (`$_`). Most lines hold no such mark, and
        # the part that reads one is loaded only for those that do.
        spellings = None if any(mark in command for mark in ("$_", "${_", "BASH_EXECUTION_STRING")) \
            and written_words.writes_the_line(command) \
            else agent_roots.pattern(guard_places.agents_folder())
        read_or_run = agent_roots.inside(spellings, read_or_run_paths(command, cwd))
        masks = agent_roots.masked(command, spellings, read_or_run) != command
        text = "\n".join(writing_parts(
            command, cwd, lambda path: bool(area_word_lists([path], areas)),
            written=targets, fresh_temporary=fresh_temporary,
            folders=[folder for name, folder in areas if (guard_places.words_folder() / f"{name}.txt").is_file()],
            mask=(lambda line: spellings.sub(agent_roots.PLACEHOLDER, line)) if masks else None,
            paths_mask=lambda word: agent_roots.masked_word(word, spellings))) \
            if held_targets else ""
    else:
        return None
    # A name that is not there yet is written by the call, whatever feeds the file (`> <word>.md`). The folders a
    # command makes stand in its words (`mkdir`), and a path the environment spells (`> "$PWA_NOTE"`) may be read
    # here below the folder the command stands in, so of a command only the file's own name is taken.
    made = [path.name for target in targets if area_word_lists([target], areas)
            for path in (target, *(target.parents if tool in WRITES else ())) if not os.path.lexists(path)]
    text = "\n".join(filter(None, (text, *dict.fromkeys(made))))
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
                    + f"\n  {words_hint()}")
    finally:
        os.unlink(fh.name)
    return None


def area_whole_edit_refusal(tool: str, args: dict, cwd: str, areas) -> str | None:
    """Why the file an Edit, a MultiEdit or a NotebookEdit leaves may not stay as it will be, or None:
    it holds a word of the list of the area it is in (area_word_lists) in more places than it does
    now (area_edits), as the text the call writes was already held to that list (area_words_refusal)."""
    target = real(args.get("file_path") or args.get("notebook_path") or "", cwd)
    if not (lists := area_word_lists([target], areas)):
        return None
    import area_edits   # loaded where it is used: it starts a scan, which most calls never do
    return (why := area_edits.refusal(tool, args, target, lists)) and f"{why}\n  {words_hint()}"


def unread_interpreter(words: list[str], here: str, handed_on: bool) -> bool:
    """Whether `words` run an interpreter's code that was not read (ran_scripts): a module run by its
    name (`python3 -m pkg`), or code in a file that a program before it hands on (`handed_on`)."""
    tool = os.path.basename(words[0]) if words else ""
    if calls.language_of(tool) in (None, "shell") or calls.read(Call(tuple(words), here)).sources:
        return False
    if code_options.stands(tool, words[1:]):
        return False        # the code is in the line: handed_code reads it
    return handed_on or any(word.startswith("-m") for word in words[1:])


def runs_unread_code(command: str, cwd: str, depth: int = 0) -> bool:
    """Whether a command runs code of an interpreter that the guard could not read before the call: a
    module run by its name (`python3 -m pkg`), a file `xargs` or `find -exec` hands to it. Where such
    code writes cannot be told."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    standing = Standing(cwd, line=line)
    for words, _, _, ended_by in read_steps(line, written=written):
        rest, lines, nested = program_words(words)
        inside = [*lines, *map(shlex.join, nested)]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            here = standing.here
            # What a program that hands the files it is given on to the program after it (`echo run.py | xargs
            # python3`) hands on is not in the line, so it is not read.
            hands_on = os.path.basename(words[0]) in registry.names_with_any(("runs_rest", "code"), hands_input=True)
            if unread_interpreter(rest, here, hands_on) \
                    or any(unread_interpreter(inner, here, True) for inner in nested):
                return True
            if SHELL_CODE.fullmatch(os.path.basename(rest[0])):
                inside += code_options.first_code(os.path.basename(rest[0]), rest[1:])
        if depth < NESTED and any(runs_unread_code(code, standing.here, depth + 1) for code in inside):
            return True
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return False


def runs_unread_startup(command: str, cwd: str, depth: int = 0) -> bool:
    """Whether a command line starts a shell that may run code first that was not read: `BASH_ENV` or `ENV` is
    given a name the line does not spell out (`BASH_ENV=$F bash x.sh`), or a file the guard reads no text of
    (calls.read, `startup_unread`). The file is read where the line names it (`startup` of the call); what it
    holds cannot be judged here, and the shell runs it whatever the rest of the line does, so the call is refused."""
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    standing = Standing(cwd, line=line)
    for words, _, _, ended_by in read_steps(line, written=written):
        rest, lines, nested = program_words(words)
        inside = [*lines, *map(shlex.join, nested)]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            if calls.read(Call(tuple(rest), standing.here)).startup_unread:
                return True
            if SHELL_CODE.fullmatch(os.path.basename(rest[0])):
                inside += code_options.first_code(os.path.basename(rest[0]), rest[1:])
        if depth < NESTED and any(runs_unread_startup(code, standing.here, depth + 1) for code in inside):
            return True
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return False


#: A variable given what mktemp prints (group 1: its name).
MKTEMP_ASSIGNED = re.compile(r"""\b([A-Za-z_]\w*)=["']?(?:\$\(|`)\s*mktemp\b""")
#: Where a command that fills the variables it is named starts: `read`, and its kind.
FILLS_NAMED = (r"""(?:^|[;&|({]|\b(?:while|until|if|then|do|else)\b)[ \t]*(?:IFS=(?:'[^']*'|"[^"]*"|[^\s'"]*)[ \t]+)?"""
               r"""(?:read|mapfile|readarray|getopts|printf[ \t]+-v)\b[^;&|<\n#]*?""")


def refills_temporary(code: str) -> bool:
    """Whether shell code gives a variable what mktemp prints, or a name under it (`f="$T/x"`), and also
    fills that variable another way (`read T`, `for T in`, `T+=`): what it holds where it is used is
    then not told."""
    names = set(MKTEMP_ASSIGNED.findall(code))
    for name in list(names):
        names.update(re.findall(rf"""\b([A-Za-z_]\w*)=["']?\$\{{?{name}\b""", code))
    if not names:
        return False
    one = rf"(?<![\w$])(?:{'|'.join(sorted(names))})(?!\w)"
    return bool(re.search(rf"{FILLS_NAMED}(?<=[ \t]){one}|\b(?:for|select)[ \t]+{one}|{one}\+=", code, re.M))


def names_new_temporary_places(command: str, cwd: str) -> bool:
    """Whether a variable the command sets to `$(mktemp ...)` is read as a new temporary place
    (fresh_temporary of named_with_folders): not where the line or a script it runs names TMPDIR or
    fills such a variable another way. Where the environment's TMPDIR lies inside an area, the place
    is a path in it (fresh_folder reads TMPDIR as the call has it), so it is judged as one."""
    codes = {source.text for source, _ in ran_scripts_with_arguments(command, cwd)}
    return not any(re.search(r"\bTMPDIR\b", text) or refills_temporary(text) for text in [command, *codes])


def holding_fresh(target: Path) -> Path:
    """Where to look for what is written at `target`: for a path through the name fresh_folder gives
    what mktemp makes, the folder that holds it, since the name it will have is not known."""
    if FRESH_FOLDER_NAME not in target.parts:
        return target
    return Path(*target.parts[:target.parts.index(FRESH_FOLDER_NAME)])


def code_run(command: str, cwd: str) -> tuple[bool, bool]:
    """(whether the command runs code, whether that code writes where it does not say): code in the line, a file
    of code, or code the guard did not read; a target that is not made of what the code holds, another language's
    code, or a word handed to a script that holds a value the line does not show."""
    ran = ran_scripts_with_arguments(command, cwd)
    run_codes = {source.text for source, _ in ran}
    inline = [(program, code) for program, code, _ in handed_code(command, cwd) if code not in run_codes]
    unread = runs_unread_code(command, cwd)
    unsaid = unread \
        or any(not SHELL_CODE.fullmatch(source.program) and (
            calls.arguments.python_writes_where_unknown(source) if source.program.startswith("python") else True)
            for source, _ in ran) \
        or any(code_writes.python.writes_where_unknown(code) if program.startswith("python") else True
               for program, code in inline) \
        or any(UNKNOWN.search(word) for source, _ in ran for word in source.arguments)
    return bool(ran or inline or unread), unsaid


def code_write_marks(command: str, cwd: str, areas) -> list[area_marks.AreaMark]:
    """The folders of areas that keep a word list of their own that this command may write text into,
    for the check after the call (area_after): what code writes is made when it runs, and what a copy
    writes is in a file the line only names, so the words are in no line the guard reads before. The
    folders are those that hold a path the command names as written (write_targets), or a script writes
    where its arguments say (script_argument_orders), and, when code writes where it does not say
    (`open(os.environ["DEST"], "w")`, another language's code, code the guard did not read, a path made
    of a shell variable), those that hold this session's work folder. A path in an agent's own folder
    or in the platform's settings (guard_places.own_folders) is none of them. Where code is run, the folder of a file it names is looked at in full:
    the code may write below it; for a copy only the folder it names. A folder of an area the session
    may not read, inside one it reads, is not looked at (`skips`): what changes there is not named to
    a session that may not read it.

    This reading only says where to look and refuses nothing, so it takes three things for what they
    are, which the readings before a call do not: a variable set to `$(mktemp ...)` names a new
    temporary place (`2> "$errors"` is no file of the folder the command stands in; not where the line
    or a script it runs names TMPDIR or fills such a variable another way), a path inside a sentence
    Python code prints is no place it writes, and a number or an option handed to a script whose use
    of its words cannot be read (`306`, `--squash`) is no file it writes (script_argument_orders
    without `plain_guesses`)."""
    ran = ran_scripts_with_arguments(command, cwd)
    fresh = names_new_temporary_places(command, cwd)
    runs_code, unknown = code_run(command, cwd)
    lists = guard_places.words_folder()
    # what the code writes where the words handed to it say is a target too (`python3 fix.py <path>`)
    said = script_argument_orders(command, cwd, None, refuses=lambda path: bool(area_word_lists([path], areas)),
                                  fresh_temporary=fresh, printed_paths=False, plain_guesses=False)[0] if ran else []
    written = named_with_folders(command, cwd, fresh_temporary=fresh, printed_paths=False)[0]
    targets = [target for target in map(holding_fresh, [*written, *said]) if not guard_places.in_own_folder(target)]
    if not targets and not unknown:
        return []
    home = work_folder() if unknown else None
    reachable = reach(areas)
    marks = []
    for name, folder in areas:
        if not (words := lists / f"{name}.txt").is_file():
            continue
        walks = [(target, True) if path_checks.is_dir(target, untold=True) else (target.parent, runs_code)
                 for target in targets if holds(folder, target)]
        if home is not None and holds(folder, home):
            walks.append((home, True))
        if walks:
            skips = tuple(inner for other, inner in areas if holds_below(folder, inner)
                          and reachable is not None and other not in reachable and other not in (EXEMPT, NO_AREA))
            named = tuple(target for target in targets if holds(folder, target)
                          and not path_checks.is_dir(target, untold=True))
            marks.append(area_marks.AreaMark(name, str(folder), str(words), walks, skips, named))
    return marks


def has_head(repo: Path) -> bool:
    return judging_git.run(["rev-parse", "--verify", "-q", "HEAD"], folder=repo,
                           capture_output=True).returncode == 0


def status_paths(top: Path, here: Path, untracked: str, pathspecs: tuple[str, ...] = ()) -> list[Path] | None:
    """The changed files `git status` lists from `here` (limited to `pathspecs` when given), as paths
    under the repository's top, a rename or copy with its source; None when git fails."""
    r = judging_git.run(["status", "--porcelain", "-z", f"--untracked-files={untracked}",
                         *(["--", *pathspecs] if pathspecs else [])], folder=here, capture_output=True, text=True)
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
    if scope is None:
        return status_paths(top, top, "all")
    staged = judging_git.run(["diff", "--cached", "--name-only", "-z", "--no-renames"], folder=top,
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


def added_by_folder(diff: str, top: Path, unnamed: Path) -> list[tuple[Path, str]]:
    """(the folder of a file, a line `diff` adds to it) for every added line of a `git diff` of the repository
    at `top`; `unnamed` stands for the folder of a file whose name git writes in quotes."""
    added: list[tuple[Path, str]] = []
    folder, header = unnamed, True
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            folder, header = unnamed, True
        elif line.startswith("@@"):
            header = False
        elif header and line.startswith("+++ b/"):
            folder = (top / line[6:].rstrip("\t")).parent
        elif not header and line.startswith("+"):
            added.append((folder, line[1:]))
    return added


def handoff_commit_refusal(repo: Path, areas, scope: commit_scope.CommitScope | None = None) -> str | None:
    """Why a commit in this repository is not a handoff (a change it takes outside every handoff
    folder, or a changed text the scan refuses), or None. The changes it takes come from `scope`
    (commit_takes); a change left in the working tree that the commit does not take is not read."""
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
        diff = judging_git.run(["-c", "core.quotepath=false", "diff", "--no-color", "--src-prefix=a/", "--dst-prefix=b/",
                                "HEAD", "--", *map(str, changed)], folder=top,
                               capture_output=True, text=True).stdout if has_head(top) else ""
        parts = added_by_folder(diff, top, folder)
        for path in changed:
            tracked = judging_git.run(["ls-files", "--error-unmatch", str(path)], folder=top,
                                      capture_output=True).returncode == 0
            try:
                if path_checks.kind(path) == path_checks.FILE and not tracked:
                    parts.append((real(path).parent, path.read_text(encoding="utf-8", errors="replace")))
            except (path_checks.Unjudged, OSError, ValueError):
                return f"{path} cannot be read, so what it holds cannot be scanned"
        if why := handoff_refusal(folder, parts, areas):
            return why
    return None


def publishes_outside(place: Path, areas) -> bool:
    """Whether the repository at this place, in no area, publishes outside every area: a public
    repository, or one `destinations.txt` declares outside."""
    root = repo_root(place)
    if root is None or area_as_written(place, areas) is not None:
        return False
    return asked_once("publishes", root, lambda: any(
        url and destination(root, ["--dest", url])[0] is None for url in push_urls(root, None)))


def held_by_copies_line(target: Path) -> bool:
    """Whether a `file:` line of destinations.txt ending with `copies` holds this place, where what is
    written is compared with the private documents of other areas (handed.py). A folder is asked as
    what lands in it. False for a declaration that cannot be read."""
    judged = outgoing_module().send_scan_module(SEND_SCAN)
    if not judged.has_copies_lines():
        return False
    name = judged.file_name(target) + ("/" if path_checks.kind(target) == path_checks.FOLDER else "")
    try:
        return judged.placed(name)[3]
    except judged.Broken:
        return False


def shutting_marks(target: Path, marks: set[str], areas: area_roles.Areas) -> set[str]:
    """The marks that close a folder no repository holds to the session, though the place is one of its
    areas or around one (area_roles.unmet_marks); none where a declaration keeps it open: a `_carries`
    line of the place's own area naming every one of them, or a `copies` line holding the file."""
    if area_of(target, areas) == EXEMPT:
        return set()
    unmet = area_roles.unmet_marks(target, marks, areas)
    if not unmet:
        return set()
    import fnmatch   # loaded where it is used: most calls carry nothing
    patterns = carried(target, areas)
    if all(any(fnmatch.fnmatchcase(m, pattern) for pattern in patterns) for m in unmet) or held_by_copies_line(target):
        return set()
    return unmet


def intake_refusal(tool: str, args: dict, cwd: str) -> str | None:
    """Why a call is refused for a table of intake boxes (intake.txt) that cannot be read as written, or None."""
    if mends_table(tool, args, cwd, INTAKE):
        return None
    try:
        intake_boxes.IntakeBoxes.load(INTAKE)
    except intake_boxes.IntakeBroken as broken:
        return INTAKE_BROKEN.format(why=broken)
    return None


def held_to_intake(target: Path, marks: set[str], areas: area_roles.Areas) -> tuple[list[Path], list[str]] | None:
    """What holds a write of this place, which no repository holds, to the intake boxes: (the boxes that take
    files, why each of the others takes none), or None where the write is not held. A session that read an
    area inside a boundary with a box writes that boundary's common folders only into a box that takes files,
    or where a `copies` line holds the file (and so compares it); into a box that takes none it writes nothing.
    A table that cannot be read has refused the call before this is asked (intake_refusal)."""
    try:
        boxes = intake_boxes.IntakeBoxes.load(INTAKE)
    except intake_boxes.IntakeBroken:
        return None
    if not (held := boxes.held_at(target, marks, areas)):
        return None
    compared = outgoing_module().send_scan_module(SEND_SCAN).box_compared
    faults = {box: why for box in held if (why := boxes.fault(box, areas, compared))}
    if not any(boxes.covers(box, target, areas) for box in faults) and held_by_copies_line(target):
        return None
    return [box.folder for box in held if box not in faults], list(faults.values())


def openings_note(target: Path, marks: set[str], areas: area_roles.Areas) -> str:
    """What a refusal adds where the line of the innermost marks is what refused (shutting_marks): the two
    declarations that keep such a folder writable; where the intake boxes are (held_to_intake): the boxes,
    and why one takes nothing. Empty for every other refusal."""
    if repo_root(target) is not None or not allowed(target, marks, areas, around=True):
        return ""
    if unmet := shutting_marks(target, marks, areas):
        return (f". Outside a repository, it stays writable where a `_carries` line of the area holding it names "
                f"{', '.join(sorted(unmet))}, or a `file:` line of destinations.txt ending with `copies` holds the file")
    if (held := held_to_intake(target, marks, areas)) is None:
        return ""
    boxes, faults = held
    note = (f". Or put it into {' or '.join(map(str, boxes))}: what goes in there is compared with the private "
            f"documents") if boxes else ""
    return note + "".join(f". A box is shut: {why}" for why in faults)


def may_write(target: Path, marks: set[str], areas) -> bool:
    """A marked session may write a file where the place is allowed to it. Outside a git repository
    that is the areas of its marks and the areas around them (the company around its client): the text
    stays on this machine, and what leaves it later is judged when it leaves. Of those, the area the
    place lies in most closely must be each innermost mark or around it (shutting_marks): a session
    that read two clients writes into neither. Where that area keeps an intake box, a session that
    read an area inside it writes only into the box (held_to_intake). Inside a repository the place must
    be inside every mark, and -- for a repository in no area -- what it pushes to must not be outside
    every area (a public repository, or one declared outside such as a personal account's).

    A repository with no remote, in an area whose `_carries` line names other areas, may hold their
    text: a session that read them writes and commits there. It sends nothing anywhere, and what
    leaves it later (a push once it has a remote, a `gh` call, a message) is judged as before."""
    root = repo_root(target)
    if root is None:
        return allowed(target, marks, areas, around=True) and not shutting_marks(target, marks, areas) \
            and held_to_intake(target, marks, areas) is None
    if not allowed(target, marks, areas):
        held_here = carried(target, areas)
        if not held_here or has_remote(root) or not allowed(target, marks, areas, held_here):
            return False
    return area_as_written(target, areas) is not None or not publishes_outside(target, areas)   # in an area, or the exempt notes


def may_remove(target: Path, marks: set[str], areas) -> bool:
    """A marked session may remove a file where every area holding it is one of its marks, an area around one
    (the company around its client), or an area inside one of its innermost marks (a mark no other of its marks
    lies inside: a session that read only the company removes in a client's folder, one that read a client and
    its company does not in another client's). What is removed carries no text, so a repository in an area is
    judged as a folder; one in no area is refused where it publishes outside every area, as a write there is,
    and a folder in no area passes."""
    if area_of(target, areas) == EXEMPT:
        return True
    root = repo_root(target)
    if root is not None and area_as_written(target, areas) is None and publishes_outside(target, areas):
        return False
    return not held_beyond(target, marks, areas)


def held_beyond(target: Path, marks: set[str], areas) -> bool:
    """Whether an area holds `target` that is none of `marks`, around none of them and inside none of the innermost:
    another boundary's. Told from the names of the areas and the path alone: git is asked nothing."""
    held = {n for n, _ in areas if n not in (EXEMPT, NO_AREA) and inside(target, n, areas)}
    innermost = area_roles.innermost_marks(marks, areas)
    return not all(h in marks or any(outer(h, m, areas) for m in marks) or any(outer(m, h, areas) for m in innermost)
                   for h in held)


# A repository's own hooks run only where the machine trusts them (`guard.localHooks`, `guard.hookOwners`):
# writing either widens that trust, so it is a guard key as `guard.scope` is.
GUARD_KEYS = re.compile(r"\b(core\.hookspath|guard\.scope|guard\.exemptprefix|guard\.localhooks|guard\.hookowners)\b", re.I)


def config_words(key: str) -> frozenset[str]:
    """What the program table says of `git config` under `key`: `read_words` and `write_words` (it reads with
    one of these, or with a key alone; it writes with one of the others, or with a key and a value),
    `options_with_value` (they consume the next word), `unset_words`, and `elsewhere_options` (where a
    write lands other than the repository's own config: the machine's guard itself lives there)."""
    return registry.words_of("git", "writes", key, subcommand="config")


HOOKS_PATH = "core.hookspath"
#: The keys a `git -c` may not set for one call: the hooks path, and the trust in a repository's own hooks.
ONE_CALL_KEYS = (HOOKS_PATH, "guard.localhooks", "guard.hookowners")


def returns_to_global_hooks(flags: set[str], positional: list[str]) -> bool:
    """Whether a `git config` takes a repository's own core.hooksPath away and nothing else, so the
    repository falls back to the machine's hooks: the guard covers it again."""
    verb = positional[:1]
    keys = positional[1:] if set(verb) & config_words("unset_words") else positional
    return bool((flags | set(verb)) & config_words("unset_words")) and not flags & config_words("elsewhere_options") \
        and bool(keys) and keys[0].casefold() == HOOKS_PATH


#: The guard keys that widen the trust in a repository's own hooks: the guard's tab may write them,
#: while the others (`core.hooksPath`, `guard.scope`, `guard.exemptPrefix`) switch the hooks off.
TRUST_KEYS = frozenset({"guard.localhooks", "guard.hookowners"})


def writes_only_trust(writes: list[tuple[list[str], set[str], list[str]]]) -> bool:
    """True when every guard key that `guard_key_writes` found written is one of TRUST_KEYS."""
    keys = {key.casefold() for _, _, positional in writes for word in positional for key in GUARD_KEYS.findall(word)}
    return bool(keys) and keys <= TRUST_KEYS


#: The one guard key write whose value the place already gives: `guard.scope corpus` in a
#: repository inside an agent's own folder (the git hooks read such a repository as `corpus`).
DERIVED_SCOPE = ["guard.scope", "corpus"]


#: The scopes a repository may hold before `guard.scope corpus` is written as it stands: none (what
#: the hooks already read in an agent's folder), `exempt` (corpus checks more) and corpus itself.
#: A stricter one (`enforced`, named here or by an include) is lowered by no agent.
SCOPES_BELOW_CORPUS = {"", "exempt", "corpus"}
#: Words that change which repository a command reaches or which config it writes: the move into
#: another folder, and the setting of the environment git reads (`GIT_DIR=...`, `env`, `export`).
REDIRECTS = later_pattern(r"^(?:cd|pushd|popd|env|export|[A-Za-z_][A-Za-z0-9_]*=.*)$")


def writes_derived_scope(command: str, cwd: str) -> bool:
    """True when every guard key the command writes is `guard.scope corpus` in the repository's own
    config, of a repository inside an agent's own folder that holds no stricter scope: it writes
    what the hooks already read there, so it is no switch-off. Only `git config ...` and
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
    `git config` in the command that writes a guard key (core.hooksPath, guard.scope, guard.exemptPrefix, the trust
    in a repository's own hooks). Each invocation is judged on its own words, so a read beside a write does not
    excuse the write. Taking a repository's own core.hooksPath away is no such write (`returns_to_global_hooks`)."""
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
        if not any(GUARD_KEYS.search(a) for a in args):
            continue
        flags, positional = config_arguments(args)
        if not returns_to_global_hooks(flags, positional) and config_writes(flags, positional):
            found.append((words[start:i], flags, positional))
    return found


def lines_handed_to_shells(command: str, stands_here: bool = True, depth: int = 0) -> Iterator[tuple[str, bool]]:
    """The command line in run order, then each command line it hands to a shell (`bash -c`, `eval`, `trap`,
    `find -exec sh -c`, `ssh <host> …`, a here-string or a heredoc fed to a shell), at every depth up to NESTED.
    With each, whether it runs where the line stands: handed over by a plain `eval` or shell, from a line
    that moves to no folder and sets nothing git reads."""
    ordered = in_run_order(command)
    yield ordered, stands_here
    if depth >= NESTED:
        return
    line, fed = split_heredocs(ordered)
    stands_here = stands_here and not any(REDIRECTS.match(word) for word in shell_words(ordered))
    for program, body in fed:
        if SHELL_CODE.fullmatch(program):
            yield from lines_handed_to_shells(body, stands_here, depth + 1)
    for words, _, here_string, _ in read_steps(line, written=command):
        rest, lines, nested = program_words(words)
        tool = os.path.basename(rest[0]) if rest else ""
        shell = bool(SHELL_CODE.fullmatch(tool))
        if shell:
            lines += code_options.first_code(tool, rest[1:])
            lines += [] if here_string is None else [here_string]
        lines += [*map(shlex.join, nested), *credentials.handed_lines(rest)]
        plain = words[:1] == ["eval"] or (shell and words == rest)
        for each in lines:
            yield from lines_handed_to_shells(each, stands_here and plain, depth + 1)


def calls_handed(command: str) -> Iterator[list[str]]:
    """The words of each call from its program on: in a command line and in each line it hands to a shell
    (lines_handed_to_shells). The body of a heredoc that is fed to no shell is text and holds none."""
    for line, _ in lines_handed_to_shells(command):
        for words, _, _, _ in read_steps(split_heredocs(line)[0], written=line):
            if rest := program_words(words)[0]:
                yield rest


#: What a variable holds where it stands for a key of git's settings, or for the section such a key begins with: the
#: sections of the keys the guard's own, the ones that move a send and the ones that hold a login.
HELD_KEY = re.compile(r"(?:core|guard|url|remote|include|includeif|credential|http)(?:\..*)?", re.I)


def keys_written(command: str) -> str:
    """`command` with each variable written out that holds a key of git's settings and whose value the line leaves
    in no doubt (`k=<key>; git config "$k" x`), so that the key is read as one typed there. A value the line does not
    say stays as written, and so does every variable that holds something else."""
    if "$" not in command or "config" not in command:
        return command
    values = destination_words.known_values(command)

    def written_out(found: re.Match) -> str:
        name = found.group(1) or found.group(2)
        value = values.get(name, "")
        held = HELD_KEY.fullmatch(value) and destination_words.set_before_use(name, command, True)
        return value if held else found.group(0)

    return VARIABLE.sub(written_out, command)


def guard_key_change(command: str, cwd: str) -> Refused | None:
    """Why the guard keys the command writes are refused, or None: in the line itself and in each line it
    hands to a shell. `guard.scope corpus` passes where the repository written is the one judged
    (writes_derived_scope)."""
    writes = []
    read = [each for spelled in dict.fromkeys((command, keys_written(command)))
            for each in lines_handed_to_shells(spelled)]
    for line, stands_here in read:
        # a key a loop hands its body (`for k in guard.scope; do git config "$k" exempt; done`) is judged in its round
        rounds = line
        if "for" in line and GUARD_KEYS.search(line):
            import written_loops
            rounds = written_loops.opened(line, every=True)
        for each in dict.fromkeys((line, rounds, keys_written(line))):
            if (found := guard_key_writes(each)) and not (stands_here and writes_derived_scope(each, cwd)):
                writes += found
    if not writes:
        return None
    if writes_only_trust(writes):
        return Refused("a git config that widens the trust in a repository's own hooks")
    return Refused("a git config that switches the hooks off", operators=True)


def config_arguments(args: list[str]) -> tuple[set[str], list[str]]:
    """(the options, the other words) of the words after `config` in a `git config`."""
    flags, positional, skip = set(), [], False
    for a in args:
        if skip:
            skip = False
        elif a in config_words("options_with_value"):
            flags.add(a)
            skip = True
        elif a.startswith("-"):
            flags.add(a.split("=", 1)[0])
        else:
            positional.append(a)
    return flags, positional


def config_writes(flags: set[str], positional: list[str]) -> bool:
    """Whether a `git config` of these options and words writes: by an option or a verb that does, or a key and
    a value with none that reads (config_words)."""
    verb = set(positional[:1])
    if flags & config_words("write_words") or verb & config_words("write_words"):
        return True
    return not (flags & config_words("read_words") or verb & config_words("read_words")) and len(positional) >= 2


def reads_git_config(words: list[str]) -> bool:
    """Whether the words of one command, its program first, are a `git config` that only reads."""
    if words[:1] != ["git"]:
        return False
    at = 1
    while at < len(words) and words[at].startswith("-"):
        at += 2 if words[at] in git_valued() else 1
    return words[at:at + 1] == ["config"] and not config_writes(*config_arguments(words[at + 1:]))


#: The folders a program named by its whole path is the machine's own.
SYSTEM_BINARIES = frozenset({"", "/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin"})


def reads_only(words: list[str], own_environment: bool) -> bool:
    """Whether the words of one command code runs as a list, its program first, write no file: a `git config` that
    only reads, or, unless `own_environment` asks for no more than that, a program no word of which writes (the
    table's `writes_nothing`) or a git subcommand that reads. A word the code does not hold is `_`."""
    if reads_git_config(words):
        return True
    program = words[0] if words else ""
    if own_environment or os.path.dirname(program) not in SYSTEM_BINARIES:
        return False
    name = os.path.basename(program)
    if name != "git":
        return name in registry.names_with("reads", writes_nothing=True)
    at = 1
    while words[at:at + 1] == ["-C"]:     # any other option before the subcommand may run a program (`-c`)
        at += 2
    subcommand, rest = "".join(words[at:at + 1]), words[at + 1:]
    if subcommand in registry.words_of("git", "reads", "subcommands", writes_nothing=True):
        return True
    return subcommand in registry.words_of("git", "reads", "subcommands", writes_nothing_when_told=True) \
        and not any(word == "_" or word.startswith(("-o", "--output")) for word in rest)


code_writes.python.only_reads = reads_only


def git_config(repo: Path, *args: str) -> str:
    return judging_git.run(["config", *args], folder=repo, capture_output=True, text=True).stdout.strip()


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
    r = judging_git.run(["remote"], folder=top, capture_output=True, text=True)
    return r.returncode != 0 or bool(r.stdout.strip())


def may_send(repo: Path) -> bool:
    """Whether a `git push` that resolves to no URL may still go somewhere from the repository: it has a remote, or its
    settings rewrite URLs (`url.*`) or name the remote of a push by a URL or a path."""
    top = repo_root(repo)
    if top is None or has_remote(top):
        return True
    named = git_config(top, "--get-regexp", r"^(url\.|branch\..*\.(push)?remote$|remote\.pushdefault$)")
    for line in named.splitlines():
        key, _, value = line.partition(" ")
        if key.startswith("url.") or ":" in value or "/" in value or (top / value).exists():
            return True
    return False


#: Subcommands that give a repository nowhere new to send: they read it, change its working tree, index and HEAD,
#: send, or fetch (keeps_remotes holds the words of `fetch` and `rebase` that do more). One in none of these (`remote`,
#: `config`, `clone`, `bisect`, which runs a command, an alias) may.
KEEPS_REMOTES = (clone_git.GIT_READS | clone_git.GIT_CHANGES_TREE | {"fetch", "push"}) - {"bisect"}
#: What may give git somewhere to send past the words of its own calls: a variable it takes its settings or repository
#: from, a file of its settings or remotes that the command names, a `gh repo` or `gh pr` call (which adds remotes), and
#: a program that runs git with what it reads added to its words.
MOVES_SETTINGS = later_pattern(r"(?<![\w-])(?:GIT_[A-Z_]+|HOME|XDG_CONFIG_HOME)=|git/config|\.gitconfig"
                            r"|\.git/(?:remotes|branches)|(?<![\w.-])gh\s+(?:repo|pr)\s|\b(?:xargs|parallel)\b.*\bgit\b")


def keeps_remotes(command: str, cwd: str, depth: int = 0) -> bool:
    """Whether nothing a command runs may give a repository somewhere to send before its `git push`: every git call of
    the command, its shell scripts and its Python code runs in a folder that is told, with no setting of its own, is one
    of KEEPS_REMOTES, and pushes to nothing but a plain remote name that is no folder."""
    if any(MOVES_SETTINGS.search(text) for text in command_texts(command)):
        return False
    *_, git_calls, outside = send_places(command, cwd)
    # send_places' own words for a git in a folder not told, and for a config the command writes
    if any("only known as it runs" in reason or "may move where git sends" in reason for reason in outside):
        return False
    for repos, sub, args, configured in git_calls:
        if configured or len(repos) > 1 or sub not in KEEPS_REMOTES:
            return False
        if sub == "fetch" and any(UNKNOWN.search(word) or word.startswith("--set-u") for word in args):
            return False
        if sub == "rebase" and any(word.startswith(("-x", "--ex")) for word in args):
            return False
        if sub == "push":
            top = repo_root(repos[0]) or repos[0]
            for kind, word in push_options.words_of(list(args)):
                if word == "--repo":
                    return False
                # A word the shell fills in may be a URL. git reads a word that is no remote as a folder, and finds
                # `<word>.git` for it too.
                if kind == "repository" and (not new_repositories.REMOTE_NAME.fullmatch(word)
                                             or any((top / f"{word}{end}").exists() for end in ("", ".git"))):
                    return False
    if depth >= NESTED:
        return True
    lines = [("\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#")), here)
             for program, code, here in ran_scripts(command, cwd) if SHELL_CODE.fullmatch(program)]
    lines += [(line, here) for program, code, here in handed_code(command, cwd)
              if calls.language_of(program) == "python" for line in code_writes.python.commands_run(code)]
    return all(keeps_remotes(line, here, depth + 1) for line, here in lines)


#: Programs a typed line may run beside a push that goes nowhere: they print, filter, test or set up the shell. One
#: belongs here only when no word of it runs another command or writes a file of its own (a redirection is the shell's,
#: and keeps_remotes reads where it leads), so `awk`, `sed`, `sort` and `uniq` do not: a `sed` that
#: only rewrites documents is judged by its words (edits_only_documents).
HARMLESS_PROGRAMS = frozenset({
    "[", "[[", ":", "basename", "cat", "cd", "cut", "date", "dirname", "echo", "exit", "export", "false", "grep", "head",
    "local", "printf", "pwd", "read", "return", "set", "shift", "tail", "test", "tr", "true", "wc"})


#: The files a plain `sed` may rewrite beside a push that goes nowhere: documents. Nothing the line runs and no
#: setting of git or ssh is one of them.
DOCUMENT_SUFFIXES = frozenset({".md", ".txt"})


def edits_only_documents(args: list[str], here: str) -> bool:
    """Whether the words of a `sed` call print or substitute (written_words.plain_sed), and every file they name is
    a document, spelled out, outside every `.git` folder."""
    if not written_words.plain_sed(args):
        return False
    operands = [word for at, word in enumerate(args)
                if word and not word.startswith("-") and args[at - 1:at] != ["-e"]]
    if "-e" not in args:
        operands = operands[1:]     # the first is the script
    for word in operands:
        if UNKNOWN.search(word) or any(mark in word for mark in "*?["):
            return False
        path = real(os.path.expanduser(word), here)
        if path.suffix.casefold() not in DOCUMENT_SUFFIXES or ".git" in (part.casefold() for part in path.parts):
            return False
    return True


def unanswered_programs(command: str, cwd: str, depth: int = 0) -> tuple[str, ...]:
    """The programs of a typed line the guard cannot answer for, each once: all but git, a shell or Python file it
    reads, a shell's or Python's code on the line, and HARMLESS_PROGRAMS. The code on the line is held to the same;
    what a script file runs is not."""
    written = spell_home(in_run_order(command))
    line, fed = split_heredocs(written)
    standing = Standing(cwd, line=line)
    lines = [(body, cwd) for program, body in fed if SHELL_CODE.fullmatch(program)]
    python_fed = any(calls.language_of(program) == "python" for program, _ in fed)
    unanswered: list[str] = []
    for words, _, here_string, ended_by in read_steps(line, written=written):
        rest, handed, nested = program_words(words)
        lines += [(code, standing.here) for code in [*handed, *map(shlex.join, nested)]]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            name, here = rest[0], standing.here
            language = calls.language_of(os.path.basename(name))
            sources = calls.read(Call(tuple(rest), here)).sources
            if language == "shell" and "-c" in rest[1:-1]:
                lines.append((for_shell(name, rest[rest.index("-c") + 1]), here))
            elif language == "shell" and here_string is not None:
                lines.append((for_shell(name, here_string), here))
            elif not (name == "git" or name in HARMLESS_PROGRAMS
                      or sources and all(calls.language_of(each.program) in ("shell", "python") for each in sources)
                      or language == "python" and ("-c" in rest[1:] or python_fed or here_string is not None)
                      or name == "sed" and edits_only_documents(list(rest[1:]), here)):
                unanswered.append(name)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    files = ran_scripts(command, cwd)
    lines += [(each, here) for program, code, here in handed_code(command, cwd)
              if calls.language_of(program) == "python" and (program, code, here) not in files
              for each in code_writes.python.commands_run(code)]
    for each, here in lines if depth < NESTED else []:
        unanswered += unanswered_programs(each, here, depth + 1)
    return tuple(dict.fromkeys(unanswered))


def marks_names() -> set[str]:
    """How a path to the folder of marks, or to the one of word tables beside it, may be spelled: the
    usual tails, and this machine's folders themselves."""
    return {".cache/area-guard", "state/guard/marks", str(STATE), str(real(STATE)),
            f".cache/{guard_places.WORD_TABLES}", f"state/guard/{guard_places.WORD_TABLES}",
            str(guard_places.word_tables_folder()), str(WORD_TABLES)}


#: A redirect into the switch, as the text of a command spells it. A word after `>` that holds `\s*` or `\S*` spells a
#: regular expression about such a redirect and names no file.
REDIRECTED_TO_SWITCH = r">\s*(?:(?!\\[sS]\*)\S)*agent-off"
MARKS_REWRITE = "removes or rewrites the entry guard's marks"
HOOKS_REMOVED = "removes the guards' installed hooks"


def installed_hooks() -> set[Path]:
    """The folders of the guards' installed hooks, which only the operator removes."""
    return {real(Path.home() / ".git-hooks"), real(Path.home() / ".git-hooks" / "agent-hooks")}


#: The options of `rsync` that take away, from the folder copied into, what the source does not hold.
RSYNC_DELETES = re.compile(r"--del(?:ete(?:-[a-z-]+)?)?")
#: A value of `clean.requireForce` that lets `git clean` remove without `-f`.
UNFORCED_CLEAN = re.compile(r"(?i)clean\.requireforce=(?:false|no|off|0)?")


def options_and_operands(words: list[str], valued: set[str]) -> tuple[set[str], list[str]]:
    """(the options among the words, the other words) of a program whose options `valued` take a value: of a bundle,
    the letters up to one that takes a value, the rest of its word (else the next word) being that value; a long
    option without its `=value`. `--` ends the options."""
    options: set[str] = set()
    operands: list[str] = []
    skip = ended = False
    for word in words:
        if skip:
            skip = False
        elif ended or not word.startswith("-") or word == "-":
            operands.append(word)
        elif word == "--":
            ended = True
        elif word.startswith("--"):
            name, equals, _ = word.partition("=")
            options.add(name)
            skip = not equals and name in valued
        else:
            for at, letter in enumerate(word[1:], 2):
                options.add(f"-{letter}")
                if f"-{letter}" in valued:
                    skip = at == len(word)
                    break
    return options, operands


def asks_for(options: set[str], letter: str, long: str) -> bool:
    """Whether the options hold `letter`, or `long` in full or cut short."""
    return letter in options or any(len(name) > 2 and long.startswith(name) for name in options)


def emptied_folders(command: str, cwd: str) -> list[Path]:
    """The folders a command takes files out of without naming them: the one `rsync --delete` copies into on this
    machine, and what `git clean` sweeps (its paths, else the folder it stands in or `-C` leads to) with `-f`, `-i` or
    `clean.requireForce` off. A dry run takes none. A word is read with the variables the line surely holds and a
    spelling of the folder (`$PWD`) written out; one that stays unfilled names no folder above the call's."""
    found: list[Path] = []
    if "--del" not in command and "clean" not in command:
        return found
    line = split_heredocs(spell_home(in_run_order(command)))[0]
    for words, _, here in calls_of_runners(command, cwd, programs=frozenset({"rsync", "git"})):
        tool = os.path.basename(words[0])
        # the shell fills a spelling of the folder with the one the call stands in
        args = [with_values_held(destination_words.HERE_SPELLED.sub(
            lambda spelled: os.path.realpath(here) if any(spelled.groups()) else here, word), line)
            for word in words[1:]]
        if tool == "rsync":
            options, operands = options_and_operands(
                args, set(registry.words_of("rsync", "walks", "options_with_value"))
                | set(registry.words_of("rsync", "sends", "long_options_with_value")))
            dry = asks_for(options, "-n", "--dry-run") and "--no-dry-run" not in options
            if dry or not any(RSYNC_DELETES.fullmatch(name) for name in options) or len(operands) < 2 \
                    or re.match(r"[^/]*:", operands[-1]):
                continue
            found += [path for each in brace_expanded(operands[-1]) for path in taken_paths(each, here)]
        elif tool == "git":
            at, folder, unforced = 0, here, False
            while at < len(args) and args[at].startswith("-"):
                value = args[at + 1] if at + 1 < len(args) else ""
                if args[at] == "-C":
                    folder = os.path.join(folder, os.path.expanduser(value))
                unforced = unforced or (args[at] == "-c" and UNFORCED_CLEAN.fullmatch(value) is not None)
                at += 2 if args[at] in git_valued() else 1
            if args[at:at + 1] != ["clean"]:
                continue
            options, paths = options_and_operands(args[at + 1:], {"-e", "--exclude"})
            dry = asks_for(options, "-n", "--dry-run") and "--no-dry-run" not in options
            if dry or not (unforced or asks_for(options, "-f", "--force") or asks_for(options, "-i", "--interactive")):
                continue
            for each in paths or ["."]:
                # a pattern of git reaches every depth under the folder, which no list of matches says
                found += taken_paths("." if each.startswith(":") or "*" in each else each, folder)
    return found


def guards_reached(command: str, cwd: str) -> str | None:
    """Which of the guard's own places a command writes or removes by where its paths lead, not by how
    they are spelled: MARKS_REWRITE, the switch, or HOOKS_REMOVED; None when it reaches none. The
    lines of `bypass` read the spelling; a link to the folder of marks, or a name relative to the
    folder the command stands in, spells none of them (`named_with_folders` gives each path as it
    leads). The spelled and the led-to path are both held against the place. The switch and the hooks are
    read from the command line alone (at the depth where named_with_folders follows no file the line runs
    and no line inside it), as the spellings are. The marks are read from the files of code the line runs
    too: with a mark gone, no line holds what the session read back from a way out; a file handed the folder
    of marks in its words is read with them in place (script_argument_orders). The marks go with any folder
    above them, so a folder removed or moved away is held against their place both ways. The guard's own
    deployed programs keep their state there as their work, and are not read."""
    written, removed, _ = named_with_folders(command, cwd, NESTED)
    folders = {*(Path(os.path.abspath(p)) for p in (STATE, guard_places.word_tables_folder())),
               real(STATE), WORD_TABLES}
    switches = {Path(os.path.abspath(OFF)), real(OFF)}
    hooks = installed_hooks()
    of_files = named_with_folders(command, cwd, deployed_code=False)
    handed: list[Path] = []     # what a script takes away of the words it is handed (`python3 clean.py <folder>`)
    by_words = script_argument_orders(command, cwd, None, deployed_code=False, plain_guesses=False, taken=handed,
                                      refuses=lambda path: any(holds(path, folder) or holds(folder, path)
                                                               for folder in folders))[0]
    # The home folder, or one above it, taken away by a line is refused further on for the transcripts and the
    # settings it holds, which says more of what goes.
    homes = {Path.home(), real(Path.home())}
    gone = [*handed, *(path for path in [*removed, *of_files[1]] if not any(holds(path, home) for home in homes))]
    if any(holds(folder, path) for path in [*written, *of_files[0], *by_words, *gone] for folder in folders) \
            or any(holds(path, folder) for path in gone for folder in folders):
        return MARKS_REWRITE
    # Emptied, not named: a folder above the marks loses them too.
    if any(holds(path, folder) or holds(folder, path) for path in emptied_folders(command, cwd) for folder in folders):
        return MARKS_REWRITE
    for path in written:
        if any(same_file(path, switch) for switch in switches):
            return "switches the entry guard off"
    # The folder itself in whatever case either is written: as deep as the place, and held by it.
    return HOOKS_REMOVED if any(len(path.parts) == len(hook.parts) and holds(hook, path)
                                for path in removed for hook in hooks) else None


def setting_area(path: Path) -> str | None:
    """The area a path of the guard's settings belongs to (`areas/<area>/...`), or None."""
    name = settings_name(path)
    parts = name.split(os.sep) if name else []
    return parts[1] if len(parts) > 2 and parts[0] == "areas" else None


class Refused(NamedTuple):
    """What a call changes that is kept from an agent, and whose it is to change."""
    reason: str
    operators: bool = False   # only the operator's own hand makes it; otherwise the guard's tab does
    beside: tuple[str, ...] = ()   # the programs beside a push that goes nowhere, which alone keep it held


#: What a refusal tells an agent whose call only the operator's own hand makes.
OPERATORS_OWN = ("this is the operator's own to do by hand: no tab does it, the guard's tab included. "
                 "Tell the operator what it is for")
#: What a refusal tells an agent whose call the guard's tab makes; `{tier}` is that tab's tier as Deck takes it.
ASK_GUARD_TAB = ("ask the guard's tab: give it a task in Deck with `tabs deck add task \"<title>\" --assignee {tier} "
                 "--needed-by <your task> --done-condition \"<what is done>\" --no-depends --estimate-head-pct <%> "
                 "--estimate-children-pct <%> --estimate-hours <hours>` (with no task of your own, `--parent <row> "
                 "--due <day>` in place of --needed-by). That tab writes the guard's settings and lines as their owner")


def owner_folders() -> set[Path]:
    """The work folders `guard-owners.txt` names, one per line (`#` starts a comment, `~` is the home folder)."""
    try:
        lines = OWNERS.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return set()
    return {real(os.path.expanduser(line)) for line in (text.split("#", 1)[0].strip() for text in lines) if line}


def guard_tier() -> str:
    """The guard's tier as Deck takes an assignee (`<agent>:tiers/...`), of the first folder of `guard-owners.txt`
    that is a tier of an agent, one that is there ahead of one a rename will make; a placeholder where none is."""
    for folder in sorted(owner_folders(), key=lambda folder: (not folder.is_dir(), folder)):
        if tier_files.tier_of(folder / tier_files.NAME) is not None:
            agent, *tier = folder.relative_to(resolved(guard_places.agents_folder())).parts
            return shlex.quote(f"{agent}:{'/'.join(tier)}")
    return "<the guard's tier>"


def owner_refusal() -> str | None:
    """None when the session is the guard's own tab: its work folder (GUARD_WORK_FOLDER) is a line of
    `guard-owners.txt` and it is no child tab (AGENT_CHILD=1); else why a change that is the guard's tab's
    to make does not pass: ask that tab by a task in Deck (ASK_GUARD_TAB). The one place that says who owns."""
    folder = work_folder()
    if folder is not None and os.environ.get("AGENT_CHILD") != "1" and folder in owner_folders():
        return None
    return ASK_GUARD_TAB.format(tier=guard_tier())


def handed_code(command: str, cwd: str, *, own_only: bool = False) -> list[tuple[str, str, str]]:
    """(the program, the code, the folder it runs in) for the code a command hands to an interpreter
    that is not a shell: a file of code (ran_scripts), a `-c` / `-e` string, a heredoc or a
    here-string fed to it. Code given on the line is read from the folder the command started in.
    `own_only`: as ran_scripts."""
    return list(_handed_code(command, cwd, own_only, calls.current()))


@functools.lru_cache(maxsize=None)
def _handed_code(command: str, cwd: str, own_only: bool,
                 _judged: calls.line.Line | None) -> tuple[tuple[str, str, str], ...]:
    """handed_code, read once for the line being judged, as the scripts it runs are (ran_scripts)."""
    found = [(program, code, here) for program, code, here in ran_scripts(command, cwd, own_only=own_only)
             if not SHELL_CODE.fullmatch(program)]
    line, fed = split_heredocs(command)
    found += [(program, body, cwd) for program, body in fed if calls.language_of(program) not in (None, "shell")]
    for words, _, here_string, _ in read_steps(line, written=command):
        rest, lines, nested = program_words(words)
        for code in [*lines, *map(shlex.join, nested)]:
            found += [handed for handed in handed_code(code, cwd, own_only=own_only) if handed not in found]
        tool = os.path.basename(rest[0]) if rest else ""
        program_taken = bool(tool) and code_options.takes_program(tool)   # `awk`: in its words where it calls a shell
        if calls.language_of(tool) in (None, "shell") and not program_taken:
            continue
        found += [(tool, each.text, cwd) for each in code_options.code_words(tool, rest[1:])]
        if here_string is not None and not program_taken:
            found.append((tool, here_string, cwd))
    return tuple(found)


def handed_code_within(command: str, cwd: str) -> list[tuple[str, str, str]]:
    """handed_code of the line and of each line it hands to a shell (lines_handed_to_shells): the code of an
    interpreter started inside a shell's `-c` string is handed by that line, not by this one."""
    found = handed_code(command, cwd)
    for line, _ in itertools.islice(lines_handed_to_shells(command), 1, None):
        found += [each for each in handed_code(line, cwd) if each not in found]
    return found


def lines_judged_for_the_guards(program: str, code: str) -> list[str]:
    """The strings of code that calls a shell which are judged one by one, as typed commands, for switching the guards
    off or around: for `awk` its command lines; for another language but Python each string of more than one word,
    one with a value filled in (`$ENV{HOME}`, `${dir}`) among them."""
    if code_options.takes_program(program):
        return code_command_lines(program, code)
    if calls.language_of(program) == "python" or not calls_a_shell(program, code):
        return []
    # a `#{…}` Ruby fills in would begin a comment in a shell: it stands as a value not told
    return list(dict.fromkeys(FILLED_BY_RUBY.sub("${_}", text) for text, _ in literals(code) if len(text.split()) > 1))


#: What Ruby fills into a string as it runs.
FILLED_BY_RUBY = re.compile(r"#\{[^{}]*\}")


def values_handed_to_code(command: str, cwd: str) -> list[str]:
    """The values `-v` hands a program of `awk` that calls a shell, which it may run as they stand (`system(c)`)."""
    found = []
    for words in calls_handed(command):
        tool = os.path.basename(words[0])
        if not code_options.takes_program(tool) or not (values := code_options.assigned_values(tool, words[1:])):
            continue
        shells = bool(code_options.code_words(tool, words[1:]))
        if not shells and (file := code_options.program_file(tool, words[1:])):
            held = calls.texts.disk_text(calls.texts.resolved(file[0], cwd))
            shells = held is not None and code_options.calls_shell(tool, held)
        found += values if shells else []
    return list(dict.fromkeys(found))


def runs_text(words: list[str], head: list[str]) -> bool:
    """Whether a command may run text: a shell, an interpreter, a file run by its path (`./s.sh`, one a
    heredoc may have just written), or a program that may turn text it is fed into commands or their words
    (`reads_text`: what is piped or written into it, or handed to it later in the line, can run) among the
    words that lead to it."""
    leading = [os.path.basename(word) for word in words[:len(words) - len(head) + 1]]
    tool = os.path.basename(head[0]) if head else ""
    reads_text = registry.names_with_any(("runs_rest", "code", "code_file"), reads_text=True)
    return any(word in reads_text for word in leading) or bool(SHELL_CODE.fullmatch(tool)) \
        or calls.language_of(tool) is not None or (bool(head) and "/" in head[0])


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
            inner += code_options.first_code(os.path.basename(head[0]), head[1:])
            inner += [here_string] if here_string is not None else []
    if feeds and runs:
        texts.append(spell_home(command))
    for code in inner if depth < NESTED else []:
        texts += command_texts(code, depth + 1)
    return texts


#: Programs that run nothing they are handed or read: a quoted argument of one is a sentence, not a command.
SENTENCE_TAKERS = HARMLESS_PROGRAMS | {"done", "fi", "for", "tabs"}
#: Those, and programs that run no text either, though their words are paths: a line of these and of Python
#: runs no sentence of the line.
NO_TEXT_RUNNERS = SENTENCE_TAKERS | {"cp", "du", "git", "ls", "mkdir", "rm", "rmdir"}
#: A `cp` option that lets a write of the copy reach what was copied, or names the destination elsewhere.
CP_REACHES_BACK = re.compile(r"-[A-Za-z]*[lst][A-Za-z]*|--(?:link|symbolic-link|target-directory)(?:=.*)?")
#: An option of Python that names what it runs (`-c`, `-m`), has it run its input afterwards (`-i`) or takes
#: a value (`-W`, `-X`), with what is written onto it.
PYTHON_OPTION = re.compile(r"-[^-cimWX]*([cimWX])(.*)", re.S)
#: Where a line may put a sentence that nothing will run: notes, and nowhere.
NOTE_TARGET = carried_text.NOTE_TARGET
#: What Python code on the line may write, as written_code gives a name (quoted): notes. A Python file may be
#: run by another program on its own (`usercustomize.py`, a hook).
PYTHON_TARGET = re.compile(r"\.(?:md|txt)['\"]$")
#: The subcommands of git that only read and run no program they are handed (`grep -O`, `ls-remote
#: --upload-pack` do).
GIT_RUNS_NOTHING = clone_git.GIT_READS - {"grep", "ls-remote"}


def commands_without_sentences(command: str, cwd: str) -> list[str] | None:
    """Each command of a line with its sentences taken out (a quoted argument of SENTENCE_TAKERS, Python code on
    the line, a heredoc's body), or None when the line may run one: a program that is not of NO_TEXT_RUNNERS or
    Python, a command line handed on (`eval`, `trap`, `find -exec`), a git that is not one that only reads
    (GIT_RUNS_NOTHING) or is handed a variable, a `cp` that does not write notes or reads under `/dev/`,
    Python code on the line that does more than compute and read or write files (stays_here) or writes anything
    but notes, a heredoc fed to anything else than Python and SENTENCE_TAKERS, a file the line redirects into
    and hands to Python, or Python that runs what the guard has not seen: a script that is not there yet (the line may write it), a module (`-m`), code
    from a pipe, its input after a script (`-i`), or words another program adds (`xargs`). Also None where a
    sentence may be run later or a name may stand for something else: a redirection into anything but notes,
    a variable set for a command or the line (`X=... git x`, `export`), a function the line defines."""
    line, fed = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return None
    if not all(code_writes.python.stays_here(body) if calls.language_of(program) == "python"
               else program in SENTENCE_TAKERS for program, body in fed):
        return None
    tokens = line_tokens(line)
    for token, after in zip(tokens, [*tokens[1:], ""]):
        if not set(token) <= set("<>&|();"):
            if token == "function":
                return None
        elif "()" in token or (token.endswith("(") and after.startswith(")")):
            return None
        elif ">" in token and not (token.endswith("&") and re.fullmatch(r"\d+|-", after)) \
                and not NOTE_TARGET.fullmatch(after):
            return None
    python_code = [body for program, body in fed if calls.language_of(program) == "python"]
    texts: list[str] = []
    redirected: set[str] = set()        # the names of the files the line redirects into
    handed: set[str] = set()            # the names of the words Python is handed
    # A `cd` to what cannot be read leads nowhere a script can be found.
    standing = Standing(cwd, line=line, unknown_stays=False)
    adds_words = registry.names_with_any(("runs_rest", "code", "code_file"), reads_text=True)
    for words, redirects, here_string, ended_by in steps:
        head, lines, nested = program_words(words)
        tool = os.path.basename(head[0]) if head else ""
        python = calls.language_of(tool) == "python"
        if lines or nested or not (python or not head or (tool in NO_TEXT_RUNNERS and "/" not in head[0])) \
                or tool == "export" \
                or any(re.match(r"[A-Za-z_]\w*(?:\[[^]]*\])?\+?=", word) for word in words[:len(words) - len(head)]):
            return None
        if tool == "git":
            said_to_git = head[1:]
            while said_to_git[:1] in (["-C"], ["--no-pager"]):
                said_to_git = said_to_git[2 if said_to_git[0] == "-C" else 1:]
            reads = said_to_git[:1] and said_to_git[0] in GIT_RUNS_NOTHING
            if not (reads or said_to_git == ["branch", "--show-current"]) or any("$" in word for word in head):
                return None
        if tool == "cp":
            operands = [word for word in head[1:] if not word.startswith("-")]
            if len(operands) < 2 or not NOTE_TARGET.fullmatch(operands[-1]) \
                    or any(word.startswith("/dev/") for word in operands[:-1]) \
                    or any(map(CP_REACHES_BACK.fullmatch, head[1:])):
                return None
        if python:
            sentences = [handed.text for handed in code_options.code_words(tool, head[1:])]
            codes = [*sentences, *([here_string] if here_string is not None else [])]
            if not all(code_writes.python.stays_here(code) for code in codes):
                return None
            python_code += codes
            handed.update(os.path.basename(word) for word in head[1:] if word not in sentences)
            if any(os.path.basename(word) in adds_words for word in words[:-len(head)]):
                return None
            # What it runs: the code of `-c`, else the script it names, else what its input holds.
            ends = {target.lstrip("-") for operator, target in redirects if operator == "<<"}
            rest = iter(word for word in head[1:] if word not in ends)
            script, code_given = None, False
            for word in rest:
                if word == "-" or not word.startswith("-"):
                    script = word
                    break
                if option := PYTHON_OPTION.fullmatch(word):
                    letter, attached = option.groups()
                    if letter in "im" or (letter == "c" and attached):
                        return None
                    value = attached or next(rest, None)
                    if letter == "c":
                        if value is None:
                            return None
                        code_given = True
                        break
            if not code_given:
                sources = [script] if script not in (None, "-") \
                    else [target for operator, target in redirects if operator == "<"]
                if not all(os.path.isfile(from_folder(source, standing.here)) for source in sources) \
                        or not (sources or ends or here_string is not None):
                    return None
        else:
            sentences = words if not head or tool in SENTENCE_TAKERS else []
        redirected.update(os.path.basename(target) for operator, target in redirects if ">" in operator)
        kept = ["''" if word in sentences and any(map(str.isspace, word)) else word for word in words]
        texts.append(" ".join([*kept, *(f"{operator} {target}" for operator, target in redirects)]))
        if head:
            standing.move(tool, head[1:])
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    written = [name for code in python_code
               for name in code_writes.python.written_code(code, known_writes_only=True).splitlines()]
    if any(map(code_writes.python.writes_where_unknown, python_code)) \
            or not all(map(PYTHON_TARGET.search, written)):
        return None
    return None if redirected & handed else texts


def spells_marks_write(text: str, marks: str) -> bool:
    """Whether a text spells a write or a removal of the marks (`marks`: how they are spelled): a redirection
    into them, or a program that writes or removes followed by their name. A `cp` that only copies from them
    (their name in a source, none in the destination) reads them."""
    if re.search(rf">\s*\S*(?:{marks})", text):
        return True
    for verb in re.finditer(rf"\b(rm|mv|cp|truncate|tee|touch|{LINKS})\b", text):
        rest = text[verb.start():]
        if not re.match(rf"\w+\b[^|;&]*(?:{marks})", rest):
            continue
        words = re.split(r"[|;&\n]", rest.replace("\\\n", " "), maxsplit=1)[0].split()
        words = list(itertools.takewhile(lambda word: ">" not in word, words))
        operands = [word for word in words[1:] if not word.startswith("-")]
        if not (verb[1] == "cp" and len(operands) > 1 and not re.search(marks, operands[-1])
                and any(re.search(marks, word) for word in operands[:-1])
                and not any(map(CP_REACHES_BACK.fullmatch, words[1:]))):
            return True
    return False


# Any interpreter's code that names git together with a way to switch its hooks off. Only Python is
# read for the command lines it runs; another language's code is held by these words alone.
CODE_GIT_BYPASS = re.compile(r"--no-ver(?:i|if|ify)?\b|core\.hookspath|GIT_CONFIG_(?:PARAMETERS|COUNT|GLOBAL|SYSTEM)"
                             r"|\bHUSKY\b", re.I)


def guard_key_in_code(code: str) -> str | None:
    """The guard key that code of a language other than Python names, or None where it names none, or every command
    that names one, in the strings of the code, is a `git config` that only reads (reads_git_config)."""
    if not (found := GUARD_KEYS.search(code)):
        return None
    naming = [words for text, _ in literals(code) if GUARD_KEYS.search(text)
              for words in calls_handed(text) if any(map(GUARD_KEYS.search, words))]
    return None if naming and all(map(reads_git_config, naming)) else found[0]


def skip_texts(command: str) -> list[str]:
    """The texts of `command` where a variable of the guards' own may be set: each simple command as its words,
    less the words and the heredoc bodies of a command that only carries text (carried_text: a commit, a pull
    request, an echo, Python code that stays here) and less a comment. A line that runs a program (runs_text) is
    read whole, as the line spells it: what a command carries may reach that program through a file the line
    writes. A line that cannot be split is one text, and a command whose output goes on to a program that does
    not carry text, or is written anywhere but notes, keeps its words."""
    line, fed = split_heredocs(spell_home(in_run_order(command)))
    try:
        steps = list(stepped_commands(line))
    except ValueError:
        return [command]
    python_code = [body for program, body in fed if calls.language_of(program) == "python"]
    heads, carriers = [], []
    for words, redirects, here_string, _ in steps:
        head = program_words(words)[0]
        delimiters = {target for operator, target in redirects if operator in ("<<", "<<-")}   # stand among the words
        inline = carried_text.inline_python([word for word in head if word not in delimiters])
        python_stays = inline is not None and bool(inline or python_code or here_string is not None) and all(
            map(code_writes.python.stays_here, [*inline, *python_code, *([] if here_string is None else [here_string])]))
        heads.append(head)
        carriers.append(carried_text.carries_text(head) or python_stays)
    if any(runs_text(words, head) and not carrier for (words, *_), head, carrier in zip(steps, heads, carriers)):
        return [command]
    texts: list[str] = []
    carried: set[str] = set()       # the programs a heredoc feeds that carry its body as text
    read: set[str] = set()          # those it feeds that may run it
    ends_in_carriers = True         # what the step writes or pipes on goes to carriers and notes only (read from the last step back)
    stays = []
    for (words, redirects, _, ended_by), carrier in reversed(list(zip(steps, carriers))):
        ends_in_carriers = (carrier or not words) and all(
            carried_text.keeps_nothing(target) for operator, target in redirects if ">" in operator) and (
                ended_by in ("", ";", "&&", "||", "&") or ends_in_carriers)
        stays.append(ends_in_carriers)
    for (words, redirects, here_string, _), head, carries in zip(steps, heads, reversed(stays)):
        kept = [*words[:len(words) - len(head)], *head[:1]] if carries else words
        texts.append(" ".join([*kept, *(f"{operator} {target}" for operator, target in redirects)]))
        if here_string is not None and not carries:
            texts.append(here_string)
        if any(operator in ("<<", "<<-") for operator, _ in redirects):
            (carried if carries else read).add(os.path.basename(head[0]) if head else "")
    return texts + [body for program, body in fed if program not in carried or program in read]


#: What stands for a send that a text a command hands on makes (`xargs` reads it, an alias, `eval`, `ssh` or a shell
#: runs it), where no command of the line spells it.
HIDDEN_SEND = "a send that a text the line hands on makes"


#: A variable of a line given the name of a variable the guards hold (`n=HUSKY; export $n=0`): one that switches them
#: off or moves their settings (skip_variables.NAMES), or swaps what a send runs (send_program_variables).
GUARD_HELD = tab_variables.held_as("|".join((
    skip_variables.NAMES, *sorted(send_program_variables.NAMES),
    *(rf"\w*{end}" for end in send_program_variables.PROXY_ENDS))))
#: The head of a word that may stand for a name: a variable and nothing else (`$n`, `${n}`, as in `$n=1`).
ONE_VARIABLE = re.compile(r"\$\{?[A-Za-z_]\w*\}?")


def with_held_names(command: str) -> str:
    """`command` with, ahead of it, each of its commands that has a variable of GUARD_HELD where a name stands, the
    name written in: `export $n=0` is read as `export HUSKY=0`. A word of a sentence or of a heredoc is no such word.
    A shell's `-c` code and what `eval` is handed are commands too: one that takes a name is added whole, so that its
    setting and its send are read together, as typed ones are."""
    line = re.sub(r"[\\'\"]", "", command)       # as the shell takes the quotes out
    if not GUARD_HELD.search(line):
        return command

    def named(word: str) -> str:
        head, equals, value = word.partition("=")
        if not ONE_VARIABLE.fullmatch(head):
            return word
        return tab_variables.with_names(head, line, GUARD_HELD) + equals + value

    added: list[str] = []
    codes = [command]
    for inside, code in enumerate(codes):       # grows as the codes inside are found
        try:
            steps = list(stepped_commands(split_heredocs(code)[0]))
        except ValueError:
            return tab_variables.with_names(command, line, GUARD_HELD)    # not split: read as a whole
        filled = [(words, [named(word) for word in words]) for words, *_ in steps]
        if any(words != new for words, new in filled):
            added.append("; ".join(shlex.join(new) for words, new in filled if inside or words != new))
        for words, *_ in steps:
            program, handed_lines, _ = program_words(words)
            codes.extend(handed_lines)
            tool = os.path.basename(program[0]) if program else ""
            if tool == "eval":
                codes.append(" ".join(program[1:]))
            elif SHELL_CODE.fullmatch(tool):
                codes.extend(handed.text for handed in code_options.code_words(tool, program[1:]))
    return "\n".join([*added, command])


def variables_set(command: str) -> list[str]:
    """The names of the guards' variables the words of a command set (skip_texts, skip_variables.set_in), in the
    order they stand: what a sentence only spells sets nothing."""
    return [name for text in skip_texts(command) for name in skip_variables.set_in(text)] \
        if skip_variables.spells_one(command) else []


#: What a refusal adds when the variables it is about stand only in the text of a file the line writes.
SPLIT_CALLS = (" [the variable stands only in the text of a file this line writes: write the file in one call and "
               "run git in another]")


def split_calls_hint(command: str) -> str:
    """SPLIT_CALLS where every guard variable `command` sets stands in a heredoc body that `cat` or `tee` is fed and
    the line does not run (Heredoc.runs_as), or ""."""
    outside, at = [], 0
    for found in read_heredocs(command):
        if os.path.basename(found.program) in ("cat", "tee") and not found.runs_as:
            outside.append(command[at:found.line_end + 1])
            at = found.body_end
    return "" if not at or variables_set("".join(outside) + command[at:]) else SPLIT_CALLS


def skip_variable(command: str, outside: tuple[str, ...], given: tuple[str, ...] = ()) -> str | None:
    """Why a variable a sending command sets switches the guards off, or None. Only the words of its commands
    set one (skip_texts): a sentence that spells `GUARD_X=1` where a commit message or a pull request's text
    stands sets nothing, and a command that only names the variable (`printf -v GUARD_X`, `export GUARD_X`)
    sets it as one that writes its value (skip_variables). `given` is what the command that runs this one as
    code sets (`GUARD_X=1 python3 push.py`), which the code's own commands get in their environment. A git
    config of the command's own (new_repositories.CONFIG_VARIABLES), and another place for the guards' settings
    (skip_variables.PLACES: a test's own platform), pass where nothing of its git reaches past the repositories it
    makes in new folders: `outside`, what does (send_places), is empty. For another place alone, what leaves
    nothing in history that was there and sends nothing (new_repositories.PlacePasses) may reach past them."""
    names = [*given, *variables_set(command)]
    if other := next((name for name in names if name not in new_repositories.CONFIG_VARIABLES
                      and not skip_variables.is_place(name)), None):
        return f"sends with {other} set"
    kept = "git"
    if not any(name in new_repositories.CONFIG_VARIABLES for name in names):
        kept = "commit and push"
        outside = tuple(reason for reason in outside if not isinstance(reason, new_repositories.PlacePasses))
    if names and outside:
        return (f"sends with {names[0]} set; that passes only where every {kept} of the command stays in a repository "
                f"it makes in a folder of `mktemp -d` and sends nowhere else, and here: {outside[0]}")
    return None


#: What a refusal says of a variable or a setting that swaps what a send runs or connects with.
SWAPS = "which swaps the git or the program it connects with"
#: What a refusal says of an ssh command no line of a routes file declares for the host a call goes to.
ROUTES_HINT = ("only an ssh command that a line of {file}, or of the boundary's own `areas/<area>/routes.txt`, spells "
               "for the host it goes to (`<glob of hosts> <the whole command>`) passes: the boundary's owner tab "
               "writes that line")
#: The seconds git is given to name the address of a remote, and to read its settings.
GIT_ASK_TIMEOUT_S = 10


def fetch_calls(line: str) -> list[list[str]]:
    """The words of each command of a line (read as spells_call reads it) that sends or fetches
    (send_program_variables.fetches), in order."""
    return [words for words in line_commands(line) if send_program_variables.fetches(words)]


def line_commands(line: str) -> list[list[str]]:
    """The words of each command of a line, read as spells_call reads it, in order."""
    found: list[list[str]] = []

    def collect(words: list[str]) -> bool:
        found.append(words)
        return False

    spells_call(line, collect)
    return found


def function_fetches(reach: str, command: str, assigned: str) -> list[list[str]]:
    """The calls that send or fetch which `reach`, a part of `command` that a variable reaches, runs through the
    functions `command` defines: in the body of each function it calls, and of each those call in turn, and in a body
    with the words of the call written in (`run() { "$@"; }`). Where a body was moved behind its call
    (with_script_calls), all of `command` from where `assigned` is given its value is read."""
    from calls import function_calls

    bodies = function_calls.defined_bodies(command)
    if not bodies:
        return []
    found: list[list[str]] = []
    seen: set[str] = set()
    left = [reach]
    while left:
        for words in line_commands(left.pop()):
            name = words[0] if words else ""
            if name not in bodies or name in seen:
                continue
            seen.add(name)
            if bodies[name].strip() == function_calls.MOVED:
                found += fetch_calls(after_assignment(command, assigned))
            found += fetch_calls(bodies[name])
            left.append(bodies[name])
    if seen:
        found += fetch_calls(function_calls.with_calls_filled(reach, sourced=(command,)))
    return found


def git_answer(repo: str, *args: str) -> str:
    """What `git -C <repo> <args>` prints, or "" when it prints none or fails."""
    import subprocess

    try:
        done = judging_git.run(args, folder=repo, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              timeout=GIT_ASK_TIMEOUT_S)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def call_repository(words: list[str], cwd: str) -> str:
    """The folder a git call works in: where the command stands, moved by each `-C` it is given."""
    repo, at = cwd, 1
    while at < len(words) and words[at].startswith("-"):
        if words[at] == "-C" and at + 1 < len(words):
            repo = str(real(words[at + 1], repo))
        at += 2 if words[at] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env") else 1
    return repo


def destination_hosts(words: list[str], cwd: str) -> list[str] | None:
    """The hosts a git call that sends or fetches goes to, read as the guard reads where a push goes (push_urls: the
    address of the remote, its `pushurl`, `url.*.insteadOf` resolved), each as the address writes it: an ssh alias
    stays the name it is, as areas.txt's `host:<host>:<path>` and destinations.txt's `host:` lines name a host (the
    one reading of a host the guard keeps), or None when a destination is no host (a folder of this machine, a
    submodule's address, a remote that does not exist)."""
    repo = call_repository(words, cwd)
    sub, after = send_program_variables.subcommand(words)
    named = [word for word in after if not word.startswith("-")]
    if sub == "push":
        urls = push_urls(Path(repo), push_options.remote(after))
    elif sub == "clone":
        urls = named[:1]
    elif sub in ("fetch", "pull", "ls-remote"):
        urls = [git_answer(repo, "ls-remote", "--get-url", *named[:1])]
    elif sub == "remote":
        urls = [git_answer(repo, "ls-remote", "--get-url", remote) for remote in git_answer(repo, "remote").split()]
    else:
        return None
    hosts = [ssh_routes.host_of(url) for url in urls]
    return hosts if urls and all(hosts) else None


def declared_route(host: str, command: str) -> tuple[ssh_routes.Route | None, list[str]]:
    """(the route that declares `command` for `host`, why the lines that would have are not used). The machine's
    `routes.txt` stands for every host; a boundary's own file for the hosts its `destinations.txt` places inside it."""
    skipped: list[str] = []
    machine = guard_places.setting("routes.txt")
    try:
        found = ssh_routes.declares(ssh_routes.parse(machine.read_text().splitlines()), host, command) \
            if machine.is_file() else None
    except OSError:
        found = None
    if found:
        return found, skipped
    try:
        corpus = corpus_module()
        areas = corpus.load_areas(AREAS)
        placed = [(owner, line.split()[0][len("host:"):], word) for owner, _, line in
                  corpus.kept_lines("destinations.txt", areas) if line.split()[:1] and line.split()[0].startswith("host:")
                  for word in line.split()[1:] if not word.startswith("+") and word not in ("order", "block", "outside")]
        for owner, _, line in corpus.kept_lines("routes.txt", areas):
            route = ssh_routes.declares(ssh_routes.parse([line], owner), host, command)
            if route is None:
                continue
            if any(o == owner and fnmatch.fnmatchcase(host, glob.lower()) and corpus.within(word, owner, areas)
                   for o, glob, word in placed):
                return route, skipped
            skipped.append(f"the line of {owner}'s routes.txt for {route.hosts} is not used: its destinations.txt places "
                           f"{host} outside {owner}")
    except Exception:  # noqa: BLE001 — boundary files that cannot be read declare nothing
        pass
    return None, skipped


def ssh_command_refusal(words: list[str], cwd: str, command: str, setter: str) -> Refused | None:
    """Why the ssh command a call is given (`setter` names how: `GIT_SSH_COMMAND`, `-c core.sshCommand`, the
    repository's `core.sshCommand`) is no way a routes file declares for the hosts the call goes to, or None."""
    hosts = destination_hosts(words, cwd)
    hint = ROUTES_HINT.format(file=guard_places.setting("routes.txt"))
    if not hosts or "$" in command:
        return Refused(f"sends with {setter} set to a command no line of routes.txt can name, {SWAPS}; {hint}",
                       operators=True)
    for host in hosts:
        route, skipped = declared_route(host, command)
        if route is None:
            return Refused(f"sends with {setter} set, {SWAPS}, and no line of routes.txt declares it for {host}; {hint}"
                           + "".join(f" ({why})" for why in skipped), operators=True)
    return None


def after_assignment(command: str, name: str) -> str:
    """The part of a command line from the first place it gives `name` a value (`NAME=`, `NAME+=`) on: a send that
    stands before it (`git fetch && export PATH=x && make`) runs without the value. A line that gives the value without
    spelling `NAME=` (`read NAME`, `printf -v NAME`, `for NAME in`) is read whole, so the send is held to it."""
    found = re.search(rf"(?<![\w$]){re.escape(name)}\+?=", command)
    return command[found.start():] if found else command


def swapped_send(command: str, swapped: tuple[str, ...] = (), cwd: str = "") -> Refused | None:
    """Why a command that sends or fetches (send_program_variables.fetches: `push`, `fetch`, `pull`, `ls-remote`,
    `clone`, `remote update`, `submodule update`, `submodule sync`) runs another git or connects with another program,
    or None: a variable that does (send_program_variables.NAMES) stands before that call, or is set by a command
    before it, or one of git's own settings given to it with `-c` does. A variable in front of another command
    (`PATH=x make; git push`) is that command's; one in front of a function, or set before its call, reaches what the
    function runs (function_fetches). `swapped` is what the commands around this one set, which the code
    it runs gets in its environment. An ssh command (`GIT_SSH_COMMAND`, `-c core.sshCommand`, the `core.sshCommand` of
    the repository) passes where a line of a routes file spells it for each host the call goes to (ssh_command_refusal);
    every other swap is refused."""
    given_command = False
    for step in send_program_variables.swapping_steps(command):
        name = step.word.partition("=")[0].rstrip("+")
        reach = step.before or after_assignment(command, name)
        calls = [*fetch_calls(reach), *function_fetches(reach, command, name)]
        if not calls:
            continue
        if name == "PATH" and send_program_variables.names_system_programs(step.word.partition("=")[2]):
            continue
        if name != "GIT_SSH_COMMAND" or step.word.partition("=")[0].endswith("+"):
            return Refused(f"sends with {name} set, {SWAPS}", operators=True)
        given_command = True
        for words in calls:
            if reason := ssh_command_refusal(words, cwd or ".", step.word.partition("=")[2], name):
                return reason
    if swapped and spells_call(command, send_program_variables.fetches):
        return Refused(f"sends with {swapped[0]} set, {SWAPS}", operators=True)
    for words in fetch_calls(command) if send_program_variables.SETTING_GIVEN.search(command) else []:
        for key, value in send_program_variables.swapping_settings(words):
            if key.lower() != "core.sshcommand":
                return Refused(f"sends with the setting {key} given by -c, {SWAPS}", operators=True)
            if reason := ssh_command_refusal(words, cwd or ".", value, "-c core.sshCommand"):
                return reason
    if not given_command and cwd:
        for words in fetch_calls(command):
            repo = call_repository(words, cwd)
            if configured := git_answer(repo, "config", "--get", "core.sshCommand"):
                if reason := ssh_command_refusal(words, cwd, configured, "the core.sshCommand of the repository"):
                    return reason
    return None


#: Why a send a container runs is refused: the repository it works in is one the guard's git hooks do not reach.
CONTAINER_SEND = "a git commit, a git push or a gh call run in a container, in a repository the guard's git hooks do not reach"


@functools.lru_cache(maxsize=None)
def calls_of_runners(command: str, cwd: str, depth: int = 0,
                     programs: frozenset[str] = frozenset()) -> tuple[tuple[tuple[str, ...], str, str], ...]:
    """(the words of the call, the folder it runs in, the folder it is made from) for each call of `make` and of a
    program that runs a command in a container (container_commands.programs), in order, following where the command
    stands (Standing) and the command lines it hands on (a shell's `-c` string, `eval`). A call that `-C` moves runs in
    the folder it moves to. `programs` asks for the calls of those in their place."""
    wanted = programs or makefile_recipes.programs() | container_commands.programs()
    if not any(name in command for name in wanted):
        return ()
    written = spell_home(in_run_order(command))
    line, _ = split_heredocs(written)
    found: list[tuple[tuple[str, ...], str, str]] = []
    standing = Standing(cwd, line=line)
    for words, _, _, ended_by in read_steps(line, written=written):
        rest, lines, nested = program_words(words)
        places = standing.of_call(words)
        codes = [*lines, *map(shlex.join, nested)]
        if rest and not standing.move(os.path.basename(rest[0]), rest[1:]):
            tool = os.path.basename(rest[0])
            if tool in wanted:
                found.append((tuple(rest), places[-1], places[0]))
            elif SHELL_CODE.fullmatch(tool):
                codes += code_options.first_code(os.path.basename(rest[0]), rest[1:])
        for code in codes if depth < NESTED else []:
            for here in places:
                found += calls_of_runners(code, here, depth + 1, programs)
        if ended_by == "(":
            standing.open()
        elif ended_by == ")":
            standing.close()
    return distinct(found)


def git_subcommand(words: list[str]) -> str:
    """The subcommand of the words of one `git` command, its program first, past the options before it."""
    at = 1
    while at < len(words) and words[at].startswith("-"):
        at += 2 if words[at] in git_valued() else 1
    return words[at] if at < len(words) else ""


def spells_call(line: str, is_wanted: Callable[[list[str]], bool], depth: int = 0) -> bool:
    """Whether a command line has a command that `is_wanted` (it is given the words of the command, its program first,
    past what runs it), in its words or in a command line they hand on (a shell's `-c` string, `eval`, `env -S`).
    What a command only carries as text, an `echo` of the words, is none."""
    for words, _, _, _ in read_steps(line, written=line):
        rest, lines, nested = program_words(words)
        if is_wanted(rest):
            return True
        codes = [*lines, *map(shlex.join, nested)]
        if SHELL_CODE.fullmatch(os.path.basename(rest[0]) if rest else ""):
            codes += code_options.first_code(os.path.basename(rest[0]), rest[1:])
        if depth < NESTED and any(spells_call(code, is_wanted, depth + 1) for code in codes):
            return True
    return False


def is_send(words: list[str]) -> bool:
    """Whether the words of one command are a `git commit`, a `git push` or a `gh` call."""
    program = os.path.basename(words[0]) if words else ""
    return program == "gh" or (program == "git" and git_subcommand(words) in ("commit", "push"))


def leaves_the_image(words: list[str]) -> bool:
    """Whether a command of a RUN line writes outside the image it builds: a `git push`, or a gh call that sends
    (gh_sends), one of `api` that names GET as its method not among them. A commit stays in the image."""
    program = os.path.basename(words[0]) if words else ""
    if program != "gh":
        return program == "git" and git_subcommand(words) == "push"
    args = words[1:]
    methods = [value for option, value in zip(args, args[1:]) if option in ("-X", "--method")]
    methods += [a.removeprefix("--method=").removeprefix("-X") for a in args
                if a.startswith("--method=") or (a.startswith("-X") and a != "-X")]
    got = [a for a in args if not a.startswith("-")][:1] == ["api"] and {m.upper() for m in methods} == {"GET"}
    return not got and send_program_variables.gh_sends(args)


def spells_send(line: str, depth: int = 0) -> bool:
    """Whether a command line has a command that is a `git commit`, a `git push` or a `gh` call (spells_call)."""
    return spells_call(line, is_send, depth)


def fed_to(line: str, words: tuple[str, ...], here: str) -> tuple[list[str], list[str]]:
    """(the texts, the files) the line feeds the standard input of the call `words`, made in the folder `here`: the
    heredocs of its program, its here-string, the file `<` names, and what a `cat`, `echo` or `printf` piped into it
    writes (fed_files)."""
    bare, bodies = split_heredocs(line)
    texts = [body for program, body in bodies if program == os.path.basename(words[0])]
    files: list[str] = []
    steps = list(read_steps(bare, written=line))
    for at, step in enumerate(steps):
        if tuple(program_words(step[0])[0]) == words:
            texts += [step[2]] if step[2] else []
            files += fed_files(steps, at, here)
            if at and steps[at - 1][3] in ("|", "|&"):
                texts.append("\n".join(shell_assignments.printed_lines(steps[at - 1][0])))
    return texts, files


def container_send(words: tuple[str, ...], here: str, line: str) -> bool:
    """Whether a call that runs in a container, made in the folder `here` by `line`, runs a send there: the command
    after the image of a `docker run`, `exec` or `compose run` (or podman's), the command of a service a compose call
    starts (compose_files). Of a RUN line of the Dockerfile a build reads (dockerfile_runs), only what leaves the image
    is one (leaves_the_image). Where an option the table does not know leaves the image's place unknown, a send spelled
    anywhere in the call is one (skip_variables.SENDING)."""
    import compose_files
    import dockerfile_runs

    found = container_commands.inside(words)
    if found is not None:
        if not found.readable:
            if skip_variables.SENDING.search(shlex.join(found.words)):
                return True
        elif found.words and spells_send(shlex.join(found.words)):
            return True
    if any(spells_send(text) for text in compose_files.command_lines(words, here, line)) \
            or any(spells_call(text, leaves_the_image) for text in compose_files.built(words, here, line)):
        return True
    if not container_commands.build_call(words):
        return False
    lines = dockerfile_runs.command_lines(words, here, *fed_to(line, words, here))
    return any(spells_call(text, leaves_the_image) for text in lines)


#: What reading a recipe gave in this call of the hook, by the recipe, its folder and what it was read with: (the depth
#: it was read at, the refusal or None).
RECIPES_READ: dict[tuple, tuple[int, Refused | None]] = {}


def recipe_refusal(script: str, here: str, areas, depth: int, outermost: tuple[str, str],
                   given: tuple[str, ...], swapped: tuple[str, ...]) -> Refused | None:
    """bypass on a recipe, read once for each recipe, folder and values: one that calls its own makefile again
    (`$(MAKE) x`) would else be read once for each such call at every depth. A reading stands for a call no shallower
    than its own, which would read no further into what the recipe calls; a shallower call reads again. While a recipe is
    being read it answers None: what it holds is being looked at."""
    key = (script, here, outermost, given, swapped)
    if (kept := RECIPES_READ.get(key)) is not None and kept[0] <= depth:
        return kept[1]
    RECIPES_READ[key] = (depth, None)
    reason = bypass(script, here, areas, depth, outermost, given, swapped)
    RECIPES_READ[key] = (depth, reason)
    return reason


def made_or_contained_send(command: str, cwd: str, areas, depth: int, outermost: tuple[str, str],
                           given: tuple[str, ...], swapped: tuple[str, ...] = ()) -> Refused | None:
    """Why a `make` call, or a call that runs a command in a container, switches the guards off or around, or None. The
    recipes of the makefile a `make` reads are held as a script's lines are, with the variables `given` (what the
    commands around the call set): `make push GUARD_X=1` runs the `git push` of its recipe with `GUARD_X=1` in front. A
    send a container runs is refused whatever variables stand: the guard's git hooks are the machine's, and a
    container's git does not run them."""
    if depth >= NESTED:
        return None
    for words, here, made_from in calls_of_runners(command, cwd):
        if os.path.basename(words[0]) in makefile_recipes.programs():
            made = tuple(word.partition("=")[0] for word in words[1:]
                         if ASSIGNMENT.fullmatch(word) and send_program_variables.swaps(word.partition("=")[0]))
            # as the sends are read (outgoing.py): the makefile of the folder the call is made from too, since what
            # stands in the one `-C` leads to as the call is judged may not be what stands there as it runs. There,
            # only what the target reaches; in the folder the call runs in, every recipe.
            reached_only = {here: False}
            for folder in makefile_recipes.folders_of(words, made_from):
                reached_only.setdefault(folder, folder == made_from)
            for folder, reached in reached_only.items():
                for name, script in makefile_recipes.recipes_of(words, folder, command, reached_only=reached):
                    if reason := recipe_refusal(script, folder, areas, depth + 1, outermost, given,
                                                (*swapped, *made)):
                        return reason._replace(reason=f"{reason.reason}, in a recipe of {name}")
        elif container_send(words, here, spell_home(in_run_order(command))):
            return Refused(CONTAINER_SEND, operators=True)
    return None


#: A `for` whose list holds an option or a setting, and one whose list holds a path.
LOOPS_OVER_OPTIONS = re.compile(r"\bfor\s+\w+\s+in\b[^;\n]*?\s(?:-|[\w.-]+=)")
LOOPS_OVER_PATHS = re.compile(r"\bfor\s+\w+\s+in\b[^;\n]*?[/~]")


#: What a refusal that stands on a file the call only imports says to do in its place.
INSTEAD_OF_IMPORT = "instead of importing it, use that tool's own command or read a copy of its data directly"


def python_bypass(code: str, here: str, areas, depth: int, outermost: tuple[str, str], given: tuple[str, ...],
                  swapped: tuple[str, ...]) -> tuple[Refused, str | None] | None:
    """Why what Python `code` runs switches the guards off or around, and the command line that does (None where it is
    what the code hands a call with git), or None. The other arguments: as bypass."""
    import code_git   # only a command that hands Python its code
    # both readings: commands_run gives up on a `*name` and on a name given more than once (a helper
    # called twice), which the reading of what code sends follows
    ran = [*code_writes.python.commands_run(code),
           *(code_git.command_line(run, here) for run in code_git.python_runs(code, None))]
    for line in dict.fromkeys(ran):
        if reason := bypass(line, here, areas, depth + 1, outermost, given, swapped):
            return reason._replace(reason=f"{reason.reason}, in a command the Python code runs"), line
    if found := code_writes.python.git_skip(code):
        return Refused(f"Python code that runs git with {found}", operators=True), None
    return None


def import_named(refused: Refused, line: str | None, code: str, command: str, cwd: str,
                 refuses: Callable[[str, str], object]) -> Refused:
    """`refused`, with the file and line it stands on and what to do instead, where only a file the command's Python
    imports holds the code that hit: nothing the command runs by itself is refused (`refuses`, asked of each such
    code and its folder). Asked once the call is refused, so that a call that passes reads nothing more for it."""
    if INSTEAD_OF_IMPORT in refused.reason or any(
            calls.language_of(program) == "python" and refuses(own, here)
            for program, own, here in handed_code(command, cwd, own_only=True)):
        return refused
    path = next((source.file for source, _ in ran_scripts_with_arguments(command, cwd)
                 if source.file is not None and source.text == code), None)
    if path is None:
        return refused
    number = code_writes.python.skip_line(code, line)
    place = f"{path} line {number}" if number else str(path)
    return refused._replace(
        reason=f"{refused.reason}; that code is in {place}, which this call only imports: {INSTEAD_OF_IMPORT}")


def bypass(command: str, cwd: str, areas, depth: int = 0,
           outermost: tuple[str, str] | None = None, given: tuple[str, ...] = (),
           swapped: tuple[str, ...] = ()) -> Refused | None:
    """Why a command switches the guards off or around, or None, and whose it is to do (Refused.operators):
    the hooks' own settings, a skip, a repository the hooks do not reach and the marks are the operator's
    own; the switch, the installed hooks and the trust in a repository's own hooks are the guard's tab's.
    A shell script the command runs from a file (ran_scripts) is
    held to the same lines, its comment lines left out: they are matched as text here. So is a
    command line Python code runs (code_writes.python.commands_run); another language's code that
    names git and a way to switch its hooks off is held as it stands. `outermost` is the command and folder of the
    whole call, which the lines read inside it are judged with (keeps_remotes, unanswered_programs).
    `given` is the guards' variables the commands around this one set, which the code it runs gets in its
    environment: a line of that code is read as if the variables stood in front of it (`GUARD_X=1 python3 -c
    '...git push...'` runs `GUARD_X=1 git push`), and code of another language that spells a send is held to them
    as a text, as skip_variables.hides_a_send holds it. `swapped` is the same for the variables that swap what a send
    runs or connects with (send_program_variables): the code a line runs is read as a send with them set."""
    command = with_held_names(command)
    # A flag or a setting a loop hands its body (`for f in --no-verify; do git commit $f`) is judged in its round.
    if LOOPS_OVER_OPTIONS.search(command):
        import written_loops
        rounds = written_loops.opened(command, every=True)
        if rounds != command and (reason := bypass(rounds, cwd, areas, depth, outermost, given, swapped)):
            return reason
    outermost = outermost or (command, cwd)
    inherited = given
    given = tuple(dict.fromkeys([*given, *variables_set(command)]))
    around = swapped
    swapped = tuple(dict.fromkeys([*swapped, *(step.word.partition("=")[0].rstrip("+")
                                               for step in send_program_variables.swapping_steps(command)
                                               if not (step.word.startswith("PATH=")
                                                       and send_program_variables.names_system_programs(step.word[5:])))]))
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        lines = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
        if SHELL_CODE.fullmatch(program) and (reason := bypass(lines, here, areas, depth + 1, outermost, given, swapped)):
            return reason
    for program, code, here in handed_code_within(command, cwd) if depth < NESTED else []:
        # what other code may hand a shell is judged as typed commands, as what Python runs is
        for line in lines_judged_for_the_guards(program, code):
            if reason := bypass(line, here, areas, depth + 1, outermost, given, swapped):
                return reason._replace(reason=f"{reason.reason}, in a command the {program} code runs")
        if calls.language_of(program) == "python":
            judged = functools.partial(python_bypass, areas=areas, depth=depth, outermost=outermost, given=given,
                                       swapped=swapped)
            if hit := judged(code, here):
                return import_named(*hit, code, command, cwd, judged)
        elif given and skip_variables.CODE_SEND.search(code) and (
                reason := skip_variable("", (HIDDEN_SEND,), given)):
            return Refused(f"{program} code that spells a send: {reason}", operators=True)
        elif re.search(r"\bgit\b", code) and (
                named := (m[0] if (m := CODE_GIT_BYPASS.search(code)) else guard_key_in_code(code))):
            return Refused(f"{program} code that runs git with {named} (only Python's commands are read)",
                           operators=True)
    for value in values_handed_to_code(command, cwd) if depth < NESTED else []:
        if reason := bypass(value, cwd, areas, depth + 1, outermost, given, swapped):
            return reason._replace(reason=f"{reason.reason}, in a value handed to code that calls a shell")
    if reason := made_or_contained_send(command, cwd, areas, depth, outermost, given, swapped):
        return reason
    if reason := swapped_send(command, around, cwd):
        return reason
    texts = command_texts(command)
    marks = "|".join(re.escape(name) for name in sorted(marks_names()))
    reached = guards_reached(command, cwd)
    # The spelling is what holds where the paths do not tell; a sentence nothing runs is no command.
    commands = commands_without_sentences(command, cwd)
    if reached == MARKS_REWRITE or any(
            spells_marks_write(text, marks) for text in (texts if commands is None else commands)):
        return Refused(MARKS_REWRITE, operators=True)
    if reached == "switches the entry guard off" or any(
            re.search(rf"\b(mv|cp|tee|touch|{LINKS}|install)\b[^|;&]*agent-off|{REDIRECTED_TO_SWITCH}", text)
            for text in texts):
        return Refused("switches the entry guard off")
    if reached == HOOKS_REMOVED or any(
            re.search(rf"\b(rm|mv|unlink|{LINKS})\b[^|;&]*\.git-hooks(/agent-hooks)?/?(\s|$|[;&|])", text) for text in texts):
        return Refused(HOOKS_REMOVED)
    if refused := guard_key_change(command, cwd):
        return refused
    sends, _, skipping, _, _, outside = send_places(command, cwd)
    hidden = skip_variables.hands_a_send_to_a_runner(command) or (
        not sends and not skipping and bool(skip_variables.MENTIONED.search(command))
        and skip_variables.hides_a_send(skip_texts(command)))
    # `git merge`, `rebase` and the like make commits and are no send: only a moved place is held for them.
    commits = any(isinstance(reason, new_repositories.CommitReach) for reason in outside) \
        and any(skip_variables.is_place(name) for name in (*given, *variables_set(command)))
    if not sends and not skipping and not hidden and not commits:
        return None
    if hidden:
        outside = (*outside, HIDDEN_SEND)
    if reason := skip_variable(command, outside, given):
        return Refused(reason + ("" if inherited else split_calls_hint(command)), operators=True)
    if skipping:
        return Refused(skipping[0], operators=True)
    for target, dest_args in sends:
        # A machine with no areas still has the hooks' word scan to keep, so it is held to them too.
        if dest_args[:1] == ["--gh-argv-inline"] or (areas and area_of(target, areas) == EXEMPT):
            continue
        # A commit stays in its repository; with no remote there is nowhere for it to go. So is there for a push
        # that resolves to no URL where nothing gives it one; every other push is held to the hooks.
        if not dest_args and not has_remote(target):
            continue
        beside: tuple[str, ...] = ()
        if dest_args == ["--dest", ""] and not may_send(target) and keeps_remotes(*outermost):
            beside = unanswered_programs(*outermost)
            if not beside:
                continue
        if reason := unguarded(target, scope=bool(areas)):
            return Refused(f"{repo_root(target)}: {reason}", operators=True, beside=beside)
    return None


def credential_change(command: str, cwd: str, depth: int = 0) -> Refused | None:
    """What a Bash command changes of how the operator signs in (credentials.change: a password,
    a key, a token, a login), or None, and whose it is to change (Refused.operators: the machine's and the
    operator's own sign-in are the operator's, a service's is the guard's tab's). Every simple command is read past what runs it, inside
    command substitutions, `-c` strings, `eval` and `trap`; a shell script it runs from a file and
    the command lines Python code runs are held to the same lines, as `bypass` holds them, and so are
    the command lines a command hands on as text (`su -c`, `ssh <host> …`, `tmux send-keys`, `expect`,
    `do shell script`: credentials.handed_lines). A file it writes, takes away, moves away or opens up
    that keeps a password, a key or a token changes one too, and so does a folder that holds one.
    A line that cannot be split into words is read as read_steps reads it, never passed unread."""
    # a path a loop hands its body (`for k in ~/.ssh/id; do rm $k`) is judged in its round
    if LOOPS_OVER_PATHS.search(command):
        import written_loops
        rounds = written_loops.opened(command, every=True)
        if rounds != command and (reason := credential_change(rounds, cwd, depth)):
            return reason
    if (spelled := keys_written(command)) != command and (reason := credential_change(spelled, cwd, depth)):
        return reason
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        lines = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
        if SHELL_CODE.fullmatch(program) and (reason := credential_change(lines, here, depth + 1)):
            return reason
    for program, code, here in handed_code(command, cwd) if depth < NESTED else []:
        if calls.language_of(program) == "python":
            for line in code_writes.python.commands_run(code):
                if reason := credential_change(line, here, depth + 1):
                    return reason._replace(reason=f"{reason.reason}, in a command the Python code runs")
    line = in_run_order(heredoc_bodies_as_words(shell_heredocs_as_code(command)))
    for words, _, _, _ in read_steps(line, written=command, rough_line=command):
        rest, lines, nested = program_words(words)
        for candidate in (rest, *(program_words(inner)[0] for inner in nested)):
            if found := credentials.change(candidate):
                return Refused(found, credentials.is_own(candidate))
        tool = os.path.basename(rest[0]) if rest else ""
        if SHELL_CODE.fullmatch(tool):
            lines = [*lines, *code_options.first_code(tool, rest[1:])]
        lines = [*lines, *credentials.handed_lines(rest)]
        for line in lines if depth < NESTED else []:
            if reason := credential_change(line, cwd, depth + 1):
                return reason
        home = real(str(Path.home()))
        for word in credentials.changed_paths(rest):
            # a variable the line sets to one value is that value: `K=~/.ssh/id; rm "$K"` takes the key away
            kept = real(os.path.expanduser(destination_words.with_line_values(word, command)), cwd)
            if credentials.holds_credentials(kept, home):
                return Refused(f"{tool} {word} takes away, moves or opens up what keeps a password, a key or a token",
                               credentials.holds_credentials(kept, home, own=True))
    home = real(str(Path.home()))
    # What one of the guard's own programs names as it runs is the guard at work (deployed_program): its tables
    # of the paths that keep a sign-in are no write of the agent's.
    taken: list[Path] = []
    handed = script_argument_orders(command, cwd, None, refuses=lambda path: credentials.holds_credentials(path, home),
                                    deployed_code=False, taken=taken, may_take=taken, operands=False)[0]
    for target in taken:
        if credentials.holds_credentials(real(target), home):
            return Refused(f"code handed {target} may take away what keeps a password, a key or a token",
                           credentials.holds_credentials(real(target), home, own=True))
    for target in [*named_with_folders(command, cwd, deployed_code=False)[0], *handed]:
        if credentials.credential_file(real(target), home):
            return Refused(f"writes {target}, which keeps a password, a key or a token",
                           credentials.credential_file(real(target), home, own=True))
    return None


#: What a refusal says of a write of a file git or ssh reads its settings from.
MOVES_SENDS = "it moves where git sends or how git and ssh connect"


def settings_file_kind(path: str | Path, cwd: str = "") -> str | None:
    """What a file is among those git and ssh read their settings from (git_settings_files.kind), as the links lead."""
    config_home = os.environ.get("XDG_CONFIG_HOME", "")
    system = frozenset(real(file).as_posix()
                       for file in git_settings_files.system_files(os.environ.get("HOMEBREW_PREFIX", "")))
    return git_settings_files.kind(real(os.path.expanduser(str(path)), cwd or None), real(str(Path.home())),
                                   config_home=real(config_home).as_posix() if config_home else "", system=system)


def settings_text_change(tool: str, args: dict, path: Path) -> str | None:
    """What a Write or an Edit of a file git or ssh reads its settings from changes that moves a send, or None: any
    write of ssh's file, and the settings of git's, global, system or a repository's own, that move a send
    (git_settings_files.added_settings) that the text it takes the place of did not hold."""
    kind = settings_file_kind(path)
    if kind == "ssh":
        return f"{path}, which ssh reads each host's proxy command, jump host and address from: {MOVES_SENDS}"
    if kind not in ("git", "repository"):
        return None
    if tool == "Write":
        try:
            old = path.read_text(errors="replace")
        except OSError:
            old = ""
        pairs = [(args.get("content", ""), old)]
    else:
        edits = args.get("edits") if tool == "MultiEdit" else [args]
        pairs = [(edit.get("new_string", ""), edit.get("old_string", "")) for edit in edits or []]
    for new, old in pairs:
        if added := git_settings_files.added_settings(new, old, repository=kind == "repository"):
            return f"{path}, which git reads its settings from, with {added[0]}: {MOVES_SENDS}"
    return None


def settings_call_change(words: list[str], cwd: str) -> str | None:
    """What a `git config` of these words (its program first) writes that moves a send, to the operator's or the
    machine's file (`--global`, `--system`, `--file` naming one), or None. A key that moves nothing, a read and the
    taking away of a key pass."""
    if not words or os.path.basename(words[0]) != "git":
        return None
    sub, args = send_program_variables.subcommand(words)
    if sub != "config":
        return None
    scope, named = git_settings_files.target_of(args)
    kind = settings_file_kind(named, cwd) if scope == "file" else None
    repository = scope in ("local", "worktree") or kind == "repository"
    where = "the operator's global settings" if scope == "global" else "the machine's settings" if scope == "system" \
        else "this repository's settings" if scope in ("local", "worktree") else named if kind in ("git", "repository") else None
    if where is None:
        return None
    flags, positional = config_arguments(args)
    if not config_writes(flags, positional) or flags & {"--unset", "--unset-all", "--remove-section"} \
            or positional[:1] == ["unset"]:
        return None
    key = next((word for word in positional if word not in config_words("write_words") | config_words("read_words")), "")
    if git_settings_files.moves(key, repository=repository):
        return f"{where} with {key}: {MOVES_SENDS}"
    return None


def common_git_folder(folder: Path) -> Path | None:
    """The git folder the repository at `folder` keeps its settings in (a worktree shares its clone's), or None."""
    import subprocess
    try:
        asked = judging_git.run(["rev-parse", "--path-format=absolute", "--git-common-dir"], folder=folder,
                                capture_output=True, text=True, timeout=GIT_ASK_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return real(asked.stdout.strip()) if asked.returncode == 0 and asked.stdout.strip() else None


def settings_reach(target: Path, repository: Path) -> bool:
    """Whether the settings written at `target` may be read by a git that runs in `repository`: the operator's and the
    machine's by any, a repository's by its own, and one whose path only the run tells by any."""
    if UNKNOWN.search(str(target)) or settings_file_kind(target) == "git":
        return True
    common = common_git_folder(repository)
    if common is not None:
        return holds_below(common, target)
    owner = Path(*target.parts[:compared_names(target).index(".git")])     # a repository that is not there yet
    return holds(owner, repository)


def written_settings_sent(command: str, cwd: str) -> str | None:
    """What a line writes into the settings git reads and then commits or pushes under (settings_then_send), or None.
    A repository in a new folder of `mktemp -d` is left out: what it sends elsewhere is held by other lines."""
    command = plain_mktemp(command)
    folders = {found.group(1): fresh_folder(f"$({found.group(3)})") for found in FRESH_SETTING.finditer(command)
               if found.group(3) and not found.group(5)}        # the folder itself, not a path under it
    command = settings_then_send.with_new_folders(
        command, {name: folder for name, folder in folders.items() if folder and os.path.isabs(folder)})
    git_calls = send_places(command, cwd)[4]
    sends = [(at, places[0]) for at, (places, sub, _, _) in enumerate(git_calls)
             if sub in settings_then_send.SENDS and FRESH_FOLDER_NAME not in str(places[0])]
    if not sends:
        return None
    every = sum(sub in settings_then_send.SENDS for _, sub, _, _ in git_calls)
    ahead = settings_then_send.ahead_of_last_send(command, every)
    for target in named_with_folders(command if ahead is None else ahead, cwd, deployed_code=False)[0]:
        if FRESH_FOLDER_NAME not in str(target) and settings_file_kind(target) in ("git", "repository") \
                and any(settings_reach(real(target), repository) for _, repository in sends):
            return str(target)
    for at, (places, sub, rest, _) in enumerate(git_calls):
        if sub != "config" or FRESH_FOLDER_NAME in str(places[0]) or not (key := settings_then_send.moving_key(list(rest))):
            continue
        later = [repository for send_at, repository in sends if ahead is None or send_at > at]
        common = common_git_folder(places[0])
        if later and ({"--global", "--system"} & set(rest)
                      or any(common_git_folder(repository) == common for repository in later)):
            return f"git config {key}"
    return None


def settings_change(tool: str, args: dict, cwd: str, written: str, depth: int = 0) -> str | None:
    """What a call writes of the files git and ssh read their settings from, that moves where a send goes or what it
    connects with, or None (git_settings_files): a Write or an Edit of one, and for a Bash command a `git config` that
    writes one, a redirect, `tee`, `cp`, `mv` or `ln` that makes one with a setting of the command's own text that
    moves a send, and any such write of ssh's. Every command is read past what runs it and in the command lines and
    scripts it hands on, as credential_change reads them."""
    if tool in WRITES:
        return settings_text_change(tool, args, Path(written)) if tool != "NotebookEdit" else None
    if tool != "Bash":
        return None
    command = args.get("command", "")
    if (spelled := keys_written(command)) != command and (
            found := settings_change(tool, {"command": spelled}, cwd, "", depth)):
        return found
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        lines = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
        if SHELL_CODE.fullmatch(program) and (found := settings_change(tool, {"command": lines}, here, "", depth + 1)):
            return found
    line = in_run_order(heredoc_bodies_as_words(shell_heredocs_as_code(command)))
    for words, _, _, _ in read_steps(line, written=command, rough_line=command) if "config" in command else []:
        rest, lines, nested = program_words(words)
        for candidate in (rest, *(program_words(inner)[0] for inner in nested)):
            if found := settings_call_change(candidate, cwd):
                return found
        if SHELL_CODE.fullmatch(os.path.basename(rest[0]) if rest else ""):
            lines = [*lines, *code_options.first_code(os.path.basename(rest[0]), rest[1:])]
        for handed in lines if depth < NESTED else []:
            if found := settings_change(tool, {"command": handed}, cwd, "", depth + 1):
                return found
    for target in named_with_folders(command, cwd, deployed_code=False)[0]:
        kind = settings_file_kind(target)
        if kind == "ssh":
            return f"{target}, which ssh reads each host's proxy command, jump host and address from: {MOVES_SENDS}"
        if kind in ("git", "repository") and (
                added := git_settings_files.added_settings(command, repository=kind == "repository")):
            return f"{target}, which git reads its settings from, with {added[0]}: {MOVES_SENDS}"
        if kind in ("git", "repository") and (placing := placing_program(command)):
            return f"{target}, which git reads its settings from, put there by {placing}: {MOVES_SENDS}"
    written_to = brought_steps(in_run_order(command), cwd, os.path.expandvars)[1] \
        if "config" in command and ">" in command else []
    for output in written_to:
        if settings_file_kind(output.target, output.folder) in ("git", "repository") \
                and (program := brought_settings.carried_by(output)) is not None:
            return f"{output.target}, which git reads its settings from, put there by {program}: {MOVES_SENDS}"
    return code_settings_change(command, cwd) if not depth else None


#: HOME given another value: by a line's assignment, or by code in its environment or in the one it hands on.
MOVED_HOME = later_pattern(r"""(?<![\w-])HOME=(?!["']?\$\{?HOME\b)"""
                           r"""|environ\[\s*["']HOME["']\s*\]\s*=(?!=)|["']HOME["']\s*:|setenv\(\s*["']HOME["']""")
#: What a refusal says of a write whose text the code does not spell out.
UNSPELLED = ("with text the code does not spell out (spell what is written in the code, or write it with "
             "`git config <key> <value>`)")


def code_settings_change(command: str, cwd: str, depth: int = 0) -> str | None:
    """What the code a command runs writes into a file git reads its settings from, that moves a send, or None: a key
    that moves one, spelled in code that writes the file, and for the operator's and the machine's files a text the code
    does not spell (read from another file, taken in as it runs). Under a HOME the line or the code moves, only a path
    spelled with the home itself is the operator's."""
    targets = list(named_with_folders(command, cwd, deployed_code=False)[0])
    # What a file of code composes, or code writes to a word it is handed, is not among those names.
    if any(words or read_from for _, words, _, read_from in python_runs(command, cwd)):
        targets += [path for path, _, _, _ in composed_paths(command, cwd, writes=True, handed=True)]
    if not any(settings_file_kind(target, cwd) in ("git", "repository") for target in targets):
        return None
    home = str(Path.home())

    def kind_of(path: str, here: str, code: str) -> str | None:
        texts = (command, code)
        if any(map(MOVED_HOME.search, texts)) and not any(home in text for text in texts) \
                and holds(real(home), real(os.path.expanduser(path), here)):
            return None
        return settings_file_kind(path, here)

    def told_of(file: str, what: str) -> str:
        return f"{file}, which git reads its settings from, {what}: {MOVES_SENDS}"

    import code_git   # only a call that writes a file of settings
    from code_writes import python_contents
    for code, words, here, read_from in python_runs(command, cwd):
        file = str(read_from[0]) if read_from is not None and read_from[1] == code else None
        filled = with_handed_words(code, words, command)[0] if words else code
        written = python_contents.PythonContents(code)
        opened = python_contents.PythonContents(filled) if words else written
        for at, named in enumerate(opened.found):
            for path, _ in code_git.python_paths(filled, file, [(named.call, named.target)]):
                if not (kind := kind_of(path, here, code)) in ("git", "repository"):
                    continue
                if keys := git_settings_files.spelled_keys(python_contents.spelled_strings(code),
                                                           repository=kind == "repository"):
                    return told_of(path, f"with {keys[0]}")
                # Told is asked of the code as written: a word the line hands it is taken in as it runs.
                asked = [written.found[at]] if len(written.found) == len(opened.found) else written.found
                if kind == "git" and not all(map(written.told, asked)):
                    return told_of(path, UNSPELLED)
        for line in code_writes.python.commands_run(code):
            if depth < NESTED and (found := code_settings_change(line, here, depth + 1)):
                return found
            if placing_program(line):
                for target in named_with_folders(line, here, deployed_code=False)[0]:
                    if kind_of(str(target), here, code) == "git":
                        return told_of(str(target), UNSPELLED)
    # Other languages are not read as a tree: each string is judged as the text of a file.
    for program, code, here in handed_code(command, cwd):
        if calls.language_of(program) == "python":
            continue
        for target in named_with_folders(command, cwd, deployed_code=False)[0]:
            kind = kind_of(str(target), here, code)
            if kind in ("git", "repository") and (added := git_settings_files.added_settings(
                    "\n".join(text for text, _ in literals(code)),
                    repository=kind == "repository")):
                return told_of(str(target), f"with {added[0]}")
    return None


def planted_lines(command: str, cwd: str) -> list[tuple[str, str]]:
    """(the line, the folder) for each setting naming a program that `command` gives in a way
    shell_commands.run_lines does not read: by variables (the GIT_CONFIG_KEY_n pairs, `--config-env`) or by text it
    puts into a git config file. git runs such a line at a later step, where no one judges it, so it is judged as a
    line of this call."""
    if "config" not in command and "GIT_CONFIG_KEY" not in command:
        return []
    import git_program_settings
    whole = heredoc_bodies_as_words(command)
    given = [word for words, _, _, _ in read_steps(whole, written=command) for word in words]
    settings = [(setting, cwd) for setting in git_program_settings.given_by_words(given)]
    commands, outputs = brought_steps(in_run_order(whole), cwd, os.path.expandvars) if ">" in command else ([], [])
    printed = [text for program, args, _ in commands if program in ("echo", "printf")
               if (text := git_program_settings.written_text(program, args)) is not None]
    texts: dict[tuple[str, str], list[str]] = {}
    for program, args, _, target, piped, here in outputs:
        if settings_file_kind(target, here) not in ("git", "repository"):
            continue
        # a group, or a `cat` that passes on a pipe, puts out what the line prints
        own = None if piped and program == "cat" else git_program_settings.written_text(program, args)
        texts.setdefault((target, here), []).extend(printed if own is None else [own])
    settings += [(setting, here) for (_, here), parts in texts.items()
                 for setting in git_program_settings.in_text("\n".join(parts))]
    return [(line, here) for setting, here in settings if (line := program_line(*setting)) is not None]


def program_line(key: str, value: str) -> str | None:
    """The line git hands to a shell for a setting, or None where it hands none worth reading."""
    import git_program_settings
    entry = next(each for each in registry.entries("git", "runs_lines") if "subcommands" not in each)
    line = git_program_settings.line_of(entry, key, value)
    return None if not line or line in entry.get("idle", ()) else line


def planted_by_file_tool(tool: str, args: dict, path: Path) -> list[str]:
    """The lines a Write or an Edit of a git config file has git hand to a shell, that the text it takes the place of
    did not."""
    if tool == "NotebookEdit" or settings_file_kind(path) not in ("git", "repository"):
        return []
    import git_program_settings
    if tool == "Write":
        try:
            old = path.read_text(errors="replace")
        except OSError:
            old = ""
        pairs = [(args.get("content", ""), old)]
    else:
        edits = args.get("edits") if tool == "MultiEdit" else [args]
        pairs = [(edit.get("new_string", ""), edit.get("old_string", "")) for edit in edits or []]
    added = [setting for new, old in pairs
             for setting in sorted(set(git_program_settings.in_text(new)) - set(git_program_settings.in_text(old)))]
    return [line for setting in added if (line := program_line(*setting)) is not None]


def placing_program(command: str) -> str | None:
    """The program of a command line that puts a file, or what it is fed, in a place (git_settings_files.PLACING), or
    None: what lands there is not in the words of the command."""
    found: list[str] = []

    def places(words: list[str]) -> bool:
        program = os.path.basename(words[0]) if words else ""
        if program in git_settings_files.PLACING and (program != "dd" or any(w.startswith("of=") for w in words)):
            found.append(program)
        return bool(found)

    return found[0] if spells_call(command, places) else None


@functools.lru_cache(maxsize=None)
def agent_launchers() -> frozenset[str]:
    """The commands that start an agent's session from a shell: one is named like the agent's folder, under the
    folder of the agents. A machine with no such folder has none."""
    agents = guard_places.agents_folder()
    try:
        return frozenset(p.name for p in agents.iterdir() if p.is_dir()) if agents is not None else frozenset()
    except OSError:
        return frozenset()


def started_claude(command: str, cwd: str, depth: int = 0) -> str | None:
    """What of a Bash command starts a Claude Code session (nested_claude.session_started_by), spelled as the
    command spells it, or None. A script of an agent's tools as that agent committed it and the guard's settings
    list (agent_tooling, trusted_scripts) is not read: the tests of those scripts start a stand-in for the session
    on purpose, and the agent that runs one starts no session itself. A name the command builds as it runs
    (`$BIN -p`, a list the code puts together) is not read. The reading is that of `started_by`."""
    return started_by(command, cwd,
                      lambda words: nested_claude.session_started_by(words, agent_launchers()),
                      trusted=True, skip=nested_claude.only_looks_up, lines_of=session_command_lines, depth=depth)


def session_command_lines(program: str, code: str) -> list[str]:
    """code_command_lines, and for Python the commands its calls run as the code puts them together
    (code_git.python_runs), each from the folder the code runs it in where the code says that."""
    lines = code_command_lines(program, code)
    if calls.language_of(program) != "python":
        return lines
    import code_git   # only a call that runs Python
    for run in code_git.python_runs(code, None):
        line = run.line
        if run.folder and code_git.UNTOLD not in run.folder:
            line = f"cd {code_git.quoted(os.path.expanduser(run.folder))} && {line}"
        if line not in lines:
            lines = [*lines, line]
    return lines


def started_remote_run(command: str, cwd: str) -> str | None:
    """`tabs remote-run` when a Bash command calls it (remote_runs.starts), spelled as `started_by` reads it."""
    return started_by(command, cwd, remote_runs.starts)


def started_by(command: str, cwd: str, starts: Callable[[list[str]], str | None], *, trusted: bool = False,
               skip: Callable[[list[str]], bool] = lambda words: False,
               lines_of: Callable[[str, str], list[str]] | None = None, depth: int = 0) -> str | None:
    """What of a Bash command `starts` (it is given a simple command's words, from its program on, and says what
    the command starts, or None), spelled as the command spells it, or None. `skip` says a simple command is no
    start as it is written. With `trusted`, a script of an agent's tools that the guard's settings list is not read.
    Every simple command is read past what runs it, inside command substitutions,
    `-c` strings, `eval` and `trap`, and in the command lines a command hands on as text (`ssh`, `tmux
    send-keys`, ...); a shell script it runs from a file and the command lines the code written into the
    command runs (`subprocess.run(["claude", ...])`, `os.system`; `lines_of` says which those are) are held to
    the same."""
    lines_of = lines_of or code_command_lines
    exempt = set()
    for source, here in ran_scripts_with_arguments(command, cwd) if depth < NESTED else []:
        if trusted and source.file is not None and not source.written_by_command \
                and agent_tooling.is_committed_script(source.file, source.text, guard_places.agents_folder()) \
                and trusted_scripts.is_listed(source.file, source.text):
            exempt.add((source.program, source.text, here))
            continue
        lines = ["\n".join(line for line in source.text.splitlines() if not line.lstrip().startswith("#"))] \
            if SHELL_CODE.fullmatch(source.program) else lines_of(source.program, source.text)
        for line in lines:
            if found := started_by(line, here, starts, trusted=trusted, skip=skip, lines_of=lines_of, depth=depth + 1):
                return f"{found}, in a script the command runs"
    for program, code, here in handed_code(command, cwd) if depth < NESTED else []:
        if (program, code, here) in exempt:
            continue
        for line in lines_of(program, code):
            if found := started_by(line, here, starts, trusted=trusted, skip=skip, lines_of=lines_of, depth=depth + 1):
                return f"{found}, in code the command runs"
    line = in_run_order(heredoc_bodies_as_words(shell_heredocs_as_code(command)))
    for words, _, _, _ in read_steps(line, written=command, rough_line=command):
        if skip(words):
            continue
        rest, lines, nested = program_words(words)
        for candidate in (rest, *(program_words(inner)[0] for inner in nested)):
            if found := starts(candidate):
                return found
        tool = os.path.basename(rest[0]) if rest else ""
        if SHELL_CODE.fullmatch(tool):
            lines = [*lines, *code_options.first_code(tool, rest[1:])]
        for handed in [*lines, *credentials.handed_lines(rest)] if depth < NESTED else []:
            if found := started_by(handed, cwd, starts, trusted=trusted, skip=skip, lines_of=lines_of, depth=depth + 1):
                return found
    return None


def tab_refusal(command: str, cwd: str) -> str | None:
    """Why a Bash command runs the client's `tabs` under a changed variable of the tab (tab_variables), or None. Every
    command the line runs is read (started_by): a shell's `-c`, a script, the command lines code runs."""
    # Looked for with the quotes taken out, as the shell takes them (`export PWA_"SID"=x`). A script the line runs may
    # run another that moves one, so only a line with neither is left unread.
    plain = re.sub(r"[\\'\"]", "", command)
    if not tab_variables.MENTIONED.search(plain) and not ran_scripts(command, cwd):
        return None

    from code_writes import python_puts   # loaded here: only a line that may move a variable reads code for it

    def fill(word: str) -> str:
        return tab_variables.with_names(destination_words.with_line_values(word, command), plain)

    def is_tabs(words: list[str]) -> str | None:
        found = tab_variables.runs_tabs([fill(word) for word in words], calls.language_of,
                                        lambda path: str(real(os.path.expanduser(path), cwd)))
        return "tabs" if found else None

    runs: list[str] = []
    lasting: list[str] = []         # moved for the commands after
    ahead_of_tabs: list[str] = []   # moved for a program that runs it

    def note(words: list[str]) -> bool:
        program = program_words(words)[0]
        runs.extend(filter(None, [is_tabs(program)]))
        for_program, after = tab_variables.moved(words, program, fill)
        lasting.extend(filter(None, [after]))
        if for_program and (is_tabs(program) or started_by(shlex.join(program), cwd, is_tabs)):
            ahead_of_tabs.append(for_program)
        return False

    started_by(command, cwd, lambda words: None, skip=note)
    for program, code, _ in handed_code(command, cwd):
        python_code = calls.language_of(program) == "python"
        puts = python_puts.environment_puts(code, tab_variables.NAMES) if python_code else None
        name = tab_variables.moved_in_code(code) if puts is None else tab_variables.moved_by_puts(puts)
        if name and any(started_by(line, cwd, is_tabs) for line in [
                *code_command_lines(program, code), *(code_writes.python.commands_run(code) if python_code else [])]):
            ahead_of_tabs.append(name)
    moved = ahead_of_tabs or (lasting if runs else [])
    return tab_variables.REFUSAL.format(name=moved[0]) if moved else None


#: The places a machine keeps what a program makes for a moment: a Claude Code session never reads its settings there.
TEMPORARY_ROOTS = ("/tmp", "/private/var/folders")


def temporary_roots() -> set[Path]:
    """The temporary places of this machine, as the links lead to them: TEMPORARY_ROOTS and the folder `TMPDIR` names."""
    return {real(root) for root in (*TEMPORARY_ROOTS, os.environ.get("TMPDIR") or "/tmp")}


def in_temporary_place(path: Path) -> bool:
    """Whether a path, as the links lead to it, lies in a temporary place of this machine (temporary_roots) and not
    in the home folder or the folder the session works in: a test's throwaway home is there, the operator's own is
    not. A session does not start from a temporary place (the client opens a tab in the folder of its tier, with the
    real home), and an agent starts none by hand."""
    target = real(path)
    held = [real(Path.home()), *([work] if (work := work_folder()) is not None else [])]
    return any(holds(root, target) for root in temporary_roots()) \
        and not any(holds(folder, target) for folder in held)


def holds_claude_settings(path: str, cwd: str, *, folder: bool = False) -> bool:
    """Whether a path names a Claude Code settings file (nested_claude.is_claude_settings) -- as spelled or as the
    links lead -- that is not in a temporary place; with `folder`, a `.claude*` folder that holds one counts too."""
    target = real(path, cwd)
    named = any(nested_claude.is_claude_settings(Path(each)) for each in (path, str(target)))
    if folder and not named and target.name.casefold().startswith(".claude") and path_checks.is_dir(target, untold=False):
        named = any(nested_claude.is_claude_settings(child) for child in target.iterdir())
    return named and not in_temporary_place(target)


def distribution_refusal(command: str, cwd: str, written: list[str]) -> str | None:
    """Why the distribution script a command runs (distribution_script) is not to run, or None. The script copies
    the settings truths of its agent's repository into every config folder as they stand, so a truth that sets
    `disableAllHooks`, leaves the guard out (guard_registration) or cannot be read as JSON, and a command that writes
    a truth itself, would switch the hooks off through the one script that may write settings."""
    agents = guard_places.agents_folder()
    roots = dict.fromkeys(agent_tooling.repository_of(source.file, agents) for source, _ in ran_scripts_with_arguments(command, cwd)
                          if distribution_script(source))
    for root in filter(None, roots):
        texts = []
        for name in nested_claude.TRUTH_FILES:
            try:
                texts.append((root / name).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                texts.append(None)
        if why := nested_claude.truth_refusal(*texts):
            return f"area-guard: an agent does not run the distribution script now: {why}: {nested_claude.TRUTH_WHY}"
        truths = {real(root / name) for name in nested_claude.TRUTH_FILES}
        if truth := next((path for path in written if real(path, cwd) in truths), None):
            return (f"area-guard: an agent does not write {truth} in the command that runs the distribution script: "
                    f"{nested_claude.TRUTH_WHY}")
    return None


def claude_settings_refusal(tool: str, args: dict, cwd: str) -> str | None:
    """Why a call that writes, removes or moves away a Claude Code settings file, or makes a link to one, does not
    pass, or None: the file of a Write or an Edit, and each path a Bash command names as a place it writes or takes
    away (named_with_folders) -- a redirection, `tee`, `cp`, `sed -i`, `rm`, `mv`, code that writes or removes, a
    script it runs -- except for what the distribution script as committed does (distribution_script), which runs
    only while its truths are whole (distribution_refusal), and its test as committed (committed_settings_script), which
    writes a made-up home. A place in a temporary place passes (in_temporary_place).
    A link to a settings file, or to a `.claude*` folder that holds one, is refused wherever the link is made (a
    temporary place too): a write through it, in the same command or a later one, reaches the settings, and the
    command is judged before the link is there. A settings file named below a word the command does not spell, after
    a `..` (`${T}/../settings.json`), is refused: the folder it comes to is not told."""
    linked: tuple[Path, ...] = ()
    unplaced: tuple[str, ...] = ()
    if tool in WRITES:
        written, removed = [args.get("file_path") or args.get("notebook_path") or ""], []
    elif tool == "Bash":
        command = args.get("command", "")
        paths, linked, unplaced = named_with_links(command, cwd, distribution_code=False)
        written, removed = [str(path) for path in paths[0]], [str(path) for path in paths[1]]
        if why := distribution_refusal(command, cwd, written):
            return why
    else:
        return None
    if path := next((path for path in written if path and holds_claude_settings(path, cwd)), None):
        return f"area-guard: an agent does not write {path}: {nested_claude.SETTINGS_WHY}"
    if path := next((path for path in removed if path and holds_claude_settings(path, cwd, folder=True)), None):
        return f"area-guard: an agent does not remove or move {path}: {nested_claude.REMOVAL_WHY}"
    if path := next((path for path in linked if holds_claude_settings(str(path), cwd, folder=True)), None):
        return f"area-guard: an agent does not make a link to {path}: {nested_claude.LINK_WHY}"
    if name := next(iter(unplaced), None):
        return f"area-guard: an agent does not write or remove {name}: {nested_claude.UNPLACED_WHY}"
    return None


#: What linked_reach says of a place a password, a key or a token is kept in.
LINKED_SIGN_IN = "a file that keeps a password, a key or a token"


def linked_reach(target: Path, transcript: str | None, marks: set[str], owner: bool) -> str | None:
    """What a link to `target` would let a later write reach that the agent may not write, or None: `target` is such
    a place, lies in one, or is a folder over one, as far up as the root. A write names the place below the link,
    which is not there to follow while the command is judged (`for …; do cp x l/areas.txt; ln -s <folder> l; done`).
    `owner`: the session writes the guard's settings and a service's sign-in, so a link to those passes."""
    if (what := kept(target, transcript, marks)) and not (owner and what[1].startswith(SETTINGS_WHY)):
        return what[0]
    if holds_transcripts(target, ABOVE_HOME):
        return "the transcripts of sessions"
    home = real(Path.home())
    signs_in = credentials.OWN_HOME_FILES if owner else credentials.HOME_FILES
    if credentials.credential_file(target, home, own=owner) \
            or any(holds(target, home.joinpath(*itertools.takewhile(lambda part: "*" not in part, each.split("/"))))
                   for each in signs_in):
        return LINKED_SIGN_IN
    run_from = [*installed_hooks(), real(STATE), real(guard_places.word_tables_folder())]
    # a tier's boundary.txt is kept by where it lies, there or not: a tier, or a folder that holds tiers
    agents = guard_places.agents_folder()
    if not owner and agents is not None and holds_below(real(agents), target) and (
            target.name == "tiers" or (target / "tiers").is_dir()
            or boundary_keys.boundary_file(target / "boundary.txt") is not None):
        return "a folder of tiers, where a boundary lies"
    if any(holds(place, target) for place in run_from):
        return "a place the guard runs from"
    table, moves = guard_places.tab_bindings(), guard_places.tier_moves()
    over = [*run_from, *deployed_clones(str(Path.home())), *(real(file) for file in (table, moves) if file),
            *(() if owner else (real(CONFIG), *(file for file, _, _ in boundary_keys._listed())))]
    if any(holds(target, place) for place in over) or (not owner and holds_openings(target)):
        return "a place the guard keeps"
    return None


def kept_link_refusal(command: str, cwd: str, transcript: str | None, marks: set[str]) -> str | None:
    """Why a command that makes a link, or copies or moves one as a link, to what linked_reach names does not pass,
    or None. What one of the guard's own programs links as it runs is the guard at work (its bootstrap)."""
    linked = named_with_links(command, cwd, distribution_code=False)[1]
    if not linked:
        return None
    owner = owner_refusal() is None
    reached = [(path, what) for path in linked if (what := linked_reach(path, transcript, marks, owner))]
    if not reached:
        return None
    # read again without the guard's own programs, only where something was found
    by_line = named_with_links(command, cwd, deployed_code=False, distribution_code=False)[1]
    if found := next(((path, what) for path, what in reached if path in by_line), None):
        instead = "Hand the program that place by an environment variable or a setting" \
            if found[1] == LINKED_SIGN_IN else "Link the file or folder you need, not one that holds such a place"
        return (f"area-guard: an agent does not make a link to {found[0]}: it leads to {found[1]}, and a write "
                f"through the link is judged before the link is there, in this command or a later one. {instead}")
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


def forced_push_refusal(args: dict, cwd: str) -> str | None:
    """Why a command's forced push or deletion does not pass, or None. A push that forces its refs or deletes
    a branch (push_options) to a repository marked `order` is the operator's own to make by hand when it may
    rewrite or delete a default branch of that repository (force_push.touches_default): no tab, the guard's
    tab included, does. A forced push or a deletion of any other branch passes. The hook of git (pre-push,
    force_push.py) holds what the command line did not show."""
    held = [(url, form) for repo, url, form, branches in send_places(args.get("command", ""), cwd)[3]
            if forced_push_needs_order(url) and force_push.touches_default(branches, repo)]
    if not held:
        return None
    named = ", ".join(f"{form} to {url}" for url, form in held)
    return (f"area-guard: an agent does not push with {named}: it may rewrite or delete a default branch "
            f"(`main`, `master`, `develop`, the branch the remote's HEAD names) of a repository whose history is held "
            f"(`order` on its repo: line in destinations.txt): {OPERATORS_OWN}")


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

    `export-words`: write that table for each area, and for no area, into the folder of word tables
    (export_words), where a session a word list stopped is pointed to read it. Exit 0.

    `reach`: the areas a session of `GUARD_WORK_FOLDER` may read inside, one name per line in name
    order; nothing when no work folder is named. Exit 0.

    `may-read <path>...`: whether a session of `GUARD_WORK_FOLDER` may read each path, told by the
    area the path lies in. For a tool that walks folders the hook cannot tell from the call. A
    relative path resolves from the caller's working directory. Exit 0: every path may be read (also
    with the entry guard off, with no areas and with no work folder named). Exit 1: each refused
    path on a line of stderr, as the caller wrote it, so the caller can leave those out."""
    if argv[:1] == ["may-read"] and argv[1:]:
        if OFF.exists() or work_folder() is None:
            return 0
        areas = load_areas()
        readable = {None, EXEMPT, *reach(areas)}
        refused = [path for path in argv[1:] if area_of(real(path, os.getcwd()), areas) not in readable]
        for path in refused:
            print(path, file=sys.stderr)
        return 1 if refused else 0
    if argv[:1] == ["words"]:
        print(words_table(reach(load_areas())), end="")
        return 0
    if argv[:1] == ["export-words"]:
        written = export_words()
        print(f"area-guard: wrote {len(written)} word tables into {WORD_TABLES}")
        return 0
    if argv[:1] == ["reach"]:
        names = reach(load_areas()) or set()
        if names:
            print("\n".join(sorted(names)))
        return 0
    if len(argv) < 3 or argv[0] != "may-write" or not argv[1]:
        print("usage: area-guard.py may-write <session_id> <path>... | may-read <path>... | reach | words"
              " | export-words", file=sys.stderr)
        return 2
    if OFF.exists():
        return 0
    areas = load_areas()
    marks = set(load_state(argv[1])["areas"]) if areas else set()
    targets = [real(path, os.getcwd()) for path in argv[2:]]
    shut = [t for t in targets if closed_refusal("Write", {"file_path": str(t)}, os.getcwd())]
    for target in shut:
        print(f"area-guard: {target} is closed to every session: it is listed in {CLOSED}", file=sys.stderr)
    if shut:
        return 1
    if put := [why for t in targets if (why := no_put_refusal("Write", {"file_path": str(t)}, os.getcwd()))]:
        print("\n".join(put), file=sys.stderr)
        return 1
    if why := intake_refusal("Write", {"file_path": str(targets[0])}, os.getcwd()):
        print(why, file=sys.stderr)
        return 1
    # What the guard judges from, as an Edit of it is judged, with marks or none.
    kept_here = [(t, what) for t in targets if (what := kept(t, None, marks))]
    for target, (what, why) in kept_here:
        print(f"area-guard: an agent does not write {what}: {why}", file=sys.stderr)
    if not marks:
        return 1 if kept_here else 0
    targets = [t for t in targets if t not in {k for k, _ in kept_here}]
    targets = [t for t in targets if boundary_keys.boundary_file(t) is None]    # judged by their keys above
    refused = [t for t in targets if not may_write(t, marks, areas) and handoff_of(t) is None]
    for target in targets:
        if target not in refused and not may_write(target, marks, areas):
            print(f"area-guard: {target} is in a handoff folder: it may be written, and what is written "
                  f"there is scanned for copies of private documents of other areas", file=sys.stderr)
    for target in refused:
        print(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
              f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}"
              f"{openings_note(target, marks, areas)}", file=sys.stderr)
    return 1 if refused or kept_here else 0


class WordSettings(NamedTuple):
    """What the tables of which words may go where are built from, read once for every table a call writes."""

    named: dict[str, list[Path]]                # areas.txt's areas by name, as corpus-scan.py reads them
    machine: list[tuple[str, str, bool, tuple[str, ...]]]  # the machine's own destination lines
    lists: dict[str, list[str]]                 # each word list's patterns: master's and each area's
    enclosing: dict[str, set[str]]              # area -> the areas whose folders hold its folders


@functools.cache
def word_settings() -> WordSettings:
    """The word lists, the destination lines and the areas, as the tables read them."""
    spec = importlib.util.spec_from_file_location("send_scan", SEND_SCAN)
    send = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(send)
    corpus = corpus_module()
    named = corpus.load_areas(AREAS)
    every = send.rules()
    # rules() puts the lines each area keeps after the machine's own: a table takes again only those
    # of the areas it shows.
    kept_all = corpus.kept_destinations(named) if corpus.area_folders() else []
    folder = guard_places.words_folder()
    lists = {}
    if (master := guard_places.master_words()).is_file():
        lists[word_table.MASTER] = word_table.words_of(master.read_text(encoding="utf-8").splitlines())
    for name in named:
        if (path := folder / f"{name}.txt").is_file():
            lists[name] = word_table.words_of(path.read_text(encoding="utf-8").splitlines())
    names = sorted(set(named) - corpus.UNSCANNED)
    roots = {name: [real(root) for root in named[name]] for name in names}
    enclosing = {inner: {outer for outer in names if outer != inner and all(
        any(holds(o, r) for o in roots[outer]) for r in roots[inner])} for inner in names}
    return WordSettings(named, every[:len(every) - len(kept_all)], lists, enclosing)


def words_table(visible: set[str] | None) -> str:
    """The table of the words the machine's lists hold and where each may go (word_table), for a
    session that may read inside `visible` (None: every area): the lists, the destination lines and
    the area names of the others are left out. `area-guard.py words` and the word tables
    (export_words) both print it."""
    settings = word_settings()
    corpus = corpus_module()
    shown = {name: roots for name, roots in settings.named.items() if visible is None or name in visible}
    kept = corpus.kept_destinations(shown) if corpus.area_folders() else []
    destinations = [(pattern, where) for pattern, where, *_ in [*settings.machine, *kept]
                    if where in (word_table.OUTSIDE, word_table.BLOCK) or where in shown]
    lists = {name: words for name, words in settings.lists.items() if name == word_table.MASTER or name in shown}
    names = sorted(set(settings.named) - corpus.UNSCANNED)
    return word_table.table(lists, destinations, names, visible, settings.enclosing)


def table_reach(name: str, areas) -> set[str]:
    """The areas a session working anywhere inside the area `name` may read whatever folder it works
    in: those holding each folder of the area and those around them. What a work folder's own reads
    file names is left out, as a session elsewhere in the area does not read there."""
    roots = [root for area, root in areas if area == name]
    return set.intersection(*(area_roles.reach_from(root, areas, ()) for root in roots)) if roots else {name}


def export_words() -> list[Path]:
    """Write the word table of every area (`<area>.txt`, what a session inside it may read) and of no
    area (`_none.txt`) into WORD_TABLES, and remove the tables of areas that are gone; the tables written."""
    areas = load_areas()
    WORD_TABLES.mkdir(parents=True, exist_ok=True)
    written = []
    for name in sorted({area for area, _ in areas} - {EXEMPT, NO_AREA}):
        written.append(save_table(WORD_TABLES / f"{name}.txt", words_table(table_reach(name, areas))))
    written.append(save_table(WORD_TABLES / f"{words_file.NONE}.txt", words_table(set())))
    for old in WORD_TABLES.glob("*.txt"):
        if old not in written:
            old.unlink()
    return written


def save_table(path: Path, text: str) -> Path:
    """Write one table whole: a reader never meets half of it."""
    partial = path.with_name(f".{path.name}.{os.getpid()}")
    partial.write_text(text, encoding="utf-8")
    os.replace(partial, path)
    return path


def words_hint() -> str:
    """The line a word-list refusal ends with (words_file.hint), for the area the session works in."""
    try:
        named = corpus_module().load_areas(AREAS)
    except Exception:  # noqa: BLE001 — areas that cannot be read place no session; the line names the folder
        named = None
    return words_file.hint(named)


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
        child, tool, args, calls_handed(command),
        is_parent=lambda to: parent_session is not None and parent_session in peers.receivers(to),
        is_own=lambda to: peers.subagent(to, transcript))


def work_folder() -> Path | None:
    folder = session_folder.folder()
    return real(folder) if folder else None


def guard_tab_reads_files(tool: str, args: dict, cwd: str) -> list[Path]:
    """The reads files (READS_FILE, in any case) that a call of the guard's own tab opens with a Read or names as a
    place it writes (a redirection, `tee`, a copy to that name); none for any other session. The file holds the
    names of areas, a setting of the guard like `boundary.txt`, not text of the area it lies in, so the call does
    not read inside that area by it. What else the call names counts as it always did. The tab's own file is
    refused where a write is judged (the folder's session does not widen what it reads)."""
    if owner_refusal() is not None:
        return []
    if tool == "Read":
        found = [real(args["file_path"], cwd)] if args.get("file_path") else []
    elif tool == "Bash" and READS_FILE.casefold() in args.get("command", "").casefold():
        command = args.get("command", "")
        found = write_targets(command, cwd)
    else:
        return []
    return [path for path in found if path.name.casefold() == READS_FILE.casefold()]


def without_files(places: list[Path], files: list[Path]) -> list[Path]:
    """`places` but for the files in `files` (one file under two spellings counts as one)."""
    return [place for place in places if not any(same_file(real(place), file) for file in files)]


def reach(areas) -> set[str] | None:
    """The areas this session may read inside, or None when no work folder is named."""
    home = work_folder()
    if home is None:
        return None
    return area_roles.reach_from(home, areas, work_reads.named(home))


def ask_whom(wanted: set[str], areas, marks: set[str], at: set[Path] | None = None) -> str:
    """Whom to ask for what this session may not do inside `wanted`: the roles (`roles.txt`) this
    session may see whose folder reaches all of it, each with the command that asks it; a session
    that works there, when no role does. With `at`, the roles kept for exactly those folders instead,
    and "" when there is none."""
    try:
        corpus = corpus_module()
        named_areas = corpus.load_areas(AREAS)
        roles = corpus.kept_roles(named_areas)
        outward = corpus.outward_roles(named_areas)
    except Exception:  # noqa: BLE001 — a broken checkout names no role; the refusal stands as it is
        return "Ask a session that works there" if at is None else ""
    seen = (reach(areas) or set()) | marks
    shown = area_roles.visible(roles, seen, lambda name, owner: corpus.within(name, owner, named_areas), outward)
    if at is None:
        names = area_roles.asked(shown, wanted,
                                 lambda folder: area_roles.reach_from(folder, areas, work_reads.named(folder)))
    else:
        names = list(dict.fromkeys(name for name, folder, _ in shown if folder in at))
    if not names:
        return "Ask a session that works there" if at is None else ""
    return "Ask " + " or ".join(f"the tab of {n} (`tabs send {n} <a file with what to do>`)" for n in names)


def written_ticket_place(tool: str, args: dict, cwd: str, written: str, areas) -> Path | None:
    """The folder of tickets this call writes into or removes from, or None. Only the client's backend
    writes a ticket: a file an agent could write there could carry the operator's answer, which only
    the client may put in."""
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


def hand_write_guard(marks: set[str], areas, session: str) -> hand_writes.Guard:
    """What hand_writes asks of the guard for this session."""
    import left_outside   # only a machine whose hand writes are told keeps that record
    home = work_folder()
    return hand_writes.Guard(
        working_in=areas_holding(home, areas) - {EXEMPT} if home is not None else frozenset(),
        may_write=lambda place: may_write(place, marks, areas),
        may_remove=lambda place: may_remove(place, marks, areas),
        held_to_intake=lambda place: held_to_intake(place, marks, areas) is not None,
        shut=lambda place: bool(shutting_marks(place, marks, areas)),
        put_there=lambda place: left_outside.own(place, session))


def hand_write_refusal(write: hand_writes.Write, marks: set[str], areas, guard: hand_writes.Guard) -> str | None:
    """What refuses this one write of a session with marks while hand writes are told, or None."""
    if not (why := hand_writes.why_stopped(write, marks, areas, guard)):
        return None
    takes = write.kind in hand_writes.TAKING_AWAY
    return (f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
            f"{'write or remove' if takes else 'write'} {write.path}{why} (areas: {AREAS}). Do it in another session"
            + ("" if takes else handoff_unset_note() + openings_note(write.path, marks, areas)))


def hand_command_refusal(command: str, cwd: str, marks: set[str], areas, session: str, boundaries: list[Path],
                         written: list[Path], removed: list[Path], may_take: list[Path]) -> str | None:
    """hand_write_refusal for the places a Bash command writes (`written`) and takes away (`removed`);
    `may_take` are those of `written` that code whose removals are not read may take away. A write
    into a handoff folder that the session may not otherwise write is refused as ever: what goes in there is
    scanned first, which only a file tool's write can be."""
    guard = hand_write_guard(marks, areas, session)
    sure = set(named(command, cwd, certain=True)[0])
    unread = {*may_take, *may_take_away(command, cwd)}
    for target in distinct(written):
        if target in boundaries:       # its key let it through, as a setting's does
            continue
        if handoff_of(target) and not may_write(target, marks, areas):
            why = (f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                   f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}")
        else:
            # A copy into a folder that is there goes over the file of the same name in it, and a name that holds
            # a value the line does not show may be that of any file there.
            there = path_checks.exists(target, untold=True) or UNKNOWN.search(str(target))
            kind = hand_writes.OVERWRITE if there else hand_writes.WRITE
            why = hand_write_refusal(
                hand_writes.Write(target, kind, target in sure, target in unread), marks, areas, guard)
        if why:
            return why + placed(session, "writes", command, cwd, target, marks)
    kind = hand_writes.TRASH if TRASHES.search(command) else hand_writes.REMOVE
    for target in distinct(removed):
        if target not in boundaries and (why := hand_write_refusal(
                hand_writes.Write(target, kind, False), marks, areas, guard)):
            return why + placed(session, "removes", command, cwd, target)
    return None


#: The programs that only take a file away: a command that is one of them reads nothing of what it names.
TAKES_AWAY = frozenset({"rm", "unlink", "shred", "trash"})


def named_to_read(command: str, cwd: str) -> tuple[Path, ...]:
    """The files a command names to read what they hold, in an area or not. None for one that only asks about
    them (path_only), lists them or takes them away, nor for the guard's own left_outside.py asked about them."""
    if path_only(command) or lists_only_names(command):
        return ()
    try:
        words = [] if JOINS.search(command) else shlex.split(spell_home(command))
    except ValueError:
        words = []
    if words[:1] and words[0] in TAKES_AWAY:
        return ()
    if len(words) > 2 and words[0] in ("python", "python3") and words[2] in ("--check", "--clear") \
            and same_file(real(words[1], cwd), real(Path(__file__).with_name("left_outside.py"))):
        return ()
    return named_paths(command, cwd)


#: A call that may take something out of this machine or hand it on, told from its words alone; the send check's
#: own reading (outgoing.sends) is asked too. Of `tabs deck`, the words that only show what is kept hand nothing on.
#: The `tabs` commands that carry no more than the words of the line and the files those name. Options may stand
#: between `tabs` and its word, as between git and its subcommand.
TABS_CARRIES = re.compile(r"\btabs\b[^|;&]*?\s(?:send|report|new)\b"
                          r"|\btabs\b[^|;&]*?\sdeck\s+"
                          r"(?!(?:mine|show|list|review|record|totals|books|proposals|outlook)\b)")
#: With a commit, which takes nothing out by itself (git's own hook waits for what it holds): what a call hands on
#: by the files its words name.
HANDS_ON_BY_NAME = re.compile(rf"\bgit\b[^|;&]*?\scommit\b|{TABS_CARRIES.pattern}")
HANDS_ON_OTHERWISE = re.compile(r"\bgit\b[^|;&]*?\spush\b|\bhand-over\.sh\b"
                                r"|\btabs\b(?:(?!\sdeck\b)[^|;&])*?\sask\b")
HANDS_ON = re.compile(f"{HANDS_ON_BY_NAME.pattern}|{HANDS_ON_OTHERWISE.pattern}")


def takes_out(tool: str, args: dict, cwd: str, tabs: dict, hands_on: re.Pattern = HANDS_ON) -> bool:
    """Whether the call sends, commits, pushes or hands on. One that cannot be read counts. `hands_on`: the words
    that tell it."""
    if tool == "Bash" and hands_on.search(args.get("command", "")):
        return True
    try:
        return bool(outgoing_module().sends(tool, args, cwd, SEND_SCAN, tabs))
    except Exception:  # noqa: BLE001 -- the send check says why; the looks are finished first either way
        return True


#: Of the programs that only read (read_only), those whose redirections write what their words name, where no pipe
#: feeds them.
WRITES_NAMED = frozenset({"cat", "echo", "printf", "head", "tail"})


def filled_in(word) -> bool:
    """Whether the shell makes something else of a word as it runs (a variable, a substitution, a pattern)."""
    return bool(word.expands or word.globs or re.match(r"~[^/]", word.bare)
                or ("{" in word.bare and ("," in word.bare or ".." in word.bare)))


def writes_by_words(words: list[str], writes: bool, fed: bool) -> bool:
    """Whether one command of a line with a `tabs` command writes and hands on only what its words name: `writes`
    says it redirects into a file, `fed` that a pipe feeds it. Every program that runs something of its own, or is
    not known to only read, is one that does not."""
    import read_only   # loaded where it is used: only a send with a look waiting is asked
    program, rest = words[0], words[1:]
    if program == "tabs":
        # one fed by a pipe may take a file's text from it (`@/dev/stdin`), and an option before its word is not read
        return not fed and bool(rest) and not rest[0].startswith("-")
    if program == "git" and rest[:1] in (["add"], ["commit"]):
        return not writes
    # whether a command only reads is read_only's to say: an option may make one write or run a program
    if program != "printf" and not read_only.command_reads([read_only.Word(word, False) for word in words]):
        return False
    return not writes or (program in WRITES_NAMED and not fed)


def cds_followed(commands: list[list[str]], ends: list[str], tokens: list[tuple]) -> bool:
    """Whether each `cd` of a line surely moves the shell that runs what follows it: the `cd`s lead the line, each as
    `cd <folder>` ended by `&&`, `;` or a line break (`ends`, one for each command), the list they begin is not sent
    to the background, and no parenthesis stands on the line. Any other may run in another shell, or not at all."""
    moves = [at for at, words in enumerate(commands) if words[0] == "cd"]
    if not moves:
        return True
    if moves != list(range(len(moves))) or ("control", "(") in tokens or ("control", ")") in tokens \
            or next((end for end in ends if end in (";", "&")), ";") == "&":
        return False
    for at in moves:
        if len(commands[at]) != 2 or commands[at][1].startswith("-") or ends[at] not in ("&&", ";") \
                or os.environ.get("CDPATH") and not commands[at][1].startswith(("/", ".")):
            return False
    return True


def commands_told(command: str) -> list[list[str]] | None:
    """The words of each command of a line, or None where the line may write or hand on a file no word of it names:
    the shell fills part of it in as it runs, a command of it is not one writes_by_words knows, or a `cd` of it may
    not move the shell that runs what follows (cds_followed). A line that cannot be read counts."""
    try:
        tokens = shell_tokens(command)
    except ValueError:
        return None
    commands, ends, words, writes, fed, redirect = [], [], [], False, False, ""
    for token in (*tokens, ("break",)):
        kind = token[0]
        if kind == "inner":
            return None
        if kind == "heredoc":
            if token[1][0] is None or token[1][0].expands:
                return None
            redirect = ""
        elif kind == "redirect":
            redirect = token[1]
        elif kind == "word":
            if filled_in(token[1]):
                return None
            if redirect in SHELL_WRITES:
                writes = writes or token[1] != "/dev/null"
            elif not redirect:
                words.append(str(token[1]))
            redirect = ""
        elif words or writes:
            if not words or not writes_by_words(words, writes, fed):
                return None
            commands.append(words)
            ends.append(token[1] if kind == "control" else ";")
            words, writes, fed = [], False, kind == "control" and token[1] in ("|", "|&")
        elif kind == "control":     # a line break after a `|` leaves what follows fed
            fed = token[1] in ("|", "|&")
    return commands if cds_followed(commands, ends, tokens) else None


def carried_by_name(command: str, cwd: str) -> list[Path] | None:
    """The files a line that hands on only by name (HANDS_ON_BY_NAME) may carry, or None where its words may not
    tell them all. git's own hook looks again at what a commit holds; a `tabs` command has no such second wait, so
    a line with one is told only where every command of it writes what its words tell (commands_told), each file it
    sends is there or written by the line, and it names no folder but those it moves into."""
    found = [real(place, cwd) for place in named_to_read(command, cwd)]
    if not TABS_CARRIES.search(command):
        return found
    if (commands := commands_told(command)) is None:
        return None
    folder, moved, sent, values = real(cwd), [], [], []
    for words in commands:
        if len(words) == 2 and words[0] == "cd":
            folder = real(words[1], str(folder))
            moved.append(folder)
        elif words[0] == "tabs":
            if words[1] in ("send", "report", "new"):
                sent.append(os.path.basename(words[3]) if len(words) > 3 else "")
            # a value that starts with `@` is a file, however its name is spelled
            values += [word[1:] for word in words if word.startswith("@")]
    found += [path for value in values for at in (real(cwd), *moved) if (path := real(value, str(at))).is_file()]
    told = {path.name for path in (*found, *named(command, cwd)[0])}
    if any(name not in told for name in sent) or any(path.is_dir() and path not in moved for path in found):
        return None
    return [path for path in found if path not in moved]


def earlier_looks_refusal(tool: str, args: dict, cwd: str, areas, marks: set[str], session: str,
                          *, tabs: dict) -> tuple[str | None, bool]:
    """(why this call is not to run yet, or None; whether it waited): the checks and looks after earlier calls are
    made apart from the tab, and a call that may depend on them waits for them (after_settle)."""
    if not after_queue.any_waiting():
        return None, False
    sends = functools.cache(lambda: takes_out(tool, args, cwd, tabs))

    def places() -> list[Path]:
        if tool in READS:
            found = read_places(tool, args, cwd, areas)
        else:
            found = named_to_read(args.get("command", ""), cwd) if tool == "Bash" else []
        written = args.get("file_path") or args.get("notebook_path")
        return [real(place, cwd) for place in (*found, *([written] if written else []), *([cwd] if sends() else []))]

    def carried() -> list[Path] | None:
        if tool in outgoing_module().WEB_LOOKUPS:       # all it sends is in the call: no file goes with it
            return []
        command = args.get("command", "") if tool == "Bash" else ""
        if not HANDS_ON_BY_NAME.search(command) or takes_out(tool, args, cwd, tabs, HANDS_ON_OTHERWISE):
            return None
        return carried_by_name(command, cwd)

    def clear(files: list[Path], sheets: list[dict], deadline: float) -> bool:
        import carried_check   # loaded where it is used: only a send of files with a look of its own waiting asks
        command = args.get("command", "")
        return carried_check.passes(files, session, sheets, cwd=cwd, deadline=deadline,
                                    told=lambda: (commands_told(command), named(command, cwd)[0]),
                                    marks=lambda: marks | set(load_state(session)["areas"]))

    return after_settle.before(session, reading=tool in READS, takes_out=sends, places=places, carried=carried,
                               marks=marks, clear=clear)


def left_file_refusal(tool: str, args: dict, cwd: str, places: list[Path], marks: set[str],
                      session: str) -> str | None:
    """Why a call that names a file may not read it, or None: the record of files left where they do not belong
    (left_outside) lists it, another session left it there, and this one has not read every boundary that one
    had. `places` are those the call reads that the areas are asked about."""
    import left_outside
    if left_outside.empty():
        return None
    if tool == "Bash":      # a file outside every boundary is none of `places`: it is only named
        places = [*places, *named_to_read(args.get("command", ""), cwd)]
    for place in places:
        path = real(place)
        entry = left_outside.entry(path)
        if entry is not None and not set(entry["marks"]) <= marks and not left_outside.own(path, session):
            return (f"area-guard: {path} was put there by a tab that read another boundary, so it is not read "
                    f"until it is fixed. The tab that put it there is to {left_outside.remedy(entry)} "
                    f"(a wrong entry is taken off by the guard's tab: `left_outside.py --clear {path}`)")
    return None


def told_outside(place: Path, marks: set[str], areas) -> bool:
    """Whether the check after a call (hand_after) looks at a folder the line spells for a session with these marks:
    another boundary's. It is asked before every such call, so it asks git nothing."""
    return area_of(place, areas) != EXEMPT and held_beyond(place, marks, areas)


def written_places(tool: str, args: dict, cwd: str, argument_writes: list[Path]) -> list[tuple[Path | None, bool]]:
    """(place, whether everything under it is looked at) for what a file tool or a command writes, for the check
    after the call (hand_after); (None, True) stands for a place the call does not say."""
    if tool in WRITES:
        return [(real(args.get("file_path") or args.get("notebook_path") or "", cwd), False)]
    command = args.get("command", "")
    # Asked of every command, not only of one whose imports are told ahead: a script may name its Python file under a
    # folder it works out as it runs, which only this reading follows.
    written = named_with_folders(command, cwd, after_look=True)[0]
    targets = distinct([*written, *argument_writes])
    said = [target for target in targets if not UNKNOWN.search(str(target))]
    places: list[tuple[Path | None, bool]] = [
        (target, not path_checks.is_file(target, untold=False)) for target in said]
    if len(said) < len(targets) or code_run(command, cwd)[1]:
        places.append((None, True))
    # What Python writes at a path it composes and `said` does not hold (a script on the disk, a path made more than one
    # way) is looked at after the call. All below a place is read where nothing stands there yet.
    for path, here, _, _ in composed_paths(command, cwd, writes=True, launched=True, handed=True):
        target = real(path, here)
        if target not in said:
            places.append((target, not path_checks.exists(target, untold=False)))
    return without_unmakeable(joined_places(list(dict.fromkeys(places)), command, cwd), command, cwd)


#: The programs that run what follows as another user, who may make a folder right under `/`.
ELEVATING = frozenset({"sudo", "doas", "su", "run0", "pkexec"})
#: A word of a command line that names `/` itself, alone, as the value of an option or a variable (`-C/`,
#: `--directory=/`, `of=/`, `D=/`) or as the default of one (`${D:-/}`).
ROOT_WORD = re.compile(r"(?:--?[\w-]*=?|\w+=)?(?:\$\{\w+:?[-=])*/+(?:\./*)*\}*")
#: A string as code of any language writes it, its quotes or backticks around it.
CODE_STRING = re.compile(r"""(["'`])((?:\\.|(?!\1)[^\\])*)\1""", re.DOTALL)
#: The words that begin a command line and are no row of the program table.
SHELL_MOVES = frozenset({"cd", "pushd", "dd"})
#: In code of any language, a program that runs what follows as another user, wherever a string of it holds one.
ELEVATING_IN_CODE = re.compile(r"(?<![\w.-])(?:sudo|doas|pkexec)(?![\w.-])|with administrator privileges")


def lines_run(command: str, cwd: str, depth: int = 0) -> Iterator[tuple[str, str]]:
    """(the line, the folder) for a command line and for each shell script it runs, one inside another, their comment
    lines left out."""
    yield command, cwd
    for program, code, here in ran_scripts(command, cwd) if depth < NESTED else []:
        if SHELL_CODE.fullmatch(program):
            lines = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith("#"))
            yield from lines_run(lines, here, depth + 1)


def words_of_lines(command: str, cwd: str) -> Iterator[tuple[str, str]]:
    """(the word, the folder) for each word and redirect target of a command line and of the lines it hands to a
    shell."""
    for line, _ in lines_handed_to_shells(command):
        for words, redirects, _, _ in read_steps(split_heredocs(line)[0], written=line):
            yield from ((word, cwd) for word in (*words, *(target for _, target in redirects)))


def string_names_root(code: str) -> bool:
    """Whether a string of code is a command line that hands `/` to a program: its first word is a program the guard
    knows (or moves the shell), and `/` stands among that program's words. A string that only holds the sign (a
    division, a label, a pattern) begins with no program."""
    for _, literal in CODE_STRING.findall(code):
        if "/" not in literal:
            continue
        line = re.sub(r"\\(.)", r"\1", literal)
        for handed, _ in lines_handed_to_shells(line):
            for words, _, _, _ in read_steps(split_heredocs(handed)[0], written=handed):
                rest = program_words(words)[0]
                name = os.path.basename(rest[0]) if rest else ""
                if (name in SHELL_MOVES or registry.row(name) is not None) and any(map(ROOT_WORD.fullmatch, rest[1:])):
                    return True
    return False


def root_reached(command: str, cwd: str) -> tuple[bool, bool]:
    """(whether the command may run something as another user, whether it names `/` itself as a place): by the words
    of the command, of its shell scripts and of the command lines the Python code they hand on runs, by the strings
    of another language's code that are command lines (string_names_root), and by what Python writes
    (composed_paths). A `/` that stands in code only as a string (a text split or matched by it) is no place."""
    elevated = into = False
    words: list[tuple[str, str]] = []
    for line, there in lines_run(command, cwd):
        words += words_of_lines(line, there)
        for program, code, here in handed_code(line, there):
            elevated = elevated or bool(ELEVATING_IN_CODE.search(code))
            if calls.language_of(program) == "python":
                for run in code_writes.python.commands_run(code):
                    words += words_of_lines(run, here)
            else:
                into = into or string_names_root(code)
    for word, here in words:
        elevated = elevated or os.path.basename(word) in ELEVATING
        into = into or bool(ROOT_WORD.fullmatch(word)) or ".." in word and str(real(word, here)) == os.sep
    into = into or any(str(real(path, here)) == os.sep
                       for path, here, _, _ in composed_paths(command, cwd, writes=True, launched=True, handed=True))
    return elevated, into


def without_unmakeable(places: list[tuple[Path | None, bool]], command: str,
                       cwd: str) -> list[tuple[Path | None, bool]]:
    """`places` without those that only a string misread as a path gives, which a look after the call would walk
    `/` itself for: a path nothing on the way to which is there but `/`, where this user cannot write `/` and the
    command runs nothing as another one, so nothing can have made it; and `/`, where nothing of the command names it
    as a place (root_reached)."""
    if os.access(os.sep, os.W_OK):
        return places
    doubted = {place for place, _ in places
               if place is not None and (str(place) == os.sep or only_below_root(place) and not os.path.lexists(place))}
    if not doubted:
        return places
    elevated, into = root_reached(command, cwd)
    return [(place, deep) for place, deep in places
            if place not in doubted or elevated or into and str(place) == os.sep]


def only_below_root(place: Path) -> bool:
    """Whether nothing on the way to `place` is there but `/`."""
    there = next((each for each in (place, *place.parents) if os.path.lexists(each)), None)
    return there is None or there == Path(there.anchor)


def joined_places(places: list[tuple[Path | None, bool]], command: str, cwd: str) -> list[tuple[Path | None, bool]]:
    """`places` with each one read off a string that Python adds to a word it is handed (`root + "/name"`,
    handed_joins) given beside it the path the code composes of the two, or a place not said (None) where the line
    does not tell the word. The string's own place is taken away only where a look there would walk `/` itself
    (`only_below_root`): anywhere else another part of the command may write at that very place. It stays too where
    the line or its code also spells it by itself, and where the guard cannot compose the sum."""
    added: dict[Path, list[Path | None]] = {}
    alone: set[Path] = set()                # what the code composes without the words
    rests: list[tuple[str, str]] = []       # (code without those strings, the folder it runs in)
    line = command
    # a module the code imports reads the words of the script that imports it, which are not listed with it
    imported = {path for found in python_imports_of(command, cwd) for path, _ in found.files}
    for code, words, here, read_from in python_runs(command, cwd):
        line = line.replace(code, "")
        if "+" not in code or "argv" not in code and "argparse" not in code \
                or not words and read_from is not None and read_from[0] in imported:
            rests.append((code, here))
            continue
        import handed_joins   # only code that may add onto its words asks for it
        file = str(read_from[0]) if read_from is not None and read_from[1] == code else None
        opened, untold = with_handed_words(code, words, command, ungiven=handed_joins.UNGIVEN)
        # a glob, a brace or the `{}` of `find -exec` that names nothing there is filled by the shell or `find`
        untold += tuple(word for word in words
                        if (GLOB.search(word) or "{" in word) and not os.path.lexists(from_folder(word, here)))
        found, rest = handed_joins.joins(code, opened, file, (*untold, handed_joins.UNGIVEN_MARK))
        rests.append((rest, here))
        for each in found:
            # as for what the code composes (opened_paths), a folder that holds the home folder is none it means
            wholes = [None if whole is None else real(whole, here) for whole in each.wholes
                      if whole is None or not holds(real(whole, here), Path.home())]
            alone.update(real(whole, here) for whole in each.alone)
            for path in code_paths(each.added, here, relative=False) if wholes else ():
                added.setdefault(real(path, here), []).extend(wholes)
    if not added:
        return places
    spelled = alone | {real(path, here) for rest, here in [*rests, (line, cwd)]
                       for path in code_paths(rest, here, relative=False)}
    spelled.update(real(path, here)
                   for path, here, _, _ in composed_paths(command, cwd, writes=True, launched=True))
    kept: list[tuple[Path | None, bool]] = []
    for place, deep in places:
        if place not in added or place in spelled or not only_below_root(place):
            kept.append((place, deep))
        kept += [(None, True) if whole is None else (whole, not path_checks.is_file(whole, untold=False))
                 for whole in added.get(place, ())]
    return list(dict.fromkeys(kept))


def into_handoff(tool: str, args: dict, cwd: str, written: str) -> bool:
    """Whether a call writes into a handoff folder of the session."""
    targets = [Path(written)] if tool in WRITES else \
        write_targets(args.get("command", ""), cwd) if tool == "Bash" else []
    return any(map(handoff_of, targets))


#: What a refusal of this call ends with (refusal_hints), filled by main.
HINTS: list[str] = []


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": " ".join([reason, *HINTS])}}, ensure_ascii=False))


def hint_to_wrap(command: str, refused: Callable[[str], object]) -> None:
    """End the refusal of a command with how to wrap its substitutions, where that ends what `refused` judges and no
    word of the command may run text."""
    if not MAY_RUN_TEXT.search(command):
        HINTS.extend(refusal_hints.for_unquoted_substitution(command, refused))


def placed(session: str, stop: str, command: str, cwd: str, *about: object) -> str:
    """The `(from <file>:<line>: <text>)` a refusal already decided ends with: where the code or the command line
    met it (hit_places), or "". Nothing that goes wrong here may take the refusal away."""
    try:
        import hit_places   # only a refused call loads it
        return hit_places.note(globals(), session, stop, command, cwd, *about)
    except BaseException:  # noqa: BLE001 — a search that breaks, or runs out of time, leaves the refusal as it is
        return ""


def replace_input(arguments: dict) -> None:
    """Let the call run with `arguments` as its input. No permissionDecision: the guard narrows a call
    and approves none."""
    # Escaped to ASCII: an answer that cannot be written out would let the call run as it was.
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": arguments}}))


#: The send gate, and the words it stands behind in a line: a path with any other character is not put into one.
SEND_GATE = Path(__file__).resolve().with_name("send_gate.py")
PLAIN_WORD = re.compile(r"[\w@%+=:,./-]+", re.ASCII)
#: The gate typed by hand: it judges for the session its ticket names, which a call does not choose.
RUNS_SEND_GATE = re.compile(r"(?:^|[\s;&|(])(?:\S*python[\d.]*\s+(?:-\S+\s+)*)?[\"']?[^\s\"';&|]*send_gate\.py[\"']?\s+[^\s;&|]*send-gate/")


def put_behind_gate(arguments: dict, session: str, call: str | None, *, scripts: bool, input_unread: bool,
                    caught: bool = False) -> None:
    """Let a command run with the send gate ahead of each send whose words are only known then (send_gate.py), and
    of each script that makes one."""
    import gate_after
    import gated_words
    import send_tickets
    try:
        ticket = send_tickets.leave(session)
        gate_after.leave(session, call, ticket)
        ahead = (sys.executable, "-I", str(SEND_GATE), str(ticket))
        functions = send_tickets.functions(ticket, [*ahead, gated_words.CAUGHT], keeps=False) if caught else None
    except OSError as error:
        ahead, functions, why = (), None, f" ({type(error).__name__})"
    else:
        why = ""
    unread = (gated_words.INPUT_UNREAD,) if input_unread else ()
    if not (ahead and all(map(PLAIN_WORD.fullmatch, ahead))):
        line = None
    elif caught:
        line = f". {functions}; export BASH_ENV={functions}; {arguments['command']}"
    else:
        line = gated_words.placed(arguments["command"], ahead, scripts=scripts, unread=unread)
    if line is None and caught:
        deny(f"outgoing: not run: this line names ssh, scp, sftp or rsync and hands code on to another shell, so the functions "
             f"of the send gate go at its head, and the guard could not put them there{why}. Nothing of the line ran. "
             f"Tell the guard's tab with the command")
        return
    if line is None:
        deny(f"outgoing: not sent: what goes is only known when the command runs, and the send gate cannot be put "
             f"into it here{why}. Write the values out in the command")
        return
    replace_input({**arguments, "command": line})


#: What a refusal says of path_checks.Unjudged. No path is named: it may carry the name of an area.
UNJUDGED = ("area-guard: this call names a place the file system cannot answer for (a name too long, or a "
            "folder that may not be looked into), so where it writes cannot be told: name a place that can be read")


def sends_apart(command: str, cwd: str) -> bool:
    """Whether a commit, a push or a gh send of the command goes from another place as CDPATH is read than
    without it: which of the two the shell takes is not for the guard to settle."""
    def read() -> tuple:
        # Every reading the module keeps may hold a folder the other way of reading gave.
        for kept in list(globals().values()):
            if callable(kept):      # what keeps a reading is a function; a part not loaded yet is left so
                getattr(kept, "cache_clear", lambda: None)()
        return send_places(command, cwd)[:2]

    send_places(command, cwd)
    if not cdpath.took():
        return False
    taken = read()
    with cdpath.without():
        plain = read()
    read()
    return taken != plain


#: The event of the call being judged, once main has read it.
JUDGED: list[dict] = []


#: How many objects are made between two looks of the garbage collector while a call is judged: at Python's 2000 it
#: looked some 80 times on a long line. What is left in a cycle is still taken back, fifty times more seldom.
COLLECT_EVERY = 100_000


def sparing_the_collector(judge: Callable[[], int]) -> Callable[[], int]:
    """`judge`, with the garbage collector looking seldom while it runs (COLLECT_EVERY), and with what it made set
    aside from the collector as it returns. The process ends after one judgement, and Python looks through every
    object once more as it ends: tens of milliseconds after a long line, for nothing, as files are closed and what is
    printed is written out without that look."""
    @functools.wraps(judge)
    def sparing() -> int:
        gc.set_threshold(COLLECT_EVERY)
        try:
            return judge()
        finally:
            gc.freeze()
    return sparing


def noting_start(judge: Callable[[], int]) -> Callable[[], int]:
    """`judge`, with the start of the call it judged kept as it returns (settings_watch.started): the call runs from
    then on. A refused call runs nothing and its record is taken away with the old ones."""
    @functools.wraps(judge)
    def noting() -> int:
        status = judge()
        if JUDGED:
            settings_watch.started(JUDGED.pop())
        return status
    return noting


def judged_again_too(variable: str, asks: Callable[[], bool]) -> Callable[[Callable[[], int]], Callable[[], int]]:
    """A `judge` with a call it let pass, and for which `asks` says so, judged once more in a process of its own with
    `variable` set, which reads it the other way: what that judgement refuses is refused. Read so for CDPATH
    (cdpath.OFF: as without it) and for the words a shell hands another (escaped_dollars.AGAIN)."""
    def wrapped(judge: Callable[[], int]) -> Callable[[], int]:
        @functools.wraps(judge)
        def both() -> int:
            if len(sys.argv) > 1 or os.environ.get(variable):
                return judge()
            call = sys.stdin.read()
            sys.stdin = io.StringIO(call)
            printed = io.StringIO()
            try:
                with contextlib.redirect_stdout(printed):
                    status = judge()
            except BaseException:
                sys.stdout.write(printed.getvalue())    # what was already refused stands
                raise
            answer = printed.getvalue()
            if status == 0 and asks() and '"deny"' not in answer:
                import subprocess   # only a call that asks for it is judged again
                other = subprocess.run([sys.executable, str(Path(__file__).resolve())], input=call, text=True,
                                       capture_output=True, env={**os.environ, variable: "1"}, check=True)
                if '"deny"' in other.stdout:
                    answer = other.stdout
            sys.stdout.write(answer)
            return status
        return both
    return wrapped


def forgetting_answers(judge: Callable[[], int]) -> Callable[[], int]:
    """`judge`, with what it kept of its askings (ANSWERS) dropped as it returns: the call it judged may change
    them, as one that makes a repository does. A judgement of a call also asks once where a path leads
    (path_forms.remembering); a command of the guard's own (`ask`, the children) asks each time."""
    @functools.wraps(judge)
    def forgetting() -> int:
        try:
            with contextlib.nullcontext() if len(sys.argv) > 1 else remembering():
                return judge()
        finally:
            ANSWERS.clear()
    return forgetting


def refusing_unjudged(judge: Callable[[], int]) -> Callable[[], int]:
    """`judge`, the hook's own judgement, with a call whose places cannot be told refused."""
    @functools.wraps(judge)
    def refusing() -> int:
        try:
            return judge()
        except path_checks.Unjudged as unjudged:
            deny(getattr(unjudged, "reason", UNJUDGED))
            return 0
    return refusing


@sparing_the_collector
@noting_start
@judged_again_too(cdpath.OFF, cdpath.took)
@judged_again_too(escaped_dollars.AGAIN, escaped_dollars.found)
@refusing_unjudged
@forgetting_answers
def main() -> int:
    if len(sys.argv) > 1:
        try:
            if sys.argv[1] in children.command.COMMANDS:
                return children.command.run(sys.argv[1:], child_guard())
            return ask(sys.argv[1:])
        except AreasBroken as broken:
            print(f"area-guard: {broken.hint}", file=sys.stderr)
            return 1
        except path_checks.Unjudged:
            print(UNJUDGED, file=sys.stderr)
            return 1
    event = json.load(sys.stdin)
    if OFF.exists():
        return 0
    ANSWERS.append({})
    JUDGED.append(event)
    tool, args, cwd = event.get("tool_name", ""), event.get("tool_input", {}), event.get("cwd", os.getcwd())
    session = event.get("session_id", "unknown")
    # A command run for another machine (remote_runs) is judged from the folder it runs in alone: without one, every
    # boundary would be readable. Its session is one run long, so nothing is kept of it (`keeps`).
    run_for_other = remote_runs.is_run_session(session)
    keeps = not run_for_other
    mode, unread_mode = hand_writes.load_mode(HAND_WRITES)
    if unread_mode:
        HINTS.append(unread_mode)
    telling = mode == hand_writes.TELL and keeps     # a run for another machine has no check after it
    if run_for_other and work_folder() is None:
        deny(remote_runs.NO_WORK_FOLDER.format(session=session))
        return 0
    shown = monitor_calls.as_shell(tool, args)[1]       # the call as the operator sees it: a send's order is held against it
    if tool == "Bash" and "command" in args:
        args = {**args, "command": syntax_checks.as_reads(args["command"])}
        HINTS.extend(refusal_hints.for_syntax_check(split_heredocs(args["command"])[0]))
        HINTS.extend(refusal_hints.for_carried_find(args["command"]))
    escaped_dollars.judging()
    cdpath.judging(split_heredocs(monitor_calls.as_shell(tool, args)[1].get("command", ""))[0])
    # A closed file stays closed whatever the session read, and on a machine with no areas.
    if why := closed_refusal(*monitor_calls.as_shell(tool, args), cwd):
        run_as, run_with = monitor_calls.as_shell(tool, args)
        if run_as == "Bash":
            why += placed(session, "closed", run_with.get("command", ""), cwd)
        deny(why)
        return 0
    if why := no_put_refusal(*monitor_calls.as_shell(tool, args), cwd):
        deny(why)
        return 0
    if why := intake_refusal(tool, args, cwd):
        deny(why)
        return 0
    # A message from another machine holds the session until the operator types, areas or none.
    if tool not in HELD_RUNS and order_module().held(event.get("transcript_path")):
        deny(HELD)
        return 0
    mending = False
    try:
        areas = load_areas()
    except AreasBroken:
        if not mends_areas(tool, args, cwd):
            raise
        areas, mending = [], True   # judged as a change of the settings, with the session's marks
    if areas and keeps:
        mark_passed_reads(session, areas)
        ide_attachments.mark(event.get("transcript_path"), session, lambda file: areas_of_read(
            {"tool_name": "Read", "tool_input": {"file_path": file}, "cwd": cwd}, areas),
            {name for name, _ in areas} - {EXEMPT, NO_AREA})
    if why := ide_attachments.refusal(tool, args):
        deny(why)
        return 0
    tool, args = monitor_calls.as_shell(*ide_attachments.as_read(tool, args))
    if tool == "Bash":
        calls.judging(args.get("command", ""), cwd)
    tab = os.environ.get("PWA_SID")
    if areas and keeps:
        children.registry.save_session(tab, session)
    child = children.registry.registration_of(tab) if areas else None
    state = load_state(session) if areas or mending else {"areas": [], "tabs": {}}
    read_marks = set(state["areas"])
    marks = children.registry.held_marks(child, read_marks)
    if keeps:
        why, waited = earlier_looks_refusal(tool, args, cwd, areas, marks, session, tabs=state.get("tabs", {}))
        if why:
            deny(why)
            return 0
        if waited and (areas or mending):
            # what was waited for may have marked the session: this call is judged with those marks
            state = load_state(session)
            read_marks = set(state["areas"])
            marks = children.registry.held_marks(child, read_marks)
    # A send whose folder is only known as the command runs cannot be held to that folder's hooks
    # or areas: the agent writes the folder out.
    if tool == "Bash" and (unread := send_places(args.get("command", ""), cwd)[1]):
        if isinstance(unread[0], UnreadAddress):
            deny(f"area-guard: this push goes to an address only known as it runs ({unread[0]}), so it cannot be "
                 f"held to where it goes: write the remote or the URL out (`git push origin <branch>`), or set the "
                 f"variable to it earlier in the same command (`R=origin; git push $R <branch>`)")
            return 0
        if isinstance(unread[0], BroughtConfig):
            deny(f"area-guard: this command pushes under a git config of its own, and what it puts there may move "
                 f"where git sends: {unread[0]}. Write that config in the command (`: > \"$GIT_CONFIG_GLOBAL\"`, a "
                 f"`printf` of its lines), or bring in a file that holds no `insteadOf`, `pushurl`, `[url]`, "
                 f"`[include]` or `[remote]`")
            return 0
        hint_to_wrap(args["command"], lambda to: send_places(to, cwd)[1] or started_claude(to, cwd))
        deny(f"area-guard: this command sends from a folder only known as it runs ({unread[0]}): write the "
             f"folder out (`cd /path/to/repo && git ...` or `git -C /path/to/repo ...`), or set the variable "
             f"to it earlier in the same command (`W=/path/to/repo; cd $W`)")
        return 0
    if tool == "Bash" and sends_apart(args.get("command", ""), cwd):
        deny("area-guard: this command sends from a folder that CDPATH may or may not take its `cd` to, so which "
             "repository's hooks and areas it meets cannot be told: write the folder out "
             "(`cd /path/to/repo && git ...` or `git -C /path/to/repo ...`)")
        return 0
    if tool == "Bash" and (why := tab_refusal(args.get("command", ""), cwd)):
        deny(why)
        return 0
    if tool == "Bash" and (why := clone_git_refusal(args.get("command", ""), cwd)):
        deny(f"area-guard: an agent does not write {why}: {CLONE_WHY}")
        return 0
    if tool == "Bash" and (why := unread_python_refusal(args.get("command", ""), cwd)):
        deny(f"area-guard: {why}")
        return 0
    if tool in WRITES and (why := public_ref_file_refusal(args, cwd)):
        deny(f"area-guard: an agent does not write {why}: what a ref holds counts as public text")
        return 0
    if tool == "Bash" and (why := public_ref_refusal(args.get("command", ""), cwd)):
        deny(f"area-guard: an agent does not run {why}: what that ref holds counts as public text, so it is "
             f"moved by a fetch of origin alone")
        return 0
    # Ahead of the marks: a line the gate was put into hands it a folder of theirs, and only this says what to type.
    at_gate = bool(event.get("send_gate"))      # the gate asks about one send, its words filled in
    if tool == "Bash" and not at_gate and RUNS_SEND_GATE.search(args.get("command", "")):
        deny("area-guard: the send gate is run by the guard alone: type the send itself")
        return 0
    # Switching the guards off or around is refused even on a machine with no areas: the hooks' own
    # settings and the ways round a scan are no tab's to change, and the rest is the guard's tab's.
    if tool == "Bash" and (reason := bypass(args.get("command", ""), cwd, areas)):
        if why := (OPERATORS_OWN if reason.operators else owner_refusal()):
            # Held by the spelling of the marks alone: no path of the command leads to them.
            if reason.reason == MARKS_REWRITE and guards_reached(args["command"], cwd) != MARKS_REWRITE:
                HINTS.extend(refusal_hints.for_python_file(
                    [body for program, body in split_heredocs(args["command"])[1]
                     if calls.language_of(program) == "python"]))
            if reason.beside:
                names = ", ".join(f"`{name}`" for name in reason.beside)
                deny(f"area-guard: this push has nowhere to go, but the guard cannot answer for {names} on the same "
                     f"command line, so it is held as a push past the hooks ({reason.reason}). Run the command that "
                     f"commits and pushes on its own, and the rest in another call")
            elif INSTEAD_OF_IMPORT in reason.reason:    # the other way is the agent's own: nobody is to be told
                deny(f"area-guard: an agent does not switch the guards off or around ({reason.reason})")
            else:
                deny(f"area-guard: an agent does not switch the guards off or around ({reason.reason}): {why}")
            return 0
    # A Claude Code session of the agent's own has hooks, settings and an environment of its own, and a
    # settings file it writes can switch the hooks off: neither is the agent's to make, with or without areas.
    if tool == "Bash" and (started := started_claude(args.get("command", ""), cwd)):
        hint_to_wrap(args["command"], lambda to: started_claude(to, cwd))
        deny(f"area-guard: an agent does not start Claude Code ({started}): {nested_claude.SESSION_WHY}"
             + placed(session, "starts", args.get("command", ""), cwd))
        return 0
    if tool in (*WRITES, "Bash") and (why := claude_settings_refusal(tool, args, cwd)):
        deny(why)
        return 0
    # A shell reads the file BASH_ENV or ENV names before the script it is handed: the readers of what a call
    # writes, starts and sends read that file; one whose name the line does not spell out is not read.
    if tool == "Bash" and given_variables.startup_files(args.get("command", "")) \
            and runs_unread_startup(args.get("command", ""), cwd):
        deny(f"area-guard: an agent does not start a shell with BASH_ENV or ENV naming a file that cannot be read "
             f"(a name the line does not spell out, or a file with no text): {STARTUP_WHY}: write the file's path out "
             f"(`BASH_ENV=/path/e.sh bash ...`)")
        return 0
    # A push that rewrites the history of a repository whose destination line says `order` is the
    # operator's own to make, on every machine.
    if tool == "Bash" and (why := forced_push_refusal(args, cwd)):
        deny(why)
        return 0

    if tool == "Bash" and children.rules.runs_registration(in_run_order(args.get("command", "")),
                                                           calls_handed(args.get("command", ""))):
        deny("area-guard: an agent does not register a child: the client does, once it has opened the child's tab")
        return 0
    written = str(real(args.get("file_path") or args.get("notebook_path") or "", cwd)) if tool in WRITES else ""
    if written.endswith("/agent-off") and (why := owner_refusal()):
        deny(f"area-guard: an agent does not switch the entry guard off: {why}")
        return 0
    if tool in WRITES and any(name.casefold() in written.casefold() for name in marks_names()):
        deny("area-guard: an agent does not rewrite the entry guard's marks")
        return 0
    if (home := work_folder()) is not None:
        own = home / READS_FILE
        command = args.get("command", "") if tool == "Bash" else ""
        targets = [Path(written)] if tool in WRITES else \
            [*write_targets(command, cwd), *reads_file_puts(command, cwd)] if tool == "Bash" else []
        if any(same_file(t, own) or t == own for t in targets):
            deny(f"area-guard: a session does not widen what it may read: {own} is the operator's, "
                 f"or another session's to write")
            return 0
    transcript = event.get("transcript_path")
    boundaries = boundaries_touched(tool, args, cwd, written, transcript)
    if own_boundary := next((f for f in boundaries if boundary_keys.works_in(f, work_folder())), None):
        deny(f"area-guard: an agent does not write or remove the boundary of a tier ({own_boundary}): "
             f"{OWN_BOUNDARY_WHY}")
        return 0
    # What the guard judges from is the operator's to write, on every machine, but for what the operator
    # grants a session that has read inside no area. The call's own reading counts: marks are kept after it.
    writer = set(marks)
    if tool == "Bash" and areas and GRANT.is_file():
        command = args.get("command", "")
        changed = changed_boundaries(command, cwd, boundaries)
        reads = (p for p in without_files(bash_marks(command, cwd, areas), guard_tab_reads_files(tool, args, cwd))
                 if real(p) not in changed)
        writer |= {a for a in (area_of(p, areas) for p in reads) if a and a != EXEMPT}
        writer |= remote_marks(command, cwd)
    if boundaries and tool in boundary_keys.TELL_NEW_TEXT:
        what = boundary_refusal(boundaries[0], writer, tool, args)
    else:
        what = kept(Path(written), transcript, writer) if tool in WRITES else \
            kept_by(args.get("command", ""), cwd, transcript, writer) if tool == "Bash" else None
        # A folder taken away or moved takes the boundary.txt files in it along, naming none of them.
        if not what:
            what = next((why for f in boundaries if (why := boundary_refusal(f, writer))), None)
    unread = None
    if what and tool in WRITES and (what[1].endswith(ADDS_ONLY) or settings_name(Path(written)) == "orders.txt"):
        unread = unread_addition(Path(written), tool, args)
    if what and tool in WRITES and not unread and (
            (what[1].endswith(ADDS_ONLY) and adds_openings(Path(written), tool, args, writer))
            or (not writer and adds_relay_lines(Path(written), tool, args))):
        what = None
    # The guard's settings change by the guard's tab; a transcript, which an order for a send is judged from, never.
    if what:
        is_setting = what[1].startswith(SETTINGS_WHY)
        why = owner_refusal() if is_setting else None
        if not is_setting or why:
            deny(f"area-guard: an agent does not write or remove {what[0]}: {what[1]} "
                 f"(code written into a command counts as writing every path it names)"
                 + (f"; {unread}" if unread else "") + (f": {why}" if why else "")
                 + (placed(session, "kept", args.get("command", ""), cwd, what, transcript, writer)
                    if tool == "Bash" else ""))
            return 0

    if tool == "Bash" and (why := kept_link_refusal(args.get("command", ""), cwd, transcript, writer)):
        deny(why)
        return 0

    # A password, a key, a token or a login is not an agent's to change (after the settings and the
    # transcripts, whose own reasons come first): the operator's own sign-in is the operator's by hand,
    # a service's is the guard's tab's.
    changed = credential_change(args.get("command", ""), cwd) if tool == "Bash" else \
        Refused(f"writes {written}, which keeps a password, a key or a token",
                credentials.credential_file(Path(written), real(str(Path.home())), own=True)) \
        if tool in WRITES and credentials.credential_file(Path(written), real(str(Path.home()))) else None
    if changed and (why := (OPERATORS_OWN if changed.operators else owner_refusal())):
        deny(f"area-guard: an agent does not change how the operator signs in ({changed.reason}): {why}")
        return 0

    # A program a file tool names in a git config file runs when git comes to it: its line is held to the same.
    if tool in WRITES and (planted := planted_by_file_tool(tool, args, Path(written))):
        held_in = Path(written).parent
        here = str(held_in.parent) if held_in.name == ".git" else cwd
        code = "\n".join(planted)
        if (reason := bypass(code, here, areas) or credential_change(code, here)) and (
                why := (OPERATORS_OWN if reason.operators else owner_refusal())):
            deny(f"area-guard: {written} would have git run a line an agent does not run itself "
                 f"({reason.reason}): {why}")
            return 0
    if moved := settings_change(tool, args, cwd, written):
        deny(f"area-guard: an agent does not write {moved}: {OPERATORS_OWN}")
        return 0

    if tool == "Bash" and (rewritten := written_settings_sent(args.get("command", ""), cwd)):
        deny(f"area-guard: this command writes {rewritten} and then commits or pushes under it, before the guard can "
             f"read what was written: run the one that writes the settings and the one that commits or pushes as two "
             f"calls")
        return 0

    # Words are judged where they leave. While hand writes are told, only a handoff folder is such a place here.
    judged_for_words = areas and (not telling or into_handoff(tool, args, cwd, written))
    if judged_for_words and (why := area_words_refusal(tool, args, cwd, areas)):
        deny(why)
        return 0
    if judged_for_words and tool in WRITES and tool != "Write" \
            and (why := area_whole_edit_refusal(tool, args, cwd, areas)):
        deny(why)
        return 0
    if areas and keeps and tool == "Bash":
        area_marks.leave(session, event.get("tool_use_id"), code_write_marks(args.get("command", ""), cwd, areas))

    if tool == "Bash" and ticket_places.lists_every_place(args.get("command", "")):
        deny("area-guard: `peers.py --places` without `--session` prints the folder of every area's tickets, "
             "and a folder carries the name of its area: ask with `--session <your session>`")
        return 0
    if tool == "Bash" and ticket_places.keeps_relayed_words(args.get("command", "")):
        deny("area-guard: `peers.py --from-folder` keeps a message as words of its sender's area, and the scan "
             "then takes them for the area's own: only the client that relays the message says who sent it")
        return 0
    if tool == "Bash" and (option := ticket_places.names_another_session(args.get("command", ""), session)):
        deny(f"area-guard: `peers.py {option}` names another session, and what it prints (a tickets folder, a "
             f"role) carries the names of the areas that session has read inside: name your own session, {session}")
        return 0
    if ticket_place := written_ticket_place(tool, args, cwd, written, areas):
        deny(f"area-guard: an agent does not write into the tickets folder {ticket_place}: "
             f"the client alone writes a ticket (`tabs ticket show` reads one)")
        return 0

    if child is not None and (why := child_refusal(child, tool, args, cwd, written, transcript)):
        deny(why)
        return 0

    def private_area(path: Path) -> str | None:
        area = area_of(real(path), areas)
        return area if area != EXEMPT else None

    argument_writes: list[Path] = []

    def expect_after(marks_now: set[str]) -> None:
        # the gate's question about one send is no call of its own: no look comes for what it would keep
        if not telling or at_gate or tool not in WRITES and tool != "Bash":
            return
        import call_changes
        if not call_changes.only_reads(tool, args):
            import hand_after
            before = marks - {EXEMPT, NO_AREA}        # without what this call's own words mark
            hand_after.expect(session, event.get("tool_use_id"), written_places(tool, args, cwd, argument_writes),
                              marks_now - {EXEMPT, NO_AREA}, cwd=cwd, command=args.get("command"), before=before,
                              outside=lambda place: told_outside(place, before, areas))

    given = event.get("tool_input", {})
    gated: list = []        # how the send gate is put in, where only the running line can tell what goes
    may_gate = event.get("tool_name") == "Bash" and keeps and not at_gate and given.get("command") == args.get("command")
    tabs = state.setdefault("tabs", {})
    # Ahead of the send check: a send refused here takes none of the operator's order.
    if why := readers.refusal(corpus_module(), AREAS, functools.cache(lambda: sender_calls(tool, args, cwd, tabs)),
                              work_folder(), lambda folders: ask_whom(set(), areas, marks, folders), senders.SENDING):
        deny(why)
        return 0
    try:
        reason = outgoing_module().check(
            tool, args, cwd, SEND_SCAN, frozenset(marks), private_area, tabs, event, STATE, shown=shown,
            gated=gated if may_gate else None, behind=event.get("send_gate") == "script", split=split_heredocs,
            call_reads=lambda: areas_of_read({"tool_name": tool, "tool_input": args, "cwd": cwd}, areas)
            if areas else set(),
            run_by_code=one_line_a_read(code_lines(args.get("command", ""), cwd))
            if marks and tool == "Bash" else ())
    except Exception as error:  # noqa: BLE001 — a check that breaks sends nothing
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
        opened = {tab: host for tab in outgoing_module().tab_ids(args)}
        tabs.update(opened)
        if keeps:
            session_state.add(STATE, session, tabs=opened)
    if not areas:
        if gated:
            put_behind_gate(given, session, event.get("tool_use_id"), **gated[0]._asdict())
        expect_after(set())
        return 0
    touched: list[Path] = []
    remote: set[str] = set()

    if tool in READS:
        touched += without_files(read_places(tool, args, cwd, areas), guard_tab_reads_files(tool, args, cwd))
    elif tool == "Artifact" and not outgoing_module().reads_only(tool, args):
        # What it publishes or uploads is handed on by name: read, as the files a command names are.
        published = [real(file) for file in outgoing_module().local_files(args, cwd)]
        touched += without_files(published, guard_tab_reads_files(tool, args, cwd))
    elif tool == "Bash":
        command = args.get("command", "")
        changed = changed_boundaries(command, cwd, boundaries)
        touched += [p for p in without_files(bash_marks(command, cwd, areas), guard_tab_reads_files(tool, args, cwd))
                    if real(p) not in changed]
        remote = remote_marks(command, cwd)
        def refuses(path: Path) -> bool:
            return not may_write(path, marks, areas)

        taken: list[Path] = []
        may_take: list[Path] = []
        argument_writes, argument_orders = script_argument_orders(
            command, cwd, None, marks, refuses=refuses, taken=taken if telling else None,
            may_take=may_take if telling else None) if marks else ([], [])
        written, removed = named(command, cwd) if marks else ([], [])
        # A change of mode, flags or owner is held to the boundaries as a write is. It changes no content, so no
        # judgement of what is written (a credential's file, where git or ssh connects) is made of it.
        orders = [*named_with_folders(command, cwd, 0, certain=False)[2], *argument_orders] if marks else []
        for target in distinct(order.resolved for order in orders if order.reach in MODE_NAMED):
            if target not in boundaries and not may_write(target, marks, areas):
                deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                     f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}"
                     + openings_note(target, marks, areas)
                     + placed(session, "writes", command, cwd, target, marks))
                return 0
        if marks - {area_roles.EXEMPT, area_roles.NO_AREA} and any(UNTOLD_FOLDER in path.parts for path in written):
            deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot open an archive "
                 f"to the places its members name themselves: where that writes cannot be told (areas: {AREAS}). "
                 f"Leave the option for absolute names out and name the folder to open it into")
            return 0
        if telling:
            if marks and (why := hand_command_refusal(command, cwd, marks, areas, session, boundaries,
                                                      [*written, *argument_writes], [*removed, *taken],
                                                      may_take)):
                deny(why)
                return 0
            written, removed = [], []      # judged: the two loops below are the ones of `stop`
        else:
            written = [*written, *argument_writes]
            if marks - {area_roles.EXEMPT, area_roles.NO_AREA}:
                if unplaced := unplaced_write(command, cwd, refuses):
                    deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot write "
                         f"or remove {unplaced}: the line does not tell which folder that is, and it may be one "
                         f"of another boundary (areas: {AREAS}). Write the folder out on the line")
                    return 0
        for target in written:
            # A boundary.txt that got here was let through by its key, as a setting is.
            if target not in boundaries and not may_write(target, marks, areas):
                deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                     f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}"
                     + openings_note(target, marks, areas)
                     + placed(session, "writes", command, cwd, target, marks))
                return 0
        # What the command removes (`rm`, `unlink`, `rmdir`, `shred`, the source of `mv`) carries no text.
        for target in removed:
            if target not in boundaries and not may_remove(target, marks, areas):
                deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                     f"write or remove {target}, which lies in another area (areas: {AREAS}). Do it in another session"
                     + placed(session, "removes", command, cwd, target))
                return 0
        # What code commits, pushes or sends with gh is judged here as a typed line's.
        from_code, untold = code_sends(command, cwd) if marks else ([], [])
        if untold:
            what = "address" if isinstance(untold[0], UnreadAddress) else "folder"
            deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, and code this command runs "
                 f"sends {'to' if what == 'address' else 'from'} a{'n' if what == 'address' else ''} "
                 f"{what} only known as it runs, so where it lands cannot be told: write the {what} out in the code "
                 f"(`git -C /path/to/repo ...`, `cwd=\"/path/to/repo\"`, `git push origin <branch>`)")
            return 0
        typed = [(target, dest_args, command) for target, dest_args in sends_of(command, cwd)] if marks else []
        for target, dest_args, sent_by in [*typed, *from_code]:
            if area_of(target, areas) == EXEMPT:
                # The operator's own notes: their commits and pushes are scanned by the git hooks.
                continue
            if not dest_args:
                # A commit lands in its repository: judged as writing a file there.
                place, guess_why = target, None
                refused = not may_write(target, marks, areas)
                if refused and handoff_folders():
                    why = handoff_commit_refusal(target, areas, commit_scope.scope_of(
                        shell_words(sent_by), outgoing_module().SHELL_BREAK))
                    if why is None:
                        refused = False
                    elif repo_root(target) in {repo_root(f) for f in handoff_folders()}:
                        deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so a commit in "
                             f"{repo_root(target)} passes only as a handoff, and it is not one: {why}")
                        return 0
            else:
                place, guess_why = created_in(command, dest_args, areas), None
                if place is None:
                    place, guess_why = destination(target, dest_args)
                refused = place is None or not allowed(place, marks, areas)
            if refused:
                where = "a public repository or another place outside every area" if place is None \
                    else str(repo_root(place) or place)
                caveat = f" ({guess_why})" if guess_why else ""
                hint = unnamed_api_hint(dest_args) if place is None else ""
                deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                     f"send to {where}{caveat} (areas: {AREAS}). Do it in another session{hint}")
                return 0
    elif tool in WRITES and boundaries:
        # Its key let a boundary.txt through. Where the session may not write otherwise, it writes the
        # lines of a boundary and nothing else.
        target = real(args.get("file_path") or args.get("notebook_path") or "", cwd)
        if marks and not may_write(target, marks, areas) \
                and (why := boundary_text_refusal(boundaries[0], tool, args, areas)):
            deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it writes "
                 f"{boundaries[0]} only as the lines of a boundary: {why}")
            return 0
    elif tool in WRITES:
        target = real(args.get("file_path") or args.get("notebook_path") or "", cwd)
        if marks and not may_write(target, marks, areas) and (folder := handoff_of(target)):
            if why := handoff_refusal(folder, [(target.parent, written_text(tool, args))], areas):
                deny(f"area-guard: {target} is in a handoff folder, but what is written there may not hold "
                     f"a copy of another area's private documents: {why}")
            else:
                expect_after(marks)
            return 0
        if telling:
            kind = hand_writes.OVERWRITE if path_checks.is_file(target, untold=True) else hand_writes.WRITE
            if marks and (why := hand_write_refusal(hand_writes.Write(target, kind, True), marks, areas,
                                                    hand_write_guard(marks, areas, session))):
                deny(why)
                return 0
        elif marks and not may_write(target, marks, areas):
            deny(f"area-guard: this session has read inside {', '.join(sorted(marks))}, so it cannot "
                 f"write {target} (areas: {AREAS}). Do it in another session{handoff_unset_note()}"
                 f"{openings_note(target, marks, areas)}")
            return 0

    # The record outlives the setting: what was listed while writes were told stays listed with `stop`.
    if why := left_file_refusal(tool, args, cwd, touched, marks, session):
        deny(why)
        return 0
    if telling and touched:
        import left_outside
        # A session takes back what it left: reading it, to move or remove it, reads nothing of that area.
        touched = [place for place in touched if not left_outside.own(real(place), session)]

    calls_read = functools.cache(lambda: service_calls(tool, args, cwd, tabs))
    # Before the areas: a read handed to other groups is refused as it stands, neither narrowed nor marked.
    if why := readers.refusal(corpus_module(), AREAS, calls_read, work_folder(),
                              lambda folders: ask_whom(set(), areas, marks, folders)):
        deny(why)
        return 0
    read, unchecked = service_areas(calls_read)
    doors = doors_of(tool, args, cwd, tabs)
    remote |= read | doors.areas        # reaching an area's endpoint reads inside the area
    recorded = record_areas(tool, args, cwd) - {EXEMPT, NO_AREA}
    # A path that is not there yet and opens an area whose line has no folder yet reads nothing inside it.
    read_here = (p for p in touched if not starts_new_area(real(p), areas))
    new = {a for a in (area_of(p, areas) for p in read_here) if a and a != EXEMPT} | remote | recorded
    narrowed, searches = None, []
    if (reachable := reach(areas)) is not None and (beyond := new - reachable):
        # A search that reads beyond only for naming no channel runs with those channels left out,
        # and counts as reading what is left.
        if beyond <= read - doors.areas and not unchecked:
            narrowed = narrowed_search(tool, args, reachable, beyond)
        if narrowed is not None and run_for_other:
            deny(remote_runs.GIVES_INPUT.format(what="a search that reads beyond the folder"))
            return 0
        if narrowed is None:
            deny(f"area-guard: this session reads only inside {', '.join(sorted(reachable)) or 'no area'} "
                 f"(it works in {work_folder()}), and this call reads inside {', '.join(sorted(beyond))}"
                 f"{' (it cannot be checked: ' + '; '.join(unchecked) + ')' if unchecked else ''}"
                 f"{' (a conversation record holds what its session read inside)' if beyond & recorded else ''}. "
                 f"{ask_whom(beyond, areas, marks)}"
                 + (placed(session, "reads", args.get("command", ""), cwd, beyond) if tool == "Bash" else ""))
            return 0
        new -= beyond
        searches = [{"call": event.get("tool_use_id"), "tool": tool, "argument": narrowed.argument,
                     "added": narrowed.added}]
        # Left for the check after the call: whether the result stayed out of those channels.
        corpus = corpus_module()
        listed = corpus.load_areas(AREAS)
        narrowed_after.leave(session, event.get("tool_use_id"), corpus.kept_excludes(listed),
                             corpus.kept_reads(listed), narrowed.added, reachable)
    # What the call itself reads counts: it could carry that to the endpoint in the same line.
    if doors.written and (held := marks | new):
        deny(f"area-guard: {doors.written[0]} is written only by a session that has read inside no area "
             f"({guard_places.setting('destinations.txt')}), and this one has read inside {', '.join(sorted(held))}, "
             f"counting this call. Reading it still works (a GET with no body); write to it from another session")
        return 0
    if tool == "Bash" and started_remote_run(args.get("command", ""), cwd):
        standing = area_of(real(cwd), areas)
        if why := remote_runs.stopped_for((read_marks | marks | new) - {EXEMPT, NO_AREA},
                                          standing if standing not in (None, EXEMPT, NO_AREA) else None):
            deny(why)
            return 0
    if keeps and (new - marks or narrowed):
        session_state.add(STATE, session, areas=read_marks | new, narrowed=searches)
    if narrowed:
        replace_input(narrowed.arguments)
    if gated:
        put_behind_gate(given, session, event.get("tool_use_id"), **gated[0]._asdict())
    expect_after(marks | new)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(main())
    # A settings entry that names this file: a call it cannot judge is refused unless it only reads.
    import fail_closed
    sys.exit(fail_closed.run(main, Path(__file__).resolve().parents[2]))
