#!/usr/bin/env bash
# =============================================================================
# weekly-audit — scheduled full deep audit across all enforced checkouts
# =============================================================================
# The push-boundary hooks only see what leaves this machine through git.
# Sources that change server-side (PR text edited in the web UI, issue
# comments, run records) and whole-history drift need a periodic sweep —
# this script is that belt-and-suspenders layer, meant to run from launchd
# (see install-weekly-audit.sh) but equally callable by hand.
#
# Configuration (operator-private, never committed) at:
#   $HOME/.config/guard-dispatcher/weekly-audit.conf
#   (<root>/config/guard/audit/ under a platform root; _common/guard_places.py holds every place)
#
#   REPOS_GLOB="<glob of repos to audit>"          # repositories outside every area
#   AREA_REPOS=0                                   # optional — leave out the repositories
#                                                  # found inside the areas (see below)
#   MESSAGE_DIR="<dir to drop a report into>"      # optional — when set and
#                                                  # findings exist, a markdown
#                                                  # report lands there
#   ACCEPT_BEFORE="<UTC time>"                     # optional — what had gone out
#                                                  # before it is not reported, in
#                                                  # every repository (see below)
#   ACCEPT_REPORTED=1                              # optional — what a run reported is
#                                                  # not reported again (see below)
#
# Known findings (optional, operator-private):
#   $HOME/.config/guard-dispatcher/known/<repo folder name>.known
#   written by `weekly-audit.sh --accept [--as-of <UTC time>] <repo>...`; a repository
#   with one is audited for what appeared after it was recorded, or after the
#   time given (anon-audit-deep.sh --known / --record-known --as-of)
#   With ACCEPT_BEFORE set, a repository with no record, or with one made before that time,
#   is recorded as of that time before it is audited: a repository put in the audit later is
#   held to the same line as the rest, with no --accept run for it.
#   A finding stays reported, run after run, until the operator decides to accept it (--accept):
#   a finding no one has looked at is not taken as seen. With ACCEPT_REPORTED=1, each run instead
#   writes the record anew from what it looked at (anon-audit-deep.sh --next-known): what one run
#   reported, the next takes as seen, and reports only what came after it. A run that could not
#   reach GitHub leaves the record as it was.
#
# Archives are not audited: a repository under a folder named `archive` or `_archive` is left out
# (`left out: <folder> (archive)` in the log), as kept and no longer worked in.
#
# Looking again (weekly-audit.sh --recheck [<repo>...]):
#   A weekly log is the record of one run and is not rewritten, so a finding the guard stopped
#   reporting since (a false match fixed in a scanner) stays in it until the next run. --recheck
#   audits again, with today's guard, the repositories that run reported (the newest weekly run that
#   reached its `=== done:` line; scripts/_internal/audit_recheck.py reads it), or only the ones named
#   (a repository the weekly audit does not cover is refused). Each is scanned as a weekly run scans
#   it: the same settings, the same known record (ACCEPT_BEFORE included) and the same area. It
#   changes nothing the weekly run keeps: no weekly log, no known record, no incremental state, no
#   MESSAGE_DIR report, and no operator decision is taken as made (that is --accept). The result is
#   its own log, `recheck-<UTC time>.log` in the weekly logs' folder (not matched by weekly-audit-*.log,
#   so it is never taken for a run):
#     recheck of <weekly log file name> at <UTC time, 2026-12-14T03:10:00Z>
#     left out: <repo> (not audited now)               (a repository of that run the audit no longer covers)
#     --- <repo> (<sweep>[, known findings accepted[ before <time>]], area <name>) ---   (as in a weekly log)
#     <what the scan printed, for a repository with findings>
#     --- <repo>: clean ---    or    --- <repo>: FINDINGS ---
#     === done: <n> repo(s) with findings ===
#   With ACCEPT_REPORTED=1 the known record already holds what the weekly run reported, so a recheck
#   shows what the next weekly run would report.
#
# Output:
#   - full log:  $HOME/.local/state/guard-dispatcher/weekly-audit-<date>.log
#                (<root>/state/guard/audit/ under a platform root). Each repository
#                opens with `--- <repo> (<sweep>[, known findings accepted[ before <time>]], area <name>) ---`:
#                the innermost area holding it, `-` for one outside every area
#   - findings:  $MESSAGE_DIR/<date>-weekly-anon-audit.md  (only on findings)
#
# Exit:
#   0 = all audited repos clean (or nothing to audit)
#   1 = findings in at least one repo (report written if MESSAGE_DIR set; --recheck writes none)
#   2 = configuration missing / invalid (--recheck: also no finished weekly run to look at, or a
#       repository named that the audit does not cover)
# =============================================================================

set -uo pipefail

GUARD_ROOT="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCANNER="${GUARD_ROOT}/scanners/words/anon-audit-deep.sh"
# shellcheck source=../git-hooks/_internal/dispatcher-common.sh
. "${GUARD_ROOT}/git-hooks/_internal/dispatcher-common.sh"
PLACES="${GUARD_ROOT}/_common/guard_places.py"
CONF="$(python3 "${PLACES}" weekly-audit.conf)"
STATE_DIR="$(python3 "${PLACES}" audit-logs)"
# Findings accepted as known, one file per repository (named after its folder). The audit then
# reports only what appears after the recording; see anon-audit-deep.sh --known.
KNOWN_DIR="$(python3 "${PLACES}" known)"

# weekly-audit.sh --accept [--as-of <UTC time>] <repo>... — record each repository's findings as
# known: the current ones, or those that had gone out before the time given. For findings that will
# not be rewritten (history, PR text); a file in the tree is fixed instead.
if [ "${1:-}" = "--accept" ]; then
    shift
    as_of=()
    if [ "${1:-}" = "--as-of" ]; then
        as_of=(--as-of "${2:-}")
        shift 2 || shift
    fi
    [ $# -gt 0 ] || { echo "usage: weekly-audit.sh --accept [--as-of <UTC time>] <repo>..." >&2; exit 2; }
    status=0
    for repo in "$@"; do
        known="${KNOWN_DIR}/$(basename "$(cd "${repo}" && pwd)").known"
        (cd "${repo}" && bash "${SCANNER}" --record-known "${known}" ${as_of[@]+"${as_of[@]}"}) || status=1
    done
    exit "${status}"
fi
# weekly-audit.sh --if-due — the audit, only when no run that finished has started since the last
# scheduled Sunday 00:00 (scripts/_internal/audit_due.py). The resident service asks every hour, so a
# machine that was asleep, off or not logged in at the scheduled moment still gets its weekly run.
if [ "${1:-}" = "--if-due" ] && [ $# -eq 1 ]; then
    shift
    python3 "${GUARD_ROOT}/scripts/_internal/audit_due.py" "${STATE_DIR}" || exit 0
fi
# weekly-audit.sh --recheck [<repo>...] — the run again, for the repositories the last weekly run reported,
# into a log of its own (see the header). The repositories named are read after the configuration is.
recheck=0
if [ "${1:-}" = "--recheck" ]; then
    recheck=1
    shift
    recheck_named=("$@")
    set --
fi
# The run itself takes no other argument: one mistyped (a `--help`) would otherwise start a full audit.
if [ $# -gt 0 ]; then
    echo "usage: weekly-audit.sh                                      (the audit, now)" >&2
    echo "       weekly-audit.sh --if-due                             (the audit, when the week's run is due)" >&2
    echo "       weekly-audit.sh --accept [--as-of <UTC time>] <repo>...  (record known findings)" >&2
    echo "       weekly-audit.sh --recheck [<repo>...]                (the repositories the last run reported, again, into recheck-<UTC time>.log)" >&2
    exit 2
fi

if [ ! -f "${CONF}" ]; then
    echo "error: config not found at ${CONF}" >&2
    echo "Create it with at least: REPOS_GLOB=\"<glob of repos to audit>\"" >&2
    exit 2
fi
# shellcheck source=/dev/null
source "${CONF}"
if [ -n "${ACCEPT_BEFORE:-}" ] && ! [[ "${ACCEPT_BEFORE}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]]; then
    echo "error: ACCEPT_BEFORE in ${CONF} is a UTC time (2026-10-19T15:00:00Z), not ${ACCEPT_BEFORE}" >&2
    exit 2
fi

# Every repository inside an area is audited as well, found from areas.txt: one put in an area
# tomorrow is in the next audit without anyone listing it. A listed glob covers only what someone
# remembered to list, and a client's repository outside it went unaudited for weeks. Each comes
# as `<area>\t<repo>`, the area the innermost one holding it, so its findings reach the sessions
# that read there.
area_repos() {
    python3 "${GUARD_ROOT}/scripts/_internal/machine_repos.py" "${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
}

repos=()
repo_areas=()
left_out=()
seen=" "
# add_repo <repo> <area> — the first listing of a repository names its area. A repository the git
# hooks hold to no word list (`guard.scope corpus`, an agent's own notes, or `exempt`) is left out
# as they leave it: its words are there by design, and what it sends is still judged on the way out.
# The same decision as the hooks' (dispatcher::detect_repo_kind), so a repository in an agent's
# folder with no scope written is left out by its place, and the log says which of the two it was.
add_repo() {
    local real kind why
    real="$(cd "$1" 2>/dev/null && pwd -P)" || return 0
    case "${seen}" in *" ${real} "*) return 0 ;; esac
    seen="${seen}${real} "
    case "$(dirname "${real}")/" in
        */archive/*|*/_archive/*) left_out+=("$1 (archive)"); return 0 ;;
    esac
    kind="$(cd "$1" && dispatcher::detect_repo_kind)"
    why="guard.scope ${kind}"
    [ -n "$(git -C "$1" config --get guard.scope 2>/dev/null)" ] || why="${kind} by its place"
    case "${kind}" in
        corpus|exempt) left_out+=("$1 (${why})"); return 0 ;;
    esac
    repos+=("$1")
    repo_areas+=("$2")
}
if [ "${AREA_REPOS:-1}" != 0 ]; then
    while IFS=$'\t' read -r area repo; do
        if [ "${area}" = ARCHIVE ]; then left_out+=("${repo} (archive)"); else add_repo "${repo}" "${area}"; fi
    done < <(area_repos)
fi
# shellcheck disable=SC2086 — the glob is the point
for repo in ${REPOS_GLOB:-}; do add_repo "${repo}" -; done
if [ "${#repos[@]}" -eq 0 ]; then
    echo "error: no repository to audit: set REPOS_GLOB in ${CONF}, or define areas" >&2
    exit 2
fi

# The first Sunday of each month runs a full walk, as a belt-and-suspenders against anything the
# incremental filter missed; the other runs walk GitHub-side sources only from the last clean run.
run_started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
full_sweep=0
if [ "$(date +%d)" -le 7 ]; then
    full_sweep=1
fi

findings=0
summary=""
scratch=""

# scan_repo <index> <apply> — one repository, as the weekly audit scans it, into the output: its
# heading, what the scan printed, and `--- <repo>: clean ---` or `--- <repo>: FINDINGS ---`.
# Incremental GitHub scanning: a per-repo state file remembers the last successful sweep, and
# GitHub-side sources then only walk records created or updated since. With <apply> 1 (the weekly
# run) the state, the known record and --next-known are written; with 0 (--recheck) they are only
# read, and a record the settings ask to be made as of ACCEPT_BEFORE goes into a scratch folder.
# Returns 0 clean, 1 findings, 2 not a repository (nothing printed).
scan_repo() {
    local repo="${repos[$1]}" area="${repo_areas[$1]}" apply="$2"
    local state_file since_args=() sweep known known_note="" recorded="" record_to
    [ -d "${repo}" ] || return 2
    git -C "${repo}" rev-parse --git-dir >/dev/null 2>&1 || return 2

    state_file="${STATE_DIR}/audit-state/$(basename "${repo}").last"
    if [ "${full_sweep}" -eq 0 ] && [ -f "${state_file}" ]; then
        since_args=(--github-since "$(cat "${state_file}")")
    fi
    sweep="${since_args[1]:-full}"
    known="${KNOWN_DIR}/$(basename "${repo}").known"
    record_to="${known}"
    [ "${apply}" = 1 ] || record_to="${scratch}/$(basename "${repo}").known"
    [ -f "${known}" ] && recorded="$(sed -n 's/^since //p' "${known}" | head -1)"
    if [ -n "${ACCEPT_BEFORE:-}" ] && { [ -z "${recorded}" ] || [[ "${recorded}" < "${ACCEPT_BEFORE}" ]]; }; then
        since_args+=(--record-known "${record_to}" --as-of "${ACCEPT_BEFORE}")
        known_note=", known findings accepted before ${ACCEPT_BEFORE}"
    elif [ -f "${known}" ]; then
        since_args+=(--known "${known}")
        known_note=", known findings accepted"
    fi
    if [ "${apply}" = 1 ] && [ "${ACCEPT_REPORTED:-0}" = 1 ]; then
        since_args+=(--next-known "${known}")
    fi

    echo ""
    echo "--- ${repo} (${sweep}${known_note}, area ${area}) ---"
    if (cd "${repo}" && bash "${SCANNER}" ${since_args[@]+"${since_args[@]}"}) 2>&1; then
        echo "--- ${repo}: clean ---"
        [ "${apply}" = 1 ] && printf '%s' "${run_started}" > "${state_file}"
        return 0
    fi
    echo "--- ${repo}: FINDINGS ---"
    findings=$((findings + 1))
    summary="${summary}- ${repo}
"
    return 1
}

# repo_index <path> — the index in repos[] of the repository at that path (the same folder under
# another spelling included), empty when the audit does not cover it.
repo_index() {
    local want i
    want="$(cd "$1" 2>/dev/null && pwd -P)" || want="$1"
    for i in "${!repos[@]}"; do
        if [ "$(cd "${repos[$i]}" 2>/dev/null && pwd -P)" = "${want}" ]; then
            echo "${i}"
            return 0
        fi
    done
    return 1
}

if [ "${recheck}" = 1 ]; then
    source_lines="$(python3 "${GUARD_ROOT}/scripts/_internal/audit_recheck.py" "${STATE_DIR}")" || exit 2
    source_log="$(printf '%s\n' "${source_lines}" | head -1)"
    reported=()
    while IFS= read -r repo; do
        reported+=("${repo}")
    done < <(printf '%s\n' "${source_lines}" | tail -n +2)
    chosen=()
    gone=()
    if [ "${#recheck_named[@]}" -gt 0 ]; then
        for repo in "${recheck_named[@]}"; do
            index="$(repo_index "${repo}")" || { echo "error: ${repo} is not a repository of the weekly audit" >&2; exit 2; }
            chosen+=("${index}")
        done
    else
        for repo in ${reported[@]+"${reported[@]}"}; do
            if index="$(repo_index "${repo}")"; then chosen+=("${index}"); else gone+=("${repo}"); fi
        done
    fi
    scratch="$(mktemp -d -t weekly-recheck.XXXXXX)" || exit 2
    trap 'rm -rf "${scratch}"' EXIT
    stamp="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
    log="${STATE_DIR}/recheck-${stamp}.log"
    {
        echo "recheck of ${source_log} at ${run_started}"
        for repo in ${gone[@]+"${gone[@]}"}; do
            echo "left out: ${repo} (not audited now)"
        done
        for i in ${chosen[@]+"${chosen[@]}"}; do
            scan_repo "${i}" 0
        done
        echo ""
        echo "=== done: ${findings} repo(s) with findings ==="
    } >> "${log}" 2>&1
    echo "recheck written: ${log}"
    [ "${findings}" -eq 0 ] && exit 0
    exit 1
fi

mkdir -p "${STATE_DIR}/audit-state"
stamp="$(date +%Y-%m-%d)"
log="${STATE_DIR}/weekly-audit-${stamp}.log"

{
    echo "=== weekly anon audit: ${stamp} ($(date '+%H:%M:%S')) ==="
    for repo in ${left_out[@]+"${left_out[@]}"}; do
        echo "left out: ${repo}"
    done
    for i in "${!repos[@]}"; do
        scan_repo "${i}" 1
    done
    echo ""
    echo "=== done: ${findings} repo(s) with findings ==="
} >> "${log}" 2>&1

# The same walk names the repositories the guard does not check, for the startup screens.
bash "${GUARD_ROOT}/scripts/doctor.sh" --machine --save >/dev/null 2>&1 || true

if [ "${findings}" -eq 0 ]; then
    exit 0
fi

if [ -n "${MESSAGE_DIR:-}" ] && [ -d "${MESSAGE_DIR}" ]; then
    report="${MESSAGE_DIR}/${stamp}-weekly-anon-audit.md"
    cat > "${report}" <<REPORT
# Weekly anon audit: findings in ${findings} repo(s) (${stamp})

The scheduled deep audit found word-list matches in:

${summary}
Full log: ${log}

Next step: inspect the log, then clean up with the usual tools
(anon-fix for unpushed ranges, filter-repo + force-push for published
history, gh api for server-side records). Do not push from the
affected repos until resolved.

-- guard-dispatcher weekly audit
REPORT
    echo "report written: ${report}" >> "${log}"
fi

exit 1
