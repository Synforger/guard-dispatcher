"""Google's Calendar API as far as the guard needs it: the token kept on this machine, and the events
of the primary calendar of the account that token belongs to.

Used by calendar_table.py, which keeps what the events say, and by scripts/google_calendar_token.py,
which makes the token. Only the standard library's `urllib` talks to Google, and everything that goes
wrong is raised as Unreadable with one line saying why.

`GUARD_GOOGLE_URL` stands in for Google's hosts in tests. Only an address of this machine is taken,
so the variable cannot send a token anywhere else.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Iterator
from pathlib import Path

import guard_places
from service_reads.drive_table import Unreadable

#: All the token is asked for: reading calendars.
SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
SIGN_IN_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_HOST = "https://oauth2.googleapis.com"
API_HOST = "https://www.googleapis.com"
STAND_IN_VARIABLE = "GUARD_GOOGLE_URL"
#: An address of this machine and nothing else: `http://127.0.0.1:1@elsewhere` is not one.
LOOPBACK = re.compile(r"http://127\.0\.0\.1:\d+/?")
#: Where the token is kept, under the platform's folder.
TOKEN_FILE = "secrets/guard-dispatcher/google-calendar.json"
#: What the token file has to hold to get an access token with.
TOKEN_KEYS = ("client_id", "client_secret", "refresh_token")
#: The script that makes the token, as a reason names it.
TOKEN_SCRIPT = "scripts/google_calendar_token.py"
#: The most events one page of `events.list` may hold.
PAGE_SIZE = 2500
#: What is asked of each event: nothing of what it is called or says.
EVENT_FIELDS = ("nextPageToken,items(attachments(fileId),attendees(email,resource,additionalGuests),"
                "attendeesOmitted,guestsCanSeeOtherGuests,organizer(email,self))")
#: How long one request may take.
REQUEST_TIMEOUT_SECONDS = 10
#: How much of Google's own message reaches the reason that is shown.
MESSAGE_LENGTH = 300
#: How Google names an API that is not enabled in the client's project (the two spellings of its errors).
NOT_ENABLED = frozenset({"accessNotConfigured", "SERVICE_DISABLED"})


def token_path() -> Path:
    """The file that keeps the token."""
    return (guard_places.platform_root() or Path.home() / "agent-platform") / TOKEN_FILE


def address(host: str, path: str) -> str:
    """The address of `path` on one of Google's hosts, or on the test's stand-in."""
    stand_in = os.environ.get(STAND_IN_VARIABLE, "")
    return (stand_in.rstrip("/") if LOOPBACK.fullmatch(stand_in) else host) + path


def load_token() -> dict[str, str]:
    """The token kept on this machine."""
    path = token_path()
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Unreadable(f"there is no Calendar token ({path}): make one with {TOKEN_SCRIPT}") from None
    except (OSError, ValueError):
        raise Unreadable(f"the Calendar token {path} cannot be read") from None
    if not isinstance(kept, dict) or not all(isinstance(kept.get(key), str) and kept[key] for key in TOKEN_KEYS):
        raise Unreadable(f"the Calendar token {path} lacks one of {', '.join(TOKEN_KEYS)}")
    return {key: kept[key] for key in TOKEN_KEYS}


def ask(url: str, *, form: dict[str, str] | None = None, bearer: str | None = None,
        timeout_seconds: float = REQUEST_TIMEOUT_SECONDS) -> dict:
    """What Google answers: a POST of `form` when one is given, a GET otherwise."""
    import http.client
    import urllib.error
    import urllib.parse
    import urllib.request   # loaded where Google is asked: most hook calls never get here
    body = urllib.parse.urlencode(form).encode() if form is not None else None
    request = urllib.request.Request(url, data=body, headers={"Authorization": f"Bearer {bearer}"} if bearer else {})
    # A proxy of the environment is for the way out of this machine, not for the test's stand-in on it.
    handlers = [urllib.request.ProxyHandler({})] if urllib.parse.urlsplit(url).hostname == "127.0.0.1" else []
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=timeout_seconds) as response:
            answer = json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise Unreadable(_refusal(error.code, error.read())) from None
    except (OSError, http.client.HTTPException) as error:
        raise Unreadable(f"Google could not be reached: {getattr(error, 'reason', error)}") from None
    except ValueError:
        raise Unreadable("Google answered with something that is not JSON") from None
    if not isinstance(answer, dict):
        raise Unreadable("Google answered with something that is not a record")
    return answer


def access_token(token: dict[str, str]) -> str:
    """A new access token for the kept refresh token."""
    answer = ask(address(TOKEN_HOST, "/token"), form={**token, "grant_type": "refresh_token"})
    if not isinstance(answer.get("access_token"), str):
        raise Unreadable("Google gave no access token")
    return answer["access_token"]


def events(bearer: str, deadline: float) -> Iterator[dict]:
    """Every event of the primary calendar, past and to come, a recurring one once and each of its
    changed occurrences on its own. Raises Unreadable, rather than stop half way, when `deadline`
    (as `time.monotonic` counts) passes."""
    import urllib.parse
    page = ""
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Unreadable("reading the calendar took too long")
        query = {"maxResults": PAGE_SIZE, "showDeleted": "true", "fields": EVENT_FIELDS}
        if page:
            query["pageToken"] = page
        url = address(API_HOST, f"/calendar/v3/calendars/primary/events?{urllib.parse.urlencode(query)}")
        answer = ask(url, bearer=bearer, timeout_seconds=min(remaining, REQUEST_TIMEOUT_SECONDS))
        items = answer.get("items", [])
        if not isinstance(items, list):
            raise Unreadable("Google answered with something that is not a list of events")
        yield from (item for item in items if isinstance(item, dict))
        page = answer.get("nextPageToken")
        if not page:
            return


def _refusal(status: int, body: bytes) -> str:
    """Why Google refused, in one line, from the body of its answer."""
    try:
        error = json.loads(body)["error"]
        if isinstance(error, str):    # the token endpoint names the error by a word
            if error == "invalid_grant":
                return f"Google no longer takes the refresh token (invalid_grant): make a new one with {TOKEN_SCRIPT}"
            return f"Google refused the token ({error})"
        message = " ".join(str(error.get("message", "")).split())[:MESSAGE_LENGTH]
        reasons = {entry.get("reason") for key in ("errors", "details") for entry in error.get(key, [])}
    except (ValueError, KeyError, TypeError, AttributeError):
        return f"Google answered {status}"
    if reasons & NOT_ENABLED:
        return ("the Calendar API is not enabled in the Google Cloud project of the OAuth client "
                f"(accessNotConfigured): {message}")
    return f"Google answered {status}: {message}"
