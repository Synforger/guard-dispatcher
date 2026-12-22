#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + remote_runs.py + fail_closed.py — `tabs remote-run`, which has another
# machine's backend run a command in a throwaway worktree and hand the end of its log back.
#
# Two sides. The calling side refuses the call from a session that has read inside a boundary and from a call
# made inside one. The receiving side is the guard asked by the client about a command before it runs (a session
# id `remote-run-<run id>`, no transcript, `GUARD_WORK_FOLDER` the folder the command runs in): it refuses what
# reads inside another boundary, keeps no mark of the session and hands back no changed input.
#
# A throwaway HOME holds a company folder with a client inside it, each with one made-up document, and a repo
# outside every boundary.

load ../../_internal/helpers
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
RUN_SESSION="remote-run-0123456789abcdef0123456789abcdef"
SEARCH="mcp__claude_ai_Slack__slack_search_public"
EXCLUDE_LINE='mcp__claude_ai_Slack__slack_search_public*  exclude  filters=-in:<#{channel_id}>   # a search with no channel'

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme/received" "${H}/org/meetings" "${H}/repos/tool/tests" "${GUARD_CONFIG_DIR}"
    printf '%s\n' "the client's calibration table reads seventeen" > "${H}/org/clients/acme/received/notes.md"
    printf '%s\n' "quarterly planning keeps the bench schedule" > "${H}/org/meetings/plan.md"
    printf '%s\n' "def test_one(): pass" > "${H}/repos/tool/tests/test_one.py"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE GUARD_WORK_FOLDER
    printf '%s\n' 'company ~/org' 'client  ~/org/clients/acme' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    mkdir -p "${AREA_GUARD_STATE}"
}

# marked <session> <area ...> — a session that has read inside these areas.
marked() {
    local session="$1"
    shift
    jq -n '{areas: $ARGS.positional, tabs: {}}' --args "$@" > "${AREA_GUARD_STATE}/${session}.json"
}

# calling <session> <cwd> <command> — the call of a tab: the session's transcript is named.
calling() {
    local event
    event="$(jq -n --arg s "$1" --arg c "$2" --arg m "$3" --arg p "${H}/transcripts/$1.jsonl" \
        '{session_id: $s, tool_name: "Bash", tool_input: {command: $m}, cwd: $c, hook_event_name: "PreToolUse", transcript_path: $p}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

# running <cwd> <command> — what the client asks before a command runs: no transcript, no tool_use_id.
running() {
    local event
    event="$(jq -n --arg s "${RUN_SESSION}" --arg c "$1" --arg m "$2" \
        '{session_id: $s, tool_name: "Bash", tool_input: {command: $m, description: "remote-run check"}, cwd: $c, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

# --- the calling side ---------------------------------------------------------------------

@test "remote-run: a session that has read inside a boundary does not run a command on another machine" {
    marked s-company company
    calling s-company "${H}/repos/tool" "tabs remote-run home --repo tool --ref abc1234 --label t -- pytest"
    denied "tabs remote-run"
    [[ "${output}" == *"has read inside company"* ]]
    [[ "${output}" == *"a new tab opened in a folder outside every boundary"* ]]
}

@test "remote-run: a call made from a folder inside a boundary is refused, whatever the session has read" {
    calling s-plain "${H}/org/meetings" "tabs remote-run home --repo tool --ref abc1234 --label t -- pytest"
    denied "tabs remote-run"
    [[ "${output}" == *"inside company"* ]]
    calling s-plain "${H}/org/clients/acme" "tabs remote-run home --repo tool --ref abc1234 --label t -- pytest"
    denied "tabs remote-run"
}

@test "remote-run: a new session in a folder outside every boundary runs a command on another machine" {
    calling s-new "${H}/repos/tool" "tabs remote-run home --repo tool --ref abc1234 --label t --cwd tests -- pytest -q"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    marked s-exempt _exempt
    calling s-exempt "${H}/repos/tool" "tabs remote-run home --repo tool --ref abc1234 --label t -- pytest"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

@test "remote-run: the call is read as the shell runs it, behind what runs a command and in code" {
    marked s-company company
    local form
    for form in \
        "env A=1 tabs remote-run home -- pytest" \
        "nice -n 5 tabs remote-run home -- pytest" \
        "tabs --agent-dir ${H}/agent remote-run home -- pytest" \
        "bash -c 'tabs remote-run home -- pytest'" \
        "eval 'tabs remote-run home -- pytest'" \
        "echo ok && tabs remote-run home -- pytest" \
        "r=\$(tabs remote-run home -- pytest)" \
        "ssh other 'tabs remote-run home -- pytest'" \
        "python3 -c 'import subprocess; subprocess.run([\"tabs\", \"remote-run\", \"home\", \"--\", \"pytest\"])'"; do
        calling s-company "${H}/repos/tool" "${form}"
        denied "tabs remote-run" || { echo "not refused: ${form}"; echo "${output}"; return 1; }
    done
}

@test "remote-run: another command of tabs passes for a session that has read inside a boundary" {
    marked s-company company
    calling s-company "${H}/repos/tool" "tabs list"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    calling s-company "${H}/repos/tool" "echo remote-run"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

@test "remote-run: a call that reads inside a boundary and runs a command elsewhere in one line is refused" {
    calling s-plain "${H}/repos/tool" "cat ${H}/org/meetings/plan.md; tabs remote-run home -- pytest"
    denied "tabs remote-run"
}

@test "remote-run: a call made after a cd into a boundary is made from inside it" {
    calling s-plain "${H}/repos/tool" "cd ${H}/org/meetings && tabs remote-run home -- pytest"
    denied "tabs remote-run"
    calling s-plain "${H}/repos/tool" "(cd ${H}/org/clients/acme; tabs remote-run home -- pytest)"
    denied "tabs remote-run"
}

# --- the receiving side -------------------------------------------------------------------

@test "remote-run: a command that reads another boundary's file is refused, a test of the worktree runs" {
    export GUARD_WORK_FOLDER="${H}/repos/tool"
    running "${H}/repos/tool" "cat ${H}/org/meetings/plan.md"
    denied "reads only inside"
    running "${H}/repos/tool" "cat ${H}/org/clients/acme/received/notes.md"
    denied
    running "${H}/repos/tool" "cat plan.md ../../org/meetings/plan.md"
    denied
    running "${H}/repos/tool" "python3 -m pytest -q tests"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    running "${H}/repos/tool/tests" "python3 test_one.py"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

@test "remote-run: the folder the command runs in decides what it may read" {
    export GUARD_WORK_FOLDER="${H}/org/meetings"
    running "${H}/org/meetings" "cat plan.md"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    running "${H}/org/meetings" "cat ${H}/org/clients/acme/received/notes.md"
    denied
}

@test "remote-run: a command with no work folder is refused, and nothing it names is read" {
    unset GUARD_WORK_FOLDER
    running "${H}/repos/tool" "python3 -m pytest -q"
    denied "GUARD_WORK_FOLDER"
    running "${H}/repos/tool" "cat ${H}/org/meetings/plan.md"
    denied "GUARD_WORK_FOLDER"
    export GUARD_WORK_FOLDER=""
    running "${H}/repos/tool" "python3 -m pytest -q"
    denied "GUARD_WORK_FOLDER"
}

@test "remote-run: a call with no transcript ends with 0 or 2, whatever it is" {
    export GUARD_WORK_FOLDER="${H}/repos/tool"
    local form
    for form in "python3 -m pytest -q" "cat ${H}/org/meetings/plan.md" "git status" "echo hi > out.txt" \
                "curl -s https://example.com" "tabs remote-run home -- pytest"; do
        running "${H}/repos/tool" "${form}"
        [[ "${status}" -eq 0 || "${status}" -eq 2 ]] || { echo "status ${status}: ${form}"; echo "${output}"; return 1; }
        [[ "${output}" != *Traceback* ]]
    done
    local event
    event="$(jq -n --arg s "${RUN_SESSION}" --arg c "${H}/repos/tool" \
        '{session_id: $s, tool_name: "Read", tool_input: {file_path: "tests/test_one.py"}, cwd: $c, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
    [[ "${status}" -eq 0 || "${status}" -eq 2 ]]
}

@test "remote-run: no mark of the session is left, whatever the command read" {
    export GUARD_WORK_FOLDER="${H}/org/clients/acme"
    running "${H}/org/clients/acme" "cat received/notes.md"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    running "${H}/org/clients/acme" "cat ${H}/org/meetings/plan.md"
    [ "${status}" -eq 0 ]
    running "${H}/org/clients/acme" "echo done > ${H}/org/clients/acme/out.txt"
    [ "${status}" -eq 0 ]
    [ -z "$(find "${AREA_GUARD_STATE}" -name "*remote-run*" 2>/dev/null)" ]
    [ ! -e "${AREA_GUARD_STATE}/${RUN_SESSION}.json" ]
    [ ! -e "${AREA_GUARD_STATE}/unjudged" ] || [ -z "$(ls -A "${AREA_GUARD_STATE}/unjudged")" ]
    # The same call of a tab is marked.
    calling s-tab "${H}/org/clients/acme" "cat received/notes.md"
    [ "${status}" -eq 0 ]
    [ -e "${AREA_GUARD_STATE}/s-tab.json" ]
}

@test "remote-run: a call the guard would narrow is refused, and no changed input is handed back" {
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company" "${H}/org/hub" "${H}/org/clients/a"
    printf '%s\n' 'company ~/org' 'hub ~/org/hub' 'client-a ~/org/clients/a' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'mcp__*Slack*__*  company' \
        'mcp__claude_ai_Slack__slack_read_channel  client-a  channel_id=C0AAA1' \
        'mcp__claude_ai_Slack__slack_search_public*  client-a' "${EXCLUDE_LINE}" \
        > "${GUARD_CONFIG_DIR}/areas/company/reads.txt"
    export GUARD_WORK_FOLDER="${H}/org/hub"
    local event
    event="$(jq -n --arg t "${SEARCH}" --arg c "${H}/org/hub" '{session_id: "s-tab", tool_name: $t, tool_input: {keywords: ["release"]}, cwd: $c, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
    [[ "${output}" == *updatedInput* ]]
    event="$(jq -n --arg t "${SEARCH}" --arg c "${H}/org/hub" --arg s "${RUN_SESSION}" '{session_id: $s, tool_name: $t, tool_input: {keywords: ["release"]}, cwd: $c, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
    denied "refused rather than narrowed"
    [[ "${output}" != *updatedInput* ]]
    [ ! -e "${AREA_GUARD_STATE}/${RUN_SESSION}.json" ]
}

@test "remote-run: a guard that cannot judge refuses a read of a command run for another machine, as it refuses a write" {
    export GUARD_WORK_FOLDER="${H}/repos/tool"
    printf 'company relative/path\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    calling s-tab "${H}/repos/tool" "cat ${H}/repos/tool/tests/test_one.py"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    running "${H}/repos/tool" "cat ${H}/repos/tool/tests/test_one.py"
    denied
    [ ! -e "${AREA_GUARD_STATE}/unjudged/${RUN_SESSION}" ]
}
