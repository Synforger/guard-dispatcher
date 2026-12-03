"""The names of the files and folders a git repository holds, for the paths a sent line names.

corpus-scan.py's main hands one to own_paths.without_own_paths for a commit and for a push. A
commit or a push carries the names of every file of the history it sends in its trees, and nothing
reads those names as text. A line that names one of them carries nothing the send does not carry
already, whichever area's documents also say that name (a company's summary names its clients'
folders, so a client's tier folder is in the company's table). The auto-index a session writes is
such a line: one JSON line listing the paths the session's commits touched, those of tabs since
closed too.
"""

from __future__ import annotations

import subprocess
import unicodedata
from pathlib import Path


class RepoNames:
    """What the index and the history reachable from a commit hold under their names."""

    def __init__(self, repo: Path, tip: str = "HEAD", *, with_index: bool = True) -> None:
        self._repo = repo
        self._tip = tip
        self._with_index = with_index
        self._root = repo.resolve()
        self._names: set[str] | None = None

    def holds(self, place: Path) -> bool:
        """Whether `place` names a file or folder of the repository, now or in its history."""
        try:
            relative = place.resolve().relative_to(self._root)
        except (OSError, ValueError, RuntimeError):
            return False
        if self._names is None:
            self._names = self._load()
        return unicodedata.normalize("NFC", relative.as_posix()) in self._names

    def _load(self) -> set[str]:
        listings = [("log", self._tip, "--name-only", "--no-renames", "--format=")]
        if self._with_index:
            listings.append(("ls-files",))
        names: set[str] = set()
        for command in listings:
            # -z: a name is given as it is, whatever characters it holds.
            run = subprocess.run(["git", "-C", str(self._repo), *command, "-z"], capture_output=True)
            if run.returncode != 0:
                continue
            for raw in run.stdout.decode("utf-8", "replace").split("\0"):
                name = unicodedata.normalize("NFC", raw.strip("\n"))
                # A folder is held when any file under it is: its name is in every file's path.
                while name and name not in names:
                    names.add(name)
                    name = name.rpartition("/")[0]
        return names
