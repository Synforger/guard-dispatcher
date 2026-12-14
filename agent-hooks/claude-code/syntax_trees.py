"""One parse and one walk of each piece of Python code a call of the hook reads, shared by its readers: the imports
(calls/python_imports.py), the writes (code_writes/python.py), the walks (code_walks.py, nested_listings.py) and the
values of names (path_values.py).

A tree from `parsed` is every reader's: a reader that changes a tree parses one of its own (`own_tree`).

What a compiler says of the code read here is not the guard's to print: a hook that lets a call pass prints
nothing. It is turned off here once for the process, so a reader that parses on its own is quiet too.
"""

from __future__ import annotations

import ast
import functools
import heapq
import warnings

warnings.filterwarnings("ignore", category=SyntaxWarning)
warnings.filterwarnings("ignore", message="invalid escape sequence")    # a DeprecationWarning before Python 3.12


def own_tree(code: str) -> ast.Module:
    """A tree of `code` for the caller alone. Raises what parsing raises for code that does not parse."""
    return ast.parse(code)


#: The tree of `code` that every reader is given: parsed once, and changed by none.
parsed = functools.lru_cache(maxsize=None)(own_tree)


def walked_of(node: ast.AST, *kinds: type[ast.AST]) -> tuple[ast.AST, ...]:
    """The nodes of `walked(node)` that are of one of `kinds`, in the same order. The nodes are sorted by their
    type once, so a reader of a few types looks at no other node."""
    asked = getattr(node, "_asked", None)
    if asked is None:
        places: dict[type, list[int]] = {}
        for at, each in enumerate(walked(node)):
            places.setdefault(type(each), []).append(at)
        node._places = places       # type: ignore[attr-defined]
        asked = node._asked = {}    # type: ignore[attr-defined]
    found = asked.get(kinds)
    if found is None:
        nodes = walked(node)
        where = heapq.merge(*(ats for kind, ats in node._places.items() if issubclass(kind, kinds)))
        found = asked[kinds] = tuple(nodes[at] for at in where)
    return found


def walked(node: ast.AST) -> tuple[ast.AST, ...]:
    """`node` and every node under it, in the order `ast.walk` gives them, walked once however often asked."""
    found = getattr(node, "_walked", None)
    if found is None:
        found = tuple(ast.walk(node))
        node._walked = found        # type: ignore[attr-defined]
    return found
