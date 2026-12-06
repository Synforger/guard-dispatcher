#!/usr/bin/env bats
# agent-hooks/claude-code/calls/own_programs.py (through area-guard.py) — a program of the guard's own clone
# that is tracked there and holds the bytes `origin/develop` holds for its path is run, not read as some
# other program's code; every other file a command runs is read as before.
#
# A throwaway HOME holds a copy of the guard as a clone (a bare origin with `develop`), a platform root
# with the tickets folder, and the tool repository the session works in. The program in the clone writes
# into the tickets folder, so a call that reads it is refused and one that does not passes.

load ../../_internal/helpers

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    PLACE="${H}/platform/state/claude-pwa-client/tickets"
    CLONE="${H}/guard"
    HOOK="${CLONE}/agent-hooks/claude-code/area-guard.py"
    mkdir -p "${TOOL}" "${PLACE}" "${GUARD_CONFIG_DIR}" "${CLONE}/scripts"
    git init -q "${TOOL}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    printf '%s\n' 'company ~/org' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mkdir -p "${H}/org"
    cp -R "${GUARD_ROOT}/agent-hooks" "${GUARD_ROOT}/_common" "${GUARD_ROOT}/git-hooks" "${GUARD_ROOT}/scanners" "${CLONE}/"
    find "${CLONE}" -name __pycache__ -prune -exec rm -rf {} +
    printf '%s\n' "${FIX}" > "${CLONE}/scripts/fix.py"
    git init -q -b develop "${CLONE}"
    git init -q --bare "${H}/origin.git"
    git -C "${CLONE}" remote add origin "${H}/origin.git"
    git -C "${CLONE}" add -A
    git -C "${CLONE}" -c user.name=t -c user.email=t@example.com commit -q -m init
    git -C "${CLONE}" push -q origin develop
}

# The program the clone holds: it moves a file out of the tickets folder.
FIX='from pathlib import Path
import shutil
TICKETS = Path.home() / "platform/state/claude-pwa-client/tickets"
def main():
    shutil.move(str(TICKETS / "t-1.jsonl"), "/tmp/elsewhere")
    (TICKETS / "t-2.jsonl").unlink()
main()'

bash_call() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${TOOL}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "own programs: a program the clone holds as origin/develop does is run without being read" {
    bash_call "python3 ${CLONE}/scripts/fix.py"
    passed
}

@test "own programs: the same program is run without being read when named by a link outside the clone" {
    ln -s "${CLONE}/scripts/fix.py" "${H}/link.py"
    bash_call "python3 ${H}/link.py"
    passed
}

@test "own programs: a program changed in the clone since origin/develop is read" {
    printf '# changed\n' >> "${CLONE}/scripts/fix.py"
    bash_call "python3 ${CLONE}/scripts/fix.py"
    denied
}

@test "own programs: a program committed only in the clone is read" {
    printf '# changed\n' >> "${CLONE}/scripts/fix.py"
    git -C "${CLONE}" -c user.name=t -c user.email=t@example.com commit -q -am local
    bash_call "python3 ${CLONE}/scripts/fix.py"
    denied
}

@test "own programs: a file in the clone that git does not track is read" {
    printf '%s\n' "${FIX}" > "${CLONE}/scripts/new.py"
    bash_call "python3 ${CLONE}/scripts/new.py"
    denied
}

@test "own programs: a file in the clone that origin/develop does not hold is read" {
    printf '%s\n' "${FIX}" > "${CLONE}/scripts/new.py"
    git -C "${CLONE}" add scripts/new.py
    bash_call "python3 ${CLONE}/scripts/new.py"
    denied
}

@test "own programs: a link in the clone to a file outside it is read" {
    printf '%s\n' "${FIX}" > "${H}/outside.py"
    ln -s "${H}/outside.py" "${CLONE}/scripts/out.py"
    git -C "${CLONE}" add scripts/out.py
    git -C "${CLONE}" -c user.name=t -c user.email=t@example.com commit -q -m link
    git -C "${CLONE}" push -q origin develop
    bash_call "python3 ${CLONE}/scripts/out.py"
    denied
}

@test "own programs: a file of the same name and bytes outside the clone is read" {
    printf '%s\n' "${FIX}" > "${TOOL}/fix.py"
    bash_call "python3 fix.py"
    denied
}
