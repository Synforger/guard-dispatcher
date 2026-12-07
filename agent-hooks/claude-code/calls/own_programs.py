"""Which files are the guard's own programs as its deployment placed them, and which of those are named entries
(guard_entries): for area-guard.py, which lets the guard's own programs write its clone as they run, and for
calls.readings, which runs a named entry without reading it as other code.

A deployed clone is the folder the home's `~/.git-hooks/scripts` leads into, as the bootstrap links it and the
deployment's `guard-update.sh` finds it. A file of it is the deployment's while it holds what the clone's
`refs/remotes/origin/develop` holds at the same path: a file changed by hand there, committed in the clone alone,
or one origin does not hold, is not. A worktree of the guard is a folder of its own and is no deployed clone.
"""

from __future__ import annotations

import functools
import os
from collections.abc import Sequence
from pathlib import Path

import guard_entries
from path_forms import resolved

#: The ref whose files are the deployment's.
DEPLOYED_REF = "refs/remotes/origin/develop"


@functools.lru_cache(maxsize=None)
def deployed_clones(home: str) -> tuple[Path, ...]:
    """The clones of the guard this machine runs from: the folder over where `home`'s `.git-hooks/scripts` leads."""
    try:
        return (Path(home, ".git-hooks/scripts").resolve(strict=True).parent,)
    except OSError:
        return ()


@functools.lru_cache(maxsize=None)
def deployed_file(path: Path) -> bool:
    """Whether a file lies in a deployed clone and holds what `DEPLOYED_REF` holds at the same path, as git reads
    both."""
    relative = _in_clone(path)
    if relative is None:
        return False
    clone, name = relative
    import subprocess   # loaded where it is used: a call that runs none of the guard's files asks git nothing
    placed = subprocess.run(["git", "-C", str(clone), "rev-parse", "--verify", "-q", f"{DEPLOYED_REF}:{name}"],
                            capture_output=True, text=True)
    held = subprocess.run(["git", "-C", str(clone), "hash-object", "--", name], capture_output=True, text=True)
    return placed.returncode == 0 and held.returncode == 0 and placed.stdout.strip() == held.stdout.strip()


def is_named_entry(runner: Sequence[str], path: Path, arguments: Sequence[str]) -> bool:
    """Whether a file run by the words `runner` with `arguments` is a named entry of guard_entries, as the deployment
    placed it."""
    relative = _in_clone(path)
    return relative is not None and guard_entries.is_entry(runner, relative[1], arguments) and deployed_file(path)


def _in_clone(path: Path) -> tuple[Path, str] | None:
    """(the deployed clone, the path inside it) for a file in one, as its links lead; None for any other."""
    path = resolved(os.path.expanduser(os.path.expandvars(str(path))))
    for clone in deployed_clones(str(Path.home())):
        if clone in path.parents:
            return clone, path.relative_to(clone).as_posix()
    return None
