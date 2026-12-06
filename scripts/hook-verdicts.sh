#!/usr/bin/env bash
# The verdict of one tree of the guard on a list of commands, with the kind of each refusal.
#
# A reviewer runs it to see what a change of the guard would do to real commands before the change is
# merged: each command of a file is handed to the tree's area-guard.py as a PreToolUse input under a
# fixed trial session id (scripts/_internal/hook_verdicts.py), and none of them is run. One line per
# command: the verdict, the time, the kind of the reason (area, records, settings; never the reason
# itself, which may name an area) and the command.
#
# Usage: bash scripts/hook-verdicts.sh <tree of the guard> <cwd> <file of commands, one per line>
set -euo pipefail

exec python3 "$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_internal/hook_verdicts.py" "$@"
