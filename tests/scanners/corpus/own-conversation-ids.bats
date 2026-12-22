#!/usr/bin/env bats
# scanners/corpus/_internal/own_conversations: the id of a conversation of this machine's Claude Code is no area's text.
# The fixtures are in _internal/corpus-scan.bash, shared with the other corpus-scan test files.

load ../../_internal/helpers
load _internal/corpus-scan

ID_HELD="3f2a9c1e-7b4d-4e86-9a15-c0d8e2b7f641"
ID_ELSEWHERE="9b1d5e70-2c3f-4a88-b6d4-71e0a39c58fd"

# _conversation_fixture — a made-up home with one conversation record (<ID_HELD>.jsonl) under the folder
# $1 (`.claude`), and a company document that holds the line of both ids as an index of a company's sessions would.
_conversation_fixture() {
    FAKE_HOME="${BATS_TEST_TMPDIR}/home"
    mkdir -p "${FAKE_HOME}/$1/projects/x"
    : > "${FAKE_HOME}/$1/projects/x/${ID_HELD}.jsonl"
    printf '"session_uuid": "%s"\n"session_uuid": "%s"\n' "${ID_HELD}" "${ID_ELSEWHERE}" >> "${WORK}/meetings/plan.md"
    mk_repo other
}

# scan_from_home — the newest commit, scanned by a session whose home is the made-up one.
scan_from_home() {
    run env HOME="${FAKE_HOME}" python3 "${SCAN}" --range HEAD~1..HEAD
}

@test "corpus: the id of a conversation record of this machine is no area's text" {
    _conversation_fixture .claude
    commit_line "\"session_uuid\": \"${ID_HELD}\""
    scan_from_home
    [ "$status" -eq 0 ]
}

@test "corpus: an id with no conversation record on this machine is still compared" {
    _conversation_fixture .claude
    commit_line "\"session_uuid\": \"${ID_ELSEWHERE}\""
    scan_from_home
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a sentence of a document stays caught, whatever conversation records the machine holds" {
    _conversation_fixture .claude
    commit_line "${COMPANY_TEXT}"
    scan_from_home
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a record kept in any folder of home that starts with .claude frees its id, another folder does not" {
    _conversation_fixture .claude-work
    commit_line "\"session_uuid\": \"${ID_HELD}\""
    scan_from_home
    [ "$status" -eq 0 ]
    rm -r "${FAKE_HOME}/.claude-work"
    mkdir -p "${FAKE_HOME}/.cache-work/projects/x"
    : > "${FAKE_HOME}/.cache-work/projects/x/${ID_HELD}.jsonl"
    scan_from_home
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "corpus: what follows an id of a conversation record in a line is still compared" {
    _conversation_fixture .claude
    commit_line "\"session_uuid\": \"${ID_HELD}\" ${COMPANY_TEXT}"
    scan_from_home
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}
