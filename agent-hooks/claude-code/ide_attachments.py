"""What a connected editor brings into a conversation, counted as reading the files it names.

Called by area-guard.py before it judges a call (`mark`: the files the editor handed the
conversation, `refusal` and `as_read`: the editor's own tools).

Claude Code connected to an editor puts the lines the operator selected, or the path of the file in
front, into the conversation with the operator's next message. No tool call reads them, so no hook
sees them come in. The conversation's record does show them:

- from the terminal (`--ide`, `/ide`): a row of an attachment, `selected_lines_in_ide` or
  `opened_file_in_ide`, with the file in `filename`
- from `@<absolute path>` typed in a message, whichever way it got there: a row of an attachment, `file`
  (the text, with the path in `filename`) or `directory` (the names in it, with the path in `path`)
- from the chat panel of the editor's extension: a text block of the operator's message that opens
  with `<ide_selection>` or `<ide_opened_file>`. A message sent while the agent works is in a
  `queued_command` attachment, with the same blocks. A tag further into a block is text someone
  quoted, and counts for nothing.

The record is read from where the session's last call left off (`<marks folder>/<session>.ide`), and
from its start when it is another file or has become shorter. A record that cannot be read marks
nothing: it would stop every session, with an editor or without.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402
import path_checks  # noqa: E402
import session_state  # noqa: E402

STATE = guard_places.marks_folder()
ATTACHMENTS = frozenset({"selected_lines_in_ide", "opened_file_in_ide"})
#: The attachments `@<path>` makes, and the field of each that holds the absolute path.
AT_ATTACHMENTS = {"file": "filename", "directory": "path"}
SELECTION_OPENING = "<ide_selection>"
OPENED_OPENING = "<ide_opened_file>"
#: The head of each of the chat panel's two blocks, with the file's absolute path. The wordings
#: without the line numbers or the first "the" are ones the extension still reads back.
SELECTION = re.compile(r"<ide_selection>The user selected (?:the lines \d+ to \d+ )?from (/[^\n]+):\n")
OPENED = re.compile(r"<ide_opened_file>The user opened (?:the )?file (/[^\n]+) in (?:the )?(?:IDE|editor)\b"
                    r"[^\n]*</ide_opened_file>")
#: A line of the record with neither of these holds nothing to count, and is not parsed.
LINE_HINTS = (b"_in_ide", b"<ide_", b'"type":"file"', b'"type":"directory"')
DIAGNOSTICS = "mcp__ide__getDiagnostics"
RUNS_CODE = "mcp__ide__executeCode"
REFUSED_CODE = (f"area-guard: an agent does not run code in the editor's notebook kernel ({RUNS_CODE}): the guard "
                f"cannot tell what it reads or sends. Run it with Bash")
REFUSED_EVERY_FILE = (f"area-guard: name the one file to diagnose: call {DIAGNOSTICS} again with `uri` set to its "
                      f"file:// URI (without one the editor answers for every file it has)")


def mark(transcript: str | None, session: str, areas_of: Callable[[str], set[str]], every_area: set[str]) -> None:
    """Mark the session with the files its record shows an editor handed it since the last call.
    `areas_of` gives the areas reading a file counts as. A file it cannot answer for may be anywhere,
    and counts as `every_area`."""
    if not transcript:
        return
    position = STATE / f"{session}.ide"
    try:
        files, reached = _unread(transcript, _load(position))
    except OSError:
        return
    found: set[str] = set()
    for file in files:
        try:
            found |= areas_of(file)
        except (path_checks.Unjudged, OSError, ValueError):
            found |= every_area
    if found:
        session_state.add(STATE, session, areas=found)
    # After the marks: a call running at the same time that sees the new position finds them saved.
    _save(position, reached)


def refusal(tool: str, args: dict) -> str | None:
    """Why a call of one of the editor's tools does not run, or None."""
    if tool == RUNS_CODE:
        return REFUSED_CODE
    if tool == DIAGNOSTICS and _diagnosed_file(args) is None:
        return REFUSED_EVERY_FILE
    return None


def as_read(tool: str, args: dict) -> tuple[str, dict]:
    """The editor's diagnostics of a file, as the Read of that file they are judged as; any other
    call as it is. For a call `refusal` let through."""
    if tool != DIAGNOSTICS:
        return tool, args
    return "Read", {"file_path": _diagnosed_file(args)}


def _files_in(row: object) -> list[str]:
    """The files a row of a conversation record shows an editor handed over."""
    if not isinstance(row, dict):
        return []
    attachment = row.get("attachment")
    if row.get("type") == "attachment" and isinstance(attachment, dict):
        if attachment.get("type") in ATTACHMENTS:
            file = attachment.get("filename")
            return [file] if isinstance(file, str) and file else []
        if attachment.get("type") in AT_ATTACHMENTS:
            file = attachment.get(AT_ATTACHMENTS[attachment["type"]])
            return [file] if isinstance(file, str) and file.startswith("/") else []
        content = attachment.get("prompt") if attachment.get("type") == "queued_command" else None
    elif row.get("type") == "user" and isinstance(row.get("message"), dict):
        content = row["message"].get("content")
    else:
        return []
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    if not isinstance(content, list):
        return []
    texts = [block.get("text") for block in content if isinstance(block, dict) and block.get("type") == "text"]
    return [file for text in texts if isinstance(text, str) and (file := _file_of_block(text))]


def _file_of_block(text: str) -> str | None:
    """The file a text block names when it is one of the chat panel's two: it opens with the tag and
    holds the closing one."""
    text = text.lstrip()
    if text.startswith(SELECTION_OPENING) and "</ide_selection>" in text:
        found = SELECTION.match(text)
    elif text.startswith(OPENED_OPENING):
        found = OPENED.match(text)
    else:
        return None
    return found[1] if found else None


def _unread(transcript: str, last: dict) -> tuple[list[str], dict]:
    """The files named in the record's lines after the position `last`, and the position reached: the
    end of the last whole line."""
    files: list[str] = []
    with open(transcript, "rb") as record:
        status = os.fstat(record.fileno())
        is_same_record = last.get("record") == transcript and last.get("inode") == status.st_ino
        offset = last["offset"] if is_same_record and 0 <= last["offset"] <= status.st_size else 0
        record.seek(offset)
        for line in record:
            if any(hint in line for hint in LINE_HINTS):
                try:
                    files += _files_in(json.loads(line))
                except (ValueError, RecursionError):
                    pass
            if not line.endswith(b"\n"):
                break       # still being written: read again from its start next time
            offset += len(line)
    return files, {"record": transcript, "inode": status.st_ino, "offset": offset}


def _load(position: Path) -> dict:
    """Where the last call left off; nothing when that is not kept or cannot be read."""
    try:
        last = json.loads(position.read_text())
    except (OSError, ValueError):
        return {}
    return last if isinstance(last, dict) and isinstance(last.get("offset"), int) else {}


def _save(position: Path, reached: dict) -> None:
    """Keep the position. One that cannot be kept only makes the next call read the lines again."""
    written = position.with_name(f".{position.name}.{os.getpid()}")
    try:
        position.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(json.dumps(reached))
        os.replace(written, position)
    except OSError:
        pass


def _diagnosed_file(args: dict) -> str | None:
    """The file `uri` names, read as the extension reads it (a path as it stands, anything else as a
    URI), or None when it names no file of this machine."""
    uri = args.get("uri")
    if not isinstance(uri, str):
        return None
    if uri.startswith("/"):
        return uri
    from urllib.parse import unquote, urlsplit   # loaded where it is used: few calls diagnose
    try:
        parts = urlsplit(uri)
    except ValueError:
        return None
    path = unquote(parts.path)
    return path if parts.scheme == "file" and parts.netloc in ("", "localhost") and path.startswith("/") else None
