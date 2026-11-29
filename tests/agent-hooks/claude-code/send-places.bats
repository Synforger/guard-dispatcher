#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — where a git or gh send runs from when the command spells
# the folder with a variable: one set to a literal earlier in the command (or in the session's
# environment) is written out, and one only known as the command runs is refused with a reason.
#
# A throwaway HOME holds an agent's own repository (exempt, with a remote: a send from it is
# judged as going around the hooks), a tool's repository the hooks reach, and one whose own
# core.hooksPath switches them off.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/agents/me"
    TOOL="${H}/repos/tool"
    HUSKY="${H}/repos/husky"
    for r in "${AGENT}" "${TOOL}" "${HUSKY}"; do
        mkdir -p "${r}"
        git init -q "${r}"
        git -C "${r}" remote add origin "git@github.com:o/$(basename "${r}").git"
    done
    git -C "${AGENT}" config guard.scope exempt
    git -C "${HUSKY}" config core.hooksPath .husky
    mkdir -p "${H}/org"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER
    mkdir -p "${GUARD_CONFIG_DIR}" "${H}/hooks"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    for r in me tool husky; do seed_visibility "o/${r}" private; done
}

# bash_in <cwd> <command> — run the hook on one Bash call made from <cwd>.
bash_in() {
    local event
    event="$(jq -n --arg c "$2" --arg d "$1" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
unread() { denied && [[ "${output}" == *"sends from a folder only known as it runs"* ]]; }

@test "send places: a send from the agent's own repository is still judged as going around the hooks" {
    bash_in "${AGENT}" "git commit -m x"
    denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
}

@test "send places: a folder set to a literal earlier in the command is where the send runs" {
    bash_in "${AGENT}" "W=${TOOL}; cd \$W && git commit -m x"; passed
    bash_in "${AGENT}" "W=${TOOL}; git -C \"\$W\" commit -m x"; passed
    bash_in "${AGENT}" "export W=${TOOL} && git -C \${W} push origin HEAD"; passed
    bash_in "${AGENT}" "R=${H}/repos; cd \$R/tool && git commit -m x"; passed
}

@test "send places: a folder of the session's environment is written out" {
    bash_in "${AGENT}" "cd \$HOME/repos/tool && git commit -m x"; passed
}

@test "send places: a variable set to a folder whose hooks are off still lands there, and is refused" {
    bash_in "${TOOL}" "W=${HUSKY}; cd \$W && git commit -m x"
    denied
    [[ "${output}" == *"overrides core.hooksPath"* ]]
}

@test "send places: a folder only known as the command runs is refused with how to write it" {
    bash_in "${TOOL}" "cd \$ELSEWHERE && git commit -m x"; unread
    [[ "${output}" == *"(\$ELSEWHERE)"* ]]
    bash_in "${TOOL}" "git -C \"\$(git rev-parse --show-toplevel)\" commit -m x"; unread
    bash_in "${TOOL}" "W=\$(pwd); cd \$W && git push"; unread
    bash_in "${TOOL}" "cd \$ELSEWHERE && cd sub && gh pr create --title t --body b"; unread
    bash_in "${TOOL}" "bash -c 'cd \$ELSEWHERE && git commit -m x'"; unread
}

@test "send places: the place comes back once the command goes to a folder written out" {
    bash_in "${TOOL}" "cd \$ELSEWHERE && cd ${TOOL} && git commit -m x"; passed
    bash_in "${TOOL}" "(cd \$ELSEWHERE && make); git commit -m x"; passed
    bash_in "${TOOL}" "pushd \$ELSEWHERE && popd && git commit -m x"; passed
    bash_in "${TOOL}" "cd \$ELSEWHERE && ls && cat notes.md"; passed
}

@test "send places: a wrapper's option that takes a value hides no send, and env -C runs it in that folder" {
    # From the tool's repository a commit passes; each send below stands in the agent's own one.
    for command in "env -u HOME git -C ${AGENT} commit -m x" "sudo -u me git -C ${AGENT} commit -m x" \
                   "nice -n 10 git -C ${AGENT} commit -m x" "env -C ${AGENT} git commit -m x" \
                   "env --chdir=${AGENT} git commit -m x" "env -S 'git -C ${AGENT} commit -m x'" \
                   "xargs -I {} git -C ${AGENT} commit -m x"; do
        bash_in "${TOOL}" "${command}"
        denied || { echo "not judged: ${command}"; return 1; }
    done
    # env -C moves only the command it runs: the line stands where it stood after it.
    bash_in "${AGENT}" "env -C ${TOOL} true; cd ${TOOL} && git commit -m x"; passed
    bash_in "${TOOL}" "env -C ${AGENT} true; git commit -m x"; passed
}

# --- code written into the command is not a command line ---------------------------------------

# A python (or node) heredoc that rewrites a test script holds shell lines as strings. A quote it
# leaves open for the shell (`\'` in a single-quoted python string) turned the whole body into words
# split on spaces, and the ` && git commit` in the string was read as a send from `$WORK`.
EDIT_STRINGS=$'python3 - <<\'PY\'\ns = open("t.sh").read()\ns = s.replace("A", \'it\\\'s \' + \'x && cd "${WORK}/repo" && git commit -m z\')\nPY'

@test "send places: shell lines held in a python heredoc's strings are no send" {
    bash_in "${TOOL}" "${EDIT_STRINGS}"; passed
    bash_in "${TOOL}" $'node - <<\'JS\'\nconst s = \'it\\\'s \' + \'x && cd $WORK && git push\';\nJS'; passed
    bash_in "${TOOL}" $'python3 - <<\'PY\'\nt = """\ncd $WORK\ngit commit -m x\n"""\nPY'; passed
}

@test "send places: a send written around such a heredoc still stops" {
    bash_in "${TOOL}" "${EDIT_STRINGS}"$'\ncd $ELSEWHERE && git commit -m x'; unread
    bash_in "${TOOL}" $'cd $ELSEWHERE && python3 - <<\'PY\'\nprint(1)\nPY\ngit commit -m x'; unread
    bash_in "${TOOL}" $'python3 - <<\'PY\' && cd $ELSEWHERE && git commit -m x\nprint(1)\nPY'; unread
    bash_in "${TOOL}" "python3 -c 'print(1)' && cd \$ELSEWHERE && git push"; unread
}

@test "send places: a shell fed a heredoc sends from where its lines say, as a line of the command does" {
    bash_in "${TOOL}" $'bash <<\'SH\'\ncd $ELSEWHERE\ngit commit -m x\nSH'; unread
    bash_in "${TOOL}" $'sh <<\'SH\'\ngit -C "$(pwd)" push\nSH'; unread
    bash_in "${TOOL}" $'zsh -e <<SH\nsleep 1\ncd $ELSEWHERE && gh pr create --title t --body b\nSH'; unread
    bash_in "${TOOL}" $'cd $ELSEWHERE && bash <<\'SH\'\ngit commit -m x\nSH'; unread
    bash_in "${TOOL}" $'bash <<\'SH\'\ncd '"${AGENT}"$'\ngit commit -m x\nSH'; denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
    bash_in "${TOOL}" $'bash <<\'SH\'\ncd '"${HUSKY}"$'\ngit commit -m x\nSH'; denied
    [[ "${output}" == *"overrides core.hooksPath"* ]]
}

@test "send places: a shell heredoc that sends nothing, or one written out, passes" {
    bash_in "${TOOL}" $'bash <<\'SH\'\ncd $ELSEWHERE\nls\nSH'; passed
    bash_in "${TOOL}" $'bash <<\'SH\'\ncd '"${TOOL}"$'\ngit commit -m x\nSH'; passed
    bash_in "${TOOL}" $'bash -e <<\'SH\' && git commit -m y\nls\nSH'; passed
    bash_in "${TOOL}" $'cat <<\'NOTE\'\ncd $ELSEWHERE\ngit commit -m x\nNOTE'; passed
    bash_in "${TOOL}" $'bash <<\'SH\'\ncd $ELSEWHERE\nSH\ngit commit -m x'; passed
}

@test "send places: a substitution in a heredoc the shell fills in runs before the program it feeds, and is read" {
    bash_in "${TOOL}" $'node <<JS\nconsole.log("$(cd $ELSEWHERE && git commit -m x)")\nJS'; unread
    bash_in "${TOOL}" $'python3 <<PY\nprint("`cd $ELSEWHERE && git push`")\nPY'; unread
    bash_in "${TOOL}" $'node <<\'JS\'\nconsole.log("$(cd $ELSEWHERE && git commit -m x)")\nJS'; passed
}

# --- a value the command line gives a script it runs ---------------------------------------------

# pick.sh sends from the folder DEST names, else from one only known as it runs.
pick_script() {
    printf '%s\n' "${1:-}" \
        'if [ -n "${DEST:-}" ]; then' '    D="$DEST"' \
        'elif [ -n "$OTHER" ] && true; then' '    D="$OTHER/x"' \
        'else' '    D="$(mktemp -d)"' 'fi' \
        'cd "$D" && git commit -m x' > "${TOOL}/pick.sh"
}

@test "send places: a value the command line gives a script picks the branch its if tests, and the folder it names" {
    pick_script
    bash_in "${TOOL}" "DEST=${TOOL} bash pick.sh"; passed
    bash_in "${TOOL}" "DEST=${AGENT} bash pick.sh"; denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
}

@test "send places: without a value written out, or with a script that may change it, every branch is read" {
    pick_script
    bash_in "${TOOL}" "bash pick.sh"; unread
    bash_in "${TOOL}" "DEST= bash pick.sh"; unread
    bash_in "${TOOL}" "DEST=\$ELSEWHERE bash pick.sh"; unread
    bash_in "${TOOL}" "DEST='${TOOL} x' bash pick.sh"; unread
    local line
    for line in "BASH_ENV=/dev/null DEST=${TOOL} bash pick.sh" "export BASH_ENV=/dev/null; DEST=${TOOL} bash pick.sh" \
                "B=/dev/null; BASH_ENV=\$B; export BASH_ENV; DEST=${TOOL} bash pick.sh" \
                "declare -x BASH_ENV=/dev/null; DEST=${TOOL} bash pick.sh" \
                "export BASH_ENV=/dev/null && DEST=${TOOL} bash pick.sh" "export ENV=/dev/null; DEST=${TOOL} sh pick.sh"; do
        bash_in "${TOOL}" "${line}"
        unread || { echo "not read whole: ${line}"; return 1; }
    done
    local change
    for change in 'DEST=/tmp' 'unset DEST' 'read -r DEST' ': "${DEST:=/tmp}"' 'source ./env.sh' 'export DEST=/tmp' \
                  '(( DEST = 1 ))' 'declare -n R=DEST' 'trap "DEST=/tmp" EXIT' 'DEST[0]=/tmp' 'test() { true; }' \
                  'alias test=true' 'wait -p DEST' 'exec env -u DEST bash "$0"' 'builtin source ./env.sh' \
                  'command unset DEST' 'builtin eval true'; do
        pick_script "${change}"
        bash_in "${TOOL}" "DEST=${TOOL} bash pick.sh"
        unread || { echo "not read whole after: ${change}"; return 1; }
    done
}

@test "send places: an if that tests more than the given value is read whole, and its condition is always read" {
    printf '%s\n' 'if [ -n "${DEST:-}" ] && true; then' '    D="$DEST"' 'else' '    D="$(mktemp -d)"' 'fi' \
        'cd "$D" && git commit -m x' > "${TOOL}/more.sh"
    bash_in "${TOOL}" "DEST=${TOOL} bash more.sh"; unread
    printf '%s\n' 'if git -C "$DEST" commit -m x; then :; fi' > "${TOOL}/cond.sh"
    bash_in "${TOOL}" "DEST=${AGENT} bash cond.sh"; denied
    printf '%s\n' 'if [ -z "${DEST:-}" ]; then' '    cd "$(mktemp -d)" && git commit -m x' 'fi' \
        'git -C "$DEST" commit -m y' > "${TOOL}/skip.sh"
    bash_in "${TOOL}" "DEST=${TOOL} bash skip.sh"; passed
    bash_in "${TOOL}" "DEST=${AGENT} bash skip.sh"; denied
    [[ "${output}" == *"guard.scope = exempt"* ]]
}

@test "send places: a commit in a folder mktemp -d makes is judged where that folder lies" {
    export TMPDIR="${H}/tmp"
    local c
    for c in 'T="$(mktemp -d)"; REPO="${T}/repos/tool"; git init -q "${REPO}"; git -C "${REPO}" commit -q --allow-empty -m base' \
             'T=$(mktemp -d); cd "$T" && git init -q && git commit -q --allow-empty -m x' \
             'T=$(mktemp -d -t guard); git -C "$T/r" commit -m x' \
             'T=`mktemp -d`; git -C "$T" commit -m x'; do
        bash_in "${TOOL}" "${c}"
        passed || { echo "held: ${c}: ${output}"; return 1; }
    done
}

@test "send places: a push from a folder mktemp makes, and a commit in a file it makes, stay unknown until they run" {
    export TMPDIR="${H}/tmp"
    local c
    for c in 'T=$(mktemp -d); git -C "$T" push origin main' 'T=$(mktemp -d); cd $T; git push' \
             'T=$(mktemp); git -C "$T" commit -m x' 'echo "T=$(mktemp -d)"; git -C "$T" commit -m x'; do
        bash_in "${TOOL}" "${c}"
        unread || { echo "not refused as unknown: ${c}: ${output}"; return 1; }
    done
}

@test "send places: what a command commits, configures and pushes inside repositories it makes in a mktemp folder is let be" {
    export TMPDIR="${H}/tmp"
    local c
    for c in 'T="$(mktemp -d)"; A="${T}/agent"; git -C "${A}/projects/p" init -q; git -C "${A}/projects/p" config --local guard.scope corpus' \
             'T="$(mktemp -d)"; ln -s /usr/share "${T}/agent-tooling"; git init -q "${T}/r"; git -C "${T}/r" config core.hooksPath /dev/null' \
             'WORK="$(cd -P "$(mktemp -d)" && pwd)"; git init -q "${WORK}/repo"; git -C "${WORK}/repo" -c user.name=t commit -q --allow-empty -m x' \
             'W=$(cd $(mktemp -d) && pwd -P); git init -q $W/r; cd $W/r && git commit -m x' \
             'WORK="$(mktemp -d)"; export GIT_CONFIG_GLOBAL="${WORK}/gitconfig" GIT_CONFIG_NOSYSTEM=1; git init -q "${WORK}/repo"; git -C "${WORK}/repo" commit -q -m x' \
             'W="$(cd -P "$(mktemp -d)" && pwd)"
export GIT_CONFIG_GLOBAL="${W}/gitconfig" GIT_CONFIG_NOSYSTEM=1
: > "${GIT_CONFIG_GLOBAL}"
git init -q --bare "${W}/origin.git"
git init -q "${W}/repo"
cd "${W}/repo" || exit 2
git -c user.name=t commit -q --allow-empty -m "old main"
git remote add origin "${W}/origin.git"
git push -q origin main
git clone -q -b main "${W}/origin.git" "${W}/elsewhere"
git -C "${W}/elsewhere" -c user.name=t commit -q --allow-empty -m "the merge"
git -C "${W}/elsewhere" push -q -f origin main' \
             'T=$(mktemp -d); git init -q --bare "$T/o.git"; git init -q "$T/r"; git -C "$T/r" push "$T/o.git" main' \
             'T=$(mktemp -d); export GUARD_CONFIG_DIR="$T/c" GUARD_CORPUS_CACHE="$T/cache"; git init -q "$T/r"; git -C "$T/r" commit -q -m x'; do
        bash_in "${TOOL}" "${c}"
        passed || { echo "held: ${c}: ${output}"; return 1; }
    done
}

@test "send places: what reaches past the repositories a command makes in a mktemp folder is held" {
    export TMPDIR="${H}/tmp"
    # T holds a repository the command made (r) and a bare one it made (o.git).
    local made='T="$(mktemp -d)"; git init -q "$T/r"; git init -q --bare "$T/o.git"; '
    local own='git -C "$T/r" config core.hooksPath /dev/null'
    local global='export GIT_CONFIG_GLOBAL="$T/g"; '
    local c
    for c in \
        'git -C "$T/r" push https://github.com/o/tool main' \
        'git -C "$T/r" push origin main' \
        'git -C "$T/r" remote add origin https://github.com/o/tool; git -C "$T/r" push origin main' \
        "git -C ${TOOL} config core.hooksPath /dev/null" \
        "cd ${TOOL} && git config guard.scope exempt" \
        "${global}git -C ${TOOL} commit -m x" \
        "${global}git -C ${TOOL} push origin main" \
        "${global}git -C \"\$T/r\" commit -m x; gh pr create --title t --body b" \
        "export GUARD_OFF=1; git -C \"\$T/r\" commit -m x" \
        "HUSKY=0 git -C \"\$T/r\" push \"\$T/o.git\" main" \
        'git -C /tmp/mktemp.XXXXXX config core.hooksPath x' \
        "git -C ${TOOL} worktree add \"\$T/w\"; git -C \"\$T/w\" config core.hooksPath /dev/null" \
        "ln -s ${TOOL} \"\$T/l\"; git -C \"\$T/l\" config core.hooksPath /dev/null" \
        "ln -s ${TOOL} \"\$T/l\"; git init -q \"\$T/l\"; ${global}git -C \"\$T/l\" commit -m x" \
        "ln -sf ${TOOL}/.git/config \"\$T/r/.git/config\"; ${own}" \
        "bash -c 'ln -s ${TOOL} /x'; mv ${TOOL} \"\$T/r\"; ${own}" \
        "cd \"\$T/r\" && ln -s ${TOOL}/.git; ${own}" \
        'git -C "$T/r" config --global core.hooksPath /dev/null' \
        'git -C "$T/r" config --glob core.hooksPath /dev/null' \
        'git -C "$T/r" config --file "$T/f" core.hooksPath /dev/null' \
        "git -C \"\$T/r\" --git-dir ${TOOL}/.git config core.hooksPath /dev/null" \
        "export GIT_DIR=${TOOL}/.git; ${own}" \
        "GIT_CONFIG=${TOOL}/.git/config ${own}" \
        "git clone -q ${TOOL} \"\$T/c\"; git -C \"\$T/c\" config core.hooksPath /dev/null" \
        "git clone -q ${TOOL} \"\$T/c\"; git -C \"\$T/c\" push origin main" \
        "git -C \"\$T/r\" config url.git@github.com:o/.insteadOf \"\$T/\"; git -C \"\$T/r\" push \"\$T/o.git\" main" \
        'git -C "$T/r" push --recurse-submodules=on-demand "$T/o.git" main' \
        'git -C "$T/r" push --no-verify "$T/o.git" main' \
        "${own}; git -C ${TOOL} config core.hooksPath /dev/null" \
        "export GUARD_CONFIG_DIR=\"\$T/c\"; git -C ${TOOL} commit -m x" \
        "export GUARD_CONFIG_DIR=\"\$T/c\"; GH_GUARD_SKIP=1 git -C \"\$T/r\" commit -m x" \
        "cd \"\$T/r/nothing-there\"; git config core.hooksPath /dev/null" \
        "cd \"\$T/r/nothing-there\"; ${global}git commit -m x"; do
        bash_in "${TOOL}" "${made}${c}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "send places: a for over folders inside a fresh one names such a folder, and over anything else it does not" {
    export TMPDIR="${H}/tmp"
    local made='W="$(mktemp -d)"; A="${W}/a"; B="${W}/b"; ' c
    for c in 'for repo in "${A}" "${B}"; do git init -q "${repo}"; git -C "${repo}" commit -q --allow-empty -m x; done' \
             'for repo in "${A}" "${B}"; do git init -q "${repo}"; git -C "${repo}" config core.hooksPath /dev/null; done'; do
        bash_in "${TOOL}" "${made}${c}"
        passed || { echo "held: ${c}: ${output}"; return 1; }
    done
    for c in "for repo in \"\${A}\" ${TOOL}; do git init -q \"\${repo}\"; git -C \"\${repo}\" config core.hooksPath /dev/null; done" \
             "for repo in \"\${A}\" \"\${ELSEWHERE}\"; do git init -q \"\${repo}\"; git -C \"\${repo}\" commit -m x; done" \
             'for repo in "${W}"/*; do git -C "${repo}" commit -m x; done' \
             'for repo in a b; do git -C "${repo}" commit -m x; done' \
             "ln -s ${TOOL} \"\${A}\"; for repo in \"\${A}\"; do git init -q \"\${repo}\"; git -C \"\${repo}\" config core.hooksPath x; done" \
             "for repo in \"\${A}\"; do git init -q \"\${repo}\"; done; for repo in ${TOOL}; do git -C \"\${repo}\" config core.hooksPath x; done" \
             "for repo in \"\${A}\"; do git init -q \"\${repo}\"; done; repo=${TOOL}; git -C \"\${repo}\" config core.hooksPath x" \
             'for repo in "${A}" "${B}"; do git -C "${repo}" config core.hooksPath x; done'; do
        bash_in "${TOOL}" "${made}${c}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "send places: what follows a process substitution is its command's words, and no command of its own" {
    printf 'cd "$ELSEWHERE" && git commit -m x\n' > "${H}/sends.sh"
    local c
    for c in "diff <(cat notes.md) ${H}/sends.sh" "tee >(cat) ${H}/sends.sh < notes.md" \
             "diff <(cd ${H}/repos; (ls)) <(ls) ${H}/sends.sh && git commit -m x"; do
        bash_in "${TOOL}" "${c}"
        passed || { echo "held: ${c}: ${output}"; return 1; }
    done
    # a script after a substitution is an argument: what it holds is not judged as run
    printf 'git -c core.hooksPath=/dev/null commit -m x\n' > "${H}/off.sh"
    bash_in "${TOOL}" "diff <(cat notes.md) ${H}/off.sh"; passed
    bash_in "${TOOL}" "diff <(cat notes.md) notes.md; bash ${H}/off.sh"; denied
    bash_in "${TOOL}" "diff <(cat notes.md) notes.md && bash ${H}/sends.sh"; unread
    bash_in "${TOOL}" "diff <(cd \$ELSEWHERE && git commit -m x) notes.md"; unread
    bash_in "${TOOL}" "diff <(cd ${HUSKY}) notes.md; git commit -F <(echo m) --no-verify"
    denied || { echo "a skip flag after a substitution passed: ${output}"; return 1; }
    bash_in "${TOOL}" "(cd ${HUSKY}; cat <(ls) x; git commit -m x)"
    denied || { echo "the folder was lost across a substitution: ${output}"; return 1; }
}

@test "send places: a repository named elsewhere by the line that runs a script is not one the script made" {
    printf 'T="$(mktemp -d)"; git init -q "$T/r"; git -C "$T/r" config core.hooksPath /dev/null\n' > "${H}/setup.sh"
    export TMPDIR="${H}/tmp"
    local c
    bash_in "${TOOL}" "bash ${H}/setup.sh"; passed
    for c in "export GIT_DIR=${TOOL}/.git; bash ${H}/setup.sh" "GIT_DIR=${TOOL}/.git bash ${H}/setup.sh" \
             "export GIT_DIR=${TOOL}/.git; bash < ${H}/setup.sh" "env GIT_COMMON_DIR=${TOOL}/.git sh ${H}/setup.sh"; do
        bash_in "${TOOL}" "${c}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "send places: a script fed on standard input that links or moves something is read, and so is what follows it" {
    printf 'T="$(mktemp -d)"; ln -s %s "$T/l"\n' "${TOOL}" > "${H}/links.sh"
    printf 'mv %s/nothing %s/nothing-else\n' "${H}" "${H}" > "${H}/moves.sh"
    export TMPDIR="${H}/tmp"
    bash_in "${TOOL}" "bash < ${H}/links.sh"; passed
    bash_in "${TOOL}" "bash < ${H}/links.sh; git -C ${TOOL} config core.hooksPath /dev/null"
    denied || { echo "not refused: ${status} ${output}"; return 1; }
    bash_in "${TOOL}" "sh < ${H}/moves.sh; git commit --no-verify -m x"
    denied || { echo "not refused: ${status} ${output}"; return 1; }
}

# denied_all <head> <command>... — every command, written after <head>, is refused from the tool's repository.
denied_all() {
    local head="$1" c
    shift
    for c in "$@"; do
        bash_in "${TOOL}" "${head}${c}"
        denied || { echo "not refused: ${c}: ${status} ${output}"; return 1; }
    done
}

@test "send places: a bracket a line quotes is a character, not the shell's own" {
    denied_all "" \
        "if ( echo '<(' ) then git commit --no-verify -m x; fi" \
        'if ( : "<(" ) then git commit --no-verify -m x; fi' \
        'if ( : \<\( ) then git commit --no-verify -m x; fi' \
        'while ( echo ">(" ) do git commit --no-verify -m x; break; done' \
        "if ( echo '<(' ) then gh auth login; fi"
    export TMPDIR="${H}/tmp"
    denied_all 'T="$(mktemp -d)"; git init -q "$T/r"; ' \
        "( cd \"\$T/r\"; echo '<(' ); git config core.hooksPath /dev/null" \
        '( cd "$T/r"; diff <(echo "(a") <(echo "(b") ); git config core.hooksPath /dev/null'
}

@test "send places: a repository the command made counts only where the shell certainly stands in it or names it" {
    export TMPDIR="${H}/tmp"
    local own='git -C "$T/r" config core.hooksPath /dev/null' here='git config core.hooksPath /dev/null'
    denied_all 'T="$(mktemp -d)"; git init -q "$T/r"; ' \
        "false && cd \"\$T/r\"; ${here}" \
        "if false; then cd \"\$T/r\"; fi; ${here}" \
        "while false; do cd \"\$T/r\"; done; ${here}" \
        "cd \"\$T/r\" | true; ${here}" \
        "cd \"\$T/r\" & wait; ${here}" \
        "f() { cd \"\$T/r\"; }; ${here}" \
        "g() { cd ${TOOL}; }; cd \"\$T/r\"; g; ${here}" \
        "(cd \"\$T/r\"); ${here}" \
        "cd \"\$T/r\" && true; ${here}" \
        "cd \"\$T/r\" || true; ${here}" \
        "cd \"\$T/r\"; cd -; ${here}" \
        "cd \"\$T/r\"; eval 'cd ${TOOL}'; ${here}" \
        "rm -rf \"\$T/r\"; cd \"\$T/r\"; ${here}" \
        "chmod 000 \"\$T/r\"; cd \"\$T/r\"; ${here}" \
        "git -C \"\" config core.hooksPath /dev/null" \
        "false && R=\"\$T/r\"; git -C \"\$R\" config core.hooksPath /dev/null" \
        "R=\"\$T/r\" true; git -C \"\$R\" config core.hooksPath /dev/null" \
        "read -r T <<< ${H}/repos; ${own}" \
        "printf -v T %s ${H}/repos; ${own}" \
        "eval T=${H}/repos; ${own}" \
        "for T in ${H}/repos; do :; done; ${own}" \
        "f() { T=${H}/repos; }; f; ${own}" \
        "read -r GIT_DIR <<< ${TOOL}/.git; export GIT_DIR; ${own}" \
        ': "${GIT_DIR:='"${TOOL}"'/x}"; export GIT_DIR; '"${own}" \
        "set -a; . ${H}/git.env; ${own}" \
        "export \$(cat ${H}/git.env); ${own}" \
        "rm -rf \"\$T/r/.git\"; echo \"gitdir: ${TOOL}/.git\" > \"\$T/r/.git\"; ${own}" \
        "rm -rf \"\$T/r\"; cp -R ${H}/links/r \"\$T/r\"; ${own}" \
        "rm -rf \"\$T/r\"; tar -xf ${H}/links.tar -C \"\$T\"; ${own}" \
        "python3 -c \"import os; os.symlink('${TOOL}', '\$T/l')\"; ${own}" \
        "ln -s ${TOOL} \"\$T/r/origin\"; ${own}" \
        "printf 'x' > \"\$T/r/\"\$'\\x2e'git/config; ${own}" \
        "x=-rf; rm \$x \"\$T/r\"; ${own}" \
        "printf 'rm -rf \"\$1\"\\n' > \"\$T/s.sh\"; bash \"\$T/s.sh\" \"\$T/r\"; ${own}" \
        "printf 'x\\n' > \"\$T/a\"; cp \"\$T/a\" \"\$T/b.sh\"; bash \"\$T/b.sh\"; ${own}" \
        "git -C ${H}/tmp/mktemp.XXXXXX/q config core.hooksPath /dev/null"
    denied_all "" \
        "T=\"\$(mktemp -d)\"; : > \"\$T/r\"; git init -q \"\$T/r\"; cd \"\$T/r\"; ${here}" \
        "T=\"\$(mktemp -d /nonexistent/XXXXXX)\"; git init -q \"\$T/r\"; cd \"\$T/r\"; ${here}" \
        "false && T=\"\$(mktemp -d)\"; git init -q \"\$T/r\"; cd \"\$T/r\"; ${here}" \
        "f() { T=\"\$(mktemp -d)\"; }; git init -q \"\$T/r\"; cd \"\$T/r\"; ${here}" \
        "W=\"\$(mktemp -d)\"; for repo in \"\$W/a\"; do git init -q \"\$repo\"; read -r repo < ${H}/list.txt; git -C \"\$repo\" config core.hooksPath /dev/null; done"
}

@test "send places: a push or a commit among made repositories is held where the line sets what git reads" {
    export TMPDIR="${H}/tmp"
    local push='git -C "$T/r" push -q "$T/o.git" main' origin='git -C "$T/r" remote add origin "$T/o.git"; '
    denied_all 'T="$(mktemp -d)"; git init -q "$T/r"; git init -q --bare "$T/o.git"; ' \
        "export GIT_CONFIG_GLOBAL=${H}/evil; ${push}" \
        "export GIT_CONFIG_SYSTEM=${H}/evil; ${push}" \
        "export HOME=${H}/evil; ${push}" \
        "export XDG_CONFIG_HOME=${H}/evil; ${push}" \
        "export GIT_CONFIG_GLOBAL=\"\$T/g\"; printf '[url \"x\"]\\n' > \"\$T/g\"; ${push}" \
        "printf '[url \"x\"]\\n' >> ${H}/.gitconfig; ${push}" \
        "git -C \"\$T/r\" -c url.x.insteadO\"\"f=\"\$T/\" push -q \"\$T/o.git\" main" \
        "git -C \"\$T/r\" config inc''lude.path ${H}/evil; ${push}" \
        "git -C \"\$T/r\" config remote.origin.u''rl https://example.invalid/o; ${push}" \
        "echo x >> \"\$T/r/.git/\"config; ${push}" \
        "printf 'x\\n' > \"\$T/o.git/hooks/post-receive\"; ${push}" \
        "false && ${origin}git -C \"\$T/./r\" remote add origin https://example.invalid/o; git -C \"\$T/r\" push -q origin main" \
        "export GIT_CONFIG_GLOBAL=\"\$T/g\"; git -C \"\$T/r\" commit -q -m x; git -C ${TOOL} commit -q -m y" \
        "export GIT_CONFIG_GLOBAL=\"\$T/g\"; git -C \"\$T/r\" commit -q -m x; echo ${TOOL} | xargs -I{} git -C {} commit -q -m y" \
        "export GIT_CONFIG_GLOBAL=\"\$T/g\"; git -C \"\$T/r\" commit -q -m x; python3 -c \"import subprocess\"" \
        "export GIT_CONFIG_GLOBAL=\"\$T/g\"; printf '[core]\\nhooksPath = %s\\n' \"\$T/h\" > \"\$T/g\"; git -C \"\$T/r\" commit -q -m x" \
        "export GIT_CONFIG_GLOBAL=\"\$T/g\"; (cd \"\$T/r\" && git commit -q -m x); git commit -q -m y"
}

@test "send places: a word that may become an option, a link or a run command leaves no repository counted as made" {
    export TMPDIR="${H}/tmp"
    denied_all 'T="$(mktemp -d)"; git init -q "$T/r"; git init -q --bare "$T/o.git"; ' \
        "ln -s ${TOOL} \"\$T/l\"; git -C \"\$T/r\" remote add origin \"\$T/l/../o.git\"; git -C \"\$T/r\" push -q origin main" \
        "run() { \"\$@\"; }; run printf -v T %s ${H}/repos; git -C \"\$T/r\" config core.hooksPath /dev/null" \
        "run() { \"\$@\"; }; run rm -rf \"\$T/r\"; git -C \"\$T/r\" config core.hooksPath /dev/null" \
        "run() { set -- rm -rf \"\$T/r\"; \"\$@\"; }; run true; git -C \"\$T/r\" config core.hooksPath /dev/null" \
        "run() { if false; then shift; fi; \"\$@\"; }; run rm true; git -C \"\$T/r\" config core.hooksPath /dev/null" \
        "sed -e p -e 'w /tmp/x' f; git -C \"\$T/r\" config core.hooksPath /dev/null" \
        "x=/tmp/y; printf 'x\\n' > \"\$(pwd)/hooks/post-receive\"; git -C \"\$T/r\" push -q \"\$T/o.git\" main"
}

@test "send places: a guard key is vouched for only where the line writes, removes and evaluates nothing outside" {
    export TMPDIR="${H}/tmp"
    local own='git -C "$T/r" config core.hooksPath /dev/null' here='git config core.hooksPath /dev/null'
    local user='-c user.name=t -c user.email=t@example.invalid' c
    local off="printf '[core]\\nhooksPath = /dev/null\\n'"
    for c in \
        "${off} >> ${H}/.gitconfig" \
        "${off} > \"\$T/x\"; cp \"\$T/x\" ${H}/.gitconfig" \
        "sort -uo ${H}/.gitconfig \"\$T/x\"" \
        "sort -uo \"\$T/g\" \"\$T/s\"; export GIT_CONFIG_GLOBAL=\"\$T/g\"; git -C \"\$T/r\" push -q \"\$T/o.git\" main" \
        "rm ${H}/.gitconfig" \
        "rm -f ${H}/.gitconfig" \
        "R=${H}/.gitconfig; trap 'rm -rf \"\$R\"' EXIT" \
        "D=${TOOL}/.gi; set -k; git -C \"\$T/r\" ${user} commit -q --allow-empty -m x GIT_DIR=\"\${D}t\"" \
        "[[ 1 -eq 'a[\$(${here})]' ]]" \
        "x='a[\$(${here})]'; echo \$((x))" \
        "export PS4='\$(${here})'; set -x; true" \
        "echo \"\${ ${here}; }\"" \
        "E='-v a[\$(${here})]'; [ \$E ]" \
        "cat > \"\$T/f\" <<'F'
a[\$(${here})]
F
[ \"\$(cat \"\$T/f\")\" ]"; do
        bash_in "${TOOL}" "T=\"\$(mktemp -d)\"; git init -q \"\$T/r\"; git init -q --bare \"\$T/o.git\"; ${c}; ${own}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
}

@test "send places: a call counts as a function's, and its words as read, only where the shell runs them so" {
    export TMPDIR="${H}/tmp"
    local own='git -C "$T/r" config core.hooksPath /dev/null' out="${H}/.gitconfig" c
    for c in \
        "false && tee() { :; }; echo x | tee ${out}" \
        "if false; then tee() { :; }; fi; echo x | tee ${out}" \
        "( tee() { :; } ); echo x | tee ${out}" \
        "tee() { :; } | cat; echo x | tee ${out}" \
        "tee() { :; }; unset tee; echo x | tee ${out}" \
        "check() { \"\$@\"; }; check tee ${out}; tee() { :; }" \
        "f() { \"\$@\"; shift; \"\$@\"; }; f true tee ${out}" \
        "f() { false && shift; \"\$@\"; }; f tee true ${out}" \
        "f() { shift; \"\$@\"; }; E=; f \$E true tee ${out}" \
        "env cd \"\$T/r\" && git config core.hooksPath /dev/null" \
        "D=\"\$T/a ${out}\"; rm -f \$D" \
        "w() { echo x > \"\$T/\$1\"; }; run() { \"\$@\"; }; run w ../../..${out}" \
        "w() { echo x > \$T/\$1/\$2; }; w .? x" \
        "w() { rm -f \$T/\$1; }; w \"a ${out}\"" \
        "f() { return 0; F=\"\$T/x\"; }; f; echo x > \"\${F}${out}\"" \
        "f() { local F; F=\"\$T/x\"; }; f; echo x > \"\${F}${out}\"" \
        "f() { F=\"\$T/x\"; }; false && f; echo x > \"\${F}${out}\"" \
        "f() { F=\"\$T/x\"; }; f | cat; echo x > \"\${F}${out}\"" \
        "f() { F=\"\$T/x\"; }; F= f; echo x > \"\${F}${out}\""; do
        bash_in "${TOOL}" "T=\"\$(mktemp -d)\"; git init -q \"\$T/r\"; ${c}; ${own}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
    for c in \
        'scene() { S="$T/$1"; mkdir -p "$S"; }; scene one; echo x > "$S/state"' \
        'scene() { export S="$T/$1"; mkdir -p "$S"; [ -n "$S" ] || return 1; }; scene one; echo x > "$S/state"' \
        'has() { grep -q x "$T/r/f"; }; check() { local what="$1"; shift; if "$@"; then :; fi; }; check name has x'; do
        bash_in "${TOOL}" "T=\"\$(mktemp -d)\"; git init -q \"\$T/r\"; ${c}; ${own}"
        passed || { echo "held: ${c}: ${output}"; return 1; }
    done
}

@test "send places: what a test or a shift is given counts only where the shell cannot make other words of it" {
    export TMPDIR="${H}/tmp"
    local own='git -C "$T/r" config core.hooksPath /dev/null' c
    for c in \
        'a=a; op=-v; [ $op "$a" ]' \
        'a="-v x"; [ $a ]' \
        'a="-v x"; test $a' \
        'op=-v; x=y; [ "$op" "$x" ]' \
        'a="-v x"; check() { "$@"; }; check [ $a ]' \
        'f() { shift; "$@"; }; E=; f $E true true' \
        'g() { f "$@" true; }; f() { shift; "$@"; }; g a' \
        'f() { shift; "$@"; }; f * true true'; do
        bash_in "${TOOL}" "T=\"\$(mktemp -d)\"; git init -q \"\$T/r\"; ${c}; ${own}"
        denied || { echo "not refused: ${c}: ${output}"; return 1; }
    done
    for c in \
        'x=y; [ "$x" = "y" ]; [ -n "$x" ]; [ "$x" ]; [ $? -eq 0 ]' \
        'has() { grep -q x "$T/r/f"; }; check() { local what="$1"; shift; if "$@"; then :; fi; }; k=code; check "a changed ${k} exits 1" [ "${k}" = x ]'; do
        bash_in "${TOOL}" "T=\"\$(mktemp -d)\"; git init -q \"\$T/r\"; ${c}; ${own}"
        passed || { echo "held: ${c}: ${output}"; return 1; }
    done
}
