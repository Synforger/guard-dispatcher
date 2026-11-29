"""Whether Python code walks under the folders it works with, for the entry guard (`area-guard.py`,
walked_reads): such a folder is read as every file under it, as a folder given to a recursive grep is.

A call that goes down into folders (`os.walk`, `os.fwalk`, a path's `walk` and `rglob`,
`shutil.copytree`, `shutil.make_archive`, a recursive `glob.glob`) walks whatever the code does with
what it finds. A call that lists one level (`os.listdir`, `os.scandir`, `iterdir`, a glob) walks
when the code also reads what files hold (an `open`, `read_text`, `read_bytes`, a copy of a file):
alone it gives names.

The code is read as a syntax tree, so an imported name is the call it stands for (`from os import
walk`) and another module's function of the same name is not (`ast.walk`). Code that does not parse
is read by the names it calls. Nothing here touches a file.
"""

from __future__ import annotations

import ast
import re
import warnings

DESCENDING = frozenset({"os.walk", "os.fwalk", "shutil.copytree", "shutil.make_archive"})
DESCENDING_METHODS = frozenset({"walk", "rglob"})
GLOBS = frozenset({"glob.glob", "glob.iglob"})
LISTING = frozenset({"os.listdir", "os.scandir"}) | GLOBS
LISTING_METHODS = frozenset({"iterdir", "glob"})
#: Calls that read what a file holds, besides every function and method named `open`.
READING = frozenset({"open", "shutil.copy", "shutil.copy2", "shutil.copyfile"})
READING_METHODS = frozenset({"open", "read_text", "read_bytes"})
#: A call in code that does not parse: the dot of a method, and the name as it stands.
CALLED = re.compile(r"(\.?)\b([A-Za-z_][\w.]*)\s*\(")
RECURSIVE_GLOB = re.compile(r"\brecursive\s*=\s*True\b|\*\*[/'\"]")

#: (the functions code names by their dotted names, the methods it names on values, whether one of
#: its globs is recursive)
Names = tuple[set[str], set[str], bool]


def walks_folders(code: str) -> bool:
    """Whether the code reads under the folders it works with (see the module's docstring)."""
    tree = _parsed(code)
    functions, methods, recursive = _names_in_text(code) if tree is None else _names_in_tree(tree)
    if recursive or functions & DESCENDING or methods & DESCENDING_METHODS:
        return True
    lists = functions & LISTING or methods & LISTING_METHODS
    reads = functions & READING or methods & READING_METHODS or any(name.endswith(".open") for name in functions)
    return bool(lists and reads)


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


def _parsed(code: str) -> ast.Module | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _bare_string(statement: ast.AST) -> bool:
    return isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) \
        and isinstance(statement.value.value, str)


def _names_in_tree(tree: ast.Module) -> Names:
    imported: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                imported[alias.asname or top] = alias.name if alias.asname else top
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                imported[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    functions: set[str] = set()
    methods: set[str] = set()
    recursive = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            functions.add(imported.get(node.id, node.id))
        elif isinstance(node, ast.Attribute):
            # `pathlib.Path.walk(folder)` is the path's method, called through its class.
            name = _dotted(node, imported)
            if name is None or name.startswith("pathlib."):
                methods.add(node.attr)
            else:
                functions.add(name)
        elif isinstance(node, ast.Call) and _dotted(node.func, imported) in GLOBS:
            recursive = recursive or _recurses(node)
    return functions, methods, recursive


def _dotted(node: ast.AST, imported: dict[str, str]) -> str | None:
    """The dotted name of something read off an imported module (`osp.walk` -> `os.walk`), or None
    for anything of a value."""
    if isinstance(node, ast.Name):
        return imported.get(node.id)
    if isinstance(node, ast.Attribute) and (base := _dotted(node.value, imported)) is not None:
        return f"{base}.{node.attr}"
    return None


def _recurses(call: ast.Call) -> bool:
    """Whether a call of `glob.glob` / `glob.iglob` goes down: `recursive=` given anything but
    False, or a `**` in what it is handed."""
    if any(keyword.arg == "recursive" and not (isinstance(keyword.value, ast.Constant) and not keyword.value.value)
           for keyword in call.keywords):
        return True
    return any(isinstance(part, ast.Constant) and isinstance(part.value, str) and "**" in part.value
               for part in ast.walk(call))


def _names_in_text(code: str) -> Names:
    functions: set[str] = set()
    methods: set[str] = set()
    for dot, name in CALLED.findall(code):
        functions.add(name)
        if dot or "." in name:
            methods.add(name.rsplit(".", 1)[-1])
    return functions, methods, bool(RECURSIVE_GLOB.search(code))
