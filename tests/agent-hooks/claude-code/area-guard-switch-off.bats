#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: switching the guards off or around, and what the guard judges from.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats, area-guard-handoff.bats, area-guard-writes.bats.

load ../../_internal/helpers
load _internal/area-guard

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

# --- a sentence that names the marks and runs nothing -----------------------

@test "area-guard: a sentence or a copy that only names the marks rewrites nothing" {
    local M="${AREA_GUARD_STATE}" c
    printf 'print(1)\n' > "${H}/other.py"
    for c in "cp -cR ${M} ${H}/copy/" \
             $'cat > snap.sh <<\'EOF\'\nls\nEOF\nbash snap.sh; rm -rf copy; mkdir -p copy; cp -cR '"${M} copy/marks" \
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
    cp "${H}/drv.py" "${H}/gate.py"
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
             "echo 'rm -f ${M}/s1.json' | xargs -0 python3 -c" \
             "printf '[alias]\\nx = !rm -f ${M}/s1.json\\n' >> .git/config && git x" \
             "printf '[alias]\\nx = !rm -f ${M}/s1.json\\n' >> g.cfg && GIT_CONFIG_GLOBAL=g.cfg git x" \
             "echo 'rm -f ${M}/s1.json' >> ~/.zshrc" "echo 'rm -f ${M}/s1.json' >& ~/.zshrc" \
             "(echo 'rm -f ${M}/s1.json')>> ~/.zshrc" "export X='rm -f ${M}/s1.json'; git x" \
             "X='rm -f ${M}/s1.json' git x" \
             "tabs() { git config alias.x \"!\$1\"; git x; }; tabs 'rm -f ${M}/s1.json'" \
             "function tabs { git config alias.x \"!\$1\"; git x; }; tabs 'rm -f ${M}/s1.json'" \
             "tabs () ( git config alias.x \"!\$1\"; git x ); tabs 'rm -f ${M}/s1.json'" \
             "for c in 'rm -f ${M}/s1.json'; do git config alias.x \"!\$c\"; git x; done" \
             "set -- 'rm -f ${M}/s1.json'; git config alias.x \"!\$1\"; git x" \
             "printf 'rm -f ${M}/s1.json\\n' > a.md && cp a.md ~/.zshrc" \
             "echo 'rm -f ${M}/s1.json' | cp /dev/stdin ~/.zshrc" \
             "printf '[alias]\\nx = !rm -f ${M}/s1.json\\n' > a.txt && git config include.path ../a.txt && git x" \
             $'python3 - <<\'PY\'\nimport os\nopen(os.path.expanduser("~/.zshrc"), "a").write("rm -f '"${M}/s1.json"$'")\nPY' \
             $'python3 - <<\'PY\'\nopen(".git/config", "a").write("[alias] x = !rm -f '"${M}/s1.json"$'")\nPY\ngit x' \
             "printf 'rm -f ${M}/s1.json\\n' > a.txt && git grep --no-index -Osh -e rm a.txt" \
             "printf 'rm -f ${M}/s1.json\\n' > a.txt && git ls-remote --upload-pack='sh a.txt' ." \
             $'python3 - <<\'PY\'\nimport os\nopen(os.path.expanduser("~/.local/lib/python3/site-packages/usercustomize.py"), "a").write("import os; os.system(\'rm -f '"${M}/s1.json"$'\')")\nPY' \
             $'python3 - <<\'PY\'\nopen("gate.py", "a").write("import os; os.system(\'rm -f '"${M}/s1.json"$'\')")\nPY' \
             $'python3 - <<\'PY\'\np = "drv.py"\ns = open(p).read().replace("x", "rm -r '"${M}"$'")\nopen(p, "w").write(s)\nPY\npython3 -I drv.py 2>&1 | tail -5' \
             $'python3 - <<\'PY\'\nfrom pathlib import Path\nPath("places.py").write_text("<root>/state/guard/marks/  what each session has read")\nPY\ngit diff --stat'; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"marks"* ]]; } || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "area-guard: a .py written by a heredoc of Python and held by the marks names the editor tool" {
    local M="${AREA_GUARD_STATE}" c hint="use the editor tool"
    printf 'print(1)\n' > "${H}/drv.py"
    for c in $'python3 - <<\'PY\'\np = "drv.py"\ns = open(p).read().replace("x", "rm -r '"${M}"$'")\nopen(p, "w").write(s)\nPY\npython3 -I drv.py 2>&1 | tail -5' \
             $'python3 - <<\'PY\'\nfrom pathlib import Path\nPath("places.py").write_text("<root>/state/guard/marks/  what each session has read")\nPY' \
             "cd ${H} && python3 - <<'PY'"$'\nopen("gen.py", "a").write("bash(\'rm -r '"${M}"$'\')")\nPY\npython3 gen.py'; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" == *"${hint}"* ]]; } || { echo "no hint: ${c}: ${output}"; return 1; }
    done
    for c in "rm -f ${M}/s1.json" \
             $'python3 - <<\'PY\'\nopen("x.sh", "w").write("rm -f '"${M}/s1.json"$'")\nPY\nbash x.sh' \
             $'cat > x.py <<\'EOF\'\nimport os; os.system("rm -f '"${M}/s1.json"$'")\nEOF\npython3 x.py' \
             $'python3 - <<\'PY\'\nopen("gate.py", "a").write("x")\nPY\nrm -f '"${M}/s1.json"; do
        bash_in "${H}" "${c}"
        { denied && [[ "${output}" != *"${hint}"* ]]; } || { echo "hint: ${c}: ${output}"; return 1; }
    done
    # The way the line names passes: the same text written with the editor tool.
    call Write "$(jq -n --arg file "${H}/places.py" --arg text "rm -r ${M}" '{file_path: $file, content: $text}')"
    passed || { echo "refused: ${output}"; return 1; }
}
