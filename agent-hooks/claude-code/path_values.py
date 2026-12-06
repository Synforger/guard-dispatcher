"""The paths an expression of Python code stands for, composed from what the code holds, for
code_walks (the folders a walk is pointed at). Nothing here touches a file.

What composes: a string; the home folder (`Path.home()`, `expanduser`, `HOME` of the environment)
and the folder the code runs in (`Path.cwd()`, `os.getcwd()`: `.`); a path made of parts (`Path(a, b)`,
`os.path.join`, `joinpath`, `/`); the default behind a value of the environment (`a or b`,
`os.environ.get(name, b)`); and a name, for every value the code gives it: an assignment, a loop over
a list the code writes out, the argument a call of a function of the code hands its parameter.
Anything else -- a value only the run knows (`sys.argv`, `__file__`, what a call returns) -- composes
to nothing, and so does a name given one such value among others.
"""

from __future__ import annotations

import ast
import itertools
import os
from typing import NamedTuple

#: The most paths one expression is followed to, and the most parts of the code read to get there:
#: more is taken for what cannot be composed. Names given paths made of one another could otherwise
#: be followed more ways than a hook has time for.
MAX_PATHS = 64
MAX_STEPS = 2000
PATH_MAKERS = frozenset({"pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath", "pathlib.PurePosixPath"})
JOINS = frozenset({"os.path.join", "posixpath.join"})
#: Calls that give back the path they are handed, spelled another way.
SAME_PATH = frozenset({"str", "os.fspath", "os.path.realpath", "os.path.abspath", "os.path.normpath"})
SAME_PATH_METHODS = frozenset({"resolve", "absolute"})
ENVIRONMENT_READS = frozenset({"os.environ.get", "os.getenv"})
#: Calls that give back the elements of the list they are handed.
SAME_ELEMENTS = frozenset({"sorted", "reversed", "list", "tuple", "set"})
#: Methods that put more into a list than the code writes out.
GROWING_METHODS = frozenset({"append", "extend", "insert", "add", "update"})

Paths = frozenset[str] | None


class Element(NamedTuple):
    """A loop's name: it is given each element of `of`."""

    of: ast.expr


class PathValues:
    """The paths the expressions of one tree of code stand for (see the module's docstring)."""

    def __init__(self, tree: ast.Module, imported: dict[str, str]) -> None:
        """`imported` gives the dotted name each name an import binds stands for."""
        self._imported = imported
        self._values: dict[str, list[ast.expr | Element | None]] = {}      # None: a value that cannot be told
        self._grown: set[str] = set()
        self._steps = 0
        self._read_assignments(tree)
        self._read_parameters(tree)

    def of(self, node: ast.expr) -> Paths:
        """The paths `node` stands for, or None when they cannot all be composed."""
        self._steps = 0
        return self._of(node, frozenset())

    def dotted(self, node: ast.AST) -> str | None:
        """The dotted name of something read off an imported module (`osp.walk` -> `os.walk`), or None
        for anything of a value."""
        if isinstance(node, ast.Name):
            return self._imported.get(node.id)
        if isinstance(node, ast.Attribute) and (base := self.dotted(node.value)) is not None:
            return f"{base}.{node.attr}"
        return None

    def _of(self, node: ast.expr, following: frozenset[str]) -> Paths:
        """`of`, `following` the names being followed, so a name given a path made of itself ends there."""
        self._steps += 1
        if self._steps > MAX_STEPS:
            return None
        if isinstance(node, ast.Constant):
            return frozenset({node.value}) if isinstance(node.value, str) else None
        if isinstance(node, ast.Name):
            return self._of_name(node.id, following)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return self._joined([node.left, node.right], following)
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            # The last one is the default; what stands before it counts as far as it can be told.
            *before, default = [self._of(value, following) for value in node.values]
            return None if default is None else default.union(*(paths for paths in before if paths is not None))
        if isinstance(node, ast.Subscript) and self.dotted(node.value) == "os.environ":
            return self._home() if isinstance(node.slice, ast.Constant) and node.slice.value == "HOME" else None
        if isinstance(node, ast.Call):
            return self._of_call(node, following)
        return None

    def _of_name(self, name: str, following: frozenset[str]) -> Paths:
        values = self._values.get(name)
        if name in following or not values:
            return None
        found: set[str] = set()
        for value in values:
            if isinstance(value, Element):
                elements = self._elements(value.of, following | {name})
                parts = None if elements is None else [self._of(each, following | {name}) for each in elements]
            else:
                parts = None if value is None else [self._of(value, following | {name})]
            if parts is None or any(part is None for part in parts):
                return None
            found.update(*parts)
        return frozenset(found) if len(found) <= MAX_PATHS else None

    def _elements(self, node: ast.expr, following: frozenset[str]) -> list[ast.expr] | None:
        """The elements of a list the code writes out, or None."""
        self._steps += 1
        if self._steps > MAX_STEPS:
            return None
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return None if any(isinstance(each, ast.Starred) for each in node.elts) else list(node.elts)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in SAME_ELEMENTS \
                and len(node.args) == 1:
            return self._elements(node.args[0], following)
        if isinstance(node, ast.Name) and node.id not in following and node.id not in self._grown:
            lists = [self._elements(value, following | {node.id}) if isinstance(value, ast.expr) else None
                     for value in self._values.get(node.id, [])]
            if lists and all(each is not None for each in lists):
                return list(itertools.chain(*lists))
        return None

    def _of_call(self, call: ast.Call, following: frozenset[str]) -> Paths:
        if any(isinstance(arg, ast.Starred) for arg in call.args):
            return None
        name = self.dotted(call.func)
        if name is None and isinstance(call.func, ast.Name) and call.func.id == "str":
            name = "str"
        args = list(call.args)
        if name == "pathlib.Path.home":
            return self._home()
        if name in ("pathlib.Path.cwd", "os.getcwd"):
            return frozenset({"."})
        if name in PATH_MAKERS and not call.keywords:
            return self._joined(args, following) if args else frozenset({"."})
        if name in JOINS and args:
            return self._joined(args, following)
        if name in SAME_PATH and len(args) == 1:
            return self._of(args[0], following)
        if name == "os.path.expanduser" and len(args) == 1:
            return self._expanded(self._of(args[0], following))
        if name in ENVIRONMENT_READS and args:
            if isinstance(args[0], ast.Constant) and args[0].value == "HOME":
                return self._home()
            default = args[1] if len(args) > 1 else next((k.value for k in call.keywords if k.arg == "default"), None)
            return None if default is None else self._of(default, following)
        if name is None and isinstance(call.func, ast.Attribute):
            method, receiver = call.func.attr, call.func.value
            if method == "joinpath":
                return self._joined([receiver, *args], following)
            if method == "expanduser" and not args:
                return self._expanded(self._of(receiver, following))
            if method in SAME_PATH_METHODS:
                return self._of(receiver, following)
        return None

    def _joined(self, parts: list[ast.expr], following: frozenset[str]) -> Paths:
        choices = [self._of(part, following) for part in parts]
        if any(choice is None for choice in choices):
            return None
        found = frozenset(os.path.join(*pieces) for pieces in
                          itertools.islice(itertools.product(*choices), MAX_PATHS + 1))
        return found if len(found) <= MAX_PATHS else None

    def _home(self) -> frozenset[str]:
        return frozenset({os.path.expanduser("~")})

    def _expanded(self, paths: Paths) -> Paths:
        return None if paths is None else frozenset(os.path.expanduser(path) for path in paths)

    def _read_assignments(self, tree: ast.Module) -> None:
        told: set[int] = set()       # the names whose value the loop below reads
        for node in ast.walk(tree):
            pairs: list[tuple[ast.expr, ast.expr | Element]] = []
            if isinstance(node, ast.Assign):
                pairs = [(target, node.value) for target in node.targets]
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                pairs = [(node.target, node.value)]
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                pairs = [(node.target, Element(node.iter))]
            for target, value in pairs:
                if isinstance(target, ast.Name):
                    told.add(id(target))
                    self._values.setdefault(target.id, []).append(value)
        for node in ast.walk(tree):
            untold: list[str] = []
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)) and id(node) not in told:
                untold = [node.id]
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                untold = [alias.asname or alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                untold = list(node.names)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                untold = [node.name]
            elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
                untold = [node.name]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr in GROWING_METHODS and isinstance(node.func.value, ast.Name):
                self._grown.add(node.func.value.id)
            elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) \
                    and isinstance(node.value, ast.Name):
                self._grown.add(node.value.id)
            for name in untold:
                self._values.setdefault(name, []).append(None)

    def _read_parameters(self, tree: ast.Module) -> None:
        """Give each parameter what the calls of its function hand it. A function the code also hands
        on as a value, decorates, keeps in a class or never calls is handed what cannot be told."""
        nodes = list(ast.walk(tree))
        calls = [node for node in nodes if isinstance(node, ast.Call)]
        called = {id(call.func) for call in calls}
        handed_on = {node.id for node in nodes
                     if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and id(node) not in called}
        methods = {id(each) for node in nodes if isinstance(node, ast.ClassDef) for each in node.body}
        for node in nodes:
            if isinstance(node, ast.Lambda):
                for parameter in ast.walk(node.args):
                    if isinstance(parameter, ast.arg):
                        self._values.setdefault(parameter.arg, []).append(None)
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            own = [call for call in calls if isinstance(call.func, ast.Name) and call.func.id == node.name]
            open_ended = not own or node.name in handed_on or node.decorator_list or id(node) in methods \
                or any(isinstance(arg, ast.Starred) for call in own for arg in call.args) \
                or any(keyword.arg is None for call in own for keyword in call.keywords)
            positional = [*node.args.posonlyargs, *node.args.args]
            first_default = len(positional) - len(node.args.defaults)
            defaults = {parameter.arg: value for parameter, value in
                        zip(positional[first_default:], node.args.defaults)}
            defaults |= {parameter.arg: value for parameter, value in
                         zip(node.args.kwonlyargs, node.args.kw_defaults) if value is not None}
            for at, parameter in enumerate([*positional, *node.args.kwonlyargs]):
                values = self._values.setdefault(parameter.arg, [])
                if open_ended:
                    values.append(None)
                    continue
                for call in own:
                    given = call.args[at] if at < min(len(call.args), len(positional)) else \
                        next((k.value for k in call.keywords if k.arg == parameter.arg), None)
                    values.append(given if given is not None else defaults.get(parameter.arg))
            for parameter in (node.args.vararg, node.args.kwarg):
                if parameter is not None:
                    self._values.setdefault(parameter.arg, []).append(None)
