#!/usr/bin/env bats
# agent-hooks/claude-code/path_checks.py (through area-guard.py) — a call may name a path the file
# system cannot answer for: a name longer than it holds, a folder that may not be looked into, an
# address that cannot be read. The guard does not break on it: what writes or sends is refused as
# what cannot be told, and what only reads is judged as before.
#
# A throwaway HOME holds a company folder with a client inside it and a public repository.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
CLIENT_TEXT="the calibration table reads seventeen at dawn"
# One name of 300 characters: more than a file system holds in a name.
LONG="$(printf 'a%.0s' {1..300})"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CASE="${H}/org/clients/acme"
    CASE_REPO="${CASE}/repos/pipeline"
    COMPANY_REPO="${H}/org/repos/internal"
    PUBLIC="${H}/repos/public-tool"
    SHUT="${H}/shut"
    for r in "${CASE_REPO}" "${COMPANY_REPO}" "${PUBLIC}"; do
        mkdir -p "${r}"
        git init -q "${r}"
    done
    mkdir -p "${CASE}/received" "${SHUT}/inside" "${H}/handout" "${H}/.claude/projects"
    printf '%s\n' "${CLIENT_TEXT}" > "${CASE}/received/memo.md"
    printf 'internal\n' > "${COMPANY_REPO}/notes.md"
    chmod 000 "${SHUT}"

    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    unset GIT_CONFIG_GLOBAL CURL_HOME XDG_CONFIG_HOME
    mkdir -p "${GUARD_CONFIG_DIR}" "${H}/hooks"
    printf 'company ~/org\nclient  ~/org/clients/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'file:~/handout/* outside' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    git -C "${PUBLIC}" remote add origin git@github.com:me/public-tool.git
    seed_visibility me/public-tool public
}

teardown() {
    chmod 700 "${SHUT}"
    record_test_duration
}

# call <tool> <input json> [session] [cwd] — run the hook on one tool call.
call() {
    local event
    event="$(jq -n --arg tool "$1" --argjson input "$2" --arg session "${3:-s1}" --arg cwd "${4:-${CASE_REPO}}" \
        '{session_id: $session, tool_name: $tool, tool_input: $input, cwd: $cwd, hook_event_name: "PreToolUse",
          transcript_path: null}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
# bash_call <command> [session] [cwd]
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')" "${2:-s1}" "${3:-${CASE_REPO}}"; }
# write_to <path> [session]
write_to() { call Write "$(jq -n --arg p "$1" '{file_path: $p, content: "x"}')" "${2:-s1}"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
# denied <words> — refused by a judgement that says <words>, not because the guard broke.
denied() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] && [[ "${output}" == *"$1"* ]] \
        && [[ "${output}" != *"broke on this call"* && "${output}" != *"send check broke"* ]] \
        || { echo "not refused with '$1': ${output}"; return 1; }
}
unjudged() { denied "the file system cannot answer for"; }
# mark — session s1 reads inside the client.
mark() {
    call Read "$(jq -n --arg p "${CASE}/received/memo.md" '{file_path: $p}')"
    passed
}

# --- where a write lands (repo_root) ------------------------------------------------

@test "path-checks: a marked session's write to a place that cannot be answered for is refused" {
    mark
    write_to "${CASE_REPO}/${LONG}"; unjudged
    write_to "${SHUT}/inside/file"; unjudged
    bash_call "echo x > ${H}/${LONG}"; unjudged
    bash_call "touch ${SHUT}/inside/file"; unjudged
    # the control: the same write to a name that can be read
    write_to "${CASE_REPO}/short"; passed
    # a session that read nothing is judged as before: nothing keeps it from writing
    write_to "${CASE_REPO}/${LONG}" s2; passed
}

@test "path-checks: a command that only reads such a path is judged as before" {
    mark
    bash_call "cat ${H}/${LONG}"; passed
    bash_call "ls ${SHUT}/inside/file"; passed
    call Read "$(jq -n --arg p "${H}/${LONG}" '{file_path: $p}')"; passed
}

@test "path-checks: may-write says no to a path that cannot be answered for" {
    mark
    run python3 "${HOOK}" may-write s1 "${CASE_REPO}/${LONG}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"the file system cannot answer for"* ]]
    run python3 "${HOOK}" may-write s1 "${SHUT}/inside/file"
    [ "${status}" -eq 1 ]
    run python3 "${HOOK}" may-write s2 "${CASE_REPO}/${LONG}"
    [ "${status}" -eq 0 ]
}

# --- what a command names as written ------------------------------------------------

@test "path-checks: an in-place edit whose words cannot be answered for counts them as written" {
    mark
    printf 'line\n' > "${CASE_REPO}/a.txt"
    bash_call "sed -i '' 's|${LONG}|x|' a.txt"; unjudged
    bash_call "sed -i '' 's|line|x|' a.txt"; passed
    bash_call "sed -i '' 's|${LONG}|x|' a.txt" s2; passed
}

# A session that read nothing is one of its own each time: working in the client's repository marks
# it once its call passes.
@test "path-checks: a name in inline code that cannot be answered for is counted as written" {
    mark
    local code="open('${LONG}', 'w')"
    bash_call "python3 -c \"${code}\""; unjudged
    bash_call "python3 -c \"${code}\"" s2; passed
}

@test "path-checks: a home path pieced in inline code that cannot be answered for is counted as written" {
    mark
    local code="from pathlib import Path; (Path.home() / '${LONG}/x').write_text('x')"
    bash_call "python3 -c \"${code}\""; unjudged
    bash_call "python3 -c \"${code}\"" s2; passed
}

@test "path-checks: a media type under a folder that may not be looked into is counted as written" {
    mark
    local code="handle('text/plain')"
    bash_call "python3 -c \"${code}\"" s1 "${SHUT}/inside"; unjudged
    bash_call "python3 -c \"${code}\"" s2 "${SHUT}/inside"; passed
}

@test "path-checks: a download whose address cannot be read writes the folder it lands in" {
    mark
    rm "${GUARD_CONFIG_DIR}/destinations.txt"    # the send passes, so what it writes is judged
    bash_call "curl -sO 'http://[bad/x'" s1 "${PUBLIC}"; denied "cannot write"
    bash_call "curl -sO 'http://[bad/x'"; passed
}

@test "path-checks: taking away a name among the transcripts that cannot be answered for is refused" {
    bash_call "rm -rf ${H}/.claude${LONG}"; denied "transcript"
}

@test "path-checks: taking away a name in the folder of transcripts that cannot be answered for is refused" {
    bash_call "rm -rf ${H}/.claude/projects/${LONG}"; denied "transcript"
}

@test "path-checks: a folder of credentials that cannot be answered for is held as one" {
    bash_call "chmod -R 700 ${H}/.claude${LONG}"; denied "how the operator signs in"
}

@test "path-checks: opening up a name under the home that cannot be answered for breaks nothing" {
    bash_call "chmod -R 700 ${H}/${LONG}"; passed
}

@test "path-checks: a word that cannot be answered for stays held to the area's word list" {
    mkdir -p "${H}/.config/anon-words"
    printf 'handlename\n' > "${H}/.config/anon-words/master.txt"
    printf 'handlename\n' > "${H}/.config/anon-words/company.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    bash_call "cat handlename${LONG} > ${COMPANY_REPO}/m.toml" s2; denied "company.txt"
}

@test "path-checks: a handoff holding a file that cannot be read is not one" {
    local team="${CASE}/team" journal="${CASE}/team/journal"
    mkdir -p "${H}/org/clients/beta" "${journal}"
    printf 'the beta fixture lists eleven sensors\n' > "${H}/org/clients/beta/plan.md"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    git init -q "${team}"
    printf 'rules\n' > "${team}/rules.md"
    git -C "${team}" add rules.md
    git -C "${team}" -c user.name=t -c user.email=t@example.invalid commit -qm init
    printf '%s\n' '~/org/clients/acme/team/journal' > "${GUARD_CONFIG_DIR}/handoff.txt"
    mark
    call Read "$(jq -n --arg p "${H}/org/clients/beta/plan.md" '{file_path: $p}')"; passed
    printf 'my own words\n' > "${journal}/s.md"
    chmod 000 "${journal}/s.md"
    bash_call "git add -A && git commit -m journal" s1 "${team}"; denied "cannot be read"
}

# --- what a call sends --------------------------------------------------------------

@test "path-checks: a browser address that cannot be read is refused, whatever is declared" {
    local input='{"tabId": 1, "url": "http://[bad"}'
    call mcp__claude-in-chrome__navigate "${input}"; denied "the address this call opens cannot be read"
    rm "${GUARD_CONFIG_DIR}/destinations.txt"
    call mcp__claude-in-chrome__navigate "${input}"; denied "the address this call opens cannot be read"
}

@test "path-checks: a text that starts like a path that cannot be answered for is sent as text" {
    send() { call mcp__acme__post_message "$(jq -n --arg t "$1" '{text: $t}')" s2; }
    send "/${LONG}/x ${CLIENT_TEXT}"; denied "outgoing"
    send "/${LONG}/x hello"; passed
}

@test "path-checks: an uploaded file that cannot be answered for goes unscanned, so a marked session keeps it" {
    mark
    local input
    input="$(jq -n --arg p "${H}/${LONG}" '{file_path: $p}')"
    call Artifact "${input}"; denied "cannot be scanned"
    call Artifact "${input}" s2; passed
}

@test "path-checks: a design upload that cannot be answered for is not one of the folder's files" {
    local input
    input="$(jq -n --arg p "${LONG}" '{method: "write_files", files: [{path: "a.html", localPath: $p}]}')"
    call DesignSync "${input}"; denied "not a file under the folder"
}

@test "path-checks: a file copied from a path that cannot be answered for is not sent" {
    mark
    bash_call "scp ${H}/${LONG} user@build.example.com:/srv/x"; denied "a path that cannot be read"
}

@test "path-checks: an input read from a path that cannot be answered for is not sent" {
    mark
    bash_call "ssh build.example.com 'cat > x' < ${H}/${LONG}"; denied "not there before the command runs"
}

@test "path-checks: an edit of a file left for the operator that cannot be answered for is not made" {
    mark
    call Edit "$(jq -n --arg p "${H}/handout/${LONG}" '{file_path: $p, old_string: "a", new_string: "b"}')"
    denied "cannot be scanned"
}

@test "path-checks: a curl config that cannot be answered for counts as one curl reads" {
    export CURL_HOME="${H}/${LONG}"
    bash_call "curl -s -d hello https://build.example.com/x" s2; denied "options curl reads from"
}
