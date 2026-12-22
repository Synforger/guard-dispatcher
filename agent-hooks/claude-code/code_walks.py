"""Whether Python code walks under folders, and which, for the entry guard (`area-guard.py`,
walked_reads): such a folder is read as every file under it, as a folder given to a recursive grep is.

A call that goes down into folders (`os.walk`, `os.fwalk`, a path's `walk` and `rglob`,
`shutil.copytree`, `shutil.make_archive`, a recursive `glob.glob`) walks whatever the code does with
what it finds. A call that lists one level (`os.listdir`, `os.scandir`, `iterdir`, a glob) walks
when the code goes down with it, pointing a listing at what a listing gave (nested_listings), or
when the code also reads what files hold (an `open`, `read_text`, `read_bytes`, a copy of a file, a
call that opens a document, a program it starts): alone it gives names.

What is walked is what those calls are pointed at, composed from what the code holds (path_values):
the folder handed to the call, the path a method is called on. A glob that goes down (a `**` in its
pattern, `recursive=`) walks the folder it starts in (its fixed front: what stands before its first
glob character). One that does not go down walks no folder: its pattern is given, for the caller to
match against the files, as a glob a command names is. The folder the code runs in is given as any
other (`.`, `Path.cwd()`: `is_run_folder` tells it). Where what a call is pointed at cannot be
composed, or a walking call is handed on without being called, what the code walks is not all told,
and the caller judges by every folder the code names as well. What such a call is pointed at when
composed widely (path_values) is given besides.

The code is read as a syntax tree, so an imported name is the call it stands for (`from os import
walk`) and another module's function of the same name is not (`ast.walk`). Code that does not parse
is read by the names it calls. Nothing here touches a file.
"""

from __future__ import annotations

import ast
import functools
import os
import re
from collections.abc import Iterable
from typing import NamedTuple

import nested_listings
import path_values
import text_reads
from programs import registry
from syntax_trees import own_tree, parsed, walked_of

PYTHON = "python"


# What the program table says of the calls of Python's code (programs/python/): the calls that walk down into
# a folder (`os.walk`, `Path.rglob`), those that list one level, the globs among them, the calls that read what a
# file holds besides every function and method named `open` (the copies of a file, the calls that open a document, a
# table or an archive, and those that start a program, which may be handed the files to read), and the names that
# calls that read begin with (`pandas.read_csv`, `pd.read_excel`).
def _descending() -> frozenset[str]:
    return registry.calls_with(["walks"], language=PYTHON, descends=True)


def _descending_methods() -> frozenset[str]:
    return registry.methods_with(["walks"], language=PYTHON, descends=True)


def _globs() -> frozenset[str]:
    return registry.calls_with(["walks"], language=PYTHON, glob=True)


def _listing() -> frozenset[str]:
    return registry.calls_with(["walks"], language=PYTHON, lists=True)


def _listing_methods() -> frozenset[str]:
    return registry.methods_with(["walks"], language=PYTHON, lists=True)


def _reading() -> frozenset[str]:
    return registry.calls_with(["reads"], language=PYTHON, reads_file=True, prefix=None)


def _reading_prefixes() -> tuple[str, ...]:
    return tuple(sorted(registry.calls_with(["reads"], language=PYTHON, reads_file=True, prefix=True)))


def _reading_methods() -> frozenset[str]:
    return registry.methods_with(["reads"], language=PYTHON, reads_file=True)


#: Calls that move the code, after which a relative path is not read from where the command stands.
MOVING = frozenset({"os.chdir", "contextlib.chdir"})


def _folder_argument(function: str) -> tuple[int, str, str | None] | None:
    """Where a function takes the folder it walks: (its place among the arguments, its keyword,
    what it walks when it is handed none), or None for a function that takes none."""
    for entry in registry.entries(function, "walks", language=PYTHON):
        if "argument" in entry:
            return entry["argument"], entry["keyword"], entry.get("default")
    return None


GLOB_CHARACTER = re.compile(r"[*?\[]")
#: A call in code that does not parse: the dot of a method, and the name as it stands.
CALLED = re.compile(r"(\.?)\b([A-Za-z_][\w.]*)\s*\(")
RECURSIVE_GLOB = re.compile(r"\brecursive\s*=\s*True\b|\*\*[/'\"]")
#: Code that holds the home folder: what gives it, the variable that names it, or a string that opens with `~`.
HOLDS_HOME = re.compile(r"""\bexpanduser\b|\bexpandvars\b|\.home\s*\(|\bHOME\b|['"]~""")


class Walk(NamedTuple):
    """What code walks, as far as it can be composed (a relative path is read from the folder the code
    runs in): the folders it reads every file under, the patterns of the globs that go down into none,
    whether those are all there is, and whether a call of it reads through the symlinks below them."""

    folders: tuple[str, ...]
    patterns: tuple[str, ...]
    complete: bool
    follows: bool = False


class Pointed(NamedTuple):
    """What one walking call is pointed at (see Walk)."""

    folders: frozenset[str] = frozenset()
    patterns: frozenset[str] = frozenset()
    complete: bool = True


@text_reads.kept("walk_of",
                 encode=lambda walk: None if walk is None else [list(walk.folders), list(walk.patterns), walk.complete,
                                                                walk.follows],
                 decode=lambda kept: None if kept is None else Walk(tuple(kept[0]), tuple(kept[1]), kept[2], kept[3]))
def walk_of(code: str) -> Walk | None:
    """What the code walks (see the module's docstring), or None when it walks nothing."""
    tree = _parsed(code)
    if tree is None:
        called = {(bool(dot) or "." in name, name) for dot, name in CALLED.findall(code)}
        functions = {name for _, name in called}
        methods = {name.rsplit(".", 1)[-1] for is_method, name in called if is_method}
        walks = _walks(functions, methods, bool(RECURSIVE_GLOB.search(code)))
        return Walk((), (), False) if walks else None
    imported = _imports(tree)
    values = path_values.PathValues(tree, imported)
    calls = walked_of(tree, ast.Call)
    functions: set[str] = set()
    methods: set[str] = set()
    named: list[tuple[ast.AST, str | None, str | None]] = []      # (the node, a function's name, a method's)
    for node in walked_of(tree, ast.Name, ast.Attribute):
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
    recursive = any(values.dotted(call.func) in _globs() and _recurses(call) for call in calls)
    descends = nested_listings.goes_down(tree, lambda node: _lists(node, values, imported))
    if not (descends or _walks(functions, methods, recursive)):
        return None
    every_level = descends or _reads(functions, methods)      # a listing of one level walks too
    walking = _descending() | _globs() | (_listing() if every_level else frozenset())
    walking_methods = _descending_methods() | (_listing_methods() if every_level else frozenset())
    called = {id(call.func): call for call in calls}
    folders: list[str] = []
    patterns: list[str] = []
    complete = True
    pointed = 0
    follows = False
    widely: path_values.PathValues | None = None
    for node, function, method in named:
        if not (function in walking or method in walking_methods):
            continue
        call = called.get(id(node))
        if call is None:
            complete = False          # handed on as a value: what it is pointed at is not in the code
            continue
        if function in _globs() and not every_level and not _recurses(call):
            continue                  # a glob that gives names, in code whose other glob goes down
        found = _pointed_at(call, function, method, values)
        if not found.complete:
            # What composes only widely is walked besides every folder the code names, not in their place.
            widely = widely or path_values.PathValues(tree, imported, widely=True)
            more = _pointed_at(call, function, method, widely)
            found = Pointed(found.folders | more.folders, found.patterns | more.patterns, complete=False)
        pointed += 1
        follows = follows or _goes_through_links(call, function, method, values)
        folders += sorted(found.folders)
        patterns += sorted(found.patterns)
        complete = complete and found.complete
    if functions & MOVING:
        complete = complete and all(os.path.isabs(path) for path in [*folders, *patterns])
    return Walk(tuple(dict.fromkeys(folders)), tuple(dict.fromkeys(patterns)), complete and pointed > 0, follows)


def _goes_through_links(call: ast.Call, function: str | None, method: str | None,
                        values: path_values.PathValues) -> bool:
    """Whether a walking call reads what the symlinks below its folder lead to: one that does when told
    (`follow_keyword`), or one that does unless told to keep them (`keep_keyword`). A value the code
    does not spell, or a `**` that may hold one, is taken as told to follow."""
    name = function if function is not None else f".{method}"
    # A path's method called through its class takes the path first.
    shift = 1 if function is None and values.dotted(call.func) is not None else 0
    for entry in registry.entries(name, "walks", language=PYTHON):
        keyword = entry.get("follow_keyword") or entry.get("keep_keyword")
        if not keyword:
            continue
        keeps = "keep_keyword" in entry
        at = entry.get("link_argument")
        if at is not None and len(call.args) > at + shift:
            given = call.args[at + shift]
        else:
            given = next((k.value for k in call.keywords if k.arg == keyword), None)
        if given is None:
            return keeps or any(k.arg is None for k in call.keywords)
        return bool(given.value) != keeps if isinstance(given, ast.Constant) else True
    return False


@functools.lru_cache(maxsize=None)
def running_code(code: str) -> str:
    """The code without what never runs and names nothing it works with: its comments, and the
    strings that stand alone as statements (docstrings). Code that does not parse is given whole.
    The code alone decides it, so each code is written out once however many readers ask."""
    if _parsed(code) is None:
        return code
    tree = own_tree(code)       # statements are taken out of it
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


def home_pieces(code: str) -> frozenset[str]:
    """The names the strings of code that holds the home are made of, for a path it builds from the home
    in a way that is not composed (`str.format`, `%`, a name taken from a dict): a string without a `/`
    is one, and a path without a blank gives each of its names. A string with both is a sentence, and
    one with a backslash a regular expression: neither names anything. Code that does not hold the
    home, or does not parse, gives none."""
    tree = _parsed(code) if HOLDS_HOME.search(code) else None
    if tree is None:
        return frozenset()
    pieces: set[str] = set()
    for node in walked_of(tree, ast.Constant):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or "\\" in node.value:
            continue
        if "/" not in node.value:
            pieces.add(node.value)
        elif not any(character.isspace() for character in node.value):
            pieces.update(node.value.split("/"))
    return frozenset(pieces)


def is_run_folder(path: str) -> bool:
    """Whether a composed path is the folder the code runs in, by itself (`.`, `./`)."""
    return bool(path) and os.path.normpath(path) == "."


def fixed_front(pattern: str) -> str:
    """The folder a glob starts in: its names up to the first that holds a glob character (`.` when
    the first one does), or the whole pattern when none does."""
    names = pattern.split("/")
    at = next((at for at, name in enumerate(names) if GLOB_CHARACTER.search(name)), len(names))
    return "/".join(names[:at]) or ("/" if pattern.startswith("/") else ".")


def _walks(functions: set[str], methods: set[str], recursive: bool) -> bool:
    if recursive or functions & _descending() or methods & _descending_methods():
        return True
    return bool((functions & _listing() or methods & _listing_methods()) and _reads(functions, methods))


def _reads(functions: set[str], methods: set[str]) -> bool:
    return bool(functions & _reading() or methods & _reading_methods()
                or any(name.endswith(".open") or name.startswith(_reading_prefixes()) for name in functions))


def _lists(node: ast.AST, values: path_values.PathValues, imported: dict[str, str]) -> bool:
    """Whether a name or an attribute stands for a call that lists folders."""
    if isinstance(node, ast.Name):
        return imported.get(node.id) in _listing() | _descending()
    if not isinstance(node, ast.Attribute):
        return False
    name = values.dotted(node)
    if name is None or name.startswith("pathlib."):
        return node.attr in _listing_methods() | _descending_methods()
    return name in _listing() | _descending()


def _pointed_at(call: ast.Call, function: str | None, method: str | None,
                values: path_values.PathValues) -> Pointed:
    """What a walking call is pointed at."""
    untold = Pointed(complete=False)
    if any(isinstance(arg, ast.Starred) for arg in call.args) or any(k.arg is None for k in call.keywords):
        return untold

    def argument(at: int | None, keyword: str) -> ast.expr | None:
        """What the call is handed at the place `at` (None: by keyword alone) or as `keyword`."""
        if at is not None and len(call.args) > at:
            return call.args[at]
        return next((k.value for k in call.keywords if k.arg == keyword), None)

    def composed(node: ast.expr | None, otherwise: str | None = None) -> frozenset[str] | None:
        if node is None:
            return None if otherwise is None else frozenset({otherwise})
        return values.of(node)

    def folders(found: frozenset[str] | None) -> Pointed:
        return untold if found is None else Pointed(folders=found)

    if function is not None and (found := _folder_argument(function)) is not None:
        at, keyword, otherwise = found
        return folders(composed(argument(at, keyword), otherwise))
    if function == "shutil.make_archive":
        root, base = composed(argument(2, "root_dir"), "."), composed(argument(3, "base_dir"), ".")
        return folders(None if root is None or base is None else
                       frozenset(os.path.normpath(os.path.join(one, other)) for one in root for other in base))
    if function in _globs():
        pattern, root = composed(argument(0, "pathname")), composed(argument(None, "root_dir"), "")
        if pattern is None or root is None:
            return untold
        return _globbed((os.path.join(one, other) for one in root for other in pattern),
                        recursive=_given_recursive(call))
    # A path's method: called on the path, or through its class with the path handed first.
    through_class = values.dotted(call.func) is not None
    receiver = argument(0, "self") if through_class else call.func.value
    base = composed(receiver)
    if method != "glob":
        return folders(base)
    if base is None:
        return untold
    pattern = composed(argument(1 if through_class else 0, "pattern"))
    if pattern is None:
        # What it looks for is not told, so it may go down from the path it is called on.
        return Pointed(folders=base, complete=False)
    # A path's glob goes down by a `**` in its pattern alone.
    return _globbed((os.path.join(one, other) for one in base for other in pattern), recursive=False)


def _globbed(patterns: Iterable[str], *, recursive: bool) -> Pointed:
    """What a glob of these patterns is pointed at: the folder each that goes down starts in, and
    the others as they stand."""
    down, flat = set(), set()
    for pattern in patterns:
        if recursive or "**" in pattern:
            down.add(fixed_front(pattern))
        else:
            flat.add(pattern)
    return Pointed(frozenset(down), frozenset(flat))


def _parsed(code: str) -> ast.Module | None:
    try:
        return parsed(code)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _imports(tree: ast.Module) -> dict[str, str]:
    """The dotted name each name an import binds stands for."""
    imported: dict[str, str] = {}
    for node in walked_of(tree, ast.Import, ast.ImportFrom):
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


def _given_recursive(call: ast.Call) -> bool:
    """Whether a call is given `recursive=` as anything but False."""
    return any(given.arg == "recursive" and not (isinstance(given.value, ast.Constant) and not given.value.value)
               for given in call.keywords)


def _recurses(call: ast.Call) -> bool:
    """Whether a call of `glob.glob` / `glob.iglob` goes down: `recursive=` given anything but
    False, or a `**` in what it is handed."""
    if _given_recursive(call):
        return True
    return any(isinstance(part, ast.Constant) and isinstance(part.value, str) and "**" in part.value
               for part in ast.walk(call))
