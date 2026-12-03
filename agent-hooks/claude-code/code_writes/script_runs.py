"""The files a call that starts a program from a list of words runs as code: area-guard.py's reading of
Python code (python.py) takes such a file for code, not for a place the code writes.

A `subprocess` call handed the words of one program as a list written out in the call
(`subprocess.run([sys.executable, "-u", str(PLACE)])`) starts it without a shell, so each word is one
argument and the first is the program. Two forms run code:

- an interpreter (`sys.executable`, `python3`, `bash`, `sh`, `zsh`, by name or by path) and, past its options,
  a file the code puts together as an absolute path (`script_run`): the file is code the interpreter runs.
  The commands the code runs (`python.commands_run`) read it as `python3 <file>` typed into a command
  line, so what it writes is judged, and it is no target of its own;
- a shell given `-c <code>` and words after the code (`sourced_words`): the code is a command line of its
  own, and a word it only sources (`. "$1"`) is a file the shell reads, not one it writes.

Every other call, word and form stays as python.py counts it: a call that gives its words another way (a
name, `args=`, `shell=`, `executable=`), a program the guard does not know, and a word the code does not
put together as an absolute path.
"""

from __future__ import annotations

import ast
import os
import posixpath
import re
import shlex
from collections.abc import Callable
from typing import NamedTuple

import script_files

#: The calls of `subprocess` handed the words of one program in a list: the first word is the program, the rest
#: are what it is handed. Only these are read for the file a program runs (script_run, sourced_words).
RUNS_LISTED_PROGRAM = frozenset({"subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call",
                                 "subprocess.check_output"})
#: The keywords of such a call that change which program runs or how it reads its words.
CHANGES_PROGRAM = frozenset({"shell", "executable"})
#: A shell's `-c` among its other letters (`-c`, `-ec`).
SHELL_CODE_FLAG = re.compile(r"-[A-Za-z]*c")
#: A word the shell's code is handed after it: `$1`, `${1}`, `"$@"`, `$*`, `${!n}`, and `$0`.
POSITIONAL_WORD = re.compile(r"\$\{?[0-9@*!]")
#: A word handed to the shell's own `.` or `source` at the start of a command: the shell reads the file it
#: names as code and writes nothing to it.
SOURCED_WORD = re.compile(
    r"(?:^|[;&|({\n]|\b(?:then|do|else))\s*(?:\.|source)\s+(?P<word>\"?\$(?:\d|\{\d\})\"?)(?![\w$])", re.M)
#: A shell's `eval`, which runs text the words may hold.
EVALUATES = re.compile(r"\beval\b")
#: `Path.home()`, as the code names it.
HOME_FOLDER = frozenset({"pathlib.Path.home", "Path.home"})
#: How many names and operators deep a path is followed to the strings it is made of.
MAX_PATH_DEPTH = 8
#: What stands in the word list for a word the code does not hold, where an option's place is told.
UNKNOWN_WORD = "\0"


class _ScriptRun(NamedTuple):
    """The file a call starts an interpreter on: the word of the list that names it, the interpreter as a
    command line writes it, and the path the word stands for."""
    word: ast.expr
    program: str
    path: str


class ScriptRuns:
    """Reads the calls of one piece of Python code for the files they run as code. The reader of the code
    (python.py) hands in how it names things: the dotted name of a call's function, the values each name was
    given and the tree, whose parameters stand for what their callers give."""

    def __init__(self, dotted: Callable[[ast.AST], str | None], values: dict[str, list[ast.AST]],
                 tree: ast.AST, path_makers: frozenset[str]) -> None:
        self._dotted = dotted
        self._values = values
        self._parameters = {node.arg for node in ast.walk(tree) if isinstance(node, ast.arg)}
        self._path_makers = path_makers

    def words_read_as_code(self, call: ast.Call) -> list[ast.expr]:
        """The words of `call` that name a file the program it starts reads as code, not one it writes:
        the file an interpreter is handed (script_run), and the words a shell's code only sources
        (sourced_words)."""
        run = self.script_run(call)
        return [run.word] if run is not None else self.sourced_words(call)

    def command_words(self, call: ast.Call, line: ast.List | ast.Tuple, words: list[str]) -> list[str]:
        """`words`, the command line `call` runs as commands_run writes it, with what it reads as code
        written in: the file an interpreter runs in the place of its word (`python3 /abs/file.py`), and in a
        shell's code the path of each word it sources in the place of `"$1"` (`bash -c '. /abs/file && f'`), so
        that the readers of a command line read the file as they read one typed there. A word the code does
        not put together as a path stays as it is."""
        if not call.args or line is not call.args[0]:
            return words
        if (run := self.script_run(call)) is not None:
            words[0], words[line.elts.index(run.word)] = run.program, run.path
        elif self.sourced_words(call):
            words[2] = SOURCED_WORD.sub(lambda m: self._sourced_path(m, line.elts), words[2])
        return words

    def _sourced_path(self, sourced: re.Match[str], words: list[ast.expr]) -> str:
        """`sourced`, a `. "$N"` of the shell's code, with the word `$N` stands for written in as a quoted path,
        or as it is when the code does not hold that word as a path."""
        position = 3 + int(re.search(r"\d", sourced["word"])[0])       # words: shell, -c, code, then $0, $1, ...
        path = self._path(words[position]) if position < len(words) else None
        if path is None:
            return sourced[0]
        before, after = sourced.start("word") - sourced.start(), sourced.end("word") - sourced.start()
        return sourced[0][:before] + shlex.quote(path) + sourced[0][after:]

    def script_run(self, call: ast.Call) -> _ScriptRun | None:
        """The file `call` starts an interpreter on, or None: a `subprocess` call handed the words of a
        program literally as a list (`[sys.executable, "-u", str(PLACE)]`), whose first word is an
        interpreter and whose first word after its options is a file the code puts together as an
        absolute path. The commands run (commands_run) read that file as the code it holds, as they
        do for `python3 <file>` typed in a command; a word the code does not hold is not read as a file."""
        words = self._listed_words(call)
        program = self._interpreter(words[0]) if words else None
        if words is None or program is None:
            return None
        arguments = [self._text(word) for word in words[1:]]
        at = script_files.file_position(program, [UNKNOWN_WORD if word is None else word for word in arguments])
        if at is None or None in arguments[:at]:
            return None
        path = self._path(words[1 + at])
        return _ScriptRun(words[1 + at], program, path) if path is not None else None

    def sourced_words(self, call: ast.Call) -> list[ast.expr]:
        """The words after the code of `[sh, "-c", code, ...]` when the code uses none of them but to
        source them (`. "$1"`): a shell reads a file it sources and writes nothing to it. Empty when
        the code writes through a word (`> "$1"`), hands them on (`"$@"`), or evaluates text."""
        words = self._listed_words(call)
        if words is None or len(words) < 4 or script_files.kind_of(self._interpreter(words[0]) or "") != "shell":
            return []
        flag, code = self._text(words[1]), self._text(words[2])
        if flag is None or code is None or not SHELL_CODE_FLAG.fullmatch(flag):
            return []
        sourcing_only = not POSITIONAL_WORD.search(SOURCED_WORD.sub("", code)) and not EVALUATES.search(code)
        return words[3:] if sourcing_only else []

    def _listed_words(self, call: ast.Call) -> list[ast.expr] | None:
        """The words of the list a `subprocess` call is handed as its first argument, written out in the
        call, or None for another call, another way to hand them, a keyword that changes the program
        (`shell=`, `executable=`) or a word that stands for many (`*words`)."""
        first = call.args[0] if call.args else None
        if (self._dotted(call.func) not in RUNS_LISTED_PROGRAM or not isinstance(first, (ast.List, ast.Tuple))
                or not first.elts or any(isinstance(word, ast.Starred) for word in first.elts)
                or any(keyword.arg is None or keyword.arg in CHANGES_PROGRAM for keyword in call.keywords)):
            return None
        return first.elts

    def _interpreter(self, word: ast.expr) -> str | None:
        """The program a word names when it is a shell or Python: `python3` for `sys.executable`, else
        the string the word is."""
        if self._dotted(word) == "sys.executable":
            return "python3"
        text = self._text(word)
        return text if text and script_files.kind_of(text) in ("python", "shell") else None

    def _text(self, node: ast.expr) -> str | None:
        """The string `node` is when the code writes it out, else None."""
        node = self._known_value(node)
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def _path(self, node: ast.expr) -> str | None:
        """The absolute path `node` stands for when the code puts it together out of strings, the home
        folder and path functions (`str(Path.home() / "a" / "b.py")`, `os.path.join(DIR, "b.py")`), else None."""
        path = self._joined(node, 0)
        return path if path is not None and os.path.isabs(path) else None

    def _joined(self, node: ast.expr, depth: int) -> str | None:
        """The text `node` is made of as a path (`_path` asks that it be absolute), or None where the code
        does not hold a part of it."""
        node = self._known_value(node)
        if depth > MAX_PATH_DEPTH:
            return None
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
            left, right = self._joined(node.left, depth + 1), self._joined(node.right, depth + 1)
            if left is None or right is None:
                return None
            return posixpath.join(left, right) if isinstance(node.op, ast.Div) else left + right
        if not isinstance(node, ast.Call) or node.keywords:
            return None
        if isinstance(node.func, ast.Attribute) and node.func.attr == "expanduser" and not node.args:
            base = self._joined(node.func.value, depth + 1)
            return None if base is None else os.path.expanduser(base)
        name = self._dotted(node.func)
        if name in HOME_FOLDER and not node.args:
            return os.path.expanduser("~")
        parts = [self._joined(arg, depth + 1) for arg in node.args]
        if not parts or None in parts:
            return None
        if name in self._path_makers or name == "posixpath.join":
            return posixpath.join(*parts)
        if len(parts) == 1 and name in ("str", "os.fspath"):
            return parts[0]
        return os.path.expanduser(parts[0]) if len(parts) == 1 and name == "posixpath.expanduser" else None

    def _known_value(self, node: ast.expr) -> ast.expr:
        """`node`, or the one value a name standing for it was given; a parameter stands for what its
        callers give, which the code may not hold."""
        seen: set[str] = set()
        while (isinstance(node, ast.Name) and node.id not in seen and node.id not in self._parameters
               and len(self._values.get(node.id, [])) == 1):
            seen.add(node.id)
            node = self._values[node.id][0]
        return node
