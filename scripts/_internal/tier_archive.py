"""Sets a tier aside in `_archive/`, or brings it back: the entry of scripts/tier-archive.sh.

    tier_archive.py --tier <path from the platform root> --evidence <operator-door|operator-said> [--dry-run]
    tier_archive.py --restore <path of a tier set aside> --evidence <operator-door|operator-said> [--dry-run]

The folder is renamed with everything in it (its `.git` too) and is never changed inside. One JSON line is
printed: `from` and `to` (paths from the platform root), `refused` (null, or why nothing was moved: a
`--dry-run` gives the same reason and moves nothing, except that sessions working in the tier refuse only the real
move, as "running_claude"), `stops_first` (how many sessions work in the tier and are to be stopped before it
moves) and `lines_naming_old_path` (how many lines of the guard's boundary settings name the tier's folder, so the
caller can have them mended; the lines themselves are not printed). Exit 0 when the tier moved or would, 1 when refused, 2 when the call is not understood.
`--evidence` says on what the operator's wish rests: it is kept with the move, and the entry guard is what holds
an agent to the operator's own words before it runs this.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_common"))
import guard_places  # noqa: E402
import tier_archive_checks  # noqa: E402
import tier_archive_plan  # noqa: E402

REFUSED_EXIT = 1
USAGE_EXIT = 2
#: Why a real move is refused while a session works in the tier; a dry run says how many (`stops_first`) and is not refused.
RUNNING = "running_claude"
UNLISTED = "the sessions working on this machine cannot be listed"


def refusal(root: Path, plan: tier_archive_plan.Plan, restoring: bool) -> str | None:
    """Why the move may not be made (the plan's reason, or one only the disk and the machine tell), or None."""
    if plan.refused:
        return plan.refused
    assert plan.source is not None and plan.destination is not None
    source = root / plan.source
    if source.is_symlink() or not source.is_dir():
        return f"{plan.source} is not a folder of this platform"
    if os.path.lexists(root / plan.destination):
        return f"{plan.destination} is already there"
    if restoring and not (root / plan.destination.parent).is_dir():
        return f"{plan.destination.parent} is not a folder of this platform"
    return tier_archive_checks.unsaved_work(source)


def run(arguments: argparse.Namespace) -> tuple[dict[str, object], int]:
    """Judge the call and, unless it is a dry run or refused, make the move: (the JSON line, the exit status)."""
    restoring = arguments.restore is not None
    relative = arguments.restore if restoring else arguments.tier
    plan = (tier_archive_plan.plan_restore if restoring else tier_archive_plan.plan_archive)(relative, arguments.evidence)
    root = guard_places.platform_root()
    reason, said_at = tier_archive_checks.operator_word()
    stops_first = 0
    if reason is None and root is None:
        reason = "no platform root: AGENT_PLATFORM_ROOT is not set"
    if reason is None:
        assert root is not None
        reason = refusal(root, plan, restoring)
        if reason is None:
            assert plan.source is not None
            sessions = tier_archive_checks.sessions_in(root / plan.source)
            if sessions is None:
                reason = UNLISTED
            else:
                stops_first = sessions
                if sessions and not arguments.dry_run:
                    reason = RUNNING
    result: dict[str, object] = {
        "from": plan.source.as_posix() if plan.source else None,
        "to": plan.destination.as_posix() if plan.destination else None,
        "refused": reason,
        "stops_first": stops_first,
        "lines_naming_old_path": tier_archive_checks.lines_naming(root / plan.source)
        if root and plan.source and reason != tier_archive_checks.NO_OPERATOR_MESSAGE else 0,
    }
    if reason is not None:
        return result, REFUSED_EXIT
    assert root is not None and plan.source is not None and plan.destination is not None
    if not arguments.dry_run:
        (root / plan.destination).parent.mkdir(parents=True, exist_ok=True)
        os.rename(root / plan.source, root / plan.destination)
        tier_archive_checks.record(arguments.evidence, plan.source, plan.destination, restoring, said_at)
    return result, 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="tier-archive.sh", description=__doc__.splitlines()[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--tier", help="the tier to set aside, from the platform root (agents/<agent>/tiers/<tier>)")
    which.add_argument("--restore", help="the tier to bring back, from the platform root (…/tiers/_archive/<tier>)")
    parser.add_argument("--evidence", required=True, help="operator-door or operator-said")
    parser.add_argument("--dry-run", action="store_true", help="judge, print, and move nothing")
    try:
        arguments = parser.parse_args(argv)
    except SystemExit:
        return USAGE_EXIT
    result, status = run(arguments)
    print(json.dumps(result, ensure_ascii=False))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
