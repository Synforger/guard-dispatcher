"""Whether a file is one of the guard's own programs, as the guard's clone holds them: for calls.readings,
which does not read such a file as the code of some other program.

A file counts when it lies inside the clone this code runs from, is tracked there, and holds the bytes of
the same path on `origin/develop`, the branch the guard's changes reach after review. The clone's own HEAD
is not the measure: a commit made in the clone would lend its content the trust. The guard refuses a write
into its own clone, so what the disk holds there is what `origin/develop` holds, and a file that differs
is read as any other. What cannot be told (git missing or silent, no `origin/develop`, a file outside the
clone) is no own program.
"""

from __future__ import annotations

import functools
import os
from pathlib import Path

#: The branch whose files are the guard's own programs.
TRUSTED_REF = "origin/develop"
#: How long git is waited for: one question about one file of a local repository.
GIT_SECONDS = 5


@functools.lru_cache(maxsize=None)
def clone_root() -> Path | None:
    """The folder of the clone this code runs from (the nearest folder above it with a `.git`), or None."""
    return next((folder for folder in Path(__file__).resolve().parents if (folder / ".git").exists()), None)


@functools.lru_cache(maxsize=None)
def is_own_program(file: Path) -> bool:
    """Whether `file` is a file of the clone, tracked, and the same bytes as on `origin/develop`."""
    root = clone_root()
    if root is None:
        return False
    real = Path(os.path.realpath(file))
    try:
        relative = real.relative_to(root.resolve()).as_posix()
    except ValueError:
        return False
    if not real.is_file():
        return False
    held = _git(root, ["ls-files", "--error-unmatch", "--", relative])
    here = _git(root, ["hash-object", "--no-filters", "--", str(real)])
    there = _git(root, ["rev-parse", "--verify", "--quiet", f"{TRUSTED_REF}:{relative}"])
    return held is not None and bool(here) and here == there


def _git(root: Path, arguments: list[str]) -> str | None:
    """What `git` prints for `arguments` in `root`, or None when it fails or is not answered in time."""
    import subprocess   # loaded where it is used: a call that runs none of the guard's programs asks git nothing
    # What git is told of another repository through the environment is left out.
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, text=True,
                              env=environment, timeout=GIT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None
