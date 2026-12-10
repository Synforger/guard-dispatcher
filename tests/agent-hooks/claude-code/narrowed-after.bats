#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (the note) + narrowed_after.py + handed.py (the check after
# the call) — the result of a search that ran with areas' channels left out is looked at, and the
# session is marked with the area of any of them it names, or with all of them when it cannot tell.
#
# A throwaway HOME holds a company with the hub that gathers it and two clients inside it, each with
# one channel. The results are made up in the shape of a search's: one text block naming, per
# message, its channel and the channel's id.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
AFTER="${GUARD_ROOT}/agent-hooks/claude-code/handed.py"
SEARCH="mcp__claude_ai_Slack__slack_search_public"
READ_CHANNEL="mcp__claude_ai_Slack__slack_read_channel"
CHANNEL_A="C0AAA11111"
CHANNEL_B="C0BBB22222"
CHANNEL_OPEN="C0GEN33333"
BODY="the calibration table reads seventeen at dawn"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/hub" "${H}/org/clients/a" "${H}/org/clients/b"
    export HOME="${H}"
    setup_words
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    export GUARD_WORK_FOLDER="${H}/org/hub"
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    printf 'company ~/org\nhub ~/org/hub\nclient-a ~/org/clients/a\nclient-b ~/org/clients/b\n' \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    {
        printf 'mcp__*Slack*__*  company\n'
        printf '%s  client-a  channel_id=%s\n' "${READ_CHANNEL}" "${CHANNEL_A}"
        printf '%s  client-b  channel_id=%s\n' "${READ_CHANNEL}" "${CHANNEL_B}"
        printf 'mcp__claude_ai_Slack__slack_search_public*  %s\n' client-a client-b
        printf 'mcp__claude_ai_Slack__slack_search_public*  exclude  filters=-in:<#{channel_id}>\n'
    } > "${GUARD_CONFIG_DIR}/areas/company/reads.txt"
}

# before <tool> <input json> <call id> — the entry guard on one tool call.
before() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg u "$3" --arg c "${H}" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, tool_use_id: $u, cwd: $c, hook_event_name: "PreToolUse"}')"
    python3 "${HOOK}" <<< "${event}"
}
# search <call id> — a search the entry guard narrows.
search() { [[ "$(before "${SEARCH}" '{"keywords": ["release"]}' "$1")" == *updatedInput* ]]; }
# after <tool> <call id> [response json] — the after-call hook; with no response, as a failed call.
after() {
    local event
    event="$(jq -n --arg t "$1" --arg u "$2" --argjson r "${3:-null}" \
        '{session_id: "s1", tool_name: $t, tool_input: {}, tool_use_id: $u, cwd: "/", duration_ms: 100}
         + if $r == null then {hook_event_name: "PostToolUseFailure", error: "timed out"}
           else {hook_event_name: "PostToolUse", tool_response: $r} end')"
    run python3 "${AFTER}" <<< "${event}"
}
# result <channel id>... — a search's result: one message per channel.
result() {
    local text="# Search Results" channel
    for channel in "$@"; do
        text+=$'\n\n'"Channel: #room (ID: ${channel})"$'\n'"Text: ${BODY}"
    done
    jq -n --arg t "${text}" '[{type: "text", text: $t}]'
}
marks() { jq -r '.areas | join(",")' "${AREA_GUARD_STATE}/s1.json"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
reported() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"decision": "block"'* ]]; }

@test "narrowed after: a result naming a channel that was left out marks that channel's area, and says so" {
    search toolu_1
    [ "$(marks)" = "company" ]
    after "${SEARCH}" toolu_1 "$(result "${CHANNEL_OPEN}" "${CHANNEL_B}")"
    reported
    [ "$(marks)" = "client-b,company" ]
    [[ "${output}" == *"client-b"* ]]
    [[ "${output}" != *"client-a"* ]]
    # one line, naming the area and neither the channel nor what the result holds
    [ "$(jq -r .reason <<< "${output}" | wc -l | tr -d ' ')" = "1" ]
    [[ "${output}" != *"${CHANNEL_B}"* ]]
    [[ "${output}" != *"calibration"* ]]
}

@test "narrowed after: a result naming only other channels leaves the marks as they were" {
    search toolu_1
    after "${SEARCH}" toolu_1 "$(result "${CHANNEL_OPEN}")"
    passed
    [ "$(marks)" = "company" ]
}

@test "narrowed after: a result that cannot be checked marks every area that was left out" {
    local response
    # no channel id anywhere, an empty answer, a shape with no text at all
    for response in '[{"type": "text", "text": "Channel: #room\nText: CONFIDENTIAL"}]' '[]' '{"ok": true}' '17'; do
        rm -rf "${AREA_GUARD_STATE}"
        search toolu_1
        after "${SEARCH}" toolu_1 "${response}"
        reported || { echo "not told: ${response}"; return 1; }
        [ "$(marks)" = "client-a,client-b,company" ] || { echo "not marked: ${response}"; return 1; }
    done
}

@test "narrowed after: a search that ended in an error marks every area that was left out" {
    search toolu_1
    after "${SEARCH}" toolu_1
    reported
    [ "$(marks)" = "client-a,client-b,company" ]
}

@test "narrowed after: a call the guard did not narrow is left alone" {
    search toolu_1
    # another call, with a result that names a channel of a client
    after "${READ_CHANNEL}" toolu_2 "$(result "${CHANNEL_A}")"
    passed
    after Bash toolu_3 '{}'
    passed
    [ "$(marks)" = "company" ]
}

@test "narrowed after: searches run at the same time are each checked, and no mark is lost" {
    # fd 3 is bats' own: a background job that keeps it open holds the test
    search toolu_1 3>&- &
    local first=$!
    search toolu_2 3>&- &
    local second=$!
    wait "${first}"
    wait "${second}"
    after "${SEARCH}" toolu_1 "$(result "${CHANNEL_A}")"
    reported
    after "${SEARCH}" toolu_2 "$(result "${CHANNEL_B}")"
    reported
    [ "$(marks)" = "client-a,client-b,company" ]
}
