#!/usr/bin/env bash
# The guard's own reader and the tree reader, run side by side over the Bash commands of the conversation
# records: what differs is kept as an HMAC of the command, its length and the kinds of the difference,
# never the command's text (scripts/_internal/tree_parallel.py). launchd runs it with --if-due every hour
# and at login, so that it runs once a day (scripts/install-tree-parallel.sh); a machine without shfmt
# records that it skipped.
#
# Usage: bash scripts/tree-parallel.sh [--if-due] [--since <ISO time>] [--records <folder>]...
set -euo pipefail

exec python3 "$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_internal/tree_parallel.py" "$@"
