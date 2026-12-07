"""Where a curl, wget or HTTPie call connects when that is not where its URL says: the addresses outgoing.py
also asks local_names about. Like those names they close only what a line blocks.

Every place the call may connect is paired with every path it asks for. Which URL an option applies to is
not worked out: a pair counts only where the operator closed that port and path.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

PROXY_OPTIONS = frozenset({"-x", "--proxy", "--proxy1.0", "--preproxy", "--socks4", "--socks4a", "--socks5",
                           "--socks5-hostname"})
# A proxy set as a variable (before the command, exported, or as wget's `-e`).
PROXY_VARIABLE = re.compile(r"(?i)(?<!\w)(?:https?|all)_proxy\s*=\s*[\"']?([^\s\"';&|<>]+)")
HTTPIE_PROXY = re.compile(r"(?i)^(?:https?|all):(?=.)")
OUTSIDE_BRACKETS = re.compile(r":(?![^\[]*\])")
BEFORE_PATH = re.compile(r"^(?:[A-Za-z][\w+.-]*:)?/*[^/?#]*")
PROXY_PORT = 1080       # curl's, for a proxy written without one


def addresses(tool: str, words: list[str], command: str, urls: list[str]) -> list[str]:
    """The addresses the call may connect to other than those it is given, as URLs."""
    ends: list[tuple[str, str]] = []
    targets: list[str] = []
    asked = [_end(url) for url in urls]
    for at, word in enumerate(words):
        flag, joined, value = word.partition("=") if word.startswith("--") else (word, "", "")
        if not joined:
            value = words[at + 1] if at + 1 < len(words) else ""
        if not value:
            continue
        if tool == "curl" and flag == "--resolve":
            fields = value.lstrip("+").split(":", 2)
            if len(fields) == 3:
                ends += [(address, fields[1]) for address in fields[2].split(",") if address]
        elif tool == "curl" and flag == "--connect-to":
            fields = OUTSIDE_BRACKETS.split(value)
            if len(fields) == 4:
                hosts = [fields[2]] if fields[2] else [host for host, _ in asked]
                ports = [fields[3]] if fields[3] else [port for _, port in asked]
                ends += [(host, port) for host in hosts for port in ports]
        elif tool == "curl" and flag == "--request-target":
            targets.append(value)
            ends += asked
        elif tool == "curl" and flag in PROXY_OPTIONS:
            ends.append(_end(value, PROXY_PORT))
        elif tool == "http" and flag == "--proxy":
            ends.append(_end(HTTPIE_PROXY.sub("", value, count=1), PROXY_PORT))
    ends += [_end(value, PROXY_PORT) for value in PROXY_VARIABLE.findall(command)]
    paths = [BEFORE_PATH.sub("", url, count=1) or "/" for url in urls] + targets
    return list(dict.fromkeys(f"http://{_bracketed(host)}:{port}{path if path.startswith('/') else '/' + path}"
                              for host, port in ends if host and str(port).isdecimal() for path in paths))


def _end(url: str, default: int | None = None) -> tuple[str, str]:
    """The host and port an address connects to; no host when it cannot be read."""
    try:
        parts = urlsplit(url if "://" in url else f"http://{url}")
        port = parts.port or default or (443 if parts.scheme in ("https", "wss") else 80)
        return parts.hostname or "", str(port)
    except ValueError:
        return "", ""


def _bracketed(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host
