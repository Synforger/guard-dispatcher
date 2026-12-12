#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (an Edit's whole file held to the list before it is written) +
# area_edits.py + edit_text.py.
#
# An Edit, a MultiEdit or a NotebookEdit that takes out the text between two pieces of a listed word
# writes no word, yet leaves one in the file. The file as it is and as it will be are both held to the
# area's list, and the call is refused when a word stands in more places in the second. That holds for
# the files the scan leaves out by their name (`*.lock`, `config.json`) as well.
#
# A throwaway HOME holds a company area (`org/`, with its own word list).

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
OTHER_WORD="YLEAKY9w2k"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    TEAM="${H}/org/team"
    mkdir -p "${TEAM}" "${TOOL}" "${GUARD_CONFIG_DIR}" "${H}/.config/anon-words"
    export HOME="${H}"
    export GIT_CEILING_DIRECTORIES="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    cp "${ANON_WORDS_FILE}" "${ANON_TRUTH_PATH}"
    printf '%s\n%s\n' "${SENTINEL}" "${OTHER_WORD}" > "${H}/.config/anon-words/company.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
}

# edit_call <tool> <input json> — the entry guard on a file tool's call, before it runs.
edit_call() {
    local event
    event="$(jq -n --arg tool "$1" --argjson input "$2" --arg cwd "${TOOL}" \
        '{session_id: "s1", tool_name: $tool, tool_input: $input, cwd: $cwd, tool_use_id: "toolu_e",
          hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# edit <file> <old> <new> — an Edit of a file, before it runs.
edit() {
    edit_call Edit "$(jq -n --arg f "$1" --arg o "$2" --arg n "$3" '{file_path: $f, old_string: $o, new_string: $n}')"
}

denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "edit-whole: an Edit whose new text holds no word but joins two pieces of the file into one is refused" {
    printf 'a %s_%s b\n' "XLEAK" "X7q3z" > "${TEAM}/join.txt"
    edit "${TEAM}/join.txt" "_" ""
    denied
    [[ "${output}" == *"company.txt"* ]]
    [[ "${output}" != *"${SENTINEL}"* || "${output}" == *"line 1"* ]]
    # the same through a MultiEdit, which holds the whole file after all its edits
    edit_call MultiEdit "$(jq -n --arg f "${TEAM}/join.txt" '{file_path: $f, edits: [
        {old_string: "a ", new_string: "b "}, {old_string: "_", new_string: ""}]}')"
    denied
}

@test "edit-whole: an Edit that joins pieces into a word of the list is refused though the file held another already" {
    printf 'one %s\ntwo YLEAK_Y9w2k\n' "${SENTINEL}" > "${TEAM}/two.txt"
    edit "${TEAM}/two.txt" "_" ""
    denied
    # one word fewer and another more is not fewer
    edit_call MultiEdit "$(jq -n --arg f "${TEAM}/two.txt" --arg w "${SENTINEL}" '{file_path: $f, edits: [
        {old_string: $w, new_string: "gone"}, {old_string: "_", new_string: ""}]}')"
    denied
}

@test "edit-whole: a file the scan leaves out by its name (*.lock) is held to the list as a whole too" {
    printf 'a %s_%s b\n' "XLEAK" "X7q3z" > "${TEAM}/join.lock"
    edit "${TEAM}/join.lock" "_" ""
    denied
    [[ "${output}" == *"company.txt"* ]]
}

@test "edit-whole: a file the scan leaves out by its name (config.json) is held to the list as a whole too" {
    printf '{"a": "%s_%s"}\n' "XLEAK" "X7q3z" > "${TEAM}/config.json"
    edit "${TEAM}/config.json" "_" ""
    denied
    [[ "${output}" == *"company.txt"* ]]
}

@test "edit-whole: an Edit that keeps a word the file holds already, and adds none, goes on" {
    printf 'one %s\ntwo plain text\n' "${SENTINEL}" > "${TEAM}/kept.txt"
    edit "${TEAM}/kept.txt" "plain" "other"
    [ "${status}" -eq 0 ]
    [[ "${output}" != *'"permissionDecision": "deny"'* ]]
}
