# shellcheck shell=bash
# The fixtures the area-guard test files share: area-guard.bats, area-guard-handoff.bats, area-guard-switch-off.bats, area-guard-writes.bats, area-guard-runners.bats, followed-links.bats.
# Each of them loads this file after _internal/helpers.

# agent-hooks/claude-code/area-guard.py — the agent-side entry guard.
#
# A throwaway HOME holds a company folder with a client inside it, a personal
# repository, and the operator's own notes (_exempt). Every call feeds the hook
# the JSON Claude Code sends before a tool runs.

load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CASE="${H}/org/clients/acme"
    CASE_REPO="${CASE}/repos/pipeline"
    COMPANY_REPO="${H}/org/repos/internal"
    PERSONAL="${H}/repos/public-tool"
    NOTES="${H}/notes"
    for r in "${CASE_REPO}" "${COMPANY_REPO}" "${PERSONAL}" "${NOTES}"; do
        mkdir -p "${r}"
        git init -q "${r}"
    done
    mkdir -p "${CASE}/received"
    printf 'client value 12.3456\n' > "${CASE}/received/memo.md"
    printf 'internal\n' > "${COMPANY_REPO}/notes.md"
    ln -s "${CASE}" "${H}/org/acme-link"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}"
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
client  ~/org/clients/acme
_exempt ~/notes
AREAS
    # The machine's git hooks: the global hooksPath points at a pre-push.
    mkdir -p "${H}/hooks"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    # Whether a destination is public is answered from the scan's cache, never GitHub.
    seed_visibility o/r private
    # The personal repository is public: what it holds is outside every area.
    git -C "${PERSONAL}" remote add origin git@github.com:me/public-tool.git
    seed_visibility me/public-tool public
}

# agent <tool> <key> <value> [cwd] [session] — run the hook on one tool call. The call names the
# session's transcript when a test has set TRANSCRIPT.
agent() {
    local event
    event="$(jq -n --arg tool "$1" --arg key "$2" --arg value "$3" --arg cwd "${4:-${H}}" --arg session "${5:-s1}" \
        --arg transcript "${TRANSCRIPT:-}" \
        '{session_id: $session, tool_name: $tool, tool_input: {($key): $value}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: (if $transcript == "" then null else $transcript end)}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

bash_in() { agent Bash command "$2" "$1" "${3:-s1}"; }
write_to() { agent Write file_path "$1" "${H}" "${2:-s1}"; }
passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }

read_case() {
    agent Read file_path "${CASE}/received/memo.md" "${H}" "${1:-s1}"
    passed
}

origin() { git -C "$1" remote remove origin 2>/dev/null || true; git -C "$1" remote add origin "git@github.com:$2.git"; }

# A move that opens nothing and keeps what it moves in the same areas only writes the paths down.
unmarked() { [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '[]' ]; }

# call <tool> <input json> [cwd] — run the hook on one tool call of the session s1.
call() {
    local event
    event="$(jq -n --arg tool "$1" --argjson input "$2" --arg cwd "${3:-${H}}" \
        '{session_id: "s1", tool_name: $tool, tool_input: $input, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

# record_of <session> [area ...] — a conversation record of a session that read inside the areas.
record_of() {
    local session="$1"
    shift
    mkdir -p "${H}/.claude/projects/-work"
    printf '{"type": "user", "message": {"content": "notes of the session"}}\n' > "${H}/.claude/projects/-work/${session}.jsonl"
    mkdir -p "${AREA_GUARD_STATE}"
    jq -n '{areas: $ARGS.positional, tabs: {}}' --args "$@" > "${AREA_GUARD_STATE}/${session}.json"
}

# write_text <path> <text> — a Write call with its content.
write_text() {
    local event
    event="$(jq -n --arg p "$1" --arg c "$2" --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Write", tool_input: {file_path: $p, content: $c}, cwd: $cwd,
          hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

# session_files — the guard's send settings and a session's transcript, as the machine keeps them.
session_files() {
    TRANSCRIPT="${H}/.claude/projects/-home-tool/s1.jsonl"
    mkdir -p "$(dirname "${TRANSCRIPT}")/memory" "${H}/.claude-work/projects/p"
    : > "${TRANSCRIPT}"
    : > "${H}/.claude-work/projects/p/other.jsonl"
    printf '*slack* company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf 'send it\n' > "${GUARD_CONFIG_DIR}/orders.txt"
}
