"""Whether Python code goes down into folders by pointing a listing at what a listing gave, for
code_walks: `for d in root.iterdir(): for f in d.iterdir()`, a function that lists what it is
handed and calls itself on what it finds, a list of folders still to be looked at.

What a listing gave is followed by name through the code: an assignment, a loop, a `with`, what a
list is grown with, the parameter a function of the code is handed it as, and what such a function
returns. Names are followed without regard to where they stand, so a name used twice counts as what
either use gave it. Nothing here touches a file.
"""

from __future__ import annotations

import ast
from collections.abc import Callable

from syntax_trees import walked_of

#: Methods that put what they are handed into what they are called on.
GROWING = frozenset({"add", "append", "appendleft", "extend", "extendleft", "insert", "put", "update"})
#: What stands for the value a function of the code gives back, after the function's name.
GIVEN_BACK = "()"

Functions = dict[str, list[ast.arguments]]


def goes_down(tree: ast.Module, lists: Callable[[ast.AST], bool]) -> bool:
    """Whether a listing call of the code is pointed at what a listing gave. `lists` tells whether a
    name or an attribute stands for a call that lists folders."""
    defined = walked_of(tree, ast.FunctionDef, ast.AsyncFunctionDef)
    functions: Functions = {}
    for node in defined:
        functions.setdefault(node.name, []).append(node.args)
    flowing = walked_of(tree, ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr, ast.For, ast.AsyncFor,
                        ast.comprehension, ast.withitem, ast.Call)
    flows = [flow for node in flowing for flow in _flows(node, functions)]
    flows += [(returned.value, {node.name + GIVEN_BACK}) for node in defined
              for returned in walked_of(node, ast.Return, ast.Yield, ast.YieldFrom) if returned.value is not None]

    def listed(expression: ast.expr) -> bool:
        """Whether a listing call stands in the expression."""
        return any(lists(node.func) for node in walked_of(expression, ast.Call))

    given: set[str] = set()                        # the names that hold what a listing gave
    followed: dict[str, set[str]] = {}             # a name -> the names given what is made of it
    for source, targets in flows:
        if listed(source):
            given |= targets
        for name in _sources(source, functions):
            followed.setdefault(name, set()).update(targets)
    waiting = list(given)
    while waiting:
        for name in followed.get(waiting.pop(), set()) - given:
            given.add(name)
            waiting.append(name)

    def from_listing(expression: ast.expr) -> bool:
        return listed(expression) or bool(_sources(expression, functions) & given)

    for call in walked_of(tree, ast.Call):
        handed = [*call.args, *(keyword.value for keyword in call.keywords)]
        if lists(call.func):
            receiver = [call.func.value] if isinstance(call.func, ast.Attribute) else []
            if any(from_listing(each) for each in [*receiver, *handed]):
                return True
        # `map(os.listdir, folders)`: the listing is handed on to be called with what else is handed.
        elif any(lists(each) for each in handed) and any(from_listing(each) for each in handed if not lists(each)):
            return True
    return False


def _sources(expression: ast.expr, functions: Functions) -> set[str]:
    """The names an expression is made of: those it reads, and the values of the code's functions it calls."""
    found: set[str] = set()
    for node in walked_of(expression, ast.Name, ast.Call):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            found.add(node.id)
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else \
                node.func.attr if isinstance(node.func, ast.Attribute) else None
            if name in functions:
                found.add(name + GIVEN_BACK)
    return found


def _flows(node: ast.AST, functions: Functions) -> list[tuple[ast.expr, set[str]]]:
    """(an expression, the names given what is made of it) for one node of the code."""
    if isinstance(node, ast.Assign):
        return [(node.value, _names(*node.targets))]
    if isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
        return [(node.value, _names(node.target))]
    if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
        return [(node.iter, _names(node.target))]
    if isinstance(node, ast.withitem) and node.optional_vars is not None:
        return [(node.context_expr, _names(node.optional_vars))]
    if isinstance(node, ast.Call):
        return _handed(node, functions)
    return []


def _handed(call: ast.Call, functions: Functions) -> list[tuple[ast.expr, set[str]]]:
    """What one call hands on: into what it grows, to the parameters of a function of the code, and
    to a function it is handed to be called with the rest (`map(scan, folders)`, a lambda)."""
    handed = [*call.args, *(keyword.value for keyword in call.keywords)]
    found: list[tuple[ast.expr, set[str]]] = []
    if isinstance(call.func, ast.Attribute) and call.func.attr in GROWING:
        found += [(each, _names(call.func.value)) for each in handed]
    called = call.func.id if isinstance(call.func, ast.Name) else \
        call.func.attr if isinstance(call.func, ast.Attribute) else None
    for arguments in functions.get(called or "", []):
        positional = [parameter.arg for parameter in [*arguments.posonlyargs, *arguments.args]]
        found += [(value, {positional[at]} if at < len(positional) else _parameters(arguments))
                  for at, value in enumerate(call.args)]
        found += [(keyword.value, {keyword.arg} if keyword.arg else _parameters(arguments))
                  for keyword in call.keywords]
    for passed in handed:
        arguments = [passed.args] if isinstance(passed, ast.Lambda) else \
            functions.get(passed.id, []) if isinstance(passed, ast.Name) else []
        for each in arguments:
            found += [(other, _parameters(each)) for other in handed if other is not passed]
    return found


def _parameters(arguments: ast.arguments) -> set[str]:
    return {node.arg for node in ast.walk(arguments) if isinstance(node, ast.arg)}


def _names(*targets: ast.expr) -> set[str]:
    return {node.id for target in targets for node in ast.walk(target) if isinstance(node, ast.Name)}
