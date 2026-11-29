"""Whether Python code walks under folders, and which, for the entry guard (`area-guard.py`,
walked_reads): such a folder is read as every file under it, as a folder given to a recursive grep is.

A call that goes down into folders (`os.walk`, `os.fwalk`, a path's `walk` and `rglob`,
`shutil.copytree`, `shutil.make_archive`, a recursive `glob.glob`) walks whatever the code does with
what it finds. A call that lists one level (`os.listdir`, `os.scandir`, `iterdir`, a glob) walks
when the code also reads what files hold (an `open`, `read_text`, `read_bytes`, a copy of a file):
alone it gives names.

The folders walked are the ones those calls are pointed at, composed from what the code holds
(path_values): the folder handed to the call, the path a method is called on, a glob's fixed front
(what stands before its first glob character). Where one of them cannot be composed, or a walking
call is handed on without being called, what the code walks is not all told, and the caller judges
by every folder the code names.

The code is read as a syntax tree, so an imported name is the call it stands for (`from os import
walk`) and another module's function of the same name is not (`ast.walk`). Code that does not parse
is read by the names it calls. Nothing here touches a file.
"""

from __future__ import annotations

import ast
import os
import re
import warnings
from typing import NamedTuple

import path_values

DESCENDING = frozenset({"os.walk", "os.fwalk", "shutil.copytree", "shutil.make_archive"})
DESCENDING_METHODS = frozenset({"walk", "rglob"})
GLOBS = frozenset({"glob.glob", "glob.iglob"})
LISTING = frozenset({"os.listdir", "os.scandir"}) | GLOBS
LISTING_METHODS = frozenset({"iterdir", "glob"})
#: Calls that read what a file holds, besides every function and method named `open`.
READING = frozenset({"open", "shutil.copy", "shutil.copy2", "shutil.copyfile"})
READING_METHODS = frozenset({"open", "read_text", "read_bytes"})
#: Calls that move the code, after which a relative path is not read from where the command stands.
MOVING = frozenset({"os.chdir", "contextlib.chdir"})
#: Where each function takes the folder it walks: (its place among the arguments, its keyword,
#: what it walks when it is handed none).
FOLDER_ARGUMENT = {"os.walk": (0, "top", None), "os.fwalk": (0, "top", "."), "shutil.copytree": (0, "src", None),
                   "os.listdir": (0, "path", "."), "os.scandir": (0, "path", ".")}
GLOB_CHARACTER = re.compile(r"[*?\[]")
#: A call in code that does not parse: the dot of a method, and the name as it stands.
CALLED = re.compile(r"(\.?)\b([A-Za-z_][\w.]*)\s*\(")
RECURSIVE_GLOB = re.compile(r"\brecursive\s*=\s*True\b|\*\*[/'\"]")


class Walk(NamedTuple):
    """What code walks: the folders its walking calls are pointed at, as far as they can be composed
    (a relative one is read from the folder the code runs in), and whether those are all of them."""

    folders: tuple[str, ...]
    complete: bool


def walk_of(code: str) -> Walk | None:
    """What the code walks (see the module's docstring), or None when it walks nothing."""
    tree = _parsed(code)
    if tree is None:
        called = {(bool(dot) or "." in name, name) for dot, name in CALLED.findall(code)}
        functions = {name for _, name in called}
        methods = {name.rsplit(".", 1)[-1] for is_method, name in called if is_method}
        walks = _walks(functions, methods, bool(RECURSIVE_GLOB.search(code)))
        return Walk((), False) if walks else None
    imported = _imports(tree)
    values = path_values.PathValues(tree, imported)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    functions: set[str] = set()
    methods: set[str] = set()
    named: list[tuple[ast.AST, str | None, str | None]] = []      # (the node, a function's name, a method's)
    for node in ast.walk(tree):
        function = method = None
        if isinstance(node, ast.Name):
            function = imported.get(node.id, node.id)
        elif isinstance(node, ast.Attribute):
            # `pathlib.Path.walk(folder)` is the path's method, called through its class.
            name = values.dotted(node)
            if name is None or name.startswith("pathlib."):
                method = node.attr
            else:
                function = name
        else:
            continue
        functions.update([function] if function else [])
        methods.update([method] if method else [])
        named.append((node, function, method))
    recursive = any(values.dotted(call.func) in GLOBS and _recurses(call) for call in calls)
    if not _walks(functions, methods, recursive):
        return None
    reads = _reads(functions, methods)
    walking = DESCENDING | GLOBS | (LISTING if reads else frozenset())
    walking_methods = DESCENDING_METHODS | (LISTING_METHODS if reads else frozenset())
    called = {id(call.func): call for call in calls}
    folders: list[str] = []
    complete = True
    pointed = 0
    for node, function, method in named:
        if not (function in walking or method in walking_methods):
            continue
        call = called.get(id(node))
        if call is None:
            complete = False          # handed on as a value: what it is pointed at is not in the code
            continue
        if function in GLOBS and not reads and not _recurses(call):
            continue                  # a glob that gives names, in code whose other glob goes down
        found = _pointed_at(call, function, method, values)
        pointed += 1
        if found is None:
            complete = False
        else:
            folders += sorted(found)
    if functions & MOVING:
        complete = complete and all(os.path.isabs(folder) for folder in folders)
    return Walk(tuple(dict.fromkeys(folders)), complete and pointed > 0)


def running_code(code: str) -> str:
    """The code without what never runs and names nothing it works with: its comments, and the
    strings that stand alone as statements (docstrings). Code that does not parse is given whole."""
    tree = _parsed(code)
    if tree is None:
        return code
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            statements = getattr(node, field, None)
            if isinstance(statements, list) and statements:
                kept = [statement for statement in statements if not _bare_string(statement)]
                statements[:] = kept or [ast.Pass()]
    try:
        return ast.unparse(tree)
    except (ValueError, RecursionError):
        return code


def fixed_front(pattern: str) -> str:
    """The folder a glob starts in: its names up to the first that holds a glob character (`.` when
    the first one does), or the whole pattern when none does."""
    names = pattern.split("/")
    at = next((at for at, name in enumerate(names) if GLOB_CHARACTER.search(name)), len(names))
    return "/".join(names[:at]) or ("/" if pattern.startswith("/") else ".")


def _walks(functions: set[str], methods: set[str], recursive: bool) -> bool:
    if recursive or functions & DESCENDING or methods & DESCENDING_METHODS:
        return True
    return bool((functions & LISTING or methods & LISTING_METHODS) and _reads(functions, methods))


def _reads(functions: set[str], methods: set[str]) -> bool:
    return bool(functions & READING or methods & READING_METHODS
                or any(name.endswith(".open") for name in functions))


def _pointed_at(call: ast.Call, function: str | None, method: str | None,
                values: path_values.PathValues) -> frozenset[str] | None:
    """The folders a walking call is pointed at, or None when they cannot be composed."""
    if any(isinstance(arg, ast.Starred) for arg in call.args) or any(k.arg is None for k in call.keywords):
        return None

    def argument(at: int | None, keyword: str) -> ast.expr | None:
        """What the call is handed at the place `at` (None: by keyword alone) or as `keyword`."""
        if at is not None and len(call.args) > at:
            return call.args[at]
        return next((k.value for k in call.keywords if k.arg == keyword), None)

    def composed(node: ast.expr | None, otherwise: str | None = None) -> frozenset[str] | None:
        if node is None:
            return None if otherwise is None else frozenset({otherwise})
        return values.of(node)

    if function in FOLDER_ARGUMENT:
        at, keyword, otherwise = FOLDER_ARGUMENT[function]
        return composed(argument(at, keyword), otherwise)
    if function == "shutil.make_archive":
        root, base = composed(argument(2, "root_dir"), "."), composed(argument(3, "base_dir"), ".")
        return None if root is None or base is None else \
            frozenset(os.path.normpath(os.path.join(one, other)) for one in root for other in base)
    if function in GLOBS:
        pattern, root = composed(argument(0, "pathname")), composed(argument(None, "root_dir"), "")
        return None if pattern is None or root is None else \
            frozenset(fixed_front(os.path.join(one, other)) for one in root for other in pattern)
    # A path's method: called on the path, or through its class with the path handed first.
    through_class = values.dotted(call.func) is not None
    receiver = argument(0, "self") if through_class else call.func.value
    base = composed(receiver)
    if method != "glob" or base is None:
        return base
    pattern = composed(argument(1 if through_class else 0, "pattern"))
    return base if pattern is None else \
        frozenset(fixed_front(os.path.join(one, other)) for one in base for other in pattern)


def _parsed(code: str) -> ast.Module | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _imports(tree: ast.Module) -> dict[str, str]:
    """The dotted name each name an import binds stands for."""
    imported: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                imported[alias.asname or top] = alias.name if alias.asname else top
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                imported[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return imported


def _bare_string(statement: ast.AST) -> bool:
    return isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) \
        and isinstance(statement.value.value, str)


def _recurses(call: ast.Call) -> bool:
    """Whether a call of `glob.glob` / `glob.iglob` goes down: `recursive=` given anything but
    False, or a `**` in what it is handed."""
    if any(keyword.arg == "recursive" and not (isinstance(keyword.value, ast.Constant) and not keyword.value.value)
           for keyword in call.keywords):
        return True
    return any(isinstance(part, ast.Constant) and isinstance(part.value, str) and "**" in part.value
               for part in ast.walk(call))
