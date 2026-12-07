"""Which worktree of a repository holds a folder: git-hooks/_internal/staged_places.py asks it
which checkout the session's work folder is named in, when a commit is made in another worktree.

A tab's work folder is named in the repository's main checkout, and a child it hands work to
commits in a worktree of the same repository, beside the checkout (`<project>-wt-<scope>`) or
inside a tier's folder of it (`projects/<p>/_wt/<name>`). The same path of the tree is the same
tab's in both: the commit's paths are judged where they stand in the checkout holding the work folder.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
from path_forms import resolved  # noqa: E402

#: Seconds `git worktree list` may take.
CALL_TIMEOUT = 10
#: How `git worktree list --porcelain` opens the line of each worktree.
WORKTREE_LINE = "worktree "


def worktree_tops(top: Path) -> list[Path]:
    """Every worktree of the repository whose worktree `top` is, `top` among them; empty when git
    cannot tell."""
    try:
        done = subprocess.run(["git", "-C", str(top), "worktree", "list", "--porcelain"],
                              capture_output=True, text=True, timeout=CALL_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if done.returncode != 0:
        return []
    return [resolved(line[len(WORKTREE_LINE):]) for line in done.stdout.splitlines()
            if line.startswith(WORKTREE_LINE)]


def checkout_of(folder: Path, tops: list[Path]) -> Path | None:
    """The innermost of the worktrees `tops` that holds `folder`, or None when none does."""
    holding = [top for top in tops if top == folder or top in folder.parents]
    if not holding:
        return None
    return max(holding, key=lambda top: len(top.parts))
