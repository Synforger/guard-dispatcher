# shellcheck shell=bash
# The fixtures the outgoing test files share: outgoing.bats, outgoing-commands.bats, outgoing-files.bats, outgoing-order.bats.
# Each of them loads this file after _internal/helpers.

# agent-hooks/claude-code/outgoing.py + scanners/destinations/send-scan.py (through area-guard.py) — what a tool or a network command
# sends out is judged like a push: its payload against the areas its destination is outside of.
#
# A throwaway HOME holds a company folder with a client inside it; each holds one made-up
# document. Every call feeds the hook the JSON Claude Code sends before a tool runs.

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
CLIENT_TEXT="the calibration table reads seventeen at dawn"
COMPANY_TEXT="quarterly planning keeps the bench schedule"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme/received" "${H}/org/meetings" "${H}/repos/tool" "${GUARD_CONFIG_DIR}"
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/org/clients/acme/received/notes.md"
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/org/meetings/plan.md"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
client  ~/org/clients/acme
AREAS
    # Every destination these tests send to is declared outside (`* outside`, last), so the
    # scanning itself is what they exercise; an undeclared destination is shown on its own below.
    destinations
}

# call <tool> <input json> — run the hook on one tool call.
call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}/repos/tool" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

send() { call "$1" "$(jq -n --arg t "$2" '{text: $t}')"; }

# destinations [line ...] — the lines given, then `* outside` for everything else.
destinations() { printf '%s\n' "$@" '* outside' | grep -v '^$' > "${GUARD_CONFIG_DIR}/destinations.txt"; }
undeclared() { rm -f "${GUARD_CONFIG_DIR}/destinations.txt"; }
passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
upload() { call Artifact "$(jq -n --arg f "$1" '{file_path: $f}')"; }

# read_client — a Read inside the client marks this session (s1).
read_client() { call Read "$(jq -n --arg f "${H}/org/clients/acme/received/notes.md" '{file_path: $f}')"; }
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }
SLACK="mcp__claude_ai_Slack__slack_send_message"

# held — Slack sits in the company and takes a send only on the operator's order.
held() {
    destinations '*slack* company order'
    printf '%s\n' '送信して' '送信お願い' '!もいい' '!いい' '!ない' '!る' '!た' > "${GUARD_CONFIG_DIR}/orders.txt"
    T="${H}/.claude/projects/tool/s1.jsonl"
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
    PROMPT=0
}

# show <channel> <message> [tool] — the agent shows a call in a send block.
show() {
    replied "$(printf 'This is what I would send.\n\n```send\ntool: %s\nchannel_id: %s   the team channel\nmessage:\n%s\n```\n' \
        "${3:-slack_send_message}" "$1" "$2")"
}

message() { jq -n --arg c "$1" --arg m "$2" '{channel_id: $c, message: $m}'; }

# ordered <tool> <input json> [tool use id] — run the hook on a call of the current prompt.
ordered() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}/repos/tool" --arg p "${T}" --arg q "p${PROMPT}" --arg u "${3:-toolu_1}" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse",
          transcript_path: $p, prompt_id: $q, tool_use_id: $u}')"
    run python3 "${HOOK}" <<< "${event}"
}

slack() { ordered "${SLACK}" "$(message "$1" "$2")" "${3:-toolu_1}"; }

# reason — the refusal's text; shown_block — the block it hands the agent, fence lines included.
reason() { jq -r '.hookSpecificOutput.permissionDecisionReason' <<< "${output}"; }

# relays — a client carries messages between sessions and opens each with this line.
RELAYED="Message from another session, relayed by the client:"
relays() { printf '%s\n' ">${RELAYED}" >> "${GUARD_CONFIG_DIR}/orders.txt"; }

# body_files — body.txt with the client's text and clean.txt with nothing private, in the cwd.
body_files() {
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/body.txt"
    printf 'nothing private\n' > "${H}/repos/tool/clean.txt"
}
