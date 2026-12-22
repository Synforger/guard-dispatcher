"""Which local files a Python call runs beside its own code.

The code of a call (a file, `-c`, standard input, the module of `-m`) imports modules, and Python runs the ones lying
in a folder it searches: the script's folder (the folder the call stands in where the code is on the line), the folders
of `PYTHONPATH`, and those the code adds to `sys.path` as literals. A startup variable the command line gives a Python
makes it run files of the folder it names before any code. Each such file is code the call runs, as its own file is.

`of` tells three things apart: the files to read, the paths whose writing by the same command would change what runs,
and why something that runs cannot be read at all.
"""

from __future__ import annotations

import ast
import functools
import glob
import os
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import NamedTuple

import text_reads
from calls import texts
from calls.languages import language_of
from calls.reading_budget import MAX_KEPT_FILES, ReadingBudget, Verdict
from calls.shell_assignments import steps
from shell_commands import program_of
from syntax_trees import parsed, walked_of

#: A variable of Python's as an assignment of the command line sets it (`PYTHONPATH=src python3`, `export …`, `env …`).
STARTUP_ASSIGNMENT = re.compile(r"(PYTHON(?:PATH|STARTUP|HOME|USERBASE|WARNINGS|BREAKPOINT))=(.*)", re.S)
#: The programs that never run their arguments: a Python's name among them starts nothing. The list is closed, so
#: that a program it does not know -- a shell function, a script that runs what it is handed -- is read as it was.
NAMES_ONLY = frozenset({"[", "cat", "diff", "echo", "egrep", "fgrep", "file", "grep", "head", "ls", "pgrep", "printf",
                        "read", "stat", "tail", "test", "type", "wc", "which"})
#: The modules Python imports by itself as it starts.
STARTUP_MODULES = ("sitecustomize", "usercustomize")
#: A word of options before the code: its letters, then one that takes the rest or the next word.
VALUED_OPTION = re.compile(r"-([bBdEhiIOPqRsStuvVx]*)([cmWX])(.*)", re.S)
#: An import as a line of code spells it, for code this Python cannot parse.
IMPORT_LINE = re.compile(r"(?:^|;)[ \t]*(?:from[ \t]+(\.*[\w.]*)[ \t]+import\b|import[ \t]+([\w.]+(?:[ \t]*,[ \t]*[\w.]+)*))",
                         re.M)
#: The folder a call stands in as the shell spells it; with `-P` (the group), as it is with its links followed.
HERE_SPELLED = re.compile(r"\$\{PWD\}|\$PWD\b|\$\(\s*pwd(\s+-P)?\s*\)|`\s*pwd(\s+-P)?\s*`")
#: A folder a `cd` names that the line's text does not tell: an expansion or a pattern stands in it.
UNTOLD_FOLDER = re.compile(r"[$`*?\[]")
#: The calls that import the module a literal names.
IMPORTING_CALLS = frozenset({"__import__", "import_module", "run_module", "find_spec"})


class Imported(NamedTuple):
    """What a Python call runs beside its own code."""

    files: tuple[tuple[Path, str], ...]     # (file, its code)
    candidates: tuple[Path, ...]            # what, written by the same command, would change what runs
    unreadable: tuple[str, ...]             # why something it runs cannot be read


#: What a call that starts no Python runs beside its code.
NOTHING = Imported((), (), ())


def _as_spelled(text: str, line: str) -> str:
    return text


#: A value with the variables written out whose value the command line leaves in no doubt, as
#: (the value, the line). The guard hands in its own reading of them (area-guard.py, `with_values_held`).
with_values_held = _as_spelled


class Invocation(NamedTuple):
    """The words of a `python` call, as far as they tell what it runs."""

    code: str | None                        # the code of `-c`
    module: str | None                      # the module of `-m`
    flags: frozenset[str]                   # its option letters (`I`, `E`, `P`)
    warnings: tuple[str, ...]               # the values of `-W`


def invocation(words: Sequence[str]) -> Invocation | None:
    """What the words of a call say of the Python it starts, or None when it starts none: none of them names a
    Python, or the program they run is one that only names what it is handed (NAMES_ONLY: `echo python3`,
    `ls /usr/bin/python3`)."""
    program = program_of(list(words))[0]
    if program and os.path.basename(program[0]) in NAMES_ONLY:
        return None
    at = next((index for index, word in enumerate(words) if language_of(word) == "python"), None)
    if at is None:
        return None
    flags: set[str] = set()
    warnings: list[str] = []
    index = at + 1
    while index < len(words) and words[index].startswith("-") and words[index] not in ("-", "--"):
        if found := VALUED_OPTION.fullmatch(words[index]):
            flags |= set(found[1])
            value = found[3]
            if not value:
                index += 1
                value = words[index] if index < len(words) else ""
            if found[2] == "c":
                return Invocation(value, None, frozenset(flags), tuple(warnings))
            if found[2] == "m":
                return Invocation(None, value, frozenset(flags), tuple(warnings))
            if found[2] == "W":
                warnings.append(value)
        else:
            flags |= set(words[index][1:])
        index += 1
    return Invocation(None, None, frozenset(flags), tuple(warnings))


def startup_variables(command: str) -> dict[str, list[str]]:
    """The values the command line sets each variable of Python's startup to, in any of its commands
    (shell_assignments: a word the shell takes as an assignment, and no other)."""
    given: dict[str, list[str]] = {}
    for step in steps(command):
        if step.kind == "set" and (found := STARTUP_ASSIGNMENT.fullmatch(step.word)):
            given.setdefault(found[1], []).append(found[2])
    return given


def filled_where_called(word: str, command: str) -> bool:
    """Whether a spelling of the folder in the assignment `word` stands for the folder the call it reaches stands in:
    the shell fills it where the assignment stands, so no move of `command` (a `cd`, an `eval` or a `source` that
    may hold one) may fall between the two, and every `cd` must tell its folder. A value that spells it only through
    another variable (`word` holds no spelling) was filled where that one was set, so no move at all is allowed."""
    read = list(steps(command))
    moves = [step for step in read if step.kind == "move"]
    if any(UNTOLD_FOLDER.search(with_values_held(step.word, command)) for step in moves):
        return False
    last_move = max((at for at, step in enumerate(read) if step.kind in ("move", "opaque")), default=-1)
    if not HERE_SPELLED.search(word):
        return last_move < 0
    set_at = [at for at, step in enumerate(read) if step.kind == "set" and step.word == word]
    if set_at and last_move > set_at[0]:
        return False
    # a line handed on and a function's body run in an order the reading does not tell
    return not moves or not (any(read[at].handed for at in set_at) or any(step.kind == "function" for step in read))


@text_reads.kept("imported_names", encode=lambda found: [[list(name) for name in found[0]], found[1]],
                 decode=lambda kept: ([(dots, name) for dots, name in kept[0]], list(kept[1])))
def imported_names(code: str) -> tuple[list[tuple[int, str]], list[str]]:
    """(each module the code may import, as (the dots before it, its name); each literal it adds to `sys.path`)."""
    try:
        tree = parsed(code)
    except (SyntaxError, ValueError, RecursionError):
        names = []
        for found in IMPORT_LINE.finditer(code):
            for name in [found[1]] if found[1] is not None else found[2].split(","):
                names.append((len(name.strip()) - len(name.strip().lstrip(".")), name.strip().lstrip(".")))
        return names, []
    names: list[tuple[int, str]] = []
    paths: list[str] = []
    for node in walked_of(tree, ast.Import, ast.ImportFrom, ast.Call):
        if isinstance(node, ast.Import):
            names += [(0, alias.name) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            names += [(node.level, base), *((node.level, f"{base}.{alias.name}".strip(".")) for alias in node.names)]
        elif isinstance(node, ast.Call):
            called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if called in IMPORTING_CALLS:
                names += [(0, literal) for literal in _literals(node)[:1]]
            elif called in ("insert", "append", "extend") and ast.unparse(node.func).startswith("sys.path."):
                paths += _literals(node)
    return names, paths


def _literals(call: ast.Call) -> list[str]:
    """The strings written anywhere in a call's arguments."""
    return [each.value for argument in call.args for each in ast.walk(argument)
            if isinstance(each, ast.Constant) and isinstance(each.value, str)]


def candidates_of(name: str, folder: Path) -> Iterator[Path]:
    """The files importing `name` from `folder` may run: each package on the way, then the module."""
    parts = [part for part in name.split(".") if part.isidentifier()]
    for length in range(1, len(parts) + 1):
        stem = folder.joinpath(*parts[:length])
        yield stem.parent / f"{stem.name}.py"
        yield stem / "__init__.py"


@functools.lru_cache(maxsize=None)
def of(words: tuple[str, ...], here: str, script: Path | None, codes: tuple[str, ...], command: str,
       environment: tuple[tuple[str, str], ...] = ()) -> Imported:
    """What the Python call of `words`, standing in `here`, runs beside `codes`, the code of its file or standard input
    (`script`, the file it is read from, if one), when the command line is `command`. A call of the hook reads each
    one once: every reader of the line asks, and no file changes while it is judged."""
    called = invocation(words)
    if called is None and not codes:
        return NOTHING
    called = called or Invocation(None, None, frozenset(), ())
    given = startup_variables(command)
    for name, value in environment:
        if STARTUP_ASSIGNMENT.fullmatch(f"{name}={value}"):
            given.setdefault(name, []).append(value)
    if "I" in called.flags or "E" in called.flags:
        given = {}
    reading = _Reading(here)
    codes = [*codes, *([called.code] if called.code is not None else [])]
    isolated = bool({"I", "P"} & called.flags)
    run_folder = None if isolated else script.parent if script is not None and called.module is None else Path(here)
    search = [folder for folder in (run_folder,) if folder is not None]
    startup = reading.startup_folders(given, command)
    search += startup.searched
    roots = [(0, name) for name in ([called.module, f"{called.module}.__main__"] if called.module else [])]
    for value in [*given.get("PYTHONWARNINGS", []), *called.warnings]:
        for spelled in value.split(","):
            category = spelled.split(":")[2] if spelled.count(":") >= 2 else ""
            roots += [(0, category.rpartition(".")[0])] if "." in category else []
    roots += [(0, value.rpartition(".")[0]) for value in given.get("PYTHONBREAKPOINT", []) if "." in value]
    for name in STARTUP_MODULES:
        reading.follow(name, startup.searched)
    for code in startup.codes:
        reading.queue.append((code, None))
    reading.queue += [(code, None) for code in codes]
    for _, name in roots:
        reading.follow(name, search)
    while reading.queue:
        code, folder = reading.queue.pop()
        names, added = imported_names(code)
        search += [each for each in (texts.resolved(path, here) for path in added) if each not in search]
        for dots, name in names:
            if not dots:
                reading.follow(name, search)
            elif folder is not None and dots <= len(folder.parents):
                reading.follow(name, [folder if dots == 1 else folder.parents[dots - 2]])
    reading.finish()
    return Imported(tuple(reading.files.items()), tuple(reading.candidates), tuple(dict.fromkeys(reading.unreadable)))


class _Startup(NamedTuple):
    """What the startup variables make Python run."""

    searched: list[Path]        # the folders they add to where modules are looked for
    codes: list[str]            # the code Python runs as it starts


class _Reading:
    """The files one call's imports lead to, gathered."""

    def __init__(self, here: str) -> None:
        self.here = here
        self.files: dict[Path, str] = {}
        self.candidates: dict[Path, None] = {}
        self.unreadable: list[str] = []
        self.queue: list[tuple[str, Path | None]] = []
        self.budget = ReadingBudget()
        self.left_unread: set[Path] = set()
        self.followed: set[tuple[str, Path]] = set()

    def follow(self, name: str, folders: Sequence[Path]) -> None:
        """Take the files importing `name` from any of `folders` runs."""
        for folder in folders:
            if (name, folder) in self.followed:
                continue
            self.followed.add((name, folder))
            for path in candidates_of(name, folder):
                self.candidates[path] = None
                if path not in self.files and path.is_file():
                    self.take(path)
            compiled = folder.joinpath(*name.split(".")).with_suffix(".pyc") if name else folder
            if compiled.suffix == ".pyc" and compiled.is_file() and not compiled.with_suffix(".py").is_file():
                self.unreadable.append(f"{compiled} is compiled code with no source")

    def take(self, path: Path) -> None:
        """Read one file the call runs, and queue its own imports. A file whose text the guard has not read before is
        read through (text_reads.fill) and kept, so that the next call takes it as it is; where the call has used its
        time, the file is left to the next call."""
        text = texts.disk_text(path)
        if text is None:
            self.unreadable.append(f"{path} is not text of at most {texts.MAX_BYTES} bytes")
            return
        if path in self.left_unread:
            return
        is_kept = text_reads.remember(text)
        if self.budget.judge(is_kept=is_kept) is not Verdict.READ:
            self.left_unread.add(path)
            return
        if not is_kept:
            text_reads.fill(text)
        self.files[path] = text
        self.queue.append((text, path.parent))

    def finish(self) -> None:
        """Say why the reading stopped, where it did: what is left is not run unread, the call is refused."""
        if self.budget.is_over:
            self.unreadable.append(f"its imports lead to more than {MAX_KEPT_FILES} local files: import the narrower "
                                   f"module the work needs")
        elif self.budget.unread_count:
            self.unreadable.append(f"its imports lead to more local files than one call reads in time ("
                                   f"{self.budget.read_count} of the {self.budget.found_count} found so far were "
                                   f"read): run the command again and the reading goes on")

    def startup_folders(self, given: dict[str, list[str]], command: str) -> _Startup:
        """Where the startup variables send Python, and the code it runs from there."""
        found = _Startup([], [])
        for name, values in given.items():
            for value in values:
                written = with_values_held(value, command)
                # the reading of the values writes `$PWD` out too: judge the spelling the line holds, then fill it
                if HERE_SPELLED.search(value) or HERE_SPELLED.search(written):
                    written = HERE_SPELLED.sub(lambda found_here: os.path.realpath(self.here)
                                               if any(found_here.groups()) else self.here, written) \
                        if filled_where_called(f"{name}={value}", command) else value
                written = os.path.expanduser(written)
                written = re.sub(r"\$(\{HOME\}|HOME\b)", lambda _: str(Path.home()), written)
                if "$" in written or "`" in written:
                    self.unreadable.append(f"{name} is filled in by the shell: write the folder out, or set the "
                                           f"variable to it as written text in a command of its own earlier in the line")
                elif name == "PYTHONHOME":
                    self.unreadable.append("PYTHONHOME swaps the standard library: run Python without it")
                elif name == "PYTHONPATH":
                    for entry in written.split(os.pathsep):
                        self._startup_folder(name, texts.resolved(entry or ".", self.here), found)
                elif name == "PYTHONUSERBASE":
                    base = texts.resolved(written, self.here)
                    self._startup_folder(name, base, found)
                    for packages in glob.glob(os.path.join(glob.escape(str(base)), "lib", "python*", "site-packages")):
                        self._startup_folder(name, Path(packages), found)
                elif name == "PYTHONSTARTUP" and written:
                    path = texts.resolved(written, self.here)
                    self.candidates[path] = None
                    if path.is_file():
                        self.take(path)
                    else:
                        self.unreadable.append(f"{name} names {path}, which is not there: name a file that is there")
        return found

    def _startup_folder(self, name: str, folder: Path, found: _Startup) -> None:
        """A folder a startup variable names: it is searched, and its `.pth` files run their `import` lines."""
        if not folder.exists():
            self.unreadable.append(f"{name} names {folder}, which is not there: name a folder that is there")
            return
        found.searched.append(folder)
        self.candidates[folder / "*.pth"] = None
        for path in sorted(folder.glob("*.pth")) if folder.is_dir() else []:
            text = texts.disk_text(path)
            if text is None:
                self.unreadable.append(f"{path} is not text of at most {texts.MAX_BYTES} bytes")
                continue
            self.files[path] = "\n".join(line for line in text.splitlines() if line.startswith(("import ", "import\t")))
            self.queue.append((self.files[path], None))
