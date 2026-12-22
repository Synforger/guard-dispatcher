#!/usr/bin/env bats
# scripts/tier-archive.sh — a tier is set aside in the `_archive/` of its folder of tiers, and brought back, by a
# rename that changes nothing inside it; every reason to refuse is told by a dry run as well, which moves nothing.
#
# A throwaway platform root holds an agent with a company tier (a repository of its own, a team's tier inside it
# with a repository nested in that), a shop's tier, and the machine's boundary settings that name the company.

load ../_internal/helpers

SCRIPT="${GUARD_ROOT}/scripts/tier-archive.sh"

setup() {
    # the fake claude a test starts; never the session's own (Claude Code hands every tool call CLAUDE_PID, the pid of its claude)
    FAKE_CLAUDE_PID=""
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    ROOT="${H}/platform"
    AGENT="${ROOT}/agents/helper"
    CO="${AGENT}/tiers/co"
    LAB="${CO}/tiers/lab"
    SHOP="${AGENT}/tiers/shop"
    export HOME="${H}"
    export AGENT_PLATFORM_ROOT="${ROOT}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export AREA_GUARD_STATE="${H}/state"
    export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
    mkdir -p "${LAB}/repo" "${SHOP}" "${GUARD_CONFIG_DIR}/areas/co" "${H}/bin"
    printf 'co ~/field/co\n' > "${CO}/boundary.txt"
    printf 'lab\n' > "${LAB}/boundary.txt"
    printf 'shop\n' > "${SHOP}/boundary.txt"
    printf 'notes\n' > "${CO}/notes.md"
    printf 'seed\n' > "${LAB}/repo/seed.md"
    # the company's repository leaves the nested one to itself, as a checkout of a repository inside another does
    git init -q "${CO}"
    printf 'tiers/lab/repo/\n' >> "${CO}/.git/info/exclude"
    git init -q "${LAB}/repo"
    local repo
    for repo in "${CO}" "${LAB}/repo"; do
        git -C "${repo}" add -A
        git -C "${repo}" commit -q -m seed
    done
    printf 'co %s\nshop %s\n_carries co lab\n' "${CO}" "${SHOP}" > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'lab %s\nmore ~/platform/agents/helper/tiers/co/tiers/lab\n' "${LAB}" > "${GUARD_CONFIG_DIR}/areas/co/areas.txt"
    printf 'co-two %s-two\n' "${CO}" > "${GUARD_CONFIG_DIR}/areas/co/destinations.txt"
}

teardown() {
    [ -z "${FAKE_CLAUDE_PID}" ] || kill "${FAKE_CLAUDE_PID}" 2>/dev/null || true
    record_test_duration
}

# archive <args...> — the script; its exit status is in ${status} and the JSON line it prints in ${output}.
archive() { run bash "${SCRIPT}" "$@"; }
# fake_claude — a copy of bash named claude, in ${H}/bin: a process of that name, that the script counts as a session working in a tier.
fake_claude() {
    cp "$(command -v bash)" "${H}/bin/claude"
    codesign --force --sign - "${H}/bin/claude" 2> /dev/null || true     # a copy of a system program is killed on macOS until it is signed again
}
field() { jq -r ".$1" <<< "${output}"; }
# tree_of <folder> — every file's path, mode and content hash, to compare a folder before and after.
tree_of() { (cd "$1" && find . -type f -print0 | sort -z | xargs -0 shasum | sed 's/  / /'; find . -type d | sort); }

@test "tier-archive: a tier is renamed into _archive/ of its folder of tiers, whole, and its boundary lines are counted" {
    local before; before="$(tree_of "${CO}")"
    archive --tier agents/helper/tiers/co --evidence operator-said
    [ "${status}" -eq 0 ]
    [ "$(field from)" = "agents/helper/tiers/co" ]
    [ "$(field to)" = "agents/helper/tiers/_archive/co" ]
    [ "$(field refused)" = "null" ]
    [ "$(field stops_first)" -eq 0 ]
    [ "$(field lines_naming_old_path)" -eq 3 ]       # areas.txt, and areas/co/areas.txt twice (written out, and from ~); co-two is another folder
    [ ! -e "${CO}" ]
    [ "$(tree_of "${AGENT}/tiers/_archive/co")" = "${before}" ]
    [ -d "${AGENT}/tiers/_archive/co/.git" ]
    [ -f "${AGENT}/tiers/_archive/co/tiers/lab/boundary.txt" ]
    [ -d "${SHOP}" ]
}

@test "tier-archive: --restore brings it back as it was, and a dry run moves nothing and says the same" {
    local before; before="$(tree_of "${CO}")"
    archive --tier agents/helper/tiers/co --evidence operator-door --dry-run
    local said="${output}"
    [ "${status}" -eq 0 ] && [ -d "${CO}" ] && [ ! -e "${AGENT}/tiers/_archive" ]
    archive --tier agents/helper/tiers/co --evidence operator-door
    [ "${output}" = "${said}" ]
    archive --restore agents/helper/tiers/_archive/co --evidence operator-door --dry-run
    [ "$(field to)" = "agents/helper/tiers/co" ] && [ -d "${AGENT}/tiers/_archive/co" ] && [ ! -e "${CO}" ]
    archive --restore agents/helper/tiers/_archive/co --evidence operator-door
    [ "${status}" -eq 0 ] && [ "$(field refused)" = "null" ] && [ "$(field lines_naming_old_path)" -eq 0 ]
    [ "$(tree_of "${CO}")" = "${before}" ]
}

@test "tier-archive: a tier inside another goes to the _archive/ of the outer one's folder of tiers" {
    archive --tier agents/helper/tiers/co/tiers/lab --evidence operator-said
    [ "${status}" -eq 0 ]
    [ "$(field to)" = "agents/helper/tiers/co/tiers/_archive/lab" ]
    [ -f "${CO}/tiers/_archive/lab/boundary.txt" ] && [ ! -e "${LAB}" ]
}

@test "tier-archive: each move is recorded with its evidence beside the guard's marks, a dry run is not" {
    archive --tier agents/helper/tiers/shop --evidence operator-said --dry-run
    [ ! -e "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl" ]
    archive --tier agents/helper/tiers/shop --evidence operator-door
    archive --restore agents/helper/tiers/_archive/shop --evidence operator-said
    [ "$(wc -l < "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl")" -eq 2 ]
    [ "$(jq -r '[.evidence, .restored] | @tsv' "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl" | paste -sd, -)" = $'operator-door\tfalse,operator-said\ttrue' ]
}

# refused <path> <reason> — the call is refused with that reason, by the dry run and by the real call alike, and the folder stays.
refused_as() {
    local folder="$1" reason="$2"; shift 2
    local before; before="$(tree_of "${folder}")"
    archive "$@" --dry-run
    [ "${status}" -eq 1 ] && [[ "$(field refused)" == *"${reason}"* ]] || { echo "dry run: ${status} ${output}" >&2; return 1; }
    local said="${output}"
    archive "$@"
    [ "${status}" -eq 1 ] && [ "${output}" = "${said}" ] || { echo "real: ${status} ${output}" >&2; return 1; }
    [ "$(tree_of "${folder}")" = "${before}" ]
}

@test "tier-archive: what is not a tier of an agent is refused" {
    mkdir -p "${AGENT}/notes" "${AGENT}/tiers/_template-tier" "${AGENT}/tiers/.hidden"
    refused_as "${AGENT}/notes" "is not a tier" --tier agents/helper/notes --evidence operator-said
    refused_as "${AGENT}" "is not a tier" --tier agents/helper --evidence operator-said
    refused_as "${AGENT}/tiers" "is not a tier" --tier agents/helper/tiers --evidence operator-said
    refused_as "${AGENT}/tiers" "is not a tier" --tier "${CO}" --evidence operator-said
    refused_as "${AGENT}/tiers" "is not a tier" --tier agents/helper/tiers/../notes --evidence operator-said
    refused_as "${AGENT}/tiers/_template-tier" "is no tier" --tier agents/helper/tiers/_template-tier --evidence operator-said
    refused_as "${AGENT}/tiers/.hidden" "is no tier" --tier agents/helper/tiers/.hidden --evidence operator-said
    refused_as "${AGENT}/tiers" "is not a tier" --tier agents/helper/tiers/_archive/x --evidence operator-said
}

@test "tier-archive: a folder that is not there, a link, and a destination already taken are refused" {
    refused_as "${AGENT}/tiers" "not a folder of this platform" --tier agents/helper/tiers/nothing --evidence operator-said
    ln -s "${SHOP}" "${AGENT}/tiers/linked"
    refused_as "${AGENT}/tiers" "not a folder of this platform" --tier agents/helper/tiers/linked --evidence operator-said
    mkdir -p "${AGENT}/tiers/_archive/shop"
    refused_as "${SHOP}" "already there" --tier agents/helper/tiers/shop --evidence operator-said
    refused_as "${AGENT}/tiers/_archive/shop" "already there" --restore agents/helper/tiers/_archive/shop --evidence operator-said
    refused_as "${AGENT}/tiers" "is not a tier set aside" --restore agents/helper/tiers/shop --evidence operator-said
}

@test "tier-archive: a word of evidence that is neither operator-door nor operator-said is refused, and none is a usage error" {
    refused_as "${SHOP}" "evidence must be" --tier agents/helper/tiers/shop --evidence agent-said
    refused_as "${SHOP}" "evidence must be" --tier agents/helper/tiers/shop --evidence ""
    archive --tier agents/helper/tiers/shop
    [ "${status}" -eq 2 ] && [ -d "${SHOP}" ]
    archive --evidence operator-said
    [ "${status}" -eq 2 ]
}

@test "tier-archive: a repository in the tier with a change not committed, or a commit its upstream lacks, is refused" {
    printf 'new\n' > "${CO}/new.md"
    refused_as "${CO}" "has changes that are not committed" --tier agents/helper/tiers/co --evidence operator-said
    git -C "${CO}" add new.md
    git -C "${CO}" commit -q -m new
    printf 'edit\n' >> "${LAB}/repo/file.md"
    refused_as "${CO}" "repo has changes that are not committed" --tier agents/helper/tiers/co --evidence operator-said
    git -C "${LAB}/repo" add file.md
    git -C "${LAB}/repo" commit -q -m file
    archive --tier agents/helper/tiers/co --evidence operator-said --dry-run     # no upstream: nothing to be ahead of
    [ "${status}" -eq 0 ]
    git init -q --bare "${H}/remote.git"
    git -C "${CO}" remote add origin "${H}/remote.git"
    git -C "${CO}" push -q -u origin HEAD
    archive --tier agents/helper/tiers/co --evidence operator-said --dry-run
    [ "${status}" -eq 0 ]
    printf 'ahead\n' > "${CO}/ahead.md"
    git -C "${CO}" add ahead.md
    git -C "${CO}" commit -q -m ahead
    refused_as "${CO}" "has commits its upstream does not" --tier agents/helper/tiers/co --evidence operator-said
}

@test "tier-archive: a session working in the tier, or below it, is counted by a dry run and refuses the real move, and one working elsewhere does not" {
    # A copy of bash named claude, waiting on a pipe that is never written: a process of that name, with no child, that stays.
    # (Not a copy of sleep: where coreutils is one program that tells what it is by its name, a copy named claude runs nothing.)
    fake_claude
    mkfifo "${H}/pipe"
    mkdir -p "${SHOP}/pages"
    (cd "${SHOP}/pages" && exec "${H}/bin/claude" -c 'exec 3<> "$0"; read -t 120 -u 3 _' "${H}/pipe" > /dev/null 2>&1 3>&-) &
    FAKE_CLAUDE_PID=$!
    # The script says when it sees the session: it is what the test is about, on whichever program lists the processes.
    local waited=0
    until archive --tier agents/helper/tiers/shop --evidence operator-said --dry-run && [ "$(field stops_first)" -ge 1 ] 2> /dev/null; do
        waited=$((waited + 1))
        [ "${waited}" -lt 50 ] || { echo "the claude did not start, or is not seen: ${output}; $(ps -p "${FAKE_CLAUDE_PID}" -o pid=,comm= 2>&1)" >&2; false; }
        sleep 0.1
    done
    local before; before="$(tree_of "${SHOP}")"
    archive --tier agents/helper/tiers/shop --evidence operator-said --dry-run
    [ "${status}" -eq 0 ] && [ "$(field refused)" = "null" ] && [ "$(field stops_first)" -eq 1 ]
    archive --tier agents/helper/tiers/shop --evidence operator-said
    [ "${status}" -eq 1 ] && [ "$(field refused)" = "running_claude" ] && [ "$(field stops_first)" -eq 1 ]
    [ "$(tree_of "${SHOP}")" = "${before}" ]
    archive --tier agents/helper/tiers/co --evidence operator-said --dry-run
    [ "${status}" -eq 0 ] && [ "$(field stops_first)" -eq 0 ]
}

# A session of Claude Code is no different from the backend to the script: it names the session and the tab it runs in, the
# client's table gives the tab a conversation in which the operator has typed nothing, and a claude stands above the call.
@test "tier-archive: a session where the operator has typed nothing sets a tier aside and brings it back, as the backend does" {
    fake_claude
    local record="${H}/records/s1.jsonl"
    mkdir -p "$(dirname "${record}")"
    jq -c -n '{type: "assistant", message: {role: "assistant", content: [{type: "text", text: "done"}]}}' > "${record}"
    jq -n --arg p "${record}" '{"tab-1": {jsonl_path: $p, confirmed: true}}' > "${H}/bindings.json"
    export GUARD_TAB_BINDINGS="${H}/bindings.json" PWA_SID="tab-1" CLAUDE_CODE_SESSION_ID="s1"
    local inside='bash "$0" "$@"; exit $?'      # the script, run by the claude: not as its last command, which bash would run in its place
    run "${H}/bin/claude" -c "${inside}" "${SCRIPT}" --tier agents/helper/tiers/shop --evidence operator-said
    [ "${status}" -eq 0 ]
    [ "$(field refused)" = "null" ]
    [ -d "${AGENT}/tiers/_archive/shop" ]
    [ ! -e "${SHOP}" ]
    unset PWA_SID CLAUDE_CODE_SESSION_ID GUARD_TAB_BINDINGS     # a session that cleared its names is no different
    run "${H}/bin/claude" -c "${inside}" "${SCRIPT}" --restore agents/helper/tiers/_archive/shop --evidence operator-said
    [ "${status}" -eq 0 ]
    [ "$(field refused)" = "null" ]
    [ -d "${SHOP}" ]
    [ "$(wc -l < "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl")" -eq 2 ]
    ! grep -q operator_said_at "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl"
}
