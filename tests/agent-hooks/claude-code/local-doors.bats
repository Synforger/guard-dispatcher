#!/usr/bin/env bats
# agent-hooks/claude-code/local_doors.py (through area-guard.py) — an endpoint of this machine that
# a line of destinations.txt gives to an area is reached only by a session that may read the area,
# and marks it; one given to `unmarked` is read by everyone and written only by a session that has
# read inside no area.
#
# A throwaway HOME holds a company folder and a folder in no area. Port 3457 is the company's,
# port 3456 is everyone's with its ways of making credentials blocked.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
MINE="http://127.0.0.1:3456/api/v1"
THEIRS="http://127.0.0.1:3457/api/v1"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org" "${H}/work" "${GUARD_CONFIG_DIR}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    printf 'quarterly planning keeps the bench schedule\n' > "${H}/org/plan.md"
    printf 'key\n' > "${H}/work/bot.key"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    doors
}

# doors [line ...] — the destination lines, with any given ahead of the two doors.
doors() {
    printf '%s\n' "$@" 'local:3456/api/v*/login block' 'local:3456/* unmarked' 'local:3457/* company' '* outside' \
        > "${GUARD_CONFIG_DIR}/destinations.txt"
}

# as <session> <work folder> — who makes the calls that follow.
as() { SESSION="$1"; FOLDER="${H}/$2"; }
# a session that works in no area, and one of the company's that has read there
personal() { as personal work; }
marked() {
    as marked org
    mkdir -p "${AREA_GUARD_STATE}"
    printf '{"areas": ["company"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/marked.json"
}

call() {
    local event
    event="$(jq -n --arg s "${SESSION}" --arg t "$1" --argjson i "$2" --arg c "${FOLDER}" \
        '{session_id: $s, tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    GUARD_WORK_FOLDER="${FOLDER}" run python3 "${HOOK}" <<< "${event}"
}
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }
fetch() { call WebFetch "$(jq -n --arg u "$1" '{url: $u, prompt: "list the tasks"}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
# A refusal is told apart by its reason: a destinations.txt that cannot be read refuses every send too.
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* && "${output}" == *"$1"* ]]; }
NOT_READABLE="this call reads inside company"
NOT_WRITABLE="written only by a session that has read inside no area"
BLOCKED="is blocked for sending and reading"
marks() { jq -r '.areas | join(",")' "${AREA_GUARD_STATE}/${SESSION}.json" 2>/dev/null || true; }

# all_denied <reason> <command ...>
all_denied() {
    local reason="$1" command
    shift
    for command in "$@"; do
        bash_call "${command}"
        denied "${reason}" || { echo "not refused: ${command}"; echo "${output}"; return 1; }
    done
}

all_pass() {
    local command
    for command in "$@"; do
        bash_call "${command}"
        passed || { echo "refused: ${command}"; echo "${output}"; return 1; }
    done
}

# --- an endpoint an area keeps ------------------------------------------------------------

@test "area door: a session that may not read the area is refused, a read and a send alike, and is not marked" {
    personal
    all_denied "${NOT_READABLE}" "curl ${THEIRS}/tasks/all" "curl -X PUT ${THEIRS}/projects/1/tasks -d title=x" "http GET :3457/api/v1/tasks/all" \
        "websocat ws://127.0.0.1:3457/api/v1/ws"
    fetch "${THEIRS}/tasks/all"; denied "${NOT_READABLE}"
    [ -z "$(marks)" ]
}

@test "area door: by every name the port answers to" {
    personal
    all_denied "${NOT_READABLE}" "curl http://localhost:3457/api/v1/tasks/all" "curl 'http://[::1]:3457/api/v1/tasks/all'" \
        "curl http://127.1:3457/api/v1/tasks/all" \
        "curl --resolve a.example:3457:127.0.0.1 http://a.example:3457/api/v1/tasks/all" \
        "python3 -c 'import urllib.request as u; u.urlopen(\"http://127.1:3457/api/v1/tasks/all\")'"
    fetch "http://127.1:3457/api/v1/tasks/all"; denied "${NOT_READABLE}"
}

@test "area door: a session that may read the area passes, and the call marks it" {
    as reader org
    bash_call "curl ${THEIRS}/tasks/all"
    passed
    [ "$(marks)" = company ]
    all_pass "curl -X PUT ${THEIRS}/projects/1/tasks -d title=x" "curl http://127.1:3457/api/v1/tasks/all"
}

@test "area door: with no work folder named the call passes and marks, as a read of the area's folder does" {
    SESSION=free FOLDER="${H}/work"
    local event
    event="$(jq -n --arg c "curl ${THEIRS}/tasks/all" --arg d "${FOLDER}" \
        '{session_id: "free", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    passed
    [ "$(marks)" = company ]
}

# --- an endpoint only a session with no marks writes --------------------------------------

@test "unmarked door: a session with a mark is refused every way of writing" {
    marked
    all_denied "${NOT_WRITABLE}" "curl -X PUT ${MINE}/projects/1/tasks -d title=x" "curl -X POST ${MINE}/tasks/1" "curl -XDELETE ${MINE}/tasks/1" "curl -X PATCH ${MINE}/tasks/1" \
        "curl -d title=x ${MINE}/tasks/1" "curl -T ${H}/work/bot.key ${MINE}/tasks/1" \
        "wget --method=DELETE ${MINE}/tasks/1" "wget --post-data x ${MINE}/tasks/1" "http DELETE ${MINE}/tasks/1"
}

@test "unmarked door: and by every name the port answers to, and from code" {
    marked
    all_denied "${NOT_WRITABLE}" "curl -X PUT http://localhost:3456/api/v1/tasks/1 -d x" "curl -X PUT 'http://[::1]:3456/api/v1/tasks/1' -d x" \
        "curl -X PUT http://127.1:3456/api/v1/tasks/1 -d x" \
        "curl -X PUT --resolve a.example:3456:127.0.0.1 http://a.example:3456/api/v1/tasks/1 -d x" \
        "python3 -c 'import urllib.request as u; u.urlopen(u.Request(\"${MINE}/tasks/1\", method=\"DELETE\"))'"
}

@test "unmarked door: a session with a mark reads it" {
    marked
    all_pass "curl ${MINE}/tasks/all" "curl -I ${MINE}/tasks/all" "curl -X GET ${MINE}/tasks/1" "wget -qO- ${MINE}/tasks/all" \
        "curl http://127.1:3456/api/v1/tasks/all" "curl -H \"Authorization: Bearer \$(cat ${H}/work/bot.key)\" ${MINE}/tasks/all"
    fetch "${MINE}/tasks/all"; passed
}

@test "unmarked door: a session with no mark reads and writes it, and stays with none" {
    personal
    all_pass "curl -X PUT -H \"Authorization: Bearer \$(cat ${H}/work/bot.key)\" ${MINE}/projects/1/tasks -d '{\"title\": \"x\"}'" \
        "curl -X POST ${MINE}/tasks/1 -d title=x" "curl -XDELETE ${MINE}/tasks/1" "curl ${MINE}/tasks/all" \
        "curl -X PUT ${MINE}/projects/1/tasks -d \"\$BODY\"" "launchctl kickstart -k gui/501/com.example.board"
    fetch "${MINE}/tasks/all"; passed
    [ -z "$(marks)" ]
}

@test "unmarked door: what the call itself reads counts" {
    as fresh org
    all_denied "${NOT_WRITABLE}" "cat ${H}/org/plan.md | curl -X PUT ${MINE}/tasks/1 -d @-" \
        "curl ${THEIRS}/tasks/all | curl -X PUT ${MINE}/tasks/1 -d @-"
}

@test "unmarked door: a blocked path above it stays blocked, to a read as well, by every name" {
    personal
    all_denied "${BLOCKED}" "curl -X POST ${MINE}/login" "curl ${MINE}/login" "curl -X POST http://127.1:3456/api/v1/login -d x" \
        "curl -X POST ${MINE}//login/" "curl -X POST http://localhost:3456/api/v2/login"
}

@test "unmarked door: the lines that block making credentials leave the daily reads and writes of tasks" {
    local at='local:3456/api/v*'
    doors "${at}/register block" "${at}/user/confirm block" "${at}/user/password* block" "${at}/user/token* block" \
        "${at}/tokens* block" "${at}/oauth/* block" "${at}/auth/openid/* block" "${at}/shares/*/auth block" \
        "${at}/projects/*/shares* block" "${at}/user/bots* block" "${at}/user/settings/token/* block" \
        "${at}/user/settings/email* block" "${at}/user/settings/totp* block" "${at}/user/deletion/* block" "${at}/admin/* block"
    personal
    all_denied "${BLOCKED}" "curl -X PUT ${MINE}/tokens -d x" "curl -X POST ${MINE}/user/token" "curl -X POST ${MINE}/user/password -d x"
    all_pass "curl ${MINE}/user" "curl ${MINE}/tasks" "curl ${MINE}/tasks/1" "curl -X POST ${MINE}/tasks/1 -d title=x" \
        "curl ${MINE}/projects" "curl ${MINE}/projects/1/views/4/tasks" "curl -X PUT ${MINE}/projects/1/tasks -d title=x" \
        "curl -X PUT ${MINE}/tasks/1/comments -d comment=x" "curl -X PUT ${MINE}/tasks/1/labels -d label_id=2" \
        "curl -X POST ${MINE}/projects/1/views/4/buckets/2/tasks -d task_id=1"
}

# --- the lines ------------------------------------------------------------------------------

@test "doors: \`unmarked\` on anything but an endpoint of this machine stops every send until it is fixed" {
    printf '%s\n' 'host:example.com unmarked' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    personal
    bash_call "curl -d x http://example.com/a"
    denied "\`unmarked\` stands only on a \`local:\` line"
}

@test "doors: an area's own destinations.txt gives an endpoint to the area too" {
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    printf 'local:3457/* company\n' > "${GUARD_CONFIG_DIR}/areas/company/destinations.txt"
    personal
    bash_call "curl ${THEIRS}/tasks/all"
    denied "${NOT_READABLE}"
}
