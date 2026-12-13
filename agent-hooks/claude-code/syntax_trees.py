"""One parse and one walk of each piece of Python code a call of the hook reads, shared by its readers: the imports
(calls/python_imports.py), the writes (code_writes/python.py), the walks (code_walks.py, nested_listings.py) and the
values of names (path_values.py).

A tree from `parsed` is every reader's: a reader that changes a tree parses one of its own.
"""

from __future__ import annotations

import ast
import functools
import warnings


def own_tree(code: str) -> ast.Module:
    """A tree of `code` for the caller alone. Raises what parsing raises for code that does not parse."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")     # what a compiler says of the code is not the guard's to print
        return ast.parse(code)


#: The tree of `code` that every reader is given: parsed once, and changed by none.
parsed = functools.lru_cache(maxsize=None)(own_tree)


def walked(node: ast.AST) -> tuple[ast.AST, ...]:
    """`node` and every node under it, in the order `ast.walk` gives them, walked once however often asked."""
    found = getattr(node, "_walked", None)
    if found is None:
        found = tuple(ast.walk(node))
        node._walked = found        # type: ignore[attr-defined]
    return found
