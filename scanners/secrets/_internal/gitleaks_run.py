"""Running gitleaks over blocks of bytes: the one place of the guard that calls it.

A block this gitleaks found nothing in, in this version of the guard, is not shown to it again, whoever asks
(a commit, a push, a send, the look after a call): the results are kept by the block's hash
(agent-hooks/claude-code/looked_files.py). Where a block holds the header of a private key, every block is shown
and nothing is kept: the rule for a private key reads from one block into the next.

Nothing the scanned repository or folder holds can turn a rule off: the config is the guard's own
(gitleaks.toml beside this file), `gitleaks:allow` comments are ignored, and gitleaks runs in an empty
folder that is also where it looks for a `.gitleaksignore`. The value of a hit is redacted by gitleaks
and never read here: the lines it stands on are read from where gitleaks put the mark in its place.
"""
from __future__ import annotations

import bisect
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.append(str(Path(__file__).resolve().parents[3] / "_common"))
sys.path.append(str(Path(__file__).resolve().parent))
import listed_headers  # noqa: E402
import on_path  # noqa: E402

CONFIG = Path(__file__).with_name("gitleaks.toml")
# gitleaks passes over an input whose first bytes are those of an archive, a PDF or a program, and says
# nothing was found: a line of text ahead of the blocks keeps every one of them read.
HEADER = b"guard secret scan\n\n"
# What stands between two blocks, so that no rule reads the end of one and the start of the next as one key. A blank
# line does not part them: several rules pass line breaks, gitleaks' curl rules as far as 5 lines on. Measured: 4 of
# these lines still join a curl to the next block and 5 part them; one more than that here. The blank lines around
# them are where gitleaks may cut a long input. The private-key rule has no bound and reads across, but only within
# what gitleaks happens to read at once: a key split between blocks is found or not by where it lies in the input,
# in one run as in several.
LINES_BETWEEN = 6
BETWEEN = b"\n" + b"#\n" * LINES_BETWEEN + b"\n"
FOUND_STATUS = 3     # apart from gitleaks' own 1, which it also exits with when it fails
TIMEOUT_S = 170      # inside the 180 s the send checks are given; each gitleaks of a shared input has it
# Input of SHARE_LINES lines or more is cut into SHARES runs of blocks, one gitleaks each (fewer on a machine with
# fewer processors): one gitleaks reads a few MB a second, so the push of a long history spent most of its time
# waiting for it. Measured on 8 processors, four overtake one at about 2,000 lines (5,000 lines: 0.13 s -> 0.09 s,
# 100,000: 1.9 s -> 0.6 s); below SHARE_LINES the one run is kept.
SHARE_LINES = 5_000
SHARES = 4
FILLED = re.compile(rb"^.", re.MULTILINE)     # a line that holds something
TEST_SHARE_LINES = "GUARD_TEST_SHARE_LINES"      # read for the tests alone, and only lowers SHARE_LINES
REDACTED = "REDACTED"      # what gitleaks puts where the value stood, in the text a rule matched
DECODED = "decoded:"       # the tag of a hit in what gitleaks decoded: its text is not the lines of the block
KEPT_AT_ONCE = 1_000      # blocks kept of one run: the push of a long history has thousands, which would push out others
MISSING = "gitleaks is not installed, so nothing can be looked through for secret keys: brew install gitleaks"


class CannotScan(Exception):
    """Why nothing could be looked through."""


class Hit(NamedTuple):
    block: int        # which block
    first_line: int   # in that block, from 1
    last_line: int
    rule: str
    value_first: int  # the lines the value stands on, or all those of the hit when they cannot be told
    value_last: int


def hits(blocks: list[bytes], files: list[str], *, filled_lines: bool = False) -> list[Hit]:
    """Where gitleaks finds a key in the blocks; `files` names the file each block is of. Many lines are shared out
    among several gitleaks, cut only where that name changes, the order of the blocks kept. With `filled_lines` only
    the lines that hold something count as many: for blocks left mostly empty (printable_runs.py), which cost one
    gitleaks less than the start of another."""
    program = on_path.which("gitleaks")
    if not program or not os.path.isabs(program):
        raise CannotScan(MISSING)
    kept, keys = _kept_of(program, blocks)
    asked = [at for at in range(len(blocks)) if kept is None or not kept.found_nothing(keys[at])]
    if not asked:
        return []
    found = _shared(program, [blocks[at] for at in asked], [files[at] for at in asked], filled_lines)
    found = [hit._replace(block=asked[hit.block]) for hit in found]
    if kept is not None and not found:      # a hit placed on the wrong block would keep the right one as clean
        kept.keep({keys[at]: None for at in asked[:KEPT_AT_ONCE]})
    return found


def _kept_of(program: str, blocks: list[bytes]) -> tuple[object, list[str]]:
    """The results kept of blocks and the key of each block; (None, []) where none may be taken or kept."""
    try:
        for folder in ("agent-hooks/claude-code", "_common"):
            if (place := str(Path(__file__).resolve().parents[3] / folder)) not in sys.path:
                sys.path.append(place)
        import looked_files
        folder = looked_files.gate_folder()
        if folder is None or any(map(looked_files.holds_private_key_header, blocks)):
            return None, []
        import hashlib
        kept = looked_files.LookedFiles.of_key_blocks(program, folder)
        # a block with its last line ended is the same input to gitleaks (_read)
        return kept, [kept.key("", hashlib.sha256(block.removesuffix(b"\n")).hexdigest()) for block in blocks]
    except Exception:  # noqa: BLE001 — a kept result only saves a run
        return None, []


def _shared(program: str, blocks: list[bytes], files: list[str], filled_lines: bool) -> list[Hit]:
    """The keys in the blocks, read by as many gitleaks as their size asks for."""
    shares = _shares(blocks, files, filled_lines)
    if len(shares) == 1:
        return _read(program, blocks, 0)
    from concurrent.futures import ThreadPoolExecutor   # most calls hold a few lines: not loaded for them
    with ThreadPoolExecutor(len(shares)) as pool:
        found = pool.map(lambda share: _read(program, blocks[share.start:share.stop], share.start), shares)
        return [hit for part in found for hit in part]


def _shares(blocks: list[bytes], files: list[str], filled_lines: bool) -> list[range]:
    """The blocks as runs of one after another, of about one size, each read by one gitleaks."""
    named = os.environ.get(TEST_SHARE_LINES, "")
    least = min(int(named), SHARE_LINES) if named.isdigit() and int(named) else SHARE_LINES
    count = min(SHARES, os.cpu_count() or 1)
    lines = (len(FILLED.findall(block)) if filled_lines else block.count(b"\n") + 1 for block in blocks)
    if sum(lines) < least:
        count = 1
    total = sum(map(len, blocks))
    cuts, before = [0], 0
    for at, block in enumerate(blocks):
        if at and len(cuts) < count and before * count >= total * len(cuts) and files[at] != files[at - 1]:
            cuts.append(at)
        before += len(block)
    return [range(start, end) for start, end in zip(cuts, [*cuts[1:], len(blocks)])]


def _read(program: str, blocks: list[bytes], first_block: int) -> list[Hit]:
    """The keys one gitleaks finds in the blocks, told by their number counted from `first_block`."""
    stream = bytearray(HEADER)
    starts = []
    line = HEADER.count(b"\n") + 1
    for block in blocks:
        shown = listed_headers.taken_out(block)
        ended = shown if shown.endswith(b"\n") else shown + b"\n"
        starts.append(line)
        stream += ended + BETWEEN
        line += ended.count(b"\n") + BETWEEN.count(b"\n")
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GITLEAKS_")}
    import tempfile     # loaded where gitleaks is run: most hooks show it nothing new
    try:
        with tempfile.TemporaryDirectory(prefix="guard-secrets-") as empty:
            run = subprocess.run(
                [program, "stdin", "--config", str(CONFIG), "--ignore-gitleaks-allow",
                 "--gitleaks-ignore-path", empty, "--redact", "--no-banner", "--log-level", "error",
                 "--report-format", "json", "--report-path", "-", "--exit-code", str(FOUND_STATUS)],
                input=bytes(stream), capture_output=True, cwd=empty, env=environment, timeout=TIMEOUT_S)
        if run.returncode not in (0, FOUND_STATUS):
            raise CannotScan(f"gitleaks failed (exit {run.returncode})")
        rows = json.loads(run.stdout or b"[]")
        found = [(int(row["StartLine"]), int(row["EndLine"]), str(row["RuleID"]), *_value_lines(row)) for row in rows]
    except subprocess.TimeoutExpired:
        raise CannotScan(f"gitleaks did not finish within {TIMEOUT_S} s") from None
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CannotScan(f"gitleaks could not be run ({type(error).__name__})") from None
    if run.returncode == FOUND_STATUS and not found:
        raise CannotScan("gitleaks reported a key and did not say where")
    out = []
    for first, last, rule, value_first, value_last in found:
        block = max(bisect.bisect_right(starts, first) - 1, 0)
        inside = [max(line - starts[block] + 1, 1) for line in (first, last, value_first, value_last)]
        out.append(Hit(first_block + block, inside[0], inside[1], rule, inside[2], inside[3]))
    return out


def _value_lines(row: dict) -> tuple[int, int]:
    """The first and last line of the value of one finding, in the input."""
    first, last = int(row["StartLine"]), int(row["EndLine"])
    text = str(row["Match"])
    if REDACTED not in text or any(str(tag).startswith(DECODED) for tag in row.get("Tags") or []):
        return first, last
    ahead = text[:text.index(REDACTED)].count("\n")
    behind = text[text.rindex(REDACTED):].count("\n")
    return (first + ahead, last - behind) if first + ahead <= last - behind else (first, last)
