#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (the mark) + area_marks.py + area_after.py + handed.py (the
# entry after a call) — text the code of a command writes into an area's folders is held to that
# area's word list once the call has run, since no line the guard reads before the call holds it.
#
# A throwaway HOME holds a company area (`org/`, with its own word list), a work folder inside it,
# and a tool folder outside it with a script that builds a settings file from the agent's notes.
# The notes hold the made-up word, the script holds none.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
AFTER="${GUARD_ROOT}/agent-hooks/claude-code/handed.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    mkdir -p "${H}/org/team" "${H}/out" "${TOOL}" "${GUARD_CONFIG_DIR}" "${H}/.config/anon-words"
    export HOME="${H}"
    # a throwaway folder under no repository: git reads nothing above the tests' folder
    export GIT_CEILING_DIRECTORIES="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    cp "${ANON_WORDS_FILE}" "${ANON_TRUTH_PATH}"
    printf '%s\n' "${SENTINEL}" > "${H}/.config/anon-words/company.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf 'notes: %s\n' "${SENTINEL}" > "${TOOL}/notes-dirty.txt"
    printf 'notes: nothing to hide\n' > "${TOOL}/notes-clean.txt"
    cat > "${TOOL}/build.py" <<'PY'
import sys
from pathlib import Path

notes = Path(sys.argv[2]).read_text()
Path(sys.argv[1]).write_text("settings\n" + notes)
PY
    cat > "${TOOL}/build-to-org.py" <<'PY'
from pathlib import Path

notes = Path("notes-dirty.txt").read_text()
Path("~/org/team/settings.txt").expanduser().write_text("settings\n" + notes)
PY
    cat > "${TOOL}/build-from-env.py" <<'PY'
import os
from pathlib import Path

notes = Path("notes-dirty.txt").read_text()
Path(os.environ["DEST"]).write_text("settings\n" + notes)
PY
}

# before <command> [call id] — the entry guard on a Bash call, before it runs.
before() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${TOOL}" --arg id "${2:-toolu_1}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d,
          tool_use_id: $id, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# after [call id] [duration ms] — the check after the call that has run.
after() {
    local event
    event="$(jq -n --arg id "${1:-toolu_1}" --argjson d "${2:-1000}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: "x"}, tool_response: {},
          tool_use_id: $id, cwd: "/", hook_event_name: "PostToolUse", duration_ms: $d}')"
    run python3 "${AFTER}" <<< "${event}"
}
# ran <command> — what the call does: the command, in the tool folder.
ran() { (cd "${TOOL}" && eval "$1"); }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
reported() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"decision": "block"'* ]]; }

@test "after-call: a script that builds a file in the area's folder from notes with a word of its list is reported" {
    command="python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    reported
    [[ "${output}" == *"${H}/org/team/settings.txt"* ]]
    [[ "${output}" == *"company.txt"* ]]
    # the word itself is not printed, nor the file's text
    [[ "${output}" != *"${SENTINEL}"* ]]
    # the file stays where it is
    grep -q "${SENTINEL}" "${H}/org/team/settings.txt"
}

@test "after-call: a script that names the area's folder in its own code is reported the same way" {
    before "python3 build-to-org.py"
    passed
    ran "python3 build-to-org.py"
    after
    reported
    [[ "${output}" == *"settings.txt"* ]]
}

@test "after-call: code that writes where it does not say is read against the area that holds the work folder" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    export DEST="${H}/org/team/from-env.txt"
    before "python3 build-from-env.py"
    passed
    ran "python3 build-from-env.py"
    after
    reported
    [[ "${output}" == *"from-env.txt"* ]]
}

@test "after-call: a file with no word of the list is not reported" {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    passed
}

@test "after-call: a file written outside every area is not looked at" {
    command="python3 build.py ${H}/out/settings.txt notes-dirty.txt"
    before "${command}"
    passed
    ran "${command}"
    after
    passed
    # code that writes where it does not say, from a work folder in no area, is not looked at either
    export GUARD_WORK_FOLDER="${H}/out"
    export DEST="${H}/out/from-env.txt"
    before "python3 build-from-env.py" toolu_2
    passed
    ran "python3 build-from-env.py"
    after toolu_2
    passed
}

@test "after-call: a call that runs no code leaves no mark, and the area's folders are not looked at after it" {
    printf 'settings %s\n' "${SENTINEL}" > "${H}/org/team/earlier.txt"
    before "cat notes-clean.txt; ls ${H}/org"
    passed
    [ ! -e "${H}/state/area-writes/marks" ] || [ -z "$(ls "${H}/state/area-writes/marks")" ]
    after
    passed
    # a script that only reads leaves none either
    before "python3 -c 'print(open(\"notes-clean.txt\").read())'" toolu_2
    passed
    [ -z "$(ls "${H}/state/area-writes/marks" 2>/dev/null)" ]
    after toolu_2
    passed
}

@test "after-call: a change of a file is reported once" {
    command="python3 build.py ${H}/org/team/settings.txt notes-dirty.txt"
    before "${command}"
    ran "${command}"
    after
    reported
    # the next call runs the same code again and changes nothing: the same file is not told twice
    before "${command}" toolu_2
    after toolu_2
    passed
    # the mark is taken by the call it was left for
    after
    passed
}

@test "after-call: a file the call did not change is not reported" {
    printf 'settings %s\n' "${SENTINEL}" > "${H}/org/team/earlier.txt"
    touch -t 202001010000 "${H}/org/team/earlier.txt"
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    after
    passed
}

@test "after-call: a path the command names narrows the look to its folder, and not to the whole area" {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    passed
    # the script's file is clean; a dirty file stands beside it, one in a folder below it, one elsewhere in the area
    ran "${command}; mkdir -p ${H}/org/team/sub ${H}/org/other
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/beside.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/other/elsewhere.txt"
    after
    reported
    [[ "${output}" == *"org/team/beside.txt"* ]]
    [[ "${output}" != *"below.txt"* ]]
    [[ "${output}" != *"elsewhere.txt"* ]]
}

@test "after-call: a folder the command names is looked at in full" {
    mkdir -p "${H}/org/team/sub"
    before "python3 -c 'import pathlib; pathlib.Path(\"${H}/org/team/sub\").mkdir(exist_ok=True)'"
    passed
    ran "printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt"
    after
    reported
    [[ "${output}" == *"org/team/sub/below.txt"* ]]
}

@test "after-call: code that writes where it does not say narrows the look to the work folder" {
    export GUARD_WORK_FOLDER="${H}/org/team"
    export DEST="${H}/org/team/from-env.txt"
    before "python3 build-from-env.py"
    passed
    ran "python3 build-from-env.py; mkdir -p ${H}/org/team/sub ${H}/org/other
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/team/sub/below.txt
         printf 'x %s\n' '${SENTINEL}' > ${H}/org/other/elsewhere.txt"
    after
    reported
    [[ "${output}" == *"org/team/sub/below.txt"* ]]
    [[ "${output}" != *"elsewhere.txt"* ]]
}

@test "after-call: a look that runs out of time is cut off and said so, not called clean" {
    command="python3 build.py ${H}/org/team/settings.txt notes-clean.txt"
    before "${command}"
    ran "${command}"
    GUARD_AREA_WALK_LIMIT_S=0 after
    reported
    [[ "${output}" == *"cut off"* ]]
    [[ "${output}" == *"company.txt"* ]]
    [[ "${output}" != *"${SENTINEL}"* ]]
    # with time enough the same call is clean
    before "${command}" toolu_2
    ran "${command}"
    after toolu_2
    passed
}
