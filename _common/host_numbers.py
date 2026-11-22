"""The addresses a host written as a number can be read as. Pure: nothing is looked up on the network.
Called by the agent hooks' local_names.py and by scanners/destinations/send-scan.py.
"""

from __future__ import annotations

import fnmatch
import ipaddress
import re
import socket
import unicodedata
from urllib.parse import unquote

# What inet_aton is handed: it stops reading at a space, so nothing but the characters of a number.
NUMERIC = re.compile(r"[0-9a-fx.]+")
# The well-known prefix a NAT64 gateway takes to the IPv4 address in its last 32 bits.
NAT64 = ipaddress.IPv6Network("64:ff9b::/96")
SCHEME = re.compile(r"^[a-z][\w+.-]*://")
# A name's machine ends where a path on it begins.
BEFORE_REMOTE_PATH = re.compile(r":(?=[/~])")
BRACKETED = re.compile(r"\[([^\]]*:[^\]]*)\]")
WITH_PORT = re.compile(r"([^:]+):\d+")


def numbers(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """The addresses a host written as a number can be read as."""
    readings = [host]
    if NUMERIC.fullmatch(host):
        parts = ["0" if part == "0x" else part for part in host.split(".")]     # `0x` alone reads as nought
        # a leading zero is octal to one resolver and nothing to another
        readings += [".".join(parts), ".".join((p.lstrip("0") or "0") if p.isdigit() else p for p in parts)]
    return [getattr(found, "ipv4_mapped", None) or found for found in filter(None, map(address, readings))]


def address(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The address one spelling names, or None."""
    try:
        if ":" in host:
            return ipaddress.IPv6Address(host.split("%", 1)[0])
        if NUMERIC.fullmatch(host):
            return ipaddress.IPv4Address(socket.inet_aton(host))
    except (OSError, ValueError):
        pass
    return None


def of_destination(written: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """The addresses of other machines that what follows `host:` in a destination's name can be read as:
    a host, with the user, scheme, brackets, port or path it was typed with. This machine's own are left
    out: a `host:` line is about another machine."""
    machine = BEFORE_REMOTE_PATH.split(SCHEME.sub("", written.lower()), maxsplit=1)[0]
    machine = machine.split("/", 1)[0].rsplit("@", 1)[-1]
    if within := BRACKETED.match(machine) or WITH_PORT.fullmatch(machine):
        machine = within.group(1)
    # a client decodes the host and folds its full-width forms before it reads a number
    host = unicodedata.normalize("NFKC", unquote(machine)).lower().replace("\u3002", ".").rstrip(".")
    found = numbers(host)
    found += [ipaddress.IPv4Address(number.packed[-4:]) for number in found if number in NAT64]
    return [number for number in found if not (number.is_loopback or number.is_unspecified)]


def matches(pattern: str, number: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Whether what follows `host:` in a line names the address: as the number it is, or as a glob over
    the address written short or in full."""
    written = pattern.lower()
    if within := BRACKETED.fullmatch(written):
        written = within.group(1)
    return number in numbers(written) or any(fnmatch.fnmatchcase(text, written)
                                            for text in (str(number), number.exploded))
