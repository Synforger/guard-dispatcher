#!/usr/bin/env bash
# =============================================================================
# Global hooks dispatcher — doctor
# =============================================================================
# Detects the exact failure mode that let three of four Synforger repos ship
# unarmed hook state earlier this week: git's `core.hooksPath` silently
# reverting to `.git/hooks` because nobody ran `install.sh` after cloning
# fresh, or a repo-local `core.hooksPath` override still pointing at
# `.githooks` after the dispatcher rollout so the global enforcement point
# is quietly skipped.
#
# Usage:
#   scripts/doctor.sh                       # scan ~/.git-hooks + CWD
#   scripts/doctor.sh <repo>... [<repo>...] # scan the given repos
#   scripts/doctor.sh --glob '<projects-root>/*'     # shell glob
#   scripts/doctor.sh --machine [--save]   # every repository of this machine: which ones
#                                          # the guard does not check (--save keeps the list
#                                          # as unchecked-repos.txt beside the audit's logs)
#
# Exit code:
#   0 — nothing wrong (dispatcher installed globally + every scanned repo is
#       either non-Synforger or Synforger with the local anon toolkit
#       installed and routing through the dispatcher).
#   1 — one or more findings; details on stderr.
# =============================================================================

set -uo pipefail

# Installed as ~/.git-hooks/doctor.sh (a symlink), so resolve through it to
# find the checkout this copy belongs to.
src="${BASH_SOURCE[0]}"
while [ -L "${src}" ]; do
    link="$(readlink "${src}")"
    case "${link}" in /*) src="${link}" ;; *) src="$(dirname "${src}")/${link}" ;; esac
done
GUARD_ROOT="$(cd -P "$(dirname "${src}")/.." && pwd)"
EXPECTED_HOOKS_DIR="${HOME}/.git-hooks"

# shellcheck source=../git-hooks/_internal/dispatcher-common.sh
. "${GUARD_ROOT}/git-hooks/_internal/dispatcher-common.sh"

RED=$'\033[0;31m'
YEL=$'\033[0;33m'
GRN=$'\033[0;32m'
DIM=$'\033[0;90m'
NC=$'\033[0m'

findings=0

check_global() {
    local actual
    actual="$(git config --global --get core.hooksPath 2>/dev/null || true)"
    if [ "${actual}" = "${EXPECTED_HOOKS_DIR}" ]; then
        printf '  %s✓%s global core.hooksPath = %s\n' "${GRN}" "${NC}" "${actual}"
    else
        printf '  %s✗%s global core.hooksPath = %s (expected %s)\n' "${RED}" "${NC}" "${actual:-<unset>}" "${EXPECTED_HOOKS_DIR}"
        findings=$((findings + 1))
    fi

    for hook in pre-commit commit-msg pre-push; do
        if [ -x "${EXPECTED_HOOKS_DIR}/${hook}" ]; then
            printf '  %s✓%s %s/%s is executable\n' "${GRN}" "${NC}" "${EXPECTED_HOOKS_DIR}" "${hook}"
        else
            printf '  %s✗%s %s/%s missing or not executable\n' "${RED}" "${NC}" "${EXPECTED_HOOKS_DIR}" "${hook}"
            findings=$((findings + 1))
        fi
    done

    # Machine axis: the strongest hooks are useless without the operator
    # master word list — a machine can be "armed" and still scan nothing.
    local truth; truth="$(python3 "${GUARD_ROOT}/_common/guard_places.py" master-words)"
    if [ -f "${truth}" ]; then
        printf '  %s✓%s operator master present (%s)\n' "${GRN}" "${NC}" "${truth}"
    else
        printf '  %s✗%s operator master missing (%s) — run bootstrap-machine.sh\n' "${RED}" "${NC}" "${truth}"
        findings=$((findings + 1))
    fi

    # Private documents are optional: a machine without areas is told so, not failed.
    local areas; areas="$(python3 "${GUARD_ROOT}/_common/guard_places.py" areas.txt)"
    if [ -f "${areas}" ]; then
        printf '  %s✓%s private areas defined (%s)\n' "${GRN}" "${NC}" "${areas}"
        # Counts only: doctor runs under bootstrap, install and agents, and an area's name or a
        # document's path says what the area holds. `corpus-scan.py --status` names them.
        local summary
        summary="$(python3 "$(dispatcher::guard_root)/scanners/corpus/corpus-scan.py" --summary 2>&1)"
        printf '%s\n' "${summary}" | sed 's/^/    /'
        # A note, not a finding: areas with no document leave the document scan nothing to compare.
        if [[ "${summary}" == *"): 0 documents / "* ]]; then
            printf '  %s!%s the areas hold 0 documents — text copied from a document is compared with nothing\n' "${YEL}" "${NC}"
        fi
    else
        printf '  %s-%s no private areas (%s) — text copied from documents is NOT checked\n' "${DIM}" "${NC}" "${areas}"
    fi

    check_agent "${areas}"
    check_local_names
    check_old_tiers
}

# The names a proxy gives this machine's endpoints (local-names.txt) against what it serves now: a line
# gone stale holds nothing, and a name served with no line reaches a blocked endpoint unblocked.
check_local_names() {
    local said rc
    said="$(python3 "${GUARD_ROOT}/scripts/_internal/local_names_check.py")"
    rc=$?
    case "${rc}" in
        3) ;;
        0) printf '  %s✓%s %s\n' "${GRN}" "${NC}" "${said}" ;;
        *) printf '%s\n' "${said}" | while IFS= read -r line; do printf '  %s✗%s %s\n' "${RED}" "${NC}" "${line}"; done
           findings=$((findings + 1)) ;;
    esac
}

# A tier's boundary.txt under an old name of the folders of tiers is not read (old_tier_check): told in one line each,
# and no finding, since nothing of the installation is wrong.
check_old_tiers() {
    local said
    said="$(python3 "${GUARD_ROOT}/scripts/_internal/old_tier_check.py")"
    [ -z "${said}" ] || printf '%s\n' "${said}" | while IFS= read -r line; do printf '  %s!%s %s\n' "${YEL}" "${NC}" "${line}"; done
}

# The copy of what the entry guard runs inside (install.sh lays it out of the clone). A clone that
# has moved on since the install leaves the copy behind: told in one line, and no finding, since the
# guard judges all the same.
check_copy() {
    local part differ=""
    for part in fail_closed.py read_only.py; do
        cmp -s "${GUARD_ROOT}/agent-hooks/claude-code/${part}" "${EXPECTED_HOOKS_DIR}/fail-closed/${part}" \
            || differ="${differ} ${part}"
    done
    [ -z "${differ}" ] || printf '  %s!%s the fail-closed copy in %s is missing or differs from the clone (%s) — re-run install.sh\n' "${YEL}" "${NC}" "${EXPECTED_HOOKS_DIR}/fail-closed" "${differ# }"
}

# The agent-side entry guard: installed with the hooks, registered per Claude
# Code config dir. Unregistered is a gap only where there are areas to leave.
check_agent() {
    local areas="$1"
    local hook="${EXPECTED_HOOKS_DIR}/agent-hooks/claude-code/area-guard.py"
    local off; off="$(python3 "${GUARD_ROOT}/_common/guard_places.py" agent-off)"
    if [ -f "${hook}" ] && [ -e "${off}" ]; then
        printf '  %s-%s agent entry guard installed, switched OFF by the operator (%s; remove it to switch on)\n' "${YEL}" "${NC}" "${off}"
    elif [ -f "${hook}" ]; then
        printf '  %s✓%s agent entry guard installed (%s)\n' "${GRN}" "${NC}" "${hook}"
    else
        printf '  %s✗%s agent entry guard missing (%s) — re-run install.sh\n' "${RED}" "${NC}" "${hook}"
        findings=$((findings + 1))
    fi

    check_copy

    local settings found=0
    for settings in ${CLAUDE_CONFIG_DIR:+"${CLAUDE_CONFIG_DIR}/settings.json"} "${HOME}"/.claude*/settings.json; do
        [ -f "${settings}" ] || continue
        found=1
        python3 - "${settings}" <<'PY'
import json
import sys

try:
    settings = json.load(open(sys.argv[1]))
except (OSError, ValueError):
    sys.exit(1)
groups = [g for g in settings.get("hooks", {}).get("PreToolUse", [])
          if any(".git-hooks/agent-hooks/claude-code/area-guard.py" in h.get("command", "")
                 for h in g.get("hooks", []))]
if not groups:
    sys.exit(1)
# Registered for a list of tools only: a send through any other tool is never asked about.
every = [g for g in groups if g.get("matcher") in ("*", "", None)]
if not every:
    sys.exit(3)
# An entry that names the hook without the copy it runs inside (install.sh's fail-closed folder), or
# runs the copy without looking for the mark of a whole file (fail_closed.COMPLETE_MARK).
commands = [h.get("command", "") for g in every for h in g.get("hooks", [])]
sys.exit(0 if any(".git-hooks/fail-closed/fail_closed.py" in c and "# fail-closed: complete" in c
                  for c in commands) else 4)
PY
        local registered=$?
        case "${registered}" in
            0 | 4)
                printf '  %s✓%s agent entry guard registered (%s)\n' "${GRN}" "${NC}" "${settings}"
                [ "${registered}" -eq 0 ] || printf '  %s!%s the entry in %s does not run the guard inside a fail-closed copy it checks is whole: a hook or a copy that is gone or half written can let calls run; run install.sh --claude-settings %s\n' "${YEL}" "${NC}" "${settings}" "${settings}" ;;
            3)
                printf '  %s✗%s agent entry guard registered for some tools only (%s) — sends through the others are not judged; run install.sh --claude-settings %s\n' "${RED}" "${NC}" "${settings}" "${settings}"
                findings=$((findings + 1)) ;;
            *)
                if [ -f "${areas}" ]; then
                    printf '  %s✗%s agent entry guard not registered (%s) — an agent can carry area text out; run install.sh --claude-settings %s\n' "${RED}" "${NC}" "${settings}" "${settings}"
                    findings=$((findings + 1))
                else
                    printf '  %s-%s agent entry guard not registered (%s) — no areas to keep it inside\n' "${DIM}" "${NC}" "${settings}"
                fi ;;
        esac
    done
    if [ "${found}" -eq 0 ]; then
        printf '  %s-%s no Claude Code settings found — agent entry guard not registered\n' "${DIM}" "${NC}"
    fi

    # Files left for the operator to hand to people (`file:` lines) are judged after every call too.
    local handed="${HOME}/.git-hooks/agent-hooks/claude-code/handed.py"
    if [ -z "$(python3 "${GUARD_ROOT}/scanners/destinations/send-scan.py" --file-patterns 2>/dev/null)" ]; then
        printf '  %s-%s no file left for the operator is a destination — the after-call check has nothing to judge\n' "${DIM}" "${NC}"
        return
    fi
    if [ ! -f "${handed}" ]; then
        printf '  %s✗%s after-call check missing (%s) — re-run install.sh\n' "${RED}" "${NC}" "${handed}"
        findings=$((findings + 1))
    fi
    for settings in ${CLAUDE_CONFIG_DIR:+"${CLAUDE_CONFIG_DIR}/settings.json"} "${HOME}"/.claude*/settings.json; do
        [ -f "${settings}" ] || continue
        if python3 - "${settings}" <<'PY'
import json
import sys

try:
    hooks = json.load(open(sys.argv[1])).get("hooks", {})
except (OSError, ValueError):
    sys.exit(1)
# After a call that succeeded and after one that failed: a program that wrote its output and then
# failed has left the file all the same. Every tool: a file can be left by any of them.
sys.exit(0 if all(any(g.get("matcher") in ("*", "", None)
                      and any(".git-hooks/agent-hooks/claude-code/handed.py" in h.get("command", "")
                              for h in g.get("hooks", []))
                      for g in hooks.get(event, []))
                  for event in ("PostToolUse", "PostToolUseFailure")) else 1)
PY
        then
            printf '  %s✓%s after-call check registered (%s)\n' "${GRN}" "${NC}" "${settings}"
        else
            printf '  %s✗%s after-call check not registered for every tool after success and failure (%s) — a file left for the operator is not judged; run install.sh --claude-settings %s\n' "${RED}" "${NC}" "${settings}" "${settings}"
            findings=$((findings + 1))
        fi
    done
}

check_repo() {
    local repo="$1"
    if [ ! -d "${repo}/.git" ] && ! git -C "${repo}" rev-parse --git-dir >/dev/null 2>&1; then
        printf '%s(skip: not a git repo)%s\n' "${DIM}" "${NC}"
        return
    fi

    local kind
    kind="$(cd "${repo}" && dispatcher::detect_repo_kind)"
    printf 'kind=%s' "${kind}"

    local local_hp
    local_hp="$(git -C "${repo}" config --local --get core.hooksPath 2>/dev/null || true)"
    if [ -n "${local_hp}" ] && [ "${local_hp}" != "${EXPECTED_HOOKS_DIR}" ]; then
        # A local override means the dispatcher is bypassed unless the
        # override points at a directory containing the dispatcher hooks.
        printf ' %slocal-hooksPath=%s%s' "${YEL}" "${local_hp}" "${NC}"
    fi

    if [ "${kind}" = "corpus" ]; then
        printf ' %s(private-document scan only)%s\n' "${DIM}" "${NC}"
        return
    fi
    if [ "${kind}" = "other" ] || [ "${kind}" = "exempt" ]; then
        printf ' %s(no enforcement expected)%s\n' "${DIM}" "${NC}"
        return
    fi

    # For Synforger / no-remote repos, the scanners must exist and the
    # dispatcher must be reachable from git's hook lookup path.
    local ok=1
    if [ -n "${local_hp}" ] && [ "${local_hp}" != "${EXPECTED_HOOKS_DIR}" ]; then
        printf '\n    %s✗%s local core.hooksPath (%s) overrides the dispatcher — run `git -C %s config --unset core.hooksPath`\n' "${RED}" "${NC}" "${local_hp}" "${repo}"
        findings=$((findings + 1))
        ok=0
    fi
    # Scanners come from the guard checkout only, so a repo is armed as long
    # as the guard checkout is healthy.
    local guard_scanners
    guard_scanners="$(dispatcher::guard_root)/scanners/words"
    if [ ! -f "${guard_scanners}/anon-scan.sh" ]; then
        printf '\n    %s✗%s anon-scan.sh unresolvable (missing from the guard checkout)' "${RED}" "${NC}"
        findings=$((findings + 1))
        ok=0
    fi
    if [ ! -f "${guard_scanners}/anon-audit-deep.sh" ]; then
        printf '\n    %s✗%s anon-audit-deep.sh unresolvable (missing from the guard checkout)' "${RED}" "${NC}"
        findings=$((findings + 1))
        ok=0
    fi

    # A leftover repo-local word list can shadow-drift from the operator
    # master (scanners prefer the master, but a repo-local scanner override
    # would read its neighbour). Warn on drift so the copy gets removed or
    # refreshed.
    local truth; truth="$(python3 "${GUARD_ROOT}/_common/guard_places.py" master-words)"
    local repo_words="${repo}/.tooling/local-ci/anon-words.txt"
    if [ -f "${truth}" ] && [ -f "${repo_words}" ]; then
        if ! diff -q "${truth}" "${repo_words}" >/dev/null 2>&1; then
            printf '\n    %s!%s repo-local anon-words.txt drifts from operator master — remove it or re-sync' "${YEL}" "${NC}"
            ok=0
        fi
    fi

    if [ "${ok}" -eq 1 ]; then
        printf ' %s✓ armed%s\n' "${GRN}" "${NC}"
    else
        printf '\n'
    fi
}

resolve_targets() {
    if [ "$#" -eq 0 ]; then
        printf '%s\n' "$(pwd)"
        return
    fi
    local arg
    for arg in "$@"; do
        if [ "${arg}" = "--glob" ]; then
            continue
        fi
        # Expand shell glob (`<projects-root>/*`) — leave literal paths alone.
        for expanded in ${arg}; do
            [ -e "${expanded}" ] && printf '%s\n' "${expanded}"
        done
    done
}

# --machine: walk the areas (the exempt ones too), the weekly audit's REPOS_GLOB and the platform's
# agents and tools, and name each repository the guard does not check, with why. It takes about a
# minute on a machine with large areas, so the startup screens read the list --save keeps.
if [ "${1:-}" = "--machine" ]; then
    started="${SECONDS}"
    places="${GUARD_ROOT}/_common/guard_places.py"
    corpus="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
    conf="$(python3 "${places}" weekly-audit.conf)"
    REPOS_GLOB=""
    # shellcheck source=/dev/null
    [ -f "${conf}" ] && . "${conf}"
    outside="$({
        python3 "${GUARD_ROOT}/scripts/_internal/machine_repos.py" "${corpus}" --with-exempt
        # shellcheck disable=SC2086 — the glob is the point
        for repo in ${REPOS_GLOB:-}; do printf -- '-\t%s\n' "${repo}"; done
        if [ -n "${AGENT_PLATFORM_ROOT:-}" ]; then
            for repo in "${AGENT_PLATFORM_ROOT}"/agents/* "${AGENT_PLATFORM_ROOT}"/tools/*; do
                [ -e "${repo}/.git" ] && printf -- '-\t%s\n' "${repo}"
            done
        fi
    } | python3 "${GUARD_ROOT}/scripts/_internal/unchecked_repos.py" "${corpus}" "${EXPECTED_HOOKS_DIR}" \
        "$(python3 "${places}" unchecked-kept.txt)")"
    count="$(printf '%s' "${outside}" | grep -c '^outside' || true)"
    on_purpose="$(printf '%s' "${outside}" | grep -c '^kept' || true)"
    # A session that works in a folder sees the lines of the areas it reads (and of no area); the
    # rest are counted. With no work folder (the operator's terminal) every line is shown.
    shown="${outside}"
    if [ -n "${GUARD_WORK_FOLDER:-}" ]; then
        reads="$(python3 "${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py" reach | tr '\n' ' ')"
        shown="$(printf '%s\n' "${outside}" | awk -F'\t' -v reads=" ${reads}" \
            'NF && ($2 == "-" || $2 == "_exempt" || index(reads, " " $2 " ")) { print }')"
    fi
    hidden=$((count - $(printf '%s' "${shown}" | grep -c '^outside' || true)))
    echo "=== repositories the guard does not check ==="
    if [ -n "${shown}" ]; then
        printf '%s\n' "${shown}" | grep '^outside' | cut -f3- | tr '\t' ' '
        printf '%s\n' "${shown}" | grep '^kept' | cut -f3- | tr '\t' ' ' | sed 's/^/kept on purpose: /'
    fi
    [ "${hidden}" -gt 0 ] && echo "(${hidden} more in areas this session does not read)"
    if [ "${2:-}" = "--save" ]; then
        kept="$(python3 "${places}" audit-logs)/unchecked-repos.txt"
        mkdir -p "$(dirname "${kept}")"
        { echo "# written $(date -u +%Y-%m-%dT%H:%M:%SZ) by doctor.sh --machine"
          if [ -n "${outside}" ]; then printf '%s\n' "${outside}"; fi; } > "${kept}.new" && mv "${kept}.new" "${kept}"
    fi
    echo "doctor: ${count} repository(ies) outside the guard's checks, ${on_purpose} kept outside on purpose (walked in $((SECONDS - started))s)"
    exit 0
fi

echo "=== global hooks dispatcher status ==="
check_global

echo ""
echo "=== per-repo status ==="
targets=()
while IFS= read -r t; do
    [ -n "${t}" ] && targets+=("${t}")
done < <(resolve_targets "$@")

for repo in "${targets[@]}"; do
    printf '%-50s ' "${repo}"
    check_repo "${repo}"
done

echo ""
if [ "${findings}" -eq 0 ]; then
    echo "doctor: clean (no armament gaps found)"
    exit 0
fi
echo "doctor: ${findings} finding(s)"
exit 1
