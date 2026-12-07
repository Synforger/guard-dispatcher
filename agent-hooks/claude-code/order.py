"""The operator's order for a send, and the operator's yes to a change of the guard: judged from
the session's transcript (Claude Code side).

A destination declared with `order` in destinations.txt (see scanners/destinations/send-scan.py) takes a send
only when all of these hold, read from the transcript Claude Code keeps for the session:

1. The operator's last message orders a send: it holds one of the order phrases of
   `$GUARD_CONFIG_DIR/orders.txt`, outside quotes, in a sentence that does not ask (no `?`) and
   does not go on with one of the file's cancelling tails. Only a message the operator typed
   counts -- one that opens a turn, or one typed while the agent works (Claude Code keeps that
   one as a queued command): a tool result, a hook's text, a task's notice or a skill's text
   never does.
2. In its replies just before that message (after the operator's previous one), the agent showed
   this very call in a fenced block:

       ```send
       tool: slack_send_message
       channel_id: C0123ABCD   a label for the reader
       message:
       The text, as many lines as it takes.
       ```

   A key whose line holds a value takes the first word as the value (the rest is a label for the
   reader), or, when the value opens with `"`, `[` or `{`, the JSON string, list or object up to
   its end (`summary: "A B on Friday"`, with `\\n` for a line break); a key with nothing after the
   colon takes every line after it, so it comes last. The
   call's input must carry exactly the shown keys with the shown values (a false or empty value
   counts as absent; a Bash call's `description`, `timeout` and `run_in_background` are left out
   on both sides, see `NOTES`), and `tool` names the tool (its last part, or the whole name). A text that
   holds a ``` line of its own goes in a longer fence (````send ... ````).
3. Each shown block is spent by one call. The guard keeps what it let through beside the
   session's marks (`<session>.orders/`), since the transcript does not hold a call until it has
   run; a call the transcript shows as refused or failed gives its block back.

Claude Code writes the transcript behind the conversation, so the guard checks that it has caught
up: the call's `prompt_id` must be the one the transcript holds for the operator's last message
(or, when that message was typed while the agent worked, one the transcript holds at all). When
it has not, the send is refused and passes on a later try.

So an order typed by mistake lets through only the text the operator saw, and the agent can
neither change the text after the order nor send twice on one order. The agent cannot write the
transcript or the guard's settings (area-guard refuses it), so it cannot make an order itself.

orders.txt holds one phrase per line; a line starting with `!` is a cancelling tail (the words
right after a phrase that turn it into something else: asking leave, a negation, the past).
With no file, nothing is ever ordered.

A line starting with `>` is how a relayed message opens. A client that carries messages between
agent sessions types them into the receiver's terminal, where they are recorded as typed text;
it opens each with a fixed line, and a message opening with that line is never the operator's:
it orders nothing, and a turn it opened takes no order. This holds only while agents cannot
reach the client's own way of typing as the operator: declare that endpoint `block` in
destinations.txt (a `local:` or `tmux:` name, see outgoing.py).

The same holds for a call the entry guard keeps for the operator (a change of the guard's settings
or of the hooks, see area-guard.py), with two differences. The agent shows it in a ```guard block
and asks; the operator's last message answers yes: it opens with one of the approving phrases, the
lines of orders.txt starting with `+` (with none, the built-in `APPROVALS`), as a word that ends
there (`opens_with_yes`), with the same cancelling tails. An order is found anywhere in the message;
a yes is only its first word, as short phrases such as `ok` sit inside other words. A send is ordered and a change approved apart: a ```send block takes no yes, and
a ```guard block no order.

The `>` and `>>` lines may also sit in openings.txt, beside orders.txt, which an agent may add to
under the operator's grant: a line added there only takes words out of what counts as the
operator's, so it needs no yes, and taking one away does (area-guard.py). A line `include <file>` there reads more of them from another file
in the same form, so a client keeps the openings of what it types in its own repository and adds
one with no hand here. Only a regular file that reads as text is read: an `include` of anything else
(a pipe, a device, a folder, a path no file can have) gives none, and the other lines stand. A `>` or
`>>` line, wherever it sits, is read only when its opening holds MIN_OPENING_LENGTH characters: a
shorter one fits what the operator types. `order.py --openings` prints every opening, one per line
with its `>` or `>>`, for whatever else tells a relayed message apart, and on stderr every line it
does not read.

A line starting with `>>` is how a message relayed from a session on another machine opens. It is
a relayed message like any other, and it also holds the session it came into (`held`): whoever
sits at that other machine can have such a message written, so until the operator types a message
of their own here, the session runs only what reads. The agent tells the operator what the message
asks and waits; the operator's next message, whatever it says, is what the session then goes by.
A message relayed from a session on this machine does not lift the hold: only typing does.

A turn a relayed message opened takes an order or a yes in one case: the operator answered in the
tab that sent it. A client may put the operator's last message in the sender's tab at the head of
what it relays (`<operator-said>`, written by the client, never by the sender), and keeps which
conversation each tab runs (`tab_bindings`). The call then passes when, in the sender's
conversation, that message is the last one the operator typed, it orders the send or approves the
change, and the sender's agent showed this very call in a block just before it, as above. So the
operator still saw the call they answered, only in another tab; one shown block lets the call
through once, in the sender's tab or in this one. A message from another machine never carries the
operator's words.
"""

from __future__ import annotations

import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402

ORDERS = guard_places.setting("orders.txt")
#: Which conversation each tab of the client runs, kept by the client: tab id -> {jsonl_path, confirmed}.
TAB_BINDINGS = "state/claude-pwa-client/data/jsonl_bindings.json"
OPENINGS = guard_places.setting("openings.txt")
INCLUDE = "include "
#: The fewest characters the opening of a `>` or `>>` line holds. A shorter one (`>> h`) opens messages
#: the operator types too, which then count as relayed, or hold the session. The shortest line a client
#: lists is about three times this.
MIN_OPENING_LENGTH = 12
#: Why a file that is not there gives no line: it may be there later, so a line naming it can be added.
NOT_THERE = "names a file that is not there"
#: Each line of the openings this process did not read, with why (`order.py --openings` prints them).
UNREAD: dict[str, str] = {}
# A fence of three or more backticks, closed by one of the same length.
SEND, CHANGE = "send", "guard"
BLOCKS = {kind: re.compile(rf"^(`{{3,}}){kind}[ \t]*\n(.*?)^\1[ \t]*$", re.S | re.M) for kind in (SEND, CHANGE)}
KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(.*)$")
# Quoted text and pasted text are what someone else wrote or what is to be sent, not an order.
QUOTED = re.compile(r"「[^」]*」|『[^』]*』|<pasted_content[^>]*>.*?</pasted_content[^>]*>", re.S)
# How pasted text opens: Claude Code records a multi-line paste wrapped in this tag.
PASTED_OPENING = re.compile(r"^\s*<pasted_content[^>\n]*>\s*")
SENTENCE_END = re.compile(r"[。．！!\n]")
# Line breaks `str.splitlines()` splits at that JSON writes as they are, and their escapes.
LINE_BREAKS_IN_JSON = str.maketrans({c: f"\\u{ord(c):04x}" for c in "\x85\u2028\u2029"})
# A tool whose last part says it drafts keeps the text in the operator's own account.
DRAFT = re.compile(r"(^|_)drafts?(_|$)", re.I)
SHOW = {SEND: "Show the call in a ```send block and wait for the operator's order",
        CHANGE: "Show the call in a ```guard block (`tool: Bash`, then `command:` and the command on "
                "the lines after it), ask the operator, and wait for their yes"}
# Input keys of a tool that change neither what the call runs nor where it acts: they label it or
# say how long to wait for it, and a block shows what runs. Only Bash: a send tool's `description`
# can be what it sends.
NOTES = {"Bash": frozenset({"description", "timeout", "run_in_background"})}
# What an operator answers when asked whether a change may be made, when orders.txt names none.
APPROVALS = ("はい", "お願い", "どうぞ", "いいよ", "いいです", "やって", "変えて", "外して", "OK", "ok", "yes", "Yes")
# What may be joined to an approving phrase with no space and leave it a yes.
YES_ENDINGS = ("いたします", "致します", "します", "です", "ください", "下さい", "おいて", "よ", "ね")
# The head of a message a client relayed with the operator's words in the sender's tab: the client's
# opening line, the envelope naming the sender's tab, and the operator's words as the first thing in it.
ANSWERED_ELSEWHERE = re.compile(r"^[^\n]*\n<agent-message from=\"[^\n]*?\" session=\"([\w-]+)\">\n"
                                r"<operator-said>\n(.*?)\n</operator-said>\n", re.S)
# How much of a transcript is read at a time when it is read from its end.
TAIL_PIECE = 256 * 1024


def is_draft(tool: str) -> bool:
    return bool(DRAFT.search(tool.rsplit("__", 1)[-1]))


def settings() -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    """(order phrases, cancelling tails, openings of a relayed message, those of them that open a
    message from another machine, approving phrases) from orders.txt; none when it is missing."""
    if not ORDERS.is_file():
        return [], [], [], [], []
    orders, tails, relays, far, approvals = [], [], [], [], []
    for line in ORDERS.read_text(encoding="utf-8").splitlines() + opening_lines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("+"):
            if line[1:].strip():
                approvals.append(line[1:].strip())
        elif line.startswith(">"):
            mark, opening = split_opening(line)
            if why := opening_fault(opening):
                UNREAD[line] = why
                continue
            relays.append(opening)
            if mark == ">>":
                far.append(opening)
        elif line.startswith("!"):
            if line[1:].strip():
                tails.append(line[1:].strip())
        elif line:
            orders.append(line)
    return orders, tails, relays, far, approvals or list(APPROVALS)


def opening_lines() -> list[str]:
    """The `>` and `>>` lines of openings.txt and of the files its `include` lines name (one level:
    an included file's own `include` lines are not followed). Any other line there is not read, so
    the file never adds an order, a tail or an approving phrase."""
    out = []
    for line in read_openings(OPENINGS)[0]:
        line = line.split("#", 1)[0].strip()
        if line.startswith(INCLUDE):
            found, why = read_included(line)
            if why:
                UNREAD[line] = why
            out += [x.strip() for x in found if x.strip().startswith(">")]
        elif line.startswith(">"):
            out.append(line)
    return out


def read_openings(path: Path) -> tuple[list[str], str | None]:
    """(the lines of openings.txt or of a file it includes, why none could be read). Never raises and
    never waits: only a regular file is opened, as a pipe waits for a writer and a device such as
    /dev/zero never ends."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return [], "names what is no regular file"
        return path.read_text(encoding="utf-8").splitlines(), None
    except FileNotFoundError:
        return [], NOT_THERE
    except (OSError, ValueError) as error:
        return [], f"names a file that cannot be read ({type(error).__name__})"


def read_included(line: str) -> tuple[list[str], str | None]:
    """read_openings of the file an `include` line names."""
    target = included(line)
    return read_openings(target) if target else ([], "names no path")


def split_opening(line: str) -> tuple[str, str]:
    """(`>` or `>>`, the opening) of a line that begins with `>`."""
    mark = ">>" if line.startswith(">>") else ">"
    return mark, line[len(mark):].strip()


def opening_fault(opening: str) -> str | None:
    """Why the opening of a `>` or `>>` line is not read, or None."""
    if len(opening) < MIN_OPENING_LENGTH:
        return f"opens with fewer than {MIN_OPENING_LENGTH} characters, which fits what the operator types"
    return None


def line_fault(line: str) -> str | None:
    """Why a line added to orders.txt, openings.txt or a file openings.txt includes would not be read,
    or None. A line that is no opening and no `include` is not judged here, and an `include` of a file
    that is not there yet is no fault."""
    line = line.split("#", 1)[0].strip()
    if line.startswith(">"):
        return opening_fault(split_opening(line)[1])
    if line.startswith(INCLUDE):
        why = read_included(line)[1]
        return None if why == NOT_THERE else why
    return None


def included(line: str) -> Path | None:
    """The file an `include` line of openings.txt names, or None for any other line and for one that
    names a path no file can have (one holding a NUL)."""
    if not line.startswith(INCLUDE) or "\0" in line:
        return None
    return Path(os.path.expanduser(os.path.expandvars(line[len(INCLUDE):].strip())))


def included_files() -> list[Path]:
    """The files openings.txt includes, whether or not they are there."""
    return [target for line in read_openings(OPENINGS)[0]
            if (target := included(line.split("#", 1)[0].strip())) is not None]


def phrases() -> tuple[list[str], list[str]]:
    return settings()[:2]


def relayed(text: str) -> bool:
    """Whether a message is one a client relayed from another session: it opens with one of the
    `>` lines of orders.txt. It reaches the terminal as typing does, but the operator did not
    write it. A client delivers by pasting, so the opening may stand inside the tag pasted text
    is recorded in."""
    text = PASTED_OPENING.sub("", text, count=1).lstrip()
    return any(text.startswith(opening) for opening in settings()[2])


def from_another_machine(text: str) -> bool:
    """Whether a message is one a client relayed from a session on another machine: it opens with
    one of the `>>` lines of orders.txt."""
    text = PASTED_OPENING.sub("", text, count=1).lstrip()
    return any(text.startswith(opening) for opening in settings()[3])


def orders_a_send(text: str) -> bool:
    orders, tails = phrases()
    return holds_phrase(text, orders, tails)


def approves_a_change(text: str) -> bool:
    found = settings()
    return opens_with_yes(text, found[4], found[1])


def opens_with_yes(text: str, wanted: list[str], tails: list[str]) -> bool:
    """Whether a message opens with one of the approving phrases, as a word that ends there: only
    another of them or a polite ending (`YES_ENDINGS`) may run on from it. As for an order, its
    sentence does not ask and no cancelling tail follows the phrase."""
    said = text.lstrip()
    phrases_first = sorted(filter(None, wanted), key=len, reverse=True)
    word = next((phrase for phrase in phrases_first if said.startswith(phrase)), None)
    if word is None:
        return False
    rest = said[len(word):]
    unquoted = QUOTED.sub("", rest)
    end = SENTENCE_END.search(unquoted)
    sentence = unquoted[: end.start()] if end else unquoted
    if "?" in sentence or "？" in sentence or any(sentence.lstrip().startswith(t) for t in tails):
        return False
    runs_on = sorted((*phrases_first, *YES_ENDINGS), key=len, reverse=True)
    while rest[:1].isalnum():
        # Japanese puts no space between words: what is joined to the yes must itself be a yes
        joined = next((part for part in runs_on if rest.startswith(part)), None)
        if joined is None:
            return False
        rest = rest[len(joined):]
    return True


def holds_phrase(text: str, wanted: list[str], tails: list[str]) -> bool:
    """Whether a message says one of the phrases, outside quotes, in a sentence that does not ask
    and does not go on with a cancelling tail."""
    text = QUOTED.sub("", text)
    for phrase in wanted:
        start = 0
        while (at := text.find(phrase, start)) >= 0:
            start = at + len(phrase)
            rest = text[start:]
            end = SENTENCE_END.search(rest)
            sentence = rest[: end.start()] if end else rest
            # a tail follows the phrase with or without a space (`send it later`, `送信してない`)
            if "?" in sentence or "？" in sentence or any(sentence.lstrip().startswith(t) for t in tails):
                continue
            return True
    return False


def rows(transcript: str | None) -> list[dict]:
    """The main conversation's rows; none when the transcript cannot be read. A subagent's rows
    are not the operator's conversation."""
    out = []
    try:
        with open(transcript or "", encoding="utf-8") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and not row.get("isSidechain"):
                    out.append(row)
    except OSError:
        return []
    return out


def lines_from_the_end(transcript: str | None):
    """The transcript's lines, newest first, a piece of the file at a time: a session's transcript
    runs to many megabytes, and what `held` looks for is near its end."""
    try:
        with open(transcript or "", "rb") as fh:
            fh.seek(0, os.SEEK_END)
            at, rest = fh.tell(), b""
            while at > 0:
                step = min(TAIL_PIECE, at)
                at -= step
                fh.seek(at)
                parts = (fh.read(step) + rest).split(b"\n")
                rest = parts[0]
                yield from reversed(parts[1:])
            if rest:
                yield rest
    except OSError:
        return


def held(transcript: str | None) -> bool:
    """Whether the session is held: going back from the end of its conversation, a message
    relayed from another machine comes before any message the operator typed. A message relayed
    from a session on this machine is passed over, so it does not lift the hold. With no `>>`
    line in orders.txt nothing is ever held, and nothing is read."""
    if not settings()[3]:
        return False
    for raw in lines_from_the_end(transcript):
        # only a row that came in at the terminal matters: skip the rest without parsing them
        if b'"user"' not in raw and b"queued_command" not in raw:
            continue
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        text = entered(row) if isinstance(row, dict) and not row.get("isSidechain") else None
        if text is None or not text.strip():
            continue
        if from_another_machine(text):
            return True
        if not relayed(text):
            return False
    return False


def blocks(content) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def content(row: dict) -> list[dict]:
    return blocks((row.get("message") or {}).get("content"))


def text_of(parts: list[dict]) -> str:
    return "\n".join(b.get("text", "") for b in parts if b.get("type") == "text")


def human(origin) -> bool:
    return isinstance(origin, dict) and origin.get("kind") == "human"


def entered(row: dict) -> str | None:
    """The text of a message that came in at the terminal, or None for any other row: one that
    opens a turn (a user row), or one that came while the agent works (a queued command)."""
    if row.get("type") == "user" and human(row.get("origin")) and not row.get("isMeta"):
        return text_of(content(row))
    queued = row.get("attachment") if row.get("type") == "attachment" else None
    if isinstance(queued, dict) and queued.get("type") == "queued_command" \
            and queued.get("commandMode") == "prompt" and human(queued.get("origin")):
        return text_of(blocks(queued.get("prompt")))
    return None


def typed(row: dict) -> str | None:
    """The text of a message the operator typed, or None for any other row. A message a client
    relayed from another session came in at the terminal too, and is not the operator's."""
    text = entered(row)
    return None if text is None or relayed(text) else text


def shown_value(rest: str) -> str:
    """The value a key's line shows, spelled as `value()` spells an input. One that opens a JSON
    string, list or object is read as JSON up to its end (`"A B on Friday"` holds its spaces, and
    `\\n` its line breaks), and the rest is a label; any other value is the first word."""
    if rest[:1] in ('"', "[", "{"):
        try:
            shown, _ = json.JSONDecoder().raw_decode(rest)
        except ValueError:
            shown = None
        if shown is not None:
            return shown if isinstance(shown, str) else value(shown) or ""
    return rest.split()[0]


def shown_calls(text: str, kind: str = SEND) -> list[dict[str, str]]:
    calls = []
    for _, body in BLOCKS[kind].findall(text):
        fields: dict[str, str] = {}
        lines = body.splitlines()
        for i, line in enumerate(lines):
            m = KEY.match(line)
            if not m:
                continue
            key, rest = m.group(1), m.group(2).strip()
            if rest:
                fields[key] = shown_value(rest)
            else:
                fields[key] = "\n".join(lines[i + 1:]).rstrip("\n")
                break
        if fields:
            calls.append(fields)
    return calls


def value(v) -> str | None:
    """The input value as the shown text spells it; None when it counts as absent."""
    if v is None or v is False or v == "" or v == [] or v == {}:
        return None
    if v is True:
        return "true"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return v.rstrip("\n")
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def compared(tool: str, fields: dict) -> dict[str, str]:
    """The input of a call as a shown block and the call are compared: present values as the text
    spells them, less the keys that only annotate the call (`NOTES`)."""
    notes = NOTES.get(tool, frozenset())
    return {k: s for k, v in fields.items() if k not in notes and (s := value(v)) is not None}


def block_for(tool: str, args: dict, kind: str = SEND) -> str | None:
    """The block that shows this very call, as `shown_calls()` reads it back: `tool:` and every
    compared key. One value goes last, on the lines after its key: the last that runs over several
    lines, or else the last that holds a space (a command, a message), when its only line breaks
    are `\\n` (the block is split into lines as `str.splitlines()` splits, then joined with `\\n`).
    A list or an object is written as its JSON; any other value with a space, a quote or a bracket
    at its head, or a line break, as a JSON string. The fence is longer than any run of backticks
    a value opens a line with. None when a key cannot be written as a key line."""
    fields = compared(tool, args)
    if "tool" in fields or any(not KEY.match(f"{key}:") for key in fields):
        return None
    lastable = [k for k in fields if fields[k].splitlines() == fields[k].split("\n")]
    lasting = next((k for k in reversed(lastable) if "\n" in fields[k]), None) or \
        next((k for k in reversed(lastable) if any(c.isspace() for c in fields[k])), None)
    lines = [f"tool: {tool.rsplit('__', 1)[-1]}"]
    for key, text in fields.items():
        if key == lasting:
            continue
        plain = text and not any(c.isspace() for c in text) and text[0] not in '"[{'
        if isinstance(args.get(key), (list, dict)):
            lines.append(f"{key}: {one_line(text)}")    # JSON already, read back as the same list or object
        else:
            lines.append(f"{key}: {text if plain else one_line(json.dumps(text, ensure_ascii=False))}")
    if lasting is not None:
        lines += [f"{lasting}:", fields[lasting]]
    body = "\n".join(lines)
    runs = [len(m.group(0)) for m in re.finditer(r"^`+", body, re.M)]
    fence = "`" * max(3, max(runs, default=0) + 1)
    return f"{fence}{kind}\n{body}\n{fence}"


def one_line(text: str) -> str:
    """JSON text kept on one line: the characters `str.splitlines()` breaks at and JSON leaves as
    they are (it escapes the control characters below a space itself) written as escapes."""
    return text.translate(LINE_BREAKS_IN_JSON)


def how_to_show(tool: str, args: dict, kind: str) -> str:
    """What a refusal tells the agent to do: the words that count as the operator's order or yes,
    and the block that shows this call, for the agent to show before asking."""
    found = settings()
    words, tails = (found[0] if kind == SEND else found[4]), found[1]
    asked = "order" if kind == SEND else "yes"
    if words:
        opening = "" if kind == SEND else ", opening the message"
        counted = (f"Only these words of the operator count as the {asked}: {', '.join(words)} "
                   f"(orders.txt){opening}; other words do not, nor one in a sentence that asks (`?`)")
        if tails:
            counted += f" or goes on with {', '.join(tails)}"
    else:
        counted = f"orders.txt names no words, so nothing counts as the operator's {asked}"
    block = block_for(tool, args, kind)
    if block is None:
        return f"{SHOW[kind]}. {counted}"
    return f"{SHOW[kind]}. {counted}. One block per call, holding this call as it is:\n{block}"


def same(shown: dict[str, str], tool: str, args: dict) -> bool:
    shown = dict(shown)
    name = shown.pop("tool", None)
    if name not in (tool, tool.rsplit("__", 1)[-1]):
        return False
    return compared(tool, args) == compared(tool, shown)


class Ordered(NamedTuple):
    """A call the operator ordered: what one shown block lets through."""
    order: str         # the row of the operator's message that ordered it
    call: str          # the call, as a digest of its tool and input
    shown: int         # how many blocks showed this very call
    failed: set[str]   # calls since the order that the transcript shows refused or failed
    session: str | None = None   # the session whose blocks these are, when not the caller's


def tab_bindings() -> Path | None:
    """The client's table of which conversation each tab runs, or None without a platform root."""
    named = os.environ.get("GUARD_TAB_BINDINGS")
    root = guard_places.platform_root()
    return Path(named) if named else (root / TAB_BINDINGS if root else None)


def tab_transcript(tab: str) -> str | None:
    """The transcript of the conversation a tab of this machine runs, when the client confirmed it."""
    table = tab_bindings()
    try:
        entry = json.loads(table.read_text(encoding="utf-8")).get(tab) if table else None
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(entry, dict) or entry.get("confirmed") is not True:
        return None
    path = entry.get("jsonl_path")
    return path if isinstance(path, str) and Path(path).is_file() else None


def digest_of(tool: str, args: dict) -> str:
    import hashlib   # loaded where it is used: most calls are not sends, and never get here
    return hashlib.sha256(json.dumps([tool.rsplit("__", 1)[-1], compared(tool, args)], ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()[:16]


def answered_elsewhere(opened: str, tool: str, args: dict, kind: str, after: list[dict]) -> tuple[str | None, Ordered | None]:
    """(why not, None) or (None, the order) for a call in a turn that `opened`, a relayed message,
    started: it passes only on the operator's answer in the sender's tab (see the module's notes).
    `after` is this session's rows since that message, for the calls that failed since."""
    show = how_to_show(tool, args, kind)
    what = "orders a send" if kind == SEND else "approves a change"
    plain = ("this turn was opened by a message relayed from another session, not by the operator, "
             f"and only the operator {what}. {show}, or have the operator answer the same block in the "
             "tab that sent the message, which then relays it with the operator's words")
    text = PASTED_OPENING.sub("", opened, count=1).lstrip()
    found = ANSWERED_ELSEWHERE.match(text)
    if found is None or from_another_machine(opened):
        return plain, None
    tab, words = found.groups()
    transcript = tab_transcript(tab)
    if transcript is None:
        return f"the client keeps no confirmed conversation for the sending tab {tab}. {show}", None
    history = rows(transcript)
    said = [(i, t) for i, r in enumerate(history) if (t := typed(r)) is not None]
    if not said or said[-1][1].strip() != words.strip():
        return ("the operator's words this message carries are not the last the operator typed in the "
                f"sending tab {tab}. {show}"), None
    last, message = said[-1]
    if not (orders_a_send(message) if kind == SEND else approves_a_change(message)):
        return f"the operator's words this message carries do not say yes. {show}", None
    before = said[-2][0] if len(said) > 1 else -1
    matching = sum(1 for r in history[before + 1:last] if r.get("type") == "assistant"
                   for c in shown_calls(text_of(content(r)), kind) if same(c, tool, args))
    if not matching:
        return (f"the sending tab {tab} did not show this call just before the operator's answer (a ```{kind} "
                f"block with the same tool and the same input). {show}"), None
    failed = {b.get("tool_use_id") for r in after if r.get("type") == "user"
              for b in content(r) if b.get("type") == "tool_result" and b.get("is_error")}
    return None, Ordered(str(history[last].get("uuid") or last), digest_of(tool, args), matching,
                         failed - {None}, Path(transcript).stem)


def ordered(tool: str, args: dict, event: dict | None, kind: str = SEND) -> tuple[str | None, Ordered | None]:
    """(why this call has no order from the operator, None), or (None, the order it has). `kind` is
    SEND for a send the operator orders, CHANGE for a change of the guard the operator approves."""
    show = how_to_show(tool, args, kind)
    what, none = ("orders a send", "orders no send") if kind == SEND else ("approves a change", "approves no change")
    event = event or {}
    history = rows(event.get("transcript_path"))
    if not history:
        return "the session's transcript cannot be read, so the operator's order cannot be seen", None
    # The transcript is written behind the conversation: a message it does not hold yet would
    # leave an older one standing as the last.
    prompt = event.get("prompt_id")
    opening = next(((i, t) for i, r in enumerate(history) if r.get("type") == "user"
                    and r.get("promptId") == prompt and (t := entered(r)) is not None), None)
    if opening is not None and relayed(opening[1]):
        return answered_elsewhere(opening[1], tool, args, kind, history[opening[0] + 1:])
    said = [(i, text) for i, r in enumerate(history) if (text := typed(r)) is not None]
    if not said:
        return "the operator has not written anything in this session yet", None
    last, message = said[-1]
    before = said[-2][0] if len(said) > 1 else -1
    holds = history[last].get("promptId") == prompt if history[last].get("type") == "user" \
        else any(r.get("type") == "user" and r.get("promptId") == prompt for r in history)
    if not prompt or not holds:
        return ("the session's transcript does not hold the operator's latest message yet, so the "
                "order cannot be seen. Try the call again"), None
    if not (orders_a_send(message) if kind == SEND else approves_a_change(message)):
        return f"the operator's last message {none}. {show}", None
    shown = [c for r in history[before + 1:last] if r.get("type") == "assistant"
             for c in shown_calls(text_of(content(r)), kind)]
    matching = sum(1 for c in shown if same(c, tool, args))
    if not matching:
        return (f"this call is not one the agent showed just before the operator's answer (a ```{kind} "
                f"block with the same tool and the same input). {show}"), None
    failed = {b.get("tool_use_id") for r in history[last + 1:] if r.get("type") == "user"
              for b in content(r) if b.get("type") == "tool_result" and b.get("is_error")}
    return None, Ordered(str(history[last].get("uuid") or last), digest_of(tool, args), matching, failed - {None})


#: The orders this process has spent a block of: a call that needs the same block twice takes it once.
_SPENT: list[Ordered] = []


def spend(found: Ordered, event: dict | None, state: Path) -> str | None:
    """Take one of the order's blocks for this call: None when it got one, else why not. Each
    call leaves a file named after it; the calls still standing (not shown as failed) may not
    outnumber the blocks. A call made after another always sees the other's file, so two calls
    racing for one block never both pass. An order the operator gave in another tab is kept with
    that tab's session, so the block is spent once in either."""
    if found in _SPENT:
        return None
    event = event or {}
    folder = state / f"{found.session or event.get('session_id') or 'unknown'}.orders"
    import uuid
    mine = str(event.get("tool_use_id") or f"unnamed-{uuid.uuid4().hex}")
    prefix = f"{found.order}.{found.call}."
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (prefix + mine)).touch()
        standing = [p.name[len(prefix):] for p in folder.iterdir() if p.name.startswith(prefix)]
    except OSError as error:
        return f"the guard could not keep what this order let through ({error})"
    if sum(1 for call in standing if call not in found.failed) > found.shown:
        (folder / (prefix + mine)).unlink(missing_ok=True)
        return "this order has already been spent on the same call: one shown block, one send"
    _SPENT.append(found)
    return None


if __name__ == "__main__":
    if sys.argv[1:] != ["--openings"]:
        print("usage: order.py --openings", file=sys.stderr)
        sys.exit(2)
    _, _, relays, far, _ = settings()
    print("\n".join([f">>{x}" for x in far] + [f">{x}" for x in relays if x not in far]))
    for line, why in UNREAD.items():
        print(f"not read: {line!r} {why}", file=sys.stderr)
