#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — a process substitution `<( … )` / `>( … )` is a subshell of
# its own, and the command that holds it stays one command: what follows the `)` is its words.
#
# A throwaway HOME holds a client's folder under an agent's folder. The session under test works in
# the agent's folder, which lies in no area, so it reads inside none.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/org/agents/helper"
    CASE="${AGENT}/projects/acme"
    mkdir -p "${CASE}" "${AGENT}/rules" "${H}/template/src"
    printf 'client value 12.3456\n' > "${CASE}/plan.txt"
    printf 'rules\n' > "${AGENT}/rules/always.md"
    printf 'a template\n' > "${H}/template/src/skill.md"
    printf 'To point a clone at its hooks:\n\n    git config core.hooksPath /dev/null\n' > "${H}/skill.md"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'client ~/org/agents/helper/projects/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${AGENT}"
}

# bash_in <command> — run the hook on one Bash call from the agent's folder.
bash_in() {
    local event
    event="$(jq -n --arg command "$1" --arg cwd "${AGENT}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
# denied <words of the reason>
denied() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] && [[ "${output}" == *"$1"* ]] \
        || { echo "not refused for '$1': ${output}"; return 1; }
}

@test "process substitution: what follows it is a word of its command, not a command run" {
    # A document that spells a git config is handed to diff: nothing runs it.
    local command
    for command in 'diff <(cd ~/template && cat src/skill.md) ~/skill.md' \
                   'diff <(cat rules/always.md) <(cat rules/always.md) ~/skill.md' \
                   'diff <((cd ~/template; cat src/skill.md)) ~/skill.md'; do
        bash_in "${command}"; passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "process substitution: the commands inside it, and a file run as a script, are held as before" {
    bash_in 'bash ~/skill.md'; denied "switches the hooks off"
    bash_in 'diff <(git config core.hooksPath /dev/null) rules/always.md'; denied "switches the hooks off"
    bash_in "diff <(cd ${CASE} && cat plan.txt) rules/always.md"; denied "reads inside client"
    bash_in "cat < <(cat ${CASE}/plan.txt)"; denied "reads inside client"
}

@test "process substitution: the commands inside it read from the folder a cd inside it moves them to" {
    # `agents`, from the folder above the agent's, holds the client's folder.
    local command
    for command in "diff <(cd ${H}/org && grep -rn client agents) rules/always.md" \
                   "diff <((cd ${H}/org; grep -rn client agents)) rules/always.md" \
                   "cat < <(cd ${H}/org && grep -rn client agents)"; do
        bash_in "${command}"; denied "reads inside client" || { echo "not refused: ${command}"; return 1; }
    done
    # past the `)`, the command stands where it stood: `agents` is nothing there
    bash_in "diff <(cd ${H}/org && true) rules/always.md; grep -rn client agents"; passed
}

@test "process substitution: what follows it is still judged as what its command does" {
    # The destination of a copy stands after the substitution: here a setting of the guard.
    bash_in 'cp <(cat rules/always.md) ~/.config/guard/areas.txt'; denied "does not write or remove"
}

@test "process substitution: a quoted opening that nothing closes hides no later command" {
    bash_in "grep -c '<(' rules/always.md; git config core.hooksPath /dev/null"; denied "switches the hooks off"
    bash_in "echo '<(' && cat ${CASE}/plan.txt"; denied "reads inside client"
    bash_in "grep -c '<(' rules/always.md; cd rules && cat always.md"; passed
}
