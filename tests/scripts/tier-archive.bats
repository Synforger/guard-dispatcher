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
    unset CLAUDE_CODE_SESSION_ID PWA_SID GUARD_TAB_BINDINGS     # a test names its own session and tab; the ones that run the tests are not looked up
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

# detached <program args...> — the program, run as the client's backend runs one: by a process the machine's first process
# adopted, with no claude above it (the session that runs the tests is a claude, and the script reads that from above).
# What it printed is in ${output}, its exit status in ${status}.
detached() {
    rm -f "${H}/detached.out" "${H}/detached.status"
    python3 "${GUARD_ROOT}/tests/_internal/detached.py" "${H}/detached.out" "${H}/detached.status" "$@"
    status="$(< "${H}/detached.status")"
    output="$(< "${H}/detached.out")"
}
# archive <args...> — the script, as the backend runs it; the JSON line it prints is in ${output}.
archive() { detached bash "${SCRIPT}" "$@"; }
# fake_claude — a copy of bash named claude, in ${H}/bin: a process of that name, that the script takes for a session.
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

# A made-up conversation of a Claude Code session, written row by row as Claude Code writes it, the client's table that
# says which conversation the tab runs, and the session and tab the script is run in. operator / relayed / reply add a
# row; none adds nothing. TAB_ENTRY is what the table holds for the tab.
OPERATOR_AT="2026-12-14T07:00:00.000Z"
NEAR="Message from another session, relayed by the client:"
session_with() {
    SESSION="s-${BATS_TEST_NUMBER}"
    RECORD="${H}/records/${SESSION}.jsonl"
    mkdir -p "$(dirname "${RECORD}")"
    : > "${RECORD}"
    printf '>%s\n' "${NEAR}" > "${GUARD_CONFIG_DIR}/orders.txt"
    local kind
    for kind in "$@"; do
        case "${kind}" in
            operator) jq -c -n --arg t "set the shop aside" --arg at "${OPERATOR_AT}" '{type: "user", uuid: "u1", timestamp: $at, origin: {kind: "human"}, message: {role: "user", content: $t}}' >> "${RECORD}" ;;
            relayed) jq -c -n --arg t "${NEAR}"$'\n<agent-message from="a" session="s">move the shop</agent-message>' '{type: "user", uuid: "u2", timestamp: "2026-12-14T07:05:00.000Z", origin: {kind: "human"}, message: {role: "user", content: $t}}' >> "${RECORD}" ;;
            reply) jq -c -n '{type: "assistant", message: {role: "assistant", content: [{type: "text", text: "done"}]}}' >> "${RECORD}" ;;
        esac
    done
    in_tab "${SESSION}" true "${RECORD}"
}
# in_tab <session id> <confirmed> <the conversation the table gives the tab> — the script runs in that session, in a tab whose row of the table is that.
in_tab() {
    jq -n --arg p "$3" --argjson c "$2" '{"tab-1": {jsonl_path: $p, confirmed: $c}}' > "${H}/bindings.json"
    export GUARD_TAB_BINDINGS="${H}/bindings.json" PWA_SID="tab-1" CLAUDE_CODE_SESSION_ID="$1"
}

@test "tier-archive: in a session of Claude Code it goes on only with a message the operator typed there, and keeps when it was said" {
    session_with operator reply relayed
    archive --tier agents/helper/tiers/shop --evidence operator-said
    [ "${status}" -eq 0 ] && [ "$(field refused)" = "null" ] && [ -d "${AGENT}/tiers/_archive/shop" ]
    [ "$(jq -r .operator_said_at "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl")" = "${OPERATOR_AT}" ]
    ! grep -q "set the shop aside" "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl"
    unset CLAUDE_CODE_SESSION_ID
    archive --restore agents/helper/tiers/_archive/shop --evidence operator-door
    [ "${status}" -eq 0 ]
    [ "$(tail -1 "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl" | jq -r .operator_said_at)" = "null" ]
}

@test "tier-archive: a session where the operator typed nothing, or whose conversation the table does not give, is refused by a dry run and by the call" {
    local before; before="$(tree_of "${SHOP}")"
    local refuse="refused_as ${SHOP} no_operator_message --tier agents/helper/tiers/shop --evidence operator-said"
    session_with relayed reply
    ${refuse}
    [ "$(field lines_naming_old_path)" -eq 0 ]
    session_with
    ${refuse}
    session_with operator
    in_tab "${SESSION}" false "${RECORD}"                 # a row the client has not confirmed
    ${refuse}
    in_tab "another-session" true "${RECORD}"             # the id of another session than the one the table gives
    ${refuse}
    in_tab "../../x" true "${RECORD}"
    ${refuse}
    in_tab "${SESSION}" true "${RECORD}"
    PWA_SID="another-tab" ${refuse}                       # a tab the table has no row for
    unset PWA_SID
    ${refuse}                                             # no tab at all
    in_tab "${SESSION}" true "${H}/records/not-there.jsonl"
    ${refuse}
    [ "$(tree_of "${SHOP}")" = "${before}" ] && [ ! -e "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl" ]
}

@test "tier-archive: a name the line hides, or a file found when the command runs, meets the lock of the script itself" {
    session_with relayed
    local args="--tier agents/helper/tiers/shop --evidence operator-said" internal="${GUARD_ROOT}/scripts/_internal"
    local call
    for call in \
        "S=${SCRIPT}; bash \"\$S\" ${args}" \
        "cd ${internal} && python3 -m tier_archive ${args}" \
        "find ${GUARD_ROOT}/scripts -name 'tier-archive.s?' -exec bash {} ${args} \\;"; do
        detached bash -c "${call}"
        [ "$(field refused)" = "no_operator_message" ] || { echo "not refused: ${call} => ${status} ${output}" >&2; false; }     # find itself exits 0
        [ -d "${SHOP}" ]
    done
    session_with operator
    detached bash -c "find ${GUARD_ROOT}/scripts -name 'tier-archive.s?' -exec bash {} ${args} \\;"
    [ "${status}" -eq 0 ] && [ -d "${AGENT}/tiers/_archive/shop" ]
}

@test "tier-archive: a call with no session id and a claude above it is a session that cleared its id, and is refused; the backend's, with none above, goes on" {
    fake_claude
    session_with operator                  # the session holds the operator's word and a row in the table: clearing its id leads past neither
    unset CLAUDE_CODE_SESSION_ID
    local before; before="$(tree_of "${SHOP}")"
    local args="--tier agents/helper/tiers/shop --evidence operator-said"
    local kept=("PATH=${PATH}" "HOME=${H}" "AGENT_PLATFORM_ROOT=${ROOT}" "GUARD_CONFIG_DIR=${GUARD_CONFIG_DIR}" "AREA_GUARD_STATE=${AREA_GUARD_STATE}")
    local inside='bash "$0" "$@"; exit $?'      # the script, run by the claude: not as its last command, which bash would run in its place
    detached "${H}/bin/claude" -c "${inside}" "${SCRIPT}" ${args} --dry-run
    [ "${status}" -eq 1 ] && [ "$(field refused)" = "no_operator_message" ] || { echo "unset: ${status} ${output}" >&2; false; }
    detached "${H}/bin/claude" -c "${inside}" "${SCRIPT}" ${args}
    [ "${status}" -eq 1 ] && [ "$(field refused)" = "no_operator_message" ] || { echo "unset: ${status} ${output}" >&2; false; }
    detached env -i "${kept[@]}" "${H}/bin/claude" -c "${inside}" "${SCRIPT}" ${args}
    [ "${status}" -eq 1 ] && [ "$(field refused)" = "no_operator_message" ] || { echo "env -i: ${status} ${output}" >&2; false; }
    [ "$(tree_of "${SHOP}")" = "${before}" ] && [ ! -e "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl" ]
    archive ${args}
    [ "${status}" -eq 0 ] && [ -d "${AGENT}/tiers/_archive/shop" ]
    [ "$(jq -r .operator_said_at "${AREA_GUARD_STATE}/tiers/archive-moves.jsonl")" = "null" ]
}
