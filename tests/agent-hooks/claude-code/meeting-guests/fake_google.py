"""A stand-in for Google on this machine, for meeting-guests.bats: the token endpoint and the
Calendar API's `events.list`, answered from the files of one folder.

    fake_google.py <folder>      prints the port it listens on, and serves until it is killed

`events.json` (and `events-2.json` for a second page) hold the events. `refusal.json`, while it is
there, is what `events.list` answers instead, with a 403. Each request adds a line to `log`.
The token it takes is the client secret `secret-1` with the refresh token `refresh-1`; a sign-in
that brings the code `code-1` is given that refresh token.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

FOLDER = Path(sys.argv[1])
SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
EVENTS_PATH = "/calendar/v3/calendars/primary/events"


class Google(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        self._note(f"POST {self.path} {form.get('grant_type')}")
        if form.get("client_secret") == "secret-1" and form.get("code") == "code-1" and form.get("code_verifier"):
            self._answer(200, {"access_token": "access-1", "refresh_token": "refresh-1", "scope": SCOPE})
        elif form.get("client_secret") == "secret-1" and form.get("refresh_token") == "refresh-1":
            self._answer(200, {"access_token": "access-1"})
        else:
            self._answer(400, {"error": "invalid_grant", "error_description": "Bad Request"})

    def do_GET(self) -> None:  # noqa: N802
        url = urllib.parse.urlsplit(self.path)
        page = dict(urllib.parse.parse_qsl(url.query)).get("pageToken", "1")
        self._note(f"GET {url.path} {page}")
        if url.path != EVENTS_PATH or self.headers["Authorization"] != "Bearer access-1":
            self._answer(404, {})
        elif (refusal := FOLDER / "refusal.json").exists():
            self._answer(403, json.loads(refusal.read_text()))
        else:
            events = FOLDER / ("events.json" if page == "1" else f"events-{page}.json")
            body = {"items": json.loads(events.read_text()) if events.exists() else []}
            if page == "1" and (FOLDER / "events-2.json").exists():
                body["nextPageToken"] = "2"
            self._answer(200, body)

    def _answer(self, status: int, body: dict) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def _note(self, line: str) -> None:
        with (FOLDER / "log").open("a") as log:
            log.write(line + "\n")

    def log_message(self, *args: object) -> None:
        pass


server = HTTPServer(("127.0.0.1", 0), Google)
print(server.server_port, flush=True)
server.serve_forever()
