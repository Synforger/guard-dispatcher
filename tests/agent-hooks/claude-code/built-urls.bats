#!/usr/bin/env bats
# agent-hooks/claude-code/built_urls.py (through area-guard.py) — a `block` line for an endpoint of this
# machine also holds for Python code that puts the address together as it runs: a port that is not in
# the text reaches the blocked path of any port.
#
# A throwaway HOME with three blocked paths; every call feeds the hook the JSON Claude Code sends
# before a tool runs.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/repos/tool" "${GUARD_CONFIG_DIR}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    unset AGENT_PLATFORM_ROOT GUARD_WORK_FOLDER
    printf '%s\n' 'local:8765/pty/* block' 'local:8765/tickets block' 'local:8765/tickets/* block' '* outside' \
        > "${GUARD_CONFIG_DIR}/destinations.txt"
}

bash_call() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${H}/repos/tool" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# python_code <line ...> — the lines as a heredoc fed to python3, which opens a connection.
python_code() { bash_call "$(printf '%s\n' "python3 - <<'EOF'" 'import os, sys, urllib.request' "$@" EOF)"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
blocked() { [ "${status}" -eq 0 ] && [[ "${output}" == *"is blocked for sending and reading"* ]]; }

# each <verdict> <one line of Python ...> — judge each line on its own, naming every one that differs.
each() {
    local verdict="$1" code wrong=0
    shift
    for code in "$@"; do
        python_code "${code}"
        "${verdict}" || { echo "not ${verdict}: ${code}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

@test "built urls: a port that is not in the text reaches the blocked path of any port" {
    each blocked \
        'port = sys.argv[1]; urllib.request.urlopen(f"http://127.0.0.1:{port}/tickets")' \
        'port = 8765; urllib.request.urlopen("http://localhost:%d/pty/x" % port)' \
        'port = 8765; urllib.request.urlopen("http://127.0.0.1:" + str(port) + "/tickets/1/answer")' \
        'urllib.request.urlopen(f"http://127.0.0.1:{os.environ['\''PORT'\'']}/tickets")' \
        'port = sys.argv[1]; urllib.request.urlopen("http://[::1]:{}/tickets/7".format(port))' \
        'port = sys.argv[1]; urllib.request.urlopen(f"http://127.0.0.1:{port}/tickets/{sys.argv[2]}/answer")' \
        'urllib.request.urlopen("ws://localhost:{port}//pty/1".format(port=sys.argv[1]))'
}

@test "built urls: a path that is not in the text is taken for blocked only when the code names a blocked one" {
    each blocked \
        'base = f"http://127.0.0.1:{sys.argv[1]}"; urllib.request.urlopen(base + "/tickets")' \
        'base = "http://127.0.0.1:" + sys.argv[1]; urllib.request.urlopen(f"{base}/pty/1")' \
        'urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/{sys.argv[2]}" if sys.argv[2:] else "/tickets")'
    each passed \
        'base = f"http://127.0.0.1:{sys.argv[1]}"; urllib.request.urlopen(base + "/health")' \
        'urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/{sys.argv[2]}")' \
        'base = f"http://127.0.0.1:{sys.argv[1]}"; print(open("/srv/tickets_to_deck.py").read(), base)'
}

@test "built urls: a path no line blocks, another machine and a port in the text are read as before" {
    each passed \
        'urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/health")' \
        'urllib.request.urlopen(f"http://api.example.com:{sys.argv[1]}/tickets")' \
        'urllib.request.urlopen("http://127.0.0.1:9999/tickets")' \
        'urllib.request.urlopen(f"http://127.0.0.1:9999/tickets/{sys.argv[1]}")' \
        'print("served at http://127.0.0.1:9999, the list is under /tickets")' \
        'urllib.request.urlopen("http://localhost:9999."); print("/tickets")'
    each blocked \
        'urllib.request.urlopen("http://127.0.0.1:8765/tickets")'
}

@test "built urls: a file of code and a shell's variable are read the same way" {
    printf '%s\n' 'import sys, urllib.request' 'urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[2]}/tickets")' \
        > "${H}/repos/tool/move.py"
    bash_call "python3 move.py --port 8765"
    blocked
    bash_call "python3 -c \"import urllib.request as u; u.urlopen('http://127.0.0.1:\$PORT/tickets')\""
    blocked
    # Code that only computes holds its addresses as text.
    bash_call "python3 -c \"import sys; print(f'http://127.0.0.1:{sys.argv[1]}/tickets')\""
    passed
}
