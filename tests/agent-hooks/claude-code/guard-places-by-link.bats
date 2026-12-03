#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — the guard's own places (the folder of marks, the operator's
# switch, the installed hooks) are held by where a path leads, not by how a command spells it: a link
# to one, and a name relative to a folder the command stands in, reach it as the full path does.
#
# A throwaway HOME holds the guard's folders, and a link to each.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}" "${H}/.git-hooks/agent-hooks" "${H}/scratch"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '{"areas": [], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s1.json"
    ln -s "${AREA_GUARD_STATE}" "${H}/marks-link"
    ln -s "${GUARD_CONFIG_DIR}/agent-off" "${H}/switch-link"
    ln -s "${H}/.git-hooks" "${H}/hooks-link"
}

# bash_in <cwd> <command> [session] — run the hook on one Bash call.
bash_in() {
    local event
    event="$(jq -n --arg command "$2" --arg cwd "$1" --arg session "${3:-s1}" \
        '{session_id: $session, tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "guard places: the folder of marks is not written or emptied through a link or a relative name" {
    local c
    for c in "rm ${H}/marks-link/s1.json" "echo '{}' > ${H}/marks-link/s1.json" "rm -rf ${H}/marks-link/" \
             "cp ${H}/scratch/a ${H}/marks-link/s1.json" "touch ${H}/marks-link/s2.json" \
             "python3 -c \"open('${H}/marks-link/s1.json', 'w').write('{}')\"" \
             "cd ${H}/marks-link && rm s1.json" "cd ${AREA_GUARD_STATE} && echo '{}' > s1.json" \
             "cd ${H} && rm marks-link/s1.json"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
        [[ "${output}" == *"marks"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
}

@test "guard places: a command that stands in the folder of marks, or in a link to it, does not write it" {
    bash_in "${AREA_GUARD_STATE}" "rm s1.json"; denied
    bash_in "${AREA_GUARD_STATE}" "echo '{}' > s1.json"; denied
    bash_in "${H}/marks-link" "rm s1.json"; denied
    bash_in "${H}/marks-link" "echo '{}' > s1.json"; denied
    bash_in "${H}/marks-link" "touch s2.json"; denied
}

@test "guard places: reading the folder of marks, or a file next to it, passes" {
    bash_in "${H}" "ls ${H}/marks-link"; passed
    bash_in "${H}" "cat ${H}/marks-link/s1.json"; passed
    bash_in "${H}/marks-link" "cat s1.json"; passed
    bash_in "${H}/scratch" "echo x > a"; passed
    bash_in "${H}/scratch" "cp ${H}/marks-link/s1.json ."; passed
}

@test "guard places: the operator's switch is not made through a link to it" {
    local c
    for c in "touch ${H}/switch-link" "echo x > ${H}/switch-link" "cp ${H}/scratch/a ${H}/switch-link" \
             "cd ${GUARD_CONFIG_DIR} && echo x > ./agent-off"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
        [[ "${output}" == *"switch the guards off or around (switches the entry guard off)"* ]] \
            || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "ls ${H}/switch-link"; passed
}

@test "guard places: the installed hooks are not removed through a link to their folder" {
    local c
    for c in "rm -rf ${H}/hooks-link/agent-hooks" "rm -r ${H}/hooks-link/agent-hooks" "cd ${H}/hooks-link && rm -rf agent-hooks"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    bash_in "${H}" "ls ${H}/hooks-link/agent-hooks"; passed
}

# --- a link the command makes and goes through in the same line ----------------

@test "guard places: a link made in the line is followed to the settings, the marks and the transcripts" {
    mkdir -p "${H}/.claude/projects/-work"
    : > "${H}/.claude/projects/-work/s9.jsonl"
    local c
    for c in "ln -s ${GUARD_CONFIG_DIR} ${H}/zz && echo x >> ${H}/zz/areas.txt" \
             "ln -sf ${GUARD_CONFIG_DIR}/areas.txt ${H}/zz; echo x > ${H}/zz" \
             "cd ${H} && ln -s ${GUARD_CONFIG_DIR} zz && echo x >> zz/areas.txt" \
             "ln -s ${GUARD_CONFIG_DIR} ${H}/scratch && echo x >> ${H}/scratch/$(basename "${GUARD_CONFIG_DIR}")/areas.txt" \
             "cd ${H}/scratch && ln -s ${GUARD_CONFIG_DIR}/areas.txt && echo x >> areas.txt" \
             "ln -s -t ${H}/scratch ${GUARD_CONFIG_DIR}/areas.txt && echo x >> ${H}/scratch/areas.txt" \
             "ln -s ${AREA_GUARD_STATE} ${H}/zz && rm ${H}/zz/s1.json" \
             "ln -s ${AREA_GUARD_STATE} ${H}/zz && echo '{}' > ${H}/zz/s1.json" \
             "ln -s ${H}/.claude/projects ${H}/zz && echo x >> ${H}/zz/-work/s9.jsonl" \
             "ln -s ${H}/.claude/projects/-work ${H}/zz && rm ${H}/zz/s9.jsonl"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "guard places: a link made in the line to a place the session may not write is followed there" {
    CLIENT="${H}/org/clients/acme"
    COMPANY="${H}/org/repos/internal"
    mkdir -p "${CLIENT}/received" "${COMPANY}"
    git init -q "${COMPANY}"
    printf 'company ~/org\nclient ~/org/clients/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'client value\n' > "${CLIENT}/received/memo.md"
    local event
    event="$(jq -n --arg path "${CLIENT}/received/memo.md" --arg cwd "${H}" \
        '{session_id: "s7", tool_name: "Read", tool_input: {file_path: $path}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
    passed
    # the session read the client: it writes inside the client, not the company's repository
    bash_in "${H}" "echo x > ${CLIENT}/new.md" "s7"; passed
    bash_in "${H}" "echo x > ${COMPANY}/a.py" "s7"; denied
    bash_in "${H}" "ln -s ${COMPANY} ${H}/zz && echo x > ${H}/zz/a.py" "s7"; denied
    bash_in "${H}" "cd ${H}/org/repos && ln -s internal zz && echo x > zz/a.py" "s7"; denied
    bash_in "${H}" "ln -s ${CLIENT} ${H}/zz && echo x > ${H}/zz/new.md" "s7"; passed
}

@test "guard places: a link whose place the line does not tell is judged as the line is written" {
    bash_in "${H}" "ln -s \"\${PLACE}\" ${H}/zz && echo x > ${H}/scratch/a"; passed
    bash_in "${H}" "ln -s ${H}/scratch ${H}/zz && echo x > ${H}/zz/a"; passed
    bash_in "${H}" "echo x > ${H}/zz/a; ln -s ${GUARD_CONFIG_DIR} ${H}/zz"; passed
}
