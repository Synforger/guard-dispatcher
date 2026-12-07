"""What `local-names.txt` should say, from what `tailscale serve` exposes: judgement only, no file or
command is touched. Called by local_names_check.py, which doctor.sh runs.

A line of `local-names.txt` is `<host> <port> <local port>`: a name this machine is reached by, the
port it is reached at, and the port of this machine a proxy takes it to. The machine is reached by
its tailnet name, the short name MagicDNS also answers to, and each of its addresses.
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import host_numbers  # noqa: E402

LOCAL_HOSTS = {"localhost"}


def own_names(self_status: dict) -> set[str]:
    """The names and addresses this machine is reached by on the tailnet."""
    dns = str(self_status.get("DNSName") or "").lower().rstrip(".")
    names = {dns, dns.split(".", 1)[0]} if dns else set()
    return names | {str(a).lower() for a in self_status.get("TailscaleIPs") or []}


def served(serve_status: dict, self_status: dict) -> set[tuple[str, int, int]]:
    """(name, port, local port) for every name and port `tailscale serve` takes to a port of this
    machine, foreground sessions included."""
    found: set[tuple[str, int, int]] = set()
    own = own_names(self_status)
    configs = [serve_status, *(serve_status.get("Foreground") or {}).values()]
    for config in configs:
        for key, web in (config.get("Web") or {}).items():
            host, _, port = key.rpartition(":")
            hosts = own if host.lower().rstrip(".") in own else {host.lower().rstrip(".")}
            for handler in (web.get("Handlers") or {}).values():
                if (local := local_port(handler.get("Proxy"))) is not None and port.isdecimal():
                    found |= {(h, int(port), local) for h in hosts}
        for port, tcp in (config.get("TCP") or {}).items():
            if (local := local_port(tcp.get("TCPForward"))) is not None and str(port).isdecimal():
                found |= {(h, int(port), local) for h in own}
    return found


def local_port(target: object) -> int | None:
    """The port of this machine a proxy target goes to (`http://127.0.0.1:8766`, `localhost:3000`,
    `8766`), or None for a target elsewhere or none."""
    if not isinstance(target, str) or not target:
        return None
    if target.isdecimal():
        return int(target)
    try:
        parts = urlsplit(target if "://" in target else f"tcp://{target}")
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return None
    if port is None or not (host in LOCAL_HOSTS or any(n.is_loopback for n in host_numbers.numbers(host))):
        return None
    return port


def same(name: str) -> str:
    """One spelling for a name: an address as its number, anything else in lower case."""
    numbers = host_numbers.numbers(name.lower().strip("[]").rstrip("."))
    return str(numbers[0]) if numbers else name.lower().rstrip(".")


def drift(declared: set[tuple[str, int, int]], wanted: set[tuple[str, int, int]]) -> tuple[list, list]:
    """(lines no longer served, served names with no line), each as (name, port, local port)."""
    have = {(same(h), p, lp) for h, p, lp in declared}
    want = {(same(h), p, lp) for h, p, lp in wanted}
    return sorted(have - want), sorted(want - have)
