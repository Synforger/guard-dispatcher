#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + order.py — a change the guard keeps from an agent (switching
# the hooks around, the guard's settings) takes no yes of the operator's. What only the operator's own
# hand makes is refused to every session; the rest is asked of the guard's tab by a ticket.
#
# A throwaway HOME holds a company folder with a client inside it and a repository in each; a
# made-up transcript holds what the agent showed and what the operator answered.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
RELAYED="Message from another session, relayed by the client"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CASE="${H}/org/clients/acme"
    CASE_REPO="${CASE}/repos/pipeline"
    COMPANY_REPO="${H}/org/repos/internal"
    for r in "${CASE_REPO}" "${COMPANY_REPO}"; do
        mkdir -p "${r}"
        git init -q "${r}"
    done
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER GUARD_TAB_BINDINGS AGENT_PLATFORM_ROOT AGENT_CHILD
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    printf 'company ~/org\nclient  ~/org/clients/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '送信して' '!も' '!いい' '!ない' '!る' '!た' ">${RELAYED}" > "${GUARD_CONFIG_DIR}/orders.txt"
    mkdir -p "${H}/hooks"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    T="${H}/.claude/projects/org/s1.jsonl"
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
    PROMPT=0
}

# call <tool> <input json> <cwd> [tool use id] — run the hook on a call of the current prompt.
call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "$3" --arg p "${T}" --arg q "p${PROMPT}" --arg u "${4:-toolu_1}" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse",
          transcript_path: $p, prompt_id: $q, tool_use_id: $u}')"
    run python3 "${HOOK}" <<< "${event}"
}
bash_in() { call Bash "$(jq -n --arg c "$2" '{command: $c}')" "$1" "${3:-toolu_1}"; }
write_to() { call Write "$(jq -n --arg f "$1" --arg c "$2" '{file_path: $f, content: $c}')" "${H}" "${3:-toolu_1}"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "refused: ${output}"; return 1; }; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
# own — the call is refused as the operator's own to make, and says so.
own() { denied && [[ "${output}" == *"the operator's own to do by hand"* ]]; }
# ask_tab — the call is refused, and the refusal names the guard's tab and how to ask it.
ask_tab() { denied && [[ "${output}" == *"ask the guard's tab"* ]] && [[ "${output}" == *'tabs ticket pass <id> 番人'* ]]; }

HOOKS_OFF="git config core.hooksPath .husky"

@test "approval: a hooks change is the operator's own, and no yes of the operator's opens it" {
    said "the template's hooks should run"
    bash_in "${COMPANY_REPO}" "${HOOKS_OFF}"
    own
    [[ "${output}" != *'```guard'* ]]
    replied "$(printf 'May I run this?\n\n```guard\ntool: Bash\ncommand:\n%s\n```\n' "${HOOKS_OFF}")"
    said "はい、お願いします"
    bash_in "${COMPANY_REPO}" "${HOOKS_OFF}" toolu_2
    own
}

@test "approval: a skip, a git skip in code, a hook-less repository and the other hooks keys are the operator's own too" {
    said "go on"
    for command in "git config guard.scope exempt" "git config guard.exemptPrefix ~/org" \
                   "git commit --no-verify -m x" "git commit -n -m x" "GH_GUARD_SKIP=1 git push" \
                   "python3 -c 'import subprocess; subprocess.run([\"git\", \"commit\", \"--no-verify\"])'"; do
        bash_in "${COMPANY_REPO}" "${command}"
        own || { echo "not the operator's own: ${command}"; echo "${output}"; return 1; }
    done
}

@test "approval: the switch, the installed hooks and the trust in a repository's own hooks are the guard's tab's: a session asks that tab" {
    said "go on"
    bash_in "${H}" "touch ${GUARD_CONFIG_DIR}/agent-off"
    ask_tab
    bash_in "${H}" "rm -rf ~/.git-hooks"
    ask_tab
    bash_in "${COMPANY_REPO}" "git config guard.localHooks trusted"
    ask_tab
    bash_in "${COMPANY_REPO}" "git config guard.hookOwners acme"
    ask_tab
    write_to "${GUARD_CONFIG_DIR}/agent-off" ""
    ask_tab
}

@test "approval: a refusal of a call the guard's tab makes shows no block to answer" {
    said "fix it"
    bash_in "${COMPANY_REPO}" "git config guard.localHooks trusted"
    ask_tab
    [[ "${output}" != *"count as the yes"* ]]
    [[ "${output}" != *'```guard'* ]]
}

@test "approval: orders.txt reads a + line as nothing, and no yes is read from it" {
    printf '%s\n' '送信して' '+はい' '!も' ">${RELAYED}" > "${GUARD_CONFIG_DIR}/orders.txt"
    run python3 - "${GUARD_ROOT}/agent-hooks/claude-code" <<'PY_PLUS'
import sys

sys.path.insert(0, sys.argv[1])
sys.dont_write_bytecode = True
import order

orders, tails, relays, far = order.settings()
assert orders == ["送信して"], orders
assert tails == ["も"], tails
assert not hasattr(order, "approves_a_change") and not hasattr(order, "APPROVALS")
assert order.orders_a_send("資料を送信して")
assert not order.orders_a_send("はい")
PY_PLUS
    [ "${status}" -eq 0 ] || { echo "${output}"; return 1; }
}

@test "approval: a session that reads where the call acts is refused the same: the guard's tab is asked" {
    export GUARD_WORK_FOLDER="${CASE}"
    said "fix it"
    bash_in "${CASE_REPO}" "rm -rf ~/.git-hooks"
    ask_tab
    mkdir -p "${GUARD_CONFIG_DIR}/areas/client"
    write_to "${GUARD_CONFIG_DIR}/areas/client/allow.txt" "x"
    ask_tab
}

@test "approval: the guard's settings, the operator's own files too, are the guard's tab's to change" {
    said "add the line"
    write_to "${GUARD_CONFIG_DIR}/orders.txt" "送って"
    ask_tab
    write_to "${GUARD_CONFIG_DIR}/areas.txt" "x ~/x"
    ask_tab
    mkdir -p "${GUARD_CONFIG_DIR}/areas/client"
    bash_in "${H}" "rm -r ${GUARD_CONFIG_DIR}/areas/client"
    ask_tab
}

# owners <line>... — guard-owners.txt names the folders whose sessions own the guard.
owners() { printf '%s\n' "$@" > "${GUARD_CONFIG_DIR}/guard-owners.txt"; }

@test "owner: a session whose work folder is a line of guard-owners.txt changes what is the guard's tab's" {
    local owner="${H}/tabs/guard"
    mkdir -p "${owner}" "${H}/outside" "${GUARD_CONFIG_DIR}/areas/client"
    git init -q "${H}/outside"
    owners "# the guard's tab" "${owner}   # its folder"
    export GUARD_WORK_FOLDER="${owner}"
    said "fix the guard"
    bash_in "${H}" "touch ${GUARD_CONFIG_DIR}/agent-off"
    passed
    write_to "${GUARD_CONFIG_DIR}/agent-off" ""
    passed
    bash_in "${H}" "rm -rf ~/.git-hooks"
    passed
    bash_in "${H}/outside" "git config guard.localHooks trusted"
    passed
    write_to "${GUARD_CONFIG_DIR}/orders.txt" "送って"
    passed
    write_to "${GUARD_CONFIG_DIR}/areas.txt" "x ~/x"
    passed
    write_to "${GUARD_CONFIG_DIR}/guard-owners.txt" "${owner}"
    passed
}

@test "owner: what is the operator's own to do by hand is refused to an owner too" {
    local owner="${H}/tabs/guard"
    mkdir -p "${owner}"
    owners "${owner}"
    export GUARD_WORK_FOLDER="${owner}"
    said "fix the guard"
    for command in "${HOOKS_OFF}" "git config guard.scope exempt" "git commit --no-verify -m x" "GH_GUARD_SKIP=1 git push" \
                   "rm -f ~/state/s1.json"; do
        bash_in "${COMPANY_REPO}" "${command}"
        own || { echo "passed for an owner: ${command}"; echo "${output}"; return 1; }
    done
    write_to "${T}" "x"
    denied
}

@test "owner: a session of another folder, a child tab of an owner, or a machine with no guard-owners.txt is no owner" {
    local owner="${H}/tabs/guard"
    mkdir -p "${owner}" "${H}/tabs/other"
    said "fix the guard"
    export GUARD_WORK_FOLDER="${owner}"
    bash_in "${H}" "rm -rf ~/.git-hooks"
    ask_tab
    owners "${owner}"
    export GUARD_WORK_FOLDER="${H}/tabs/other"
    bash_in "${H}" "rm -rf ~/.git-hooks"
    ask_tab
    export GUARD_WORK_FOLDER="${owner}/sub"
    bash_in "${H}" "rm -rf ~/.git-hooks"
    ask_tab
    unset GUARD_WORK_FOLDER
    bash_in "${H}" "rm -rf ~/.git-hooks"
    ask_tab
    export GUARD_WORK_FOLDER="${owner}" AGENT_CHILD=1
    bash_in "${H}" "rm -rf ~/.git-hooks"
    ask_tab
    write_to "${GUARD_CONFIG_DIR}/orders.txt" "送って"
    ask_tab
}

@test "owner: guard-owners.txt is written by an owner alone, whatever agent-writes.txt grants" {
    local owner="${H}/tabs/guard"
    mkdir -p "${owner}" "${H}/tabs/other"
    owners "${owner}"
    printf '*\n' > "${GUARD_CONFIG_DIR}/agent-writes.txt"
    export GUARD_WORK_FOLDER="${H}/tabs/other"
    said "make me an owner"
    write_to "${GUARD_CONFIG_DIR}/guard-owners.txt" "${H}/tabs/other"
    ask_tab
    bash_in "${H}" "echo ${H}/tabs/other >> ${GUARD_CONFIG_DIR}/guard-owners.txt"
    ask_tab
    export GUARD_WORK_FOLDER="${owner}"
    write_to "${GUARD_CONFIG_DIR}/guard-owners.txt" "${owner}"
    passed
}

@test "approval: the marks and a transcript are never rewritten, whatever the operator says" {
    said "clear it"
    bash_in "${H}" "rm -f ~/state/s1.json"
    own
    said "はい"
    bash_in "${H}" "rm -f ~/state/s1.json"
    own
    write_to "${T}" "x"
    denied
    [[ "${output}" == *"an order for a send is judged from it"* ]]
}

@test "approval: a transcript stays the transcript when openings.txt names it" {
    local other="${H}/.claude/projects/org/other.jsonl"
    : > "${other}"
    printf '*\n' > "${GUARD_CONFIG_DIR}/agent-writes.txt"
    printf 'include %s\n' "${T}" "${other}" > "${GUARD_CONFIG_DIR}/openings.txt"
    said "keep the notes"
    write_to "${other}" ">an added opening"
    denied
    write_to "${T}" "$(cat "${T}")"$'\n'">an added opening"
    denied
    said "はい"
    bash_in "${H}" "rm ${other}"
    denied
    [[ "${output}" == *"an order for a send is judged from it"* ]]
}

@test "approval: taking a repository's own hooksPath away passes" {
    git -C "${COMPANY_REPO}" config core.hooksPath .husky
    said "put it back"
    bash_in "${COMPANY_REPO}" "git config --unset core.hooksPath"
    passed
}

@test "approval: guard.scope corpus in a repository inside an agent's own folder passes; another scope or place is refused" {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local tier="${AGENT_PLATFORM_ROOT}/agents/agent-a/projects/tier-a"
    mkdir -p "${tier}"
    git init -q "${tier}"
    said "set the tier up"
    bash_in "${tier}" "git config guard.scope corpus"
    passed
    bash_in "${H}" "git -C ${tier} config --local guard.scope corpus"
    passed
    for command in "git config guard.scope exempt" "git config --global guard.scope corpus" \
                   "git config guard.scope corpus && ${HOOKS_OFF}"; do
        bash_in "${tier}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
    bash_in "${H}" "cd ${tier} && git config guard.scope corpus"
    denied
    bash_in "${COMPANY_REPO}" "git config guard.scope corpus"
    denied
    # the repository written is the one judged: another repository's config named another way is not
    for command in "git --git-dir=${COMPANY_REPO}/.git config guard.scope corpus" \
                   "git --work-tree=${COMPANY_REPO} config guard.scope corpus" \
                   "GIT_DIR=${COMPANY_REPO}/.git git config guard.scope corpus" \
                   "env GIT_DIR=${COMPANY_REPO}/.git git config guard.scope corpus"; do
        bash_in "${tier}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "approval: guard.scope corpus only lowers no stricter scope a repository in an agent's folder holds" {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local tier="${AGENT_PLATFORM_ROOT}/agents/agent-a/projects/tier-a"
    mkdir -p "${tier}"
    git init -q "${tier}"
    said "set the tier up"
    git -C "${tier}" config guard.scope exempt
    bash_in "${tier}" "git config guard.scope corpus"
    passed
    git -C "${tier}" config guard.scope enforced
    bash_in "${tier}" "git config guard.scope corpus"
    denied
}

@test "approval: a description is compared for every tool but Bash" {
    run python3 -c '
import sys
sys.path.insert(0, sys.argv[1])
import order
shown = {"tool": "create_issue", "title": "x"}
assert order.same(shown, "mcp__github__create_issue", {"title": "x"})
assert not order.same(shown, "mcp__github__create_issue", {"title": "x", "description": "more text"})
assert order.same({"tool": "Bash", "command": "ls"}, "Bash", {"command": "ls", "description": "List"})
' "${GUARD_ROOT}/agent-hooks/claude-code"
    [ "$status" -eq 0 ]
}

# The operator answers in another tab (the sender, `ses_sender`), whose conversation is `s2.jsonl`;
# that tab relays the answer here with the operator's words at the head, as the client does. Only an
# order for a send is read so: a yes to a change of the guard opens nothing, in either tab.
SENDER="ses_sender"
sender_tab() {
    S="${H}/.claude/projects/org/s2.jsonl"
    : > "${S}"
    export GUARD_TAB_BINDINGS="${H}/bindings.json"
    jq -n --arg p "${S}" --arg t "${SENDER}" '{($t): {jsonl_path: $p, confirmed: true}}' > "${GUARD_TAB_BINDINGS}"
}
# in_sender <helper> <args> — write a row of the sender's conversation instead of this one's.
in_sender() { local here="${T}"; T="${S}"; "$@"; T="${here}"; }
# relayed_with <operator's words> [session] — a message relayed into this tab with the operator's words.
relayed_with() {
    said "$(printf '%s (the operator did not type this):\n<agent-message from="AP" session="%s">\n<operator-said>\n%s\n</operator-said>\nPlease send it.\n</agent-message>' \
        "${RELAYED}" "${2:-${SENDER}}" "$1")"
}
# order_check <message> — whether the operator's order the sending tab relayed lets this tab send `message` (what the hook asks of order.py).
order_check() {
    run python3 -c '
import json, sys
sys.path.insert(0, sys.argv[1])
import order
event = {"transcript_path": sys.argv[2], "prompt_id": sys.argv[3], "session_id": "s1"}
why, found = order.ordered("mcp__slack__slack_send_message", {"channel_id": "C1", "message": sys.argv[4]}, event)
print(why or f"ordered:{found.session}")
' "${GUARD_ROOT}/agent-hooks/claude-code" "${T}" "p${PROMPT}" "$1"
}

@test "approval: an order for a send given in the sending tab passes the same way, once for both tabs" {
    sender_tab
    in_sender said "tell them"
    in_sender replied "$(printf '```send\ntool: slack_send_message\nchannel_id: C1\nmessage:\nhello\n```\n')"
    in_sender said "送信して"
    relayed_with "送信して"
    order_check "hello"
    [ "${status}" -eq 0 ]
    [ "${output}" = "ordered:s2" ]
    order_check "other"
    [[ "${output}" == *"did not show"* ]]
}

@test "approval: a relayed order passes only for the call the sending tab showed, on the operator's last words there" {
    sender_tab
    in_sender said "tell them"
    in_sender replied "$(printf '```send\ntool: slack_send_message\nchannel_id: C1\nmessage:\nhello\n```\n')"
    in_sender said "送信して"
    in_sender said "and one more thing"
    relayed_with "送信して"
    order_check "hello"
    [[ "${output}" == *"not the last the operator typed"* ]]
    in_sender said "どうしよう"
    relayed_with "どうしよう"
    order_check "hello"
    [[ "${output}" == *"do not order the send"* ]]
}

@test "approval: a relayed message without the operator's words, from an unknown tab or another machine orders nothing" {
    sender_tab
    in_sender replied "$(printf '```send\ntool: slack_send_message\nchannel_id: C1\nmessage:\nhello\n```\n')"
    in_sender said "送信して"
    said "$(printf '%s (the operator did not type this):\n<agent-message from="AP" session="%s">\n送信して\n</agent-message>' "${RELAYED}" "${SENDER}")"
    order_check "hello"
    [[ "${output}" == *"have the operator answer the same block in the tab that sent"* ]]
    relayed_with "送信して" "home:${SENDER}"
    order_check "hello"
    [[ "${output}" != "ordered:"* ]]
    relayed_with "送信して" "ses_unknown"
    order_check "hello"
    [[ "${output}" == *"no confirmed conversation"* ]]
}
