"""Whether code a command runs is a script an agent keeps among its tools, as that agent committed
it, for the entry guard (`area-guard.py`): such a script looks over where it is run, so neither the
walk its Python code makes of that folder (left_out) nor the relative names its shell code writes
(named_stretches) are counted as reads.

Such a script is a file under `<agents folder>/<agent>/.tooling/`, in the agent's own git
repository, and the code is what the repository's HEAD holds for it. A file changed since, one the
repository does not hold, and code that is more than the file (a command that writes to it before
running it) are none.
"""

from __future__ import annotations

import functools
import os
from pathlib import Path

#: The folder of an agent's own tools, under the agent's folder.
TOOLS = ".tooling"
#: How long git is waited for: reading one blob of a local repository.
GIT_SECONDS = 5


@functools.lru_cache(maxsize=None)
def is_committed_script(file: Path, code: str, agents: Path | None) -> bool:
    """Whether `code`, read from `file`, is a script of an agent's tools as its HEAD holds it (see
    the module's docstring). `agents` is the folder of the agents' folders, None when there is none.
    What cannot be told is none."""
    if agents is None:
        return False
    import subprocess   # loaded where it is used: most calls ask git nothing
    try:
        held = agents.resolve()
        parts = file.resolve().relative_to(held).parts
        if len(parts) < 3 or parts[1] != TOOLS or not (held / parts[0] / ".git").exists():
            return False
        # What git is told of another repository through the environment is left out.
        environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        blob = subprocess.run(["git", "-C", str(held / parts[0]), "cat-file", "blob", f"HEAD:{'/'.join(parts[1:])}"],
                              capture_output=True, env=environment, timeout=GIT_SECONDS)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return blob.returncode == 0 and blob.stdout.decode("utf-8", "replace") == code
