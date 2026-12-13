"""Point a session that a word list stopped to the table of which words may go where for the area it
works in, and keep that table no older than what it is built from.

The entry guard (`area-guard.py`) and the send check (`send-scan.py`) end a word-list refusal with
`hint(areas)`; the word-list scan (`anon-scan.sh`) runs this file, which prints `hint(None)`. The
tables are written by `area-guard.py export-words`: `<area>.txt` per area in the folder of word
tables (guard_places.word_tables_folder) and `_none.txt` for a session that works in no area. The
entry guard counts `<area>.txt` as a file inside that area, so a session opens only the tables of the
areas it may read, and `_none.txt` as a file in no area.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import guard_places
from path_forms import line_holds, resolved

#: The table of a session that works in no area.
NONE = "_none"
#: Names in areas.txt that hold no session's work: the operator's own notes, and folders kept out of every area.
UNPLACED = ("_exempt", "_outside")
#: The variable that names the folder a session works in (area-guard.py's WORK_FOLDER).
WORK_FOLDER = "GUARD_WORK_FOLDER"
AGENT_HOOKS = Path(__file__).resolve().parents[1] / "agent-hooks/claude-code"
#: Where tier_files.py lies, which knows the tiers' boundary.txt files.
CORPUS_PARTS = Path(__file__).resolve().parents[1] / "scanners/corpus/_internal"
#: What writes the tables.
EXPORT = AGENT_HOOKS / "area-guard.py"
#: The seconds the tables are given to be written again: a refusal waits on it once.
EXPORT_SECONDS = 60


def table_file(area: str | None) -> Path:
    """The table a session working in `area` reads (`_none.txt` for no area)."""
    name = area if area and area not in UNPLACED else NONE
    return guard_places.word_tables_folder() / f"{name}.txt"


def area_of_work(folder: Path | None, areas: dict[str, list[Path]]) -> str | None:
    """The innermost area whose folder holds `folder` (as area-guard.py's area_of picks it), or None
    when no area holds it, it lies in a folder kept out of every area, or no folder is given."""
    if folder is None:
        return None
    roots = sorted(((name, resolved(root)) for name, held in areas.items() for root in held),
                   key=lambda pair: len(str(pair[1])), reverse=True)
    for name, root in roots:
        if line_holds(name, root, folder):
            return None if name in UNPLACED else name
    return None


def work_folder() -> Path | None:
    """The folder this session works in, as whatever started it named it, or None."""
    value = os.environ.get(WORK_FOLDER)
    return resolved(os.path.expanduser(os.path.expandvars(value))) if value else None


def tier_sources() -> list[Path]:
    """The tiers' boundary.txt files, which stand for lines of areas.txt, and the kept list of them,
    written anew when one is made or taken away."""
    if str(CORPUS_PARTS) not in sys.path:
        sys.path.insert(0, str(CORPUS_PARTS))
    import tier_files   # loaded where it is used: the entry guard imports this file for every call
    try:
        found = tier_files.files()
    except OSError:     # folders of tiers that cannot be listed: the entry guard refuses for that itself
        return []
    return [*found, tier_files.record_file()]


def sources() -> list[Path]:
    """What the tables are built from: the word lists, areas.txt and destinations.txt, the settings
    each area keeps, the folders that hold them (a file added or removed there), the tiers'
    boundary.txt files, and the file that lays a table out."""
    areas_txt = guard_places.setting("areas.txt")
    destinations = guard_places.setting("destinations.txt")
    kept = guard_places.setting("areas")
    words = guard_places.words_folder()
    found = [areas_txt, areas_txt.parent, destinations, destinations.parent, kept, words,
             guard_places.master_words(), AGENT_HOOKS / "word_table.py"]
    if words.is_dir():
        found += sorted(words.glob("*.txt"))
    if kept.is_dir():
        for folder in sorted(kept.iterdir()):
            found += [folder, folder / "areas.txt", folder / "destinations.txt"]
    return found + tier_sources()


def is_stale(table: Path) -> bool:
    """Whether `table` is missing or older than one of what it is built from."""
    try:
        written = table.stat().st_mtime
    except OSError:
        return True
    for source in sources():
        try:
            if source.stat().st_mtime > written:
                return True
        except OSError:
            continue
    return False


def refresh() -> bool:
    """Write every table again (`area-guard.py export-words`); whether it was written."""
    import subprocess   # loaded where it is used: the entry guard imports this file for every call
    try:
        run = subprocess.run([sys.executable, str(EXPORT), "export-words"], capture_output=True, text=True,
                             timeout=EXPORT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return run.returncode == 0


def hint(areas: dict[str, list[Path]] | None) -> str:
    """The line a word-list refusal ends with: the table to read for the area the session works in,
    written again first when it is older than what it is built from. `areas` (name -> folders, as
    corpus-scan.py's load_areas gives them) places the session; None, for a caller that has not read
    them, names the folder and how the table in it is picked."""
    if areas is None:
        folder = guard_places.word_tables_folder()
        if is_stale(folder / f"{NONE}.txt"):
            refresh()
        return (f"which words may go where: read {folder}/<the area your work folder lies in>.txt "
                f"({NONE}.txt when it lies in no area)")
    table = table_file(area_of_work(work_folder(), areas))
    if is_stale(table):
        refresh()
    return f"which words may go where: read {table}"


if __name__ == "__main__":
    print(hint(None))
