#!/usr/bin/env bats
# agent-hooks/claude-code/areas_record.py — a boundary that goes away is not no boundary.
#
# A throwaway HOME under a platform root holds an area `org` and, kept in the area's own settings,
# an area `inner` inside it. Each form takes one file or folder of those settings away.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    export HOME="${H}"
    export GIT_CEILING_DIRECTORIES="${H%/*}"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_CONFIG_DIR GUARD_WORK_FOLDER GUARD_TAB_BINDINGS PWA_SID
    CONFIG="${AGENT_PLATFORM_ROOT}/config/guard"
    BOUNDS="${CONFIG}/boundaries"
    SECRET="${H}/org/inner/f.txt"
    WORK="${H}/work"
    mkdir -p "${H}/org/inner" "${H}/org/other" "${WORK}"
    echo text > "${SECRET}"
    echo text > "${WORK}/f.txt"
    T="${H}/.claude/projects/work/s1.jsonl"
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
    PROMPT=0
    settings
}

# settings — the settings as they stand before a form breaks them.
settings() {
    chmod -R u+rwX "${BATS_TEST_TMPDIR}" 2>/dev/null || true
    rm -rf "${AGENT_PLATFORM_ROOT}" "${AREA_GUARD_STATE}"
    mkdir -p "${BOUNDS}/areas/org" "${CONFIG}/entry" "${CONFIG}/exit"
    printf 'org %s/org\n' "${H}" > "${BOUNDS}/areas.txt"
    printf 'inner %s/org/inner\n' "${H}" > "${BOUNDS}/areas/org/areas.txt"
    echo '送信して' > "${CONFIG}/exit/orders.txt"
}

teardown() { chmod -R u+rwX "${BATS_TEST_TMPDIR}" 2>/dev/null || true; record_test_duration; }

# call <tool> <input as JSON> [session] — run the hook on one call, from the work folder.
call() {
    local event
    event="$(jq -cn --arg tool "$1" --argjson input "$2" --arg cwd "${WORK}" --arg session "${3:-s1}" \
        --arg transcript "${T}" --arg prompt "p${PROMPT}" \
        '{session_id: $session, tool_name: $tool, tool_input: $input, cwd: $cwd, hook_event_name: "PreToolUse",
          transcript_path: $transcript, prompt_id: $prompt, tool_use_id: "toolu_1"}')"
    run python3 -B "${HOOK}" <<< "${event}"
}
reads() { call Read "$(jq -cn --arg f "$1" '{file_path: $f}')" "${2:-s1}"; }
writes() { call Write "$(jq -cn --arg f "$1" '{file_path: $f, content: "x"}')"; }
bashes() { call Bash "$(jq -cn --arg c "$1" '{command: $c}')"; }
forget() { rm -rf "${AREA_GUARD_STATE}"/s*.json; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

# once — the guard reads the areas while they are whole.
once() { writes "${WORK}/a.txt"; passed; }
# holds <what was broken> — a change is refused, a read under a root read before is refused, and
# one outside passes.
holds() {
    writes "${WORK}/a.txt"; denied || { echo "$1: the write passed: ${output}"; return 1; }
    reads "${SECRET}"; denied || { echo "$1: the read inside passed: ${output}"; return 1; }
    reads "${WORK}/f.txt"; passed || { echo "$1: the read outside was refused: ${output}"; return 1; }
}

# break_<how> <path>
break_file() { rm -rf "$1"; echo x > "$1"; }
break_folder() { rm -rf "$1"; mkdir "$1"; }
break_closed() { chmod 000 "$1"; }
break_loop() { rm -rf "$1"; ln -s "$1" "$1"; }
break_nowhere() { rm -rf "$1"; ln -s "$1.nowhere" "$1"; }
break_fifo() { rm -rf "$1"; mkfifo "$1"; }
break_gone() { rm -rf "$1"; }

@test "areas-record: whole areas judge as before, and what was read is kept beside the marks" {
    once
    reads "${SECRET}"; passed
    [ "$(jq -c . "${AREA_GUARD_STATE}/s1.json")" = '{"areas":["inner"],"tabs":{}}' ]
    run jq -r --arg key "${CONFIG}" '.[$key] | (.own | join(",")), (.roots | map(.[0]) | join(","))' \
        "${AREA_GUARD_STATE}/areas-read.json"
    [ "${output}" = "$(printf 'org\ninner,org')" ]
}

@test "areas-record: the settings folders there and unreadable, or gone after they were read, hold" {
    local part how
    for part in "${CONFIG}" "${BOUNDS}"; do
        for how in file closed loop nowhere fifo folder gone; do
            settings; once
            "break_${how}" "${part}"
            holds "${part##*/} ${how}"
        done
    done
}

@test "areas-record: the machine's areas.txt gone or no plain file after it was read holds" {
    local how
    for how in gone closed loop nowhere fifo folder; do
        settings; once
        "break_${how}" "${BOUNDS}/areas.txt"
        holds "areas.txt ${how}"
    done
}

@test "areas-record: an area's own areas.txt, or a folder above it, gone after it was read holds" {
    local part how
    for part in areas areas/org areas/org/areas.txt; do
        for how in file closed loop nowhere fifo gone; do
            [ "${part} ${how}" = "areas/org/areas.txt file" ] && continue
            settings; once
            "break_${how}" "${BOUNDS}/${part}"
            holds "${part} ${how}"
        done
    done
    settings; once
    break_folder "${BOUNDS}/areas"
    holds "areas swapped"
}

@test "areas-record: with no record, what is there and unreadable still refuses what changes something" {
    local part how
    for part in "${CONFIG}" "${BOUNDS}"; do
        for how in file closed loop nowhere fifo; do
            settings
            "break_${how}" "${part}"
            writes "${WORK}/a.txt"; denied || { echo "${part##*/} ${how}: ${output}"; return 1; }
            # nothing was read before, so what only reads passes as before
            reads "${SECRET}"; passed || { echo "${part##*/} ${how} read: ${output}"; return 1; }
        done
    done
    for part in areas areas/org/areas.txt; do
        for how in closed loop nowhere; do
            settings
            "break_${how}" "${BOUNDS}/${part}"
            writes "${WORK}/a.txt"; denied || { echo "${part} ${how}: ${output}"; return 1; }
        done
    done
}

@test "areas-record: with no record, nothing at a name is no area, and nothing is written" {
    rm -rf "${AGENT_PLATFORM_ROOT}"
    writes "${WORK}/a.txt"; passed
    reads "${SECRET}"; passed
    [ ! -e "${AREA_GUARD_STATE}/areas-read.json" ]
    mkdir -p "${BOUNDS}"
    writes "${WORK}/a.txt"; passed
    [ ! -e "${AREA_GUARD_STATE}/areas-read.json" ]
}

@test "areas-record: a record that cannot be read leaves the judgement as it was" {
    once
    echo '{' > "${AREA_GUARD_STATE}/areas-read.json"
    break_gone "${BOUNDS}/areas.txt"
    writes "${WORK}/a.txt"; passed
}

@test "areas-record: every way of reading under a root read before is refused, and no area is named" {
    once
    break_gone "${BOUNDS}/areas/org/areas.txt"
    local command
    for command in "cat ${SECRET}" "ls ${H}/org" "cd ${H}/org/inner && cat f.txt" "grep -r text ${H}" \
                   "rg text ${H}" "cat ~/org/inner/f.txt" "cat ${H}/or*/inner/f.txt" \
                   "git -C ${H}/org/inner log"; do
        bashes "${command}"; denied || { echo "passed: ${command}"; return 1; }
        [[ "${output}" != *inner* ]] || { echo "named: ${output}"; return 1; }
    done
    call Grep "$(jq -cn --arg p "${H}" '{pattern: "text", path: $p}')"; denied
    call Grep "$(jq -cn --arg p "${H}/org/inner" '{pattern: "text", path: $p}')"; denied
    call Glob "$(jq -cn --arg p "${H}/org/inner/*" '{pattern: $p}')"; denied
    call LS "$(jq -cn --arg p "${H}/org" '{path: $p}')"; denied
    for command in "cat ${WORK}/f.txt" "ls ${WORK}" "git status"; do
        bashes "${command}"; passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ]
}

@test "areas-record: an areas.txt is still read and mended while the areas cannot be read" {
    once
    printf '*\n' > "${CONFIG}/entry/agent-writes.txt"
    # a root over the settings themselves does not keep them from being read to be mended
    printf 'org %s\n' "${H}" > "${BOUNDS}/areas.txt"; forget; once
    break_gone "${BOUNDS}/areas/org/areas.txt"
    reads "${BOUNDS}/areas.txt"; passed
    reads "${BOUNDS}/areas/org/areas.txt"; passed
    reads "${BOUNDS}/areas/org/destinations.txt"; denied
    printf 'org %s/org\n' "${H}" > "${BOUNDS}/areas.txt"
    writes "${BOUNDS}/areas/org/areas.txt"; passed
    printf 'inner %s/org/inner\n' "${H}" > "${BOUNDS}/areas/org/areas.txt"
    forget; once
}

@test "areas-record: an agent runs areas-record only on the operator's yes, broken or whole" {
    local command="python3 ${HOOK} areas-record"
    once
    said "tidy the settings"
    bashes "${command}"; denied
    [[ "${output}" == *"areas-record"* ]]
    bashes "cd ${WORK} && ${command}"; denied
    printf 'python3 %s areas-record\n' "${HOOK}" > "${WORK}/s.sh"
    bashes "bash ${WORK}/s.sh"; denied
    break_gone "${BOUNDS}/areas/org/areas.txt"
    bashes "${command}"; denied
    replied "$(printf 'May I run this?\n\n```guard\ntool: Bash\ncommand:\n%s\n```\n' "${command}")"
    said "はい"
    # the yes is for that command alone, run by this guard
    bashes "${command}; touch ${WORK}/a.txt"; denied
    bashes "python3 ${WORK}/area-guard.py areas-record"; denied
    bashes "${command}"; passed || { echo "${output}"; return 1; }
    run python3 -B "${HOOK}" areas-record
    [ "${status}" -eq 0 ]
    writes "${WORK}/a.txt"; passed
    reads "${SECRET}"; passed
}

@test "areas-record: the command keeps what is there, and refuses while it cannot be read" {
    once
    break_fifo "${BOUNDS}/areas.txt"
    run python3 -B "${HOOK}" areas-record
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"cannot be read"* ]]
    break_gone "${BOUNDS}/areas.txt"
    run python3 -B "${HOOK}" areas-record
    [ "${status}" -eq 0 ]
    writes "${WORK}/a.txt"; passed
}

@test "areas-record: doctor's line says what holds and the command, and nothing while all is there" {
    local record="${GUARD_ROOT}/agent-hooks/claude-code/areas_record.py"
    once
    run python3 -B "${record}" "${HOOK}"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    break_gone "${BOUNDS}/areas/org/areas.txt"
    run python3 -B "${record}" "${HOOK}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"python3 ${HOOK} areas-record" ]]
    [[ "${output}" != *inner* ]]
}
