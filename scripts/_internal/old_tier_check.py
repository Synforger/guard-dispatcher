"""doctor.sh's look for a tier's `boundary.txt` under a name the folders of tiers no longer go by (`projects`,
`subprojects`, `orgs`): only `tiers` is read (tier_files.TIER_FOLDERS), so such a tier stands outside every boundary.
Prints one line per agent and old name, with how many, and nothing when there is none or the guard runs on its own.
A line names no tier: a tier's folder may be named after a client, and doctor.sh runs in conversations that do not
read that area.

It walks as tier_files.walk does (agents, then folders of tiers and the `_archive/` of each, nothing else entered, no
link followed), the old names included.
"""

from __future__ import annotations

import sys
from collections import Counter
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
        return [folder / name for name, is_folder in sorted(tier_files.scan(folder).items())
                if is_folder and tier_files.is_tier_name(name)]
    except OSError:
        return []


def tiers_below(holder: Path) -> list[Path]:
    """The tiers a folder of tiers (under any of its names) holds, those set aside in its `_archive/` too."""
    try:
        return tier_files.tiers_in(holder)
    except OSError:
        return []


def unread(agents: Path) -> Counter[tuple[Path, str]]:
    """How many `boundary.txt` of tiers are reached through a folder of tiers under an old name, by the agent's folder
    and that name (the outermost one on the way)."""
    counts: Counter[tuple[Path, str]] = Counter()
    pending: list[tuple[Path, Path, str | None]] = [(agent, agent, None) for agent in below(agents)]
    while pending:
        folder, agent, old = pending.pop()
        if old and (folder / tier_files.NAME).is_file():
            counts[agent, old] += 1
        for holder in below(folder):
            name = holder.name.casefold()
            if name in tier_files.TIER_FOLDERS or name in OLD_TIER_FOLDERS:
                passed = old or (name if name in OLD_TIER_FOLDERS else None)
                pending += [(tier, agent, passed) for tier in tiers_below(holder)]
    return counts


def line(agent: Path, old: str, count: int) -> str:
    """What doctor.sh says of an agent's unread files under one old name, with the call that finds them."""
    shown = f"~/{agent.relative_to(Path.home())}" if agent.is_relative_to(Path.home()) else str(agent)
    said = ("is not read, so its tier stands outside every boundary: move it under tiers/" if count == 1
            else "are not read, so their tiers stand outside every boundary: move them under tiers/")
    return (f"{shown}: {count} {tier_files.NAME} under {old}/ {said} "
            f"(find {shown} -name {tier_files.NAME} -path '*/{old}/*')")


def main() -> int:
    agents = guard_places.agents_folder()
    for (agent, old), count in sorted(unread(agents).items() if agents is not None else []):
        print(line(agent, old, count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
