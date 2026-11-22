"""The addresses a host written as a number can be read as. Pure: nothing is looked up on the network.
Called by the agent hooks' local_names.py and by scanners/destinations/send-scan.py.
"""

from __future__ import annotations

import ipaddress
import re
import socket

# What inet_aton is handed: it stops reading at a space, so nothing but the characters of a number.
NUMERIC = re.compile(r"[0-9a-fx.]+")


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
