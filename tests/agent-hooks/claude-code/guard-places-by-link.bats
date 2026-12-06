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

# bash_in <cwd> <command> — run the hook on one Bash call.
bash_in() {
    local event
    event="$(jq -n --arg command "$2" --arg cwd "$1" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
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
