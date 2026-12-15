"""Local modules a Python code imports, written into the code as functions it defines (used by python.py).

A call of a function of a module the code imports from a folder of its own (`import helper; helper.keep(path)`)
is a call the reading of a file does not know: the module's body is another file, so every argument is a target.
`with_modules` gives back the code with the functions it calls (and what they need of the module) written in, each
name of the module prefixed with `_L<n>__` so that no name of the code is given a value by it. The reading of that code
binds a function's parameters to the arguments of its calls as it does for a function the code defines, and counts
what is handed to the function only where the body writes it.
"""

from __future__ import annotations

import ast
import re
import sys
import typing
from collections.abc import Callable

from syntax_trees import own_tree, parsed, walked

#: A local module's dotted name with its code, as calls.python_imports gives them for the call being read.
Modules = tuple[tuple[str, str], ...]
#: What is put before the names of a local module the code takes in: `_L1__path` is the `path` of the first module.
LOCAL_PREFIX = re.compile(r"_L\d+__")
#: How many local modules one reading takes in, and the most code one of them may hold.
MAX_LOCAL_MODULES = 8
MAX_LOCAL_MODULE_CODE = 200_000
#: Names that make or change a function where the tree does not show it: a module that has one is not read.
BUILDS_FUNCTIONS = frozenset({"eval", "exec", "compile", "setattr", "delattr", "globals", "locals", "__import__",
                              "importlib", "__dict__", "__globals__", "__builtins__", "modules"})
#: The statements of a module that give names a function of it may use.
MODULE_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom, ast.Assign,
                      ast.AnnAssign, ast.AugAssign)


class Reading(typing.Protocol):
    """What `with_modules` asks of the reading of a code."""

    def dotted_name(self, node: ast.AST) -> str | None:
        """The dotted name a call's function stands for, through the imports of the code (`h.keep` is `helper.keep`)."""

    def binding_count(self, name: str) -> int:
        """How many places of the code bind `name`."""


def unprefixed(name: str) -> str:
    """A name of a local module without the prefix `with_modules` put on it."""
    found = LOCAL_PREFIX.match(name)
    return name[found.end():] if found else name


def with_modules(code: str, modules: Modules, read: Callable[[str], Reading]) -> str | None:
    """`code` with the functions of its local `modules` that it calls written in as functions it defines, so that
    a call of one binds its parameters to the arguments and what it is handed is a target only where the function
    writes it, as for a function of the same file. Each such call names the function written in, and an import of a
    module no name of the code stands for any more is left out. A name of a module's own wears the prefix of the
    module, so that no name of the code is given a value by it.

    Only what a called function needs of a module is written in: the definitions and imports its names lead
    to, and the functions of other modules it calls in turn. A call is left as it is (a call the guard does not
    know, whose arguments are all targets) when the module cannot be read (it is not found, two files may be it,
    it does not parse, it builds names by code: BUILDS_FUNCTIONS), the name is no plain function of it (a class, a
    second definition, a decorator, `*arguments` it takes), the call splats its arguments, or more modules are
    needed than MAX_LOCAL_MODULES. A module of the standard library is never one of them. None when no call
    was written in. `read` gives the reading of a code (its names and bindings)."""
    found = {name: text for name, text in modules if name.split(".")[0] not in sys.stdlib_module_names}
    if not found or LOCAL_PREFIX.search(code):
        return None
    return _Taking(found, read).of(code)


class _LocalModule:
    """One local module, read: its tree, the names its top level gives and the ones a call of the code leads to."""

    def __init__(self, text: str, prefix: str, read: Callable[[str], Reading]) -> None:
        self.text = text
        self.prefix = prefix
        self.tree = parsed(text)
        self.reader = read(text)
        self.walked = walked(self.tree)
        self.top: dict[str, list[int]] = {}        # a name the top level gives -> the places of the statements
        for at, statement in enumerate(self.tree.body):
            if isinstance(statement, MODULE_DEFINITIONS):
                for name in self._given(statement):
                    self.top.setdefault(name, []).append(at)
        self.needed: set[str] = set()
        self.functions = {statement.name for statement in self.tree.body
                          if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
                          and not statement.decorator_list and not statement.args.vararg
                          and not statement.args.kwarg and self.reader.binding_count(statement.name) == 1}
        self.bound = {name for node in self.walked for name in _bound_by(node)}

    @staticmethod
    def _given(statement: ast.stmt) -> list[str]:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return [statement.name]
        if isinstance(statement, ast.Import):
            return [alias.asname or alias.name.split(".")[0] for alias in statement.names]
        if isinstance(statement, ast.ImportFrom):
            return [alias.asname or alias.name for alias in statement.names]
        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
        return [node.id for target in targets for node in ast.walk(target)
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)]

    def readable(self) -> bool:
        """Whether the module is read at all: not too long, no name that builds functions, and no import that
        names a package by its first part (`import a.b` binds `a`, which the prefix cannot follow)."""
        if len(self.text) > MAX_LOCAL_MODULE_CODE or LOCAL_PREFIX.search(self.text):
            return False
        for node in self.walked:
            if isinstance(node, ast.Name) and node.id in BUILDS_FUNCTIONS:
                return False
            if isinstance(node, ast.Attribute) and node.attr in BUILDS_FUNCTIONS:
                return False
            if isinstance(node, ast.Import) and any(alias.asname is None and "." in alias.name
                                                    for alias in node.names):
                return False
        return True


def _bound_by(node: ast.AST) -> list[str]:
    """The names a node binds, as the reading counts bindings."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return [node.id]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return list(node.names)
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return [node.name]
    if isinstance(node, ast.ExceptHandler) and node.name:
        return [node.name]
    if isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
        return [node.name]
    if isinstance(node, ast.MatchMapping) and node.rest:
        return [node.rest]
    if isinstance(node, ast.Import):
        return [alias.asname or alias.name.split(".")[0] for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        return [alias.asname or alias.name for alias in node.names]
    return []


class _Taking:
    """The writing in of local modules (`with_modules`)."""

    def __init__(self, modules: dict[str, str], read: Callable[[str], Reading]) -> None:
        self._texts = modules
        self._read = read
        self._taken: dict[str, _LocalModule | None] = {}      # in the order they were first needed
        self._asked: list[tuple[str, str]] = []

    def of(self, code: str) -> str | None:
        main = own_tree(code)
        calls = self._calls_into_modules(self._read(code), main, parsed(code))
        if not calls:
            return None
        self._asked = [(module, name) for _, module, name in calls]
        self._follow()
        writing = [self._written(module) for module, taken in self._taken.items() if taken is not None and taken.needed]
        for call, module, name in calls:
            call.func = ast.copy_location(ast.Name(id=self._taken[module].prefix + name, ctx=ast.Load()), call.func)
        main.body = [*self._without_unused_imports(main.body), *(statement for each in writing for statement in each)]
        return ast.unparse(ast.fix_missing_locations(main))

    def _module(self, name: str) -> _LocalModule | None:
        if name not in self._taken:
            taken = None
            if name in self._texts and sum(each is not None for each in self._taken.values()) < MAX_LOCAL_MODULES:
                try:
                    candidate = _LocalModule(self._texts[name], f"_L{len(self._taken) + 1}__", self._read)
                    taken = candidate if candidate.readable() else None
                except (SyntaxError, ValueError, RecursionError):
                    taken = None
            self._taken[name] = taken
        return self._taken[name]

    def _calls_into_modules(self, reader: Reading, tree: ast.AST, shared: ast.AST,
                            only: set[int] | None = None) -> list[tuple[ast.Call, str, str]]:
        """The calls of `tree` (the same tree as `shared`, which `reader` has read) of a function of a local module
        that can be written in, with the module's name and the function's."""
        found: list[tuple[ast.Call, str, str]] = []
        for mine, theirs in zip(ast.walk(tree), walked(shared)):
            if isinstance(theirs, ast.Call) and (only is None or id(mine) in only) \
                    and (target := self._function_called(reader, theirs)) is not None:
                found.append((mine, *target))
        return found

    def _function_called(self, reader: Reading, call: ast.Call) -> tuple[str, str] | None:
        if any(isinstance(arg, ast.Starred) for arg in call.args) or any(k.arg is None for k in call.keywords):
            return None
        module, _, name = (reader.dotted_name(call.func) or "").rpartition(".")
        if module in self._texts and (taken := self._module(module)) is not None and name in taken.functions:
            return module, name
        return None

    def _follow(self) -> None:
        """The names of each module the functions asked for lead to, and the functions of other modules they call."""
        while self._asked:
            module, name = self._asked.pop()
            taken = self._taken[module]
            if name in taken.needed:
                continue
            taken.needed.add(name)
            for at in taken.top.get(name, []):
                for node in ast.walk(taken.tree.body[at]):
                    if isinstance(node, ast.Name) and node.id in taken.top:
                        self._asked.append((module, node.id))
                    elif isinstance(node, ast.Call) and (target := self._function_called(taken.reader, node)):
                        self._asked.append(target)

    def _written(self, module: str) -> list[ast.stmt]:
        """The statements of a module that its needed names stand for, with every name of the module's own
        prefixed, and its calls of other modules' functions naming those."""
        taken = self._taken[module]
        tree = own_tree(taken.text)
        body = [tree.body[at] for at in sorted({at for name in taken.needed for at in taken.top.get(name, [])})]
        inside = {id(node) for statement in body for node in ast.walk(statement)}
        calls = self._calls_into_modules(taken.reader, tree, taken.tree, inside)
        prefixer = _Prefixed(taken.prefix, taken.bound)
        body = [prefixer.visit(statement) for statement in body]
        for call, other, name in calls:
            call.func = ast.copy_location(ast.Name(id=self._taken[other].prefix + name, ctx=ast.Load()), call.func)
        return self._without_unused_imports(body)

    def _without_unused_imports(self, body: list[ast.stmt]) -> list[ast.stmt]:
        """`body` without the imports of local modules whose names nothing in it reads any more."""
        read = {node.id for statement in body for node in ast.walk(statement) if isinstance(node, ast.Name)}
        kept: list[ast.stmt] = []
        for statement in body:
            if isinstance(statement, ast.Import):
                statement.names = [alias for alias in statement.names if alias.name not in self._texts
                                   or (alias.asname or alias.name.split(".")[0]) in read]
            elif isinstance(statement, ast.ImportFrom) and not statement.level:
                statement.names = [alias for alias in statement.names if (alias.asname or alias.name) in read
                                   or not (f"{statement.module}.{alias.name}" in self._texts
                                           or statement.module in self._texts)]
            if not isinstance(statement, (ast.Import, ast.ImportFrom)) or statement.names:
                kept.append(statement)
        return kept


class _Prefixed(ast.NodeTransformer):
    """A module's tree with the prefix on every name the module binds (`_bound_by`), on every read of one, and on
    the names of its imports. An import that cannot be followed (a relative one, `*`, `__future__`) is a `pass`:
    the names it would bind are none the reading knows."""

    def __init__(self, prefix: str, bound: set[str]) -> None:
        self._prefix = prefix
        self._bound = bound

    def _put(self, name: str) -> str:
        return self._prefix + name if name in self._bound else name

    def visit_Name(self, node: ast.Name) -> ast.AST:
        node.id = self._put(node.id)
        return node

    def visit_arg(self, node: ast.arg) -> ast.AST:
        self.generic_visit(node)
        node.arg = self._put(node.arg)
        return node

    def _definition(self, node: ast.AST) -> ast.AST:
        self.generic_visit(node)
        node.name = self._put(node.name)
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _definition

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.AST:
        self.generic_visit(node)
        if node.name:
            node.name = self._put(node.name)
        return node

    def visit_Global(self, node: ast.Global) -> ast.AST:
        node.names = [self._put(name) for name in node.names]
        return node

    visit_Nonlocal = visit_Global

    def visit_MatchAs(self, node: ast.MatchAs) -> ast.AST:
        self.generic_visit(node)
        if node.name:
            node.name = self._put(node.name)
        return node

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node: ast.MatchMapping) -> ast.AST:
        self.generic_visit(node)
        if node.rest:
            node.rest = self._put(node.rest)
        return node

    def visit_Import(self, node: ast.Import) -> ast.AST:
        for alias in node.names:
            alias.asname = self._prefix + (alias.asname or alias.name)
        return node

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST:
        if node.level or node.module == "__future__" or any(alias.name == "*" for alias in node.names):
            return ast.copy_location(ast.Pass(), node)
        for alias in node.names:
            alias.asname = self._prefix + (alias.asname or alias.name)
        return node
