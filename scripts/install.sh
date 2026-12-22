#!/usr/bin/env bash
# =============================================================================
# Global hooks dispatcher — installer
# =============================================================================
# Symlinks this repo's `git-hooks/` into `~/.git-hooks/` and points
# git's global `core.hooksPath` at it. Every git repo on this machine will
# then route hook execution through the dispatcher; non-Synforger repos are
# a no-op (see pre-commit dispatcher for classification logic).
#
# Idempotent: re-running the installer just re-points the symlinks at the
# clone you ran it from. Use that to switch which clone is the source of
# truth (`cd <other clone> && scripts/install.sh`).
#
# Usage:
#   scripts/install.sh [--claude-settings <settings.json>]...
#
# --claude-settings registers the agent-side entry guard
# (agent-hooks/claude-code/area-guard.py, run inside the copy of
# fail_closed.py) as a PreToolUse hook in that Claude Code settings file, and
# the after-call check of the files left for the operator
# (agent-hooks/claude-code/handed.py) as a PostToolUse and a
# PostToolUseFailure hook, creating the file if needed. Repeat it for every
# config dir. Re-running leaves exactly one entry of each, and an entry pointing
# at another copy is replaced.
#
# Rollback:
#   git config --global --unset core.hooksPath
#   rm -rf ~/.git-hooks
# =============================================================================
set -euo pipefail

claude_settings=()
while [ "$#" -gt 0 ]; do
    case "$1" in
        --claude-settings)
            [ "$#" -ge 2 ] || { echo "error: --claude-settings needs a file" >&2; exit 2; }
            claude_settings+=("$2")
            shift 2
            ;;
        *)
            echo "error: unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GUARD_ROOT="$(cd -P "${SCRIPT_DIR}/.." && pwd)"
HOOKS_SRC="${GUARD_ROOT}/git-hooks"
TARGET_DIR="${HOME}/.git-hooks"

if [ ! -d "${HOOKS_SRC}/_internal" ]; then
    echo "error: expected dispatcher source at ${HOOKS_SRC}, but _internal/ is missing." >&2
    exit 1
fi

mkdir -p "${TARGET_DIR}"

# Replace any prior entries — a plain overwrite is safer than trying to
# preserve unknown state, since the target is a dispatcher owned by this
# script. doctor.sh is not a git hook but symlinking it here lets it be
# invoked as `~/.git-hooks/doctor.sh` from anywhere.
LINKS=()
for entry in pre-commit commit-msg pre-push _internal doctor.sh; do
    src="${HOOKS_SRC}/${entry}"
    [ "${entry}" = "doctor.sh" ] && src="${SCRIPT_DIR}/${entry}"
    dst="${TARGET_DIR}/${entry}"

    if [ ! -e "${src}" ]; then
        echo "error: source missing: ${src}" >&2
        exit 1
    fi

    LINKS+=("${src}" "${dst}")
done

# Ensure hook executables are, in fact, executable in the source tree —
# ln -s does not fix mode bits, and a freshly cloned checkout may have
# lost the +x bit if the user re-created files via editor.
chmod +x "${HOOKS_SRC}/pre-commit" "${HOOKS_SRC}/commit-msg" "${HOOKS_SRC}/pre-push" "${SCRIPT_DIR}/doctor.sh"

# Expose the helper scripts and agent hooks alongside the git hooks so
# Taskfiles, shells and agent settings can invoke them via a stable path (git
# only executes known hook names, so extra entries here are inert to git
# itself).
for entry in scripts agent-hooks; do
    LINKS+=("${GUARD_ROOT}/${entry}" "${TARGET_DIR}/${entry}")
done
# Every agent session's hooks run through these links: one that already points at its place is left
# untouched, and one that moves is renamed over the old one. A link whose target is gone names a part
# this checkout no longer has; it would only mislead, so it is dropped.
python3 "${SCRIPT_DIR}/_internal/swap_links.py" --drop-gone "${TARGET_DIR}" "${LINKS[@]}"

# Other repositories call a scanner by its name alone (`~/.git-hooks/scanners/anon-scan.sh`), while
# this checkout keeps each one in the folder of its role. One link per scanner, and one for the
# table of places they ask, keeps that name whichever folder holds it.
dst="${TARGET_DIR}/scanners"
SCANNERS=()
for src in "${GUARD_ROOT}"/scanners/*/*.sh "${GUARD_ROOT}"/scanners/*/*.py "${GUARD_ROOT}/_common/guard_places.py"; do
    case "${src}" in
        */_internal/*) continue ;;
    esac
    SCANNERS+=("${src}" "${dst}/$(basename "${src}")")
done
python3 "${SCRIPT_DIR}/_internal/swap_links.py" --only "${dst}" "${SCANNERS[@]}"

# Another install running at the same time holds git's config lock while it writes, and a value
# that is already set needs no write.
hooks_path_is_set() {
    [ "$(git config --global --get core.hooksPath 2>/dev/null || true)" = "${TARGET_DIR}" ]
}
for _ in $(seq 1 20); do
    hooks_path_is_set && break
    git config --global core.hooksPath "${TARGET_DIR}" 2>/dev/null && break
    sleep 0.1
done
hooks_path_is_set || git config --global core.hooksPath "${TARGET_DIR}"

# What the entry guard runs inside, copied (not linked) out of the clone: it still stands, and refuses
# what changes anything, while the clone is being updated or after it is gone. A copy that already
# reads as the clone's is left as it is; another is written beside its place and renamed over it, so no
# session reads it half written. read_only.py goes first: fail_closed.py imports it.
# A whole file ends with the mark (fail_closed.COMPLETE_MARK); one that does not (a clone caught half
# way through an update) is not copied, and the copies in place stay.
FAIL_CLOSED_MARK='# fail-closed: complete'
FALLBACK_DIR="${TARGET_DIR}/fail-closed"
mkdir -p "${FALLBACK_DIR}"
for part in read_only.py fail_closed.py; do
    src="${GUARD_ROOT}/agent-hooks/claude-code/${part}"
    if [ "$(tail -n 1 "${src}")" != "${FAIL_CLOSED_MARK}" ]; then
        echo "error: ${src} is not complete (its last line is not '${FAIL_CLOSED_MARK}'); run install.sh again" >&2
        exit 1
    fi
done
for part in read_only.py fail_closed.py; do
    src="${GUARD_ROOT}/agent-hooks/claude-code/${part}"
    dst="${FALLBACK_DIR}/${part}"
    [ ! -L "${dst}" ] && cmp -s "${src}" "${dst}" && continue
    cp "${src}" "${FALLBACK_DIR}/.${part}.new-$$"
    mv -f "${FALLBACK_DIR}/.${part}.new-$$" "${dst}"
done

cat <<MSG
[global-hooks] installed
  source : ${HOOKS_SRC}
  target : ${TARGET_DIR}
  git    : core.hooksPath (global) = ${TARGET_DIR}

Next steps for repos that had a local core.hooksPath override:
  git -C <repo> config --unset core.hooksPath

The dispatcher runs a repo's own .githooks/<name> only for a trusted
repository (README, "Repository hooks"): the Synforger org, an owner named
in guard.hookOwners, or a repository with guard.localHooks = true.
MSG

# The agent hook is called through ~/.git-hooks, so the settings entry stays
# valid whichever clone was installed last. It runs inside the copy of
# fail_closed.py, which refuses what changes anything when the hook cannot judge
# a call, is half written, or is missing (the checkout was removed, or predates
# agent-hooks/). The copy runs only when its last line is the mark of a whole
# file, read with the shell's own commands, so a copy cut short is passed over.
# With no whole copy (a machine this installer has not run on) the entry runs the
# hook as it is, and passes silently when that is missing too: Claude Code reads a
# failing hook's exit 2 as a refusal, which would stop every tool call. doctor.sh
# reports the missing hook and a copy that differs.
AGENT_HOOK_COMMAND='f="$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py"; s="$HOME/.git-hooks/fail-closed/fail_closed.py"; l=; if [ -f "$s" ]; then while IFS= read -r line; do l=$line; done < "$s"; fi; [ "$l" = "'"${FAIL_CLOSED_MARK}"'" ] && exec python3 "$s" "$f"; [ -f "$f" ] || exit 0; exec python3 "$f"'
# The files a call leaves for the operator to hand to people are judged after it, whether it
# succeeded or failed (agent-hooks/claude-code/handed.py).
AFTER_CALL_COMMAND='f="$HOME/.git-hooks/agent-hooks/claude-code/handed.py"; [ -f "$f" ] || exit 0; exec python3 "$f"'
for settings in ${claude_settings[@]+"${claude_settings[@]}"}; do
    python3 - "${settings}" "${AGENT_HOOK_COMMAND}" "${AFTER_CALL_COMMAND}" <<'PY'
import json
import os
import shutil
import sys
from pathlib import Path

path, command, after = Path(sys.argv[1]).expanduser(), sys.argv[2], sys.argv[3]
text = path.read_text() if path.is_file() else ""
settings = json.loads(text) if text.strip() else {}
pre = settings.setdefault("hooks", {}).setdefault("PreToolUse", [])
for group in pre:
    group["hooks"] = [h for h in group.get("hooks", []) if "area-guard.py" not in h.get("command", "")]
pre[:] = [g for g in pre if g["hooks"]]
# Every tool: a send can go through any tool (an MCP tool, the Artifact tools), not only the file
# and shell tools; a call the guard is not asked about is a call it cannot judge.
pre.append({"matcher": "*", "hooks": [{"type": "command", "command": command}]})
for event in ("PostToolUse", "PostToolUseFailure"):
    post = settings["hooks"].setdefault(event, [])
    for group in post:
        group["hooks"] = [h for h in group.get("hooks", []) if "handed.py" not in h.get("command", "")]
    post[:] = [g for g in post if g["hooks"]]
    post.append({"matcher": "*", "hooks": [{"type": "command", "command": after}]})
rendered = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
# A file that already reads as it should is left as it is, and a changed one is replaced whole, so
# the agent never reads it half written. A link to the file is written through, not replaced.
target = path.resolve()
if not target.is_file() or target.read_text() != rendered:
    target.parent.mkdir(parents=True, exist_ok=True)
    passing = target.with_name(f".{target.name}.new-{os.getpid()}")
    try:
        if target.is_file():
            # Closed to others before the settings go in; the file's own mode follows.
            passing.touch(mode=0o600)
        passing.write_text(rendered)
        if target.is_file():
            shutil.copymode(target, passing)
        os.replace(passing, target)
    finally:
        passing.unlink(missing_ok=True)
PY
    echo "[global-hooks] agent entry guard and after-call check registered in ${settings}"
done

# Pre-compile the clone's bytecode with the python3 the hook itself invokes
# (PATH's), so its dynamic imports (area-guard.py's corpus-scan.py and outgoing.py, ...)
# do not recompile on every call. Best-effort: never blocks the install.
if command -v python3 >/dev/null 2>&1; then
    # Only the folders the hooks run Python from.
    if python3 -m compileall -q "${GUARD_ROOT}/agent-hooks" "${GUARD_ROOT}/scanners" "${GUARD_ROOT}/_common"; then
        echo "[global-hooks] pre-compiled ${GUARD_ROOT} bytecode"
    else
        echo "[global-hooks] warning: bytecode pre-compile failed (non-fatal)" >&2
    fi
    # The word tables a word-list refusal points a session to, from the settings as they stand; a
    # refusal writes them again whenever a setting is newer. Best-effort as well.
    if ! python3 "${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py" export-words; then
        echo "[global-hooks] warning: the word tables were not written (non-fatal; a word-list refusal writes them)" >&2
    fi
else
    echo "[global-hooks] warning: python3 not found on PATH — skipping bytecode pre-compile" >&2
fi
