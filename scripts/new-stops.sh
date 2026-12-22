#!/usr/bin/env bash
# Counts the commands a change of the guard would start to stop (or stop stopping), over the Bash calls of the last days.
#
# A reviewer runs it on a pull request that tightens the guard: both versions are exported from git, the Bash calls of
# the conversation records that a `--match` pattern picks are judged by each version's area-guard.py
# (scripts/_internal/new_stops.py), and the pairs of verdicts are counted. No command is run, and none is printed
# unless `--show` asks for the head of it.
#
# Usage: bash scripts/new-stops.sh <version before> <version after> --match <regex> [--match <regex> ...]
#          [--with <regex>] [--days 14] [--records unmarked|<folder or file of records>...] [--count-only] [--show] [--repo <repository>]
set -euo pipefail

exec python3 "$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_internal/new_stops.py" "$@"
