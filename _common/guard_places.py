"""Where the guard keeps its settings, its marks and its caches: the one table every part of the guard reads.

The hooks and the scanners import it; a shell script asks for one place with
`python3 _common/guard_places.py <name>`, which prints its path.

With `AGENT_PLATFORM_ROOT` set, everything sits under that root, in a folder per job:

    <root>/config/guard/boundaries/   areas.txt, areas/, public.txt, ignore.txt, patterns/
    <root>/config/guard/entry/        agent-writes.txt, agent-off, guard-owners.txt, handoff.txt, work-folders.txt, closed.txt,
                                      no-put.txt, intake.txt, hand-writes.txt,
                                      trusted-scripts.txt, hook-repos.txt, trials.txt
    <root>/config/guard/exit/         allow.txt, secret-allow.txt, destinations.txt, routes.txt, orders.txt, openings.txt,
                                      public-names.txt, words/
    <root>/config/guard/audit/        weekly-audit.conf, known/
    <root>/state/guard/marks/         what each session has read
    <root>/state/guard/marks/relayed/ the prints of the text each area's sessions relayed (relayed_text.py)
    <root>/state/guard/marks/text-reads/  what was read of the files a Python call imports (text_reads.py)
    <root>/state/guard/word-tables/   which words may go where, one table per area (words_file.py)
    <root>/state/guard/trials/        what each check on trial answered, one line a push (trials.py)
    <root>/state/guard/audit/         the weekly audit's logs
    <root>/cache/guard/corpus/        the tables of the areas' text

Without it, the guard uses the six places it always has. A variable that names one place
(`GUARD_CONFIG_DIR`, `AREA_GUARD_STATE`, `GUARD_CORPUS_CACHE`, `ANON_TRUTH_PATH`) wins over the root for
that place, so a test or a machine can still point one of them somewhere of its own; with
`GUARD_CONFIG_DIR` the settings keep their one flat folder.

The few lines of command line at the bottom stay in this file: they only print what the table holds.
"""

from __future__ import annotations

import functools
import os
import sys
from pathlib import Path

ROOT_VARIABLE = "AGENT_PLATFORM_ROOT"
#: Where the client keeps the table `tab_bindings` names, under the platform root.
TAB_BINDINGS = "state/claude-pwa-client/data/jsonl_bindings.json"
#: Where the client keeps the table `tier_moves` names, under the platform root.
TIER_MOVES = "state/claude-pwa-client/data/tier_moves.json"
#: Where the corpus scan keeps its tables under the platform root, unless a variable names another place.
CORPUS = "cache/guard/corpus"
#: The folder of the word tables, beside the folder of the marks.
WORD_TABLES = "word-tables"
#: The folder of the records of the checks on trial, beside the folder of the marks.
TRIALS = "trials"
#: The folder of the prints of relayed text, inside the folder of the marks.
RELAYED = "relayed"
#: The folder of what was read of the files a Python call imports, inside the folder of the marks.
TEXT_READS = "text-reads"

#: Each setting by the name it has in the flat folder, and where it sits under `<root>/config/guard/`.
SETTINGS = {
    "areas.txt": "boundaries/areas.txt",
    "areas": "boundaries/areas",
    "background.txt": "boundaries/public.txt",
    "ignore.txt": "boundaries/ignore.txt",
    "patterns": "boundaries/patterns",
    "agent-writes.txt": "entry/agent-writes.txt",
    "agent-off": "entry/agent-off",
    "guard-owners.txt": "entry/guard-owners.txt",
    "handoff.txt": "entry/handoff.txt",
    "work-folders.txt": "entry/work-folders.txt",
    "closed.txt": "entry/closed.txt",
    "no-put.txt": "entry/no-put.txt",
    "intake.txt": "entry/intake.txt",
    "hand-writes.txt": "entry/hand-writes.txt",
    "trusted-scripts.txt": "entry/trusted-scripts.txt",
    "hook-repos.txt": "entry/hook-repos.txt",
    "trials.txt": "entry/trials.txt",
    "allow.txt": "exit/allow.txt",
    "secret-allow.txt": "exit/secret-allow.txt",
    "destinations.txt": "exit/destinations.txt",
    "local-names.txt": "exit/local-names.txt",
    "routes.txt": "exit/routes.txt",
    "orders.txt": "exit/orders.txt",
    "openings.txt": "exit/openings.txt",
    "public-names.txt": "exit/public-names.txt",
}
#: The weekly audit's settings by name, and where they sit under `<root>/config/guard/`.
AUDIT_SETTINGS = {
    "weekly-audit.conf": "audit/weekly-audit.conf",
    "known": "audit/known",
    "unchecked-kept.txt": "audit/unchecked-kept.txt",
}


def platform_root() -> Path | None:
    """The platform's root folder, or None when the guard runs on its own."""
    root = os.environ.get(ROOT_VARIABLE)
    return Path(root).expanduser() if root else None


def tab_bindings() -> Path | None:
    """The client's table of which conversation each tab runs (tab id -> {jsonl_path, confirmed}), or None without a
    platform root."""
    named = os.environ.get("GUARD_TAB_BINDINGS")
    root = platform_root()
    return Path(named) if named else (root / TAB_BINDINGS if root else None)


def tier_moves() -> Path | None:
    """The client's record of the tiers it renamed (session_folder), or None without a platform root."""
    root = platform_root()
    return root / TIER_MOVES if root else None


def setting(name: str) -> Path:
    """One of the guard's settings, by the name it has in the flat folder (`areas.txt`, `patterns`)."""
    if name not in SETTINGS:
        raise KeyError(f"{name!r} is not one of the guard's settings ({', '.join(SETTINGS)})")
    flat = os.environ.get("GUARD_CONFIG_DIR")
    root = platform_root()
    if flat or root is None:
        return Path(flat or Path.home() / ".config/guard") / name
    return root / "config/guard" / SETTINGS[name]


def flat_name(relative: str) -> str:
    """A path inside the settings folder as the flat folder spells it (`entry/agent-writes.txt` → `agent-writes.txt`).

    The operator's grant names settings the flat way, under a root as well; a path with no flat name
    (the word lists, the weekly audit's) keeps its own.
    """
    for name, placed in SETTINGS.items():
        if relative == placed or relative.startswith(placed + "/"):
            return name + relative[len(placed):]
    return relative


def settings_folder() -> Path:
    """The folder that holds every setting of the guard (= what an agent may not write without a grant)."""
    flat = os.environ.get("GUARD_CONFIG_DIR")
    root = platform_root()
    if flat or root is None:
        return Path(flat or Path.home() / ".config/guard")
    return root / "config/guard"


def words_folder() -> Path:
    """The folder of the word lists (= `master.txt`, the operator's, and one per area)."""
    truth = os.environ.get("ANON_TRUTH_PATH")
    root = platform_root()
    if truth or root is None:
        return Path(truth or Path.home() / ".config/anon-words/master.txt").expanduser().parent
    return root / "config/guard/exit/words"


def master_words() -> Path:
    """The operator's word list, the one every other list is synced from (`ANON_TRUTH_PATH` names it directly)."""
    truth = os.environ.get("ANON_TRUTH_PATH")
    return Path(truth).expanduser() if truth else words_folder() / "master.txt"


def audit_setting(name: str) -> Path:
    """One of the weekly audit's settings (`weekly-audit.conf`, `known`)."""
    if name not in AUDIT_SETTINGS:
        raise KeyError(f"{name!r} is not one of the weekly audit's settings ({', '.join(AUDIT_SETTINGS)})")
    root = platform_root()
    if root is None:
        return Path.home() / ".config/guard-dispatcher" / name
    return root / "config/guard" / AUDIT_SETTINGS[name]


def marks_folder() -> Path:
    """Where the entry guard keeps what each session has read."""
    named = os.environ.get("AREA_GUARD_STATE")
    root = platform_root()
    if named or root is None:
        return Path(named or Path.home() / ".cache/area-guard")
    return root / "state/guard/marks"


def marks_on_disk() -> Path:
    """marks_folder with the links of its path followed, once a process for each place it may be."""
    return _followed(marks_folder())


@functools.lru_cache(maxsize=None)
def _followed(folder: Path) -> Path:
    from path_forms import resolved     # only here: whoever asks for the name of a place needs none of it
    return resolved(folder)


def installed_marks() -> Path | None:
    """The marks of the platform root this guard is installed in (`<root>/tools/<name>/`), wherever variables say
    marks go; None for a guard that lies anywhere else."""
    checkout = Path(__file__).resolve().parents[1]
    root = checkout.parent.parent
    if checkout.parent.name != "tools" or not (root / "config/guard").is_dir():
        return None
    return root / "state/guard/marks"


def relayed_folder() -> Path:
    """Where the prints of the text each area's sessions relayed are kept, one folder per area: inside the
    folder of the marks, which an agent may not write into."""
    return marks_folder() / RELAYED


def text_reads_folder() -> Path:
    """Where what was read of the files a Python call imports is kept, one folder per version of the reading:
    inside the folder of the marks, which an agent may not write into."""
    return marks_folder() / TEXT_READS


def word_tables_folder() -> Path:
    """Where the tables of which words may go where are written, one per area: next to the folder of
    the session marks, which an agent may not write into either."""
    return marks_folder().parent / WORD_TABLES


def trials_folder() -> Path:
    """Where each check on trial keeps what it answered, next to the folder of the session marks."""
    return marks_folder().parent / TRIALS


def audit_logs_folder() -> Path:
    """Where the weekly audit writes its logs."""
    root = platform_root()
    return Path.home() / ".local/state/guard-dispatcher" if root is None else root / "state/guard/audit"


def corpus_folder() -> Path:
    """Where the corpus scan keeps its tables of the areas' text."""
    named = os.environ.get("GUARD_CORPUS_CACHE")
    root = platform_root()
    if named or root is None:
        return Path(named or Path.home() / ".cache/guard-corpus")
    return root / CORPUS


def agents_folder() -> Path | None:
    """The folder of the agents' own folders (`<root>/agents`), or None when the guard runs on its own.
    A repository inside one holds that agent's notes: the git hooks hold it to the private-document
    scan alone (`guard.scope corpus`) when it names no scope of its own."""
    root = platform_root()
    return root / "agents" if root is not None else None


def config_folder() -> Path | None:
    """The platform's folder of settings (`<root>/config`), or None when the guard runs on its own. The
    tools read what lies there (the client's list of Deck books, the guard's own settings); no reader of
    an area does."""
    root = platform_root()
    return root / "config" if root is not None else None


def own_folders() -> tuple[Path, ...]:
    """The platform's folders that hold its own words rather than text for an area's readers: the
    agents' folders (their notes name the agents) and the platform's settings (a path in them names an
    agent's folder). An area's word list is not held to what is written there."""
    return tuple(folder for folder in (agents_folder(), config_folder()) if folder is not None)


def in_own_folder(path: Path) -> bool:
    """Whether a path lies in one of own_folders, or is one."""
    return any(path == folder or folder in path.parents for folder in own_folders())


#: What a shell script may ask for, by name.
PLACES = {
    **{name: (lambda name=name: setting(name)) for name in SETTINGS},
    **{name: (lambda name=name: audit_setting(name)) for name in AUDIT_SETTINGS},
    "settings": settings_folder,
    "words": words_folder,
    "master-words": master_words,
    "marks": marks_folder,
    "text-reads": text_reads_folder,
    "word-tables": word_tables_folder,
    "trials": trials_folder,
    "audit-logs": audit_logs_folder,
    "corpus": corpus_folder,
    "agents": agents_folder,
    "config": config_folder,
}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in PLACES:
        print(f"usage: guard_places.py <{'|'.join(PLACES)}>", file=sys.stderr)
        return 2
    place = PLACES[argv[0]]()
    print(place if place is not None else "")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
