"""The names a destination repository tracks, taken out of a sent line before it is compared:
corpus-scan.py's main calls it for every line it scans, with the names of the commit that the remote
of the repository the text is sent to answers now.

A message to a repository names its files, and a document of a narrower area that is about the same
repository names them too. The name is the repository's own text: writing it carries nothing the
repository does not hold already, so it is not a copy of the narrower area's document. The names
come from what the destination's remote holds, not from the sender's index or its remote-tracking
refs: a sending agent can add a name to those, and then a sentence of a narrower area's document
written as a name would pass.

Only a name written as a name is taken out, and only when it is the whole of what stands there:
the text of a backtick span, or one word with a slash in it, equal to a tracked name character for
character. Nothing is folded first, so `..`, `./`, a percent escape or a sentence put between two
folders of the name leaves a word that is not a tracked name, and it is compared as it is. What a
word carries after the name (`#`, `?`, more text in the span) is part of the word, not of the name.
"""

from __future__ import annotations

import re
import unicodedata

#: What a taken-out name is replaced by, one for each character it had: no letter and no digit, so
#: no run of the line can be made of it, and the text on either side stays where it was.
BLANK = "░"
#: What stands in backticks: Markdown's way to write a name as a name, spaces and brackets included.
BACKTICK_SPAN = re.compile(r"`([^`]+)`")
#: One word with a slash in it, ended by what ends a path in prose, markup or a command line.
SLASH_WORD = re.compile(r"[^\s\"'<>()\[\]{}`,;|]*/[^\s\"'<>()\[\]{}`,;|]*")
#: What a sentence puts right after a word at its end; a name does not end with it.
SENTENCE_END = ".:!?"


def without_tracked_paths(line: str, names: frozenset[str]) -> str:
    """The line with every tracked name written as a name replaced by BLANK characters of the same
    length. `names` are spelled composed (NFC), as `composed_names` gives them."""
    if not names or not ("`" in line or "/" in line):
        return line
    line = BACKTICK_SPAN.sub(lambda m: _blank(m, m.group(1), names, offset=1), line)
    return SLASH_WORD.sub(lambda m: _blank(m, m.group(0), names), line)


def composed_names(listed: list[str]) -> frozenset[str]:
    """The names of a repository's listing, spelled composed (NFC)."""
    return frozenset(unicodedata.normalize("NFC", name) for name in listed if name)


def _blank(match: re.Match[str], written: str, names: frozenset[str], offset: int = 0) -> str:
    """The text of `match` with `written` (the name's part of it, `offset` characters in) blanked
    when it is a tracked name, or the same without the end of a sentence."""
    text = match.group(0)
    for end in (written, written.rstrip(SENTENCE_END)):
        if end and unicodedata.normalize("NFC", end) in names:
            return text[:offset] + BLANK * len(end) + text[offset + len(end):]
    return text
