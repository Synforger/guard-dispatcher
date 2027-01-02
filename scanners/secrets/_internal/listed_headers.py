"""The headers of private keys that a file only lists, such as the patterns a scan looks for, one on a line. gitleaks
reads a key from any header to the next closing mark, whatever lies between, so a list of them is one to it.

Two kinds of header in a list start no key: one with the next header right below it, and the last one where nothing
after it in the block could be the rest of a key, neither a closing mark nor a long run of base64. Alone in its block
the last one is no key to gitleaks either: it would be read on into the block of another file.

Such a header is taken out before gitleaks reads the block, not a finding afterwards: a finding that starts at a listed
header may reach into a key below it, which would go with it.
"""
from __future__ import annotations

import re

# The anchors, quotes and commas a pattern or a list puts around a header; a longer rest of the line may be a key.
_AROUND = rb"[^\n]{0,8}"
_LINE = _AROUND + rb"(?i:-----BEGIN[ A-Z0-9_-]{0,100}PRIVATE KEY(?: BLOCK)?-----)" + _AROUND + rb"$"
_LIST = re.compile(rb"(?m)^" + _LINE + rb"(?:\n" + _LINE + rb")+")
# What a key holds below its header: its closing mark as gitleaks' rule spells it, or a line of its body.
_REST_OF_KEY = re.compile(rb"(?i:KEY(?: BLOCK)?-----)|[A-Za-z0-9+/=]{40,}")
_TEXT = re.compile(rb"[^\n]")


def taken_out(block: bytes) -> bytes:
    """`block` with the headers that are only listed written over, every line where it was and as long."""
    lists = list(_LIST.finditer(block)) if b"-----" in block else []
    if not lists:
        return block
    shown = bytearray(block)
    for found in lists:
        # a header ends as a closing mark does, so the last one of a list stays wherever another list follows
        key_may_follow = found is not lists[-1] or _REST_OF_KEY.search(block, found.end())
        end = block.rindex(b"\n", found.start(), found.end()) if key_may_follow else found.end()
        shown[found.start():end] = _TEXT.sub(b"#", block[found.start():end])
    return bytes(shown)
