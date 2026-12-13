"""The paths an expression of Python code stands for, composed from what the code holds, for
code_walks (the folders a walk is pointed at). Nothing here touches a file.

What composes: a string; the home folder (`Path.home()`, `expanduser`, `HOME` of the environment)
and the folder the code runs in (`Path.cwd()`, `os.getcwd()`: `.`); a path made of parts (`Path(a, b)`,
`os.path.join`, `joinpath`, `/`); the default behind a value of the environment (`a or b`,
`os.environ.get(name, b)`); a new temporary folder (`tempfile.mkdtemp`, the `.name` of a
`tempfile.TemporaryDirectory`, the name it gives `with ... as`) as a name made of the prefix, eight
`X`s and the suffix, in `dir` or in the folder of `$TMPDIR` (else `/tmp`: `tempfile.gettempdir()`);
and a name, for every value the code gives it: an assignment, a loop over a list the code writes
out, the argument a call of a function of the code hands its parameter.
Anything else -- a value only the run knows (`sys.argv`, `__file__`, what a call returns) -- composes
to nothing, and so does a name given one such value among others. So does a path that leaves a new
temporary folder by a `..`: the folder is not there when the code is read, so where it leads is not.

Composed widely, three more do: strings put one after another (`a + b`, an f-string without a
conversion or a format), the elements of a list a comprehension makes, and a name a comprehension
binds as that comprehension's own, as in Python, whatever the code gives the same spelling elsewhere.
code_walks asks for this where the narrow composition gives nothing, and reads what it finds besides
every folder the code names, never in their place: a walk composed this way may not be all the code
reaches (`glob.glob(a + "/*")` gives the folders of `a`, which the code may then read under).

What it all stands on -- the folder the code runs in, the home, the folder of temporary folders and the
environment -- is read as the code finds it. Code that rewrites one of them (`os.chdir`, `tempfile.tempdir =`,
`os.environ[...] =`, a function put in the place of `Path.home`) stands on another: a composition that uses
it composes to nothing, wherever in the code the rewrite is, since the order is not followed.
"""

from __future__ import annotations

import ast
import itertools
import os
from collections.abc import Callable
from typing import NamedTuple

from syntax_trees import walked_of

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
#: What a new temporary folder's name is made of: `tempfile.mkdtemp(suffix, prefix, dir)` and the same
#: three of `tempfile.TemporaryDirectory`, in this order. The name has eight random characters, here `X`s.
FRESH_FOLDER_PARAMETERS = ("suffix", "prefix", "dir")
DEFAULT_FRESH_PREFIX = "tmp"
FRESH_FOLDER_RANDOM_PART = "XXXXXXXX"
DEFAULT_TEMPORARY_FOLDER = "/tmp"
#: Calls that give back the elements of the list they are handed.
SAME_ELEMENTS = frozenset({"sorted", "reversed", "list", "tuple", "set"})
#: Comprehensions that give a list of what one expression makes for each value of their names.
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.GeneratorExp)
#: What an f-string's value carries when no conversion (`!r`) is asked for.
NO_CONVERSION = -1
#: Methods that put more into a list than the code writes out.
GROWING_METHODS = frozenset({"append", "extend", "insert", "add", "update"})

#: The bases a composition stands on, by the call or the name whose value is the base. Rewriting one of
#: these, or the module or class it is read off, rewrites the base.
BASE_OF = {
    "os.getcwd": "cwd", "pathlib.Path.cwd": "cwd",
    "os.path.expanduser": "home", "posixpath.expanduser": "home",
    "pathlib.Path.home": "home", "pathlib.Path.expanduser": "home",
    "tempfile.tempdir": "tempdir", "tempfile.mkdtemp": "tempdir", "tempfile.gettempdir": "tempdir",
    "tempfile.TemporaryDirectory": "tempdir",
    "os.environ": "environ", "os.environ.get": "environ", "os.getenv": "environ",
}
#: Calls that move the folder the code runs in.
MOVING_CALLS = frozenset({"os.chdir", "os.fchdir", "contextlib.chdir"})
#: Calls that write the environment, and the names of its values the home and the temporary folders are read from.
ENVIRONMENT_WRITES = frozenset({"os.environ.update", "os.environ.setdefault", "os.environ.pop",
                                "os.environ.popitem", "os.environ.clear", "os.putenv", "os.unsetenv"})
HOME_VARIABLES = ("HOME",)
TEMPORARY_FOLDER_VARIABLES = ("TMPDIR", "TEMP", "TMP")
#: Stands for every name of the environment, when the code does not tell which it writes.
EVERY_VARIABLE = "*"

Paths = frozenset[str] | None


class Element(NamedTuple):
    """A loop's name: it is given each element of `of`."""

    of: ast.expr


#: What the code gives one name. None: a value that cannot be told.
Given = list[ast.expr | Element | None]


class PathValues:
    """The paths the expressions of one tree of code stand for (see the module's docstring)."""

    def __init__(self, tree: ast.Module, imported: dict[str, str], *, widely: bool = False) -> None:
        """`imported` gives the dotted name each name an import binds stands for. `widely` composes the
        three forms more the module's docstring names."""
        self._imported = imported
        self._widely = widely
        self._rewrites = _Rewrites(tree, self.dotted)
        self._values: dict[str, Given] = {}
        self._own: dict[int, Given] = {}      # by the id of a name read inside the comprehension that binds it
        self._grown: set[str] = set()
        self._steps = 0
        self._unsolved_by_rewrites = 0      # how many times a base the code rewrites made a composition give up
        self._read_assignments(tree)
        if widely:
            self._read_comprehensions(tree)
        self._read_parameters(tree)

    def of(self, node: ast.expr) -> Paths:
        """The paths `node` stands for, or None when they cannot all be composed."""
        self._steps = 0
        found = self._of(node, frozenset())
        if found is None or any(self._leaves_fresh_folder(path) for path in found):
            return None
        # A relative path is read from the folder the code runs in, which this code moves.
        return self._given_up() if self._rewrites.cwd() and not all(os.path.isabs(path) for path in found) else found

    def dotted(self, node: ast.AST) -> str | None:
        """The dotted name of something read off an imported module (`osp.walk` -> `os.walk`), or None
        for anything of a value."""
        if isinstance(node, ast.Name):
            return self._imported.get(node.id)
        if isinstance(node, ast.Attribute) and (base := self.dotted(node.value)) is not None:
            return f"{base}.{node.attr}"
        return None

    def _of(self, node: ast.expr, following: frozenset[int]) -> Paths:
        """`of`, `following` the names being followed (by the id of what each is given), so a name given
        a path made of itself ends there."""
        self._steps += 1
        if self._steps > MAX_STEPS:
            return None
        if isinstance(node, ast.Constant):
            return frozenset({node.value}) if isinstance(node.value, str) else None
        if isinstance(node, ast.Name):
            return self._of_name(node, following)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return self._joined([node.left, node.right], following)
        if self._widely and isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return self._strung([node.left, node.right], following)
        if self._widely and isinstance(node, ast.JoinedStr):
            return self._strung(node.values, following)
        if self._widely and isinstance(node, ast.FormattedValue):
            # A conversion or a format writes the value another way than it stands.
            if node.conversion != NO_CONVERSION or node.format_spec is not None:
                return None
            return self._of(node.value, following)
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            # The last one is the default; what stands before it counts as far as it can be told.
            given_up = self._unsolved_by_rewrites
            *before, default = [self._of(value, following) for value in node.values]
            # A value that gave up for a rewritten base is a value the code gives: it is not the default's to cover.
            if default is None or self._unsolved_by_rewrites != given_up:
                return None
            return default.union(*(paths for paths in before if paths is not None))
        if isinstance(node, ast.Subscript) and self.dotted(node.value) == "os.environ":
            return self._home() if isinstance(node.slice, ast.Constant) and node.slice.value == "HOME" else None
        if isinstance(node, ast.Call):
            return self._of_call(node, following)
        if isinstance(node, ast.Attribute) and node.attr == "name":
            return self._of_directory_name(node.value, following)
        return None

    def _given(self, name: ast.Name) -> Given:
        """What the code gives the name where it is read: a comprehension's own values inside it, else
        every value the code gives the spelling."""
        return self._own.get(id(name), self._values.get(name.id, []))

    def _of_name(self, name: ast.Name, following: frozenset[int]) -> Paths:
        values = self._given(name)
        if not values or id(values) in following:
            return None
        following = following | {id(values)}
        found: set[str] = set()
        for value in values:
            if isinstance(value, Element):
                elements = self._elements(value.of, following)
                parts = None if elements is None else [self._of(each, following) for each in elements]
            else:
                parts = None if value is None else [self._of(value, following)]
            if parts is None or any(part is None for part in parts):
                return None
            found.update(*parts)
        return frozenset(found) if len(found) <= MAX_PATHS else None

    def _elements(self, node: ast.expr, following: frozenset[int]) -> list[ast.expr] | None:
        """The expressions that make the elements of a list the code writes out (widely: or makes by a
        comprehension), or None."""
        self._steps += 1
        if self._steps > MAX_STEPS:
            return None
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return None if any(isinstance(each, ast.Starred) for each in node.elts) else list(node.elts)
        if self._widely and isinstance(node, COMPREHENSIONS):
            # Its one expression stands for every element: the comprehension's names are given each of their values.
            return [node.elt]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in SAME_ELEMENTS \
                and len(node.args) == 1:
            return self._elements(node.args[0], following)
        if isinstance(node, ast.Name) and node.id not in self._grown:
            values = self._given(node)
            if id(values) in following:
                return None
            lists = [self._elements(value, following | {id(values)}) if isinstance(value, ast.expr) else None
                     for value in values]
            if lists and all(each is not None for each in lists):
                return list(itertools.chain(*lists))
        return None

    def _of_call(self, call: ast.Call, following: frozenset[int]) -> Paths:
        if any(isinstance(arg, ast.Starred) for arg in call.args):
            return None
        name = self.dotted(call.func)
        if name is None and isinstance(call.func, ast.Name) and call.func.id == "str":
            name = "str"
        args = list(call.args)
        if name == "pathlib.Path.home":
            return self._home()
        if name in ("pathlib.Path.cwd", "os.getcwd"):
            return self._given_up() if self._rewrites.cwd() else frozenset({"."})
        if name == "tempfile.mkdtemp":
            return self._of_fresh_folder(call, following)
        if name == "tempfile.gettempdir" and not args and not call.keywords:
            return self._given_up() if self._rewrites.tempdir() else self._temporary_folder()
        if name in PATH_MAKERS and not call.keywords:
            return self._joined(args, following) if args else frozenset({"."})
        if name in JOINS and args:
            return self._joined(args, following)
        if name in SAME_PATH and len(args) == 1:
            return self._of(args[0], following)
        if name == "os.path.expanduser" and len(args) == 1:
            return self._expanded(self._of(args[0], following))
        if name in ENVIRONMENT_READS and args:
            variable = args[0].value if isinstance(args[0], ast.Constant) and isinstance(args[0].value, str) else None
            if variable == "HOME":
                return self._home()
            if self._rewrites.environment(variable):
                return self._given_up()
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

    def _of_directory_name(self, receiver: ast.expr, following: frozenset[int]) -> Paths:
        """The `.name` of a `tempfile.TemporaryDirectory(...)`, written out or given to a name."""
        if isinstance(receiver, ast.Name):
            values = self._given(receiver)
            if not values or not all(isinstance(value, ast.Call) for value in values):
                return None
            names = [self._of_directory_name(value, following) for value in values]
            if any(each is None for each in names):
                return None
            found = frozenset().union(*names)
            return found if len(found) <= MAX_PATHS else None
        if isinstance(receiver, ast.Call) and self.dotted(receiver.func) == "tempfile.TemporaryDirectory":
            return self._of_fresh_folder(receiver, following)
        return None

    def _of_fresh_folder(self, call: ast.Call, following: frozenset[int]) -> Paths:
        """The new folder a call of `tempfile.mkdtemp` / `tempfile.TemporaryDirectory` makes: in `dir`,
        and when none is given, in the temporary folder."""
        if self._rewrites.tempdir():
            return self._given_up()
        given: dict[str, ast.expr] = dict(zip(FRESH_FOLDER_PARAMETERS, call.args))
        for keyword in call.keywords:
            if keyword.arg is None:
                return None
            if keyword.arg in FRESH_FOLDER_PARAMETERS:
                given[keyword.arg] = keyword.value
        defaults = {"suffix": "", "prefix": DEFAULT_FRESH_PREFIX}
        suffixes, prefixes = (self._given_or(given.get(name), defaults[name], following)
                              for name in ("suffix", "prefix"))
        parents = self._temporary_folder() if self._is_none(given.get("dir")) else self._of(given["dir"], following)
        if suffixes is None or prefixes is None or parents is None:
            return None
        found = frozenset(os.path.join(parent, prefix + FRESH_FOLDER_RANDOM_PART + suffix) for parent, prefix, suffix
                          in itertools.islice(itertools.product(parents, prefixes, suffixes), MAX_PATHS + 1))
        return found if len(found) <= MAX_PATHS else None

    def _given_or(self, node: ast.expr | None, default: str, following: frozenset[int]) -> Paths:
        """The strings `node` stands for, or `default` when no value or `None` is given."""
        return frozenset({default}) if self._is_none(node) else self._of(node, following)

    def _leaves_fresh_folder(self, path: str) -> bool:
        """Whether a path goes by a `..` after the name of a new temporary folder, which is not there to follow."""
        names = path.split("/")
        at = next((at for at, name in enumerate(names) if FRESH_FOLDER_RANDOM_PART in name), len(names))
        return ".." in names[at + 1:]

    def _is_none(self, node: ast.expr | None) -> bool:
        return node is None or (isinstance(node, ast.Constant) and node.value is None)

    def _temporary_folder(self) -> frozenset[str]:
        return frozenset({os.path.normpath(os.environ.get("TMPDIR") or DEFAULT_TEMPORARY_FOLDER)})

    def _joined(self, parts: list[ast.expr], following: frozenset[int]) -> Paths:
        """The paths made of the parts, each under the one before, as `os.path.join` puts them."""
        return self._combined(parts, following, lambda pieces: os.path.join(*pieces))

    def _strung(self, parts: list[ast.expr], following: frozenset[int]) -> Paths:
        """The strings made of the parts, each after the one before."""
        return self._combined(parts, following, "".join)

    def _combined(self, parts: list[ast.expr], following: frozenset[int],
                  combine: Callable[[tuple[str, ...]], str]) -> Paths:
        """What `combine` makes of every choice of one value for each part, or None."""
        choices = [self._of(part, following) for part in parts]
        if any(choice is None for choice in choices):
            return None
        found = frozenset(combine(pieces) for pieces in
                          itertools.islice(itertools.product(*choices), MAX_PATHS + 1))
        return found if len(found) <= MAX_PATHS else None

    def _home(self) -> Paths:
        return self._given_up() if self._rewrites.home() else frozenset({os.path.expanduser("~")})

    def _expanded(self, paths: Paths) -> Paths:
        if paths is not None and self._rewrites.home():
            return self._given_up()
        return None if paths is None else frozenset(os.path.expanduser(path) for path in paths)

    def _given_up(self) -> None:
        """What a composition is when it stands on a base the code rewrites: nothing."""
        self._unsolved_by_rewrites += 1
        return None

    def _read_assignments(self, tree: ast.Module) -> None:
        told: set[int] = set()       # the names whose value the loop below reads
        for node in walked_of(tree, ast.Assign, ast.AnnAssign, ast.NamedExpr, ast.comprehension, ast.For,
                              ast.AsyncFor, ast.With, ast.AsyncWith):
            pairs: list[tuple[ast.expr, ast.expr | Element]] = []
            if isinstance(node, ast.Assign):
                pairs = [(target, node.value) for target in node.targets]
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                pairs = [(node.target, node.value)]
            elif self._widely and isinstance(node, ast.comprehension):
                # Its names are its own: _read_comprehensions gives them.
                told.update(id(each) for each in ast.walk(node.target) if isinstance(each, ast.Name))
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                pairs = [(node.target, Element(node.iter))]
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                # `with TemporaryDirectory() as d` gives `d` the directory's name.
                pairs = [(item.optional_vars, ast.Attribute(value=item.context_expr, attr="name", ctx=ast.Load()))
                         for item in node.items if item.optional_vars is not None]
            for target, value in pairs:
                if isinstance(target, ast.Name):
                    told.add(id(target))
                    self._values.setdefault(target.id, []).append(value)
        for node in walked_of(tree, ast.Name, ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.FunctionDef,
                              ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar,
                              ast.Call, ast.Subscript):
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

    def _read_comprehensions(self, tree: ast.Module) -> None:
        """Give the names each comprehension binds their values, where the comprehension reads them."""
        # `ast.walk` comes to a comprehension before the ones inside it, so an inner one's names win.
        for node in walked_of(tree, *COMPREHENSIONS, ast.DictComp):
            own: dict[str, Given] = {}
            for generator in node.generators:
                if isinstance(generator.target, ast.Name):
                    own.setdefault(generator.target.id, []).append(Element(generator.iter))
                    continue
                for each in ast.walk(generator.target):
                    if isinstance(each, ast.Name) and isinstance(each.ctx, ast.Store):
                        own.setdefault(each.id, []).append(None)
            # What the first loop goes over is read outside the comprehension.
            outside = {id(each) for each in ast.walk(node.generators[0].iter)}
            for each in ast.walk(node):
                if isinstance(each, ast.Name) and each.id in own and id(each) not in outside:
                    self._own[id(each)] = own[each.id]

    def _read_parameters(self, tree: ast.Module) -> None:
        """Give each parameter what the calls of its function hand it. A function the code also hands
        on as a value, decorates, keeps in a class or never calls is handed what cannot be told."""
        calls = walked_of(tree, ast.Call)
        called = {id(call.func) for call in calls}
        handed_on = {node.id for node in walked_of(tree, ast.Name)
                     if isinstance(node.ctx, ast.Load) and id(node) not in called}
        methods = {id(each) for node in walked_of(tree, ast.ClassDef) for each in node.body}
        named: dict[str, list[ast.Call]] = {}       # a name -> the calls of it
        for call in calls:
            if isinstance(call.func, ast.Name):
                named.setdefault(call.func.id, []).append(call)
        for node in walked_of(tree, ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef):
            if isinstance(node, ast.Lambda):
                for parameter in ast.walk(node.args):
                    if isinstance(parameter, ast.arg):
                        self._values.setdefault(parameter.arg, []).append(None)
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            own = named.get(node.name, [])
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


class _Rewrites:
    """Which of the bases a composition stands on (see BASE_OF) one tree of code rewrites: counted once,
    from every rewrite in the tree, whether it stands before or after what it reaches."""

    def __init__(self, tree: ast.Module, dotted: Callable[[ast.AST], str | None]) -> None:
        """`dotted` gives the dotted name of what is read off an imported module."""
        self._dotted = dotted
        self._bases: set[str] = set()
        self._variables: set[str] = set()      # names of the environment the code writes, or EVERY_VARIABLE
        for node in walked_of(tree, ast.Attribute, ast.Name, ast.Subscript, ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef, ast.Call):
            if isinstance(node, (ast.Attribute, ast.Name, ast.Subscript)) \
                    and isinstance(node.ctx, (ast.Store, ast.Del)):
                self._read_target(node)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self._replace(self._dotted(ast.Name(id=node.name, ctx=ast.Load())))
            elif isinstance(node, ast.Call):
                self._read_call(node)

    def cwd(self) -> bool:
        """Whether the folder the code runs in is moved, or what tells it is put another."""
        return "cwd" in self._bases

    def home(self) -> bool:
        """Whether the home is put another way: what tells it, or `HOME` of the environment."""
        return "home" in self._bases or self.environment(*HOME_VARIABLES)

    def tempdir(self) -> bool:
        """Whether the folder temporary folders are made in is put another way, or what makes them."""
        return "tempdir" in self._bases or self.environment(*TEMPORARY_FOLDER_VARIABLES)

    def environment(self, *names: str | None) -> bool:
        """Whether the value of any of these names of the environment is written (None: a name that is not told)."""
        return bool(self._variables) and (EVERY_VARIABLE in self._variables or None in names
                                          or any(name in self._variables for name in names))

    def _read_target(self, node: ast.Attribute | ast.Name | ast.Subscript) -> None:
        """A name, an attribute or an item that is given a value or deleted."""
        if isinstance(node, ast.Subscript):
            if self._dotted(node.value) == "os.environ":
                self._variables.add(self._variable(node.slice))
            return
        self._replace(self._dotted(node))

    def _read_call(self, call: ast.Call) -> None:
        name = self._dotted(call.func)
        if name in MOVING_CALLS:
            self._bases.add("cwd")
        elif name in ENVIRONMENT_WRITES:
            self._variables.update(self._written_variables(name, call))
        elif isinstance(call.func, ast.Name) and call.func.id in ("setattr", "delattr") and call.args:
            target = self._dotted(call.args[0])
            attribute = call.args[1] if len(call.args) > 1 else None
            if target is not None:
                named = isinstance(attribute, ast.Constant) and isinstance(attribute.value, str)
                self._replace(f"{target}.{attribute.value}" if named else target)

    def _written_variables(self, name: str, call: ast.Call) -> set[str]:
        """The names of the environment a call of `os.environ.update` and the like writes."""
        if name in ("os.environ.popitem", "os.environ.clear"):
            return {EVERY_VARIABLE}
        if name != "os.environ.update":
            return {self._variable(call.args[0]) if call.args else EVERY_VARIABLE}
        written = {EVERY_VARIABLE if keyword.arg is None else keyword.arg for keyword in call.keywords}
        if call.args:
            given = call.args[0]
            written |= {self._variable(key) if key is not None else EVERY_VARIABLE for key in given.keys} \
                if isinstance(given, ast.Dict) else {EVERY_VARIABLE}
        return written

    def _variable(self, node: ast.expr) -> str:
        """The name of the environment a node spells, or EVERY_VARIABLE."""
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else EVERY_VARIABLE

    def _replace(self, name: str | None) -> None:
        """Count every base read off `name` (or off a name below it) as rewritten."""
        for base_name, base in BASE_OF.items():
            if name is not None and (base_name == name or base_name.startswith(name + ".")):
                if base == "environ":
                    self._variables.add(EVERY_VARIABLE)
                else:
                    self._bases.add(base)
