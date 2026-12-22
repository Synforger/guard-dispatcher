"""The ssh commands a machine or a boundary declares for a host (`routes.txt`), for the entry guard (`area-guard.py`,
swapped_send): a send or a fetch that gives git another ssh command (`GIT_SSH_COMMAND`, `-c core.sshCommand`, the
`core.sshCommand` of the repository) is refused, unless the host it goes to has a line that spells that very command.
It is the way a customer's VPN keeps its push: the one command the VPN needs, declared once for the host behind it.

A line is `<glob of hosts> <the whole ssh command>`; what follows a `#` is a comment. A command matches as the words
the shell cut it into, with the blanks around it left out. A line of a boundary's own file works only for the hosts
that boundary's `destinations.txt` places inside it.

Judgement of text: it reads no file and asks no one.
"""

from __future__ import annotations

import fnmatch
import re
import shlex
from collections.abc import Iterable
from typing import NamedTuple

#: A git address in the form `user@host:path`, which has no scheme.
_SCP_LIKE = re.compile(r"^(?:[^@/:]+@)?(?P<host>[^/:@]+):(?!//)")
#: A git address with a scheme: `ssh://user@host:22/path`, `https://host/path`.
_SCHEMED = re.compile(r"^[a-z][a-z0-9+.-]*://(?:[^@/]*@)?(?P<host>\[[^\]]+\]|[^/:]+)", re.IGNORECASE)


class Route(NamedTuple):
    """One line of a routes file: the hosts it is for, the ssh command it declares, and whose file it is ("" for the
    machine's)."""

    hosts: str
    command: str
    owner: str = ""


def parse(lines: Iterable[str], owner: str = "") -> list[Route]:
    """The routes of the lines of a file: a blank line, a comment and a line with no command are none."""
    found = []
    for line in lines:
        text = line.split("#", 1)[0].strip()
        hosts, _, command = text.partition(" ")
        if hosts and command.strip():
            found.append(Route(hosts, command.strip(), owner))
    return found


def host_of(address: str) -> str:
    """The host a git address names (`git@github.com:o/r.git`, `ssh://git@host:22/o/r`, `https://host/o/r`), or "" for
    a path on this machine."""
    for pattern in (_SCHEMED, _SCP_LIKE):
        if found := pattern.match(address):
            return found.group("host").strip("[]").lower()
    return ""


def words_of(command: str) -> list[str]:
    """The words an ssh command is, as the shell cuts them: `ssh -i 'a b'` and `ssh -i "a b"` are one command."""
    try:
        return shlex.split(command)
    except ValueError:
        return [command]


def declares(routes: Iterable[Route], host: str, command: str) -> Route | None:
    """The route that declares `command` for `host`, or None: a line whose glob matches the host and whose command is
    the same words (the blanks around the command left out)."""
    wanted = words_of(command.strip())
    return next((route for route in routes
                 if fnmatch.fnmatchcase(host, route.hosts.lower()) and words_of(route.command) == wanted), None)
