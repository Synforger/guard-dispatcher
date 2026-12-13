"""The endpoints of this machine that Python code puts an address together for, among those a `block`
line of destinations.txt closes. Called by outgoing.py for code counted as reaching out.

An address written out whole is read from the text (outgoing.py, local_names.py). Put together — an
f-string, `%`, `.format`, strings added — a port that is not in the text would reach no line, so it
counts as the port of every `block` line. A path that is not in the text either is taken for a
line's only when a string of the code names the part of that line's path before its first pattern
(`/tickets`), so code is not stopped for merely calling this machine. A line over a whole port names
no path and is left to the reading of the text.

Judging only: the caller hands in the code, the blocked patterns and the test of a name.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Iterable

import local_names

#: Stands in a string for a part that is only known as the code runs.
HOLE = "\0"
#: An address with a port written after its host, whatever stands where the number would.
ADDRESS = re.compile(r"(?i)\b(?:https?|wss?)://(?P<host>\[[^\]\s'\"]*\]|[^\[/:?#\s'\"]+):"
                     r"(?P<port>[^/?#\s'\"]*)(?P<path>[^?#\s'\"]*)")
#: A port written out: its digits end there, with nothing filled in after them.
WRITTEN_PORT = re.compile(r"\d+(?![\d\0{$%])")
#: Where a path stops being written out: a hole, a field of `.format` or `%`, a shell's variable.
FILLED_LATER = re.compile(r"\0|\{|\$|%(?:\([^)]*\))?[sdri]")
#: Where a line's path stops being one path.
PATTERN_START = re.compile(r"[*?\[]")


def blocked_names(code: str, patterns: Iterable[str], is_blocked: Callable[[str], bool]) -> list[str]:
    """The `local:` names, each once, that an address of `code` with a port only known as it runs
    reaches among `patterns` (the `local:<port><path>` of the block lines); `is_blocked` tells what
    the destination lines say of a name. Code that does not parse runs none of it: none."""
    if "://" not in code:
        return []
    try:
        texts = _strings(ast.parse(code))
    except (SyntaxError, ValueError, RecursionError):
        return []
    lines = []
    for pattern in patterns:
        port, _, rest = pattern.partition(":")[2].partition("/")
        if named := PATTERN_START.split(f"/{rest}")[0].rstrip("/"):
            lines.append((port, pattern, re.compile(re.escape(named) + r"(?![\w-])", re.I)))
    found: list[str] = []
    for text in texts:
        for address in ADDRESS.finditer(text):
            if not _port_unknown(address, text):
                continue
            host, path = address["host"], address["path"]
            if HOLE in host or not local_names.names(f"http://{host}:1/"):
                continue
            head = FILLED_LATER.split(path)[0]
            if path in ("", "/") or (head != path and head in ("", "/")):
                names = [pattern for _, pattern, named in lines if any(named.search(t) for t in texts)]
            else:
                paths = [name.removeprefix("local:1")
                         for name in local_names.names(f"http://{host}:1{path.replace(HOLE, 'x')}")]
                names = [f"local:{port}{p}" for port, _, _ in lines for p in paths]
            found += [name for name in dict.fromkeys(names) if name not in found and is_blocked(name)]
    return found


def _port_unknown(address: re.Match, text: str) -> bool:
    """Whether the address's port is not a number in the text: something else stands there, or the
    string ends where the number would come. Punctuation after a number is not part of it."""
    if port := address["port"]:
        return not WRITTEN_PORT.match(port)
    return address.end("port") == len(text)


def _strings(tree: ast.AST) -> list[str]:
    """Every string the code writes, each whole: an f-string and strings added are one, with a HOLE
    for each part that is not written out."""
    found, pending = [], [tree]
    while pending:
        node = pending.pop()
        if (text := _text(node)) is None:
            pending += ast.iter_child_nodes(node)
        else:
            found.append(text)
            pending += _holes(node)
    return found


def _text(node: ast.AST) -> str | None:
    """The string the node writes, or None when it writes none."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else HOLE for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        sides = [_text(node.left), _text(node.right)]
        if sides == [None, None]:
            return None
        return "".join(HOLE if side is None else side for side in sides)
    return None


def _holes(node: ast.AST) -> list[ast.AST]:
    """The expressions standing in the holes of a string's node, which may write strings of their own."""
    if isinstance(node, ast.JoinedStr):
        return [part.value for part in node.values if isinstance(part, ast.FormattedValue)]
    if isinstance(node, ast.BinOp):
        return [hole for side in (node.left, node.right)
                for hole in ([side] if _text(side) is None else _holes(side))]
    return []
