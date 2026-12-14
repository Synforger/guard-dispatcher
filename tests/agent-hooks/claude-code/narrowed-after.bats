#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (the note) + narrowed_after.py + handed.py (the check after
# the call) — the result of a search that ran with areas' channels left out is looked at, and the
# session is marked with the area of any of them it names, or with all of them when it cannot tell.
#
# A throwaway HOME holds a company with the hub that gathers it and two clients inside it, each with
# one channel. The results are made up in the shape of a detailed search's: one text block holding a
# JSON answer whose `results` gives, under a heading for each message, its channel and the channel's
# id.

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
    hook_entry "${HOOK}" <<< "${event}"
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
TITLE='# Search Results for: release'
# message <number> <of> <channel line> — one result of a detailed answer.
message() {
    printf '### Result %s of %s\n%s\nFrom: Someone (ID: U0PERSON123)\nText:\n%s\n' "$1" "$2" "$3" "${BODY}"
}
# answer <results text> — the response of a search.
answer() { jq -n --arg t "$1" '[{type: "text", text: ({results: $t, pagination_info: ""} | tojson)}]'; }
# result <channel id>... — a detailed answer with one message per channel.
result() {
    local text="${TITLE}"$'\n\n'"## Messages ($# results)" channel number=0
    local of=$#
    for channel in "$@"; do
        number=$((number + 1))
        text+=$'\n'"$(message "${number}" "${of}" "Channel: #room (ID: ${channel})")"
    done
    answer "${text}"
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

# unchecked <response json>... — each, as the result of a narrowed search, leaves the session marked
# with both clients. The entry guard narrows the search once; each response starts from what it left.
unchecked() {
    local response
    search toolu_1
    mv "${AREA_GUARD_STATE}" "${H}/as-narrowed"
    for response in "$@"; do
        rm -rf "${AREA_GUARD_STATE}"
        cp -R "${H}/as-narrowed" "${AREA_GUARD_STATE}"
        after "${SEARCH}" toolu_1 "${response}"
        reported || { echo "not told: ${response}"; return 1; }
        [ "$(marks)" = "client-a,client-b,company" ] || { echo "not marked: ${response}"; return 1; }
    done
}

@test "narrowed after: a result that does not give its channel's id marks every area that was left out" {
    local named="Channel: #room (ID: ${CHANNEL_OPEN})"
    # the concise form: a name, and an id that is a person's
    unchecked "$(answer "${TITLE}"$'\n'"$(message 1 1 'Channel: #room')")" \
        "$(answer "${TITLE}"$'\n'"$(message 1 2 "${named}")"$'\n'"$(message 2 2 'Channel: #other')")" \
        "$(answer "${TITLE}"$'\n'"$(message 1 1 "Text: see ${named}")")"
}

@test "narrowed after: a response of a shape not known here marks every area that was left out" {
    local one
    one="$(message 1 1 "Channel: #room (ID: ${CHANNEL_OPEN})")"
    # a result missing from the count, another section, words before the first result, no result
    # said in another way, or with more beside it, a text that is no JSON, more in the answer than
    # the results
    unchecked "$(answer "${TITLE}"$'\n'"$(message 1 2 "Channel: #room (ID: ${CHANNEL_OPEN})")")" \
        "$(answer "${TITLE}"$'\n'"${one}"$'\n## Files (1 results)\n- notes.pdf')" \
        "$(answer "${TITLE}"$'\n- #room: hello\n'"${one}")" \
        "$(answer "${TITLE}"$'\n\n## Messages (0 results)')" \
        "$(answer "${TITLE}"$'\nNo results found.\n- #room: hello')" \
        "$(answer 'No results found.')" \
        "$(jq -n --arg t "${one}" '[{type: "text", text: $t}]')" \
        "$(jq -n --arg t "${one}" '[{type: "text", text: ({results: $t, files: "notes.pdf"} | tojson)}]')" \
        '[]' '{"ok": true}' '17'
}

@test "narrowed after: a result that lists files marks every area that was left out" {
    # a file does not say which channel it is from
    local file=$'### Result 1 of 1\nTitle: notes.pdf\nPermalink: https://example.invalid/files/notes'
    unchecked "$(answer "${TITLE}"$'\n\n## Files (1 results)\n'"${file}")" \
        "$(answer "${TITLE}"$'\n\n## Messages (1 results)\n'"$(message 1 1 "Channel: #room (ID: ${CHANNEL_OPEN})")"$'\n## Files (1 results)\n'"${file}")"
}

@test "narrowed after: an answer that found nothing leaves the marks as they were" {
    search toolu_1
    after "${SEARCH}" toolu_1 "$(answer "${TITLE}"$'\nNo results found.')"
    passed
    [ "$(marks)" = "company" ]
}

@test "narrowed after: a direct message, a group one and a channel with a colon in its name give their ids" {
    local text="${TITLE}"$'\n\n## Messages (4 results)' number=0 line
    for line in 'Channel: DM (ID: D0PERSON123)' 'Channel: DM (ID: D0PERSONDM)' \
        'Channel: Group DM (ID: C0GROUP1234)' "Channel: #team:topic:notes (ID: ${CHANNEL_OPEN})"; do
        number=$((number + 1))
        text+=$'\n'"$(message "${number}" 4 "${line}")"
    done
    search toolu_1
    after "${SEARCH}" toolu_1 "$(answer "${text}")"
    passed
    [ "$(marks)" = "company" ]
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
