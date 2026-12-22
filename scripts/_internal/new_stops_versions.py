"""One version of a repository, exported from git into a folder that is removed when the count is done.

Used by `new_stops.py`, which judges commands with the guard each folder holds.
"""
from __future__ import annotations

import subprocess
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class VersionError(Exception):
    """A version that cannot be exported; the message says which and why."""


def commit_of(repository: Path, version: str) -> str:
    """The commit a version (a commit, a branch or a tag) names in the repository."""
    done = subprocess.run(["git", "-C", str(repository), "rev-parse", "--verify", "--quiet", f"{version}^{{commit}}"],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise VersionError(f"{version} is no commit of {repository}")
    return done.stdout.strip()


@contextmanager
def exported_tree(repository: Path, version: str) -> Iterator[Path]:
    """The folder holding the version's files as `git archive` writes them; the folder is gone when the block ends."""
    commit = commit_of(repository, version)
    with tempfile.TemporaryDirectory(prefix="new-stops-") as folder:
        with subprocess.Popen(["git", "-C", str(repository), "archive", "--format=tar", commit], stdout=subprocess.PIPE) as archive:
            assert archive.stdout is not None
            with tarfile.open(fileobj=archive.stdout, mode="r|") as stream:
                stream.extractall(folder, filter="data")
        if archive.returncode != 0:
            raise VersionError(f"git archive of {version} failed")
        yield Path(folder)
