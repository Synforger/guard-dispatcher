"""An Edit, a MultiEdit or a NotebookEdit held to an area's word list as the whole file it leaves.

Called by area-guard.py before such a call, for a file in the folders of an area that keeps a word
list of its own (`<area>.txt`). The text such a call writes was always held to the list; here the
file as the call leaves it is held to it too, since the pieces of the file the call keeps can meet
each other where it takes text out, and make a word that neither holds. The file as it is now and
the file as it will be are both scanned, and the call is refused when a word of the list stands in
more places in the second than in the first. A word the file held already and keeps is not a reason
to refuse: the call writes nothing of it.

What was judged is kept (area_marks.keep_edit_judged) once the call passes, with the path the file
resolves to, its inode and the hash of the whole file as the call will leave it, so that the check
after a later call (area_after.py) does not tell the old words again as a change that call made. A
file that was not held to the list as it is now (it is not text, it is larger than MAX_BYTES, the
scan did not finish or could not read it, or the call cannot be applied to its text) keeps nothing,
and the words in it are told as any change is.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

import area_marks
import edit_text

ANON_SCAN = Path(__file__).resolve().parents[2] / "scanners/words/anon-scan.sh"
EDIT_TOOLS = ("Edit", "MultiEdit", "NotebookEdit")
# The largest file held to the list as a whole: it is read, written out twice and scanned before the
# call runs. The variable shortens it for the tests.
MAX_BYTES = int(os.environ.get("GUARD_EDIT_WHOLE_MAX_BYTES", "4000000"))
SCAN_TIMEOUT_S = 20.0
SHOWN_WORDS = 5

#: How often each word of a list stands in a file.
WordCounts = Counter[str]


def refusal(tool: str, arguments: dict, target: Path, lists: dict[str, tuple[Path, Path]]) -> str | None:
    """Why `target` may not be left as the call leaves it, or None. `lists` is area -> (its word
    list, the target), as area-guard.py's area_word_lists gives it. Keeps what was judged when
    the call passes."""
    if tool not in EDIT_TOOLS or not lists or not ANON_SCAN.is_file():
        return None
    before = _text(target)
    after = None if before is None else edit_text.text_after(tool, arguments, before)
    if after is None:
        return None
    kept = []
    with tempfile.TemporaryDirectory() as scratch:
        old_file, new_file = (Path(scratch) / side / target.name for side in ("before", "after"))
        for file, text in ((old_file, before), (new_file, after)):
            file.parent.mkdir()
            file.write_bytes(text.encode("utf-8"))
        for area, (words, _) in lists.items():
            if (counts := _counts(words, old_file, new_file)) is None:
                continue
            was, now = counts
            if grown := {word: count for word, count in now.items() if count > was[word]}:
                return _refusal_text(target, area, words, grown, was)
            if now:
                kept.append(area)
    try:
        inode = target.stat().st_ino
    except OSError:
        return None
    for area in kept:
        area_marks.keep_edit_judged(area, target, inode=inode, text_digest=area_marks.digest(after.encode("utf-8")),
                                    at_ns=time.time_ns())
    return None


def _text(target: Path) -> str | None:
    """The file's text when it is text of a size held to the list, else None."""
    try:
        if not target.is_file() or target.stat().st_size > MAX_BYTES:
            return None
        return target.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _counts(words: Path, old_file: Path, new_file: Path) -> tuple[WordCounts, WordCounts] | None:
    """(how often each word of the list stands in the old file, in the new one), or None when the
    scan did not hold both to the list: it did not finish, or a file could not be read."""
    try:
        scan = subprocess.run(["bash", str(ANON_SCAN)], capture_output=True, text=True, timeout=SCAN_TIMEOUT_S,
                              env={**os.environ, "ANON_WORDS_FILE": str(words), "ANON_SHOW_MATCH": "1",
                                   "ANON_SCAN_PATHS": f"{old_file}\n{new_file}"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    if scan.returncode == 0:
        return Counter(), Counter()
    if scan.returncode != 1 or "NOT scanned" in scan.stderr:
        return None
    return _hits(scan.stdout, old_file), _hits(scan.stdout, new_file)


def _hits(output: str, file: Path) -> WordCounts:
    """How often each word the scan's output names for the file (`<file>:<place>:<word>`, a tab, the
    text around it) stands in it."""
    counts: WordCounts = Counter()
    for line in output.splitlines():
        if line.startswith(f"{file}:"):
            _, _, rest = line[len(str(file)) + 1:].partition(":")
            counts[rest.partition("\t")[0].casefold()] += 1
    return counts


def _refusal_text(target: Path, area: str, words: Path, grown: WordCounts, was: WordCounts) -> str:
    shown = [f"{word!r}: in {was[word]} places now, in {count} after" for word, count in list(grown.items())[:SHOWN_WORDS]]
    return (f"area-guard: this call leaves {target}, in {area}, with a word {area}'s readers must not meet "
            f"({words.name}) in more places than it has now, though the text it writes holds none (it joins "
            f"what is left of the file into one): rewrite it" + "".join(f"\n    {line}" for line in shown))
