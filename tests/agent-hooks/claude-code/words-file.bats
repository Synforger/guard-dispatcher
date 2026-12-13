#!/usr/bin/env bats
# _common/words_file.py + area-guard.py (export-words, area_of) — the table of which words may go
# where is written per area into a file a session reads, not printed by a command it runs: a table
# lies in its area for every read, an agent writes and removes none of them, a word-list refusal names
# the table of the area the session works in, and a table older than its settings is written again.
#
# A throwaway HOME holds a company with a client inside it, a hub beside the client and a folder
# outside every area; the operator's list, the company's and the client's hold made-up words. The
# marks and the tables sit where the guard keeps them under that HOME (no AREA_GUARD_STATE).

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme/work" "${H}/org/hub" "${H}/agent" "${H}/words"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/corpus-cache"
    export ANON_TRUTH_PATH="${H}/words/master.txt"
    unset AREA_GUARD_STATE GUARD_WORK_FOLDER AGENT_PLATFORM_ROOT ANON_WORDS_FILE CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    mkdir -p "${GUARD_CONFIG_DIR}/areas/client"
    printf 'company ~/org\nclient ~/org/clients/acme\nhub ~/org/hub\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'repo:example-org/* company' 'repo:someone/* outside' 'host:paste.example block' \
        > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf '%s\n' 'host:tracker.acme.example client' > "${GUARD_CONFIG_DIR}/areas/client/destinations.txt"
    printf '%s\n' 'tarohandle' > "${H}/words/master.txt"
    printf '%s\n' 'tarohandle' 'nickname-zz' > "${H}/words/company.txt"
    printf '%s\n' 'acme-codename' > "${H}/words/client.txt"
    TABLES="${H}/.cache/word-tables"
    SESSION="words-file-$$-${BATS_TEST_NUMBER}"
}

export_words() { run python3 "${HOOK}" export-words; [ "${status}" -eq 0 ]; }

# call <work folder or ""> <tool> <tool_input json>: the hook judges one call of the test's session.
call() {
    local event
    event="$(jq -n --arg s "${SESSION}" --arg t "$2" --argjson i "$3" --arg c "${H}/agent" \
        '{session_id: $s, tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    if [ -n "$1" ]; then
        GUARD_WORK_FOLDER="$1" run python3 "${HOOK}" <<< "${event}"
    else
        run python3 "${HOOK}" <<< "${event}"
    fi
}
read_table() { call "$1" Read "$(jq -n --arg f "${TABLES}/$2" '{file_path: $f}')"; }
bash_call() { call "$1" Bash "$(jq -n --arg c "$2" '{command: $c}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
kept_like_marks() { [[ "${output}" == *"marks"* ]] || { echo "${output}"; return 1; }; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "words file: export writes one table per area and one for no area, and removes the table of an area gone" {
    mkdir -p "${TABLES}"
    printf 'old\n' > "${TABLES}/gone.txt"
    export_words
    [[ "${output}" == *"wrote 4 word tables into ${TABLES}"* ]]
    for name in company client hub _none; do
        [ -s "${TABLES}/${name}.txt" ] || { echo "no table for ${name}"; return 1; }
    done
    [ ! -e "${TABLES}/gone.txt" ]
    # Each table is written whole beside its place and moved in: nothing half written is left.
    [ -z "$(find "${TABLES}" -name '.*' -type f)" ]
}

@test "words file: each table is what \`area-guard.py words\` prints for a session working in that area" {
    export_words
    local name folder
    for name in company client hub; do
        case "${name}" in
            company) folder="${H}/org" ;;
            client) folder="${H}/org/clients/acme/work" ;;
            hub) folder="${H}/org/hub" ;;
        esac
        GUARD_WORK_FOLDER="${folder}" run python3 "${HOOK}" words
        [ "${status}" -eq 0 ]
        diff <(printf '%s\n' "${output}") "${TABLES}/${name}.txt"
    done
    GUARD_WORK_FOLDER="${H}/agent" run python3 "${HOOK}" words
    diff <(printf '%s\n' "${output}") "${TABLES}/_none.txt"
    # The client's table shows the client and the company around it, and no word of the hub beside it.
    grep -q 'acme-codename' "${TABLES}/client.txt"
    grep -q 'nickname-zz' "${TABLES}/client.txt"
    ! grep -q 'hub' "${TABLES}/client.txt"
    ! grep -Eq 'company|client|nickname-zz|acme-codename' "${TABLES}/_none.txt"
}

@test "words file: a session working in an area reads its table with no mark, a session outside reads _none.txt only" {
    export_words
    read_table "${H}/org/clients/acme/work" client.txt
    passed
    read_table "${H}/org/clients/acme/work" company.txt
    passed
    read_table "${H}/org/clients/acme/work" hub.txt
    denied
    [[ "${output}" == *"reads inside hub"* ]]
    read_table "${H}/agent" client.txt
    denied
    read_table "${H}/agent" _none.txt
    passed
    bash_call "${H}/agent" "cat ${TABLES}/company.txt"
    denied
    bash_call "${H}/agent" "cat ${TABLES}/*.txt"
    denied
    call "${H}/agent" Grep "$(jq -n --arg p "${TABLES}" '{pattern: "x", path: $p}')"
    denied
    bash_call "${H}/agent" "cat ${TABLES}/_none.txt"
    passed
    # A session that works in the area reads no other table by a word or a walk of the folder.
    bash_call "${H}/org/clients/acme/work" "grep -r x ${TABLES}"
    denied
    [[ "${output}" == *"reads inside hub"* ]]
}

@test "words file: a session with no work folder reading a table is marked with its area, and one marked there reads it" {
    export_words
    read_table "" client.txt
    passed
    run python3 "${HOOK}" marks "${SESSION}"
    [[ "${output}" == *"client"* ]]
    read_table "" client.txt
    passed
    read_table "" _none.txt
    passed
}

@test "words file: an agent writes and removes no table, by a tool or the shell" {
    export_words
    local table
    for table in client.txt _none.txt; do
        call "${H}/org/clients/acme/work" Write "$(jq -n --arg f "${TABLES}/${table}" '{file_path: $f, content: "x"}')"
        denied; kept_like_marks
        call "${H}/org/clients/acme/work" Edit "$(jq -n --arg f "${TABLES}/${table}" '{file_path: $f, old_string: "a", new_string: "b"}')"
        denied; kept_like_marks
        bash_call "${H}/org/clients/acme/work" "rm ${TABLES}/${table}"
        denied; kept_like_marks
        bash_call "${H}/org/clients/acme/work" "echo x > ${TABLES}/${table}"
        denied; kept_like_marks
    done
    bash_call "${H}/agent" "cd ${H}/.cache && rm -r word-tables"
    denied; kept_like_marks
}

@test "words file: a word-list refusal names the table of the area the session works in" {
    export_words
    local content
    content="$(jq -n --arg f "${H}/org/clients/acme/work/note.txt" '{file_path: $f, content: "nickname-zz\n"}')"
    call "${H}/org/clients/acme/work" Write "${content}"
    denied
    [[ "${output}" == *"which words may go where: read ${TABLES}/client.txt"* ]]
    call "${H}/org/hub" Write "${content}"
    denied
    [[ "${output}" == *"which words may go where: read ${TABLES}/hub.txt"* ]]
    call "${H}/agent" Write "${content}"
    denied
    [[ "${output}" == *"which words may go where: read ${TABLES}/_none.txt"* ]]
    call "" Write "${content}"
    denied
    [[ "${output}" == *"which words may go where: read ${TABLES}/_none.txt"* ]]
    [[ "${output}" != *"area-guard.py words"* ]]
}

@test "words file: the word-list scan names the folder of tables, and a scan that finds nothing starts no Python for it" {
    printf 'a line from tarohandle\n' > "${H}/agent/note.txt"
    ANON_WORDS_FILE="${H}/words/master.txt" ANON_SCAN_PATHS="${H}/agent/note.txt" \
        run bash "${GUARD_ROOT}/scanners/words/anon-scan.sh"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"which words may go where: read ${TABLES}/<the area your work folder lies in>.txt (_none.txt when it lies in no area)"* ]]
    # Asked, it wrote the tables it points to.
    [ -s "${TABLES}/_none.txt" ] && [ -s "${TABLES}/client.txt" ]
    printf 'a clean line\n' > "${H}/agent/clean.txt"
    rm -r "${TABLES}"
    ANON_WORDS_FILE="${H}/words/master.txt" ANON_SCAN_PATHS="${H}/agent/clean.txt" \
        run bash "${GUARD_ROOT}/scanners/words/anon-scan.sh"
    [ "${status}" -eq 0 ]
    [ ! -e "${TABLES}" ]
}

@test "words file: a table older than a word list, an areas file or a destinations file is written again at a refusal" {
    export_words
    local content source
    content="$(jq -n --arg f "${H}/org/clients/acme/work/note.txt" '{file_path: $f, content: "nickname-zz\n"}')"
    for source in "${H}/words/client.txt" "${GUARD_CONFIG_DIR}/areas.txt" "${GUARD_CONFIG_DIR}/areas/client/destinations.txt"; do
        touch -t 202001010000 "${TABLES}"/*.txt
        case "${source}" in
            */words/client.txt) printf 'fresh-codename\n' >> "${source}" ;;
            */areas.txt) printf 'fresh ~/org/fresh\n' >> "${source}" && mkdir -p "${H}/org/fresh" ;;
            *) printf 'host:fresh.acme.example client\n' >> "${source}" ;;
        esac
        call "${H}/org/clients/acme/work" Write "${content}"
        denied
        [ -n "$(find "${TABLES}/client.txt" -newermt '2021-01-01')" ] || { echo "not written again after ${source}"; return 1; }
    done
    grep -q 'fresh-codename' "${TABLES}/client.txt"
    grep -q 'host:fresh.acme.example' "${TABLES}/client.txt"
    [ -s "${TABLES}/fresh.txt" ]
    # A table no older than its settings is left as it is.
    touch -t 203001010000 "${TABLES}"/*.txt
    call "${H}/org/clients/acme/work" Write "${content}"
    denied
    [ -z "$(find "${TABLES}" -name '*.txt' ! -newermt '2029-01-01')" ]
}

@test "words file: a table of an area that is gone and a table half written lie in their area, not outside every area" {
    export_words
    printf 'acme-codename\n' > "${TABLES}/gone.txt"
    printf 'acme-codename\n' > "${TABLES}/.client.txt.12345"
    read_table "${H}/agent" gone.txt
    denied
    read_table "${H}/agent" .client.txt.12345
    denied
    bash_call "${H}/agent" "cat ${TABLES}/.client.txt.12345"
    denied
    call "${H}/agent" Grep "$(jq -n --arg p "${TABLES}" '{pattern: "x", path: $p}')"
    denied
    # A session working in the client still reads its own table half written.
    read_table "${H}/org/clients/acme/work" .client.txt.12345
    passed
}

@test "words file: a table spelled in another case lies in its area too, and is written by no agent" {
    export_words
    local other="${H}/.cache/Word-Tables/client.txt"
    call "${H}/agent" Read "$(jq -n --arg f "${other}" '{file_path: $f}')"
    denied
    # The folder in another case is the tables' only where the file system tells no case apart; where it
    # does, that folder is not there and a search of it reads nothing.
    if [ -d "${H}/.cache/WORD-TABLES" ]; then
        call "${H}/agent" Grep "$(jq -n --arg p "${H}/.cache/WORD-TABLES" '{pattern: "x", path: $p}')"
        denied
    fi
    # A file system that tells no case apart writes the table itself by that spelling.
    call "${H}/org/clients/acme/work" Write "$(jq -n --arg f "${other}" '{file_path: $f, content: "x"}')"
    denied; kept_like_marks
    bash_call "${H}/org/clients/acme/work" "rm ${other}"
    denied; kept_like_marks
}

@test "words file: a refusal places its session as the entry guard does, through a linked area folder and a work folder in another case" {
    local content
    ln -s "${H}/org/clients/acme" "${H}/acme-link"
    printf 'company ~/org\nclient ~/acme-link\nhub ~/org/hub\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    content="$(jq -n --arg f "${H}/org/clients/acme/work/note.txt" '{file_path: $f, content: "nickname-zz\n"}')"
    call "${H}/org/clients/acme/work" Write "${content}"
    denied
    [[ "${output}" == *"read ${TABLES}/client.txt"* ]]
    call "${H}/ORG/clients/acme/work" Write "${content}"
    denied
    [[ "${output}" == *"read ${TABLES}/client.txt"* ]]
}

@test "words file: a tier's boundary.txt written, or one taken away, writes the tables again" {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local tier="${H}/platform/agents/helper/tiers/shop"
    local tables="${H}/platform/state/guard/word-tables"
    mkdir -p "${tier}" "${H}/platform/config/guard/boundaries"
    printf 'shop\n' > "${tier}/boundary.txt"
    export_words
    [ -s "${tables}/shop.txt" ]
    touch -t 203001010000 "${tables}"/*.txt
    touch -t 203101010000 "${tier}/boundary.txt"
    run python3 "${GUARD_ROOT}/_common/words_file.py"
    [ "${status}" -eq 0 ]
    [ -z "$(find "${tables}/_none.txt" -newermt '2029-01-01')" ] || { echo "not written again after an edit"; return 1; }
    # Taken away: the list of the tiers' files is written anew, and that is what tells of it.
    rm "${tier}/boundary.txt"
    # Folders changed a moment ago are walked again at the next call: set back, so the list is written once.
    find "${H}/platform/agents" -type d -exec touch -t 202001010000 {} +
    export_words
    touch -t 203001010000 "${tables}"/*.txt
    touch -t 203101010000 "${H}/platform/state/guard/marks/tiers/boundary-files.json"
    run python3 "${GUARD_ROOT}/_common/words_file.py"
    [ "${status}" -eq 0 ]
    [ -z "$(find "${tables}/_none.txt" -newermt '2029-01-01')" ] || { echo "not written again after a removal"; return 1; }
}
