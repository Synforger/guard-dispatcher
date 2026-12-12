#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + push_options.py — a push that forces a default branch (main,
# master, develop, the branch the remote's HEAD names) of a repository whose `repo:` line in
# destinations.txt ends with `order` is the operator's own to make: no yes opens it. A forced push of any
# other branch, and every other push, goes as before.
#
# A throwaway HOME holds two repositories with a GitHub remote: one declared `order`, one declared
# without it, the first with a feature branch checked out; a made-up transcript holds what the operator
# answered.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
HELD_URL="git@github.com:acme/held.git"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    HELD="${H}/org/repos/held"
    FREE="${H}/org/repos/free"
    for r in "${HELD}" "${FREE}"; do
        mkdir -p "${r}"
        git init -q "${r}"
    done
    git -C "${HELD}" remote add origin "${HELD_URL}"
    git -C "${HELD}" symbolic-ref HEAD refs/heads/feature/x
    git -C "${FREE}" remote add origin "git@github.com:acme/free.git"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER GUARD_TAB_BINDINGS AGENT_PLATFORM_ROOT
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'repo:acme/held company order\nrepo:acme/free company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf '%s\n' '送信して' '!も' '!いい' '!ない' '!る' '!た' > "${GUARD_CONFIG_DIR}/orders.txt"
    mkdir -p "${H}/hooks"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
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

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
# held <command> — the command is stopped as the operator's own to make, naming the form that forces it.
held() {
    bash_in "${HELD}" "$1"
    denied && [[ "${output}" == *"the operator's own to do by hand"* ]] || { echo "not held: $1 -> ${output}"; return 1; }
}
unheld() {
    bash_in "${HELD}" "$1"
    passed || { echo "held: $1 -> ${output}"; return 1; }
}

@test "force push: every form that forces a default branch is the operator's own to make" {
    local command
    for command in "git push -f origin main" "git push --force origin master" "git push --force-with-lease origin develop" \
        "git push --force-with-lease=main:abc123 origin main" "git push --force-if-includes origin main" \
        "git push --mirror" "git push --force --all" "git push -uf origin main" "git push -fu origin main" \
        "git push origin +main" "git push origin +HEAD:refs/heads/main" "git push origin +feature/x:main" \
        "git push --force-w origin main" "git push -o ci -f origin main" "git push -o ci origin +main" \
        "git push -- origin +main" "git push origin +refs/heads/*:refs/heads/*" "git push -f origin feature/x main"; do
        held "${command}"
    done
}

@test "force push: a default branch is the one a remote's HEAD names too" {
    unheld "git push -f origin trunk"
    git -C "${HELD}" -c user.name=a -c user.email=a@example.com commit -q --allow-empty -m x
    git -C "${HELD}" update-ref refs/remotes/origin/trunk HEAD
    git -C "${HELD}" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
    held "git push -f origin trunk"
    held "git push -f origin main"
    unheld "git push -f origin feature/x"
}

@test "force push: a forced push with no branch named writes the branch checked out" {
    unheld "git push -f"
    unheld "git push --force-with-lease origin"
    unheld "git push origin +HEAD"
    git -C "${HELD}" symbolic-ref HEAD refs/heads/main
    held "git push -f"
    held "git push --force-with-lease origin"
    held "git push origin +HEAD"
    held "git push --force origin HEAD:refs/heads/x HEAD"
    git -C "${HELD}" -c user.name=a -c user.email=a@example.com commit -q --allow-empty -m x
    git -C "${HELD}" checkout -q --detach
    held "git push -f"
}

@test "force push: a forced push of another branch goes as before" {
    local command
    for command in "git push -f origin feature/x" "git push --force-with-lease origin feature/y" "git push origin +feature/x" \
        "git push origin +HEAD:refs/heads/topic" "git push -f origin HEAD"; do
        unheld "${command}"
    done
}

@test "force push: a forced push of a refspec, a tag or a lease on another branch goes as before" {
    local command
    for command in "git push -f origin src:refs/heads/topic" "git push --force-with-lease=topic:abc123 origin topic" \
        "git push -f origin v1.0" "git push -f origin refs/tags/v1.0" "git push --force --tags"; do
        unheld "${command}"
    done
}

@test "force push: a refusal names the form and the destination, and shows no block to answer" {
    said "push the rebased branch"
    bash_in "${HELD}" "git push --force-with-lease origin main"
    denied
    local reason
    reason="$(jq -r '.hookSpecificOutput.permissionDecisionReason' <<< "${output}")"
    [[ "${reason}" == *"--force-with-lease to ${HELD_URL}"* ]]
    [[ "${reason}" == *"default branch"* ]]
    [[ "${reason}" != *'```guard'* ]]
}

@test "force push: a push that forces nothing goes as before" {
    local command
    for command in "git push" "git push origin main" "git push -u origin main" "git push --tags" \
        "git push origin :old-branch" "git push --delete origin old"; do
        unheld "${command}"
    done
}

@test "force push: a value is not read as an option, nor a word after --" {
    local command
    for command in "git push -o -f origin main" "git push --push-option=-f origin main" \
        "git push --no-force-with-lease origin main" "git push -- origin main" \
        "git push origin refs/heads/a:refs/heads/b" "git push --repo origin main"; do
        unheld "${command}"
    done
}

@test "force push: a repository whose line has no order is not held" {
    bash_in "${FREE}" "git push --force origin main"; passed
    bash_in "${FREE}" "git push origin +main"; passed
    bash_in "${FREE}" "git push --mirror"; passed
}

@test "force push: it is the destination that is held, wherever the command stands" {
    bash_in "${FREE}" "git -C ${HELD} push --force origin main"
    denied
    bash_in "${FREE}" "cd ${HELD} && git push -f origin main"
    denied
    bash_in "${HELD}" "git push --force git@github.com:acme/free.git main"
    passed
    bash_in "${FREE}" "git push --force ${HELD_URL} main"
    denied
}

@test "force push: every form that deletes a default branch is the operator's own to make" {
    local command
    for command in "git push origin :main" "git push origin :master" "git push origin :develop" \
        "git push origin :refs/heads/main" "git push origin +:main" "git push --delete origin main" \
        "git push -d origin master" "git push --del origin develop" "git push --delete origin refs/heads/main" \
        "git push origin --delete main" "git push -o ci --delete origin main" "git push -ud origin main" \
        "git push origin :feature/x :main" "git push --delete origin feature/x main" \
        "git push origin :refs/heads/*"; do
        held "${command}"
    done
}

@test "force push: a deletion names the form and the destination, and says it may delete" {
    bash_in "${HELD}" "git push origin :main"
    denied
    local reason
    reason="$(jq -r '.hookSpecificOutput.permissionDecisionReason' <<< "${output}")"
    [[ "${reason}" == *":main to ${HELD_URL}"* ]]
    [[ "${reason}" == *"delete a default branch"* ]]
    [[ "${reason}" != *'```guard'* ]]
}

@test "force push: a deletion of the branch the remote's HEAD names is held, of another branch or a tag goes as before" {
    unheld "git push origin :trunk"
    git -C "${HELD}" -c user.name=a -c user.email=a@example.com commit -q --allow-empty -m x
    git -C "${HELD}" update-ref refs/remotes/origin/trunk HEAD
    git -C "${HELD}" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
    held "git push origin :trunk"
    held "git push --delete origin trunk"
    unheld "git push origin :feature/x"
}

@test "force push: a deletion of another branch or a tag goes as before, and a value is not read as --delete" {
    local command
    for command in "git push --delete origin feature/x" "git push -d origin old" \
        "git push origin :refs/tags/main" "git push --delete origin refs/tags/main" "git push --delete origin" \
        "git push -o -d origin main" "git push --push-option=-d origin main"; do
        unheld "${command}"
    done
}

@test "force push: a deletion with no branch named deletes nothing, and a repository without order is not held" {
    unheld "git push --delete origin"
    bash_in "${FREE}" "git push origin :main"; passed
    bash_in "${FREE}" "git push --delete origin main"; passed
    bash_in "${FREE}" "git -C ${HELD} push origin :main"; denied
}

@test "force push: a deletion in a shell's -c string or a script the command runs is held too" {
    held "bash -c 'git push origin :main'"
    unheld "bash -c 'git push origin :feature/x'"
    printf '#!/bin/sh\ngit push --delete origin main\n' > "${HELD}/drop.sh"
    held "bash drop.sh"
}

@test "force push: a force in a shell's -c string or a script the command runs is held too" {
    held "bash -c 'git push --force origin main'"
    unheld "bash -c 'git push --force origin feature/x'"
    printf '#!/bin/sh\ngit push origin +main\n' > "${HELD}/ship.sh"
    held "bash ship.sh"
    held "bash < ship.sh"
    held "cat ship.sh | sh"
    printf 'echo hello\n' > "${HELD}/hello.sh"
    unheld "bash hello.sh"
}

@test "force push: no yes of the operator's opens it" {
    said "push the rebased branch"
    held "git push --force-with-lease origin main"
    replied "$(printf 'May I run this?\n\n```guard\ntool: Bash\ncommand:\ngit push --force-with-lease origin main\n```\n')"
    said "はい"
    held "git push --force-with-lease origin main"
    [ ! -d "${H}/force-grants" ]
}

@test "force push: a forced push that also goes around the hooks is refused as a skip" {
    bash_in "${HELD}" "GUARD_CORPUS_SKIP=1 git push --force origin main"
    denied
    [[ "${output}" == *"the operator's own to do by hand"* ]]
}

@test "force push: several forced pushes in one call are refused for the repository that is held" {
    held "git push --force origin main && git -C ${FREE} push -f && git push origin +other"
    unheld "git push --force origin feature/x && git -C ${FREE} push -f && git push origin +other"
}
