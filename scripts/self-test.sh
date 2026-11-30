#!/usr/bin/env bash
# Whether the entry guard of this checkout still judges calls on this machine's own settings.
#
# An updater runs it at the root of a fresh checkout of a new commit and takes the commit only when
# it exits 0: a guard that raises on every call leaves every session able to read only. It hands the
# checkout's area-guard.py a table of sample calls (scripts/_internal/self_test.py) and runs none of
# them. Exit 0: one line with the count and the time. Exit 1: one line per call form that failed.
#
# Usage: bash scripts/self-test.sh
set -euo pipefail

exec python3 "$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_internal/self_test.py" "$@"
