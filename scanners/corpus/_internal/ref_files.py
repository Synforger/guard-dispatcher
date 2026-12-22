"""What a repository's remote default branch points at, read from the files of its `.git` folder
instead of asked of git: corpus-scan.py asks it of every published repository in every scan (is
the table of public text behind?), and a question to git is a process each. None when a file is
not the plain shape (a ref git keeps another way): the caller asks git. A linked worktree has no
refs of its own: its `.git` file leads to the folder of the repository it was made from.
"""

from __future__ import annotations

import re
from pathlib import Path

OBJECT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SYMBOLIC = "ref: refs/remotes/"
POINTER = "gitdir: "


def remote_head(repo: str | Path) -> tuple[str, str] | None:
    """(`origin/main`, the commit it is at) for the repository at `repo`, or None."""
    gitdir = _refs_folder(Path(repo) / ".git")
    if gitdir is None:
        return None
    try:
        link = (gitdir / "refs/remotes/origin/HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not link.startswith(SYMBOLIC):
        return None
    name = link[len(SYMBOLIC):]
    commit = _commit(gitdir, f"refs/remotes/{name}")
    return (name, commit) if commit else None


def _refs_folder(dot_git: Path) -> Path | None:
    """The folder that holds the refs of the repository `.git` belongs to: itself, or for the file of
    a linked worktree the common folder its `commondir` names."""
    if dot_git.is_dir():
        return dot_git
    try:
        text = dot_git.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text.startswith(POINTER):
        return None
    own = dot_git.parent / text[len(POINTER):]
    try:
        return (own / (own / "commondir").read_text(encoding="utf-8").strip()).resolve()
    except OSError:
        return own if own.is_dir() else None


def _commit(gitdir: Path, ref: str) -> str | None:
    """The commit a ref names: its own file wins over the packed list."""
    try:
        loose = (gitdir / ref).read_text(encoding="utf-8").strip()
    except OSError:
        loose = ""
    if OBJECT_ID.fullmatch(loose):
        return loose
    try:
        packed = (gitdir / "packed-refs").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in packed:
        commit, _, name = line.partition(" ")
        if name == ref and OBJECT_ID.fullmatch(commit):
            return commit
    return None
