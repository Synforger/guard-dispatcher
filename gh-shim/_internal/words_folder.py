"""The word list a gh call is scanned with: the git settings of the clone of the repository the call
sends to, or the list of the boundary a repository being created is declared in. Called by
gh-guard.sh before the word scan.

A repository's word list is named by the git settings of its clones (`guard.wordlist`, set by a
conditional include for the folders of an area), so a push is scanned with its own repository's
list. A gh call is scanned the same way: by the repository it sends to (`-R`, `--repo`, `GH_REPO`,
the api path), not by the folder it is typed in.

    words_folder.py <argv file> <folder the call is typed in>

prints one line, or nothing:

- `list:<file>`, when the call creates a private repository (`gh repo create <owner>/<name>`, or
  `POST orgs/<owner>/repos` through `gh api`) under an owner that a `repo:` line of the destinations
  declares in a boundary which has a word list of its own: the call is scanned with that list, as
  a push to a clone of such a repository is. A repository that does not exist yet has no clone to
  read the list from, and a folder the call is typed in says nothing about where it goes. A call is
  read as private only when everything in it says so: a visibility flag or field that cannot be read
  (a value gh does not parse, a field or body read from a file, a key given twice or as an array or
  an object (`visibility[]=…`, `private[x]=…`), `private` and
  `visibility` that disagree, grouped short flags) or a host other than github.com leaves it
  unread. Every other creation (no owner, an account's own `user/repos`, an owner nothing declares,
  a repository that is not private, a boundary with no list, a call that is not read) is read as below;

- the folder the call is typed in, when the call names no repository (gh sends to that folder's
  own), when every repository it names is one of that folder's remotes, or when what it sends to
  cannot be told (a gist, a repository created in a way the first item does not read): the scan is
  what it was before;
- else a clone, inside an area, of every repository it names, when those clones agree on the word
  list;
- nothing, when a repository it names has no clone inside an area or its clones disagree: the call
  is scanned with the operator's whole list (the strictest).

The argv file holds the call's arguments, NUL-separated, as gh-guard writes it for the corpus scan.
corpus-scan.py is loaded from its path because its name, the command the hooks call, is not an
importable one; send-scan.py loads it the same way.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

from created_repository import created_repository

CORPUS = Path(__file__).resolve().parents[2] / "scanners" / "corpus" / "corpus-scan.py"


#: What gh prints for a word list named by file, ahead of the file (a folder is an absolute path).
LIST_PREFIX = "list:"


def words_folder(argv: list[str], here: Path) -> Path | None:
    """The folder whose git settings pick the call's word list, or None for the operator's whole list."""
    corpus = _corpus_module()
    slugs = corpus.gh_destinations(argv, here)
    if not slugs or slugs <= corpus.remote_repos(here):
        return here
    known = corpus.clones(corpus.load_areas())
    folders: list[Path] = []
    for slug in sorted(slugs):
        clones = [Path(clone) for clone in known.get(slug, [])]
        if not clones:
            return None
        folders += clones
    if len({_word_list(folder) for folder in folders}) != 1:
        return None
    return folders[0]


def boundary_list(slug: str, corpus: ModuleType) -> Path | None:
    """The word list of the boundary the first `repo:` line that fits `slug` declares, or None when no
    line fits, the line puts it outside every boundary, or the boundary has no list on this machine."""
    boundary = next((target for pattern, target, _ in corpus.repo_rules() if fnmatch.fnmatchcase(slug, pattern)), None)
    if boundary is None or boundary == "outside":
        return None
    path = corpus.guard_places.words_folder() / f"{boundary}.txt"
    return path if path.is_file() else None


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: words_folder.py <argv file> <folder the call is typed in>", file=sys.stderr)
        return 2
    argv = Path(sys.argv[1]).read_bytes().decode("utf-8", "replace").split("\0")
    if argv[-1:] == [""]:
        argv = argv[:-1]
    created = created_repository(argv)
    declared = boundary_list(created, _corpus_module()) if created else None
    if declared is not None:
        print(f"{LIST_PREFIX}{declared}")
        return 0
    folder = words_folder(argv, Path(sys.argv[2]))
    if folder is not None:
        print(folder)
    return 0


def _corpus_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("corpus_scan", CORPUS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _word_list(folder: Path) -> str:
    """The `guard.wordlist` the git settings of `folder` name, or "" when they name none."""
    found = subprocess.run(["git", "-C", str(folder), "config", "--get", "guard.wordlist"],
                           capture_output=True, text=True, check=False)
    return found.stdout.strip()


if __name__ == "__main__":
    sys.exit(main())
