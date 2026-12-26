"""Which line of the code a refused call runs, or which word of its command, met the refusal: the
`(from <file>:<line>: <text>)` area-guard.py ends such a refusal with. It is loaded and asked only once the call
is refused, so it takes no part in what is refused.

Each piece of code is put to the reader that refused the call, alone: the command line with no file it runs
read, then each file the call runs (imports and the files those run included) with every other left unread. A
piece the refusal still meets is narrowed to the lines that are enough for it by themselves: the code is read
again with the other lines that act taken out, so what names a path (an assignment, a `cd`) stays. Finding stops
after SECONDS with what was found.

The text of a file is quoted only when the file is in no area or in one the session is already marked with, and
is not closed (closed.txt); of code the command writes or feeds, only the lines the command itself spells: a
refusal is no way to read a file. A refusal for a closed file quotes nothing, no word and no line: it gives the
place alone, since what stands there may be the closed file's name.
"""

from __future__ import annotations

import ast
import contextlib
import copy
import dataclasses
import io
import os
import re
import shlex
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import calls
import closed_files
import code_writes

#: The seconds the whole search is given.
SECONDS = 2.0
#: How many places a note names; the rest are counted.
SHOWN = 3
#: How many characters of a line or a word a note quotes.
QUOTED = 80
#: A command line of more words than this is narrowed by its lines alone.
MOST_WORDS = 120

#: A word of a command line, its quotes included.
WORD = re.compile(r"""(?:\$?'[^']*'|"(?:\\.|[^"\\])*"|\\.|[^\s;&|<>()'"\\])+""", re.S)
#: A line of shell that does nothing by itself: it names, moves or closes what the other lines act on.
SHELL_CONTEXT = re.compile(
    r"""\s*(?:\#.*)?$
      | \s*(?:(?:export|local|readonly)\s+)?[A-Za-z_]\w*=(?:"(?:\\.|\$(?!\()|[^"$`\\])*"|'[^']*'|\$(?!\()|[^\s;&|<>$`()'"])*\s*$
      | \s*(?:cd|pushd|popd|set)\b(?:\$(?!\()|[^;&|<>`$()])*$
      | \s*(?:then|else|fi|do|done|esac|\{|\}|\(|\)|;;)\s*$""", re.X)
#: The same for code of another language: a comment, an import, a name given a string.
OTHER_CONTEXT = re.compile(
    r"""\s*(?://.*|\#.*)?$
      | \s*(?:import\b.*|(?:(?:const|let|var)\s+)?\w+\s*=\s*(?:require\([^)]*\)|'[^']*'|"[^"]*");?)\s*$""", re.X)

SIMPLE_STATEMENTS = (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return, ast.Raise, ast.Assert,
                     ast.Delete)
#: The compound statements whose own line can act, by the field that holds what it does.
HEADERS = {ast.If: "test", ast.While: "test", ast.For: "iter", ast.AsyncFor: "iter", ast.With: "items",
           ast.AsyncWith: "items"}

Fires = Callable[[str], bool]       # whether the refusal still meets a text put where a piece of the code stood
Place = tuple[int, str]             # a line of a piece and what it holds


class _TimeOver(BaseException):
    """The search's time is over. Not an Exception, so no reader that goes on past a failure goes on past it."""


def note(guard: dict[str, Any], session: str, stop: str, command: str, cwd: str, *about: Any) -> str:
    """` (from ...)` for the refusal `stop` of the command line, or "" when no place is found. `guard` is
    area-guard's namespace; `about` is what the refusal named (see _stop). Whatever goes wrong here ends the
    search with what it had: the refusal itself is the caller's."""
    found: list[str] = []
    with contextlib.suppress(BaseException), _time_limit(), \
            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        _Search(guard, session, stop, about, found).look(command, cwd)
    places = list(dict.fromkeys(found))
    if not places:
        return ""
    more = f"; and {len(places) - SHOWN} more" if len(places) > SHOWN else ""
    return f" (from {'; '.join(places[:SHOWN])}{more})"


@contextlib.contextmanager
def _time_limit() -> Iterator[None]:
    """SECONDS of the alarm, and what was left of the alarm set before (fail_closed's) given back after."""
    def over(signum: int, frame: object) -> None:
        raise _TimeOver

    left = signal.getitimer(signal.ITIMER_REAL)[0]
    started = time.monotonic()
    before = signal.signal(signal.SIGALRM, over)
    signal.setitimer(signal.ITIMER_REAL, min(SECONDS, left / 2) if left else SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
        if left:
            signal.setitimer(signal.ITIMER_REAL, max(left - (time.monotonic() - started), 0.01))


class _Alone:
    """What calls.read answers while one piece is looked at: that piece's code, or none."""

    def __init__(self, reading: Any, sources: tuple) -> None:
        self._reading = reading
        self.sources = sources
        self.imported = ()
        self.startup = ()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._reading, name)


class _Search:
    """One refusal's search, its places put into `found` as they are met."""

    def __init__(self, guard: dict[str, Any], session: str, stop: str, about: tuple, found: list[str]) -> None:
        self._guard = guard
        self._found = found
        self._read = calls.read
        self._target = ""       # the path the refusal names, when it names one
        self._quotes = stop != "closed"     # a word or a line that meets a closed file may be its name
        try:
            self._areas = guard["load_areas"]()
            self._marks = set(guard["load_state"](session)["areas"])
            self._closed = closed_files.ClosedFiles.load(guard["CLOSED"])
            self._quotes_files = True
        except Exception:  # noqa: BLE001 — what cannot be told is not quoted
            self._areas, self._marks, self._closed, self._quotes_files = [], set(), None, False
        self._meets = self._stop(stop, about)

    def _stop(self, stop: str, about: tuple) -> Callable[[str, str], bool]:
        """Whether a command line standing in a folder meets the refusal `stop`, told by the reader that
        refused the call:
            writes (target, marks)         a path the marked session may not write
            removes (target)               a path it may not remove
            kept (what, transcript, marks) a setting, a transcript, a boundary, the guard's clone
            reads (areas beyond its reach) reading inside them, a conversation record that did included
            closed ()                      a closed file
            starts ()                      a Claude Code session"""
        guard = self._guard
        if stop == "writes":
            target, marks = about
            self._target = str(target)

            def refuses(path: Path) -> bool:
                return not guard["may_write"](path, marks, self._areas)

            return lambda line, here: target in guard["named"](line, here)[0] \
                or target in guard["script_argument_orders"](line, here, None, marks, refuses=refuses)[0]
        if stop == "removes":
            target, = about
            self._target = str(target)
            return lambda line, here: target in guard["named"](line, here)[1]
        if stop == "kept":
            what, transcript, marks = about
            return lambda line, here: guard["kept_by"](line, here, transcript, marks) == what or any(
                guard["boundary_refusal"](file, marks) == what
                for file in guard["boundaries_touched"]("Bash", {"command": line}, here, "", transcript))
        if stop == "reads":
            beyond, = about
            return lambda line, here: self._reads(line, here, beyond)
        if stop == "closed":
            table = closed_files.ClosedFiles.load(guard["CLOSED"])
            return lambda line, here: guard["command_reaches_closed"](line, here, table)
        if stop == "starts":
            return lambda line, here: guard["started_claude"](line, here) is not None
        raise ValueError(stop)

    def _reads(self, line: str, here: str, beyond: set[str]) -> bool:
        guard, args = self._guard, {"command": line}
        folder = guard["real"](here)
        beside = guard["guard_tab_reads_files"]("Bash", args, here)
        for path in guard["without_files"](guard["bash_marks"](line, here, self._areas), beside):
            place = guard["real"](path)
            # the folder a line stands in is read by every command: it is no word of the line
            if place != folder and not guard["starts_new_area"](place, self._areas) \
                    and guard["area_of"](path, self._areas) in beyond:
                return True
        return bool(beyond & (guard["remote_marks"](line, here) | guard["record_areas"]("Bash", args, here)
                              | guard["doors_of"]("Bash", args, here, {}).areas))

    # --- the pieces a call runs -----------------------------------------------------------

    def look(self, command: str, cwd: str) -> None:
        pieces = self._pieces(command, cwd)
        if self._fires(command, cwd, None, ""):
            self._command_line(command, cwd)
        for source, here in pieces:
            with contextlib.suppress(Exception):
                self._file(source, here, command, cwd)

    def _pieces(self, command: str, cwd: str) -> list[tuple[Any, str]]:
        """(the code of each file the call runs, the folder it runs in), those the code itself runs included."""
        guard = self._guard
        seen: dict[tuple, tuple[Any, str]] = {}
        waiting, done = [(command, cwd, 0)], set()
        while waiting:
            line, here, depth = waiting.pop(0)
            if (line, here) in done:
                continue
            done.add((line, here))
            inner = []
            for source, where in guard["ran_scripts_with_arguments"](line, here):
                if (source.file, source.program, source.text) not in seen:
                    seen[source.file, source.program, source.text] = (source, where)
                    inner.append((source.program, source.text, where))
            inner += [(program, body, here) for program, body in guard["split_heredocs"](line)[1]]
            for program, code, where in inner if depth < guard["NESTED"] else []:
                lines = [code] if guard["SHELL_CODE"].fullmatch(program) else guard["code_command_lines"](program, code)
                waiting += [(each, where, depth + 1) for each in lines]
        return list(seen.values())

    def _fires(self, command: str, cwd: str, only: Any, text: str) -> bool:
        """Whether the refusal meets the command line when the only file read is `only`, holding `text`
        (None: no file is read)."""
        def read(call: Any) -> _Alone:
            reading = self._read(call)
            if only is None:
                return _Alone(reading, ())
            if only.file is None:
                sources = tuple(dataclasses.replace(each, text=text) for each in reading.sources
                                if each.text == only.text)
            else:
                sources = (dataclasses.replace(only, text=text),) if reading.file == only.file else ()
            return _Alone(reading, sources)

        self._forget()
        calls.read = read
        calls.judging(command, cwd)
        try:
            return self._meets(command, cwd)
        finally:
            calls.read = self._read
            self._forget()

    def _forget(self) -> None:
        """Drop what area-guard kept of the command lines it read: the same line is read again here with
        other code behind it."""
        for kept in list(self._guard.values()):
            code = getattr(getattr(kept, "__wrapped__", None), "__code__", None)
            if code is not None and code.co_varnames[:1] == ("command",) and hasattr(kept, "cache_clear"):
                kept.cache_clear()

    def _file(self, source: Any, here: str, command: str, cwd: str) -> None:
        """The places in the code of one file, put to a command line that runs that file alone."""
        line, folder = command, cwd
        if source.file is not None:
            words = [source.program, str(source.file), *source.arguments]
            if self._read(calls.Call(tuple(words), here)).file == source.file:
                given = "".join(f"{name}={shlex.quote(value)} " for name, value in source.environment)
                line, folder = given + shlex.join(words), here
            if self._closed is not None and self._closed.closes(source.file):
                return

        def fires(text: str) -> bool:
            return self._fires(line, folder, source, text)

        # a path the line itself spells is the command line's place, not the file's
        if self._fires(line, folder, None, "") or not fires(source.text):
            return
        name = "fed code" if source.file is None else self._shortened(source.file)
        # what the command writes or feeds may be copied out of another file: of that, only what the
        # command itself spells is quoted
        on_disk = source.file is not None and not source.written_by_command and self._quotable(source.file)
        spelled = " ".join(command.split())
        self._narrow(name, (self._place(name, number, text, on_disk or text in spelled)
                            for number, text in self._lines(source.program, source.text, fires)))

    def _narrow(self, piece: str, lines: Iterator[str]) -> None:
        """Name the piece, and put its lines where its name stood as they are found: a search that runs
        out of time before the first one still says which piece."""
        self._found.append(piece)
        named: int | None = len(self._found) - 1
        for line in lines:
            if named is None:
                self._found.append(line)
            else:
                self._found[named], named = line, None

    def _place(self, piece: str, number: int, text: str, quoted: bool = True) -> str:
        """A line of a piece of code, its text with it where the refusal may quote it."""
        return f"{piece}:{number}: {text}" if quoted and self._quotes else f"{piece}:{number}"

    def _of_command(self, text: str) -> str:
        """A word or a line of the command line itself."""
        return f"the command line: {text}" if self._quotes else "the command line"

    def _quotable(self, path: Path) -> bool:
        if not self._quotes_files:
            return False
        area = self._guard["area_of"](self._guard["real"](path), self._areas)
        return area in (None, self._guard["EXEMPT"], self._guard["NO_AREA"]) or area in self._marks

    def _shortened(self, path: Path) -> str:
        home = str(self._guard["real"](str(Path.home())))
        text = str(path)
        return f"~{text[len(home):]}" if text.startswith(home + os.sep) else text

    # --- the command line -----------------------------------------------------------------

    def _command_line(self, command: str, cwd: str) -> None:
        """The places in the line itself and in what its heredocs feed."""
        bodies = list(self._guard["read_heredocs"](command))

        def with_bodies(at: int | None, body: str) -> str:
            parts, position = [], 0
            for index, found in enumerate(bodies):
                parts.append(command[position:found.line_end + 1])
                if index == at and body:
                    parts.append(body if body.endswith("\n") else body + "\n")
                position = found.body_end
            return "".join(parts) + command[position:]

        def fires(line: str) -> bool:
            return self._fires(line, cwd, None, "")

        bare = with_bodies(None, "")
        if fires(bare):
            self._words(bare, fires)
            return
        for index, found in enumerate(bodies):
            def fed(body: str, at: int = index) -> bool:
                return fires(with_bodies(at, body))

            body = command[found.line_end + 1:found.body_end]
            if not fed(body):
                continue
            name = "heredoc" if len(bodies) == 1 else f"heredoc {index + 1}"
            program = os.path.basename(found.program)
            self._narrow(name, (self._place(name, number, text) for number, text in self._lines(program, body, fed)))

    def _words(self, line: str, fires: Fires) -> None:
        """The word of a command line without which the refusal is not met; the lines that are enough
        for it by themselves where no one word is."""
        base = os.path.basename(self._target)
        spans = [found.span() for found in WORD.finditer(line)]
        if len(spans) <= MOST_WORDS:
            # the words that look like the path the refusal names are tried first, so the first that the
            # refusal needs is the one named
            def likely(span: tuple[int, int]) -> tuple[bool, bool]:
                word = line[span[0]:span[1]]
                return bool(base) and base in word, "/" in word or "\n" in word

            for first, last in sorted(spans, key=likely, reverse=True):
                if fires(f"{line[:first]}_{line[last:]}"):
                    continue
                word = line[first:last]
                if "\n" not in word or not self._inline(line, word, fires):
                    self._found.append(self._of_command(_quote(word)))
                return
        for _, text in self._lines("sh", line, fires):
            self._found.append(self._of_command(text))

    def _inline(self, line: str, word: str, fires: Fires) -> bool:
        """The lines of code a command line hands a program as one word of several lines (`-c`)."""
        try:
            code = shlex.split(word)[0]
            ast.parse(code)
            program = "python3"
        except (ValueError, IndexError):
            return False
        except SyntaxError:
            program = "sh"
        places = [self._place("-c", number, text) for number, text in self._lines(
            program, code, lambda body: fires(line.replace(word, shlex.quote(body), 1)))]
        self._found.extend(places)
        return bool(places)

    # --- the lines of one piece -----------------------------------------------------------

    def _lines(self, program: str, code: str, fires: Fires) -> Iterator[Place]:
        """The lines of `code` each of which is enough for the refusal, in order."""
        if calls.language_of(program) == "python":
            yield from _python_lines(code, fires)
        elif self._guard["SHELL_CODE"].fullmatch(program):
            spans = [(found.line_end, found.body_end) for found in self._guard["read_heredocs"](code)]
            yield from _text_lines(_logical_lines(code, spans), SHELL_CONTEXT, ":", fires)
        else:
            yield from _text_lines(_logical_lines(code, []), OTHER_CONTEXT, "", fires)


def _quote(text: str) -> str:
    return " ".join(text.split())[:QUOTED]


def _enough(count: int, fires_with: Callable[[frozenset[int]], bool]) -> Iterator[int]:
    """Each of `count` units that meets the refusal by itself, in order: a group that does not is dropped
    whole, so a long file is read a few times and not once a line."""
    def among(group: range) -> Iterator[int]:
        if not group or not fires_with(frozenset(group)):
            return
        if len(group) == 1:
            yield group[0]
            return
        middle = len(group) // 2
        yield from among(group[:middle])
        yield from among(group[middle:])

    yield from among(range(count))


def _logical_lines(code: str, heredocs: list[tuple[int, int]]) -> list[tuple[int, str]]:
    """(the number of its first line, the text) of each line of code, a line continued by a backslash and
    a line that opens a heredoc taken with what follows it."""
    lines, start, position, number = [], 0, 0, 1
    for piece in code.split("\n"):
        position += len(piece)
        held = (len(piece) - len(piece.rstrip("\\"))) % 2 \
            or any(opened <= position < ends for opened, ends in heredocs)
        if not held:
            lines.append((number, code[start:position]))
            number += code[start:position].count("\n") + 1
            start = position + 1
        position += 1
    if start < len(code):
        lines.append((number, code[start:]))
    return lines


def _text_lines(lines: list[tuple[int, str]], context: re.Pattern, blank: str, fires: Fires) -> Iterator[Place]:
    """The lines that act and are each enough: with the other acting lines blanked, so that what names a
    path stays; else, where the other lines meet the refusal alone, each line by itself."""
    acting = [at for at, (_, text) in enumerate(lines) if not context.match(text.split("\n")[0])]

    def beside_the_rest(group: frozenset[int]) -> bool:
        out = {acting[each] for each in range(len(acting)) if each not in group}
        return fires("\n".join(blank if at in out else text for at, (_, text) in enumerate(lines)) + "\n")

    def by_itself(group: frozenset[int]) -> bool:
        return fires("\n".join(lines[at][1] for at in sorted(group)) + "\n")

    met = False
    if not beside_the_rest(frozenset()):
        for each in _enough(len(acting), beside_the_rest):
            met = True
            yield lines[acting[each]][0], _quote(lines[acting[each]][1])
    if not met:
        for at in _enough(len(lines), by_itself):
            yield lines[at][0], _quote(lines[at][1])


def _python_lines(code: str, fires: Fires) -> Iterator[Place]:
    """_text_lines for Python, by statement: what acts is a statement the reader of writes takes to write,
    remove, link or run."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        yield from _text_lines(_logical_lines(code, []), OTHER_CONTEXT, "", fires)
        return
    units = [node for node in ast.walk(tree) if isinstance(node, SIMPLE_STATEMENTS) or type(node) in HEADERS]
    units.sort(key=lambda node: (node.lineno, node.col_offset))
    for at, node in enumerate(units):
        node.unit = at
    imports = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    preamble = "".join(f"{each}\n" for each in imports)
    source = code.split("\n")

    def shown(node: ast.stmt) -> Place:
        last = node.lineno if type(node) in HEADERS else node.end_lineno
        return node.lineno, _quote(" ".join(source[node.lineno - 1:last]))

    def alone(node: ast.stmt) -> str:
        if type(node) not in HEADERS:
            return ast.unparse(node)
        header = copy.copy(node)
        header.body = [ast.Pass()]
        if hasattr(header, "orelse"):
            header.orelse = []
        return ast.unparse(header)

    def acts(node: ast.stmt) -> bool:
        statement = preamble + alone(node)
        writes = code_writes.python
        return bool(writes.written_code(statement) or writes.taken_away_code(statement)
                    or writes.linked_code(statement) or writes.commands_run(statement))

    acting = [node for node in units if acts(node)]

    def beside_the_rest(group: frozenset[int]) -> bool:
        out = {node.unit for at, node in enumerate(acting) if at not in group}
        return fires(_without(tree, out))

    def by_itself(group: frozenset[int]) -> bool:
        return fires(preamble + "".join(f"{alone(units[at])}\n" for at in sorted(group)))

    met = False
    if not beside_the_rest(frozenset()):
        for each in _enough(len(acting), beside_the_rest):
            met = True
            yield shown(acting[each])
    if not met:
        for at in _enough(len(units), by_itself):
            yield shown(units[at])


def _without(tree: ast.Module, out: set[int]) -> str:
    """The code with the statements of the units `out` taken out: a simple one becomes `pass`, a compound
    one loses what its own line does and keeps its body."""
    taken = copy.deepcopy(tree)
    for node in ast.walk(taken):
        for field in ("body", "orelse", "finalbody"):
            statements = getattr(node, field, None)
            if isinstance(statements, list):
                statements[:] = [ast.Pass() if isinstance(each, SIMPLE_STATEMENTS) and each.unit in out else each
                                 for each in statements]
        if type(node) in HEADERS and node.unit in out:
            if HEADERS[type(node)] == "items":
                for item in node.items:
                    item.context_expr = ast.Constant(None)
            else:
                setattr(node, HEADERS[type(node)], ast.Constant(None))
    return ast.unparse(taken)
