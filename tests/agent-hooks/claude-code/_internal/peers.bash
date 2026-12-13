# shellcheck shell=bash
# The fixtures the peers test files share: peers.bats, peers-local.bats.
# Each of them loads this file after _internal/helpers.

# agent-hooks/claude-code/peers.py + outgoing.py (through area-guard.py) — a message to another
# agent session is judged by where that session has read; a local endpoint and a tmux session
# an agent must not type into are reached only by a line that names them.
#
# A throwaway HOME holds a company folder with a client inside it, each with one made-up
# document, and the files Claude Code keeps for its running sessions.

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
PEERS="${GUARD_ROOT}/agent-hooks/claude-code/peers.py"
CLIENT_TEXT="the calibration table reads seventeen at dawn"
COMPANY_TEXT="quarterly planning keeps the bench schedule"
OWN_TEXT="the page builder drops the last row when a title wraps"
ID_PLAIN="11111111-1111-4111-8111-111111111111"
ID_COMPANY="22222222-2222-4222-8222-222222222222"
ID_CLIENT="33333333-3333-4333-8333-333333333333"
ID_BOTH="44444444-4444-4444-8444-444444444444"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme/received" "${H}/org/meetings" "${H}/repos/tool" "${GUARD_CONFIG_DIR}" "${H}/bin"
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/org/clients/acme/received/notes.md"
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/org/meetings/plan.md"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
client  ~/org/clients/acme
AREAS
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    # Four sessions run here, under two accounts: one that has read nothing, one that has read
    # inside the company, one inside the client, one inside both.
    session .claude      plain    "${ID_PLAIN}"
    session .claude-work company  "${ID_COMPANY}" company
    session .claude-work client   "${ID_CLIENT}"  client
    session .claude-work both     "${ID_BOTH}"    company client
}

# session <config dir> <name> <id> [area ...] — a running session and what it has read inside.
session() {
    local dir="$1" name="$2" id="$3"
    shift 3
    mkdir -p "${H}/${dir}/sessions" "${AREA_GUARD_STATE}"
    jq -n --arg n "${name}" --arg i "${id}" --argjson p "${PID:-$$}" '{pid: $p, sessionId: $i, name: $n}' \
        > "${H}/${dir}/sessions/${name}-${RANDOM}.json"
    [ "$#" -eq 0 ] || jq -n '{areas: $ARGS.positional, tabs: {}}' --args "$@" > "${AREA_GUARD_STATE}/${id}.json"
}

# call <tool> <input json> — run the hook on one tool call of session s1.
call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}/repos/tool" --arg p "${H}/.claude/projects/tool/s1.jsonl" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse", transcript_path: $p}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
