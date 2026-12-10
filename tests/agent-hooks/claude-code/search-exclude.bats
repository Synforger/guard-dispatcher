#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + service_reads/search_exclude.py — a search that names no
# channel, from a session that may not read inside every area it would reach, runs with those areas'
# channels left out when an `exclude` line of reads.txt says how, and is refused otherwise.
#
# A throwaway HOME holds a company with the hub that gathers it and three clients inside it. The
# company keeps the lines (areas/company/reads.txt): every Slack tool reads the company, the channel
# tools hand named channels to the clients, and a search may reach each client. Each test plays one
# tab by its work folder.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
SEARCH="mcp__claude_ai_Slack__slack_search_public"
SEARCH_ALL="mcp__claude_ai_Slack__slack_search_public_and_private"
GMAIL="mcp__claude_ai_Gmail__search_threads"
READ_CHANNEL="mcp__claude_ai_Slack__slack_read_channel"
EXCLUDE_LINE='mcp__claude_ai_Slack__slack_search_public*  exclude  filters=-in:<#{channel_id}>   # a search with no channel'
ALL_OUT='-in:<#C0AAA1> -in:<#C0AAA2> -in:<#C0BBB1> -in:<#C0CCC1>'

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    HUB="${H}/org/hub"
    CLIENT_A="${H}/org/clients/a"
    mkdir -p "${HUB}" "${CLIENT_A}" "${H}/org/clients/b" "${H}/org/clients/c"
    export HOME="${H}"
    setup_words
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    printf 'company ~/org\nhub ~/org/hub\nclient-a ~/org/clients/a\nclient-b ~/org/clients/b\nclient-c ~/org/clients/c\n' \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    LINES_FILE="${GUARD_CONFIG_DIR}/areas/company/reads.txt"
    {
        printf 'mcp__*Slack*__*  company\n'
        printf 'mcp__*Gmail*__*  client-b\n'
        local tool
        for tool in "${READ_CHANNEL}" mcp__claude_ai_Slack__slack_read_thread; do
            printf '%s  client-a  channel_id=C0AAA1\n' "${tool}"
            printf '%s  client-a  channel_id=C0AAA2\n' "${tool}"
            printf '%s  client-b  channel_id=C0BBB1\n' "${tool}"
            printf '%s  client-c  channel_id=C0CCC1\n' "${tool}"
        done
        printf 'mcp__claude_ai_Slack__slack_search_public*  %s\n' client-a client-b client-c
        printf '%s\n' "${EXCLUDE_LINE}"
    } > "${LINES_FILE}"
    export GUARD_WORK_FOLDER="${HUB}"
}

# call <tool> <input json> [session] — run the hook on one tool call.
call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}" --arg s "${3:-s1}" \
        '{session_id: $s, tool_name: $t, tool_input: $i, tool_use_id: "toolu_1", cwd: $c, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# search <input json> — a search over public channels.
search() { call "${SEARCH}" "$1"; }
# input <jq path> — a value of the input the hook hands back.
input() { jq -r ".hookSpecificOutput.updatedInput$1" <<< "${output}"; }
marks() { jq -r '.areas | join(",")' "${AREA_GUARD_STATE}/${1:-s1}.json" 2>/dev/null; }
# without <fixed text> — take the lines holding it out of reads.txt.
without() { grep -v -F -- "$1" "${LINES_FILE}" > "${LINES_FILE}.new"; mv "${LINES_FILE}.new" "${LINES_FILE}"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
rewritten() { [ "${status}" -eq 0 ] && [ "$(jq -r '.hookSpecificOutput | has("updatedInput")' <<< "${output}")" = "true" ]; }

@test "search exclude: a search naming no channel runs with every client's channels left out, and marks the company alone" {
    search '{"keywords": ["release"], "limit": 5}'
    rewritten
    [ "$(input .filters)" = "${ALL_OUT}" ]
    [ "$(input '.keywords | join(",")')" = "release" ]
    [ "$(input .limit)" = "5" ]
    # The guard narrows the call and approves nothing.
    [ "$(jq -r '.hookSpecificOutput | has("permissionDecision")' <<< "${output}")" = "false" ]
    [ "$(marks)" = "company" ]
    call "${SEARCH_ALL}" '{"keywords": ["release"], "channel_types": "private_channel, im", "only_my_channels": true}' s2
    rewritten
    [ "$(input .filters)" = "${ALL_OUT}" ]
    [ "$(input .channel_types)" = "private_channel, im" ]
    [ "$(input .only_my_channels)" = "true" ]
}

@test "search exclude: the narrowed search asks for the detailed answer, whatever the call asked for" {
    search '{"keywords": ["release"]}'
    rewritten
    [ "$(input .response_format)" = "detailed" ]
    search '{"keywords": ["release"], "response_format": "concise"}'
    rewritten
    [ "$(input .response_format)" = "detailed" ]
}

@test "search exclude: what was added is kept in the session's file, past a later call" {
    search '{"keywords": ["release"]}'
    rewritten
    call "${READ_CHANNEL}" '{"channel_id": "C0GENERAL"}'
    passed
    [ "$(jq -r '.narrowed[0] | [.call, .tool, .argument, .added] | join("|")' "${AREA_GUARD_STATE}/s1.json")" \
        = "toolu_1|${SEARCH}|filters|${ALL_OUT}" ]
}

@test "search exclude: the words already in filters stay, and the terms come after them" {
    search '{"filters": "from:<@U0123> has:link  -is:thread after:2026-01-01"}'
    rewritten
    [ "$(input .filters)" = "from:<@U0123> has:link -is:thread after:2026-01-01 ${ALL_OUT}" ]
}

@test "search exclude: a session that reads a client keeps its channels in and leaves the others out" {
    export GUARD_WORK_FOLDER="${CLIENT_A}"
    search '{"keywords": ["release"]}'
    rewritten
    [ "$(input .filters)" = "-in:<#C0BBB1> -in:<#C0CCC1>" ]
    [ "$(marks)" = "client-a,company" ]
}

@test "search exclude: a call the session may read is left as it is" {
    call "${READ_CHANNEL}" '{"channel_id": "C0GENERAL"}'
    passed
    printf 'client-*\n' > "${HUB}/guard-reads.txt"
    call "${SEARCH}" '{"keywords": ["release"], "filters": "in:<#C0AAA1>"}' s2
    passed
}

@test "search exclude: a channel of a client is refused as before" {
    call "${READ_CHANNEL}" '{"channel_id": "C0AAA1"}'
    denied
    [[ "${output}" == *"reads inside client-a"* ]]
}

@test "search exclude: with no exclude line, or on a destination none names, the call is refused as before" {
    call "${GMAIL}" '{"query": "invoice"}'
    denied
    [[ "${output}" == *"reads inside client-b"* ]]
    without exclude
    search '{"keywords": ["release"]}'
    denied
    [[ "${output}" == *"reads inside client-a, client-b, client-c"* ]]
    [ -z "$(marks)" ]
}

@test "search exclude: a client with no channel to name, or one given by a glob, leaves the search refused" {
    cp "${LINES_FILE}" "${H}/lines"
    without C0CCC1
    search '{"keywords": ["release"]}'
    denied
    cp "${H}/lines" "${LINES_FILE}"
    printf '%s  client-c  channel_id=C0CCC*\n' "${READ_CHANNEL}" >> "${LINES_FILE}"
    search '{"keywords": ["release"]}'
    denied
}

@test "search exclude: ten channels are left out, an eleventh leaves the search refused" {
    local n
    for n in 1 2 3 4 5 6; do printf '%s  client-c  channel_id=C0MORE%s\n' "${READ_CHANNEL}" "${n}" >> "${LINES_FILE}"; done
    search '{"keywords": ["release"]}'
    rewritten
    [ "$(input .filters | wc -w | tr -d ' ')" = "10" ]
    printf '%s  client-c  channel_id=C0MORE7\n' "${READ_CHANNEL}" >> "${LINES_FILE}"
    search '{"keywords": ["release"]}'
    denied
}

@test "search exclude: filters that name a channel, join words or have a shape unknown here are refused" {
    local filters
    for filters in '"in:<#C0AAA1>"' '"-in:<#C0AAA1>"' '"IN:<#C0AAA1>"' '"in:@someone"' '"from:me OR"' '"OR"' \
        '"(from:me)"' '"from:\"me"' '"release"' '["from:me"]' 'null'; do
        search "{\"filters\": ${filters}}"
        denied || { echo "passed: ${filters}"; return 1; }
    done
}

@test "search exclude: keywords that hold the search's own syntax are refused" {
    local keywords
    for keywords in '["-in:<#C0BBB1>"]' '["in:<#C0AAA1>"]' '["ＩＮ：<#C0AAA1>"]' '["release", "OR"]' '["release or draft"]' \
        '["NOT"]' '["-"]' '["(release)"]' '["\"release notes\""]' '"release"' '[1]'; do
        search "{\"keywords\": ${keywords}}"
        denied || { echo "passed: ${keywords}"; return 1; }
    done
}

@test "search exclude: an argument that points the search at a conversation, or one unknown here, is refused" {
    local argument
    for argument in '"context_channel_id": "C0AAA1"' '"natural_language_query": "what did acme ask"' \
        '"query": "release"' '"channel_id": "C0GENERAL"'; do
        search "{\"keywords\": [\"release\"], ${argument}}"
        denied || { echo "passed: ${argument}"; return 1; }
    done
}

@test "search exclude: an area that also holds the channels no line names is not left out by the named ones" {
    export GUARD_WORK_FOLDER="${CLIENT_A}"
    # Here the hub, not the company, takes every channel no line names, besides one it names.
    sed 's/^\(mcp__\*Slack\*__\*  \)company$/\1hub/' "${LINES_FILE}" > "${LINES_FILE}.new"
    mv "${LINES_FILE}.new" "${LINES_FILE}"
    printf '%s  hub  channel_id=C0HUB1\n' "${READ_CHANNEL}" >> "${LINES_FILE}"
    search '{"keywords": ["release"]}'
    denied
    [[ "${output}" == *"hub"* ]]
}

@test "search exclude: an exclude line leaves out only the areas within the one that keeps it" {
    without exclude
    mkdir -p "${GUARD_CONFIG_DIR}/areas/client-a"
    printf '%s\n' "${EXCLUDE_LINE}" > "${GUARD_CONFIG_DIR}/areas/client-a/reads.txt"
    search '{"keywords": ["release"]}'
    denied
}

@test "search exclude: --settings names an exclude line that does not read, and no other" {
    run python3 "${SCAN}" --settings
    [[ "${output}" != *"exclude"* ]]
    printf '%s\n' 'mcp__*Slack*__*  exclude  filters=in:<#{channel_id}>' 'mcp__*Slack*__*  exclude  filters=-in:nothing' \
        'mcp__*  exclude  filters=-in:<#{channel_id}>' >> "${LINES_FILE}"
    run python3 "${SCAN}" --settings
    [[ "${output}" == *'filters=in:<#{channel_id}>'*"is not"* ]]
    [[ "${output}" == *'filters=-in:nothing'*"is not"* ]]
    [[ "${output}" == *"catches every destination"* ]]
}
