#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + ticket_places.py — the folders a client keeps its tickets
# in are written by the client alone: an agent's Write, Edit and shell writes there are refused,
# reads pass, and `peers.py --places` is asked with a session or not at all. A session that has read
# areas no area lies around opens its ticket outside the areas, where the text of every area is kept out.
#
# A throwaway HOME holds a company folder with a client inside it, and a platform root; a ticket
# folder sits outside every area, in the company and in the client.

load ../../_internal/helpers
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
PEERS="${GUARD_ROOT}/agent-hooks/claude-code/peers.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme" "${H}/repos/tool" "${GUARD_CONFIG_DIR}" "${H}/platform/state/claude-pwa-client/tickets"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    printf '%s\n' 'company ~/org' 'client  ~/org/clients/acme' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    OUTSIDE_PLACE="${H}/platform/state/claude-pwa-client/tickets"
    CLIENT_PLACE="${H}/org/clients/acme/tickets"
    COMPANY_PLACE="${H}/org/tickets"
    mkdir -p "${CLIENT_PLACE}" "${COMPANY_PLACE}"
}

call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}/repos/tool" --arg p "${H}/.claude/projects/tool/s1.jsonl" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse", transcript_path: $p}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
bash_call() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
says_tabs() { [[ "${output}" == *'a ticket is written with `tabs ticket`'* ]]; }

# --- a direct write into a tickets folder ------------------------------------------------------

@test "tickets: a Write, an Edit and a NotebookEdit into a tickets folder are refused, whichever folder it is" {
    for place in "${OUTSIDE_PLACE}" "${CLIENT_PLACE}" "${COMPANY_PLACE}"; do
        call Write "$(jq -n --arg f "${place}/t-1.jsonl" '{file_path: $f, content: "{}"}')"
        denied; says_tabs
        call Edit "$(jq -n --arg f "${place}/t-1.jsonl" '{file_path: $f, old_string: "a", new_string: "b"}')"
        denied; says_tabs
        call NotebookEdit "$(jq -n --arg f "${place}/n.ipynb" '{notebook_path: $f, new_source: "x"}')"
        denied
    done
}

@test "tickets: a write in a folder of the tickets folder is refused too, a write beside it is not" {
    call Write "$(jq -n --arg f "${CLIENT_PLACE}/deeper/t-1.jsonl" '{file_path: $f, content: "{}"}')"
    denied
    call Write "$(jq -n --arg f "${H}/org/clients/acme/ticketsx/t-1.jsonl" '{file_path: $f, content: "{}"}')"
    passed
    call Write "$(jq -n --arg f "${H}/repos/tool/notes.md" '{file_path: $f, content: "x"}')"
    passed
}

@test "tickets: a shell write into a tickets folder is refused, a read of it passes" {
    bash_call "echo x >> ${OUTSIDE_PLACE}/a.jsonl"
    denied; says_tabs
    bash_call "echo x >> ${CLIENT_PLACE}/a.jsonl"
    denied
    bash_call "cd ${COMPANY_PLACE} && printf x | tee a.jsonl"
    denied
    bash_call "cp ${H}/repos/tool/a ${OUTSIDE_PLACE}/b.jsonl"
    denied
    bash_call "rm ${OUTSIDE_PLACE}/a.jsonl"
    denied
    printf '%s\n' '{}' > "${OUTSIDE_PLACE}/a.jsonl"
    bash_call "cat ${OUTSIDE_PLACE}/a.jsonl"
    passed
    bash_call "cat ${CLIENT_PLACE}/a.jsonl"
    passed
}

@test "tickets: a link into a tickets folder is no way round, and a machine with no areas keeps the folder outside them" {
    ln -s "${OUTSIDE_PLACE}" "${H}/repos/tool/tix"
    call Write "$(jq -n --arg f "${H}/repos/tool/tix/t-1.jsonl" '{file_path: $f, content: "{}"}')"
    denied
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    call Write "$(jq -n --arg f "${OUTSIDE_PLACE}/t-2.jsonl" '{file_path: $f, content: "{}"}')"
    denied; says_tabs
    call Write "$(jq -n --arg f "${H}/repos/tool/notes.md" '{file_path: $f, content: "x"}')"
    passed
}

@test "tickets: an area whose place cannot be named has no tickets folder to guard, and the rest still stand" {
    printf '%s\n' 'shared ~/s1 ~/s2' >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${H}/s1/tickets" "${H}/s2"
    call Write "$(jq -n --arg f "${H}/s1/tickets/t-1.jsonl" '{file_path: $f, content: "{}"}')"
    # an area of two roots has no `<root>/tickets` until tickets.txt names one: a folder by that name is any folder
    passed
    call Write "$(jq -n --arg f "${OUTSIDE_PLACE}/t-1.jsonl" '{file_path: $f, content: "{}"}')"
    denied
}

# --- listing every place ---------------------------------------------------------------------

@test "tickets: peers.py --places without --session is refused, with a session it passes" {
    bash_call "python3 ${PEERS} --places"
    denied
    [[ "${output}" == *"--session <your session>"* ]]
    bash_call "python3 ${PEERS} --places --session s1"
    passed
    bash_call "python3 ${PEERS} --session=s1 --places"
    passed
    bash_call "python3 ${PEERS} --places --sess s1"
    passed
}

# Each call of the hook reads peers.py as code (an AST walk of it and of what it imports), about 1.1 s on a
# machine at load 22 (8 cores) and about 0.4 s on a quiet one. The test limit is 17 s, so one test makes at
# most 7 calls (7 x 1.1 s = 8 s, a factor of 2 under the limit); the two tests below were one test of 13 calls,
# 14.5 s at load 22, which ran past the limit when the machine was busier.

@test "tickets: peers.py is asked about another session only where it prints what that session read, and is refused there" {
    local other=11111111-1111-4111-8111-111111111111
    for line in "--place-for ${other}" "--place-f=${other}" "--places --session ${other}" "--sess=${other} --places" \
                "--place-for s1 --typed-in ${other}" "--roles --folder ${H} --session ${other}" "--places --session"; do
        bash_call "python3 ${PEERS} ${line}"
        denied || { echo "passed: ${line}"; return 1; }
        [[ "${output}" == *"names another session"*"name your own session, s1"* ]]
    done
}

@test "tickets: peers.py is asked about the calling session itself, and options that print no folder or role for the session they name, pass" {
    local other=11111111-1111-4111-8111-111111111111
    for line in "--place-for s1" "--place-for s1 --typed-in s1 --folder ${H}" "--places --session s1" \
                "--to ${other} --covers-place ${H}/tickets" "--to-place ${H}/tickets --text ${H}/m.txt --typed-in ${other}" \
                "--to ${other} --text ${H}/m.txt"; do
        bash_call "python3 ${PEERS} ${line}"
        passed || { echo "refused: ${line}"; return 1; }
    done
}

@test "tickets: peers.py is not run by an agent with --from-folder, which keeps a message as words of its sender's area" {
    local other=11111111-1111-4111-8111-111111111111
    for line in "--to ${other} --text ${H}/m.txt --from s1 --from-folder ${H}" "--to ${other} --text ${H}/m.txt --from-folder=${H}" \
                "--to ${other} --text ${H}/m.txt --typed-in s1 --from-f ${H}"; do
        bash_call "python3 ${PEERS} ${line}"
        denied || { echo "passed: ${line}"; return 1; }
        [[ "${output}" == *"only the client that relays the message says who sent it"* ]]
    done
    for line in "--to ${other} --text ${H}/m.txt --from s1" "--to ${other} --text ${H}/m.txt --folder ${H}"; do
        bash_call "python3 ${PEERS} ${line}"
        passed || { echo "refused: ${line}"; return 1; }
    done
}

@test "tickets: the listing is read as a command, wherever it stands in the line" {
    bash_call "cd ${GUARD_ROOT} && python3 agent-hooks/claude-code/peers.py --places | sort"
    denied
    bash_call "echo go; PEERS=1 python3 -u ./peers.py --places"
    denied
    bash_call "python3 -c 'print(1)'; python3 ${PEERS} '--places'"
    denied
    bash_call "echo \"\$(python3 ${PEERS} --places)\""
    denied
    # another option of the program, or a word that only looks like it, lists nothing
    bash_call "python3 ${PEERS} --place-for s1"
    passed
    bash_call "echo peers.py is asked with a session"
    passed
    bash_call "grep -n places ${PEERS}"
    passed
}

# --- a ticket opened by a session that has read areas no area lies around ----------------------

@test "tickets: a session that has read two areas no area lies around opens its ticket outside, and what the areas hold stays out" {
    local acme_text="the calibration table reads seventeen at dawn" beta_text="quarterly planning keeps the bench schedule"
    local own_text="the page builder drops the last row when a title wraps" id="55555555-5555-4555-8555-555555555555"
    mkdir -p "${H}/lab/acme/received" "${H}/lab/beta/received" "${H}/.claude-work/sessions"
    printf '%s\n' "${acme_text}" > "${H}/lab/acme/received/notes.md"
    printf '%s\n' "${beta_text}" > "${H}/lab/beta/received/notes.md"
    printf '%s\n' 'acme ~/lab/acme' 'beta ~/lab/beta' >> "${GUARD_CONFIG_DIR}/areas.txt"
    jq -n --arg i "${id}" --argjson p "$$" '{pid: $p, sessionId: $i, name: "apart"}' > "${H}/.claude-work/sessions/apart-1.json"
    mkdir -p "${AREA_GUARD_STATE}"
    jq -n '{areas: $ARGS.positional, tabs: {}}' --args acme beta > "${AREA_GUARD_STATE}/${id}.json"
    run python3 "${PEERS}" --place-for "${id}"
    [ "${status}" -eq 0 ]; [ "${output}" = "${OUTSIDE_PLACE}" ]
    # the place is outside every area, so a copy of either area's document and either name is kept out of it
    for text in "${acme_text}" "${beta_text}" "ask the acme tab to fix the title" "ask the beta tab to fix the title"; do
        printf '%s\n' "${text}" > "${H}/message.txt"
        run python3 "${PEERS}" --to-place "${OUTSIDE_PLACE}" --text "${H}/message.txt"
        [ "${status}" -eq 1 ] || { echo "passed: ${text}"; return 1; }
    done
    printf '%s\n' "${own_text}" > "${H}/message.txt"
    run python3 "${PEERS}" --to-place "${OUTSIDE_PLACE}" --text "${H}/message.txt"
    [ "${status}" -eq 0 ]; [ -z "${output}" ]
}

@test "tickets: two areas that hold a root of each other, one cut by an _outside folder, still have no area around them both" {
    run python3 -c "
import sys; sys.path[:0] = ['${GUARD_ROOT}/agent-hooks/claude-code', '${GUARD_ROOT}/_common']
from pathlib import Path
import ticket_places
org = Path('/org')
areas = [('company', org), ('company', org / 'pub/z/c'), ('_outside', org / 'pub'), ('client-z', org / 'pub/z')]
print(ticket_places._innermost_of({'company', 'client-z'}, areas))"
    [ "${output}" = "None" ]
}
