#!/usr/bin/env bash
# Sets a finished tier aside in the `_archive/` folder of its folder of tiers, or brings it back (scripts/_internal/tier_archive.py).
#
# Usage:
#   scripts/tier-archive.sh --tier <path from the platform root> --evidence <operator-door|operator-said> [--dry-run]
#   scripts/tier-archive.sh --restore <path of a tier in an _archive/> --evidence <operator-door|operator-said> [--dry-run]
# Prints one JSON line: {"from", "to", "refused", "stops_first", "lines_naming_old_path"}. Exit 0: moved (or would be);
# 1: refused, with the reason in "refused"; 2: the call is not understood.
set -euo pipefail

exec python3 "$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_internal/tier_archive.py" "$@"
