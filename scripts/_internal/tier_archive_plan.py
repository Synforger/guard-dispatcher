"""Where a tier goes when it is set aside, and where it comes back to: told from its path alone.

A tier lies at `agents/<agent>/tiers/<tier>` or deeper through further `tiers/` folders, and is set aside
at `<its folder of tiers>/_archive/<tier>`. Nothing here touches the disk, so the reasons for a refusal
that need the disk (a repository not pushed, a session working in the tier) are scripts/_internal/tier_archive_checks.py's.
Called by tier_archive.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

#: What the operator may say a move rests on: the Deck door (a click) or a message the operator typed.
EVIDENCE_WORDS = ("operator-door", "operator-said")
#: The folder of a folder of tiers that holds the tiers set aside.
ARCHIVE = "_archive"
#: The folder of an agent that holds its tiers.
TIERS = "tiers"
#: The first name of a path from the platform root to a tier.
AGENTS = "agents"
#: A tier whose name starts with one of these is no tier (a template, a hidden folder).
UNNAMED = (".", "_")


class Plan(NamedTuple):
    """A move: the paths from the platform root, or the reason there is none."""

    source: Path | None
    destination: Path | None
    refused: str | None


def plan_archive(relative: str, evidence: str) -> Plan:
    """The move that sets the tier at `relative` aside, or why it is not one."""
    if evidence not in EVIDENCE_WORDS:
        return Plan(None, None, f"evidence must be one of {', '.join(EVIDENCE_WORDS)}")
    parts = _parts(relative)
    if parts is None or not _holds_tiers(parts[:-1]):
        return Plan(None, None, f"{relative} is not a tier: a tier lies under {AGENTS}/<agent>/{TIERS}/")
    source = Path(*parts)
    if parts[-1].startswith(UNNAMED):
        return Plan(source, None, f"a folder named {parts[-1]} is no tier")
    return Plan(source, Path(*parts[:-1], ARCHIVE, parts[-1]), None)


def plan_restore(relative: str, evidence: str) -> Plan:
    """The move that brings the tier set aside at `relative` back, or why it is not one."""
    if evidence not in EVIDENCE_WORDS:
        return Plan(None, None, f"evidence must be one of {', '.join(EVIDENCE_WORDS)}")
    parts = _parts(relative)
    if parts is None or len(parts) < 2 or parts[-2] != ARCHIVE or not _holds_tiers(parts[:-2]):
        return Plan(None, None, f"{relative} is not a tier set aside: it lies in the {ARCHIVE}/ of a folder of tiers")
    source = Path(*parts)
    if parts[-1].startswith(UNNAMED):
        return Plan(source, None, f"a folder named {parts[-1]} is no tier")
    return Plan(source, Path(*parts[:-2], parts[-1]), None)


def _parts(relative: str) -> list[str] | None:
    """The names of a path from the root, or None for one that leaves it or names no folder."""
    path = Path(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts or "." in path.parts:
        return None
    return list(path.parts)


def _holds_tiers(parts: list[str]) -> bool:
    """Whether `parts` name a folder of tiers: `agents/<agent>/tiers`, then pairs of a tier and `tiers`."""
    if len(parts) < 3 or len(parts) % 2 == 0 or parts[0] != AGENTS:
        return False
    if any(name.casefold() != TIERS for name in parts[2::2]):
        return False
    return not any(name.startswith(UNNAMED) for name in parts[1::2])
