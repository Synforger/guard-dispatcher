#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + service_reads/ — the notes of a meeting are the company's to
# read when every event they are attached to had only the company's people invited; every other one
# stays the hub's. And scripts/google_calendar_token.py, which makes the token the calendar is read with.
#
# A throwaway HOME holds a company with the hub that gathers it. The company keeps two lists of the
# same Drive search, `guests inside` placed in the company and `guests outside` in the hub. A fake
# `rclone` answers the Drive's search, and a fake Google on this machine (meeting-guests/fake_google.py)
# the Calendar API, both from files a test writes. Nothing reaches the real ones.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
TOKEN_SCRIPT="${GUARD_ROOT}/scripts/google_calendar_token.py"
FAKE_GOOGLE="${GUARD_ROOT}/tests/agent-hooks/claude-code/meeting-guests/fake_google.py"
DRIVE_READ="mcp__claude_ai_Google_Drive__read_file_content"
OWNER="owner@example.com"
ANN="ann@example.com"
EVE="eve@elsewhere.test"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    HUB="${H}/org/hub"
    DEV="${H}/org/dev"      # a tab that reads inside the company and not inside the hub
    mkdir -p "${HUB}" "${DEV}" "${H}/bin" "${H}/google"
    export HOME="${H}"
    setup_words
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER RCLONE_CONFIG
    COMPANY="${GUARD_CONFIG_DIR}/areas/company"
    TOKEN="${H}/agent-platform/secrets/guard-dispatcher/google-calendar.json"
    SESSIONS=0
    mkdir -p "${COMPANY}/lists" "$(dirname "${TOKEN}")"
    printf 'company ~/org\nhub ~/org/hub\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    cat > "${COMPANY}/reads.txt" <<'LINES'
mcp__*Google_Drive__*   hub       fileId=@meetings-outside
mcp__*Google_Drive__*   company   fileId=@meetings-inside
rclone:fakedrive        hub       path=@meetings-outside
rclone:fakedrive        company   path=@meetings-inside
LINES
    local side
    for side in inside outside; do
        printf "remote fakedrive\nquery name contains 'Notes'\nguests %s\n" "${side}" > "${COMPANY}/lists/meetings-${side}.drive"
    done
    printf '# the domains of the company, an alias too\nexample.com\nalias.example.org\n' > "${COMPANY}/domains.txt"
    printf '%s\n%s\nbob@alias.example.org\n' "${OWNER}" "${ANN}" > "${COMPANY}/people.txt"
    printf '#!/bin/bash\ncat "${HOME}/drive.json"\n' > "${H}/bin/rclone"
    chmod +x "${H}/bin/rclone"
    export PATH="${H}/bin:${PATH}"
    drive doc1 "Standup - Notes"
    printf '{"client_id": "client-1", "client_secret": "secret-1", "refresh_token": "refresh-1"}\n' > "${TOKEN}"
    python3 "${FAKE_GOOGLE}" "${H}/google" > "${H}/google.port" 3>&- &
    GOOGLE_PID=$!
    wait_for "${H}/google.port" '[0-9]'
    export GUARD_GOOGLE_URL="http://127.0.0.1:$(cat "${H}/google.port")"
}

teardown() {
    kill "${GOOGLE_PID}" 2>/dev/null || true
    [ -z "${SCRIPT_PID:-}" ] || kill "${SCRIPT_PID}" 2>/dev/null || true
    record_test_duration
}

# wait_for <file> <pattern> — until a program running beside the test has written it.
wait_for() {
    local _
    for _ in $(seq 100); do
        grep -q -- "$2" "$1" 2>/dev/null && return 0
        sleep 0.05
    done
    return 1
}
# drive <id> <name> [<id> <name>]... — the files the Drive's search finds.
drive() {
    jq -n '[range(0; $ARGS.positional | length; 2) | {id: $ARGS.positional[.], name: $ARGS.positional[. + 1]}]' \
        --args "$@" > "${H}/drive.json"
}
# event <file id> <address>... — an event the token's owner organized, with the file attached.
event() {
    local file="$1"
    shift
    jq -cn --arg file "${file}" --arg owner "${OWNER}" \
        '{attachments: [{fileId: $file}], organizer: {email: $owner, self: true}, attendees: [$ARGS.positional[] | {email: .}]}' \
        --args "$@"
}
# calendar <event>... — what the calendar holds from now on, with no table of it kept.
calendar() {
    { [ "$#" -eq 0 ] || printf '%s\n' "$@"; } | jq -s . > "${H}/google/events.json"
    rm -rf "${GUARD_CORPUS_CACHE}/calendar"
}
# refuse <reason> <message> — the Calendar API answers every request with this error.
refuse() {
    jq -n --arg r "$1" --arg m "$2" '{error: {code: 403, message: $m, errors: [{reason: $r}]}}' > "${H}/google/refusal.json"
}
# aged <table> <seconds> — the kept table (drive/*.json, calendar/events.json) was built that long ago.
aged() {
    local table
    for table in "${GUARD_CORPUS_CACHE}"/$1; do
        jq --argjson at "$(( $(date +%s) - $2 ))" '.fetched_at = $at' "${table}" > "${table}.new" && mv "${table}.new" "${table}"
    done
}
listings() { grep -c '^GET ' "${H}/google/log" 2>/dev/null || true; }

as() { export GUARD_WORK_FOLDER="$1"; }
call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}" --arg s "${3:-s1}" \
        '{session_id: $s, tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
marks() { jq -r '.areas | join(",")' "${AREA_GUARD_STATE}/$1.json" 2>/dev/null; }
passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

# placed <area> <file id> — the hub's tab, which may read both, reads the file and is marked with the
# area alone.
placed() {
    as "${HUB}"
    SESSIONS=$((SESSIONS + 1))
    call "${DRIVE_READ}" "{\"fileId\": \"$2\"}" "hub${SESSIONS}"
    passed || { echo "refused: ${output}"; return 1; }
    [ "$(marks "hub${SESSIONS}")" = "$1" ] || { echo "$2 is marked '$(marks "hub${SESSIONS}")', not '$1'"; return 1; }
}
inside() { placed company "$1"; }
outside() { placed hub "$1"; }
# from_dev <file id> — the tab that reads inside the company only asks for the file.
from_dev() {
    as "${DEV}"
    SESSIONS=$((SESSIONS + 1))
    call "${DRIVE_READ}" "{\"fileId\": \"$1\"}" "dev${SESSIONS}"
}

@test "meeting guests: the notes of a meeting with only the company's people are the company's" {
    calendar "$(event doc1 "${OWNER}" "${ANN}" Bob@Alias.Example.org)"
    inside doc1
    from_dev doc1
    passed
    [ "$(marks "dev${SESSIONS}")" = "company" ]
    # the two lists share the one reading of the calendar, which is kept for the next call
    [ "$(listings)" -eq 1 ]
}

@test "meeting guests: one address from outside keeps the notes the hub's" {
    calendar "$(event doc1 "${OWNER}" "${ANN}" "${EVE}")"
    outside doc1
    from_dev doc1
    denied
    [[ "${output}" == *"this call reads inside hub"* ]]
    [[ "${output}" != *"cannot be checked"* ]]
}

@test "meeting guests: a room is no guest, whatever its domain" {
    calendar "$(event doc1 "${OWNER}" "${ANN}" | jq -c '.attendees += [{email: "room@resource.elsewhere.test", resource: true}]')"
    inside doc1
}

@test "meeting guests: guests hidden from a reader who did not organize the meeting may be from outside" {
    local hidden
    hidden="$(event doc1 "${OWNER}" "${ANN}" | jq -c '.guestsCanSeeOtherGuests = false')"
    calendar "$(jq -c --arg a "${ANN}" '.organizer = {email: $a}' <<< "${hidden}")"
    outside doc1
    # the one who organized it sees them all
    calendar "${hidden}"
    inside doc1
}

@test "meeting guests: a guest list left out, cut short, with nobody on it or with unnamed guests is outside" {
    local whole change
    whole="$(event doc1 "${OWNER}" "${ANN}")"
    for change in 'del(.attendees)' '.attendeesOmitted = true' \
        '.attendees = [{email: "room@example.com", resource: true}]' '.attendees[1].additionalGuests = 2' \
        'del(.attendees[1].email)'; do
        calendar "$(jq -c "${change}" <<< "${whole}")"
        outside doc1 || { echo "after: ${change}"; return 1; }
    done
}

@test "meeting guests: an address at the company's domain that people.txt does not name is outside" {
    calendar "$(event doc1 "${OWNER}" everyone@example.com)"
    outside doc1
    # and a person it names, at a domain domains.txt does not, is outside too
    printf '%s\n' "${EVE}" >> "${COMPANY}/people.txt"
    calendar "$(event doc1 "${OWNER}" "${EVE}")"
    outside doc1
}

@test "meeting guests: an organizer from outside who is not on the guest list is outside" {
    calendar "$(event doc1 "${OWNER}" "${ANN}" | jq -c --arg e "${EVE}" '.organizer = {email: $e}')"
    outside doc1
}

@test "meeting guests: notes no event has attached are outside" {
    calendar "$(event another "${OWNER}" "${ANN}")"
    outside doc1
    calendar
    outside doc1
}

@test "meeting guests: of two events with the notes, one with a guest from outside keeps them the hub's" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")" "$(event doc1 "${OWNER}" "${ANN}")"
    inside doc1
    calendar "$(event doc1 "${OWNER}" "${ANN}")" "$(event doc1 "${OWNER}" "${EVE}")"
    outside doc1
    calendar "$(event doc1 "${OWNER}" "${EVE}")" "$(event doc1 "${OWNER}" "${ANN}")"
    outside doc1
}

@test "meeting guests: every page of the calendar is read" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    event doc1 "${OWNER}" "${EVE}" | jq -s . > "${H}/google/events-2.json"
    outside doc1
    [ "$(listings)" -eq 2 ]
}

@test "meeting guests: a file the search does not find is on neither list, and the calendar is not read for it" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    from_dev quarterly-plan
    passed
    [ -z "$(marks "dev${SESSIONS}")" ]
    [ ! -f "${H}/google/log" ]
}

@test "meeting guests: an rclone path is the company's only when every file of that name is" {
    drive doc1 "Standup - Notes" doc2 "Standup - Notes"
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    as "${DEV}"
    call Bash '{"command": "rclone cat \"fakedrive:Meet/Standup - Notes.txt\""}' d1
    denied
    [[ "${output}" == *"reads inside hub"* ]]
    calendar "$(event doc1 "${OWNER}" "${ANN}")" "$(event doc2 "${OWNER}" "${ANN}")"
    call Bash '{"command": "rclone cat \"fakedrive:Meet/Standup - Notes.txt\""}' d2
    passed
    [ "$(marks d2)" = "company" ]
}

@test "meeting guests: a calendar table older than the Drive's is not used: the inside list is empty" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    inside doc1
    refuse backendError "Backend Error"
    aged 'drive/*.json' 120
    aged calendar/events.json 30
    inside doc1     # newer than the Drive's table: the kept one answers, and Google is not asked
    aged 'drive/*.json' 30
    aged calendar/events.json 120
    outside doc1
}

@test "meeting guests: a calendar table past ten minutes is read again, and not used when it cannot be" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    inside doc1
    event doc1 "${OWNER}" "${EVE}" | jq -s . > "${H}/google/events.json"    # a guest invited since
    aged 'drive/*.json' 900
    aged calendar/events.json 590
    inside doc1
    aged calendar/events.json 610
    outside doc1
    event doc1 "${OWNER}" "${ANN}" | jq -s . > "${H}/google/events.json"
    aged 'drive/*.json' 900
    aged calendar/events.json 590
    refuse backendError "Backend Error"
    outside doc1    # the table read last says a guest from outside
    jq '.events[0][1] = [.events[0][1][0]]' "${GUARD_CORPUS_CACHE}/calendar/events.json" > "${H}/own.json"
    cp "${H}/own.json" "${GUARD_CORPUS_CACHE}/calendar/events.json"
    inside doc1
    aged calendar/events.json 610
    outside doc1
}

@test "meeting guests: without domains.txt or people.txt the inside list is empty" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    local missing
    for missing in domains.txt people.txt; do
        inside doc1
        mv "${COMPANY}/${missing}" "${H}/kept"
        outside doc1
        from_dev doc1
        denied
        [[ "${output}" == *"reads inside hub"* ]]
        [[ "${output}" == *"the area's ${missing} is missing"* ]]
        mv "${H}/kept" "${COMPANY}/${missing}"
    done
}

@test "meeting guests: without a token that can be read the notes are all the hub's, and nothing else is refused" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    rm "${TOKEN}"
    outside doc1
    from_dev quarterly-plan
    passed
    from_dev doc1
    denied
    [[ "${output}" == *"there is no Calendar token"* ]]
    echo '{' > "${TOKEN}"
    outside doc1
    echo '{"client_id": "client-1"}' > "${TOKEN}"
    outside doc1
    from_dev doc1
    [[ "${output}" == *"lacks one of client_id, client_secret, refresh_token"* ]]
}

@test "meeting guests: a calendar Google refuses or does not answer leaves the notes the hub's, and says why" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    refuse accessNotConfigured "Google Calendar API has not been used in project 1 before or it is disabled."
    outside doc1
    from_dev doc1
    denied
    [[ "${output}" == *"the Calendar API is not enabled"* ]]
    [[ "${output}" == *"accessNotConfigured"* ]]
    sed -i.bak 's/refresh-1/revoked/' "${TOKEN}"
    from_dev doc1
    [[ "${output}" == *"invalid_grant"* ]]
    mv "${TOKEN}.bak" "${TOKEN}"
    kill "${GOOGLE_PID}"
    wait "${GOOGLE_PID}" 2>/dev/null || true
    outside doc1
    from_dev doc1
    [[ "${output}" == *"Google could not be reached"* ]]
}

@test "meeting guests: a guests line that says neither inside nor outside breaks the list: the notes are the hub's" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    printf "remote fakedrive\nquery name contains 'Notes'\nguests everyone\n" > "${COMPANY}/lists/meetings-outside.drive"
    from_dev doc1
    denied
    [[ "${output}" == *"reads inside hub"* ]]
    [[ "${output}" == *"guests inside|outside"* ]]
}

@test "meeting guests: only an address of this machine can stand in for Google, so a token goes nowhere else" {
    local stand_in
    for stand_in in "http://127.0.0.1:80@elsewhere.test" "http://127.0.0.1.elsewhere.test:80" "https://elsewhere.test"; do
        run env GUARD_GOOGLE_URL="${stand_in}" PYTHONPATH="${GUARD_ROOT}/agent-hooks/claude-code:${GUARD_ROOT}/_common" \
            python3 -c 'from service_reads import calendar_api as c; print(c.address(c.TOKEN_HOST, "/token"))'
        [ "${output}" = "https://oauth2.googleapis.com/token" ] || { echo "${stand_in} -> ${output}"; return 1; }
    done
}

# sign_in — run the token script beside the test and play the browser's part: Google sends it
# back to the script with a code.
sign_in() {
    printf '[fakedrive]\ntype = drive\nclient_id = client-1\nclient_secret = secret-1\n' > "${H}/rclone.conf"
    RCLONE_CONFIG="${H}/rclone.conf" python3 "${TOKEN_SCRIPT}" --no-browser > "${H}/script.out" 2>&1 3>&- &
    SCRIPT_PID=$!
    wait_for "${H}/script.out" 'Waiting for the sign-in'
    local url back state
    url="$(grep -o 'https://accounts.google.com[^ ]*' "${H}/script.out")"
    back="$(python3 -c 'import sys, urllib.parse as u; q = dict(u.parse_qsl(u.urlsplit(sys.argv[1]).query)); print(q["redirect_uri"])' "${url}")"
    state="$(python3 -c 'import sys, urllib.parse as u; q = dict(u.parse_qsl(u.urlsplit(sys.argv[1]).query)); print(q["state"])' "${url}")"
    [[ "${url}" == *"calendar.readonly"* && "${url}" == *"access_type=offline"* ]]
    # a request that does not carry the sign-in's state is not taken
    [ "$(curl -s --noproxy '*' -o /dev/null -w '%{http_code}' "${back}?code=code-1&state=guessed")" = 404 ]
    curl -s --noproxy '*' -o /dev/null "${back}?code=code-1&state=${state}"
}

@test "google_calendar_token: one sign-in keeps a token only its user reads, and reads the calendar with it" {
    calendar "$(event doc1 "${OWNER}" "${ANN}")"
    rm -rf "${H}/agent-platform"
    sign_in
    wait "${SCRIPT_PID}"
    run cat "${H}/script.out"
    [[ "${output}" == *"Kept the token: ${TOKEN} (keys: client_id, client_secret, refresh_token)"* ]]
    [[ "${output}" == *"Read the calendar: 1 events with an attached file (1 files)"* ]]
    [[ "${output}" != *"secret-1"* && "${output}" != *"refresh-1"* && "${output}" != *"${ANN}"* ]]
    [[ "$(ls -l "${TOKEN}")" == "-rw-------"* ]]
    inside doc1
}

@test "google_calendar_token: while the Calendar API is not enabled it keeps the token and says where to enable it" {
    refuse accessNotConfigured "Enable it by visiting https://console.developers.google.com/apis/api/calendar then retry."
    sign_in
    local code=0
    wait "${SCRIPT_PID}" || code=$?
    [ "${code}" -eq 1 ]
    [ -f "${TOKEN}" ]
    run cat "${H}/script.out"
    [[ "${output}" == *"(accessNotConfigured): Enable it by visiting https://console.developers.google.com/"* ]]
    [[ "${output}" == *"try again with: python3 scripts/google_calendar_token.py --check"* ]]
    rm "${H}/google/refusal.json"
    run python3 "${TOKEN_SCRIPT}" --check
    [ "${status}" -eq 0 ]
    [[ "${output}" == "Read the calendar: "* ]]
}
