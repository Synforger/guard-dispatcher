#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + linked_names.py — a call that makes a link and goes through it
# in the same line is judged as written and as written through the places the links lead to. The
# operator's word and what a refused call leaves behind are those of the call as the agent made it,
# and a name is read by where it leads (`./zz`, `$PWD/zz`, `z''z`, after a `cd`), not by how it is spelled.
#
# A throwaway HOME holds the guard's folders, a company folder with a repository in it that holds its
# hooks to the operator's yes, and a made-up transcript of what the agent showed and the operator answered.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
HELD_URL="git@github.com:acme/held.git"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    HELD="${H}/org/repos/held"
    mkdir -p "${HELD}" "${H}/scratch" "${H}/other"
    git init -q "${HELD}"
    git -C "${HELD}" remote add origin "${HELD_URL}"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER GUARD_TAB_BINDINGS AGENT_PLATFORM_ROOT
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}" "${H}/.git-hooks/agent-hooks" "${H}/hooks"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'repo:acme/held company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf '%s\n' '送信して' '!も' '!いい' '!ない' '!る' '!た' > "${GUARD_CONFIG_DIR}/orders.txt"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    printf '{"areas": [], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s1.json"
    T="${H}/.claude/projects/org/s1.jsonl"
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
    PROMPT=0
}

# shown <command> — the agent shows a Bash call in a guard block and asks.
shown() { replied "$(printf 'May I run this?\n\n```guard\ntool: Bash\ncommand:\n%s\n```\n' "$1")"; }
# bash_in <cwd> <command> [tool use id] — run the hook on a call of the current prompt.
bash_in() {
    local event
    event="$(jq -n --arg c "$2" --arg cwd "$1" --arg p "${T}" --arg q "p${PROMPT}" --arg u "${3:-toolu_1}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $cwd, hook_event_name: "PreToolUse",
          transcript_path: $p, prompt_id: $q, tool_use_id: $u}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
marks() { jq -c '.areas' "${AREA_GUARD_STATE}/s1.json"; }

# --- the operator's yes, to the call as the agent made it ------------------------

@test "linked line: a yes to the call as shown passes it once, and the next call asks again" {
    local command
    for command in "ln -s ${HELD} L && cd L && git config core.hooksPath .husky" \
                   "ln -s ${HELD} L && git -C L config core.hooksPath .husky" \
                   "ln -s ${HELD} L && git --git-dir=L/.git config core.hooksPath .husky"; do
        said "the template's hooks should run"
        bash_in "${H}/scratch" "${command}"
        denied || { echo "not asked: ${command}"; return 1; }
        local block
        block="$(jq -r '.hookSpecificOutput.permissionDecisionReason' <<< "${output}" | sed -n '/^```guard$/,$p')"
        [ "${block}" = "$(printf '```guard\ntool: Bash\ncommand:\n%s\n```' "${command}")" ] \
            || { echo "the box is not the call as made: ${block}"; return 1; }
        shown "${command}"
        said "はい"
        bash_in "${H}/scratch" "${command}"
        passed || { echo "not passed on the yes: ${command}"; return 1; }
        bash_in "${H}/scratch" "${command}" toolu_2
        denied || { echo "passed a second time: ${command}"; return 1; }
        [[ "${output}" == *"already been spent"* ]]
    done
}

# --- what a refused call leaves behind -------------------------------------------

@test "linked line: a call refused as made leaves no grant for a forced push and no mark" {
    local command="cd ${H}/scratch && ln -s ${HELD} sw && git -C sw push --force-with-lease origin main; python3 peers.py --places"
    said "push it"
    shown "${command}"
    said "はい"
    bash_in "${H}" "${command}"
    denied
    [[ "${output}" == *"--places"* ]]
    [ ! -d "${H}/force-grants" ]
    # the same push, with nothing refusing it after: the yes is to the call as shown, and it grants
    command="cd ${H}/scratch && ln -s ${HELD} sw && git -C sw push --force-with-lease origin main"
    said "push it"
    shown "${command}"
    said "はい"
    bash_in "${H}" "${command}"
    passed
    [ "$(ls "${H}/force-grants" | wc -l)" -eq 1 ]
    rm -r "${H}/force-grants"
    printf '{"areas": [], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s1.json"
    command="cd ${H}/scratch && ln -s ${H}/org sw && cd ${GUARD_CONFIG_DIR} && echo x > sw"
    bash_in "${H}" "${command}"
    denied
    [ "$(marks)" = "[]" ]
}

@test "linked line: a call that passes leaves the marks and grants of the places its links lead to" {
    printf 'x\n' > "${H}/org/doc.md"
    bash_in "${H}" "ln -s ${H}/org zz && cat zz/doc.md"
    passed
    [ "$(marks)" = '["company"]' ]
}

# --- a name is read by where it leads --------------------------------------------

@test "linked line: a name that stands in the path of what the link leads to does not turn it into a link to itself" {
    local name
    for name in a home test private lk_x; do
        bash_in "${H}" "ln -s ${GUARD_CONFIG_DIR} ${name} && cat ${name}/areas.txt"
        passed || { echo "refused for the name ${name}"; return 1; }
    done
    bash_in "${H}" "cd ${H}/scratch && ln -s ${H}/other lk_x && mkdir -p sub && cd sub && echo x > lk_x"
    passed
}

@test "linked line: a relative target is read from the folder the link is made in" {
    local c
    for c in "ln -s .config/guard zz && echo x >> ./zz/areas.txt" \
             "ln -s .config/guard zz && echo x >> \$PWD/zz/areas.txt" \
             "ln -s .config/guard zz && echo x >> \${PWD}/zz/areas.txt" \
             "ln -s .config/guard zz && echo x >> z''z/areas.txt" \
             "ln -s .config/guard zz && echo x >> z\\z/areas.txt" \
             "ln -s .config/guard zz && echo x >> \"zz\"/areas.txt" \
             "cd ${H}/scratch && ln -s ../.config/guard zz && cd .. && echo x >> scratch/zz/areas.txt" \
             "cd ${H}/scratch && ln -s ../.config/guard zz && cd zz && echo x >> areas.txt" \
             "ln -s state zz && touch ./zz/s9.json" \
             "ln -s state zz && touch \$PWD/zz/s9.json" \
             "ln -s state zz && touch ../home/zz/s9.json" \
             "ln -s state zz && touch z''z/s9.json" \
             "ln -s state zz && touch z\\z/s9.json" \
             "ln -s state zz && D=zz; touch \$D/s9.json" \
             "T=${H}/state; ln -s \"\$T\" zz && touch zz/s9.json" \
             "L=zz; ln -s state \"\$L\" && touch zz/s9.json"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "linked line: a link that replaces a link there, a folder the line made, and a chain are read as the shell does" {
    ln -s "${H}/other" "${H}/el"
    local c
    for c in "ln -sfn state el && touch el/s9.json" \
             "ln -sn state el && touch el/s9.json" \
             "ln -shf state el && touch el/s9.json" \
             "mkdir d && ln -s ../state d/ && touch d/state/s9.json" \
             "mkdir -p d/e && ln -s ../../state d/e/ && touch d/e/state/s9.json" \
             "ln -s state a1 && ln -s \"\$PWD/a1\" b1 && touch b1/s9.json" \
             "ln -s state a1 && ln -s a1 b1 && touch b1/s9.json" \
             "ln -s state a1 && ln -s a1 b1 && ln -s b1 c1 && touch c1/s9.json"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    # a link made into the folder a link leads to is made there, and not as the name of the link
    bash_in "${H}" "ln -s state el && touch el/s9.json"
    passed
}

@test "linked line: a line a shell is given, and code, are read where they run" {
    local c
    for c in "bash -c 'ln -s state zz && touch zz/s9.json'" \
             "bash -c 'ln -s state zz' && touch zz/s9.json" \
             "bash -c 'cd ${H}/scratch && ln -s ../state zz' && touch scratch/zz/s9.json" \
             "ln -s state zz && bash -c 'touch zz/s9.json'" \
             "ln -s state zz && python3 -c \"open('zz/s9.json', 'w')\"" \
             "$(printf "bash <<'EOF'\nln -s state zz\ntouch zz/s9.json\nEOF")" \
             "$(printf "ln -s state zz && bash <<'EOF'\ntouch zz/s9.json\nEOF")" \
             "$(printf "ln -s state zz && cat <<'EOF' > zz/s9.json\nx\nEOF")"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "linked line: a link that harms nothing, or whose name is another word of the line, passes" {
    local c
    for c in "ln -s ${H}/scratch zz && cat zz/a" \
             "ln -s ${H}/scratch zz && echo x > zz/b" \
             "ln -s ${H}/scratch main && git log main" \
             "ln -s ${H}/scratch s && ls s" \
             "ln -s ${H}/scratch/a ${H}/scratch/a2" \
             "ln -s ../x y && echo done"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}
