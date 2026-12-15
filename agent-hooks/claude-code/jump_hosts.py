"""The jump hosts an ssh call goes through (`-J a,b`, `-o ProxyJump=a`): hosts the connection is made to, so each is
a destination of what the call sends. outgoing.py (shell_sends) asks it with the options split_options found."""

from __future__ import annotations

import re
from collections.abc import Iterable

PROXY_JUMP = re.compile(r"(?is)^\s*ProxyJump\s*[=\s]\s*(.+?)\s*$")
BRACKETED = re.compile(r"^\[([^\]]*)\](?::\d+)?$")


def host_of(jump: str) -> str:
    """The host a jump names: `[user@]host[:port]`, with `ssh://` before it or the host in brackets (an IPv6 address)."""
    name = jump.strip().removeprefix("ssh://").rsplit("@", 1)[-1]
    if bracketed := BRACKETED.match(name):
        return bracketed.group(1)
    head, colon, port = name.rpartition(":")
    return head if colon and port.isdigit() and ":" not in head else name


def of(options: Iterable[tuple[str, str | None]]) -> list[str]:
    """The hosts of the jumps among `options` ((option, value) as outgoing.split_options tells them), in order;
    `ProxyJump=none` names none."""
    found: list[str] = []
    for option, value in options:
        spec = value if option == "-J" else (m.group(1) if option == "-o" and value and (m := PROXY_JUMP.match(value)) else None)
        if spec is None or spec.strip().lower() == "none":
            continue
        found.extend(host for jump in spec.split(",") if (host := host_of(jump)))
    return found
