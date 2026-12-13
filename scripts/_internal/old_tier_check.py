"""doctor.sh's look for a tier's `boundary.txt` under a name the folders of tiers no longer go by (`projects`,
`subprojects`, `orgs`): only `tiers` is read (tier_files.TIER_FOLDERS), so such a tier stands outside every boundary.
Prints one line per file, and nothing when there is none or the guard runs on its own.

It walks as tier_files.walk does (agents, then folders of tiers, nothing else entered, no link followed), the old
names included.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "_common"))
sys.path.insert(0, str(HERE.parents[2] / "scanners/corpus/_internal"))
import guard_places  # noqa: E402
import tier_files  # noqa: E402

OLD_TIER_FOLDERS = ("projects", "subprojects", "orgs")


def below(folder: Path) -> list[Path]:
    """The folders in `folder` that may be agents, folders of tiers or tiers: no link, not hidden, not set aside
    with `_`. Empty when it cannot be listed."""
    try:
        with os.scandir(folder) as entries:
            return sorted(Path(entry.path) for entry in entries
                          if entry.is_dir(follow_symlinks=False) and not entry.name.startswith((".", "_")))
    except OSError:
        return []


def unread(agents: Path) -> list[Path]:
    """Every `boundary.txt` of a tier that is reached through a folder of tiers under an old name."""
    found: list[Path] = []
    pending = [(agent, False) for agent in below(agents)]
    while pending:
        folder, is_old = pending.pop()
        if is_old and (folder / tier_files.NAME).is_file():
            found.append(folder / tier_files.NAME)
        for holder in below(folder):
            name = holder.name.casefold()
            if name in tier_files.TIER_FOLDERS or name in OLD_TIER_FOLDERS:
                pending += [(tier, is_old or name in OLD_TIER_FOLDERS) for tier in below(holder)]
    return sorted(found)


def main() -> int:
    agents = guard_places.agents_folder()
    for path in unread(agents) if agents is not None else []:
        print(f"{path} is not read, so its tier stands outside every boundary: move it under tiers/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
