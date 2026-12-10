#!/usr/bin/env python3
"""Make the token the guard reads the calendar with, or try the one that is kept. Run by a person:
signing in takes a browser on this machine.

    python3 scripts/google_calendar_token.py [--remote <name>] [--no-browser]
    python3 scripts/google_calendar_token.py --check

The first signs in once and keeps the token (read-only access to calendars) where the guard looks
for it; the second reads the whole calendar with the kept token and says how long that took. Both
print counts only, never what an event holds.

The OAuth client is the one rclone reaches the Drive with: `client_id` and `client_secret` of a
`type = drive` remote in rclone's config (`RCLONE_CONFIG`, else `~/.config/rclone/rclone.conf`).
The Google Calendar API has to be enabled in that client's Google Cloud project; while it is not,
Google answers `accessNotConfigured` with the address where it is enabled.

This file holds the sign-in and its entry point together: nothing else calls either.
"""

from __future__ import annotations

import argparse
import base64
import configparser
import hashlib
import json
import os
import secrets
import sys
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "agent-hooks" / "claude-code"), str(ROOT / "_common")]

from service_reads import calendar_api  # noqa: E402
from service_reads.calendar_table import FETCH_TIMEOUT_SECONDS, CalendarTable  # noqa: E402
from service_reads.drive_table import Unreadable  # noqa: E402

#: How long the sign-in in the browser is waited for.
SIGN_IN_TIMEOUT_SECONDS = 300
#: How long `--check` lets reading the calendar take: longer than the guard does, to measure it.
CHECK_TIMEOUT_SECONDS = 120
COMMAND = f"python3 {calendar_api.TOKEN_SCRIPT}"


def rclone_client(config: Path, remote: str | None) -> tuple[str, str]:
    """(client_id, client_secret) of the Drive remote of rclone's config."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(config.read_text(encoding="utf-8"))
    except (OSError, ValueError, configparser.Error) as error:
        raise Unreadable(f"rclone's config {config} cannot be read ({type(error).__name__})") from None
    clients = {name: (section["client_id"], section["client_secret"]) for name, section in parser.items()
               if section.get("type") == "drive" and section.get("client_id") and section.get("client_secret")}
    if remote is not None:
        if remote not in clients:
            raise Unreadable(f"{config} has no Drive remote `{remote}` with a client_id and a client_secret")
        return clients[remote]
    if len(set(clients.values())) != 1:
        found = f"several ({', '.join(clients)}): name one with --remote" if clients else "none"
        raise Unreadable(f"one OAuth client is needed from {config}, and its Drive remotes give {found}")
    return next(iter(clients.values()))


class _Redirect(BaseHTTPRequestHandler):
    """Takes the one redirect Google sends the browser to after the sign-in."""

    def do_GET(self) -> None:  # noqa: N802 — the name http.server calls
        answer = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
        # Anything else that reaches the port (a favicon, a request made up elsewhere) is not the sign-in.
        if answer.get("state") != self.server.state or not ("code" in answer or "error" in answer):
            self.send_error(404)
            return
        self.server.answer = answer
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Signed in. This tab can be closed; the terminal says the rest.\n")

    def log_message(self, *args: object) -> None:
        pass    # the request line carries the code


def sign_in(client_id: str, client_secret: str, opens_browser: bool) -> str:
    """A refresh token for reading calendars, from one sign-in in a browser on this machine."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with HTTPServer(("127.0.0.1", 0), _Redirect) as server:
        server.state, server.answer, server.timeout = secrets.token_urlsafe(24), None, 1
        redirect = f"http://127.0.0.1:{server.server_port}/"
        url = calendar_api.SIGN_IN_URL + "?" + urllib.parse.urlencode({
            "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
            "scope": calendar_api.SCOPE, "access_type": "offline", "prompt": "consent",
            "state": server.state, "code_challenge": challenge, "code_challenge_method": "S256"})
        print("Sign in with the Google account whose calendar the guard should read:", f"  {url}", sep="\n")
        print(f"Waiting for the sign-in ({SIGN_IN_TIMEOUT_SECONDS} s)...", flush=True)
        if opens_browser:
            webbrowser.open(url)
        deadline = time.monotonic() + SIGN_IN_TIMEOUT_SECONDS
        while server.answer is None and time.monotonic() < deadline:
            server.handle_request()
        answer = server.answer
    if answer is None:
        raise Unreadable("nobody signed in in time")
    if "code" not in answer:
        raise Unreadable(f"the sign-in was refused ({answer.get('error')})")
    given = calendar_api.ask(calendar_api.address(calendar_api.TOKEN_HOST, "/token"), form={
        "client_id": client_id, "client_secret": client_secret, "code": answer["code"],
        "code_verifier": verifier, "redirect_uri": redirect, "grant_type": "authorization_code"})
    if not given.get("refresh_token"):
        raise Unreadable("Google gave no refresh token")
    if calendar_api.SCOPE not in str(given.get("scope", "")).split():
        raise Unreadable("the sign-in did not allow reading calendars: allow it on Google's page")
    return given["refresh_token"]


def save_token(token: dict[str, str]) -> Path:
    """Keep the token where the guard looks for it, readable by this user alone."""
    path = calendar_api.token_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}")
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(token, file, indent=2)
    os.replace(temporary, path)
    return path


def check() -> int:
    """Read the whole calendar with the kept token and say what came of it."""
    started = time.monotonic()
    try:
        table = CalendarTable.fetch(CHECK_TIMEOUT_SECONDS)
    except Unreadable as error:
        print(f"The calendar could not be read: {error}")
        print(f"Once that is mended, try again with: {COMMAND} --check")
        return 1
    seconds = time.monotonic() - started
    files = {file_id for event in table.events for file_id in event.files}
    print(f"Read the calendar: {len(table.events)} events with an attached file ({len(files)} files), "
          f"{seconds:.1f} s (the guard gives up after {FETCH_TIMEOUT_SECONDS} s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Make the token the guard reads the calendar with, or try it.")
    parser.add_argument("--check", action="store_true", help="read the calendar with the kept token, and time it")
    parser.add_argument("--remote", help="the rclone Drive remote whose OAuth client to use, when several differ")
    parser.add_argument("--no-browser", action="store_true", help="only print the address to sign in at")
    given = parser.parse_args()
    if given.check:
        return check()
    config = Path(os.environ.get("RCLONE_CONFIG") or Path.home() / ".config/rclone/rclone.conf")
    try:
        client_id, client_secret = rclone_client(config, given.remote)
        refresh_token = sign_in(client_id, client_secret, not given.no_browser)
    except Unreadable as error:
        print(f"No token was made: {error}")
        return 1
    token = {"client_id": client_id, "client_secret": client_secret, "refresh_token": refresh_token}
    print(f"Kept the token: {save_token(token)} (keys: {', '.join(token)})")
    return check()


if __name__ == "__main__":
    sys.exit(main())
