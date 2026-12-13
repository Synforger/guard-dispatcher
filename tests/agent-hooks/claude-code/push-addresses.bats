#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: where a push goes and the folder it is sent from.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats and its sibling files.

load ../../_internal/helpers
load _internal/area-guard

# Here the reason is checked too, where a test names one.
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* && "${output}" == *"${1:-}"* ]]; }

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

@test "area-guard: a push is judged by every push URL of its remote" {
    client_with_origin
    local origin=git@github.com:acme/pipeline.git
    git -C "${CASE_REPO}" config --add remote.origin.pushurl "${origin}"
    git -C "${CASE_REPO}" config --add remote.origin.pushurl "${PUBLIC}"
    bash_in "${CASE_REPO}" "git push"; denied
    git -C "${CASE_REPO}" config --unset-all remote.origin.pushurl
    bash_in "${CASE_REPO}" "git push"; passed
    git -C "${CASE_REPO}" config --add remote.origin.url "${PUBLIC}"
    bash_in "${CASE_REPO}" "git push origin ${BRANCH}"; denied
}

@test "area-guard: a push is judged with the settings its own call gives that move it" {
    client_with_origin
    local origin=git@github.com:acme/pipeline.git call
    for call in "-c remote.origin.pushurl=${PUBLIC} push" "-cremote.origin.pushurl=${PUBLIC} push" \
        "-c remote.origin.url=${PUBLIC} push" "-c remote.evil.url=${PUBLIC} push evil ${BRANCH}" \
        "-c branch.${BRANCH}.remote=${PUBLIC} push" "-c branch.${BRANCH}.pushRemote=${PUBLIC} push" \
        "-c remote.pushDefault=${PUBLIC} push" "-c url.${PUBLIC}.insteadOf=${origin} push" \
        "-c URL.${PUBLIC}.PushInsteadOf=${origin} push"; do
        bash_in "${CASE_REPO}" "git ${call}"; denied
    done
    bash_in "${CASE_REPO}" "git -C ${CASE_REPO} -c remote.origin.pushurl=${PUBLIC} push origin ${BRANCH}"; denied
    bash_in "${CASE_REPO}" "bash -c 'git -c remote.origin.pushurl=${PUBLIC} push'"; denied
}

@test "area-guard: a push whose settings cannot be followed is held" {
    client_with_origin
    local call
    for call in "-c include.path=${H}/more.cfg push" "-c includeIf.onbranch:${BRANCH}.path=${H}/more.cfg push" \
        "--config-env=remote.origin.pushurl=ELSEWHERE push" "--config-env remote.origin.pushurl=ELSEWHERE push" \
        "-c remote.origin.pushurl=\$ELSEWHERE push" "-c \"remote.origin.pushurl=\$(cat url)\" push"; do
        bash_in "${CASE_REPO}" "git ${call}"; denied
    done
    bash_in "${CASE_REPO}" "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.pushurl GIT_CONFIG_VALUE_0=${PUBLIC} git push"
    denied
}

@test "area-guard: a setting that moves no push leaves the push judged as before" {
    client_with_origin
    local call
    for call in "-c user.name=x push origin ${BRANCH}" "-c credential.helper= push" "-c push.default=current push" \
        "-c include.path=${H}/more.cfg commit -m x" "-c remote.origin.pushurl=${PUBLIC} commit -m x"; do
        bash_in "${CASE_REPO}" "git ${call}"; passed
    done
}

@test "area-guard: a push to an address the shell fills in from nothing the line says is held" {
    client_with_origin
    local call
    for call in 'git push "$URL" main' 'git push $REMOTE' 'git push --repo="$URL"' 'git push -u "${URL:-origin}" main' \
        'git push "$(cat url)" main' 'bash -c '\''git push "$1" main'\'' x' 'URL=$(cat url); git push "$URL" main' \
        'for r in origin; do git push $r; done'; do
        bash_in "${CASE_REPO}" "${call}"; denied "address only known as it runs" || { echo "${call}"; return 1; }
    done
}

# A path `find -exec` or `fd -x` found names a repository or an address only the run knows.
@test "area-guard: a push to or from a path found as the command runs is held" {
    local call wrong=0
    for call in "find . -exec git push {} \\;" "find . -name x -exec git push {} main \\;" "find . -exec git push --repo={} \\;" \
                "fd . . -x git push" "fd . . -x git push {}" "fd . . -X git push {//} main" "find . | xargs -I{} git push {}" \
                "find . -exec sh -c 'git push {}' \\;"; do
        bash_in "${CASE_REPO}" "${call}"; denied "address only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "find . -exec git -C {} push \\;" "find . -exec git -C {} push origin main \\;" \
                "fd . . -x git -C {} push" "fd . . -x git -C {//} commit -m x" "find . -exec git --git-dir={}/.git push \\;" \
                "find . | xargs -I{} git -C {} push" "find . -exec env GIT_DIR={}/.git git push \\;" \
                "find . -exec git -C {} -C /tmp push \\;"; do
        bash_in "${CASE_REPO}" "${call}"; denied "from a folder only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "find . -exec git -C {} status \\;" "fd . . -x git -C {} log -1" "find . -name '*.py' -exec git add {} \\;" \
                "find . -exec git -C ${CASE_REPO} push \\;" "fd . . -x git -C ${CASE_REPO} status"; do
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "refused: ${call}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# The folder of `find -execdir` and of `cd {}` is a found one, and `xargs` without `-I` adds what it reads.
@test "area-guard: a push under find -execdir, cd {} or an xargs that adds the address is held" {
    client_with_origin
    local call wrong=0
    for call in "find . | xargs git push" "find . | xargs -n1 git push" "find . | xargs git push --repo=origin" \
                "find . | xargs env git push" "find . | xargs -0 -n 1 timeout 9 git push" \
                "git remote | xargs -I% git push %"; do
        bash_in "${CASE_REPO}" "${call}"; denied "address only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "find . -name .git -execdir git push \;" "find . -okdir git push origin \;" \
                "find . -execdir git commit -m x \;" "find . -execdir sh -c 'git push' \;" \
                "find . -exec sh -c 'cd {} && git push' \;" "find . -exec sh -c 'cd {}/.. && git push' \;" \
                "find . -exec sh -c 'cd {} && cd sub && git push' \;" \
                "find . -exec sh -c 'cd {} && bash -c \"git push\"' \;" "find . -exec sh -c '(cd {} && git push)' \;" \
                "find . | xargs -I{} sh -c 'cd {} && git push'" "find . | xargs -I% git -C % push" \
                "find . | xargs -I % sh -c 'cd % && git push'"; do
        bash_in "${CASE_REPO}" "${call}"; denied "from a folder only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "find . -execdir git status \;" "find . -execdir git -C ${CASE_REPO} push \;" \
                "find . -exec git push origin \;" "find . | xargs git log --oneline" "find . | xargs git add" \
                "find . | xargs git push origin" "find . | xargs sh -c 'git push'" \
                "find . -exec sh -c 'cd {} && git status' \;" "find . -exec sh -c '(cd {} && git status); git push' \;" \
                "find . -exec sh -c 'cd {} && cd ${CASE_REPO} && git push' \;"; do
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "refused: ${call}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# GNU `parallel` adds what it reads after the words where no `{}` of theirs takes it.
@test "area-guard: a push under parallel or behind direnv's xargs that names no remote is held" {
    client_with_origin
    local call wrong=0
    for call in "find . | parallel git push" "parallel git push ::: a b" "parallel -j 2 git push --repo=origin ::: a" \
                "parallel 'git push' ::: a" "parallel git push -f ::: origin" "direnv exec . xargs git push" \
                "find . | direnv exec . xargs -n1 git push"; do
        bash_in "${CASE_REPO}" "${call}"; denied "address only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "direnv exec . xargs -I{} git -C {} push" "find . | direnv exec . xargs -I% git -C % push"; do
        bash_in "${CASE_REPO}" "${call}"; denied "from a folder only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "find . | parallel git push origin" "parallel git push origin ::: ${BRANCH}" "parallel git status ::: a" \
                "parallel git log ::: a b" "parallel git -C ${CASE_REPO} push origin ::: ${BRANCH}" \
                "watch git push" "parallel sh -c 'git push' ::: a" "direnv exec . xargs git push origin" \
                "direnv exec . xargs git log" "direnv exec . git push"; do
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "refused: ${call}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

# `gh` acts on the repository it stands in; a `--git-dir` written out names git's, wherever it stands.
@test "area-guard: a gh send from a found folder is held, and a git dir written out is not one" {
    client_with_origin
    local call wrong=0
    for call in "find . -execdir gh pr create \\;" "find . -okdir gh pr comment 1 --body x \\;" \
                "find . -exec sh -c 'cd {} && gh pr create' \\;" "find . -execdir git --git-dir=.git push \\;"; do
        bash_in "${CASE_REPO}" "${call}"; denied "from a folder only known as it runs" || { echo "${call}: ${output}"; wrong=1; }
    done
    for call in "find . -execdir gh pr view \\;" "find . -exec gh pr create --title x --body y \\;" \
                "find . -execdir git --git-dir=${CASE_REPO}/.git push origin \\;" \
                "find . -execdir env GIT_DIR=${CASE_REPO}/.git git push origin \\;"; do
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "refused: ${call}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

@test "area-guard: a push to an address the line writes out is judged as before" {
    client_with_origin
    local call
    for call in "URL=origin; git push \"\$URL\" ${BRANCH}" "R=origin && git push \$R ${BRANCH}" \
        "git push origin \"\$BRANCH_NOT_SET\""; do
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "${call}: ${output}"; return 1; }
    done
    bash_in "${CASE_REPO}" "URL=${PUBLIC}; git push \"\$URL\" ${BRANCH}"; denied
}

@test "area-guard: a commit or a push under a HOME or XDG_CONFIG_HOME the line moves is held" {
    client_with_origin
    local call
    for call in "HOME=${H}/other git push" "HOME=\$(pwd) git push" "HOME=\"\$(pwd)/other\" git push" "export HOME=${H}/other; git push" \
        "HOME=${H}/other; git push" "declare -x HOME=${H}/other; git push" "XDG_CONFIG_HOME=${H}/other git push" \
        "env HOME=${H}/other git push" "env -i PATH=/usr/bin:/bin git push" "env -u HOME git push" \
        "env - git push" "unset HOME; git push" "env -C ${CASE_REPO} HOME=${H}/other git push" \
        "HOME=${H}/other bash -c 'git push'" "HOME=${H}/other git commit -m x" "(export HOME=${H}/other; git push)"; do
        bash_in "${CASE_REPO}" "${call}"; denied "moved" || { echo "${call}: ${output}"; return 1; }
    done
    XDG_CONFIG_HOME="${H}/other" bash_in "${CASE_REPO}" "env -i HOME=\"\$HOME\" PATH=/usr/bin:/bin git push"; denied "moved"
}

@test "area-guard: a HOME that moves no git of the line leaves it judged as before" {
    # a runner's own XDG_CONFIG_HOME is not this home's default, and env -i would move it
    unset XDG_CONFIG_HOME
    client_with_origin
    local call
    for call in "HOME=\"\$HOME\" git push" "env -i HOME=\"\$HOME\" PATH=/usr/bin:/bin git push" \
        "HOME=${H}/other ls; git push" "HOME=${H}/other ls && git commit -m x" "(export HOME=${H}/other); git push" \
        "HOME=${H}/other git log -1" "HOME=${H}/other bash -c 'ls'; git push"; do
        bash_in "${CASE_REPO}" "${call}"; passed || { echo "${call}: ${output}"; return 1; }
    done
    # a CI runner sets XDG_CONFIG_HOME to the folder git reads without it: taking it away moves nothing
    XDG_CONFIG_HOME="${H}/.config" bash_in "${CASE_REPO}" "env -i HOME=\"\$HOME\" PATH=/usr/bin:/bin git push"; passed
}

@test "area-guard: a HOME moved for git that stays in a folder of mktemp passes" {
    client_with_origin
    bash_in "${CASE_REPO}" 'export HOME=$(mktemp -d); T=$(mktemp -d); git init -q $T/r; git -C $T/r commit -q --allow-empty -m x'
    passed || { echo "${output}"; return 1; }
}
