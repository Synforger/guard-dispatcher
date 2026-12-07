#!/usr/bin/env bats
# agent-hooks/claude-code/code_writes/python.py (read through area-guard.py) — what the guard takes a
# file of Python to write: a name followed to the values it was given however long the chain runs,
# the words the command hands the file read as the code takes them, and the ordinary shapes of code
# (a dataclass, a function handed on, a date's `replace`) that write nothing.
#
# A throwaway HOME holds a company folder, the tickets folder outside every area, a transcript the
# guard keeps, and the tool repository the session works in.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
TRANSCRIPT_REASON="an order for a send is judged from it"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    PLACE="${H}/platform/state/claude-pwa-client/tickets"
    TRANSCRIPT="${H}/.claude/projects/-w/abc.jsonl"
    mkdir -p "${H}/org/clients/acme/received" "${TOOL}/scripts" "${PLACE}" "${GUARD_CONFIG_DIR}" \
        "$(dirname "${TRANSCRIPT}")"
    : > "${TRANSCRIPT}"
    git init -q "${TOOL}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    printf '%s\n' 'company ~/org' 'client  ~/org/clients/acme' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
}

bash_call() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${TOOL}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
says() { [[ "${output}" == *"$1"* ]] || { echo "${output}"; return 1; }; }

# script <path> <text> — write a file of code (the path relative to the tool repository).
script() { mkdir -p "$(dirname "${TOOL}/$1")"; printf '%s\n' "$2" > "${TOOL}/$1"; }

# --- a name given a value many times -----------------------------------------------------------------

# many_values <a value for the 500th> — a file of code that gives one name 1000 values, each of them
# the name itself with a piece put on (`path = path + "a"`), and writes through the name. Each value
# names the name, so the values were read one inside the other, as deep as the file is long.
many_values() {
    local value i
    {
        printf 'path = "out"\n'
        for i in $(seq 1 1000); do
            value='path + "a"'
            [ "${i}" -eq 500 ] && [ -n "${1:-}" ] && value="\"$1\""
            printf 'path = %s\n' "${value}"
        done
        printf 'open(path, "w").write("x")\n'
    } > "${TOOL}/many.py"
}

@test "python reader: a file that gives one name 1000 values is read whole" {
    many_values
    bash_call "python3 many.py"; passed
    many_values "${TRANSCRIPT}"
    bash_call "python3 many.py"; denied
}

# --- a long chain of names, and a long sum -------------------------------------------------------------

# name_chain <what the first name is given> — a file of code that gives 1500 names one after the
# other (`a1 = a0`, `a2 = a1`, ...) and writes through the last. Each name stands for the one before,
# so the names were followed one inside the other, as deep as the chain is long.
name_chain() {
    local i
    {
        printf 'a0 = %s\n' "$1"
        for i in $(seq 1 1500); do
            printf 'a%d = a%d\n' "${i}" "$((i - 1))"
        done
        printf 'open(a1500, "w").write("x")\n'
    } > "${TOOL}/chain.py"
}

# long_sum <the last piece> — a file of code that puts 500 strings together with `+` and writes
# through the result. The sum nests to the left, one level per piece.
long_sum() {
    local i
    {
        printf 'path = "out"'
        for i in $(seq 1 500); do
            printf ' + "a"'
        done
        printf ' + %s\nopen(path, "w").write("x")\n' "$1"
    } > "${TOOL}/sum.py"
}

# long_path <the last piece> — a file of code that joins a path with 500 `/` and writes through it.
long_path() {
    local i
    {
        printf 'from pathlib import Path\npath = Path("out")'
        for i in $(seq 1 500); do
            printf ' / "a"'
        done
        printf ' / %s\nopen(path, "w").write("x")\n' "$1"
    } > "${TOOL}/path.py"
}

@test "python reader: a chain of 1500 names is followed to what the first is given" {
    name_chain '"out"'
    bash_call "python3 chain.py"; passed
    name_chain "\"${TRANSCRIPT}\""
    bash_call "python3 chain.py"; denied
}

@test "python reader: a chain of 1500 names is followed when the file is handed the transcript's folder" {
    name_chain '"out"'
    bash_call "python3 chain.py $(dirname "${TRANSCRIPT}")"; passed
    name_chain "\"${TRANSCRIPT}\""
    bash_call "python3 chain.py $(dirname "${TRANSCRIPT}")"; denied
}

@test "python reader: a sum of 500 strings is read whole" {
    long_sum '"b"'
    bash_call "python3 sum.py"; passed
    long_sum "\"${TRANSCRIPT}\""
    bash_call "python3 sum.py"; denied
}

@test "python reader: a path joined with 500 slashes is read whole" {
    long_path '"b"'
    bash_call "python3 path.py"; passed
    long_path "\"${TRANSCRIPT}\""
    bash_call "python3 path.py"; denied
}
