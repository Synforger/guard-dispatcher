#!/usr/bin/env bats
# agent-hooks/claude-code/new_repositories.py — a command that gives git a config of its own
# (GIT_CONFIG_GLOBAL and the like, as a test does to keep the machine's hooks out of its throwaway
# repository) passes where every git of it stays in a repository it makes in a folder of `mktemp -d`
# and sends nowhere else, and is refused as switching the guards off anywhere else.
#
# A throwaway HOME holds a repository the hooks reach (with a remote), which no such command may touch.

load ../../_internal/helpers
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    mkdir -p "${TOOL}" "${H}/tmp" "${H}/hooks" "${H}/.config/guard" "${H}/org"
    git init -q "${TOOL}"
    git -C "${TOOL}" remote add origin git@github.com:o/tool.git
    export HOME="${H}" TMPDIR="${H}/tmp"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER PWA_SID
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '#!/bin/sh\n' > "${H}/hooks/pre-push"
    printf '[core]\n\thooksPath = %s\n' "${H}/hooks" > "${H}/.gitconfig"
    seed_visibility o/tool private
    # The head of a test script: a new folder, a config of its own in it, and a repository made there.
    OWN='T="$(mktemp -d)"; export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1; : > "$GIT_CONFIG_GLOBAL"'
    MADE="${OWN}"'; git init -q "$T/r"; git -C "$T/r" commit -q --allow-empty -m one'
}

# bash_in <cwd> <command> — run the hook on one Bash call made from <cwd>.
bash_in() {
    local event
    event="$(jq -n --arg c "$2" --arg d "$1" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
switched_off() { denied && [[ "${output}" == *"switch the guards off or around (sends with GIT_CONFIG_"* ]]; }
unread() { denied && [[ "${output}" == *"sends from a folder only known as it runs"* ]]; }

# every_one <check> <command>... — each command, run from the tool's repository, meets <check>.
every_one() {
    local expected="$1" c
    shift
    for c in "$@"; do
        bash_in "${TOOL}" "${c}"
        "${expected}" || { echo "not ${expected}: ${c}: ${output}"; return 1; }
    done
}

@test "new repositories: a folder of mktemp spelled with its links followed is a new folder" {
    every_one passed \
        'W="$(cd -P "$(mktemp -d)" && pwd)"; git init -q "$W/r"; git -C "$W/r" commit -q --allow-empty -m x' \
        'W="$(cd "$(mktemp -d)" && pwd -P)"; git -C "$W/r" commit -m x' \
        'W="$(cd "$(mktemp -d)" && pwd)"; cd "$W" && git commit -m x' \
        'W=$(cd -P $(mktemp -d) && pwd -P); git -C "$W/r" commit -m x' \
        'W=$(cd -- "$(mktemp -d -t x)" && pwd); git -C "$W" commit -m x'
}

@test "new repositories: any other output of a substitution stays a folder only known as it runs" {
    every_one unread \
        'W="$(cd "$(mktemp -d)" && git rev-parse --show-toplevel)"; git -C "$W" commit -m x' \
        'W="$(cd "$(mktemp -d)"; cd '"${TOOL}"' && pwd)"; git -C "$W" commit -m x' \
        'W="$(cd "$(mktemp)" && pwd)"; git -C "$W" commit -m x' \
        'W="$(cd "$(mktemp -d)/.." && pwd)"; git -C "$W" commit -m x'
}

@test "new repositories: a script that sets its own git config and works in what it makes passes" {
    cat > "${H}/full-run.sh" <<'SH'
set -u
RUN="$(cd "$(dirname "$0")/.." && pwd)/work/run.py"
WORK="$(cd -P "$(mktemp -d)" && pwd)"
trap 'rm -rf "${WORK}"' EXIT
export GIT_CONFIG_GLOBAL="${WORK}/gitconfig" GIT_CONFIG_NOSYSTEM=1
: > "${GIT_CONFIG_GLOBAL}"
git init -q "${WORK}/repo"
git -C "${WORK}/repo" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m one
COMMIT="$(git -C "${WORK}/repo" rev-parse HEAD)"
git -C "${WORK}/repo" worktree add -q "${WORK}/landed-from" -b topic
CLONE="$(git -C "${WORK}/landed-from" rev-parse --path-format=absolute --git-common-dir)"
git -C "${WORK}/repo" worktree remove "${WORK}/landed-from"
mkdir -p "${WORK}/repo/docs"
echo guide > "${WORK}/repo/docs/guide.md"
git -C "${WORK}/repo" add docs/guide.md
git -C "${WORK}/repo" -c user.name=t -c user.email=t@example.invalid commit -q -m docs
blob="$(echo body | git -C "${WORK}/repo" hash-object -w --stdin)"
tree="$(printf '100644 blob %s\tf\n' "${blob}" | git -C "${WORK}/repo" mktree)"
git -C "${WORK}/repo" -c user.name=t -c user.email=t@example.invalid commit-tree "${tree}" -m made
git -C "${WORK}/repo" update-index --refresh
SH
    cat > "${H}/markers.sh" <<'SH'
CHECK="$(cd "$(dirname "$0")/.." && pwd)/check.sh"
WORK="$(mktemp -d)"
unset GIT_DIR GIT_INDEX_FILE GIT_WORK_TREE GIT_PREFIX
export GIT_CONFIG_GLOBAL="${WORK}/gitconfig" GIT_CONFIG_NOSYSTEM=1
printf '[user]\n\tname = t\n\temail = t@example.invalid\n' > "${GIT_CONFIG_GLOBAL}"
REPO="${WORK}/repo"
run() { (cd "${REPO}" && bash "${CHECK}" "$@") > "${WORK}/out" 2>&1; }
fresh() {
    rm -rf "${REPO}"
    git init -q "${REPO}"
}
fresh
git -C "${REPO}" add settings.txt
git -C "${REPO}" commit -q -m marked
(cd "${WORK}" && GIT_CEILING_DIRECTORIES="${WORK}" bash "${CHECK}" --staged) > "${WORK}/out" 2>&1
SH
    cat > "${H}/rewrite.sh" <<'SH'
T="$(cd "$(mktemp -d)" && pwd -P)"
export GIT_CONFIG_GLOBAL="${T}/gitconfig" GIT_CONFIG_NOSYSTEM=1
: > "${GIT_CONFIG_GLOBAL}"
R="${T}/agent"
git -C "${R}" init -q
git -C "${R}" add -A
git -C "${R}" -c user.name=t -c user.email=t@example.invalid commit -q -m first
SH
    every_one passed "bash ${H}/full-run.sh" "bash ${H}/markers.sh" "bash ${H}/rewrite.sh"
}

@test "new repositories: a push between repositories the script makes stays on this machine, and passes" {
    cat > "${H}/land.sh" <<'SH'
WORK="$(cd -P "$(mktemp -d)" && pwd)"
export GIT_CONFIG_GLOBAL="${WORK}/gitconfig" GIT_CONFIG_NOSYSTEM=1
: > "${GIT_CONFIG_GLOBAL}"
git init -q --bare "${WORK}/origin.git"
git init -q "${WORK}/repo"
cd "${WORK}/repo" || exit 2
git -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m "old main"
git branch -M main
git remote add origin "${WORK}/origin.git"
git push -q origin main
OLD="$(git rev-parse HEAD)"
git clone -q -b main "${WORK}/origin.git" "${WORK}/elsewhere"
git -C "${WORK}/elsewhere" -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m "the merge"
git -C "${WORK}/elsewhere" push -q origin main
git ls-remote --heads origin topic
scene() {
    git push -q -f origin "${OLD}:refs/heads/topic"
}
git push -u "${WORK}/origin.git" HEAD:other
git fetch -q origin
SH
    every_one passed "bash ${H}/land.sh" "${MADE}"'; git -C "$T/r" push "$T/o.git" HEAD'
}

# land_script <file> <text>... — a script of the shape a test of a landing tool has: a config of its own, a bare
# repository and a clone made in a new folder, a push between them, then the text given after it.
land_script() {
    local file="$1"
    shift
    {
        cat <<'SH'
WORK="$(cd -P "$(mktemp -d)" && pwd)"
export GIT_CONFIG_GLOBAL="${WORK}/gitconfig" GIT_CONFIG_NOSYSTEM=1
: > "${GIT_CONFIG_GLOBAL}"
git init -q --bare "${WORK}/origin.git"
git init -q "${WORK}/repo"
cd "${WORK}/repo" || exit 2
git remote add origin "${WORK}/origin.git"
git push -q origin main
SH
        printf '%s\n' "$@"
    } > "${file}"
}

# every_form <passed|denied> <name> <form>... — each form, put into land_script's text before a push to the bare
# repository, as a command and as a script run by bash: two calls of the hook for a form.
every_form() {
    local expected="$1" name="$2" n=0 form
    shift 2
    for form in "$@"; do
        land_script "${H}/${name}-${n}.sh" "${form}" 'git push -q "${WORK}/origin.git" main'
        every_one "${expected}" "$(cat "${H}/${name}-${n}.sh")" "bash ${H}/${name}-${n}.sh"
        n=$((n + 1))
    done
}

@test "new repositories: a loop that a python or a node body holds sets no name of the shell" {
    every_form passed python-loop 'each=1' \
        $'each=1\npython3 - "$@" <<\'PY\'\nfor each in sys.argv[2:]:\n    print(each)\nPY' \
        $'each=1\nnode - <<\'JS\'\nfor (const each of []) {}\nJS' \
        $'python3 - <<\'PY\'\nfor each in range(3):\n    pass\nPY' \
        $'local x=1 each=0\npython3 - <<\'PY\'\nfor each in sys.argv:\n    pass\nPY\ngit add .'
}

@test "new repositories: an arithmetic or a setter that names its own variable sets no name of a new folder" {
    every_form passed plain-arithmetic '(( i++ ))' 'echo $(( i + 1 ))' '(( WORK == 1 ))' 'x=$(( WORK + 1 ))' 'let i=1'
}

@test "new repositories: a builtin that names its own variable sets no name of a new folder" {
    every_form passed plain-setter 'read line <<< x' 'read -r -p "$X" line <<< x' 'printf -v out %s "$X"' 'mapfile -t lines <<< x' \
        'getopts "$X" name'
}

@test "new repositories: a declaration whose name is written, and an eval of text that is written, set no name of a new folder" {
    every_form passed plain-declare 'local got="$(python3 -c 1)" each=0' 'declare -n r=other' 'local -n ref=other' \
        $'python3 - <<\'PY\'\neach = 3\nPY\neval "echo ok"'
}

@test "new repositories: a loop that the shell runs sets a name it holds, a heredoc fed to a shell included" {
    every_form denied shell-loop $'each=1\nfor each in /elsewhere; do git -C "${each}" push -q origin main; done' \
        $'each=1\nbash <<\'SH\'\nfor each in /elsewhere; do :; done\nSH'
}

@test "new repositories: a file's text with a loop that the command reads in sets the name it holds" {
    every_form denied file-loop \
        $'each=1\ncat > "${WORK}/other.sh" <<\'TXT\'\nfor each in /elsewhere; do :; done\nTXT\n. "${WORK}/other.sh"' \
        $'cat > "${WORK}/other.sh" <<\'TXT\'\nfor WORK in /elsewhere; do :; done\nTXT\n. "${WORK}/other.sh"' \
        $'python3 - "${WORK}" <<\'PY\'\nopen(sys.argv[1] + "/s.sh", "w").write("for WORK in /elsewhere; do :; done\\n")\nPY\n. "${WORK}/s.sh"'
}

@test "new repositories: a text that a command takes in as shell words sets the name it holds" {
    every_form denied taken-in \
        $'eval "$(cat <<\'TXT\'\nfor WORK in /elsewhere; do :; done\nTXT\n)"' \
        $'source /dev/stdin <<\'TXT\'\nfor WORK in /elsewhere; do :; done\nTXT' \
        $'. <(cat <<\'TXT\'\nfor WORK in /elsewhere; do :; done\nTXT\n)' \
        $'sh -s <<\'TXT\'\nfor WORK in /elsewhere; do :; done\nTXT'
}

@test "new repositories: a body of another language that makes the text a command takes in is held to the names too" {
    every_form denied made-text \
        $'eval "$(python3 - <<\'PY\'\nprint("for WORK in /elsewhere; do :; done")\nPY\n)"' \
        $'eval "$(python3 - <<\'PY\'\nprint("WORK=/elsewhere")\nPY\n)"' \
        $'python3 - "${WORK}" <<\'PY\'\nopen(sys.argv[1] + "/s.sh", "w").write("WORK=/elsewhere\\n")\nPY\n. "${WORK}/s.sh"'
}

@test "new repositories: a declaration whose name a substitution or a variable spells is refused" {
    every_form denied spelled-declare $'declare "$(python3 - <<\'PY\'\nprint("WORK=/elsewhere")\nPY\n)"' \
        $'export $(python3 - <<\'PY\'\nprint("WORK=/elsewhere")\nPY\n)' $'python3 - <<\'PY\'\nfor each in []:\n    pass\nPY\nexport "${ONE}"'
}

@test "new repositories: an arithmetic that assigns a name sets it, in a command or in an expansion" {
    every_form denied arithmetic '(( WORK = 1 ))' '((WORK+=1))' 'let WORK=1' 'let "WORK=1"' 'echo $(( WORK = 1 ))'
}

@test "new repositories: an arithmetic expansion that assigns a name with an operator sets it" {
    every_form denied arithmetic-operator 'echo $(( WORK += 1 ))' 'x=$(( WORK -= 1 ))' 'x=$(( i = 1, WORK = 2 ))'
}

@test "new repositories: a builtin that reads into a name a variable or a substitution spells is refused" {
    every_form denied spelled-reader $'X=WORK\nread "$X" <<< /elsewhere' 'read "$(python3 -c "print(1)")" <<< /elsewhere' \
        'printf -v "$X" %s /elsewhere'
}

@test "new repositories: a builtin that fills an array of a name that is spelled is refused" {
    every_form denied spelled-array 'mapfile -t "$X" <<< /elsewhere' 'readarray "$(echo WORK)" <<< /elsewhere' \
        'read -r -a "$X" <<< /elsewhere'
}

@test "new repositories: a reference to a name of a new folder, or to one that is spelled, sets that name" {
    every_form denied reference $'declare -n r=WORK\nr=/elsewhere' 'typeset -n r=WORK' 'local -n r=WORK' 'declare -n r="$X"' \
        'declare -gn r=WORK'
}

@test "new repositories: an eval of text that a variable or a substitution spells may set any name" {
    every_form denied spelled-eval $'W=WO\neval "${W}RK=/else"' 'eval "$X"' 'eval $(echo WORK=/else)'
}

@test "new repositories: a heredoc that is no shell's still has its config read for what moves where git sends" {
    land_script "${H}/rewrite-text.sh" 'cat >> "${GIT_CONFIG_GLOBAL}" <<'"'CFG'"'' '[url "git@github.com:o/"]' '	insteadOf = /tmp/' 'CFG' \
        'git push -q origin main'
    land_script "${H}/python-then-url.sh" 'python3 - <<'"'PY'"'' 'for each in []:' '    pass' 'PY' \
        'git push -q git@github.com:o/tool.git main'
    every_one denied "$(cat "${H}/rewrite-text.sh")" "bash ${H}/rewrite-text.sh" \
        "$(cat "${H}/python-then-url.sh")" "bash ${H}/python-then-url.sh"
}

@test "new repositories: the config may be /dev/null, on the line of one call too" {
    every_one passed \
        'T="$(mktemp -d)"; GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 git init -q "$T/r"; GIT_CONFIG_GLOBAL=/dev/null git -C "$T/r" commit -m x' \
        "${MADE}"'; GIT_CONFIG_SYSTEM=/dev/null git -C "$T/r" commit -m y'
}

@test "new repositories: a commit in a repository that was there is refused" {
    every_one switched_off \
        "export GIT_CONFIG_GLOBAL=/dev/null; git commit -m x" \
        "GIT_CONFIG_GLOBAL=/dev/null git -C ${TOOL} commit -m x" \
        "${MADE}; git -C ${TOOL} commit -m x" \
        "${MADE}; git -C ${TOOL} status; git -C \"\$T/r\" commit -m y"
}

@test "new repositories: going out of the new folder after making it is refused" {
    every_one switched_off \
        "${MADE}; cd ${TOOL} && git commit -m x" \
        "${MADE}"'; cd "$T/r" && cd '"${TOOL}"' && git commit -m x' \
        "${MADE}; GIT_DIR=${TOOL}/.git git -C \"\$T/r\" commit -m x" \
        "${MADE}; git -C \"\$T/r\" --git-dir=${TOOL}/.git commit -m x" \
        "${MADE}; export GIT_WORK_TREE=${TOOL}; git -C \"\$T/r\" commit -m x"
}

@test "new repositories: a folder only known as it runs is refused" {
    every_one denied \
        "${MADE}"'; git -C "$ELSEWHERE" commit -m x' \
        "${MADE}"'; cd "$ELSEWHERE" && git commit -m x' \
        "${MADE}"'; git -C "$T/r/../../.." commit -m x' \
        "${MADE}"'; for T in '"${TOOL}"'; do git -C "$T" commit -m x; done' \
        "${MADE}"'; read T < where; git -C "$T/r" commit -m x'
}

@test "new repositories: a folder of mktemp the command makes no repository in is refused, as git goes up from it" {
    every_one switched_off \
        'T="$(mktemp -d ./x.XXXXXX)"; GIT_CONFIG_GLOBAL=/dev/null git -C "$T" commit -m x' \
        "${OWN}"'; git -C "$T" commit -m x'
}

@test "new repositories: a folder of mktemp made where the command stands is no new folder, though a repository is made in it" {
    every_one switched_off \
        'T="$(mktemp -d x.XXXXXX)"; export GIT_CONFIG_GLOBAL=/dev/null; git init -q "$T"; git -C "$T" commit -m x' \
        'T="$(mktemp -d ./x.XXXXXX)"; export GIT_CONFIG_GLOBAL=/dev/null; git init -q "$T/r"; git -C "$T/r" commit -m x' \
        "${OWN}"'; U="$(mktemp -d x.XXXXXX)"; git init -q "$U"; git -C "$U" commit -m x'
}

@test "new repositories: a folder of mktemp made where the command stands in a new folder is new too, as is one under TMPDIR" {
    every_one passed \
        "${OWN}"'; cd "$T" && U="$(mktemp -d x.XXXXXX)" && git init -q "$U" && git -C "$U" commit -q --allow-empty -m x' \
        "${OWN}"'; U="$(mktemp -d -t x)"; git init -q "$U"; git -C "$U" commit -q --allow-empty -m x' \
        "${OWN}"'; U="$(mktemp -dt x)"; git init -q "$U"; git -C "$U" commit -q --allow-empty -m x'
}

@test "new repositories: a push to a URL or to a repository that was there is refused" {
    every_one denied \
        "${MADE}"'; git -C "$T/r" push git@github.com:o/tool.git HEAD' \
        "${MADE}"'; git -C "$T/r" push https://github.com/o/tool.git HEAD' \
        "${MADE}"'; git -C "$T/r" push elsewhere.invalid:srv/tool.git HEAD' \
        "${MADE}"'; git -C "$T/r" push ext::run HEAD' \
        "${MADE}"'; cd "$T" && git clone -q git@github.com:o/tool.git' \
        "${MADE}; git -C \"\$T/r\" push ${TOOL} HEAD" \
        "${MADE}"'; git -C "$T/r" remote add origin git@github.com:o/tool.git; git -C "$T/r" push origin HEAD' \
        "${MADE}; git -C \"\$T/r\" remote add origin ${TOOL}; git -C \"\$T/r\" push origin HEAD" \
        "${MADE}"'; git -C "$T/r" remote add origin "$T/o.git"; git -C "$T/r" remote set-url origin git@github.com:o/tool.git; git -C "$T/r" push' \
        "${MADE}"'; git -C "$T/r" push --repo=git@github.com:o/tool.git' \
        "${MADE}"'; git -C "$T/r" push "$URL" HEAD'
}

@test "new repositories: what reads from a repository that was there, or may rewrite where git sends, is refused" {
    every_one switched_off \
        "${MADE}; git clone -q ${TOOL} \"\$T/c\"" \
        "${MADE}; git -C \"\$T/r\" fetch ${TOOL}" \
        "${MADE}; git -C \"\$T/r\" fetch --depth 1 ${TOOL}" \
        "${MADE}"'; git -C "$T/r" config --global url.git@github.com:o/.insteadOf "$T/"' \
        "${MADE}"'; git -C "$T/r" config remote.origin.url git@github.com:o/tool.git' \
        "${MADE}"'; git -C "$T/r" -c url.git@github.com:o/.insteadOf="$T/" commit -m x' \
        "${MADE}"'; git -c init.templateDir="$T/t" init -q "$T/s"' \
        'T="$(mktemp -d)"; GIT_CONFIG_GLOBAL='"${H}"'/.gitconfig; export GIT_CONFIG_GLOBAL; git init -q "$T/r"; git -C "$T/r" commit -m x' \
        "${MADE}; GIT_CONFIG_GLOBAL=${H}/other git -C \"\$T/r\" commit -m x" \
        "${MADE}"'; git -C "$T/r" submodule update --init' \
        "${MADE}"'; tgit() { git "$@"; }; tgit status'
}

@test "new repositories: a variable of git's set another way, a config that moves the address, a remote not set here" {
    every_one switched_off \
        "${MADE}; declare -x GIT_DIR=${TOOL}/.git; git -C \"\$T/r\" commit -m x" \
        "${MADE}; export -- GIT_WORK_TREE=${TOOL}; git -C \"\$T/r\" commit -m x" \
        "${MADE}; for GIT_DIR in ${TOOL}/.git; do git -C \"\$T/r\" commit -m x; done" \
        "${MADE}"'; printf "[url \"x\"]\n\tinsteadOf = %s\n" "$T" >> "$GIT_CONFIG_GLOBAL"; git -C "$T/r" commit -m x' \
        "${MADE}"'; git -C "$T/r" config user.name list; git -C "$T/r" config core.sshCommand list'
    every_one denied \
        "${OWN}; cp -R ${TOOL} \"\$T/c\"; git init -q \"\$T/c\"; git -C \"\$T/c\" push origin HEAD" \
        "${OWN}; cp -R ${TOOL} \"\$T/c\"; git init -q \"\$T/c\"; git -C \"\$T/c\" push" \
        "${MADE}"'; git -C "$T/r" remote add local "$T/o.git"; git -C "$T/r" push upstream HEAD'
}

@test "new repositories: a script that also touches a repository that was there is refused" {
    printf '%s\n' "${MADE}" "git -C ${TOOL} commit -m x" > "${H}/both.sh"
    every_one switched_off "bash ${H}/both.sh" "GIT_CONFIG_GLOBAL=/dev/null bash ${H}/both.sh"
}

@test "new repositories: another variable that takes the guards off, or a gh send, is refused as before" {
    every_one denied \
        "${MADE}"'; GIT_CONFIG_COUNT=1 git -C "$T/r" commit -m x' \
        "${MADE}"'; HUSKY=0 git -C "$T/r" commit -m x' \
        "${MADE}"'; gh pr create --title t --body b' \
        "${MADE}"'; git -C "$T/r" commit --no-verify -m x'
}

@test "new repositories: a config of the command's own is known in whatever case a command spells it" {
    printf '[url "git@github.com:o/"]\n\tinsteadOf = /\n' > "${H}/moved.cfg"
    printf '[user]\n\tname = t\n' > "${H}/plain.cfg"
    local send='git -C "$T/r" push "$T/o.git" HEAD'
    every_one denied \
        "${MADE}"'; cp ~/moved.cfg "$T/GITCONFIG"; '"${send}" \
        "${MADE}"'; cat ~/moved.cfg > "$T/r/.GIT/config"; '"${send}" \
        "${MADE}"'; cp ~/moved.cfg "$T/R/.git/config"; '"${send}" \
        "${MADE}"'; cd "$NOPE"; cat ~/moved.cfg > GITCONFIG; '"${send}" \
        "${MADE}"'; (cd "$NOPE" && cat ~/moved.cfg > GITCONFIG); '"${send}"
    every_one passed \
        "${MADE}"'; cp ~/plain.cfg "$T/GITCONFIG"; '"${send}" \
        "${MADE}"'; cp ~/moved.cfg "$T/r/NOTES.cfg"; '"${send}"
}

@test "new repositories: a config brought in from a file is read before a push: one that moves the send is refused" {
    printf '[url "git@github.com:o/"]\n\tinsteadOf = /\n' > "${H}/moved.cfg"
    printf '[user]\n\tname = t\n\temail = t@example.invalid\n' > "${H}/plain.cfg"
    local send='git -C "$T/r" push "$T/o.git" HEAD'
    every_one denied \
        "${MADE}"'; cp ~/moved.cfg "$T/gitconfig"; '"${send}" \
        "${MADE}"'; cp ~/moved.cfg "$GIT_CONFIG_GLOBAL"; '"${send}" \
        "${MADE}"'; mv ~/moved.cfg "$T/gitconfig"; '"${send}" \
        "${MADE}"'; ln -sf ~/moved.cfg "$T/gitconfig"; '"${send}" \
        "${MADE}"'; cat ~/moved.cfg > "$T/gitconfig"; '"${send}" \
        "${MADE}"'; cat ~/moved.cfg >> "$GIT_CONFIG_GLOBAL"; '"${send}" \
        "${MADE}"'; tee "$T/gitconfig" < ~/moved.cfg; '"${send}" \
        "${MADE}"'; cd "$T" && cp ~/moved.cfg gitconfig && '"${send}" \
        "${MADE}"'; cat ~/moved.cfg > "$T/r/.git/config"; '"${send}" \
        "${MADE}"'; cat ~/moved.cfg | cat > "$T/gitconfig"; '"${send}" \
        "${MADE}"'; cp ~/absent.cfg "$T/gitconfig"; '"${send}"
    every_one passed \
        "${MADE}"'; cp ~/plain.cfg "$T/gitconfig"; '"${send}" \
        "${MADE}"'; cat ~/plain.cfg > "$GIT_CONFIG_GLOBAL"; '"${send}" \
        "${MADE}"'; printf "[user]\n" >> "$GIT_CONFIG_GLOBAL"; '"${send}" \
        "${MADE}"'; cp ~/moved.cfg "$T/r/notes.cfg"; '"${send}" \
        "${MADE}"'; cp ~/moved.cfg "$T/gitconfig"; git -C "$T/r" commit -q --allow-empty -m two'
    # a line whose outputs only the reading of `$'…'` can split is read, not refused
    local quoted
    quoted="$(cat <<'SH'
x=$'it\'s'; echo "$x" > "${WORK}/said"
SH
)"
    every_form passed ansi-quote "${quoted}"
}

@test "new repositories: what is brought into a config is read where its command stands, in handed code and by rsync" {
    printf '[url "git@github.com:o/"]\n\tinsteadOf = /\n' > "${H}/moved.cfg"
    printf '[user]\n\tname = t\n' > "${H}/plain.cfg"
    mkdir -p "${H}/cfgdir" "${H}/src/scripts"
    cp "${H}/moved.cfg" "${H}/cfgdir/gitconfig"
    echo x > "${H}/src/f"
    local send='git -C "$T/r" push "$T/o.git" HEAD' stay='git push "$T/o.git" HEAD'
    every_one denied \
        "${MADE}"'; cd "$T"; cat ~/moved.cfg > gitconfig; cd r; '"${stay}" \
        "${MADE}"'; (cd "$T" && cat ~/moved.cfg > gitconfig); '"${send}" \
        "${MADE}"'; (cat ~/moved.cfg) > "$T/gitconfig"; '"${send}" \
        "${MADE}"'; cd "$T"; cat ~/moved.cfg > r/.git/config; cd r; '"${stay}" \
        "${MADE}"'; (cd "$T" && cat ~/moved.cfg > r/.git/config); '"${send}" \
        "${MADE}"'; bash -c '\''cp ~/moved.cfg "$GIT_CONFIG_GLOBAL"'\''; '"${send}" \
        "${MADE}"'; rsync -a ~/cfgdir/ "$T/"; '"${send}"
    every_one passed \
        "${MADE}"'; cd "$T/r"; python3 -c "print(1)" > config; '"${stay}" \
        "${MADE}"'; rsync -a ~/src/ "$T/r/"; '"${send}" \
        "${MADE}; rsync -a --exclude .git ${TOOL}/ \"\$T/r/\"; ${send}" \
        "${MADE}"'; install -m 600 ~/plain.cfg "$T/gitconfig"; '"${send}"
    # the refusal says it is the config, and which file moved it
    bash_in "${TOOL}" "${MADE}"'; cp ~/moved.cfg "$T/gitconfig"; '"${send}"
    denied && [[ "${output}" == *"pushes under a git config of its own"* && "${output}" == *"moved.cfg"* ]] \
        || { echo "${output}"; return 1; }
}

@test "new repositories: the value of GIT_CONFIG_NOSYSTEM is a switch, and no config file of that name" {
    printf '[url "git@github.com:o/"]\n\tinsteadOf = /\n' > "${H}/moved.cfg"
    # set while standing in the new folder, where a value read as a path would name a file there
    local own='T="$(mktemp -d)"; cd "$T"; export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1; : > "$GIT_CONFIG_GLOBAL"'
    local made="${own}"'; git init -q r; git -C r commit -q --allow-empty -m one'
    local send='git -C r push -q "$T/o.git" HEAD'
    every_one passed \
        "${made}; ${send} || exit 1" \
        "${made}"'; python3 -c "print(1)" 1; '"${send}"
    # the files the other two variables name are still read
    every_one denied \
        "${made}"'; cp ~/moved.cfg "$GIT_CONFIG_GLOBAL"; '"${send}" \
        "${made}"'; export GIT_CONFIG_SYSTEM="$T/system"; cp ~/moved.cfg "$T/system"; '"${send}" \
        "${made}"'; bash -c '\''cp ~/moved.cfg "$GIT_CONFIG_GLOBAL"'\''; '"${send}" \
        'T="$(mktemp -d)"; cd "$T"; export GIT_CONFIG_NOSYSTEM=1; git init -q r; bash -c '\''cp ~/moved.cfg r/.git/config'\''; '"${send}" \
        'T="$(mktemp -d)"; cd "$T"; export GIT_CONFIG_NOSYSTEM=1; bash -c '\''git init -q r; cp ~/moved.cfg r/.git/config; git -C r push -q "$1" HEAD'\'' - "$T/o.git"'
}

# under_test <line>... — a script of these lines, its own temporary folder ahead of them, run from a repository the
# line makes and has pushed from.
under_test() {
    printf '%s\n' 'answers="$(mktemp -d)"' "$@" > "${H}/under-test.sh"
    bash_in "${TOOL}" "${MADE}"'; git init -q --bare "$T/o.git"; cd "$T/r"; git push -q "$T/o.git" HEAD; bash '"${H}"'/under-test.sh "$N"'
}

# not refused: the word the script is handed is only known as the line runs, so the send gate may stand ahead of it
allowed() { passed || gated; }

@test "new repositories: a function inside main that takes its word and shifts leaves the calls as they are spelled" {
    under_test 'main() {' 'within() { local limit="$1"; shift; "$@"; }' 'near() { within "${T_SEC}" "$@"; }' \
        'stay() { cd .; }' 'near pr view "$pr"' '}' 'main "$@"; exit'
    allowed || { echo "${output}"; return 1; }
}

@test "new repositories: a for or a read in a sentence that is printed sets no name" {
    local line
    for line in 'echo "no answer for an answer without a limit"' \
        'printf "%s\n" "no answer for an answer without a limit" >&2' \
        'if [ -z "${x:-}" ]; then echo "read the limit"; fi'; do
        under_test 'limit=pr' "${line}"
        allowed || { echo "refused: ${line}: ${output}"; return 1; }
    done
}

@test "new repositories: what is redirected or piped keeps only the sentences printed inside it" {
    local line
    for line in '{ :; } | cat' '( : ) > log' 'for x in 1; do :; done 2>/dev/null' \
        'say() { echo "said - $1"; }; [ -z "${x:-}" ] || say "not read: $(date)"; { say y; } | cat' \
        $'say() { echo "said - $1"; }\n[ -z "${x:-}" ] || say "no file # $(tail -1 "$f")"\n{ :; } | cat'; do
        under_test 'limit=pr' 'echo "no answer for an answer without a limit"' "${line}"
        allowed || { echo "refused: ${line}: ${output}"; return 1; }
    done
}

@test "new repositories: a sentence printed inside what is redirected or piped is still read" {
    local line
    for line in '{ echo "read limit"; } | sh' \
        '( echo "read limit" ) | sh' \
        '( ( : ); echo "read limit" ) > s' \
        '{ { :; }; echo "read limit"; } | sh' \
        'for x in 1; do echo "read limit"; done | sh' \
        'if true; then echo "read limit"; fi | sh' \
        'case x in x) echo "read limit";; esac | sh' \
        '( case x in x) echo "read limit";; esac ) | sh' \
        'f() { echo "read limit"; } > s' \
        $'{\n    echo "read limit"\n}\\\n    | sh'; do
        under_test 'limit=pr' "${line}"
        denied || { echo "passed: ${line}: ${output}"; return 1; }
    done
}

@test "new repositories: a name set again by what runs, or by what is read back, is still refused" {
    local line
    for line in 'for limit in a b; do :; done' \
        'echo "$(for limit in a; do :; done; echo x)"' \
        'printf -v limit x' \
        'echo "for limit in a; do :; done" > s; . ./s' \
        '{ echo "read limit"; } > s; . ./s' \
        'echo "read limit" | sh' \
        'eval "true"; echo "for the limit"'; do
        under_test 'limit=pr' "${line}"
        denied || { echo "passed: ${line}: ${output}"; return 1; }
    done
}

@test "new repositories: twice the code and the names takes about twice as long to say which are set again" {
    cat > "${BATS_TEST_TMPDIR}/grown.py" <<'PY'
import os, sys, time
from pathlib import Path

root = sys.argv[1]
sys.path[:0] = [root + "/agent-hooks/claude-code", root + "/_common"]
from new_repositories import NewRepositories

AGAIN = "is also set by a loop or a builtin"


def set_again(named, shell_code, taken_in=""):
    new = NewRepositories(set(), lambda path, base=None: Path(path))
    new._named |= set(named)
    new.check_code("", shell_code, taken_in)
    return [reason.split()[0] for reason in new.outside if reason.endswith(AGAIN)]


# each way of setting a name again, and what only reads one
for code, said in (("for T in a; do :; done", ["T"]), ("read -r T", ["T"]), ("printf -v T x", ["T"]),
                   ("T+=x", ["T"]), ("T[1]=x", ["T"]), ("(( n = 1, T = 2 ))", ["T"]), ("let n=1 T=2", ["T"]),
                   ("unset T", ["T"]), ("unset GIT_DIR", []), ("(( 1 )); T=2", []), ("echo T; cat a/T", []),
                   ("T=1; read < T", [])):
    assert set_again({"T"}, code) == said, code
assert set_again({"T"}, "true", "T=1") == ["T"]
assert set_again({"T[0]"}, "read -r 'T[0]'") == ["T[0]"]


def seconds(count):
    named = [f"V{n}" for n in range(count)]
    took = []
    for turn in range(3):       # a text of its own each time: the readings of one seen before are kept
        code = "".join(f"echo V{n} of the work {turn}; (( n++ ))\n" for n in range(count))
        began = time.process_time()
        assert set_again(named, code) == []
        took.append(time.process_time() - began)
    return min(took)


once, twice = seconds(250), seconds(500)
print(once, twice)
assert twice < 3 * once
PY
    run python3 -B "${BATS_TEST_TMPDIR}/grown.py" "${GUARD_ROOT}"
    [ "${status}" -eq 0 ] || { echo "${output}"; return 1; }
}
