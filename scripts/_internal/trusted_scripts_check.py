"""doctor.sh's look at `trusted-scripts.txt`: whether each line still names what an agent's HEAD holds. A line is the
sha256 of a script's text and its name; the script an agent commits after it differs from the line, and is then read
by the guard like any other (the settings guard and the guard of a session's start stop at it). Prints one line per
line of the file with no file of its hash, and nothing when each is held or the guard runs on its own with no file.

It looks only in the `.tooling/` of each agent's repository at HEAD, as the guard does (agent_tooling).
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "_common"))
sys.path.insert(0, str(HERE.parents[2] / "agent-hooks/claude-code"))
import agent_tooling  # noqa: E402
import guard_places  # noqa: E402
import trusted_scripts  # noqa: E402

GIT_SECONDS = 10


def git(repository: Path, *words: str) -> bytes | None:
    """What `git -C repository words` prints, or None when it fails."""
    try:
        done = subprocess.run(["git", "-C", str(repository), *words], capture_output=True, timeout=GIT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def held_hashes(agents: Path, name: str) -> dict[str, str]:
    """The sha256 of each file called `name` under `.tooling/` of an agent's HEAD, by its place (`<agent>/<path>`)."""
    found: dict[str, str] = {}
    for repository in sorted(agents.iterdir()):
        listing = git(repository, "ls-tree", "-r", "--name-only", "HEAD", "--", agent_tooling.TOOLS) \
            if (repository / ".git").exists() else None
        for path in (listing or b"").decode("utf-8", "replace").splitlines():
            blob = git(repository, "cat-file", "blob", f"HEAD:{path}") if Path(path).name == name else None
            if blob is not None:
                found[f"{repository.name}/{path}"] = hashlib.sha256(blob).hexdigest()
    return found


def lines_of(setting: Path) -> list[tuple[int, str, str]]:
    """(line number, sha256, name) of each line of the file; none when it is not there."""
    try:
        text = setting.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    return [(number, found[1], found[2]) for number, line in enumerate(text, 1)
            if (found := trusted_scripts.LINE.fullmatch(line))]


def main() -> int:
    agents = guard_places.agents_folder()
    if agents is None:
        return 0
    for number, digest, name in lines_of(guard_places.setting(trusted_scripts.SETTING)):
        held = held_hashes(agents, name)
        if digest in held.values():
            continue
        where = ", ".join(f"{place} is {now[:12]}" for place, now in held.items())
        print(f"{trusted_scripts.SETTING}:{number}: {name} ({digest[:12]}) is held by no agent's HEAD"
              + (f" ({where})" if where else " (no agent holds a file of that name)")
              + ": the script is read by the guard until the line is renewed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
