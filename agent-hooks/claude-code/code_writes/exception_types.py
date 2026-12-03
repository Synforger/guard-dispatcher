"""The names an `except` clause writes as the types it catches, for python.py's reading of Python code."""

from __future__ import annotations

import ast


def named_in_except(tree: ast.AST) -> set[int]:
    """The ids of the nodes that name the exception classes of the `except` clauses of `tree`
    (`except X:`, `except (A, B.C) as e:`, `except* X:`): a class there is caught, not handed on as a value,
    however it is spelled. A type that is anything but names (`except make():`) names none."""
    named: set[int] = set()
    for handler in (node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)):
        types = [handler.type] if handler.type is not None else []
        names: list[ast.AST] = []
        while types:
            node = types.pop()
            if isinstance(node, (ast.Name, ast.Attribute)):
                names.append(node)
            elif isinstance(node, ast.Tuple):
                types.extend(node.elts)
            else:
                names = []
                break
        named.update(id(node) for node in names)
    return named
