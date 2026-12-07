#!/usr/bin/env bats
# agent-hooks/claude-code/calls/own_programs.py + _common/guard_entries.py (through area-guard.py) — a named entry
# of the guard's own clone (`area-guard.py words`), as origin/develop holds it, is run without being read as other
# code or counted as a write into the clone, from any folder; every other file of the clone is judged as before;
# and the line a word-list refusal ends with is built from the same table, in each of the three places that print it.
#
# A throwaway HOME holds a deployed clone of the guard (committed and pushed to a bare origin, `~/.git-hooks/scripts`
# and `~/.git-hooks/agent-hooks` leading into it as the bootstrap links them), an agent's root with a project tier
# inside it, a company area with its own word list, and the tickets folder of the client. The clone holds, at the
# entry's path and at a path that is no entry, a small program that moves files out of the tickets folder: a call
# that reads it is refused, and one that runs it unread passes. One test deploys a copy of this repository's code
# instead, and has the clone's own hook judge the command the hint names, as on a machine.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
ENTRIES="${GUARD_ROOT}/_common/guard_entries.py"
# The command the hint names, as an agent types it.
WORDS="python3 -B ~/.git-hooks/agent-hooks/claude-code/area-guard.py words"
ENTRY="agent-hooks/claude-code/area-guard.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    G="${H}/agent-platform/tools/guard-dispatcher"
    AGENT="${H}/agent-platform/agents/agent"
    TIER="${AGENT}/projects/tier"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export AGENT_PLATFORM_ROOT="${H}/agent-platform"
    export GUARD_CORPUS_MAX_AGE=0
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    unset GIT_CONFIG_GLOBAL CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    mkdir -p "${G}/agent-hooks/claude-code" "${G}/scripts" "${G}/scanners/tools" "${TIER}" "${H}/org" \
        "${H}/agent-platform/state/claude-pwa-client/tickets" "${H}/.git-hooks" "${H}/pub" "${GUARD_CONFIG_DIR}" \
        "${H}/.config/anon-words"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    cp "${ANON_WORDS_FILE}" "${ANON_TRUTH_PATH}"
    printf '%s\n' "${SENTINEL}" > "${H}/.config/anon-words/company.txt"
    git init -q "${AGENT}"
    printf '%s\n' "${FIX}" > "${G}/${ENTRY}"
    printf '%s\n' "${FIX}" > "${G}/scanners/tools/fix.py"
    git init -q -b develop "${G}"
    git init -q --bare "${H}/pub/guard.git"
    git -C "${G}" remote add origin "${H}/pub/guard.git"
    deploy first
    ln -s "${G}/scripts" "${H}/.git-hooks/scripts"
    ln -s "${G}/agent-hooks" "${H}/.git-hooks/agent-hooks"
}

# The program the clone holds: it moves a file out of the client's tickets folder.
FIX='from pathlib import Path
import shutil
TICKETS = Path.home() / "agent-platform/state/claude-pwa-client/tickets"
shutil.move(str(TICKETS / "t-1.jsonl"), "/tmp/elsewhere")
(TICKETS / "t-2.jsonl").unlink()'

# commit_in_clone <message> — commit what the clone's working tree holds, on its develop alone.
commit_in_clone() {
    git -C "${G}" add -A
    git -C "${G}" -c user.name=t -c user.email=t@example.invalid commit -q -m "$1"
}

# deploy <message> — commit what the clone's working tree holds and bring origin/develop to it.
deploy() {
    commit_in_clone "$1"
    git -C "${G}" push -q origin develop
    git -C "${G}" fetch -q origin
}

# bash_in <folder> <command> — run the hook on one Bash call of a session that has read nothing.
bash_in() {
    local event
    event="$(jq -n --arg c "$2" --arg d "$1" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 -B "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "own programs: the command the hint names passes from the agent's root, a project tier and the clone" {
    cp -R "${GUARD_ROOT}/agent-hooks" "${GUARD_ROOT}/_common" "${GUARD_ROOT}/git-hooks" "${GUARD_ROOT}/scanners" \
        "${GUARD_ROOT}/scripts" "${G}/"
    find "${G}" -name __pycache__ -prune -exec rm -rf {} +
    deploy guard
    HOOK="${G}/${ENTRY}"
    local folder c
    for folder in "${AGENT}" "${TIER}" "${G}"; do
        for c in "${WORDS}" "python3 ~/.git-hooks/${ENTRY} words" "${WORDS} | head -40" "cd ${folder} && ${WORDS}" \
                 "python3 -B ${G}/${ENTRY} words"; do
            bash_in "${folder}" "${c}"
            passed || { echo "refused in ${folder}: ${c}: ${output}"; return 1; }
        done
    done
}

@test "own programs: the named entry, as origin/develop holds it, runs unread with its words" {
    local folder
    for folder in "${AGENT}" "${TIER}" "${G}"; do
        bash_in "${folder}" "${WORDS}"
        passed || { echo "refused in ${folder}: ${output}"; return 1; }
    done
}

@test "own programs: the named entry with other words, another runner or under a line that writes it, is read as before" {
    local c
    for c in "python3 -B ~/.git-hooks/${ENTRY}" "python3 -B ~/.git-hooks/${ENTRY} words --all" \
             "python3 -B ~/.git-hooks/${ENTRY} summary" "python3 -i ~/.git-hooks/${ENTRY} words" \
             "python3 -B -i ~/.git-hooks/${ENTRY} words" "${H}/bin/python3 -B ~/.git-hooks/${ENTRY} words" "python -B ~/.git-hooks/${ENTRY} words" \
             "printf '#\n' >> ${G}/${ENTRY}; ${WORDS}" "${WORDS} > ${G}/words.txt"; do
        bash_in "${AGENT}" "${c}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "own programs: a program of the clone that is no named entry is read as before" {
    bash_in "${AGENT}" "python3 -B ${G}/scanners/tools/fix.py words"
    denied
    [[ "${output}" == *"tickets"* ]]
    bash_in "${G}" "python3 -B scanners/tools/fix.py"
    denied
}

@test "own programs: the named entry is read as before when its file is not what origin/develop holds" {
    printf '# changed by hand\n' >> "${G}/${ENTRY}"
    bash_in "${AGENT}" "${WORDS}"
    denied
    [[ "${output}" == *"tickets"* ]]
    # held by the clone's develop alone
    commit_in_clone local
    bash_in "${AGENT}" "${WORDS}"
    denied
}

@test "own programs: with no deployed clone, a file at the entry's path is read as any code" {
    rm "${H}/.git-hooks/scripts"
    bash_in "${AGENT}" "${WORDS}"
    denied
}

@test "own programs: the hint is one line from the table, and its command is the named entry" {
    run python3 -B "${ENTRIES}" --hint
    [ "${status}" -eq 0 ]
    [ "${output}" = "which words may go where: ${WORDS}" ]
}

@test "own programs: the three refusals for a word of a list end with the hint the table builds" {
    local hint event
    hint="$(python3 -B "${ENTRIES}" --hint)"
    # anon-scan.sh, as the git hooks and area-guard.py run it
    printf 'a line from %s\n' "${SENTINEL}" > "${H}/note.txt"
    ANON_SCAN_PATHS="${H}/note.txt" run bash "${GUARD_ROOT}/scanners/words/anon-scan.sh"
    [ "${status}" -eq 1 ]
    printf '%s\n' "${lines[@]}" | grep -Fxq "${hint}"
    # send-scan.py, for a send outside every area
    run python3 -B "${GUARD_ROOT}/scanners/destinations/send-scan.py" --dest Artifact --text "${H}/note.txt"
    [ "${status}" -eq 1 ]
    printf '%s\n' "${lines[@]}" | grep -Fxq "    ${hint}"
    # area-guard.py, for a write into an area's folder
    event="$(jq -n --arg f "${H}/org/note.txt" --arg t "a line from ${SENTINEL}" --arg d "${H}" \
        '{session_id: "s1", tool_name: "Write", tool_input: {file_path: $f, content: $t}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 -B "${HOOK}" <<< "${event}"
    denied
    [[ "$(jq -r '.hookSpecificOutput.permissionDecisionReason' <<< "${output}")" == *$'\n  '"${hint}" ]]
}

@test "own programs: no program of the guard spells the hint but the table" {
    run git -C "${GUARD_ROOT}" grep --untracked -l -i -F "which words may go where:" -- \
        agent-hooks scanners git-hooks _common gh-shim scripts
    [ "${output}" = "_common/guard_entries.py" ]
}
