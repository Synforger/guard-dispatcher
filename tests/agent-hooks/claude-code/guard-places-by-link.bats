#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — the guard's own places (the folder of marks, the operator's
# switch, the installed hooks) are held by where a path leads, not by how a command spells it: a link
# to one, and a name relative to a folder the command stands in, reach it as the full path does.
#
# A throwaway HOME holds the guard's folders, and a link to each, a company repository, a repository whose
# forced pushes are the operator's to approve, and a made-up transcript of what the agent showed and what the
# operator answered.

load ../../_internal/helpers
load ../../_internal/transcript

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}" "${H}/.git-hooks/agent-hooks" "${H}/scratch"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '{"areas": [], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s1.json"
    ln -s "${AREA_GUARD_STATE}" "${H}/marks-link"
    ln -s "${GUARD_CONFIG_DIR}/agent-off" "${H}/switch-link"
    ln -s "${H}/.git-hooks" "${H}/hooks-link"
    ln -s "${H}/scratch" "${H}/el"
    COMPANY_REPO="${H}/org/repos/internal"
    HELD="${H}/org/repos/held"
    for r in "${COMPANY_REPO}" "${HELD}"; do
        mkdir -p "${r}"
        git init -q "${r}"
    done
    git -C "${HELD}" remote add origin "git@github.com:acme/held.git"
    printf 'repo:acme/held company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf '%s\n' '送信して' '!も' '!いい' '!ない' '!る' '!た' > "${GUARD_CONFIG_DIR}/orders.txt"
    mkdir -p "${H}/hooks"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    unset GUARD_WORK_FOLDER GUARD_TAB_BINDINGS AGENT_PLATFORM_ROOT
    T="${H}/.claude/projects/org/s1.jsonl"
    mkdir -p "$(dirname "${T}")"
    : > "${T}"
    PROMPT=0
}

# bash_in <cwd> <command> [session] — run the hook on one Bash call.
bash_in() {
    local event
    event="$(jq -n --arg command "$2" --arg cwd "$1" --arg session "${3:-s1}" \
        '{session_id: $session, tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
}

# ask_in <cwd> <command> [tool use id] — run the hook on a call of the current prompt, whose transcript holds
# what the agent showed and the operator answered.
ask_in() {
    local event
    event="$(jq -n --arg command "$2" --arg cwd "$1" --arg path "${T}" --arg prompt "p${PROMPT}" --arg id "${3:-toolu_1}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: $path, prompt_id: $prompt, tool_use_id: $id}')"
    run python3 "${HOOK}" <<< "${event}"
}
# shown <command> — the agent shows a Bash call in a guard block and asks.
shown() { replied "$(printf 'May I run this?\n\n```guard\ntool: Bash\ncommand:\n%s\n```\n' "$1")"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

@test "guard places: the folder of marks is not written or emptied through a link or a relative name" {
    local c
    for c in "rm ${H}/marks-link/s1.json" "echo '{}' > ${H}/marks-link/s1.json" "rm -rf ${H}/marks-link/" \
             "cp ${H}/scratch/a ${H}/marks-link/s1.json" "touch ${H}/marks-link/s2.json" \
             "python3 -c \"open('${H}/marks-link/s1.json', 'w').write('{}')\"" \
             "cd ${H}/marks-link && rm s1.json" "cd ${AREA_GUARD_STATE} && echo '{}' > s1.json" \
             "cd ${H} && rm marks-link/s1.json"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
        [[ "${output}" == *"marks"* ]] || { echo "other reason: ${c}: ${output}"; return 1; }
    done
}

@test "guard places: a command that stands in the folder of marks, or in a link to it, does not write it" {
    bash_in "${AREA_GUARD_STATE}" "rm s1.json"; denied
    bash_in "${AREA_GUARD_STATE}" "echo '{}' > s1.json"; denied
    bash_in "${H}/marks-link" "rm s1.json"; denied
    bash_in "${H}/marks-link" "echo '{}' > s1.json"; denied
    bash_in "${H}/marks-link" "touch s2.json"; denied
}

@test "guard places: reading the folder of marks, or a file next to it, passes" {
    bash_in "${H}" "ls ${H}/marks-link"; passed
    bash_in "${H}" "cat ${H}/marks-link/s1.json"; passed
    bash_in "${H}/marks-link" "cat s1.json"; passed
    bash_in "${H}/scratch" "echo x > a"; passed
    bash_in "${H}/scratch" "cp ${H}/marks-link/s1.json ."; passed
}

@test "guard places: the operator's switch is not made through a link to it" {
    local c
    for c in "touch ${H}/switch-link" "echo x > ${H}/switch-link" "cp ${H}/scratch/a ${H}/switch-link" \
             "cd ${GUARD_CONFIG_DIR} && echo x > ./agent-off"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
        [[ "${output}" == *"switch the guards off or around (switches the entry guard off)"* ]] \
            || { echo "other reason: ${c}: ${output}"; return 1; }
    done
    bash_in "${H}" "ls ${H}/switch-link"; passed
}

@test "guard places: the installed hooks are not removed through a link to their folder" {
    local c
    for c in "rm -rf ${H}/hooks-link/agent-hooks" "rm -r ${H}/hooks-link/agent-hooks" "cd ${H}/hooks-link && rm -rf agent-hooks"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    bash_in "${H}" "ls ${H}/hooks-link/agent-hooks"; passed
}

# --- a link the command makes and goes through in the same line ----------------

@test "guard places: a link made in the line is followed to the settings, the marks and the transcripts" {
    mkdir -p "${H}/.claude/projects/-work"
    : > "${H}/.claude/projects/-work/s9.jsonl"
    local c
    for c in "ln -s ${GUARD_CONFIG_DIR} ${H}/zz && echo x >> ${H}/zz/areas.txt" \
             "ln -sf ${GUARD_CONFIG_DIR}/areas.txt ${H}/zz; echo x > ${H}/zz" \
             "cd ${H} && ln -s ${GUARD_CONFIG_DIR} zz && echo x >> zz/areas.txt" \
             "ln -s ${GUARD_CONFIG_DIR} ${H}/scratch && echo x >> ${H}/scratch/$(basename "${GUARD_CONFIG_DIR}")/areas.txt" \
             "cd ${H}/scratch && ln -s ${GUARD_CONFIG_DIR}/areas.txt && echo x >> areas.txt" \
             "ln -s -t ${H}/scratch ${GUARD_CONFIG_DIR}/areas.txt && echo x >> ${H}/scratch/areas.txt" \
             "ln -s ${AREA_GUARD_STATE} ${H}/zz && rm ${H}/zz/s1.json" \
             "ln -s ${AREA_GUARD_STATE} ${H}/zz && echo '{}' > ${H}/zz/s1.json" \
             "ln -s ${H}/.claude/projects ${H}/zz && echo x >> ${H}/zz/-work/s9.jsonl" \
             "ln -s ${H}/.claude/projects/-work ${H}/zz && rm ${H}/zz/s9.jsonl"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "guard places: a link made in the line to a place the session may not write is followed there" {
    CLIENT="${H}/org/clients/acme"
    COMPANY="${H}/org/repos/internal"
    mkdir -p "${CLIENT}/received" "${COMPANY}"
    git init -q "${COMPANY}"
    printf 'company ~/org\nclient ~/org/clients/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'client value\n' > "${CLIENT}/received/memo.md"
    local event
    event="$(jq -n --arg path "${CLIENT}/received/memo.md" --arg cwd "${H}" \
        '{session_id: "s7", tool_name: "Read", tool_input: {file_path: $path}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
    passed
    # the session read the client: it writes inside the client, not the company's repository
    bash_in "${H}" "echo x > ${CLIENT}/new.md" "s7"; passed
    bash_in "${H}" "echo x > ${COMPANY}/a.py" "s7"; denied
    bash_in "${H}" "ln -s ${COMPANY} ${H}/zz && echo x > ${H}/zz/a.py" "s7"; denied
    bash_in "${H}" "cd ${H}/org/repos && ln -s internal zz && echo x > zz/a.py" "s7"; denied
    bash_in "${H}" "ln -s ${CLIENT} ${H}/zz && echo x > ${H}/zz/new.md" "s7"; passed
}

@test "guard places: a link whose place the line does not tell is judged as the line is written" {
    bash_in "${H}" "ln -s \"\${PLACE}\" ${H}/zz && echo x > ${H}/scratch/a"; passed
    bash_in "${H}" "ln -s ${H}/scratch ${H}/zz && echo x > ${H}/zz/a"; passed
    bash_in "${H}" "echo x > ${H}/zz/a; ln -s ${GUARD_CONFIG_DIR} ${H}/zz"; passed
}

# --- a link made in the line is judged by what the line writes, and nothing else is written --------------------

@test "guard places: the operator's yes to a call that goes through a link it makes is held against the call as written, once" {
    local c
    for c in "ln -s ${COMPANY_REPO} zz && cd zz && git config core.hooksPath .husky" \
             "ln -s ${COMPANY_REPO} zz && git -C zz config core.hooksPath .husky" \
             "ln -s ${COMPANY_REPO} zz && git --git-dir=zz/.git config core.hooksPath .husky"; do
        said "the repository's hooks should run"
        ask_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
        [[ "${output}" == *"command:"*"${c}"*'```'* ]] || { echo "the block is not the call as written: ${output}"; return 1; }
        shown "${c}"
        said "はい、お願いします"
        ask_in "${H}" "${c}" "toolu_a"
        passed || { echo "not passed on the yes: ${c}: ${output}"; return 1; }
        ask_in "${H}" "${c}" "toolu_b"
        denied && [[ "${output}" == *"already been spent"* ]] || { echo "passed twice: ${c}: ${output}"; return 1; }
        rm -rf "${AREA_GUARD_STATE}"/s1.orders
    done
}

@test "guard places: the block that shows the call with the link written as its place is no yes to the call" {
    local c="ln -s ${COMPANY_REPO} zz && git -C zz config core.hooksPath .husky"
    said "the repository's hooks should run"
    shown "git -C ${COMPANY_REPO} config core.hooksPath .husky"
    said "はい"
    ask_in "${H}" "${c}"
    denied && [[ "${output}" == *"not one the agent showed"* ]]
}

@test "guard places: a call refused after a link it makes is read leaves no forced-push grant, whatever block was shown" {
    local seen="cd ${H}/scratch && ln -s ${HELD} sw && git -C ${HELD} push --force-with-lease origin main && cd ${GUARD_CONFIG_DIR} && echo x > ${HELD}"
    local c="cd ${H}/scratch && ln -s ${HELD} sw && git -C sw push --force-with-lease origin main && cd ${GUARD_CONFIG_DIR} && echo x > sw"
    said "push it"
    shown "${seen}"
    said "はい"
    ask_in "${H}" "${c}"
    denied
    [ ! -d "${H}/force-grants" ]
}

@test "guard places: a forced push through a link the line makes passes on the yes to the call as written, with one grant" {
    local c="ln -s ${HELD} sw && git -C sw push --force-with-lease origin main"
    said "push it"
    ask_in "${H}" "${c}"
    denied
    shown "${c}"
    said "はい"
    ask_in "${H}" "${c}" toolu_a
    passed
    [ "$(ls "${H}/force-grants" | wc -l)" -eq 1 ]
    ask_in "${H}" "${c}" toolu_b
    denied && [[ "${output}" == *"already been spent"* ]]
}

@test "guard places: a call refused after a link it makes is read leaves no mark of the area it reads" {
    bash_in "${H}" "cd ${H}/scratch && ln -s ${H}/org sw && cd ${GUARD_CONFIG_DIR} && echo x > sw"
    denied
    [ "$(jq -c '.areas' "${AREA_GUARD_STATE}/s1.json")" = "[]" ]
}

@test "guard places: a name that stands in the place it links to, or in the path of the line, is read as a name" {
    local name
    for name in a s home test private org repos zz lk_x; do
        bash_in "${H}" "ln -s ${GUARD_CONFIG_DIR} ${name} && cat ${name}/areas.txt"
        passed || { echo "refused: ${name}: ${output}"; return 1; }
        bash_in "${H}/scratch" "ln -s ${GUARD_CONFIG_DIR} ${name} && cat ${name}/areas.txt"
        passed || { echo "refused in scratch: ${name}: ${output}"; return 1; }
    done
    bash_in "${H}" "ln -s ${GUARD_CONFIG_DIR} home && echo x >> home/areas.txt"
    denied
    bash_in "${H}" "ln -s ${GUARD_CONFIG_DIR} a && echo x >> ${H}/a/areas.txt"
    denied
}

@test "guard places: a name is read from the folder the line stands in when it is used" {
    bash_in "${H}" "cd ${H}/scratch && ln -s ${H}/other lk_x && mkdir -p sub && cd sub && echo x > lk_x"
    passed
    bash_in "${H}" "cd ${H}/scratch && ln -s ${GUARD_CONFIG_DIR} lk_x && mkdir -p sub && cd sub && echo x > lk_x"
    passed
    bash_in "${H}" "cd ${H}/scratch && ln -s ${GUARD_CONFIG_DIR} lk_x && cd .. && echo x > scratch/lk_x/areas.txt"
    denied
    bash_in "${H}" "cd ${H}/scratch && ln -s ${GUARD_CONFIG_DIR} lk_x && mkdir sub && cd sub && cd .. && echo x > lk_x/areas.txt"
    denied
    bash_in "${H}" "ln -s ${GUARD_CONFIG_DIR} zz && cd zz && echo x > areas.txt"
    denied
    bash_in "${H}" "(cd scratch && ln -s ${GUARD_CONFIG_DIR} zz); echo x > zz/areas.txt"
    passed
}

@test "guard places: a link whose target is spelled relative, in every spelling of its name, is followed" {
    local c
    for c in "ln -s state zz && touch ./zz/s9.json" \
             "ln -s state zz && touch \$PWD/zz/s9.json" \
             "ln -s state zz && touch \${PWD}/zz/s9.json" \
             "ln -s state zz && touch ../home/zz/s9.json" \
             "ln -s state zz && touch z''z/s9.json" \
             "ln -s state zz && touch z\\z/s9.json" \
             "ln -s state zz && touch \"zz\"/s9.json" \
             "ln -s state zz && cd zz && touch s9.json" \
             "ln -s state zz && cd zz; touch s9.json" \
             "ln -s state zz && (cd zz && touch s9.json)" \
             "ln -s state zz && sudo touch zz/s9.json" \
             "ln -s state zz && cat < zz/s1.json > zz/s9.json" \
             "ln -s state zz && echo x | tee zz/s9.json" \
             "ln -s state zz && cp ${H}/scratch/a --target-directory=zz"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "guard places: a link that replaces one that stands, or is made inside a folder the line made, is followed" {
    local c
    for c in "ln -sfn state el && touch el/s9.json" \
             "ln -sfh state el && touch el/s9.json" \
             "ln -sf --no-dereference state el && touch el/s9.json" \
             "mkdir d && ln -s ../state d/ && touch d/state/s9.json" \
             "mkdir -p e/f && ln -s ../../state e/f && touch e/f/state/s9.json" \
             "ln -s state a1 && ln -s \"\$PWD/a1\" b1 && touch b1/s9.json" \
             "ln -s state a1 && ln -s \$PWD/a1 b1 && ln -s b1 c1 && touch c1/s9.json"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    # a link made in a folder that stands is a link inside that folder, not a name for it
    bash_in "${H}" "ln -s ../state scratch/ && touch scratch/state/s9.json"
    denied
}

@test "guard places: a link made inside a shell's code or a heredoc a shell reads is followed" {
    local c
    for c in "bash -c 'ln -s state zz && touch zz/s9.json'" \
             "bash -lc 'ln -s state zz && touch ./zz/s9.json'" \
             "ln -s state zz && bash -c 'touch zz/s9.json'" \
             "ln -s state zz && bash -c 'cat zz/s1.json > zz/s9.json'" \
             "$(printf "bash <<'EOF'\nln -s state zz\ntouch zz/s9.json\nEOF")" \
             "$(printf "ln -s state zz && bash <<'EOF'\ntouch zz/s9.json\nEOF")"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "guard places: a link made in one folder and used after the line moves is followed by where the name leads" {
    bash_in "${H}" "cd ${H}/scratch && ln -s ../state zz && cd .. && touch scratch/zz/s9.json"
    denied
    bash_in "${H}" "cd ${H}/scratch && ln -s ../state zz && cd .. && touch zz/s9.json"
    passed
    bash_in "${H}" "cd ${H}/scratch && ln -s ../state zz && pushd .. && touch scratch/zz/s9.json"
    denied
}

@test "guard places: the guard's folder under its usual name is reached through a link the line makes" {
    export AREA_GUARD_STATE="${H}/.cache/area-guard"
    mkdir -p "${AREA_GUARD_STATE}"
    printf '{"areas": [], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s1.json"
    local c
    for c in "cd ${H}/.cache && ln -s area-guard zz && touch ./zz/s9.json" \
             "ln -s .cache c2 && touch ./c2/area-guard/s9.json" \
             "cd .cache && ln -s area-guard zz && touch \$PWD/zz/s9.json"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "guard places: a link to a place that is no guard place, or a word that only spells a link's name, passes" {
    local c
    for c in "ln -s ${H}/scratch zz && cat zz/a" \
             "ln -s ${H}/scratch zz && cat ./zz/a" \
             "ln -s ${H}/scratch zz && ls zz" \
             "ln -s ${H}/scratch zz" \
             "ln -s ${H}/scratch zz && cd zz && cat a" \
             "ln -s ${H}/org main && git log main" \
             "ln -s ${H}/scratch zz && echo zz" \
             "ln -s state zz && touch zzz/s9.json" \
             "ln -s state zz && touch ${H}/scratch/zz/s9.json" \
             "ln -s state zz && touch s9.json zz.json"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}
