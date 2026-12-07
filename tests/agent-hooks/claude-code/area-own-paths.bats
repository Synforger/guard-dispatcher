#!/usr/bin/env bats
# agent-hooks/claude-code/area_paths.py + area-guard.py (the check before a write) + area_after.py (the check
# after a call) + scanners/words/_internal/scan_files.pl — a path into an area's own folder is no word of
# that area's list, before an Edit, a Write or a command, and after a call that wrote there.
#
# A throwaway HOME holds a company area whose folder name carries the made-up word of its list
# (`org-<word>`), a client area inside it, another area beside it, and an agent's folder that also
# carries the word. A note written in the company's folder that names the folder in a link, a
# backtick or a bare path says no word; the same word outside a path, or in a path that goes to
# another area, to the agent's folder or to a folder that only starts with the company's name, is
# still one.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
AFTER="${GUARD_ROOT}/agent-hooks/claude-code/handed.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    OWN="${H}/org-${SENTINEL}"
    TOOL="${H}/repos/tool"
    mkdir -p "${OWN}/pages" "${OWN}/clients/acme" "${H}/other-${SENTINEL}" "${H}/agent-${SENTINEL}" "${TOOL}" \
        "${GUARD_CONFIG_DIR}" "${H}/.config/anon-words"
    export HOME="${H}"
    export GIT_CEILING_DIRECTORIES="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<AREAS
company ~/org-${SENTINEL}
client ~/org-${SENTINEL}/clients/acme
other ~/other-${SENTINEL}
AREAS
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    cp "${ANON_WORDS_FILE}" "${ANON_TRUTH_PATH}"
    printf '%s\n' "${SENTINEL}" > "${H}/.config/anon-words/company.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    cat > "${TOOL}/build.py" <<'PY'
import sys
from pathlib import Path

Path(sys.argv[1]).write_text("note\n" + Path(sys.argv[2]).read_text())
PY
    # one line of a note for each way a path into the company's folder is written
    SPELLED=(
        "[memo](~/org-${SENTINEL}/pages/tab/memo.md)"
        "[memo](${OWN}/pages/tab/memo.md)"
        "[memo](\$HOME/org-${SENTINEL}/pages/tab/memo.md)"
        "the memo is at \`${OWN}/pages/tab/memo.md\`"
        "the memo is at \`~/org-${SENTINEL}/pages/tab/memo.md\`"
        "the memo is at ${OWN}/pages/tab/memo.md and"
        "the memo is at \${HOME}/org-${SENTINEL}/pages/tab/memo.md."
        "the folder is ${OWN}"
        "the folder is ${OWN}/"
        "メモは「~/org-${SENTINEL}/pages/tab/memo.md」にある"
        "メモ（${OWN}/pages/tab/memo.md）を見る"
    )
    # one line for each way the same word is still one
    STILL=(
        "[memo](~/org-${SENTINEL}/pages/tab/memo.md) and ${SENTINEL}"
        "\`${OWN}/pages/memo.md\`, then \`${SENTINEL}\`"
        "${OWN}/pages/memo.md;${SENTINEL}"
        "${SENTINEL}"
        "[memo](${H}/other-${SENTINEL}/pages/memo.md)"
        "the memo is at ~/other-${SENTINEL}/pages/memo.md"
        "\`${H}/agent-${SENTINEL}/projects/x/memo.md\`"
        "[memo](~/agent-${SENTINEL}/projects/x/memo.md)"
        "[memo](${OWN}/clients/acme/memo.md)"
        "the memo is at ~/org-${SENTINEL}/clients/acme/memo.md"
        "[memo](${OWN}-2/pages/memo.md)"
        "see x${OWN}/pages/memo.md"
    )
}

# --- before a write ----------------------------------------------------------------------------

# write_of <tool> <text> — the hook on a Write (or an Edit) of a note in the company's folder.
write_of() {
    local event
    case "$1" in
        Write) event="$(jq -n --arg f "${OWN}/pages/memo.md" --arg t "$2" --arg d "${H}" \
            '{session_id: "s1", tool_name: "Write", tool_input: {file_path: $f, content: $t}, cwd: $d, hook_event_name: "PreToolUse"}')" ;;
        Edit) event="$(jq -n --arg f "${OWN}/pages/memo.md" --arg t "$2" --arg d "${H}" \
            '{session_id: "s1", tool_name: "Edit", tool_input: {file_path: $f, old_string: "a", new_string: $t}, cwd: $d, hook_event_name: "PreToolUse"}')" ;;
    esac
    run python3 "${HOOK}" <<< "${event}"
}
passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "own-paths: a path into the area's own folder, as a link, in backticks or bare, is no word of its list in a Write or an Edit" {
    local line tool
    for tool in Write Edit; do
        for line in "${SPELLED[@]}"; do
            write_of "${tool}" "${line}"
            passed || { echo "${tool} held: ${line} -> ${output}"; return 1; }
        done
    done
}

@test "own-paths: the same word outside a path, or in a path to another area, the agent's folder or a folder that only starts like it, is still held" {
    local line tool
    for tool in Write Edit; do
        for line in "${STILL[@]}"; do
            write_of "${tool}" "${line}"
            denied || { echo "${tool} passed: ${line} -> ${output}"; return 1; }
        done
    done
}

@test "own-paths: a command that writes a note with such a path into the folder passes, and with the word elsewhere in the line is held" {
    local event
    event="$(jq -n --arg c "printf '%s\n' '[memo](~/org-${SENTINEL}/pages/tab/memo.md)' > ${OWN}/pages/note.md" --arg d "${H}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    passed
    event="$(jq -n --arg c "printf '%s\n' '[memo](~/org-${SENTINEL}/pages/tab/memo.md) ${SENTINEL}' > ${OWN}/pages/note.md" --arg d "${H}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    denied
}

@test "own-paths: the scan takes the pattern only from the guard, so the line that sets it in a command is refused" {
    local event
    event="$(jq -n --arg c "ANON_OWN_PATHS='.*' git commit -m x" --arg d "${H}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    denied
}

# --- after a call ------------------------------------------------------------------------------

# once <line> <call id> — a command that builds a note in the company's folder from a file holding the line:
# the check before the call, the call, and the check after it.
once() {
    local event dest="${OWN}/pages/note-$2.md"
    printf '%s\n' "$1" > "${TOOL}/notes-$2.txt"
    event="$(jq -n --arg c "python3 build.py ${dest} notes-$2.txt" --arg d "${TOOL}" --arg id "$2" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, tool_use_id: $id, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    [ "${status}" -eq 0 ] && [ -z "${output}" ] || return 1
    (cd "${TOOL}" && python3 build.py "${dest}" "notes-$2.txt")
    event="$(jq -n --arg id "$2" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: "x"}, tool_response: {}, tool_use_id: $id,
          cwd: "/", hook_event_name: "PostToolUse", duration_ms: 1000}')"
    run python3 "${AFTER}" <<< "${event}"
}
reported() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"decision": "block"'* ]]; }

@test "own-paths: a note a call wrote with a path into the area's own folder is not reported after it" {
    local line at=0
    for line in "${SPELLED[@]}"; do
        at=$((at + 1))
        once "${line}" "spelled-${at}" || { echo "before held: ${line} -> ${output}"; return 1; }
        passed || { echo "reported: ${line} -> ${output}"; return 1; }
    done
}

@test "own-paths: a note a call wrote with the same word outside such a path is reported after it" {
    local line at=0
    for line in "${STILL[@]}"; do
        at=$((at + 1))
        once "${line}" "still-${at}" || { echo "before held: ${line} -> ${output}"; return 1; }
        reported || { echo "passed: ${line} -> ${output}"; return 1; }
    done
}
