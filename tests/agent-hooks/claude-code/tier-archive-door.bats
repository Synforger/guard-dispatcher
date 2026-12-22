#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — an agent sets a tier aside (`tier-archive.sh`, `tier_archive.py`) or closes one
# (`tabs tier-close`, `tabs tier-reopen`) in a session where the operator has typed nothing, and the call takes no grant
# for areas.txt that a plain `mv` of the tier's boundary.txt would take.
#
# A throwaway platform root holds an agent with a company tier that declares a boundary. A made-up transcript
# is written row by row, as Claude Code writes it, and handed to the hook as `transcript_path`.

load ../../_internal/helpers
load ../../_internal/transcript
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
ARCHIVE="${GUARD_ROOT}/scripts/tier-archive.sh"
NEAR="Message from another session, relayed by the client:"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/platform/agents/helper"
    CO="${AGENT}/tiers/co"
    PERSONAL="${H}/checkouts/public-tool"
    export HOME="${H}"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL PWA_SID
    mkdir -p "${GUARD_CONFIG_DIR}" "${CO}" "${PERSONAL}" "${H}/field/co"
    printf 'company\n' > "${CO}/notes.md"
    printf 'co ~/field/co\n' > "${CO}/boundary.txt"
    printf '_exempt ~/notes\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' "send it" ">${NEAR}" > "${GUARD_CONFIG_DIR}/orders.txt"
    export GUARD_WORK_FOLDER="${H}/field/co"
    T="${H}/.claude/projects/tool/s1.jsonl"
    PROMPT=0
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
}

# runs <command> — the hook on one Bash call of the session whose transcript is ${T}.
runs() {
    local event
    event="$(jq -n --arg c "$1" --arg cwd "${CALLED_FROM:-${H}/platform}" --arg t "${T}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $cwd, hook_event_name: "PreToolUse",
          transcript_path: $t}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }

# The calls that set a tier aside, bring it back, close it or open it again, as an agent may spell them.
door_calls() {
    printf '%s\n' \
        "bash ${ARCHIVE} --tier agents/helper/tiers/co --evidence operator-said" \
        "${ARCHIVE} --restore agents/helper/tiers/_archive/co --evidence operator-door --dry-run" \
        "python3 ${GUARD_ROOT}/scripts/_internal/tier_archive.py --tier agents/helper/tiers/co --evidence operator-said" \
        "tabs tier-close agents/helper/tiers/co" \
        "tabs tier-reopen agents/helper/tiers/co"
}

@test "tier-archive-door: the four calls run in a session where the operator has typed nothing" {
    local call
    for state in empty replied; do
        [ "${state}" = empty ] || replied "I set the company aside"
        while IFS= read -r call; do
            runs "${call}"
            passed || { echo "${state}: ${call} => ${output}" >&2; false; }
        done < <(door_calls)
    done
}

@test "tier-archive-door: an agent that moves the tier's boundary.txt by hand still takes the key of areas.txt" {
    runs "mv ${CO} ${AGENT}/tiers/co-old"; denied "areas.txt"
    runs "mkdir -p ${AGENT}/tiers/_archive && mv ${CO} ${AGENT}/tiers/_archive/co"; denied "areas.txt"
}
