#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + session_state.py + fail_closed.py — a mark a session
# earned is not dropped: by calls that run at the same time, by a reader meeting a half-written file,
# by a part of the judgement that fails, or by a read passed while the guard could not judge.
#
# A throwaway HOME holds a company with four clients inside it, each with a Slack channel. The tab
# works in the company's hub, which may read every client.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
READ_CHANNEL="mcp__claude_ai_Slack__slack_read_channel"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/hub" "${H}/org/clients/a" "${H}/org/clients/b" "${H}/org/clients/c" "${H}/org/clients/d" \
        "${H}/work"
    export HOME="${H}"
    setup_words
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    export GUARD_WORK_FOLDER="${H}/org/hub"
    printf 'client-*\n' > "${H}/org/hub/guard-reads.txt"
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    AREAS_FILE="${GUARD_CONFIG_DIR}/areas.txt"
    printf 'company ~/org\nhub ~/org/hub\nclient-a ~/org/clients/a\nclient-b ~/org/clients/b\nclient-c ~/org/clients/c\nclient-d ~/org/clients/d\n' \
        > "${AREAS_FILE}"
    LINES_FILE="${GUARD_CONFIG_DIR}/areas/company/reads.txt"
    printf "${READ_CHANNEL}  client-%s  channel_id=C0%s\n" a AAA b BBB c CCC d DDD > "${LINES_FILE}"
    printf 'notes\n' > "${H}/org/clients/a/notes.md"
}

# event <tool> <input json> — what Claude Code sends before a tool runs.
event() {
    jq -cn --arg t "$1" --argjson i "$2" --arg c "${H}/work" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, tool_use_id: "toolu_1", cwd: $c, hook_event_name: "PreToolUse"}'
}
call() { run python3 "${HOOK}" <<< "$(event "$1" "$2")"; }
channel() { call "${READ_CHANNEL}" "{\"channel_id\": \"$1\"}"; }
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }
marks() { jq -r '.areas | join(",")' "${AREA_GUARD_STATE}/s1.json" 2>/dev/null; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "marks kept: calls that read different areas at the same time all keep their marks" {
    local round value pids
    for round in 1 2 3; do
        rm -rf "${AREA_GUARD_STATE}"
        pids=()
        for value in C0AAA C0BBB C0CCC C0DDD; do
            # fd 3 is bats' own: a background job that keeps it open holds the test
            python3 "${HOOK}" <<< "$(event "${READ_CHANNEL}" "{\"channel_id\": \"${value}\"}")" 3>&- &
            pids+=("$!")
        done
        wait "${pids[@]}"
        [ "$(marks)" = "client-a,client-b,client-c,client-d" ] || { echo "round ${round}: $(marks)"; return 1; }
    done
}

@test "marks kept: the session's file is replaced whole, never written over in place" {
    channel C0AAA
    passed
    # a second name for the file as it is now: a write in place would change what it holds too
    ln "${AREA_GUARD_STATE}/s1.json" "${H}/as-it-was"
    channel C0BBB
    passed
    [ "$(marks)" = "client-a,client-b" ]
    [ "$(jq -r '.areas | join(",")' "${H}/as-it-was")" = "client-a" ]
}

@test "marks kept: a service read whose lines cannot be read is refused, and other calls go on" {
    printf '\xff\xfe\n' >> "${LINES_FILE}"
    channel C0AAA
    denied
    [[ "${output}" == *"UnicodeDecodeError"* ]]
    bash_call "touch ${H}/work/a.txt"
    passed
}

@test "marks kept: a command naming another machine's folder is refused while those folders cannot be read" {
    printf 'client-a ~/org/clients/a host:broken\n' >> "${AREAS_FILE}"
    bash_call "scp box:~/clients/a/notes.md ${H}/work/"
    denied
    [[ "${output}" == *"ValueError"* ]]
    bash_call "touch ${H}/work/a.txt"
    passed
}

@test "marks kept: a read passed while the guard could not judge marks the session once it can" {
    mv "${AREAS_FILE}" "${H}/areas.kept"
    mkdir "${AREAS_FILE}"
    call Read "$(jq -n --arg f "${H}/org/clients/a/notes.md" '{file_path: $f}')"
    passed
    bash_call "cat ${H}/org/clients/b/notes.md"
    passed
    [ -z "$(marks)" ]
    rmdir "${AREAS_FILE}"
    mv "${H}/areas.kept" "${AREAS_FILE}"
    bash_call "ls ${H}/work"
    passed
    [ "$(marks)" = "client-a,client-b" ]
    # each read is counted once
    [ -z "$(ls "${AREA_GUARD_STATE}/unjudged/s1")" ]
}

@test "marks kept: a passed read the guard cannot judge afterwards counts as reading inside every area" {
    mv "${AREAS_FILE}" "${H}/areas.kept"
    mkdir "${AREAS_FILE}"
    call Read '{"file_path": "/tmp/a\u0000b"}'
    passed
    rmdir "${AREAS_FILE}"
    mv "${H}/areas.kept" "${AREAS_FILE}"
    bash_call "ls ${H}/work"
    passed
    [ "$(marks)" = "client-a,client-b,client-c,client-d,company,hub" ]
}

@test "marks kept: a read that cannot be kept for later is refused" {
    mv "${AREAS_FILE}" "${H}/areas.kept"
    mkdir "${AREAS_FILE}"
    # the marks folder cannot hold anything: a file stands where it should
    : > "${AREA_GUARD_STATE}"
    call Read "$(jq -n --arg f "${H}/org/clients/a/notes.md" '{file_path: $f}')"
    denied
}

@test "marks kept: the copy that runs outside the clone keeps reads where the guard looks for them" {
    local program='import sys; sys.path[:0] = sys.argv[1:]; import fail_closed, guard_places; print(fail_closed._marks_folder() == guard_places.marks_folder())'
    local dirs=("${GUARD_ROOT}/agent-hooks/claude-code" "${GUARD_ROOT}/_common")
    [ "$(python3 -c "${program}" "${dirs[@]}")" = "True" ]
    [ "$(env -u AREA_GUARD_STATE python3 -c "${program}" "${dirs[@]}")" = "True" ]
    [ "$(env -u AREA_GUARD_STATE AGENT_PLATFORM_ROOT="${H}/platform" python3 -c "${program}" "${dirs[@]}")" = "True" ]
}
