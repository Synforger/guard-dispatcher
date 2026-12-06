#!/usr/bin/env bats
# agent-hooks/claude-code/outgoing.py (through area-guard.py) — a file the guard cannot read (a tar, a tgz, a
# folder) goes to a machine the destination lines declare as the same area the session read in, and to no other.
#
# A throwaway HOME holds a company folder with a client inside it, as outgoing.bats does. Every call feeds the
# hook the JSON Claude Code sends before a tool runs.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
CLIENT_TEXT="the calibration table reads seventeen at dawn"
COMPANY_TEXT="quarterly planning keeps the bench schedule"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme/received" "${H}/org/meetings" "${H}/repos/tool/site" "${GUARD_CONFIG_DIR}"
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/org/clients/acme/received/notes.md"
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/org/meetings/plan.md"
    printf 'page\n' > "${H}/repos/tool/site/index.html"
    # A tar is not text: a NUL in its first bytes, as an archive has.
    printf 'ustar\0\0\0data\0' > "${H}/repos/tool/sdk.tar"
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/body.txt"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
client  ~/org/clients/acme
AREAS
    destinations 'host:build-client client' 'host:build-company company' 'host:blocked-box block'
}

call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}/repos/tool" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# destinations [line ...] — the lines given, then `* outside` for everything else.
destinations() { printf '%s\n' "$@" '* outside' | grep -v '^$' > "${GUARD_CONFIG_DIR}/destinations.txt"; }
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }
# read_client / read_company — a Read inside the area marks this session (s1).
read_client() { call Read "$(jq -n --arg f "${H}/org/clients/acme/received/notes.md" '{file_path: $f}')"; }
read_company() { call Read "$(jq -n --arg f "${H}/org/meetings/plan.md" '{file_path: $f}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "declared machine: a tar, a folder and a tgz go to the machine declared as the area the session read" {
    printf 'gz\0\0\0' > "${H}/repos/tool/sdk.tgz"
    read_client
    local c
    for c in "scp sdk.tar build-client:in/" "scp sdk.tgz me@build-client:/srv/in/" "scp -P 2222 sdk.tar build-client:in/" \
             "rsync -av site/ build-client:/srv/site/" "rsync -av sdk.tar me@build-client:in/"; do
        bash_call "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "declared machine: the same holds for a session that read the company, on a company machine" {
    read_company
    bash_call "scp sdk.tar build-company:in/"
    passed
}

@test "declared machine: a file inside the area goes to the machine declared as that area, not to one declared as another" {
    printf 'ustar\0\0\0data\0' > "${H}/org/meetings/pack.tar"
    bash_call "scp ${H}/org/meetings/pack.tar build-company:in/"
    passed
    bash_call "scp ${H}/org/meetings/pack.tar build-client:in/"
    denied
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
}

@test "declared machine: a session that read two areas is still refused" {
    read_client
    read_company
    bash_call "scp sdk.tar build-company:in/"
    denied
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
    bash_call "scp sdk.tar build-client:in/"
    denied
}

@test "declared machine: a machine declared as another area than the one the session read is refused" {
    read_client
    bash_call "scp sdk.tar build-company:in/"
    denied
    [[ "${output}" == *"has read inside client"* ]]
}

@test "declared machine: a machine outside every area, a blocked one and one no line names are refused" {
    read_client
    local c
    for c in "scp sdk.tar elsewhere.example.com:in/" "scp sdk.tar blocked-box:in/"; do
        bash_call "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    bash_call "scp sdk.tar \${BOX}:in/"
    denied
}

@test "declared machine: a folder of the area on another machine (a root in areas.txt) is refused as before" {
    printf 'client host:build-client:/srv/work/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    read_client
    bash_call "scp sdk.tar build-client:/srv/work/acme/in/"
    denied
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
    bash_call "scp sdk.tar build-client:/srv/shared/"    # in no root: the machine's line
    passed
}

@test "declared machine: a file that can be scanned is scanned as before, beside the tar" {
    read_company
    bash_call "scp sdk.tar build-company:in/"
    passed
    bash_call "scp body.txt build-company:in/"
    denied
    [[ "${output}" == *"(in company)"* ]]
    bash_call "scp sdk.tar body.txt build-company:in/"
    denied
}
