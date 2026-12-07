"""The files a call that starts a program from a list of words runs as code: area-guard.py's reading of
Python code (python.py) takes such a file for code, not for a place the code writes.

A `subprocess` call handed the words of one program as a list written out in the call
(`subprocess.run([sys.executable, "-u", str(PLACE)])`) starts it without a shell, so each word is one
argument and the first is the program. Two forms run code:

- an interpreter (`sys.executable`, or `python3`, `bash`, `sh`, `zsh` by a bare name, never by a path) and, past
  its options, a file the code puts together as an absolute path (`script_run`): the file is code the
  interpreter runs. The commands the code runs (`python.commands_run`) read it as `python3 <file>` typed into a
  command line, so what it writes is judged, and it is no target of its own;
- a shell given exactly `-c '. "$1"'`, or `-c '. "$1" && <function>'`, and one word after the `_` that stands
  for `$0` (`sourced_files`): the code is a command line of its own that reads the file as code and writes
  nothing to it.

Both are read only while nothing can have changed which program a name starts, which file `~` is under, or
what the shell loads first (`_kept`): the code does not assign to an attribute of `sys`, `subprocess` or `os`,
does not touch the environment except by reading a variable, does not evaluate or import by a name it builds,
and the call gives no `env=`; the command lines around it set no variable of command_variables.WATCHED and, if
typed, assign, export, source or loop over none. A path made from the environment (`os.environ.get(K) or X`)
is no path the code puts together: the environment of the hook and of the shell that runs the command may
differ. A file larger than MAX_FILE_BYTES is not read (the cost of reading it is the guard's, per call).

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

import command_variables
import script_files

#: The calls of `subprocess` handed the words of one program in a list: the first word is the program, the rest
#: are what it is handed. Only these are read for the file a program runs (script_run, sourced_files).
RUNS_LISTED_PROGRAM = frozenset({"subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call",
                                 "subprocess.check_output"})
#: The keywords of such a call that change which program runs, how it reads its words or what it is given.
CHANGES_PROGRAM = frozenset({"shell", "executable", "env"})
#: The one shell code that only reads the file it is handed: `. "$1"`, then optionally `&& <function>`.
SOURCES_ONLY = re.compile(r'\. "\$1"(?: && [A-Za-z_][A-Za-z0-9_:]*)?')
#: The words of such a call: the shell, `-c`, the code, `$0`, and the one file `$1`.
SOURCING_WORD_COUNT = 5
#: Where the file stands in them.
SOURCED_POSITION = 4
#: The modules whose attributes the code must not assign to (`subprocess.run = ...`, `sys.executable = ...`).
KEPT_MODULES = frozenset({"sys", "subprocess", "os"})
#: The attributes that must not be assigned on any name, since the module they belong to may be held by another.
KEPT_ATTRIBUTES = frozenset({"executable", "run", "Popen", "call", "check_call", "check_output", "environ"})
#: What the code must not name: it evaluates, imports or reaches the namespace by a name it builds, or holds the
#: modules table. Read from the reader (python.py) as DYNAMIC and `__import__`.
KEPT_NAMES = frozenset({"sys.modules", "importlib.import_module", "importlib.__import__", "runpy.run_path",
                        "runpy.run_module"})
#: The calls that change the environment of the program that makes them.
ENVIRONMENT_CHANGES = frozenset({"os.putenv", "os.unsetenv", "os.environ.setdefault", "os.environ.pop",
                                 "os.environ.update", "os.environ.clear", "os.environ.popitem"})
#: `Path.home()`, as the code names it.
HOME_FOLDER = frozenset({"pathlib.Path.home", "Path.home"})
#: How many names and operators deep a path is followed to the strings it is made of.
MAX_PATH_DEPTH = 8
#: What stands in the word list for a word the code does not hold, where an option's place is told.
UNKNOWN_WORD = "\0"
#: The largest file read as the code a program runs. A larger one (the guard's own hook is 250 KB) costs the
#: hook more than a call may, and stays a place the code writes.
MAX_FILE_BYTES = 65536


class _ScriptRun(NamedTuple):
    """The file a call starts an interpreter on: the word of the list that names it, the interpreter as a
    command line writes it, and the path the word stands for."""
    word: ast.expr
    program: str
    path: str


class ScriptRuns:
    """Reads the calls of one piece of Python code for the files they run as code. The reader of the code
    (python.py) hands in how it names things: the dotted name of a call's function, the values each name was
    given, the tree, the builtins that evaluate (`dynamic`), whose parameters stand for what their callers
    give. `set_variables` are the variables the command lines around the code set (command_variables)."""

    def __init__(self, dotted: Callable[[ast.AST], str | None], values: dict[str, list[ast.AST]],
                 tree: ast.AST, path_makers: frozenset[str], dynamic: frozenset[str],
                 set_variables: frozenset[str] = frozenset()) -> None:
        self._dotted = dotted
        self._values = values
        self._parameters = {node.arg for node in ast.walk(tree) if isinstance(node, ast.arg)}
        self._path_makers = path_makers
        self._dynamic = dynamic | {"__import__"}
        self._tree = tree
        self._set_variables = set_variables
        self._is_kept: bool | None = None       # read on first use: the reader binds names after this

    def words_read_as_code(self, call: ast.Call) -> list[ast.expr]:
        """The words of `call` that name a file the program it starts reads as code, not one it writes:
        the file an interpreter is handed (script_run), and the word a shell's code only sources
        (sourced_words)."""
        run = self.script_run(call)
        return [run.word] if run is not None else self.sourced_words(call)

    def command_words(self, call: ast.Call, line: ast.List | ast.Tuple, words: list[str]) -> list[str]:
        """`words`, the command line `call` runs as commands_run writes it, with what it reads as code
        written in: the file an interpreter runs in the place of its word (`python3 /abs/file.py`), and in a
        shell's code the path of the file it sources in the place of `"$1"` (`bash -c '. /abs/file && f'`),
        so that the readers of a command line read the file as they read one typed there."""
        if not call.args or line is not call.args[0]:
            return words
        if (run := self.script_run(call)) is not None:
            words[0], words[line.elts.index(run.word)] = run.program, run.path
        elif files := self.sourced_files(call):
            words[2] = words[2].replace('"$1"', shlex.quote(files[SOURCED_POSITION]), 1)
        return words

    def script_run(self, call: ast.Call) -> _ScriptRun | None:
        """The file `call` starts an interpreter on, or None: a `subprocess` call handed the words of a
        program literally as a list (`[sys.executable, "-u", str(PLACE)]`), whose first word is an
        interpreter and whose first word after its options is a file the code puts together as an
        absolute path. The commands run (commands_run) read that file as the code it holds, as they
        do for `python3 <file>` typed in a command; a word the code does not hold is not read as a file."""
        words = self._listed_words(call)
        program = self._interpreter(words[0]) if words else None
        if words is None or program is None or not self._kept():
            return None
        arguments = [self._text(word) for word in words[1:]]
        at = script_files.file_position(program, [UNKNOWN_WORD if word is None else word for word in arguments])
        if at is None or None in arguments[:at]:
            return None
        path = self._path(words[1 + at])
        return _ScriptRun(words[1 + at], program, path) if path is not None and self._is_read(path) else None

    def sourced_words(self, call: ast.Call) -> list[ast.expr]:
        """The word after the code of `[sh, "-c", code, "_", file]` that the code sources and the readers read
        as code (sourced_files)."""
        words = self._listed_words(call) or []
        return [words[position] for position in self.sourced_files(call)]

    def sourced_files(self, call: ast.Call) -> dict[int, str]:
        """The file a shell's code sources from the word after it (`[sh, "-c", ". \"$1\" && f", "_", file]`),
        by the word's place in the list, the absolute path the code puts together, when the readers read it as
        code. Empty for any other flag, code or number of words: then every word counts as a place the code
        writes, as does a word whose file is not read."""
        words = self._listed_words(call)
        if (words is None or len(words) != SOURCING_WORD_COUNT or not self._kept()
                or script_files.kind_of(self._interpreter(words[0]) or "") != "shell"):
            return {}
        flag, code = self._text(words[1]), self._text(words[2])
        if flag != "-c" or code is None or not SOURCES_ONLY.fullmatch(code):
            return {}
        path = self._path(words[SOURCED_POSITION])
        return {SOURCED_POSITION: path} if path is not None and self._is_read(path) else {}

    @staticmethod
    def _is_read(path: str) -> bool:
        """Whether the readers read the file at `path` as code, and it is not larger than MAX_FILE_BYTES."""
        try:
            if os.path.getsize(path) > MAX_FILE_BYTES:
                return False
        except OSError:
            pass            # a file the command line being judged writes is no file of the disk
        return script_files.reads_as_code(path)

    def _listed_words(self, call: ast.Call) -> list[ast.expr] | None:
        """The words of the list a `subprocess` call is handed as its first argument, written out in the
        call, or None for another call, another way to hand them, a keyword that changes the program
        (`shell=`, `executable=`) or what it is given (`env=`), or a word that stands for many (`*words`)."""
        first = call.args[0] if call.args else None
        if (self._dotted(call.func) not in RUNS_LISTED_PROGRAM or not isinstance(first, (ast.List, ast.Tuple))
                or not first.elts or any(isinstance(word, ast.Starred) for word in first.elts)
                or any(keyword.arg is None or keyword.arg in CHANGES_PROGRAM for keyword in call.keywords)):
            return None
        return first.elts

    def _interpreter(self, word: ast.expr) -> str | None:
        """The program a word names when it is a shell or Python started by a name the shell would look up
        (not a path): `python3` for `sys.executable`, else the string the word is."""
        if self._dotted(word) == "sys.executable":
            return "python3"
        text = self._text(word)
        return text if text and "/" not in text and script_files.kind_of(text) in ("python", "shell") else None

    def _kept(self) -> bool:
        """Whether nothing around the code can have changed which program a name starts, where `~` is, or what
        a program loads before its file (see the module's docstring)."""
        if self._is_kept is None:
            self._is_kept = self._variables_kept() and self._code_kept()
        return self._is_kept

    def _variables_kept(self) -> bool:
        """Whether the command lines around the code leave the variables of command_variables.WATCHED alone."""
        return not ({command_variables.ALL} | command_variables.WATCHED) & self._set_variables

    def _code_kept(self) -> bool:
        """Whether the code leaves `sys`, `subprocess`, `os` and its environment alone, and evaluates nothing."""
        parents = {id(child): parent for parent in ast.walk(self._tree) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(self._tree):
            if isinstance(node, ast.Name) and node.id in self._dynamic:
                return False
            if isinstance(node, ast.Attribute) and (node.attr == "__dict__" or self._reassigns(node)):
                return False
            if isinstance(node, (ast.Name, ast.Attribute)):
                name = self._dotted(node)
                if name in KEPT_NAMES or (name == "os.environ" and not self._is_read_only(node, parents)):
                    return False
            if isinstance(node, ast.Call) and self._dotted(node.func) in ENVIRONMENT_CHANGES | self._dynamic:
                return False
        return True

    def _reassigns(self, node: ast.Attribute) -> bool:
        """Whether `node` is an attribute the code assigns, augments or deletes, of one of KEPT_MODULES (or a
        name that may stand for one: KEPT_ATTRIBUTES)."""
        if isinstance(node.ctx, ast.Load):
            return False
        base = self._dotted(node.value)
        return node.attr in KEPT_ATTRIBUTES or (base is not None and base.split(".")[0] in KEPT_MODULES)

    @staticmethod
    def _is_read_only(environment: ast.AST, parents: dict[int, ast.AST]) -> bool:
        """Whether `environment` (`os.environ`) is only read: `.get(...)`, `[key]` read, or `key in`."""
        parent = parents.get(id(environment))
        if isinstance(parent, ast.Attribute):
            call = parents.get(id(parent))
            return parent.attr == "get" and isinstance(call, ast.Call) and call.func is parent
        if isinstance(parent, ast.Subscript):
            return isinstance(parent.ctx, ast.Load) and parent.value is environment
        return isinstance(parent, ast.Compare)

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
        does not hold a part of it. A variable of the environment is not held."""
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
