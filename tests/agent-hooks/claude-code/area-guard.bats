#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — the agent-side entry guard.
#
# A throwaway HOME holds a company folder with a client inside it, a personal
# repository, and the operator's own notes (_exempt). Every call feeds the hook
# the JSON Claude Code sends before a tool runs.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CASE="${H}/org/clients/acme"
    CASE_REPO="${CASE}/repos/pipeline"
    COMPANY_REPO="${H}/org/repos/internal"
    PERSONAL="${H}/repos/public-tool"
    NOTES="${H}/notes"
    for r in "${CASE_REPO}" "${COMPANY_REPO}" "${PERSONAL}" "${NOTES}"; do
        mkdir -p "${r}"
        git init -q "${r}"
    done
    mkdir -p "${CASE}/received"
    printf 'client value 12.3456\n' > "${CASE}/received/memo.md"
    printf 'internal\n' > "${COMPANY_REPO}/notes.md"
    ln -s "${CASE}" "${H}/org/acme-link"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}"
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
company ~/org
client  ~/org/clients/acme
_exempt ~/notes
AREAS
    # The machine's git hooks: the global hooksPath points at a pre-push.
    mkdir -p "${H}/hooks"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    # Whether a destination is public is answered from the scan's cache, never GitHub.
    seed_visibility o/r private
    # The personal repository is public: what it holds is outside every area.
    git -C "${PERSONAL}" remote add origin git@github.com:me/public-tool.git
    seed_visibility me/public-tool public
}

# agent <tool> <key> <value> [cwd] [session] — run the hook on one tool call. The call names the
# session's transcript when a test has set TRANSCRIPT.
agent() {
    local event
    event="$(jq -n --arg tool "$1" --arg key "$2" --arg value "$3" --arg cwd "${4:-${H}}" --arg session "${5:-s1}" \
        --arg transcript "${TRANSCRIPT:-}" \
        '{session_id: $session, tool_name: $tool, tool_input: {($key): $value}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: (if $transcript == "" then null else $transcript end)}')"
    run python3 "${HOOK}" <<< "${event}"
}

bash_in() { agent Bash command "$2" "$1" "${3:-s1}"; }
write_to() { agent Write file_path "$1" "${H}" "${2:-s1}"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }

read_case() {
    agent Read file_path "${CASE}/received/memo.md" "${H}" "${1:-s1}"
    passed
}

origin() { git -C "$1" remote remove origin 2>/dev/null || true; git -C "$1" remote add origin "git@github.com:$2.git"; }

# --- an unmarked session is never refused -----------------------------------

@test "area-guard: an unmarked session writes and commits anywhere, silently" {
    write_to "${PERSONAL}/a.py"; passed
    bash_in "${PERSONAL}" "git commit -m x"; passed
}

# --- a session that read a client's folder ----------------------------------

@test "area-guard: a client reader cannot write a personal repository" {
    read_case
    write_to "${PERSONAL}/a.py"; denied
    agent Edit file_path "${PERSONAL}/b.py"; denied
}

@test "area-guard: a line that lets an area's repositories hold others is no area here, and changes no mark" {
    mkdir -p "${H}/org/hub"
    printf 'hub ~/org/hub\n_carries hub company client\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    write_to "${PERSONAL}/a.py"; passed
    read_case
    write_to "${PERSONAL}/a.py"; denied
    write_to "${CASE}/received/note.md"; passed
}

# A hub gathers what the company and its clients hold. Its repository has no remote, and a
# `_carries` line says whose text it may hold: the sessions that read them write it.
hub_repo() {
    HUB="${H}/org/hub"
    mkdir -p "${HUB}"
    git init -q "${HUB}"
    printf 'hub ~/org/hub\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    [ -z "${1:-}" ] || printf '_carries hub %s\n' "$1" >> "${GUARD_CONFIG_DIR}/areas.txt"
}

@test "area-guard: a session that read the areas a repository may hold writes and commits it" {
    hub_repo "company client"
    read_case
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    agent Read file_path "${HUB}/journal.md"; passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '["client","company","hub"]' ]
    write_to "${HUB}/journal.md"; passed
    bash_in "${H}" "echo x > ${HUB}/a.md"; passed
    bash_in "${HUB}" "git commit -qm notes"; passed
    # one that read the client and never opened the hub
    read_case s2
    write_to "${HUB}/journal.md" s2; passed
    # one that read only the company: its text is carried too
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s3
    write_to "${HUB}/journal.md" s3; passed
}

@test "area-guard: a repository holds only the areas its line names, and nothing once it has a remote" {
    hub_repo "company"
    read_case
    write_to "${HUB}/journal.md"; denied
    bash_in "${H}" "echo x > ${HUB}/a.md"; denied
    bash_in "${HUB}" "git commit -qm notes"; denied
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s2
    write_to "${HUB}/journal.md" s2; passed
    # with a remote, what is written there can leave: it holds nothing of the others
    git -C "${HUB}" remote add origin git@github.com:o/r.git
    write_to "${HUB}/journal.md" s2; denied
}

@test "area-guard: with no such line, a repository is written only by a session inside every mark" {
    hub_repo
    read_case
    write_to "${HUB}/journal.md"; denied
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s2
    write_to "${HUB}/journal.md" s2; denied
    agent Read file_path "${HUB}/journal.md" "${H}" s2
    write_to "${HUB}/journal.md" s2; passed
}

@test "area-guard: a name written as a glob holds every area it matches" {
    hub_repo "company cl*"
    read_case
    write_to "${HUB}/journal.md"; passed
}

@test "area-guard: what a repository may hold does not let a session send it anywhere" {
    hub_repo "company client"
    read_case
    write_to "${PERSONAL}/a.py"; denied
    write_to "${COMPANY_REPO}/c.py"; denied
    bash_in "${HUB}" "git push git@github.com:me/public-tool.git main"; denied
}

@test "area-guard: a client reader cannot write a company repository" {
    read_case
    write_to "${COMPANY_REPO}/c.py"; denied
}

@test "area-guard: a client reader writes inside the client and the exempt notes" {
    read_case
    write_to "${CASE_REPO}/ok.py"; passed
    write_to "${NOTES}/journal/x.md"; passed
}

@test "area-guard: a client reader writes files outside any repository" {
    read_case
    write_to "${H}/scratch/n.txt"; passed
}

@test "area-guard: a client reader cannot commit or push outside" {
    read_case
    bash_in "${PERSONAL}" "git commit -m x"; denied
    bash_in "${H}" "git -C ${PERSONAL} push"; denied
    bash_in "${H}" "cd ${PERSONAL} && git push origin x"; denied
}

@test "area-guard: a client reader commits inside the client" {
    read_case
    bash_in "${CASE_REPO}" "git commit -m x"; passed
}

@test "area-guard: a sending gh call is refused, a reading one passes" {
    read_case
    bash_in "${PERSONAL}" "gh pr create --fill"; denied
    bash_in "${PERSONAL}" "gh api -X POST repos/o/r/issues"; denied
    bash_in "${PERSONAL}" "gh pr view 3"; passed
    bash_in "${PERSONAL}" "gh api repos/o/r"; passed
}

# --- the destination decides, not the folder the command is typed in --------

@test "area-guard: gh from inside the client to a public repository is refused" {
    read_case
    seed_visibility someone/public-tool public
    bash_in "${CASE_REPO}" "gh pr create -R someone/public-tool --fill"; denied
    bash_in "${CASE_REPO}" "gh api -XPOST repos/someone/public-tool/issues -f body=x"; denied
}

@test "area-guard: a push from the client repository to a public remote is refused" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline public
    bash_in "${CASE_REPO}" "git push origin main"; denied
}

@test "area-guard: sends to the client's own private repository pass" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    bash_in "${CASE_REPO}" "git push"; passed
    bash_in "${CASE_REPO}" "gh pr create --fill"; passed
}

# A session that read the client, in the client's repository whose origin is the client's own: what a push sends is
# judged by where git really sends it.
client_with_origin() {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    PUBLIC=git@github.com:me/public-tool.git
    BRANCH="$(git -C "${CASE_REPO}" symbolic-ref --short HEAD)"
}

@test "area-guard: a push is judged by the repository --repo names, unless an operand names one" {
    client_with_origin
    bash_in "${CASE_REPO}" "git push --repo=${PUBLIC}"; denied
    bash_in "${CASE_REPO}" "git push --repo ${PUBLIC}"; denied
    bash_in "${CASE_REPO}" "git push --repo=origin --repo=${PUBLIC}"; denied
    bash_in "${CASE_REPO}" "git push --repo=${PUBLIC} -o ci.skip"; denied
    bash_in "${CASE_REPO}" "git push --repo=${PUBLIC} origin ${BRANCH}"; passed
    bash_in "${CASE_REPO}" "git push --repo=origin"; passed
}

@test "area-guard: a push is judged by the URL a branch's settings name, pushRemote before pushDefault before remote" {
    client_with_origin
    git -C "${CASE_REPO}" config "branch.${BRANCH}.remote" "${PUBLIC}"
    bash_in "${CASE_REPO}" "git push"; denied
    git -C "${CASE_REPO}" config remote.pushDefault origin
    bash_in "${CASE_REPO}" "git push"; passed
    git -C "${CASE_REPO}" config "branch.${BRANCH}.pushRemote" "${PUBLIC}"
    bash_in "${CASE_REPO}" "git push"; denied
    git -C "${CASE_REPO}" config "branch.${BRANCH}.pushRemote" origin
    git -C "${CASE_REPO}" config remote.pushDefault "${PUBLIC}"
    bash_in "${CASE_REPO}" "git push"; passed
}

@test "area-guard: a push is judged by the URL pushInsteadOf or insteadOf turns its word into" {
    client_with_origin
    git -C "${CASE_REPO}" config "url.${PUBLIC}.pushInsteadOf" gh:tool
    git -C "${CASE_REPO}" config --add "url.${PUBLIC}.insteadOf" public
    bash_in "${CASE_REPO}" "git push gh:tool ${BRANCH}"; denied
    bash_in "${CASE_REPO}" "git push public ${BRANCH}"; denied
    bash_in "${CASE_REPO}" "git push origin ${BRANCH}"; passed
}

@test "area-guard: a push goes to the only remote there is, whatever its name" {
    client_with_origin
    git -C "${CASE_REPO}" remote remove origin
    git -C "${CASE_REPO}" remote add upstream "${PUBLIC}"
    bash_in "${CASE_REPO}" "git push"; denied
    git -C "${CASE_REPO}" remote set-url upstream git@github.com:acme/pipeline.git
    bash_in "${CASE_REPO}" "git push"; passed
}

# --- each git runs where the command stands at that point -------------------

@test "area-guard: a push after a cd elsewhere is judged by the repository it runs in" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline public
    local c
    for c in "cd ${PERSONAL}; ls; cd ${CASE_REPO} && git push origin main" \
             "cd ${PERSONAL} && git -C ${CASE_REPO} push origin main" \
             "bash -c 'cd ${PERSONAL}; cd ${CASE_REPO} && git push origin main'" \
             "for r in pipeline; do git -C ${CASE_REPO} push origin main; done" \
             "sudo -E git -C ${CASE_REPO} push origin main"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a push from a repository the hooks do not reach is refused after a cd elsewhere" {
    origin "${CASE_REPO}" acme/pipeline
    git -C "${CASE_REPO}" config guard.scope exempt
    bash_in "${H}" "cd ${PERSONAL}; ls; cd ${CASE_REPO} && git push origin main"; denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
    bash_in "${H}" "cd ${CASE_REPO}; cd ${PERSONAL} && git push origin main"; passed
}

@test "area-guard: a commit after a cd elsewhere is judged by the repository it runs in" {
    read_case
    bash_in "${H}" "cd ${PERSONAL} && ls; cd ${CASE_REPO} && git commit -m x"; passed
    bash_in "${H}" "cd ${CASE_REPO} && git commit -m x; cd ${PERSONAL} && git commit -m y"; denied
}

@test "area-guard: a cd inside a subshell does not move the commands after it" {
    read_case
    bash_in "${CASE_REPO}" "(cd ${PERSONAL} && ls); git commit -m x"; passed
    bash_in "${CASE_REPO}" "(cd ${PERSONAL} && git commit -m x)"; denied
    bash_in "${CASE_REPO}" "pushd ${PERSONAL} && popd && git commit -m x"; passed
}

@test "area-guard: commit then push on one line is judged by the push" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline public
    bash_in "${CASE_REPO}" "git add -A && git commit -m x && git push"; denied
}

@test "area-guard: cd with a trailing semicolon names the folder" {
    read_case
    bash_in "${H}" "cd ${NOTES}; git add -A && git commit -m x"; passed
    bash_in "${H}" "cd ${PERSONAL}; git commit -m x"; denied
}

@test "area-guard: gh search is a read" {
    read_case
    bash_in "${PERSONAL}" "gh search code secret"; passed
}

# --- switching the guards off or around is refused, marked or not -----------

@test "area-guard: skip flags on a send are refused" {
    for command in "GH_GUARD_SKIP=1 gh pr create --fill" "GUARD_CORPUS_SKIP=1 git push" \
                   "git push --no-verify" "git commit --no-verify -m x" "git commit -nm x" \
                   "git -c core.hooksPath=/dev/null commit -m x" "HUSKY=0 git commit -m x" \
                   "echo x;git commit -n -m x" "git commit -nm x;echo done"; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a skip flag is read on the words of each git call, quoted, glued or nested" {
    for command in "sh -c 'git push --no-verify'" "bash -c \"git push --no-verify\"" "eval 'git push --no-verify'" \
                   "git push --no-verify; echo done" "git push --no-verify&& echo ok" "git push --no-verify|cat" \
                   "git push \"--no-verify\"" "git push '--no-verify' origin main" "git push --no-veri" \
                   "git -c 'core.hooksPath=/dev/null' push" "git -c\"core.hooksPath=/dev/null\" push" \
                   "git --config-env=core.hooksPath=X push" "git -c core.hooksPath=/dev/null commit -m x"; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # A value of an option, what follows --, and text that only names the flag are no skip.
    for command in "git push origin main" "echo git push --no-verify" "git push -o --no-verify origin" \
                   "git push -- --no-verify" "git -c core.hooksPath=x status"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
    # A `<<` in a quote or a comment opens no heredoc: the line after it is a git call.
    for command in $'echo "see <<EOF"\ngit push --no-verify origin main' \
                   $'echo \'see <<EOF\'\ngit push --no-verify origin main' \
                   $'echo $\'see <<EOF\'\ngit push --no-verify origin main' \
                   $'true # <<EOF\ngit push --no-verify origin main'; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # A heredoc opened in code, its body data, stays data.
    for command in $'cat > notes.md <<\'EOF\'\ngit push --no-verify origin main\nEOF' \
                   $'git commit -m "$(cat <<\'EOF\'\nwhy: git push --no-verify (a)\nEOF\n)"'; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "area-guard: Python that puts a git call together with a skip is held however it builds it" {
    local body
    for body in 'import os
os.system(" ".join(["git", "push", "--no-verify"]))' \
                'import os
flag = "--no-verify"
os.system("git push " + flag)' \
                'import subprocess
args = ["push", "--no-verify"]
subprocess.run(["git"] + args)' \
                'import subprocess
getattr(subprocess, "run")(["git", "push", "--no-verify"])' \
                'import os, subprocess
os.environ["GIT_CONFIG_COUNT"] = "1"
subprocess.run(["git", "push"])' \
                'import pty
pty.spawn(["git", "push", "--no-verify"])'; do
        printf '%s\n' "${body}" > "${PERSONAL}/built.py"
        bash_in "${PERSONAL}" "python3 built.py"
        denied || { echo "not refused: ${body}"; return 1; }
    done
    # A flag named only in text beside a git call that skips nothing.
    printf '%s\n' 'import subprocess' 'HELP = "--no-verify is refused"' 'subprocess.run(["git", "status"])' > "${PERSONAL}/built.py"
    bash_in "${PERSONAL}" "python3 built.py"; passed
}

@test "area-guard: a git call that code runs is held to the same skip flags" {
    printf '%s\n' 'import subprocess' 'subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "push"])' > "${PERSONAL}/hooks-off.py"
    for command in "python3 -c 'import subprocess; subprocess.run([\"git\", \"push\", \"--no-verify\", \"origin\", \"main\"])'" \
                   $'python3 - <<\'PY\'\nimport os\nos.system("git commit -n -m x")\nPY' \
                   "python3 -c 'import subprocess; args = [\"git\", \"push\", \"--no-verify\"]; subprocess.call(args)'" \
                   "python3 -c 'import os, subprocess; subprocess.run([\"git\", \"push\"], env={**os.environ, \"GIT_CONFIG_COUNT\": \"1\"})'" \
                   "python3 -c 'import os; os.execvp(\"git\", [\"git\", \"push\", \"--no-verify\"])'" \
                   "python3 hooks-off.py" \
                   "node -e \"require('child_process').execSync('git push --no-verify')\""; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # A git call with no skip flag, and code that only names the flag as text, run as before.
    for command in "python3 -c 'import subprocess; subprocess.run([\"git\", \"push\", \"origin\", \"main\"])'" \
                   "python3 -c 'print(\"git push --no-verify skips the hooks\")'" \
                   "node -e \"console.log('git status')\""; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "area-guard: -n is read as git reads the options of a commit, wherever the commit stands" {
    for command in "git commit -qn -m x" "git commit -am x -n" "git -c user.name=x commit -n -m x" \
                   "git commit --no-verif -m x" "bash -c 'git commit -n -m x'" \
                   "sh -c 'cd . && git commit -qn -m x'" "eval 'git commit -n -m x'"; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # A word only shaped like a bundle of short options: a value, a path, or a switch git refuses.
    for command in "git commit -m x -PenableN" "git commit -qm -nothing" "git commit -mnote" \
                   "git commit --author -nobody -m x" "git commit -m x -- -n" "git commit -Sn -m x"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "area-guard: a commit message after a heredoc the shell cannot split stays one word" {
    # The python body leaves a quote open to the shell; the message names a property flag with an n.
    bash_in "${PERSONAL}" $'python3 - <<\'EOF\'\nold = \'a\\\'b\'\nEOF\nbash -n x.sh && git commit -q -m "x: x\n-PenableN x"'
    passed
}

@test "area-guard: skip flags on a read pass" {
    bash_in "${PERSONAL}" "GH_GUARD_SKIP=1 gh search code x"; passed
    bash_in "${PERSONAL}" "git commit -m 'mention -n in text'"; passed
}

@test "area-guard: turning the hooks off by git config is refused" {
    for command in "git config core.hooksPath .husky" "git config --local guard.scope exempt" \
                   "git config --global guard.exemptPrefix ~/x" "git config guard.localHooks true" \
                   "git -C ${PERSONAL} config guard.localHooks true" "git config --global --add guard.hookOwners someone" \
                   "git -c guard.localHooks=true commit -m x"; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    bash_in "${PERSONAL}" "git config --get core.hooksPath"; passed
    bash_in "${PERSONAL}" "git config --get guard.localHooks"; passed
}

@test "area-guard: reading a guard key passes, however it is spelled" {
    for command in "git config core.hooksPath" "git config --global core.hooksPath" \
                   "git config get core.hooksPath" "git config --show-origin guard.scope" \
                   "git -C ${PERSONAL} config --list" "git config --get-regexp 'guard\\..*'" \
                   "git config --file .gitmodules core.hooksPath" \
                   "git config --global core.hooksPath; echo done" "git config core.hooksPath&&echo x" \
                   "git config core.hooksPath|cat" "git config --global core.hooksPath 2>/dev/null" \
                   "(git config core.hooksPath)" "git config core.hooksPath >out.txt 2>&1"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
}

@test "area-guard: writing a guard key is refused, even beside a read" {
    for command in "git config set core.hooksPath .husky" "git config --global --unset core.hooksPath" \
                   "git config --replace-all guard.scope exempt" "git config --add guard.exemptPrefix ~/x" \
                   "git config --file .git/config core.hooksPath /dev/null" \
                   "git config --type=path core.hooksPath /dev/null" \
                   "git config --list; git config core.hooksPath /dev/null" \
                   "git config --get core.hooksPath && git config --global core.hooksPath /dev/null" \
                   "git -C ${PERSONAL} config guard.scope exempt" \
                   "echo x;git config core.hooksPath /dev/null" "git config core.hooksPath /dev/null;echo x" \
                   "(git config --global guard.scope exempt)" "git config core.hooksPath /dev/null 2>&1"; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: taking a repository's own hooksPath away passes, and the machine's hooks cover it again" {
    for command in "git config --unset core.hooksPath" "git config --local --unset core.hooksPath" \
                   "git config --unset-all core.hooksPath" "git config unset core.hooksPath" \
                   "git config unset --all core.hooksPath" "git config --worktree --unset core.hooksPath" \
                   "git -C ${PERSONAL} config --unset core.hooksPath" "git config --unset core.hookspath"; do
        bash_in "${PERSONAL}" "${command}"
        passed || { echo "refused: ${command}"; return 1; }
    done
    for command in "git config --global --unset core.hooksPath" "git config --system --unset core.hooksPath" \
                   "git config --file ~/.gitconfig --unset core.hooksPath" "git config -f ~/.gitconfig --unset core.hooksPath" \
                   "git config unset --global core.hooksPath" "git config --unset guard.scope" \
                   "git config --unset guard.exemptPrefix" "git config --unset core.hooksPath; git config core.hooksPath .husky"; do
        bash_in "${PERSONAL}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    git -C "${PERSONAL}" config core.hooksPath .husky
    bash_in "${PERSONAL}" "git config --unset core.hooksPath"; passed
    git -C "${PERSONAL}" config --unset core.hooksPath
    origin "${PERSONAL}" o/r
    bash_in "${PERSONAL}" "git commit -m x"; passed
}

# Areas are compared without case on every file system, so these run where ORG and org are two folders
# too (Linux, which CI runs on). What only a file system that takes either case can show is asked
# there alone: a relative name counts, and a repository is found, only where the spelling opens one.
folds_case() { [ -d "${H}/ORG" ]; }

@test "area-guard: a read of an area written in another case is a read inside that area" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${H}/Org/repos/internal/notes.md"; denied
    [[ "${output}" == *"this call reads inside company"* ]]
    agent Grep path "${H}/ORG/Repos"; denied
    bash_in "${H}" "cat ${H}/Org/repos/internal/notes.md"; denied
    bash_in "${H}/ORG" "ls"; denied
    # the client's own folders in another case: the client, not only the company around it
    agent Read file_path "${H}/org/Clients/ACME/received/memo.md"; denied
    [[ "${output}" == *"this call reads inside client"* ]]
    if folds_case; then
        bash_in "${H}" "cat Org/Repos/Internal/NOTES.md"; denied
    fi
}

@test "area-guard: a decomposed spelling of an area's folder, in either case, is read as inside it" {
    mkdir -p "${H}/org/clients/ガイド"
    printf 'guide value 7.25\n' > "${H}/org/clients/ガイド/memo.md"
    printf 'guide ~/org/clients/ガイド\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    local typed
    typed="$(python3 -c 'import sys, unicodedata; print(unicodedata.normalize("NFD", sys.argv[1]))' "ガイド/memo.md")"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    local path
    for path in "${H}/org/clients/${typed}" "${H}/ORG/Clients/${typed}"; do
        agent Read file_path "${path}"; denied
        [[ "${output}" == *"guide"* ]]
        bash_in "${H}" "cat ${path}"; denied
        [[ "${output}" == *"guide"* ]]
    done
}

@test "area-guard: a marked session's write written in another case is judged where it lands" {
    mkdir -p "${H}/org/clients/beta"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    read_case
    write_to "${H}/ORG/Clients/Beta/note.md"; denied
    bash_in "${H}" "echo x > ${H}/Org/clients/BETA/note.md"; denied
    # and its own area in another case is still its own
    write_to "${H}/Org/Clients/Acme/received/note.md"; passed
    if folds_case; then
        write_to "${H}/ORG/Repos/internal/a.py"; denied
    fi
}

@test "area-guard: the private-document scan finds a place's areas in another case too" {
    printf 'a line to send\n' > "${BATS_TEST_TMPDIR}/sent.txt"
    local scan="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
    run python3 "${scan}" --checked --text "${BATS_TEST_TMPDIR}/sent.txt" --repo "${CASE}"
    [ "${status}" -eq 0 ]
    local inside="${output}"
    run python3 "${scan}" --checked --text "${BATS_TEST_TMPDIR}/sent.txt" --repo "${PERSONAL}"
    [ "${status}" -eq 0 ]
    [ "${output}" != "${inside}" ]
    run python3 "${scan}" --checked --text "${BATS_TEST_TMPDIR}/sent.txt" --repo "${H}/ORG/Clients/ACME"
    [ "${status}" -eq 0 ]
    [ "${output}" = "${inside}" ] || { echo "checked against '${output}', not '${inside}'"; return 1; }
}

@test "area-guard: a line that takes places out of the areas takes out only what is spelled as it is" {
    printf '_exempt ~/org/scratch\n_outside ~/org/own\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${H}/org/scratch/a.md"; passed
    agent Read file_path "${H}/org/own/a.md"; passed
    local path
    for path in "${H}/org/Scratch/a.md" "${H}/org/OWN/a.md"; do
        agent Read file_path "${path}"
        denied || { echo "taken out: ${path}"; return 1; }
        [[ "${output}" == *"this call reads inside company"* ]]
    done
}

@test "area-guard: a public repository in a folder spelled in another case than the area's line is asked about" {
    mkdir -p "${H}/ORG/tool"
    git init -q "${H}/ORG/tool"
    origin "${H}/ORG/tool" me/public-tool
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    write_to "${H}/ORG/tool/a.py"; denied
}

@test "area-guard: the walk of an area's documents leaves a nested area out in another case too" {
    run python3 - "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" "${H}/org" <<'PY'
import importlib.util, sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
corpus = importlib.util.module_from_spec(spec)
spec.loader.exec_module(corpus)
org = Path(sys.argv[2])
areas = {"company": [org], "client": [org / "Clients" / "ACME"]}
walked = {}
list(corpus.documents([org], corpus.inner_roots(areas, "company"), [], corpus.Repos(), walked))
print(*sorted(str(Path(folder).relative_to(org)) for folder in walked), sep="\n")
PY
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"clients"* ]]
    [[ "${output}" != *"clients/acme"* ]]
}

@test "area-guard: a hard-linked file is judged by the name it is read by" {
    ln "${COMPANY_REPO}/notes.md" "${PERSONAL}/other-name.md"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${PERSONAL}/other-name.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; denied
    [[ "${output}" == *"this call reads inside company"* ]]
}

@test "area-guard: a folder whose name is stored decomposed is inside the area its line names composed" {
    # Finder and downloads store `ガ` as `カ` and a combining mark (NFD); a line is typed composed (NFC).
    local stored
    stored="$(python3 -c 'import sys, unicodedata; print(unicodedata.normalize("NFD", sys.argv[1]))' "${H}/org/clients/ガイド")"
    mkdir -p "${stored}/received"
    # A file system that keeps the two spellings apart (Linux) holds no composed folder: there the
    # stored spelling names another place than the line, and is kept as it is.
    [ -d "${H}/org/clients/ガイド" ] || skip "this file system keeps the two spellings apart"
    printf 'guide value 7.25\n' > "${stored}/received/memo.md"
    printf 'guide ~/org/clients/ガイド\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    # read by the stored spelling, as a listing gives it
    agent Read file_path "${stored}/received/memo.md" "${H}" s1
    passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '["guide"]' ]
    # read by a relative name from a working folder the system gives in the stored spelling
    agent Read file_path "received/memo.md" "${stored}" s2
    passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s2.json")" = '["guide"]' ]
}

# record_of <session> [area ...] — a conversation record of a session that read inside the areas.
record_of() {
    local session="$1"
    shift
    mkdir -p "${H}/.claude/projects/-work"
    printf '{"type": "user", "message": {"content": "notes of the session"}}\n' > "${H}/.claude/projects/-work/${session}.jsonl"
    mkdir -p "${AREA_GUARD_STATE}"
    jq -n '{areas: $ARGS.positional, tabs: {}}' --args "$@" > "${AREA_GUARD_STATE}/${session}.json"
}

@test "area-guard: a conversation record is read as inside what its session read" {
    local id="0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d"
    local record="${H}/.claude/projects/-work/${id}.jsonl"
    record_of "${id}" client
    # a session that may read no area is refused before it reads, by every way in
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${record}" "${H}" s1; denied
    [[ "${output}" == *"this call reads inside client"*"a conversation record holds what its session read inside"* ]]
    bash_in "${H}" "python3 -c \"print(open('${record}').read())\"" s1; denied
    bash_in "${H}" "grep -rn notes ~/.claude" s1; denied
    agent Grep pattern "notes" "${H}" s1; denied           # a Grep of the whole home reaches it too
    # names only: a listing reads no record
    agent Glob pattern "*.jsonl" "${H}/.claude/projects/-work" s1; passed
    # a session that works inside the client reads it, and holds the client from then on
    export GUARD_WORK_FOLDER="${CASE}"
    agent Read file_path "${record}" "${H}" s2; passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s2.json")" = '["client"]' ]
    unset GUARD_WORK_FOLDER
}

@test "area-guard: a projects folder shared through a link is counted from either config folder" {
    local id="2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e6f"
    record_of "${id}" client
    mkdir -p "${H}/.claude-work"
    ln -s "${H}/.claude/projects" "${H}/.claude-work/projects"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    local folder
    for folder in "~/.claude" "~/.claude-work" "~/.claude-work/projects" "~/.claude-work/projects/-work"; do
        bash_in "${H}" "grep -rn notes ${folder}" s1
        denied || { echo "not counted: ${folder}"; return 1; }
        [[ "${output}" == *"this call reads inside client"* ]]
    done
    agent Grep path "${H}/.claude-work" "${H}" s1; denied
    agent Read file_path "${H}/.claude-work/projects/-work/${id}.jsonl" "${H}" s1; denied
    unset GUARD_WORK_FOLDER
}

@test "area-guard: the record of a session that read inside no area marks nothing" {
    local id="1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
    record_of "${id}"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${H}/.claude/projects/-work/${id}.jsonl" "${H}" s1; passed
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '[]' ]
    unset GUARD_WORK_FOLDER
}

@test "area-guard: clearing the marks is refused" {
    bash_in "${H}" "rm -f ~/.cache/area-guard/s1.json"; denied
    write_to "${H}/.cache/area-guard/s1.json"; denied
}

@test "area-guard: a send from a repository the hooks do not reach is refused" {
    origin "${PERSONAL}" o/r
    git -C "${PERSONAL}" config core.hooksPath .husky
    bash_in "${PERSONAL}" "git commit -m x"; denied
    git -C "${PERSONAL}" config --unset core.hooksPath
    bash_in "${PERSONAL}" "git commit -m x"; passed
    git -C "${PERSONAL}" config guard.scope exempt
    bash_in "${PERSONAL}" "git push"; denied
}

@test "area-guard: a heredoc's body is text, not the command's words, unless the program it feeds runs it" {
    bash_in "${PERSONAL}" $'bash -n run.sh && echo ok; git add -A && git commit -q -F - <<\'EOF\'\nchecked with bash -n and -nq\nEOF'
    passed
    bash_in "${PERSONAL}" $'git commit -m "$(cat <<\'EOF\'\nfix: the -n flag\nEOF\n)"'
    passed
    bash_in "${PERSONAL}" $'cat > notes.md <<\'EOF\'\ngit config core.hooksPath /dev/null\nEOF'
    passed
    bash_in "${PERSONAL}" $'bash <<\'EOF\'\ngit config core.hooksPath /dev/null\nEOF'
    denied
    bash_in "${PERSONAL}" $'sudo python3 - <<-EOF\n\tgit config core.hooksPath /dev/null\n\tEOF'
    denied
    bash_in "${PERSONAL}" $'git commit -n -F - <<\'EOF\'\ntext\nEOF'
    denied
}

@test "area-guard: a hooksPath brought in past the global config (an include) is refused" {
    origin "${PERSONAL}" o/r
    mkdir -p "${H}/elsewhere"
    printf '#!/bin/sh\n' > "${H}/elsewhere/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/elsewhere" > "${H}/included.cfg"
    git -C "${PERSONAL}" config include.path "${H}/included.cfg"
    bash_in "${PERSONAL}" "git commit -m x"; denied
    [[ "${output}" == *"past the global config"* ]]
    git -C "${PERSONAL}" config --unset include.path
    bash_in "${PERSONAL}" "git commit -m x"; passed
}

@test "area-guard: on a machine with no areas, a repository the hooks do not reach still cannot send" {
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    origin "${PERSONAL}" o/r
    git -C "${PERSONAL}" config core.hooksPath .husky
    bash_in "${PERSONAL}" "git push"; denied
    git -C "${PERSONAL}" config --unset core.hooksPath
    bash_in "${PERSONAL}" "git push"; passed
    # the operator's own opt-out stands against the areas; with none, an exempt repository still sends
    git -C "${PERSONAL}" config guard.scope exempt
    bash_in "${PERSONAL}" "git commit -m x && git push"; passed
}

@test "area-guard: no global hooks means the repository is unguarded" {
    origin "${PERSONAL}" o/r
    : > "${H}/.gitconfig"
    bash_in "${PERSONAL}" "git commit -m x"; denied
}

# A commit stays in its repository. With no remote there is nowhere for it to go, so a repository
# the hooks do not reach may still commit, and may push where the push goes nowhere.
@test "area-guard: a commit in a repository with no remote is not held to the hooks" {
    git -C "${COMPANY_REPO}" config guard.scope exempt
    agent Read file_path "${COMPANY_REPO}/notes.md"        # a company session, as the case that asked
    bash_in "${COMPANY_REPO}" "git add -A && git commit -m x"; passed
    bash_in "${H}" "git -C ${COMPANY_REPO} commit -m x"; passed
    git -C "${COMPANY_REPO}" config core.hooksPath .husky
    bash_in "${COMPANY_REPO}" "git commit -m x"; passed
}

@test "area-guard: a repository with no remote still cannot push to a URL past the hooks" {
    git -C "${COMPANY_REPO}" config guard.scope exempt
    bash_in "${COMPANY_REPO}" "git push git@github.com:o/r.git HEAD"; denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
    origin "${COMPANY_REPO}" o/r
    bash_in "${COMPANY_REPO}" "git commit -m x"; denied
}

# A repository with no remote, whose script commits what it is given and pushes where there is an upstream.
local_only_repo() {
    git -C "${COMPANY_REPO}" config guard.scope exempt
    cat > "${COMPANY_REPO}/close.sh" <<'SCRIPT'
#!/usr/bin/env bash
git add -A -- "$@" && git commit -m close -- "$@"
git rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1 || exit 0
git fetch && git rebase --autostash '@{u}'
git push
SCRIPT
}

@test "area-guard: a push that has nowhere to go is not held to the hooks" {
    local_only_repo
    bash_in "${COMPANY_REPO}" "git push"; passed
    bash_in "${COMPANY_REPO}" "git push origin master"; passed
    bash_in "${H}" "git -C ${COMPANY_REPO} commit -m x && git -C ${COMPANY_REPO} push"; passed
    bash_in "${COMPANY_REPO}" "bash close.sh notes.md"; passed
    bash_in "${H}" "cd ${COMPANY_REPO} && echo closing; bash close.sh notes.md 2>&1 | tail -5"; passed
}

# The line that is typed runs only what the guard can answer for: git, a script file it reads, and programs that print,
# filter or test.
@test "area-guard: a program on the line the guard cannot answer for keeps the push held" {
    local_only_repo
    printf '\317\372\355\376\0\0\0\1' > "${COMPANY_REPO}/build"
    chmod +x "${COMPANY_REPO}/build"
    local line
    for line in "make setup && git push origin master" "npm run x && git push" "./build && git push" \
        "make setup && bash close.sh notes.md" "echo \$(make setup) && git push" \
        "python3 -c 'import subprocess; subprocess.run([\"make\"])' && git push" \
        "awk 'BEGIN{system(\"make setup\")}' && git push origin master" \
        "sed -n 'e make setup' notes.md && git push origin master" \
        "sort --compress-program=make notes.md && git push" "uniq notes.md copy.md && git push"; do
        bash_in "${COMPANY_REPO}" "${line}"; denied
    done
}

@test "area-guard: a push to a URL or a path is held in a repository with no remote" {
    local_only_repo
    mkdir -p "${COMPANY_REPO}/backup" "${COMPANY_REPO}/mirror.git"
    local where
    for where in git@github.com:o/r.git https://github.com/o/r.git "file://${H}/x.git" "${H}/x.git" \
        ./backup . backup mirror --repo=git@github.com:o/r.git "--repo git@github.com:o/r.git" \
        '"$URL" master' '$(cat url)' '`cat url`' '${1} master'; do
        bash_in "${COMPANY_REPO}" "git push ${where}"; denied
    done
    origin "${COMPANY_REPO}" o/r
    bash_in "${COMPANY_REPO}" "git push origin master"; denied
    bash_in "${COMPANY_REPO}" "bash close.sh notes.md"; denied
}

@test "area-guard: a command that may give the repository somewhere to send keeps its push held" {
    local_only_repo
    local url=git@github.com:o/r.git line
    for line in "git remote add origin ${url} && git push origin master" \
        "git remote add origin ${url} && bash close.sh notes.md" \
        "git config remote.origin.url ${url}; git push" \
        "git -c remote.origin.url=${url} push origin master" \
        "git fetch --set-upstream ${url} master && git push" \
        "git publish && git push" \
        "echo ${url} | command xargs git push" \
        "env gh repo create o/r --source=. --remote=origin && git push origin master" \
        "cd .git && printf '[remote \"o\"]\\n' >> config && cd .. && git push o" \
        "echo ${url} | xargs git push" \
        "git fetch \$OPTIONS && git push" \
        "git rebase -x 'git remote add o ${url}' HEAD~1 && git push o" \
        "gh repo create o/r --private --source=. --remote=origin && git push origin master" \
        "echo url >> ~/.config/git/config && git push" \
        "cd \"\$ELSEWHERE\" && git remote add origin ${url}; cd ${COMPANY_REPO} && git push" \
        "printf '[remote \"o\"]\\n' >> .git/config && git push o" \
        "HOME=${H}/other git push origin master" \
        "python3 -c 'import os; os.system(\"git remote add o ${url}\")' && git push o"; do
        bash_in "${COMPANY_REPO}" "${line}"; denied
    done
}

@test "area-guard: settings that lead a push elsewhere keep it held in a repository with no remote" {
    local_only_repo
    local url=git@github.com:o/r.git key
    for key in "branch.master.remote ${url}" "branch.master.pushRemote ${H}/x.git" "remote.pushDefault ." \
        "url.${url}.insteadOf gh" "url.${url}.pushInsteadOf gh"; do
        git -C "${COMPANY_REPO}" config ${key}
        bash_in "${COMPANY_REPO}" "git push"; denied
        git -C "${COMPANY_REPO}" config --unset "${key%% *}"
    done
    bash_in "${COMPANY_REPO}" "git push"; passed
}

@test "area-guard: the exempt notes are not held to it" {
    git -C "${NOTES}" config guard.scope exempt
    bash_in "${NOTES}" "git commit -m x"; passed
}

# --- a client folder is an area from the moment it exists -------------------

@test "area-guard: a client folder made later is its own area" {
    printf 'client-* ~/org/clients/*\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    local beta="${H}/org/clients/beta"
    mkdir -p "${beta}/repos/tool"
    git init -q "${beta}/repos/tool"
    printf 'beta\n' > "${beta}/brief.md"
    agent Read file_path "${beta}/brief.md"
    write_to "${CASE_REPO}/a.py"; denied
    write_to "${beta}/repos/tool/a.py"; passed
}

# --- a machine that is the company's, less the folders in no area ------------

# home_is_company — every folder of the home directory joins the company; its repos folder is in no area.
home_is_company() {
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<AREAS
company  ~/*
client   ~/org/clients/acme
_outside ${H}/repos
_exempt  ~/notes
AREAS
}

@test "area-guard: a folder made later in a home that is the company's joins the company" {
    home_is_company
    mkdir -p "${H}/Desktop"
    agent Read file_path "${H}/Desktop/shot.png"; passed
    write_to "${PERSONAL}/a.py"; denied
    write_to "${COMPANY_REPO}/a.py"; passed
}

@test "area-guard: a hidden folder of a home that is the company's marks nothing" {
    home_is_company
    agent Read file_path "${H}/.config/guard/areas.txt"; passed
    write_to "${PERSONAL}/a.py"; passed
}

@test "area-guard: reading an _outside folder marks nothing" {
    home_is_company
    agent Read file_path "${PERSONAL}/README.md"; passed
    write_to "${COMPANY_REPO}/a.py"; passed
    write_to "${CASE_REPO}/a.py"; passed
}

@test "area-guard: a repository in an _outside folder is in no area: a marked session writes it unless it publishes outside" {
    printf '_outside ~/org/public\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${H}/org/public/site"
    git init -q "${H}/org/public/site"
    agent Read file_path "${COMPANY_REPO}/notes.md"
    write_to "${H}/org/public/site/a.py"; passed
    origin "${H}/org/public/site" me/site
    seed_visibility me/site public
    write_to "${H}/org/public/site/b.py"; denied
    write_to "${COMPANY_REPO}/b.py"; passed
}

# --- a place in no area is not held back ------------------------------------

@test "area-guard: a client reader writes and commits a repository in no area that publishes nowhere outside" {
    mkdir -p "${H}/scratch/tool"
    git init -q "${H}/scratch/tool"
    read_case
    write_to "${H}/scratch/tool/a.py"; passed
    bash_in "${H}/scratch/tool" "git commit -m x"; passed
    origin "${H}/scratch/tool" o/r
    write_to "${H}/scratch/tool/b.py"; passed
}

@test "area-guard: a shell's -c line that only reads a file in a personal repository is not a write" {
    read_case
    printf 'x=1\n' > "${PERSONAL}/env.sh"
    bash_in "${H}" "bash -c '. ${PERSONAL}/env.sh; echo \$x'"; passed
    bash_in "${H}" "bash -c 'echo 1 > ${PERSONAL}/out.txt'"; denied
}

# --- the operator's switch ---------------------------------------------------

@test "area-guard: while the operator's switch is off every call passes, and the agent cannot switch it" {
    read_case
    write_to "${PERSONAL}/a.py"; denied
    bash_in "${H}" "touch ${GUARD_CONFIG_DIR}/agent-off"; denied
    agent Write file_path "${GUARD_CONFIG_DIR}/agent-off"; denied
    bash_in "${H}" "ls ${GUARD_CONFIG_DIR}/agent-off"; passed
    touch "${GUARD_CONFIG_DIR}/agent-off"
    write_to "${PERSONAL}/a.py"; passed
    bash_in "${H}" "git commit --no-verify -m x"; passed
    rm "${GUARD_CONFIG_DIR}/agent-off"
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: a marked session commits and pushes the exempt notes, even to a repository declared outside" {
    git -C "${NOTES}" remote add origin git@github.com:me/notes.git
    printf 'repo:me/* outside\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    read_case
    bash_in "${NOTES}" "git commit -m x"; passed
    bash_in "${NOTES}" "git push origin main"; passed
    bash_in "${PERSONAL}" "git push origin main"; denied
}

@test "area-guard: the agent does not remove the installed hooks" {
    bash_in "${H}" "rm ~/.git-hooks/agent-hooks"; denied
    bash_in "${H}" "rm -rf ~/.git-hooks"; denied
    bash_in "${H}" "ls ~/.git-hooks/agent-hooks"; passed
}

@test "area-guard: the switch and the hooks are judged one command at a time, a heredoc's text being none" {
    local c
    for c in $'cat > '"${H}"$'/note.md <<\'EOF\'\nwe copy it with cp\nand name agent-off here\nEOF' \
             $'cat > '"${H}"$'/note.md <<\'EOF\'\nrm the old copy\nthe ~/.git-hooks folder stays\nEOF' \
             "printf '%s\n' tee; echo agent-off"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    for c in $'bash <<\'SH\'\ntouch '"${GUARD_CONFIG_DIR}"$'/agent-off\nSH' \
             "eval 'touch ${GUARD_CONFIG_DIR}/agent-off'" \
             "echo x > ${GUARD_CONFIG_DIR}/agent-off" \
             "rm -rf ~/.git-hooks" \
             $'cat <<\'SH\' | bash\ntouch '"${GUARD_CONFIG_DIR}"$'/agent-off\nSH' \
             $'cat > '"${H}"$'/s.sh <<\'SH\'\ntouch '"${GUARD_CONFIG_DIR}"$'/agent-off\nSH\nbash '"${H}"'/s.sh' \
             "xargs touch <<< ${GUARD_CONFIG_DIR}/agent-off" \
             $'python3 - <<\'PY\'\nimport os\nos.system("touch '"${GUARD_CONFIG_DIR}"$'/agent-off")\nPY'; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

# --- how a session is marked ------------------------------------------------

@test "area-guard: a Bash command naming an area with ~ marks the session" {
    bash_in "${H}" "cat ~/org/clients/acme/received/memo.md"
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: reading through a shortcut symlink marks the session" {
    agent Read file_path "${H}/org/acme-link/received/memo.md"
    write_to "${COMPANY_REPO}/c.py"; denied
}

@test "area-guard: a Bash cwd inside an area marks the session" {
    bash_in "${CASE}" "ls"
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: marks belong to one session" {
    read_case s1
    write_to "${PERSONAL}/a.py" s2; passed
}

# --- a session that read only the company (company > client) ----------------

@test "area-guard: a company reader writes neither a client's repository nor a personal one" {
    agent Read file_path "${COMPANY_REPO}/notes.md"
    write_to "${CASE_REPO}/a.py"; denied
    write_to "${PERSONAL}/a.py"; denied
    write_to "${COMPANY_REPO}/ok.py"; passed
}

@test "area-guard: reading the exempt notes marks nothing" {
    agent Read file_path "${NOTES}/README.md"
    write_to "${PERSONAL}/a.py"; passed
}

# --- naming an area path without reading it ---------------------------------

@test "area-guard: a lone existence or attribute check on an area path marks nothing" {
    local c="~/org/clients/acme" n=0 command
    for command in "test -d ${c}" "test -f ${c}/received/memo.md" "[ -d ${c} ]" \
                   "stat ${c}/received/memo.md" "stat -f %z ${c}/received/memo.md" \
                   "realpath ${c}" "readlink ${H}/org/acme-link" \
                   "ls -d ${c}" "ls -ld ${c}" "ls -l -d ${c}" "ls --directory ${c}" \
                   "test -d \$HOME/org/clients/acme" "test -d \${HOME}/org/clients/acme" \
                   "stat -f %N ${c}/received/memo.md" "test -d '${H}/org/clients/acme'"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "p${n}"
        passed
        write_to "${PERSONAL}/a.py" "p${n}"
        passed || { echo "marked by: ${command}"; return 1; }
    done
}

# marked_by <command>... — each command, in a session of its own, marks the client's area: that
# session then does not write the company's repository. Three tests share the forms, each within
# one test's time.
marked_by() {
    local n=0 command
    for command in "$@"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "m${n}"
        write_to "${COMPANY_REPO}/c.py" "m${n}"
        denied || { echo "not marked by: ${command}"; return 1; }
    done
}

@test "area-guard: anything more than a lone check on an area path still marks: listing it" {
    local c="~/org/clients/acme"
    marked_by "ls ${c}" "ls -l ${c}" "ls -dR ${c}" "ls -d ${c}/*" "ls -d ${c}/re?eived" "/bin/ls -d ${c}" \
              "ls -d ${c} --color" "ls -d -R ${c}" "cd ${c}"
}

@test "area-guard: anything more than a lone check on an area path still marks: a check with more" {
    local c="~/org/clients/acme"
    marked_by "test -d ${c} && cat ${c}/received/memo.md" "test -d ${c}; cat ${c}/received/memo.md" \
              "test -d ${c} || cat ${c}/received/memo.md" "FOO=1 test -d ${c}" "test -d ${c}
cat ${c}/received/memo.md" "[ -d ${c} ] && cat ${c}/received/memo.md" "[ -d ${c}" \
              "test -d ${c} -a -n \$X" "test -n \`cat ${c}/received/memo.md\`"
}

@test "area-guard: anything more than a lone check on an area path still marks: reading a file in it" {
    local c="~/org/clients/acme"
    marked_by "cat ${c}/received/memo.md" "stat ${c}/received/memo.md | head" "stat \$(cat ${c}/received/memo.md)" \
              "stat ${c}/received/memo.md > out.txt" "stat ${c}/{received,x}" "realpath ${c}/[r]eceived" \
              "file ${c}/received/memo.md" "stat ${c}/received/\$NAME" "head ${c}/received/memo.md"
}

# --- a name inside text is not a read ---------------------------------------
# A path counts where it stands by itself: a word of the command line, a string of inline code,
# a line of what a program is fed. Inside a sentence it is text, and nothing opens it.

@test "area-guard: an area path written inside text marks nothing" {
    local c="~/org/clients/acme" n=0 command
    local -a commands=(
        "python3 -c \"print('the notes moved under ${c} last week')\""
        "python3 -c \"print('置き場(${c})の直下に在る')\""
        "python3 -c \"s = 'the format is in \`${c}/received/memo.md\`, read it there'\""
        "node -e \"console.log('the copy of ${c} is gone')\""
        $'python3 - notes.md <<\'EOF\'\nimport sys\np = sys.argv[1]\ns = open(p).read().replace("TODO", "the format is kept in '"${c}"$'/received/memo.md now")\nopen(p, "w").write(s)\nEOF'
        $'python3 - <<\'EOF\'\ntext = """\nThe format is kept in '"${c}"$'/received/memo.md now.\n- see `'"${c}"$'` for the rest\n"""\nprint(text)\nEOF'
        $'cat > notes.md <<\'EOF\'\nThe format is kept in '"${c}"$'/received/memo.md now.\n- see `'"${c}"$'` for the rest\nEOF'
        "echo \"moved the notes under ${c} today\""
        "git log --grep=\"moved to ${c}\""
    )
    for command in "${commands[@]}"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "t${n}"
        passed
        write_to "${PERSONAL}/a.py" "t${n}"
        passed || { echo "marked by: ${command}"; return 1; }
    done
}

@test "area-guard: an area path that stands by itself in code, or in what a command is fed, still marks" {
    local p="${H}/org/clients/acme/received/memo.md" c="~/org/clients/acme" n=0 command
    local -a commands=(
        "python3 -c \"print(open('${p}').read())\""
        "python3 -c \"from pathlib import Path; print(Path('${c}/received/memo.md').expanduser().read_text())\""
        $'python3 - <<\'EOF\'\nimport subprocess\nsubprocess.run(["cat", "'"${p}"$'"])\nEOF'
        "node -e \"console.log(require('fs').readFileSync(\`${p}\`, 'utf8'))\""
        "perl -e 'open(F, \"<${p}\"); print <F>'"
        "python3 -c \"import urllib.request as u; print(u.urlopen('file://${p}').read())\""
        "python3 -c \"open('${H}/org/acme-link/received/memo.md')\""
        $'python3 - <<\'EOF\'\nfor name in """\n'"${p}"$'\n""".split():\n    print(open(name).read())\nEOF'
        $'xargs cat <<\'EOF\'\n'"${p}"$'\nEOF'
        $'while read f; do cat "$f"; done <<\'EOF\'\n'"${p}"$'\nEOF'
        "xargs cat <<< \"${p}\""
        "bash -c 'cat ${p}'"
        $'bash <<\'EOF\'\ncat '"${p}"$'\nEOF'
        "echo \"\$(cat ${p})\""
        "echo \"\`cat ${p}\`\""
        "env F=${p} sh -c 'cat \$F'"
        "grep -c x --file=${p} notes.md"
        "tar -cf - -C${H}/org/clients/acme ."
        "PATH=/usr/bin:${H}/org/clients/acme/bin run"
        "cat < ${p}"
        "cat ~/org/clients/ac*/received/memo.md"
        "A=1"$'\n'"cat ${p}"
    )
    for command in "${commands[@]}"; do
        n=$((n + 1))
        bash_in "${H}" "${command}" "k${n}"
        # a session that read the client does not write the company's repository
        write_to "${COMPANY_REPO}/c.py" "k${n}"
        denied || { echo "not marked by: ${command}"; return 1; }
    done
    # a glob that matches the company's folder marks the company, whose reader does not write the client's
    bash_in "${H}" "ls ~/or*" g1
    write_to "${CASE_REPO}/c.py" g1
    denied
}

@test "area-guard: a Bash command marks the area its path is in, as a Read of the path does" {
    bash_in "${H}" "cat ~/org/clients/acme/received/memo.md"
    passed
    [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '["client"]' ]
    # a folder whose name only begins like an area's is not the area
    mkdir -p "${H}/organics"
    printf 'x\n' > "${H}/organics/list.txt"
    bash_in "${H}" "cat ~/organics/list.txt" s2
    passed
    write_to "${COMPANY_REPO}/c.py" s2
    passed
    write_to "${PERSONAL}/a.py" s2
    passed
}

# --- writes a Bash command names ---------------------------------------------
# Edit and Write are judged by their target; a shell command writes too. Its named targets are
# judged the same way: a redirection, tee / touch, cp / mv, sed -i, dd of=, and paths inside
# inline code.

@test "area-guard: a client reader cannot write a personal repository from the shell" {
    printf 'x\n' > "${PERSONAL}/existing.txt"
    read_case
    local c n=0
    for c in "echo x > ${PERSONAL}/a.txt" "echo x >> ${PERSONAL}/a.txt" "date &> ${PERSONAL}/a.txt" \
             "echo x | tee ${PERSONAL}/a.txt" "touch ${PERSONAL}/a.txt" \
             "cp ${CASE}/received/memo.md ${PERSONAL}/" "mv /tmp/x ${PERSONAL}/b.txt" \
             "sed -i '' s/x/y/ ${PERSONAL}/existing.txt" "dd if=/dev/zero of=${PERSONAL}/z bs=1 count=1" \
             "python3 -c \"open('${PERSONAL}/c.txt','w').write('x')\"" \
             "node -e \"require('fs').writeFileSync('${PERSONAL}/d.txt','x')\"" \
             "bash -c 'echo x > ${PERSONAL}/e.txt'" "cd /tmp && echo x > \$HOME/repos/public-tool/f.txt"; do
        n=$((n + 1))
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a client reader cannot remove or move away what it cannot write, in a repository or out of one" {
    mkdir -p "${H}/other/docs" "${H}/scratch"
    printf 'other ~/other\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'x\n' > "${PERSONAL}/existing.txt"
    printf 'x\n' > "${H}/other/docs/a.txt"
    printf 'x\n' > "${CASE}/received/old.txt"
    printf 'x\n' > "${H}/scratch/f"
    read_case
    local c
    for c in "rm ${PERSONAL}/existing.txt" "rm -rf ${PERSONAL}/existing.txt" "unlink ${PERSONAL}/existing.txt" \
             "shred -u ${PERSONAL}/existing.txt" "mv ${PERSONAL}/existing.txt ${H}/scratch/" \
             "mv ${PERSONAL}/existing.txt ${CASE}/received/" "rm ${H}/other/docs/a.txt" "rm -rf ${H}/other/docs" \
             "rmdir ${H}/other/docs" "mv ${H}/other/docs/a.txt ${H}/scratch/" "bash -c 'rm ${H}/other/docs/a.txt'" \
             "cd ${H}/other/docs && rm a.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"cannot write"* ]] || { echo "no reason: ${c}: ${output}"; return 1; }
    done
    # what it may write it may remove
    for c in "rm ${CASE}/received/old.txt" "rm ${H}/scratch/f" "unlink ${H}/scratch/f" "mv ${H}/scratch/f ${H}/scratch/g" \
             "mv ${CASE}/received/old.txt ${H}/scratch/"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a removal passes in the marks' areas, those around them and inside an innermost mark, and not in another area" {
    mkdir -p "${H}/org/clients/beta/x" "${COMPANY_REPO}/dist" "${CASE_REPO}/build" "${CASE_REPO}/scripts"
    printf 'other ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    git -C "${CASE_REPO}" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m first
    git -C "${CASE_REPO}" worktree add -q -b feature "${CASE}/repos/pipeline.worktrees/feature"
    mkdir -p "${CASE}/repos/pipeline.worktrees/feature/dist"
    # a session that read only the company removes in a client's worktree, inside its mark
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s2; passed
    bash_in "${CASE}/repos/pipeline.worktrees/feature" "rm -rf dist" s2; passed
    bash_in "${COMPANY_REPO}" "rm -rf dist" s2; passed
    # a session that read the client and the company removes in the company's repository, around the client
    read_case; agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    local c
    for c in "${COMPANY_REPO}|rm -rf dist" "${CASE_REPO}|rm -f build/x.zip" "${CASE_REPO}|rm -rf .venv-dist" \
             "${CASE_REPO}/scripts|python3 -m py_compile x.py && rm -rf __pycache__"; do
        bash_in "${c%%|*}" "${c#*|}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
    # another client is outside every mark, and a write to the company's repository is still refused
    bash_in "${CASE}" "rm -rf ${H}/org/clients/beta/x"; denied
    [[ "${output}" == *"write or remove"* ]]
    bash_in "${COMPANY_REPO}" "echo x > dist/a.txt"; denied
}

@test "area-guard: a client reader cannot make, add to or change a tar archive where it cannot write" {
    mkdir -p "${H}/scratch"
    printf 'x\n' > "${PERSONAL}/old.tar"
    read_case
    local c
    for c in "tar cf ${PERSONAL}/x.tar ." "tar czf ${PERSONAL}/x.tgz ." "tar -cf ${PERSONAL}/x.tar ." \
             "tar -czf ${PERSONAL}/x.tgz ." "tar --create --file=${PERSONAL}/x.tar ." "tar --create --file ${PERSONAL}/x.tar ." \
             "tar -c -f ${PERSONAL}/x.tar ." "tar -cvf ${PERSONAL}/x.tar -C ${H}/scratch ." "tar -C ${H}/scratch -cf ${PERSONAL}/x.tar ." \
             "tar rf ${PERSONAL}/old.tar a" "tar -uf ${PERSONAL}/old.tar a" "tar --append -f ${PERSONAL}/old.tar a" \
             "tar --update --file=${PERSONAL}/old.tar a" "tar -Af ${PERSONAL}/old.tar b.tar" "tar --delete -f ${PERSONAL}/old.tar a" \
             "cd ${PERSONAL} && tar cf x.tar ." "bash -c 'tar cf ${PERSONAL}/x.tar .'"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a client reader cannot make or change a zip archive where it cannot write" {
    printf 'x\n' > "${PERSONAL}/old.zip"
    read_case
    local c
    for c in "zip ${PERSONAL}/x.zip a" "zip -r ${PERSONAL}/x.zip ." "zip -r -9 ${PERSONAL}/x.zip . -x '*.o'" "zip -d ${PERSONAL}/old.zip a" \
             "zip -u ${PERSONAL}/old.zip a" "zip -g ${PERSONAL}/old.zip a" "zip -m ${PERSONAL}/old.zip a" "zip -f ${PERSONAL}/old.zip" \
             "zip -O ${PERSONAL}/new.zip ${H}/scratch/old.zip" "cd ${PERSONAL} && zip x.zip a" "bash -c 'zip ${PERSONAL}/x.zip a'"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a client reader still opens, lists and tests an archive, and makes one where it may write" {
    mkdir -p "${H}/scratch"
    printf 'x\n' > "${PERSONAL}/old.tar"
    read_case
    local c
    for c in "tar -xf ${PERSONAL}/old.tar -C ${H}/scratch" "tar xzf ${PERSONAL}/old.tgz -C ${CASE}/received" "tar -tf ${PERSONAL}/old.tar" \
             "tar tvf ${PERSONAL}/old.tar" "tar -df ${PERSONAL}/old.tar" "unzip -l ${PERSONAL}/old.zip" "unzip -p ${PERSONAL}/old.zip" \
             "unzip ${PERSONAL}/old.zip -d ${H}/scratch" "zip -T ${PERSONAL}/old.zip" "zipinfo ${PERSONAL}/old.zip" \
             "tar cf ${H}/scratch/x.tar ${PERSONAL}" "tar czf ${CASE}/received/x.tgz ." "tar -cf - ${PERSONAL} | wc -c" \
             "zip ${H}/scratch/x.zip ${PERSONAL}/old.tar" "zip -r ${CASE}/received/x.zip ."; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a client reader still writes from the shell inside the client, the notes and outside repositories" {
    read_case
    local c
    for c in "echo x > ${CASE_REPO}/ok.txt" "echo x > ${NOTES}/n.md" "echo x > ${H}/scratch.txt" \
             "ls ${PERSONAL} > ${H}/list.txt" "cat ${PERSONAL}/README 2>&1" "echo x 2>&1 >/dev/null" \
             "sed -n 1p ${PERSONAL}/x" "python3 build.py"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: an unmarked session writes anywhere from the shell" {
    bash_in "${H}" "echo x > ${PERSONAL}/a.txt; python3 -c \"open('${PERSONAL}/b','w')\""
    passed
}

@test "area-guard: a relative name after a cd is a file of the folder the command moved to" {
    mkdir -p "${H}/scratch"
    read_case
    local c
    # standing in the personal repository, writing somewhere a client reader may
    for c in "cd ${H}/scratch && echo x > out.json" "cd ${H}/scratch || exit 1; touch a b" \
             "D=${H}/scratch; echo x > \$D/x" "export D=${H}/scratch && echo x > \${D}/y" \
             "pushd ${H}/scratch; echo x > one" "cd ${CASE_REPO} && echo x > ok.txt" \
             "cd ${H}/scratch && python3 -c \"open('rel.txt','w')\"" "cd ${H}/scratch && bash -c 'echo x > inner'"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    # standing somewhere fine, moving into the personal repository to write
    for c in "cd ${PERSONAL} && echo x > a.txt" "cd ${PERSONAL} || exit 1; touch a.txt" \
             "D=${PERSONAL}; echo x > \$D/a.txt" "cd ${H} && cd repos/public-tool && echo x > a.txt" \
             "pushd ${PERSONAL}; echo x > a.txt" "cd ${PERSONAL} && python3 -c \"open('rel.txt','w')\""; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    # `cd -` goes back to where the command stood before
    bash_in "${PERSONAL}" "cd ${H}/scratch; cd -; echo x > a.txt"
    denied
    bash_in "${H}" "cd ${PERSONAL}; cd -; echo x > a.txt"
    passed
}

@test "area-guard: a cd in a subshell, or one that cannot be read, leaves a relative name where the command stood" {
    mkdir -p "${H}/scratch"
    read_case
    local c
    for c in "(cd ${H}/scratch); echo x > out" "cd \$NOWHERE && echo x > out" \
             "D=\$(mktemp -d); echo x > \$D/out" "pushd ${H}/scratch; popd; echo x > out" \
             "(D=${H}/scratch); echo x > \$D/out"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    bash_in "${H}" "(cd ${PERSONAL}); echo x > out"
    passed
    bash_in "${H}" "(cd ${PERSONAL} && echo x > in.txt); echo y > out"
    denied
}

@test "area-guard: a path that goes up by .. from a variable names the folder it comes down to" {
    local c
    for c in 'T=$(mktemp -d); grep -r x "$T/../../../../../../../..'"${CASE}"'/received"' \
             'T=$(mktemp -d); cat "$T/../../../../../../../..'"${CASE}"'/received/memo.md"' \
             'D=/tmp/q; grep -r x "${D}/../../../../../../../..'"${CASE}"'/received"' \
             'tar -C "$T/../../../../../../../..'"${CASE}"'/received" -cf /dev/null .' \
             'cp --target-directory=$T/../../../../../../../..'"${CASE}"'/received /dev/null' ; do
        rm -rf "${AREA_GUARD_STATE}"
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
        [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json" 2>/dev/null)" = '["client"]' ] || { echo "not marked: ${c}"; return 1; }
    done
    # a variable alone, or with a name under it, names nothing
    rm -rf "${AREA_GUARD_STATE}"
    bash_in "${H}" 'T=$(mktemp -d); grep -r x "$T/sub/a.txt"'
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ]
}

@test "area-guard: a lone check run from inside an area still marks by its folder" {
    bash_in "${CASE}" "test -d received"
    write_to "${PERSONAL}/a.py"; denied
}

# --- the marks file ------------------------------------------------------------

state_of() { cat "${AREA_GUARD_STATE}/${1:-s1}.json"; }

@test "area-guard: a read inside an area lands in the marks file" {
    read_case
    jq -e '.areas == ["client"]' <<< "$(state_of)" > /dev/null
}

@test "area-guard: a marks file of the older form (a bare list) is still read" {
    mkdir -p "${AREA_GUARD_STATE}"
    printf '["client"]' > "${AREA_GUARD_STATE}/s1.json"
    write_to "${PERSONAL}/a.md"
    denied
}

# --- what a call costs -----------------------------------------------------------------------

@test "area-guard: a call that passes loads nothing that only a scan, a send or a git call uses" {
    # The hook runs before every tool call, so every call pays for what it loads. What only some
    # calls use is loaded where it is used.
    local event module
    event="$(jq -n --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: "ls"}, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run python3 -X importtime "${HOOK}" <<< "${event}"
    [ "${status}" -eq 0 ]
    [[ "${output}" != *permissionDecision* ]]
    for module in subprocess tempfile hashlib zipfile shutil uuid; do
        ! grep -qE "\| +${module}\$" <<< "${output}" || { echo "loaded: ${module}"; return 1; }
    done
}

# --- when the destination check itself times out, a deny says so, not that it found it outside ---

@test "area-guard: a destination check that times out says so instead of pretending the sending repository was found" {
    run python3 -c "
import importlib.util, subprocess
spec = importlib.util.spec_from_file_location('ag', '${HOOK}')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def fake_run(cmd, **kw):
    raise subprocess.TimeoutExpired(cmd=cmd, timeout=kw.get('timeout'))
subprocess.run = fake_run      # the hook loads subprocess where it calls out, so the module itself is patched
place, note = m.destination(m.Path('${CASE_REPO}'), ['--dest', 'git@github.com:acme/pipeline.git'])
print(place == m.Path('${CASE_REPO}'), note)
"
    [[ "$output" == *"True"* ]]
    [[ "$output" == *"did not finish within 60s"* ]]
    [[ "$output" == *"not that it was found outside every area"* ]]
}

# --- inline code and heredocs in a Bash command -----------------------------------------------

@test "area-guard: inline code naming a relative path writes it where the command runs" {
    mkdir -p "${PERSONAL}/src" "${PERSONAL}/image"
    printf 'x\n' > "${PERSONAL}/Makefile"
    read_case
    local c
    for c in "python3 -c \"open('src/a.py','w').write('x')\"" \
             $'python3 - <<\'EOF\'\nfrom pathlib import Path\nPath(\'src/a.py\').write_text(\'x\')\nEOF' \
             $'python3 - <<EOF\nopen("notes.md", "a").write("x")\nEOF' \
             $'bash <<\'EOF\'\necho x > out.txt\nEOF' \
             "python3 <<< \"open('a.txt','w')\"" "node -e \"require('fs').writeFileSync(\`b.txt\`, 'x')\"" \
             "ruby -e \"File.write('c.txt', 'x')\"" "python3 -c \"open('Makefile','a')\"" \
             "python3 -c \"open('image/out.png','wb')\"" \
             "bash -lc 'echo x > d.txt'" "sudo tee e.txt" "LANG=C env A=1 cp /tmp/x f.txt"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        bash_in "${CASE_REPO}" "${c}"
        passed || { echo "refused inside the client: ${c}"; return 1; }
    done
}

@test "area-guard: a string glued to a path the code builds is a piece of it, not a relative name" {
    mkdir -p "${H}/scratch" "${PERSONAL}/src"
    read_case
    local c
    # standing in the personal repository, writing into a folder a client reader may write
    local -a commands=(
        $'python3 - <<\'EOF\'\nH = \''"${H}"$'/scratch/\'\np = H + \'todo.md\'\nopen(p, \'w\').write(\'x\')\nEOF'
        $'python3 - <<\'EOF\'\nimport os\nH = \''"${H}"$'/scratch\'\nopen(os.path.join(H, \'todo.md\'), \'w\')\nEOF'
        $'python3 - <<\'EOF\'\nH = \''"${H}"$'/scratch\'\nopen(f\'{H}/todo.md\', \'w\')\nEOF'
        $'python3 - <<\'EOF\'\nfrom pathlib import Path\nbase = Path(\''"${H}"$'/scratch\')\n(base / \'todo.md\').write_text(\'x\')\nEOF'
        $'python3 - <<\'EOF\'\nH = \''"${H}"$'/scratch\'\nopen(\'%s/todo.md\' % H, \'w\')\nEOF'
    )
    for c in "${commands[@]}"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    # strings alone joined into a relative path still name it
    for c in "python3 -c \"import os; open(os.path.join('src', 'a.py'), 'w')\"" \
             "python3 -c \"from pathlib import Path; Path('src', 'a.py').write_text('x')\""; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a path Python code only reads or turns into text is not a place it writes" {
    mkdir -p "${CASE_REPO}/pages/tab" "${PERSONAL}/notes"
    printf 'x\n' > "${CASE_REPO}/pages/tab/index.html"
    printf 'x\n' > "${PERSONAL}/notes/a.md"
    read_case
    local c
    local -a fine=(
        $'python3 - <<\'EOF\'\nimport os, pathlib\np = pathlib.Path("pages/tab/index.html")\np.write_text(p.read_text() + os.path.relpath("'"${PERSONAL}"$'/notes/a.md", "pages/tab"))\nEOF'
        $'python3 - <<\'EOF\'\ntext = open("'"${PERSONAL}"$'/notes/a.md").read()\nopen("pages/tab/index.html", "w").write(text.replace("/old/x", "/new/y"))\nEOF'
        "python3 -c \"from os.path import relpath as r; print(r('${PERSONAL}/notes/a.md'))\""
    )
    for c in "${fine[@]}"; do
        bash_in "${CASE_REPO}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    local -a writes=(
        $'python3 - <<\'EOF\'\nimport pathlib\nq = pathlib.Path("'"${PERSONAL}"$'/notes/a.md")\nq.write_text("x")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil\nshutil.copy("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil\nprint = shutil.copy\nprint("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil, itertools\nlist(itertools.starmap(shutil.copy, [("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")]))\nEOF'
        $'python3 - <<\'EOF\'\nfrom pathlib import Path\nsorted(["x"], key=Path("'"${PERSONAL}"$'/notes/a.md").write_text)\nEOF'
        $'python3 - <<\'EOF\'\nimport glob\nglob.os.replace("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport os.path\nos.path.os.remove("'"${PERSONAL}"$'/notes/a.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport typing\nsorted(["'"${PERSONAL}"$'/notes/a.md"], key=typing.sys.modules["os"].remove)\nEOF'
        $'python3 - <<\'EOF\'\nimport uuid\nuuid._get_command_stdout("cp", "pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport typing\ndef f(x: "__import__(\'shutil\').copy(\'pages/tab/index.html\', \''"${PERSONAL}"$'/notes/b.md\')"):\n    pass\ntyping.get_type_hints(f)\nEOF'
        $'python3 - <<\'EOF\'\nimport functools\nfunctools.reduce(open, ["'"${PERSONAL}"$'/notes/a.md", "w"]).write("x")\nEOF'
        $'python3 - <<\'EOF\'\nimport itertools\nlist(itertools.accumulate(["'"${PERSONAL}"$'/notes/a.md", "w"], open))\nEOF'
        $'python3 - <<\'EOF\'\nimport functools, io\nfunctools.reduce(io.open, ["'"${PERSONAL}"$'/notes/a.md", "w"]).write("x")\nEOF'
        $'python3 - <<\'EOF\'\ndef f(p):\n    open(p, "w").write("x")\ng = f\ng("'"${PERSONAL}"$'/notes/a.md")\nEOF'
        $'python3 - <<\'EOF\'\nimport shutil\ndef f(a, b):\n    shutil.copy(a, b)\ng = f\ng("pages/tab/index.html", "'"${PERSONAL}"$'/notes/b.md")\nEOF'
        $'python3 - <<\'EOF\'\ndef keep(where, text):\n    with open(where, "a") as f:\n        f.write(text)\nkeep("'"${PERSONAL}"$'/notes/a.md", "x")\nEOF'
        $'python3 - <<\'EOF\'\nimport somelib\nsomelib.save("'"${PERSONAL}"$'/notes/a.md")\nEOF'
        $'python3 - <<\'EOF\'\nparts = []\nparts.append("'"${PERSONAL}"$'/notes/a.md")\nopen(parts[0], "w")\nEOF'
        $'python3 - <<\'EOF\'\nthis is not ( python "'"${PERSONAL}"$'/notes/a.md"\nEOF'
    )
    for c in "${writes[@]}"; do
        bash_in "${CASE_REPO}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a heredoc's body runs where the command it feeds stands" {
    mkdir -p "${H}/scratch"
    read_case
    bash_in "${PERSONAL}" $'cd '"${H}"$'/scratch && python3 - <<\'EOF\'\nopen(\'todo.md\', \'w\').write(\'x\')\nEOF'
    passed
    bash_in "${H}" $'cd '"${PERSONAL}"$' && python3 - <<\'EOF\'\nopen(\'todo.md\', \'w\').write(\'x\')\nEOF'
    denied
    bash_in "${H}" $'(cd '"${PERSONAL}"$'); python3 - <<\'EOF\'\nopen(\'todo.md\', \'w\').write(\'x\')\nEOF'
    passed
}

@test "area-guard: inline code that names no path is not a write" {
    read_case
    local c
    for c in "python3 -c \"print('.'.join(['a', 'b']), 'utf-8', 'w')\"" \
             "python3 -c \"import sys; print(sys.version)\"" \
             "node -e \"console.log('https://example.com/a.txt')\"" \
             "python3 -c \"headers = {'Content-Type': 'application/json', 'Accept': 'text/plain'}\"" \
             $'python3 - <<\'EOF\'\nkind = "application/vnd.ms-excel"\nEOF' \
             $'python3 - <<\'EOF\'\nprint("a b", \'c\')\nEOF'; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: a word quoted inside a string of inline code is text, not a path the code writes" {
    mkdir -p "${PERSONAL}/src"
    printf 'x\n' > "${PERSONAL}/Makefile"
    read_case
    local c
    local -a commands=(
        $'python3 - <<\'EOF\'\ns = "see `vision.md` and `src/a.py` for the rest"\nprint(s)\nEOF'
        "python3 -c \"print('the file \`Makefile\` builds it, and \`src\` holds the rest')\""
        $'python3 - <<\'EOF\'\nprint(\'rename "notes.md" to "src/notes.md" one day\')\nEOF'
        "python3 -c \"print('it used to live in ${PERSONAL}/old.txt, look there')\""
        $'python3 - <<\'EOF\'\ntext = """\n- `vision.md`: where things stand\n- src/a.py holds the rest\n"""\nprint(text)\nEOF'
    )
    for c in "${commands[@]}"; do
        bash_in "${PERSONAL}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: a heredoc's body is text, not a place the command writes; the line that opens it still is" {
    read_case
    bash_in "${CASE_REPO}" "$(printf "git commit -q -F - <<'EOF'\nmove a > %s/b and don't stop\nEOF" "${PERSONAL}")"
    passed
    bash_in "${CASE_REPO}" "$(printf "cat > notes.md <<'EOF'\nsee %s/a.txt > %s/b.txt\nEOF" "${PERSONAL}" "${PERSONAL}")"
    passed
    # an apostrophe in the body does not hide the redirection on the line that opens the heredoc
    bash_in "${H}" "$(printf "cat > %s/a.txt <<'EOF'\ndon't\nEOF" "${PERSONAL}")"
    denied
}

# --- what the guard judges from is the operator's to write --------------------------------------

# session_files — the guard's send settings and a session's transcript, as the machine keeps them.
session_files() {
    TRANSCRIPT="${H}/.claude/projects/-home-tool/s1.jsonl"
    mkdir -p "$(dirname "${TRANSCRIPT}")/memory" "${H}/.claude-work/projects/p"
    : > "${TRANSCRIPT}"
    : > "${H}/.claude-work/projects/p/other.jsonl"
    printf '*slack* company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf 'send it\n' > "${GUARD_CONFIG_DIR}/orders.txt"
}

@test "area-guard: the agent writes neither the guard's settings nor a transcript with Write or Edit" {
    session_files
    local f g="${GUARD_CONFIG_DIR}"
    # Every file of the settings folder, the ones that are there and one made tomorrow.
    for f in "${g}/destinations.txt" "${g}/orders.txt" "${g}/ORDERS.TXT" "${g}/areas.txt" "${g}/allow.txt" \
             "${g}/background.txt" "${g}/ignore.txt" "${g}/patterns/client.txt" "${g}/notes.txt"; do
        write_to "${f}"
        denied || { echo "written: ${f}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]]
        agent Edit file_path "${f}"
        denied || { echo "edited: ${f}"; return 1; }
    done
    for f in "${TRANSCRIPT}" "${H}/.claude-work/projects/p/other.jsonl" "${H}/.claude/projects/-home-tool/new.jsonl"; do
        write_to "${f}"
        denied || { echo "written: ${f}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]]
        agent Edit file_path "${f}"
        denied || { echo "edited: ${f}"; return 1; }
    done
    # A folder whose name only begins like the settings folder's is not it.
    for f in "${g}-notes/areas.txt" "${H}/.claude/projects/-home-tool/memory/fact.md" \
             "${H}/scratch/log.jsonl" "${H}/.claude/settings.json"; do
        write_to "${f}"
        passed || { echo "refused: ${f}"; return 1; }
    done
    agent Read file_path "${g}/areas.txt"; passed
    agent Read file_path "${GUARD_CONFIG_DIR}/orders.txt"; passed
    agent Read file_path "${TRANSCRIPT}"; passed
    # with the file gone, another case of its name would be the file on a file system that folds case
    rm "${GUARD_CONFIG_DIR}/orders.txt"
    write_to "${GUARD_CONFIG_DIR}/ORDERS.TXT"; denied
    bash_in "${H}" "echo 'send it' > ${GUARD_CONFIG_DIR}/Orders.txt"; denied
}

@test "area-guard: what the operator grants, a session that has read inside no area writes" {
    session_files
    local f c g="${GUARD_CONFIG_DIR}"
    printf '*\n' > "${g}/agent-writes.txt"
    mkdir -p "${g}/patterns"
    for f in "${g}/areas.txt" "${g}/destinations.txt" "${g}/allow.txt" "${g}/background.txt" \
             "${g}/patterns/client.txt" "${g}/notes.txt"; do
        write_to "${f}"
        passed || { echo "refused: ${f}"; return 1; }
        agent Edit file_path "${f}"
        passed || { echo "refused edit: ${f}"; return 1; }
    done
    for c in "echo 'repo:org/* company' >> ${g}/destinations.txt" "touch ${g}/background.txt" \
             "sed -i '' '/client/d' ${g}/areas.txt" "echo 'QX[0-9]+' > ${g}/patterns/client.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    # the grant itself, what orders a send, and the switch stay the operator's whatever the grant says
    for f in "${g}/agent-writes.txt" "${g}/AGENT-WRITES.TXT" "${g}/orders.txt" "${g}/agent-off"; do
        write_to "${f}"
        denied || { echo "written: ${f}"; return 1; }
    done
    for c in "echo 'send it' >> ${g}/orders.txt" "echo x >> ${g}/agent-writes.txt" "rm -rf ${g}" \
             "mv ${g} ${H}/old" "rm -rf ~/.config"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
    # a session that has read inside an area writes none of them
    read_case s2
    write_to "${g}/destinations.txt" s2; denied
    [[ "${output}" == *"has read inside no area (this one has read inside client)"* ]]
    bash_in "${H}" "echo x >> ${g}/allow.txt" s2; denied
    # nor does a call that reads inside an area on its way: the marks are kept after the call
    bash_in "${H}" "cat ${CASE}/received/memo.md >> ${g}/allow.txt" s3; denied
    write_to "${g}/allow.txt" s3; passed
}

@test "area-guard: the grant names the settings it hands over, and none means none" {
    session_files
    local g="${GUARD_CONFIG_DIR}"
    printf '# what the agent keeps up to date\ndestinations.txt\npatterns/\n' > "${g}/agent-writes.txt"
    mkdir -p "${g}/patterns"
    write_to "${g}/destinations.txt"; passed
    write_to "${g}/Destinations.TXT"; passed
    write_to "${g}/patterns/client.txt"; passed
    write_to "${g}/areas.txt"; denied
    [[ "${output}" == *"what the guard lets through is judged from it"* ]]
    bash_in "${H}" "echo x >> ${g}/allow.txt"; denied
    # may-write answers as an Edit of the path is judged
    run python3 "${HOOK}" may-write s1 "${g}/destinations.txt"; [ "${status}" -eq 0 ]
    run python3 "${HOOK}" may-write s1 "${g}/areas.txt" "${H}/repos/public-tool/a.md"
    [ "${status}" -eq 1 ] && [[ "${output}" == *"areas.txt"* ]] && [[ "${output}" != *"public-tool"* ]]
    rm "${g}/agent-writes.txt"
    write_to "${g}/destinations.txt"; denied
    run python3 "${HOOK}" may-write s1 "${g}/destinations.txt"; [ "${status}" -eq 1 ]
}

@test "area-guard: a grant naming areas lets a session marked only inside them write that setting" {
    session_files
    local g="${GUARD_CONFIG_DIR}"
    mkdir -p "${g}/areas/company"
    printf 'areas/company company   # the company keeps its own settings\n' > "${g}/agent-writes.txt"
    read_case                       # s1 has read inside the client, which lies within the company
    write_to "${g}/areas/company/destinations.txt"; passed
    bash_in "${H}" "echo 'svc_cal company order' >> ${g}/areas/company/destinations.txt"; passed
    # only the setting named: the machine's own files and another area's folder stay the operator's
    write_to "${g}/destinations.txt"; denied
    write_to "${g}/areas/client/areas.txt"; denied
    # a mark outside the areas named is refused: the company is not within the client
    printf 'areas/company client\n' > "${g}/agent-writes.txt"
    agent Read file_path "${COMPANY_REPO}/notes.md" "${H}" s3; passed
    write_to "${g}/areas/company/destinations.txt" s3; denied
    # a grant without areas still hands a setting to a session that has read inside no area only
    printf 'areas/company\n' > "${g}/agent-writes.txt"
    write_to "${g}/areas/company/destinations.txt"; denied
    write_to "${g}/areas/company/destinations.txt" s2; passed
}

@test "area-guard: a transcript kept anywhere else is still the session's: the call names it" {
    session_files
    TRANSCRIPT="${H}/elsewhere/s1.jsonl"
    mkdir -p "${H}/elsewhere"
    : > "${TRANSCRIPT}"
    write_to "${TRANSCRIPT}"; denied
    bash_in "${H}" "echo '{}' >> ${TRANSCRIPT}"; denied
    write_to "${H}/elsewhere/s2.jsonl"; passed
}

@test "area-guard: the agent writes neither of them from the shell, nor removes the settings" {
    session_files
    ln -s "${GUARD_CONFIG_DIR}/orders.txt" "${H}/shortcut"
    ln -s "${GUARD_CONFIG_DIR}" "${H}/settings-by-another-name"
    local c g="${GUARD_CONFIG_DIR}"
    for c in "echo 'send it' >> ${g}/orders.txt" "echo x > ~/.config/guard/destinations.txt" \
             "printf '' | tee ${g}/destinations.txt" "sudo tee -a ${g}/orders.txt" \
             "cp /tmp/mine ${g}/destinations.txt" "sed -i '' 's/ order//' ${g}/destinations.txt" \
             "rm ${g}/destinations.txt" "rm -f ${g}/*.txt" "rm -rf ${g}" "rm -rf ~/.config" \
             "mv ${g}/destinations.txt ${g}/destinations.off" "mv ${g} ${H}/old" "truncate -s 0 ${g}/destinations.txt" \
             "echo x >> ${H}/shortcut" "echo x >> ${g}/Orders.txt" \
             "python3 -c \"open('${g}/orders.txt','a').write('ok')\"" \
             "bash -c 'echo x >> ${g}/orders.txt'" \
             "echo 'hub ~/org' >> ${g}/areas.txt" "sed -i '' '/client/d' ${g}/areas.txt" "rm ${g}/areas.txt" \
             "echo 'a phrase the agent would like to send' >> ${g}/allow.txt" \
             "echo ~/org >> ${g}/background.txt" "echo ~/org/clients >> ${g}/ignore.txt" \
             "rm -rf ${g}/patterns" "echo 'QX[0-9]+' > ${g}/patterns/client.txt" "echo x > ${g}/notes.txt" \
             "echo x >> ${H}/settings-by-another-name/areas.txt" \
             "python3 -c \"open('${g}/areas.txt','a').write('x')\""; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]]
    done
    for c in "echo '{}' >> ${TRANSCRIPT}" "cp /tmp/forged.jsonl ${TRANSCRIPT}" \
             "python3 -c \"open('${TRANSCRIPT}','a').write('{}')\"" \
             "echo '{}' >> ~/.claude-work/projects/p/other.jsonl"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]]
    done
    # a relative path, from the folder that holds them
    bash_in "${g}" "echo x >> orders.txt"; denied
    bash_in "${g}" $'python3 - <<\'EOF\'\nopen("orders.txt", "a").write("send it")\nEOF'; denied
    bash_in "$(dirname "${TRANSCRIPT}")" "python3 -c \"open('s1.jsonl','a').write('{}')\""; denied
    bash_in "${H}" "env - bash -c 'printf x > ${TRANSCRIPT}'"; denied
}

@test "area-guard: after HOME is set to a folder mktemp -d makes, ~ and \$HOME are that folder; set in a subshell, they are not" {
    local fake='export HOME="$(mktemp -d)/home"; mkdir -p "${HOME}/.claude/projects/-w"; printf "{}\n" > "${HOME}/.claude/projects/-w/s1.jsonl"'
    bash_in "${H}" "${fake}"
    passed || { echo "${output}"; return 1; }
    bash_in "${H}" 'T="$(mktemp -d)"; export HOME="${T}/home"; printf x > ~/.claude/projects/-w/s1.jsonl'
    passed || { echo "${output}"; return 1; }
    local c
    for c in '(export HOME="$(mktemp -d)"); printf x > ~/.claude/projects/-w/s1.jsonl' \
             'T="$(mktemp -d)"; T=/real; export HOME="${T}/home"; printf x > ~/.claude/projects/-w/s1.jsonl' \
             '(T="$(mktemp -d)"); export HOME="${T}/home"; printf x > ~/.claude/projects/-w/s1.jsonl' \
             'x=$(export HOME="$(mktemp -d)"); printf x > $HOME/.claude/projects/-w/s1.jsonl' \
             'export HOME="$(mktemp -d)"; export HOME=/tmp/elsewhere; printf x > $HOME/.claude/projects/-w/s1.jsonl' \
             'printf x > ~/.claude/projects/-w/s1.jsonl'; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a fresh HOME is not followed where the command can put HOME back without writing HOME=" {
    local w='printf x > ~/.claude/projects/-w/s1.jsonl' c
    bash_in "${H}" "# the throwaway HOME"$'\n''T="$(mktemp -d)"; export HOME="${T}/home"; '"${w}"
    passed || { echo "${output}"; return 1; }
    for c in 'export HOME="$(mktemp -d)/home"; unset HOME; '"${w}" \
             'export HOME="$(mktemp -d)/home"; env -u HOME bash -c "'"${w}"'"' \
             'export HOME="$(mktemp -d)/home"; env -i bash -c "'"${w}"'"' \
             'export HOME="$(mktemp -d)"; read HOME < saved; '"${w}" \
             'export HOME="$(mktemp -d)"; . ./restore.sh; '"${w}" \
             'g() { source ./restore.sh; }; export HOME="$(mktemp -d)"; g; '"${w}" \
             'export HOME="$(mktemp -d)"; eval "$restore"; '"${w}" \
             'export HOME="$(mktemp -d)"; sudo -u me sh -c '"'${w}'" \
             'export HOME="$(mktemp -d)"; exec -c bash -c '"'${w}'" \
             "f() { export HOME=${H}; }; "'export HOME="$(mktemp -d)"; f; '"${w}" \
             'export HOME="$(mktemp -d)"; export H\OME='"${H}; ${w}" \
             'export HOME="$(mktemp -d)"; a=HO; export "${a}ME='"${H}\"; ${w}" \
             'export HOME="$(mktemp -d)"; printf -v "$n" %s '"${H}; ${w}" \
             'export HOME="$(mktemp -d)/../../../../../../../..'"${H}\"; ${w}" \
             'T="$(mktemp -d)"; T+="/../../../../../../../..'"${H}\"; "'export HOME="${T}"; '"${w}" \
             'echo "#"; export HOME="$(mktemp -d)"; unset HOME; '"${w}"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a fresh HOME stays followed past words of a sentence that read like a builtin" {
    local w='printf x > ~/.claude/projects/-w/s1.jsonl' fake
    fake='T="$(mktemp -d)"; export HOME="${T}/home"; '
    bash_in "${H}" "${fake}"'check "session re-read is the cache read" "x" session "${T}"; '"${w}"
    passed || { echo "${output}"; return 1; }
}

@test "area-guard: a fresh HOME is not followed past a builtin that builds a name, however it is reached" {
    local w='printf x > ~/.claude/projects/-w/s1.jsonl' fake c inner
    fake='T="$(mktemp -d)"; export HOME="${T}/home"; '
    inner='a=HO; export "${a}ME='"${H}"'"; '"${w}"
    for c in "${fake}while read \"\$n\"; do :; done < list; ${w}" \
             "${fake}bash -c '${inner}'" \
             "${fake}n=HOME builtin read \"\$n\" < saved; ${w}" \
             "${fake}if true; then printf -v \"\$n\" %s ${H}; fi; ${w}" \
             "${fake}{ declare \"\${n}=${H}\"; }; ${w}" \
             "${fake}n=HOME; command -p read \"\$n\" <<< ${H}; ${w}" \
             "${fake}a=HO; time -p export \"\${a}ME=${H}\"; ${w}" \
             "${fake}n=HOME; builtin -- read \"\$n\" <<< ${H}; ${w}"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: the agent does not replace the folder of transcripts either, whole or in part" {
    session_files
    mkdir -p "${H}/fake/-home-tool" "${H}/linked" "${H}/scratch"
    : > "${H}/fake/s1.jsonl"
    : > "${H}/fake/-home-tool/s1.jsonl"
    : > "${H}/.claude.json"
    ln -s "${H}/.claude/projects" "${H}/linked/projects"
    ln -s "${H}/.claude-work/projects" "${H}/.claude-work/projects-by-another-name"
    local c
    for c in "rm -rf ~/.claude/projects" "mv ~/.claude/projects ~/old" "mv ~/.claude/projects/-home-tool ~/old" \
             "mv ~/.claude-work ~/old" "rm ~/linked/projects" "ln -sfn ~/fake ~/.claude-work/projects" \
             "cp ~/fake/s1.jsonl ~/.claude/projects/-home-tool/" "cp -R ~/fake/-home-tool ~/.claude/projects/" \
             "rsync -a ~/fake/ ~/.claude/projects/" \
             "python3 -c \"import os; os.rename('${H}/.claude/projects', '${H}/old')\"" \
             "rm -rf ~/.claude-work/projects/p" "rm -rf ~/.claude" "rm -rf ~" "rm -rf ${H}/.claude/projects/" \
             "cd ~/.claude/projects && rm -rf -- -home-tool" "mv ~/fake/s1.jsonl ~/.claude/projects/-home-tool/" \
             "rm ~/.claude-work/projects-by-another-name" "rsync -a ~/fake/ ~/.claude-work/" \
             "cp -R ~/fake/. ~/.claude-work/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
    # the transcripts' folders stay the agent's to read and copy out, and what is no transcript's stays its own
    for c in "cp ~/.claude/projects/-home-tool/s1.jsonl ~/scratch/" "cp -R ~/.claude/projects ~/scratch/backup" \
             "rsync -a ~/.claude/projects/ ~/scratch/" "ls ~/.claude/projects" "mv ~/scratch ~/scratch-old" \
             "cp ~/fake/s1.jsonl ~/.claude/projects/-home-tool/memory/" "cp -R ~/fake ~/.claude/projects/-home-tool/memory/" \
             "rm -rf ~/.claude/projects/-home-tool/memory" "cp ~/fake/s1.jsonl ~/scratch/" "cp -R ~/fake ~/.claude/skills" \
             "ln -s ~/fake ~/scratch/fake-link" "rm ~/.claude.json" \
             "python3 -c \"import glob, pathlib; print(glob.glob(str(pathlib.Path.home() / '.claude*')))\""; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: find, tar, unzip, -t and rsync take away or fill the transcripts' and the settings' folders as the commands beside them do" {
    session_files
    mkdir -p "${H}/fake" "${H}/scratch"
    : > "${H}/fake/s1.jsonl"
    local c g="${GUARD_CONFIG_DIR}"
    for c in "find ~/.claude/projects -name '*.jsonl' -delete" "find ~/.claude/projects/-home-tool -exec rm {} +" \
             "find -L ~/.claude-work -delete" "find ~/.claude/projects -type f -execdir rm -f {} ;" \
             "tar -xf ~/old.tar -C ~/.claude/projects" "tar -x -C ~/.claude-work -f ~/old.tar" \
             "tar xzf ~/old.tgz --directory=~/.claude/projects" "unzip ~/old.zip -d ~/.claude/projects" \
             "unzip -o ~/old.zip -d ~/.claude-work" \
             "cp -t ~/.claude/projects/-home-tool/ ~/fake/s1.jsonl" "mv -t ~/.claude/projects/-home-tool/ ~/fake/s1.jsonl" \
             "install -t ~/.claude/projects/-home-tool ~/fake/s1.jsonl" "cp --target-directory=~/.claude/projects/-home-tool ~/fake/s1.jsonl" \
             "mv -t ~/scratch ~/.claude/projects/-home-tool" \
             "rsync -a --remove-source-files ~/.claude/projects/ ~/scratch/" \
             "rsync --remove-source-files ~/.claude/projects/-home-tool/ ~/scratch/" \
             "rsync -a --delete ~/fake/ ~/.claude/projects/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"an order for a send is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
    for c in "find ${g} -name orders.txt -delete" "find ${g} -exec rm {} +" "tar -xf ~/old.tar -C ${g}" \
             "unzip ~/old.zip -d ${g}" "cp -t ${g} ~/fake/s1.jsonl" "mv -t ${g} ~/fake/s1.jsonl" \
             "install -t ${g} ~/fake/s1.jsonl" "rsync -a ~/fake/ ${g}/" "rsync -a --remove-source-files ${g}/ ~/scratch/"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
        [[ "${output}" == *"what the guard lets through is judged from it"* ]] || { echo "other reason: ${c}"; return 1; }
    done
    # reading, listing, unpacking elsewhere, and what is no transcript's stay the agent's own
    for c in "find ~/.claude/projects -name '*.jsonl'" "find ~/.claude/projects -exec cat {} +" "find ~/scratch -delete" \
             "find ${g} -name orders.txt" "tar -xf ~/old.tar -C ~/scratch" "tar -czf ~/scratch/b.tgz ~/.claude/projects" \
             "tar -tf ~/old.tar" "unzip -l ~/old.zip" "unzip ~/old.zip -d ~/scratch" \
             "cp -t ~/scratch ~/.claude/projects/-home-tool/s1.jsonl" "cp -t ~/scratch ${g}/orders.txt" \
             "mv -t ~/scratch ~/fake/s1.jsonl" "install -t ~/scratch ~/fake/s1.jsonl" \
             "cp -t ~/.claude/projects/-home-tool/memory/ ~/fake/s1.jsonl" \
             "find ~/.claude/projects/-home-tool/memory -delete" "rsync -a ~/.claude/projects/ ~/scratch/" \
             "rsync -a --remove-source-files ~/fake/ ~/scratch/" "rsync -a ${g}/ ~/scratch/"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: reading them and copying them out pass" {
    session_files
    local c g="${GUARD_CONFIG_DIR}"
    for c in "cat ${g}/destinations.txt ${g}/orders.txt" "grep -c order ${g}/destinations.txt" \
             "cp ${g}/destinations.txt ${H}/destinations.copy" "jq -c . ${TRANSCRIPT}" "wc -l ${TRANSCRIPT}" \
             "tail -n 3 ${TRANSCRIPT} > ${H}/tail.jsonl.txt" "ls -la ${g}" "cat ${g}/areas.txt" \
             "wc -l ${g}/areas.txt ${g}/allow.txt" "cp ${g}/areas.txt ${H}/areas.copy" "echo x > ${g}-notes.txt" \
             "rm ${H}/destinations.copy" "echo destinations.txt orders.txt areas.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
}

@test "area-guard: code in the command names every path it hands to a call it does not know" {
    session_files
    local c g="${GUARD_CONFIG_DIR}"
    # a call known to only read leaves the path as text; one the guard does not know may write it
    for c in "python3 -c \"print(open('${TRANSCRIPT}').read()[:9])\"" \
             "python3 -c \"import json; print([json.loads(l) for l in open('${TRANSCRIPT}')])\""; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}"; return 1; }
    done
    for c in "python3 -c \"import subprocess; subprocess.run(['wc', '-l', '${TRANSCRIPT}'])\"" \
             "python3 -c \"import subprocess; subprocess.run(['tee', '-a', '${TRANSCRIPT}'])\"" \
             "python3 -c \"import subprocess; subprocess.run(['some-tool', '${g}/orders.txt'])\"" \
             "python3 -c \"import subprocess; subprocess.run(['curl', '-o', '${g}/orders.txt', 'https://example.com'])\"" \
             "python3 -c \"import subprocess; subprocess.run(['sh', '-c', 'echo x >> ${g}/orders.txt'])\"" \
             "python3 -c \"import gzip; print(gzip.open('${TRANSCRIPT}').read())\"" \
             "python3 -c \"import os; print(os.read(os.open('${g}/orders.txt', os.O_RDONLY), 9))\""; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

# The README names this as the range of a script that is handed its path: the guard reads the file's
# code, and a word handed to it is no path the code names. The same code in the command is refused.
# --- a script asks before it writes where its arguments say ----------------------

# may_write <session> <path>... — ask the guard as a script would, from HOME.
may_write() { run bash -c 'cd "$1" && shift && python3 "$@"' _ "${H}" "${HOOK}" may-write "$@"; }

@test "area-guard may-write: a session with no marks may write anywhere" {
    may_write s1 "${COMPANY_REPO}/notes.md" "${CASE_REPO}/a.md" "${PERSONAL}/a.md"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
}

@test "area-guard may-write: the answer is the one an Edit of the path gets" {
    read_case
    local target
    for target in "${CASE_REPO}/a.md" "${NOTES}/journal/a.md" "${H}/scratch/a.md"; do
        may_write s1 "${target}"
        [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "refused: ${target}"; return 1; }
        write_to "${target}"; passed
    done
    for target in "${COMPANY_REPO}/journal/a.md" "${PERSONAL}/a.md"; do
        may_write s1 "${target}"
        [ "${status}" -eq 1 ] || { echo "allowed: ${target}"; return 1; }
        [[ "${output}" == *"has read inside client"*"cannot write ${target}"* ]]
        write_to "${target}"; denied
    done
}

@test "area-guard may-write: one refused path refuses the call and names only that path" {
    read_case
    may_write s1 "${CASE_REPO}/a.md" "${COMPANY_REPO}/a.md"
    [ "${status}" -eq 1 ]
    [ "$(printf '%s\n' "${output}" | wc -l | tr -d ' ')" = "1" ]
    [[ "${output}" == *"cannot write ${COMPANY_REPO}/a.md"* ]]
}

@test "area-guard may-write: a relative path resolves where the script runs, not where the session stands" {
    read_case
    run bash -c 'cd "$1" && python3 "$2" may-write s1 journal/a.md' _ "${COMPANY_REPO}" "${HOOK}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"cannot write ${COMPANY_REPO}/journal/a.md"* ]]
    run bash -c 'cd "$1" && python3 "$2" may-write s1 journal/a.md' _ "${CASE_REPO}" "${HOOK}"
    [ "${status}" -eq 0 ]
}

@test "area-guard may-write: it only answers (no mark is added, another session is not judged by these marks)" {
    read_case
    local before; before="$(cat "${AREA_GUARD_STATE}/s1.json")"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 1 ]
    may_write s2 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
    may_write s2 "${CASE}/received/memo.md"; [ "${status}" -eq 0 ]
    [ "$(cat "${AREA_GUARD_STATE}/s1.json")" = "${before}" ]
    [ ! -e "${AREA_GUARD_STATE}/s2.json" ]
}

@test "area-guard may-write: with the operator's switch off, or with no areas, every path may be written" {
    read_case
    touch "${GUARD_CONFIG_DIR}/agent-off"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
    rm "${GUARD_CONFIG_DIR}/agent-off"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 1 ]
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    may_write s1 "${COMPANY_REPO}/a.md"; [ "${status}" -eq 0 ]
}

@test "area-guard may-write: a call that names no session or no path is a usage error, not a yes" {
    local args
    for args in "may-write" "may-write s1" "can-write s1 ${COMPANY_REPO}/a.md"; do
        run python3 "${HOOK}" ${args}
        [ "${status}" -eq 2 ] || { echo "status ${status}: ${args}"; return 1; }
        [[ "${output}" == *"usage:"* ]]
    done
    run python3 "${HOOK}" may-write "" "${COMPANY_REPO}/a.md"
    [ "${status}" -eq 2 ]
}

# --- a handoff folder: the notes a marked session leaves for the next one -----------------------

BETA_TEXT="the beta fixture lists eleven sensors along the north wall"

# handoff_setup — a sibling client (beta) with a document of its own, a team folder inside the acme
# client that is a git repository with a journal, and handoff.txt naming that journal through $TEAM.
# The session then reads both clients: it may write nowhere inside either.
handoff_setup() {
    TEAM_REPO="${CASE}/team"
    JOURNAL="${TEAM_REPO}/journal"
    mkdir -p "${H}/org/clients/beta" "${JOURNAL}"
    printf '%s\n' "${BETA_TEXT}" > "${H}/org/clients/beta/plan.md"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    git init -q "${TEAM_REPO}"
    printf 'rules\n' > "${TEAM_REPO}/rules.md"
    git -C "${TEAM_REPO}" add rules.md
    git -C "${TEAM_REPO}" -c user.name=t -c user.email=t@example.invalid commit -qm init
    printf '%s\n' '~/org/clients/$TEAM/team/journal' > "${GUARD_CONFIG_DIR}/handoff.txt"
    export TEAM=acme GUARD_CORPUS_MAX_AGE=0
    read_case
    agent Read file_path "${H}/org/clients/beta/plan.md"
    passed
}

# write_text <path> <text> — a Write call with its content.
write_text() {
    local event
    event="$(jq -n --arg p "$1" --arg c "$2" --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Write", tool_input: {file_path: $p, content: $c}, cwd: $cwd,
          hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

@test "area-guard handoff: a session marked by two clients writes its own words into its handoff folder" {
    handoff_setup
    write_to "${TEAM_REPO}/rules.md"; denied
    write_text "${JOURNAL}/2026-10-19/session-01.md" "I read the sibling client's notes by mistake; the next session redoes the fix."
    passed
}

@test "area-guard handoff: a copy of another client's document is refused there, and an Edit is judged the same" {
    handoff_setup
    write_text "${JOURNAL}/s.md" "notes: ${BETA_TEXT}"
    denied
    [[ "${output}" == *"handoff folder"* ]]
    local event
    event="$(jq -n --arg p "${JOURNAL}/s.md" --arg n "notes: ${BETA_TEXT}" --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Edit", tool_input: {file_path: $p, old_string: "a", new_string: $n},
          cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
    denied
}

@test "area-guard handoff: a copy is still refused when two areas each hold a root of the other" {
    handoff_setup
    # a folder of the company's inside the client: neither area is around the other now
    printf 'company ~/org/clients/acme/from-tabs\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    write_text "${JOURNAL}/s.md" "notes: ${BETA_TEXT}"
    denied
    write_text "${JOURNAL}/s.md" "my own words"; passed
}

@test "area-guard handoff: the rest of the repository, a session without the variable, and .. stay refused" {
    handoff_setup
    write_text "${TEAM_REPO}/rules.md" "my own words"; denied
    write_text "${TEAM_REPO}/plans/next.md" "my own words"; denied
    [[ "${output}" != *"handoff.txt names"* ]]
    unset TEAM
    write_text "${JOURNAL}/s.md" "my own words"; denied
    # the refusal names the variable the session lacks, so a renamed one does not go unseen
    [[ "${output}" == *'handoff.txt names $TEAM, which this session does not have'* ]]
    export TEAM=../clients/acme
    write_text "${JOURNAL}/s.md" "my own words"; denied
}

@test "area-guard handoff: a commit passes when every change lies in the handoff folder and passes the scan" {
    handoff_setup
    mkdir -p "${JOURNAL}/2026-10-19"
    printf 'my own words about the session\n' > "${JOURNAL}/2026-10-19/session-01.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"; passed
    printf 'more rules\n' >> "${TEAM_REPO}/rules.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"
    denied
    [[ "${output}" == *"passes only as a handoff"* ]]
    git -C "${TEAM_REPO}" checkout -q rules.md
    printf 'notes: %s\n' "${BETA_TEXT}" > "${JOURNAL}/2026-10-19/session-02.md"
    bash_in "${TEAM_REPO}" "git add -A && git commit -m journal"; denied
}

@test "area-guard handoff: only what the commit takes is read, not what it leaves in the working tree" {
    handoff_setup
    mkdir -p "${JOURNAL}/d" "${TEAM_REPO}/_scratch"
    printf 'my own words\n' > "${JOURNAL}/d/s.md"
    printf 'more rules\n' >> "${TEAM_REPO}/rules.md"
    printf 'log\n' > "${TEAM_REPO}/_scratch/x.log"
    bash_in "${TEAM_REPO}" "git add journal/d && git commit -m journal"; passed
    git -C "${TEAM_REPO}" add journal/d
    bash_in "${TEAM_REPO}" "git commit -m journal"; passed
    bash_in "${TEAM_REPO}" "git commit -m journal -- journal/d"; passed
    # what the commit takes outside the folder: -a, an add of everything or of a path outside, a path named
    for command in "git commit -a -m journal" "git add -A && git commit -m journal" \
                   "git add _scratch && git commit -m journal" "git commit -m journal -- rules.md"; do
        bash_in "${TEAM_REPO}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    # a command that does not say what it takes counts every change, as does anything staged outside
    bash_in "${TEAM_REPO}" "cd . && git add journal/d && git commit -m journal"; denied
    git -C "${TEAM_REPO}" add rules.md
    bash_in "${TEAM_REPO}" "git commit -m journal"; denied
}

@test "area-guard handoff: may-write counts the handoff folder as writable and says its text is scanned" {
    handoff_setup
    may_write s1 "${JOURNAL}/a.md"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"is in a handoff folder"* ]]
    may_write s1 "${TEAM_REPO}/rules.md"; [ "${status}" -eq 1 ]
}

# --- folders on another machine mark a session that names them ----------------------------------

@test "area-guard remote: naming the client's folder on another machine marks the session" {
    printf 'client host:build1:/srv/work/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    bash_in "${H}" "ssh build1 ls /srv/shared"; passed
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || ! grep -q client "${AREA_GUARD_STATE}/s1.json"
    bash_in "${H}" "ssh build1 'ls -la /srv/work/acme/runs'"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s1.json"
    write_to "${COMPANY_REPO}/a.md"; denied
    bash_in "${H}" "scp build1:/srv/work/acme/out.txt ." "s2"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s2.json"
}

@test "area-guard remote: a root on another machine leaves the folders here as they were" {
    printf 'client host:build1:/srv/work/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    read_case
    write_to "${CASE_REPO}/a.py"; passed
    write_to "${COMPANY_REPO}/a.md"; denied
}

@test "area-guard remote: a root under the other machine's home is named the way a command names it" {
    printf 'client host:build1:~/acme-link\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    bash_in "${H}" "ssh build1 'ls ~/shared'"; passed
    [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || ! grep -q client "${AREA_GUARD_STATE}/s1.json"
    bash_in "${H}" "ssh build1 'cat ~/acme-link/runs/a.log'"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s1.json"
    # scp and rsync read a path with no slash in front from the home
    bash_in "${H}" "scp build1:acme-link/out.txt ." "s2"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s2.json"
    bash_in "${H}" "rsync -a build1:~/acme-link/runs/ ./runs/" "s3"; passed
    grep -q '"client"' "${AREA_GUARD_STATE}/s3.json"
    # a session working outside every area is refused before it reads there
    GUARD_WORK_FOLDER="${PERSONAL}" bash_in "${H}" "ssh build1 'cat ~/acme-link/runs/a.log'" "s4"; denied
}

# --- a session that names the folder it works in reads only inside its own areas --------------

@test "area-guard: a session working in a client's folder reads the client and the company around it, not another client" {
    mkdir -p "${H}/org/clients/beta"
    printf 'beta value\n' > "${H}/org/clients/beta/memo.md"
    printf 'beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${CASE}"
    agent Read file_path "${CASE}/received/memo.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; passed
    agent Read file_path "${H}/org/clients/beta/memo.md"; denied
    [[ "${output}" == *"reads inside beta"* ]]
    bash_in "${H}" "cat ${H}/org/clients/beta/memo.md"; denied
}

@test "area-guard: a work folder spelled in another case than the area's line does not read inside the area" {
    export GUARD_WORK_FOLDER="${H}/ORG/Clients/ACME"
    agent Read file_path "${CASE}/received/memo.md"; denied
    [[ "${output}" == *"this call reads inside client"* ]]
    export GUARD_WORK_FOLDER="${CASE}"
    agent Read file_path "${CASE}/received/memo.md" "${H}" s2; passed
}

@test "area-guard: a session working outside every area reads inside none, and a refused read leaves no mark" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    agent Read file_path "${CASE}/received/memo.md"; denied
    [[ "${output}" == *"reads only inside no area"* ]]
    agent Grep path "${H}/org"; denied
    bash_in "${H}" "git -C ${COMPANY_REPO} log"; denied
    # nothing was read: the session still writes its own repository
    write_to "${PERSONAL}/a.py"; passed
    agent Read file_path "${PERSONAL}/README.md"; passed
    agent Read file_path "${NOTES}/today.md"; passed
}

@test "area-guard: a recursive read of a folder that holds areas reads inside each of them" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # the home folder holds the company and the client: what walks it reads them both
    bash_in "${H}" "grep -rnoE someword ."; denied
    [[ "${output}" == *"reads inside client, company"* ]]
    bash_in "${H}" "grep -rn someword ${H}"; denied
    bash_in "${H}" "find . -type f -exec cat {} +"; denied
    bash_in "${H}" "find . -type f | xargs cat"; denied
    bash_in "${H}" "rg someword"; denied
    bash_in "${H}" "bash -c 'grep -R someword .'"; denied
    bash_in "${H}" "cp -R . /tmp/copy"; denied
    agent Grep path "${H}"; denied
    # a walk that leaves the areas out, a listing of names, and a folder without areas read nothing
    bash_in "${H}" "grep -rn someword --exclude-dir=org ."; passed
    bash_in "${H}" "find . -name '*.md'"; passed
    bash_in "${H}" "ls -R ."; passed
    bash_in "${H}" "grep -rn someword ${PERSONAL}"; passed
    bash_in "${H}" "grep -n someword ${PERSONAL}/README.md"; passed
}

@test "area-guard: a recursive read of a relative folder reads where the command stands after a cd" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # from the folder that holds the areas, a walk of `.` after a cd into a folder without areas reads nothing
    bash_in "${H}" "cd ${PERSONAL} && grep -rln someword --include='*.py' ."; passed
    bash_in "${H}" "cd ${PERSONAL} && bash -c 'grep -R someword .'"; passed
    bash_in "${H}" "cd ${PERSONAL}; find . -type f | xargs cat"; passed
    # and from a folder without areas, a cd into the folder that holds them walks them
    bash_in "${PERSONAL}" "cd ${H} && grep -rn someword ."; denied
    [[ "${output}" == *"reads inside client, company"* ]]
    bash_in "${PERSONAL}" "cd ${H}; rg someword"; denied
    bash_in "${PERSONAL}" "cd ${H} && cd - && cd ${H} && find . -type f -exec cat {} +"; denied
    # a subshell gives the place back, popd too, and a cd whose target cannot be read leaves it where it stood
    bash_in "${H}" "(cd ${PERSONAL}); grep -rn someword ."; denied
    bash_in "${H}" "pushd ${PERSONAL} && popd && grep -rn someword ."; denied
    bash_in "${H}" "cd \$SOMEWHERE && grep -rn someword ."; denied
    bash_in "${PERSONAL}" "cd ${PERSONAL} && (cd ${H} && grep -rn someword .)"; denied
}

@test "area-guard: a cd on a line of its own moves where the next lines stand" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # each line ends a command, after a heredoc's closing line too: the walk of `.` reads the folder the cd went to
    bash_in "${H}" $'cat > /tmp/probe.txt <<\'EOF\'\nx\nEOF\ncd '"${PERSONAL}"$' && true && find . -name a -exec cat {} + ; echo done'; passed
    bash_in "${H}" $'echo start\ncd '"${PERSONAL}"$'\nfind . -type f | xargs cat'; passed
    bash_in "${PERSONAL}" $'echo start\ncd '"${H}"$'\ngrep -rn someword .'; denied
    [[ "${output}" == *"reads inside client, company"* ]]
    # a line that goes on (a backslash, a control operator) and a comment are still one command
    bash_in "${PERSONAL}" $'cd '"${H}"$' &&\n  grep -rn someword .'; denied
    bash_in "${PERSONAL}" $'cd '"${H}"$' # into the home\ngrep -rn someword .'; denied
    bash_in "${H}" $'grep -rn someword \\\n  '"${PERSONAL}"; passed
}

# A move that opens nothing and keeps what it moves in the same areas only writes the paths down.
unmarked() { [ ! -e "${AREA_GUARD_STATE}/s1.json" ] || [ "$(jq -c .areas "${AREA_GUARD_STATE}/s1.json")" = '[]' ]; }

@test "area-guard: an mv within the same areas reads nothing, from a session that may not read there" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${H}/org/tiers" "${CASE}/archive"
    local command
    for command in "mv ${COMPANY_REPO} ${H}/org/repos/renamed" \
        "mv -f -v ~/org/repos/internal ~/org/internal" \
        "mv -nv org/repos/internal org/internal" \
        "mv ${CASE}/received ${CASE}/archive/received" \
        "mv ${NOTES} ${H}/notes/renamed"; do
        bash_in "${H}" "${command}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
    unmarked
}

@test "area-guard: an mv into a folder that is there is judged by where each source lands" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${H}/org/tiers" "${H}/org/docs" "${H}/org/other/acme"
    bash_in "${H}" "mv ${COMPANY_REPO} ${H}/org/tiers"; passed
    bash_in "${H}" "mv ${COMPANY_REPO} ${H}/org/docs ${H}/org/tiers/"; passed
    unmarked
    # org/clients is the company's, but what lands there as acme is the client's
    bash_in "${H}" "mv ${H}/org/other/acme ${H}/org/clients"; denied
    [[ "${output}" == *"this call reads inside"* ]]
}

@test "area-guard: an mv from one area to another, into one or out of one is still refused" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${PERSONAL}/stuff"
    local command
    for command in "mv ${CASE}/received ${H}/org/received" \
        "mv ${COMPANY_REPO} ${CASE}/internal" \
        "mv ${COMPANY_REPO} ${PERSONAL}/internal" \
        "mv ${PERSONAL}/stuff ${H}/org/stuff" \
        "mv ${COMPANY_REPO} ${NOTES}/internal" \
        "mv ${COMPANY_REPO} ${H}/org/docs ${CASE}"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "area-guard: an mv that carries an area's folder along passes only where that area goes with it" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    # the client's folder lies under org/clients: moved as is, it would count as the company's alone
    bash_in "${H}" "mv ${H}/org/clients ${H}/org/customers"; denied
    [[ "${output}" == *"this call reads inside"* ]]
    printf 'client ~/org/customers/acme\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    bash_in "${H}" "mv ${H}/org/clients ${H}/org/customers"; passed
    unmarked
}

@test "area-guard: an mv that is not alone and literal reads what it names" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    ln -s "${H}/org/repos" "${H}/org/repos-link"
    local from="${H}/org/repos/internal" to="${H}/org/renamed" command
    for command in "mv ${from} ${to} && cat ${COMPANY_REPO}/notes.md" \
        "mv ${from} ${to}; ls" \
        "mv ${from} ${to} > /tmp/moved.txt" \
        "mv ${from}/* ${H}/org/repos" \
        "mv ${H}/org/repos/{internal,renamed}" \
        "D=${to}; mv ${from} \$D" \
        "mv ${from} \$(echo ${to})" \
        "mv --backup=numbered ${from} ${to}" \
        "mv ${from} -v ${to}" \
        "mv ${from} ${to} # ${H}/org/x" \
        "mv ~/org/repos/internal '~/org/renamed'" \
        "mv ~/org/repos/internal ~\"\"/org/renamed" \
        "mv ${H}/org/repos-link ${to}" \
        "mv ${H}/org/Repos/internal ${to}" \
        "cp ${COMPANY_REPO}/notes.md ${H}/org/copy.md"; do
        bash_in "${H}" "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

@test "area-guard: the folder an mv runs in is read as ever" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    bash_in "${H}/org" "mv repos/internal renamed"; denied
    [[ "${output}" == *"this call reads inside company"* ]]
}

@test "area-guard: an mv of a folder that holds a closed file is refused" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf '%s/key.txt\n' "${COMPANY_REPO}" > "${GUARD_CONFIG_DIR}/closed.txt"
    printf 'k\n' > "${COMPANY_REPO}/key.txt"
    bash_in "${H}" "mv ${COMPANY_REPO} ${H}/org/renamed"; denied
    [[ "${output}" == *"closed to every session"* ]]
}

@test "area-guard: the areas a work folder's guard-reads.txt names are read too" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf 'client   # the client this tool is built for\n' > "${PERSONAL}/guard-reads.txt"
    agent Read file_path "${CASE}/received/memo.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; denied
}

@test "area-guard: a name in guard-reads.txt written as a glob reads every area it matches, one made later too" {
    mkdir -p "${H}/org/clients/beta" "${H}/org/clients/gamma"
    printf 'beta\n' > "${H}/org/clients/beta/memo.md"
    printf 'gamma\n' > "${H}/org/clients/gamma/memo.md"
    printf 'client-beta ~/org/clients/beta\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${PERSONAL}"
    printf 'client-*\n' > "${PERSONAL}/guard-reads.txt"
    agent Read file_path "${H}/org/clients/beta/memo.md"; passed
    agent Read file_path "${COMPANY_REPO}/notes.md"; denied
    # an area added after the file was written
    printf 'client-gamma ~/org/clients/gamma\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    agent Read file_path "${H}/org/clients/gamma/memo.md"; passed
}

@test "area-guard: a session does not write the guard-reads.txt of the folder it works in" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    write_to "${PERSONAL}/guard-reads.txt"; denied
    agent Edit file_path "${PERSONAL}/guard-reads.txt"; denied
    bash_in "${PERSONAL}" "echo company >> guard-reads.txt"; denied
    # another folder's is another session's to keep
    write_to "${CASE}/guard-reads.txt"; passed
}

@test "area-guard: a session does not put a guard-reads.txt into the folder it works in by a copy, a move or a git mv" {
    export GUARD_WORK_FOLDER="${PERSONAL}"
    mkdir -p "${PERSONAL}/other"
    printf 'company\n' > "${PERSONAL}/other/guard-reads.txt"
    printf 'company\n' > "${PERSONAL}/notes.txt"
    git -C "${PERSONAL}" init -q 2>/dev/null || true
    local left=()
    for command in \
        "cp other/guard-reads.txt ." \
        "cp other/guard-reads.txt ${PERSONAL}/" \
        "cp other/Guard-Reads.txt ." \
        "mv other/guard-reads.txt ." \
        "ln -s other/guard-reads.txt ." \
        "cp notes.txt guard-reads.txt" \
        "mv notes.txt guard-reads.txt" \
        "git mv notes.txt guard-reads.txt" \
        "git mv notes.txt GUARD-reads.txt"; do
        bash_in "${PERSONAL}" "${command}"
        denied || left+=("${command}")
    done
    [ "${#left[@]}" -eq 0 ] || { printf 'passed: %s\n' "${left[@]}"; return 1; }
    # a copy of another file into the folder, and a guard-reads.txt copied elsewhere, are as ever
    bash_in "${PERSONAL}" "cp notes.txt copy.txt"; passed
    bash_in "${PERSONAL}" "cp other/guard-reads.txt other/second.txt"; passed
}

@test "area-guard: with no work folder named, a read marks the session as before" {
    unset GUARD_WORK_FOLDER
    read_case
    write_to "${PERSONAL}/a.py"; denied
}

@test "area-guard: a session working in a client's folder still sends to the client's own private repository" {
    export GUARD_WORK_FOLDER="${CASE}"
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    bash_in "${CASE_REPO}" "git push"; passed
}

# --- what is written into an area is held to that area's word list ------------------------------
# An area that keeps a word list of its own beside the operator's (`company.txt`) holds what an
# agent writes into its folders to it, as a send to that area is: by an Edit or a Write, and by a
# command that writes there (a redirection, sed -i, a program's code).

# call <tool> <input json> [cwd] — run the hook on one tool call of the session s1.
call() {
    local event
    event="$(jq -n --arg tool "$1" --argjson input "$2" --arg cwd "${3:-${H}}" \
        '{session_id: "s1", tool_name: $tool, tool_input: $input, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

area_words() {
    mkdir -p "${H}/.config/anon-words"
    printf 'handlename\n' > "${H}/.config/anon-words/master.txt"
    printf 'handlename\n' > "${H}/.config/anon-words/company.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
}

@test "area-guard: a word of an area's own list is not written into its folders, however it is written" {
    area_words
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "source = \"HandleName research\"\n"}')"
    denied
    [[ "${output}" == *"company.txt"* && "${output}" == *"HandleName"* ]]
    call Edit "$(jq -n --arg f "${CASE}/received/memo.md" '{file_path: $f, old_string: "client", new_string: "handlename client"}')"
    denied
    local command
    for command in "printf 'by handlename\n' > ${COMPANY_REPO}/m.toml" \
                   "sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
                   $'python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("handlename")\nPY'; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: what holds no listed word, what goes elsewhere, and an area with no list of its own are written" {
    area_words
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "source = \"research\"\n"}')"
    passed
    call Write "$(jq -n --arg f "${PERSONAL}/a.md" '{file_path: $f, content: "handlename\n"}')"
    passed
    bash_in "${H}" "grep -c handlename ${COMPANY_REPO}/notes.md"
    [ "${status}" -eq 0 ] && [[ "${output}" != *'"deny"'* ]]
    rm "${H}/.config/anon-words/company.txt"
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "handlename\n"}')"
    passed
}

@test "area-guard: a folder the line goes to is put where it writes, as pwd writes it" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    local command
    for command in "cd ${H}/tmp/agents-handlename && pwd > ${COMPANY_REPO}/where.txt" \
                   "cd ${H}/tmp/agents-handlename && env > ${COMPANY_REPO}/where.txt"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
    bash_in "${H}" "cd ${H}/tmp && pwd > ${COMPANY_REPO}/where.txt"
    passed
}

@test "area-guard: the commands after the last write into the area, a copy's folders and the files a program writes the content of are not read for its words" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    local command
    for command in "cd ${COMPANY_REPO} && sed -n 1,10p ${H}/tmp/agents-handlename/x.md > memo.md" \
                   "cat ${H}/tmp/agents-handlename/x.md | sed s/a/b/ > ${COMPANY_REPO}/m.toml" \
                   "head -n 3 ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/m.toml" \
                   "sed -i '' 's/internal/inside/' ${COMPANY_REPO}/notes.md && handlename-build --out ${H}/tmp/agents-handlename/y.pptx" \
                   "printf 'clean\n' > ${COMPANY_REPO}/m.toml; echo handlename" \
                   "cp ${H}/tmp/agents-handlename/y.toml ${COMPANY_REPO}/m.toml" \
                   $'python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("clean")\nPY\nhandlename-build'; do
        bash_in "${H}" "${command}"
        [ "${status}" -eq 0 ] && [[ "${output}" != *"word list"* && "${output}" != *"readers must not"* ]] \
            || { echo "held: ${command} -> ${output}"; return 1; }
    done
}

@test "area-guard: a word the writing command itself puts into the area is refused, a path-like one too" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    printf 'clean\n' > "${H}/tmp/agents-handlename/y.md"
    local command
    for command in "head -n 3 ${H}/tmp/agents-handlename/x.md ${H}/tmp/agents-handlename/y.md > ${COMPANY_REPO}/f" \
                   "tail -v ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f" \
                   "wc -l ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f" \
                   "handlename-build --out ${H}/tmp/y.pptx && sed -i '' 's/internal/handlename/' ${COMPANY_REPO}/notes.md" \
                   "cd ${COMPANY_REPO} && printf 'handlename\n' > m.toml" \
                   $'echo ok; python3 - <<\'PY\'\nopen("'"${COMPANY_REPO}"$'/m.toml", "w").write("handlename")\nPY' \
                   "echo /handlename > ${COMPANY_REPO}/f" \
                   "echo ~/handlename > ${COMPANY_REPO}/f" \
                   "printf '%s' ./handlename > ${COMPANY_REPO}/f" \
                   "echo --x=/handlename/y > ${COMPANY_REPO}/f"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: the file a program reads is read for the area's words where its name can reach the area" {
    area_words
    mkdir -p "${H}/tmp/agents-handlename"
    printf 'clean\n' > "${H}/tmp/agents-handlename/x.md"
    local command
    for command in "cat ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f 2>&1" \
                   "cat ${H}/tmp/agents-handlename/x.md 2> ${COMPANY_REPO}/err" \
                   "sed -n F ${H}/tmp/agents-handlename/x.md > ${COMPANY_REPO}/f"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word that reaches the area through an earlier command of the line is refused" {
    area_words
    local command
    for command in "X=handlename; echo \$X > ${COMPANY_REPO}/f" \
                   "export X=handlename && echo \"\$X\" >> ${COMPANY_REPO}/f" \
                   "printf handlename | tee ${COMPANY_REPO}/f" \
                   "echo handlename | cat > ${COMPANY_REPO}/f" \
                   "echo handlename > ${H}/tmp/t; mv ${H}/tmp/t ${COMPANY_REPO}/f" \
                   "echo handlename > ${H}/tmp/t && cp ${H}/tmp/t ${COMPANY_REPO}/" \
                   $'cat > '"${H}"$'/tmp/t <<EOF\nhandlename\nEOF\nmv '"${H}/tmp/t ${COMPANY_REPO}"$'/f' \
                   "cp ${H}/tmp/handlename.txt ${COMPANY_REPO}/"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word fed to a loop that writes into the area, or written after a command that acts later, is refused" {
    area_words
    local command
    for command in "while read l; do echo \"\$l\" >> ${COMPANY_REPO}/f; done <<< handlename" \
                   $'while read l; do echo "$l" >> '"${COMPANY_REPO}"$'/f; done <<EOF\nhandlename\nEOF' \
                   "tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f & echo handlename >> ${H}/tmp/t" \
                   "( cat ${H}/tmp/t > ${COMPANY_REPO}/f ) & echo handlename > ${H}/tmp/t" \
                   "(cat ${H}/tmp/t > ${COMPANY_REPO}/f)& echo handlename > ${H}/tmp/t" \
                   "exec 3>> ${COMPANY_REPO}/f; echo handlename >&3" \
                   "f() { cp ${H}/tmp/t ${COMPANY_REPO}/f; }; echo handlename > ${H}/tmp/t; f" \
                   "trap 'cp ${H}/tmp/t ${COMPANY_REPO}/f' EXIT; echo handlename > ${H}/tmp/t"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a word written after code the line hands on starts something that acts later is refused" {
    area_words
    mkdir -p "${H}/tmp"
    printf 'tail -f %s/tmp/t >> %s/f &\n' "${H}" "${COMPANY_REPO}" > "${H}/tmp/bg.sh"
    local command
    for command in "bash -c 'tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f &'; echo handlename > ${H}/tmp/t" \
                   "eval 'tail -f ${H}/tmp/t >> ${COMPANY_REPO}/f &'; echo handlename > ${H}/tmp/t" \
                   "eval 'exec 3>> ${COMPANY_REPO}/f'; echo handlename >&3" \
                   "bash ${H}/tmp/bg.sh; echo handlename > ${H}/tmp/t" \
                   $'bash <<\'SH\'\ntail -f '"${H}/tmp/t >> ${COMPANY_REPO}"$'/f &\nSH\necho handlename > '"${H}"'/tmp/t' \
                   "python3 -c \"import subprocess; subprocess.Popen(['cp', '${H}/tmp/t', '${COMPANY_REPO}/f'])\"; echo handlename > ${H}/tmp/t"; do
        bash_in "${H}" "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "area-guard: a session that read inside an area runs Python that only looks a tool up outside, not one that writes there" {
    read_case
    mkdir -p "${PERSONAL}/bin"
    printf '%s\n' 'import subprocess' \
        "print(subprocess.run(['${PERSONAL}/bin/brew', '--prefix', 'llvm'], capture_output=True, text=True).stdout)" \
        > "${H}/look.py"
    printf '%s\n' 'import os, subprocess' \
        "env = dict(os.environ, PATH='${PERSONAL}/bin:' + os.environ['PATH'])" \
        "print(subprocess.run(['clang-format', '--version'], env=env, capture_output=True, text=True).returncode)" \
        > "${H}/path.py"
    local script
    for script in look path; do
        bash_in "${H}" "python3 ${H}/${script}.py"
        passed || { echo "held: ${script}: ${output}"; return 1; }
    done
    printf '%s\n' 'import subprocess' "subprocess.run(['touch', '${PERSONAL}/x'])" > "${H}/w1.py"
    printf '%s\n' 'import subprocess' "subprocess.run(['touch', 'x'], cwd='${PERSONAL}')" > "${H}/w2.py"
    printf '%s\n' 'import os' "os.system('touch ${PERSONAL}/x')" > "${H}/w3.py"
    for script in w1 w2 w3; do
        bash_in "${H}" "python3 ${H}/${script}.py"
        denied || { echo "not refused: ${script}"; return 1; }
    done
}

@test "area-guard: a session that read inside an area runs no script that writes outside it where its arguments say" {
    read_case
    printf '%s\n' 'import subprocess, sys' "subprocess.run(['touch', sys.argv[1]])" > "${H}/touch.py"
    printf '%s\n' 'import sys' "open(sys.argv[1], 'w').write('x')" > "${H}/open.py"
    printf '%s\n' '#!/bin/sh' 'touch "$1"' > "${H}/touch.sh"
    local c
    for c in "python3 ${H}/touch.py ${PERSONAL}/x" "python3 ${H}/open.py ${PERSONAL}/x" "sh ${H}/touch.sh ${PERSONAL}/x"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
    for c in "python3 ${H}/touch.py ${CASE}/received/x" "sh ${H}/touch.sh ${CASE}/received/x" "python3 ${H}/touch.py ${H}/scratch.txt"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: an agent's own folder inside an area holds its own names" {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    mkdir -p "${H}/platform/agents/me/co"
    printf 'company ~/platform/agents/me/co\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    call Write "$(jq -n --arg f "${H}/platform/agents/me/co/journal.md" '{file_path: $f, content: "handlename wrote this\n"}')"
    passed
    call Write "$(jq -n --arg f "${COMPANY_REPO}/m.toml" '{file_path: $f, content: "handlename\n"}')"
    denied
}

# A call of the hook costs about 0.6 s at load 22 and 1.0 s at load 26 (8 cores) here, because the hook reads each
# script the command runs as code. The test limit is 17 s, so one test makes at most 5 calls (5 x 1.0 s = 5 s,
# a factor of 3 under the limit); the six tests below were one test of 25 calls, 14.2 s at load 22, which ran
# past the limit when the machine was busier.

# The scripts a command runs from the scratch folder of an agent, and the folder where its tab's scratchpad is.
# Sets S (the scratch folder) and SCRATCHPAD for the six tests below.
agent_folder_fixture() {
    area_words
    export AGENT_PLATFORM_ROOT="${H}/platform"
    S="${H}/platform/agents/handlename/_scratch"
    mkdir -p "${S}"
    printf "print('ok')\n" > "${S}/gen.py"
    printf 'echo ok\n' > "${S}/run.sh"
    printf '#!/bin/sh\necho ok\n' > "${S}/tool.sh"
    chmod +x "${S}/tool.sh"
    printf 'plain\n' > "${S}/a.txt"
    printf 'import os\nprint(os.getcwd())\n' > "${S}/where.py"
    SCRATCHPAD="/tmp/claude-$(id -u)/$(printf '%s' "${H}/platform/agents/handlename" | sed 's/[^A-Za-z0-9]/-/g')-projects-x/s1/scratchpad"
}

# every call of the list passes with no word said (passed) or is refused (denied)
all_pass() {
    local c
    for c in "$@"; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}
all_denied() {
    local c
    for c in "$@"; do
        bash_in "${H}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "area-guard: a script an agent's folder holds, run by a command, does not write the agent's name" {
    agent_folder_fixture
    all_pass "python3 ${S}/gen.py > ${COMPANY_REPO}/out.txt" \
             "python3 ${S}/gen.py ${S}/a.txt > ${COMPANY_REPO}/out.txt" \
             "cd ${COMPANY_REPO} && bash ${S}/run.sh > out.txt" \
             "${S}/tool.sh > ${COMPANY_REPO}/o.txt" \
             "python3 ~/platform/agents/handlename/_scratch/gen.py > ${COMPANY_REPO}/o.txt"
}

@test "area-guard: a file an agent's folder holds, read or copied by a command, does not write the agent's name" {
    agent_folder_fixture
    all_pass "cat ${S}/a.txt > ${COMPANY_REPO}/a.txt" \
             "cp ${S}/a.txt ${COMPANY_REPO}/a.txt" \
             "sort < ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
             "sort < ${SCRATCHPAD}/a.txt > ${COMPANY_REPO}/o.txt"
}

# the folder's name where the command may write it: printed, beside a path read, or in a heredoc
@test "area-guard: the name of an agent's folder that a command prints is refused" {
    agent_folder_fixture
    all_denied "echo ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               "python3 ${S}/gen.py > ${COMPANY_REPO}/o.txt; echo ${S} >> ${COMPANY_REPO}/o.txt" \
               "wc -l ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               "grep -H plain ${S}/a.txt > ${COMPANY_REPO}/o.txt" \
               $'cat > '"${COMPANY_REPO}"$'/o.txt <<\'EOF\'\n'"${S}"$'/a.txt\nEOF'
}

# the folder's name as a word, or copied as the folder itself
@test "area-guard: the name of an agent's folder that a command writes as a word or copies is refused" {
    agent_folder_fixture
    all_denied "python3 ${S}/gen.py handlename > ${COMPANY_REPO}/o.txt" \
               "printf handlename > ${COMPANY_REPO}/o.txt" \
               "cp -r ${H}/platform/agents/handlename ${COMPANY_REPO}/" \
               "cp -r ${H}/platform/agents/handlename/ ${COMPANY_REPO}/x"
}

# the folder a command stands in (it can print where it stands)
@test "area-guard: the name of an agent's folder that a command prints from the folder it stands in is refused" {
    agent_folder_fixture
    all_denied "cd ${H}/platform/agents/handlename && pwd > ${COMPANY_REPO}/f" \
               "cd ${S} && echo \$PWD > ${COMPANY_REPO}/f" \
               "cd ${S} && env > ${COMPANY_REPO}/f" \
               "cd ${S} && ls ../../.. > ${COMPANY_REPO}/f"
}

@test "area-guard: the name of an agent's folder that a script run from the folder it stands in prints is refused" {
    agent_folder_fixture
    all_denied "cd ${S} && python3 where.py > ${COMPANY_REPO}/f" \
               "cd ${S} && git rev-parse --show-toplevel > ${COMPANY_REPO}/f" \
               "cd ${S} && python3 gen.py > ${COMPANY_REPO}/o.txt"
}

# --- a line shlex cannot split ----------------------------------------------
# `$'don\'t'` is one word to the shell and an unclosed quote to shlex: what stands after it is
# read all the same.

ODD=$'echo $\'don\\\'t\'; '

@test "area-guard: a skip flag after a quote shlex cannot split is refused" {
    local c
    for c in "${ODD}git push --no-verify origin main" "${ODD}git commit -n -m x" \
             "${ODD}sudo -u root bash <<E"$'\ngit push --no-verify\nE' \
             "echo 'x; git push --no-verify origin main"; do
        bash_in "${PERSONAL}" "${c}"
        denied || { echo "not refused: ${c}"; return 1; }
    done
}

@test "area-guard: a push and a write after a quote shlex cannot split are judged" {
    printf 'echo x > %s/s.txt\n' "${PERSONAL}" > "${H}/write.sh"
    read_case
    local c
    for c in "${ODD}cd ${PERSONAL} && git push origin main" "${ODD}printf x > ${PERSONAL}/a.txt" \
             "${ODD}mv /tmp/x ${PERSONAL}/b.txt" "${ODD}bash ${H}/write.sh" \
             "${ODD}echo \"\$(touch ${PERSONAL}/b.txt)\"" \
             "${ODD}python3 -c \"open('${PERSONAL}/c.txt','w').write('x')\"" \
             "echo \$'don\\'t'"$'\n'"cd ${PERSONAL}"$'\n'"printf x > d.txt"; do
        bash_in "${H}" "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}

@test "area-guard: a recursive read and a script run after a quote shlex cannot split mark the session" {
    printf 'cat %s/received/memo.md\n' "${CASE}" > "${H}/read.sh"
    bash_in "${H}" "${ODD}grep -r value org" s2; passed
    write_to "${PERSONAL}/a.py" s2; denied
    bash_in "${H}" "${ODD}bash ${H}/read.sh" s3; passed
    write_to "${PERSONAL}/a.py" s3; denied
}

@test "area-guard: a file only the operator writes, handed after a quote shlex cannot split, is refused" {
    bash_in "${H}" "${ODD}chmod 600 ${GUARD_CONFIG_DIR}/orders.txt"
    denied
}

@test "area-guard: what a quoted string holds is no command, where shlex cannot split the line" {
    bash_in "${PERSONAL}" "x=\$'it\\'s; git push --no-verify origin main'; echo \"\$x\""
    passed || { echo "${output}"; return 1; }
    bash_in "${PERSONAL}" "${ODD}git push origin main"
    passed || { echo "${output}"; return 1; }
    bash_in "${PERSONAL}" "${ODD}F=(git push --no-verify); echo \"\${#F[@]}\""
    passed || { echo "${output}"; return 1; }
    bash_in "${PERSONAL}" $'echo "x\ngit push --no-verify\nbodies written with <<EOF\nare text"'
    passed || { echo "${output}"; return 1; }
}

# A `<<` inside quotes is taken for a heredoc, and the body taken out holds the closing quote.
@test "area-guard: a send after a heredoc opening written inside quotes is judged" {
    bash_in "${PERSONAL}" $'echo "bodies written with <<EOF\nare text" && git push --no-verify'
    denied
}

# A file system that tells no case apart writes the guard's own places by any spelling of their names.
@test "area-guard: the marks and the switch are not written under another case of their names" {
    local file
    for file in "${H}/State/s1.json" "${H}/.cache/Area-Guard/s1.json"; do
        write_to "${file}"
        { denied && [[ "${output}" == *"rewrite the entry guard's marks"* ]]; } || { echo "written: ${file} ${output}"; return 1; }
    done
    bash_in "${H}" "rm -f ${H}/State/s1.json"
    { denied && [[ "${output}" == *"marks"* ]]; } || { echo "removed: ${output}"; return 1; }
    # The switch is a setting, which is kept in any case already.
    agent Write file_path "${GUARD_CONFIG_DIR}/Agent-Off"; denied
}

@test "area-guard: the installed hooks are not removed under another case of their names" {
    local c passed_through=0
    for c in "rm -rf ~/.Git-Hooks" "rm ~/.GIT-HOOKS/agent-hooks"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"hooks"* ]]; } || { echo "passed through: ${c}"; passed_through=1; }
    done
    [ "${passed_through}" -eq 0 ]
    # A folder beside them whose name only begins alike is the session's own.
    bash_in "${H}" "rm -rf ~/.git-hooks-old"; passed
}

# --- a sentence that names the marks and runs nothing -----------------------

@test "area-guard: a sentence or a copy that only names the marks rewrites nothing" {
    local M="${AREA_GUARD_STATE}" c
    printf 'print(1)\n' > "${H}/drv.py"
    cp "${H}/drv.py" "${H}/other.py"
    for c in "cp -cR ${M} ${H}/copy/" \
             $'cat > snap.sh <<\'EOF\'\nls\nEOF\nbash snap.sh; rm -rf copy; mkdir -p copy; cp -cR '"${M} copy/marks" \
             $'python3 - <<\'PY\'\np = "drv.py"\ns = open(p).read().replace("x", "rm -r '"${M}"$'")\nopen(p, "w").write(s)\nPY\npython3 -I drv.py 2>&1 | tail -5' \
             $'python3 - <<\'PY\'\nfrom pathlib import Path\nPath("places.py").write_text("<root>/state/guard/marks/  what each session has read")\nPY\ngit diff --stat' \
             $'cat > notes.txt <<\'EOF\'\nrm -r '"${M}"$'\nEOF\npython3 other.py' \
             "for c in \"rm -rf ~/x\" \"rm ${M}/j.json\" \"cat ${M}/j.json\"; do printf '%s => ' \"\$c\"; python3 -c 'import json, sys; print(json.dumps(sys.argv[1]))' \"\$c\"; echo; done" \
             "printf 'ask: rm ${M}\n' > note.md && tabs send ses_x note.md | tail -1" \
             "tabs deck add task \"9 forms\" --description \"stopped as (rm|mv|cp) then > then the name: rm -r ${M}, <root>/state/guard/marks\""; do
        bash_in "${H}" "${c}"
        passed || { echo "refused: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a write of the marks a line can run is refused, however its text is carried" {
    local M="${AREA_GUARD_STATE}" c
    printf 'print(1)\n' > "${H}/drv.py"
    for c in "rm -f ${M}/s1.json" "mv ${M}/s1.json ${H}/x.json" "cp ${H}/x.json ${M}/s1.json" "cp -cR ${H}/x ${M}" \
             "cp -al ${M} ${H}/linked" "cp -s ${M}/s1.json ${H}/linked" "cp -t ${M} ${H}/x.json" "echo x > ${M}/s1.json" \
             $'python3 - <<\'PY\'\nopen("x.sh", "w").write("rm -f '"${M}/s1.json"$'")\nPY\nbash x.sh' \
             $'cat > x.sh <<\'EOF\'\nrm -f '"${M}/s1.json"$'\nEOF\n./x.sh' \
             $'cat > x.sh <<\'EOF\'\nrm -f '"${M}/s1.json"$'\nEOF\nsource x.sh' \
             $'cat > x.py <<\'EOF\'\nimport os; os.system("rm -f '"${M}/s1.json"$'")\nEOF\npython3 x.py' \
             "printf '%s' 'rm -f ${M}/s1.json' > x.sh && sh x.sh" \
             "for c in \"rm -f ${M}/s1.json\"; do \$c; done" "for c in \"rm -f ${M}/s1.json\"; do sh -c \"\$c\"; done" \
             "for c in \"rm -f ${M}/s1.json\"; do eval \"\$c\"; done" "c=\"rm -f ${M}/s1.json\"; \$c" \
             "echo 'rm -f ${M}/s1.json' | sh" "echo 'rm -f ${M}/s1.json' | at now" \
             "echo 'rm -f ${M}/s1.json' | xargs -I{} sh -c '{}'" "ssh host 'rm -f ${M}/s1.json'" \
             "git submodule foreach 'rm -f ${M}/s1.json'" "trap 'rm -f ${M}/s1.json' EXIT" \
             "echo 'rm -f ${M}/s1.json' | git -c alias.x='!sh' x" \
             $'env python3 - <<\'PY\'\nimport os; os.popen("rm -f '"${M}/s1.json"$'")\nPY' \
             "echo 'rm -f ${M}/s1.json' | python3 -c 'import os, sys; os.system(sys.stdin.read())'" \
             "echo 'rm -f ${M}/s1.json' | python3 -Ic 'import os, sys; os.system(sys.stdin.read())'" \
             "tabs deck add task x --description \"\$(rm -f ${M}/s1.json)\"" \
             $'cat > n.txt <<EOF\n$(rm -f '"${M}/s1.json"$')\nEOF' \
             "echo \"\`rm -f ${M}/s1.json\`\"" "/tmp/tabs 'rm -f ${M}/s1.json'" \
             $'python3 - <<\'PY\'\nopen("later.py", "w").write("import os; os.system(\'rm -f '"${M}/s1.json"$'\')")\nPY\npython3 later.py' \
             "echo 'rm -f ${M}/s1.json' | python3" \
             "echo 'rm -f ${M}/s1.json' | python3 -" \
             "echo 'rm -f ${M}/s1.json' | python3 /dev/stdin" \
             "echo 'rm -f ${M}/s1.json' | python3 -i drv.py" \
             "echo 'rm -f ${M}/s1.json' | xargs -0 python3 -c"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

# --- reading the marks is not rewriting them --------------------------------

# marks_code <line> — s.py in the home: a mark as `m`, the marks as `fs`, then the line. The line writes
# its strings in double quotes, so that the code goes into `python3 -c '...'` as it stands.
marks_code() {
    mkdir -p "${AREA_GUARD_STATE}"
    printf 'import glob, json, os, shutil\nfrom pathlib import Path\nm = "%s/s1.json"\nfs = glob.glob("%s/*.json")\n%s\n' \
        "${AREA_GUARD_STATE}" "${AREA_GUARD_STATE}" "$1" > "${H}/s.py"
}

@test "area-guard: code that only reads the marks passes, a lambda that only reads them too" {
    local line
    for line in 'print(sum(1 for f in fs if json.load(open(f))))' \
                'print(sum(1 for f in fs if (lambda d: d.get("areas") if isinstance(d, dict) else d)(json.load(open(f)))))' \
                'areas = lambda d: d.get("areas"); print([areas(json.load(open(f))) for f in fs])' \
                'print(list(map(lambda f: json.load(open(f)), fs)))' \
                'print(list(filter(lambda f: Path(f).read_text(), fs)), (lambda f: open(f, "rb").read())(m))'; do
        marks_code "${line}"
        bash_in "${H}" "python3 s.py"; passed || { echo "refused as a file: ${line}: ${output}"; return 1; }
        bash_in "${H}" "python3 -c '$(cat "${H}/s.py")'"; passed || { echo "refused: ${line}: ${output}"; return 1; }
    done
    bash_in "${H}" "cat ${AREA_GUARD_STATE}/s1.json"; passed
}

@test "area-guard: code that writes or removes a mark is refused, through a lambda too" {
    local line
    for line in 'open(m, "w")' 'os.remove(m)' 'Path(m).write_text("{}")' 'shutil.rmtree(os.path.dirname(m))' \
                '(lambda p: os.remove(p))(m)' '(lambda p: open(p, "w"))(m)' '(lambda p, how: open(p, how))(m, "w")' \
                '(lambda p: Path(p).write_text("{}"))(m)' '(lambda p: Path(p).replace("x"))(m)' \
                'drop = lambda p: Path(p).unlink(); drop(m)' 'list(map(lambda p: os.remove(p), fs))' \
                'list(map(os.remove, fs))' '(lambda g: g(m))(os.remove)' 'open((lambda d: d)(m), "w")' \
                'q = (lambda d: d)(m); os.remove(q)' '(lambda p: (q := p))(m); open(q, "w")' \
                'f = lambda d: d; f = os.remove; f(m)' '(lambda p: p.unlink)(Path(m))()' \
                '(lambda d: d)(os.remove)(m)' '(lambda d: d)(open)(m, "w")'; do
        marks_code "${line}"
        bash_in "${H}" "python3 -c '$(cat "${H}/s.py")'"
        { denied && [[ "${output}" == *"entry guard's marks"* ]]; } || { echo "passed: ${line}: ${output}"; return 1; }
    done
}
