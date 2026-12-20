#!/usr/bin/env bats
# Integration tests for the three dispatcher hooks against fixture repos.

load ../_internal/helpers

setup() {
    setup_words
}

# --- pre-commit ---------------------------------------------------------------

@test "pre-commit: other repo is scanned (default-on) and blocked on a leak" {
    mk_repo other
    echo "${SENTINEL}" > leak.txt
    git add leak.txt
    run_pre_commit
    [ "$status" -ne 0 ]
}

@test "pre-commit: other repo keeps its own committer identity (no identity enforcement)" {
    mk_repo other
    git config user.email "someone-else@example.com"
    echo "clean content" > ok.txt
    git add ok.txt
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "pre-commit: exempt repo is a no-op even with a flagged file" {
    mk_repo synforger
    git config guard.scope exempt
    echo "${SENTINEL}" > leak.txt
    git add leak.txt
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "pre-commit: clean staged file passes on enforced repo" {
    mk_repo synforger
    echo "harmless" > ok.txt
    git add ok.txt
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "pre-commit: flagged staged file is blocked" {
    mk_repo synforger
    echo "contains ${SENTINEL} here" > leak.txt
    git add leak.txt
    run_pre_commit
    [ "$status" -eq 1 ]
}

@test "pre-commit: wrong user.email is blocked" {
    mk_repo synforger
    git config user.email "someone@example.com"
    echo "harmless" > ok.txt
    git add ok.txt
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"identity mismatch"* ]]
}

# in_agent_folder <path below the agent> — a repository with no remote inside an agent's own
# folder of a made-up platform, and cd into it; its committer is no one the guard allows.
in_agent_folder() {
    export AGENT_PLATFORM_ROOT="${BATS_TEST_TMPDIR}/platform"
    local dir="${AGENT_PLATFORM_ROOT}/agents/agent-a/$1"
    mkdir -p "${dir}"
    git init -q "${dir}"
    cd "${dir}" || return 1
    git config user.email "someone@example.com"
    git config user.name "Someone"
}

@test "pre-commit: a repository in an agent's own folder with no scope is corpus, so its first commit passes" {
    in_agent_folder projects/tier-a
    echo "${SENTINEL} in the agent's notes" > journal.md
    git add journal.md
    run_pre_commit
    [ "$status" -eq 0 ]
    printf 'journal: %s\n' "${SENTINEL}" > "${BATS_TEST_TMPDIR}/message"
    run_commit_msg "${BATS_TEST_TMPDIR}/message"
    [ "$status" -eq 0 ]
}

@test "pre-commit: a scope a repository in an agent's folder names wins, and outside it no-remote stays enforced" {
    in_agent_folder projects/tier-b
    git config guard.scope enforced
    echo "harmless" > ok.txt
    git add ok.txt
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"identity mismatch"* ]]
    mk_repo no-remote
    git config user.email "someone@example.com"
    echo "harmless" > ok.txt
    git add ok.txt
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"identity mismatch"* ]]
}

@test "pre-commit: failing repo-local hook fails the commit (AND)" {
    mk_repo synforger
    mkdir -p .githooks
    printf '#!/bin/bash\nexit 1\n' > .githooks/pre-commit
    chmod +x .githooks/pre-commit
    publish_hooks
    run_pre_commit
    [ "$status" -eq 1 ]
}

@test "pre-commit: passing repo-local hook does not skip the baseline (AND)" {
    mk_repo synforger
    mkdir -p .githooks
    printf '#!/bin/bash\nprintf ran > "%s"\nexit 0\n' "${BATS_TEST_TMPDIR}/hook-ran" > .githooks/pre-commit
    chmod +x .githooks/pre-commit
    publish_hooks
    echo "contains ${SENTINEL} here" > leak.txt
    git add leak.txt
    run_pre_commit
    [ "$status" -eq 1 ]
    [ -e "${BATS_TEST_TMPDIR}/hook-ran" ]
}

@test "pre-commit: staged leak is caught even when the worktree copy was cleaned afterwards" {
    mk_repo synforger
    echo "contains ${SENTINEL} here" > leak.txt
    git add leak.txt
    echo "clean now" > leak.txt
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"STAGED content"* ]]
}

@test "pre-commit: unstaged worktree leak does not block a clean staged commit" {
    mk_repo synforger
    echo "harmless" > ok.txt
    git add ok.txt
    echo "${SENTINEL}" >> ok.txt
    run_pre_commit
    [ "$status" -eq 0 ]
}

# --- commit-msg ---------------------------------------------------------------

@test "commit-msg: clean message passes" {
    mk_repo synforger
    msg="${BATS_TEST_TMPDIR}/msg.txt"
    echo "feat: harmless change" > "${msg}"
    run_commit_msg "${msg}"
    [ "$status" -eq 0 ]
}

@test "commit-msg: flagged message is blocked" {
    mk_repo synforger
    msg="${BATS_TEST_TMPDIR}/msg.txt"
    echo "feat: mention ${SENTINEL}" > "${msg}"
    run_commit_msg "${msg}"
    [ "$status" -eq 1 ]
}

@test "commit-msg: other repo is scanned (default-on) and blocked on a flagged message" {
    mk_repo other
    msg="${BATS_TEST_TMPDIR}/msg.txt"
    echo "feat: mention ${SENTINEL}" > "${msg}"
    run_commit_msg "${msg}"
    [ "$status" -ne 0 ]
}

@test "commit-msg: a corpus-scope repository's messages are not word-scanned" {
    mk_repo other
    git config guard.scope corpus
    msg="${BATS_TEST_TMPDIR}/msg.txt"
    echo "feat: mention ${SENTINEL}" > "${msg}"
    run_commit_msg "${msg}"
    [ "$status" -eq 0 ]
}

# --- pre-push -----------------------------------------------------------------

@test "pre-push: clean outgoing range passes" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
}

@test "pre-push: flagged blob in outgoing range is blocked" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "${SENTINEL}" > leak.txt && git add leak.txt && commit_bypassing_hooks "feat: sneaky"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 1 ]
}

@test "pre-push: other repo is scanned (default-on) and blocked on a leak" {
    mk_repo other
    base="$(git rev-parse HEAD)"
    echo "${SENTINEL}" > leak.txt && git add leak.txt && commit_bypassing_hooks "feat: sneaky"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 1 ]
}

@test "pre-push: other repo keeps its own author (no identity enforcement)" {
    mk_repo other
    base="$(git rev-parse HEAD)"
    echo "clean content" > ok.txt
    git add ok.txt
    git -c user.email=someone-else@example.com commit -q -m "feat: third-party author"
    head="$(git rev-parse HEAD)"
    run_pre_push_to "$(git remote get-url origin)" "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
}

@test "pre-push: direct push to main is refused" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/main ${head} refs/heads/main ${base}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"refused"* ]]
}

@test "pre-push: direct push to develop on a remote without pull requests is allowed" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    run_pre_push_to "ssh://rail-host/~/pipeline" "refs/heads/develop ${head} refs/heads/develop ${base}"
    [ "$status" -eq 0 ]
}

@test "pre-push: direct push to develop on a GitHub host alias is still refused" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    run_pre_push_to "github-work:org/repo.git" "refs/heads/develop ${head} refs/heads/develop ${base}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"refused"* ]]
}

@test "pre-push: direct push to develop is refused when only the destination is the org's" {
    # A clone made from a bundle or a local path: origin names no host.
    mk_repo other
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    run_pre_push_to "git@github.com:Synforger/some-tool.git" "refs/heads/develop ${head} refs/heads/develop ${base}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"direct push to refs/heads/develop refused"* ]]
}

@test "pre-push: initial branch-creating push to main is allowed" {
    mk_repo synforger
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/main ${head} refs/heads/main ${ZERO_SHA}"
    [ "$status" -eq 0 ]
}

@test "pre-push: GUARD_ALLOW_PROTECTED_PUSH=1 overrides the refusal" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    GUARD_ALLOW_PROTECTED_PUSH=1 run_pre_push "refs/heads/main ${head} refs/heads/main ${base}"
    [ "$status" -eq 0 ]
}

@test "pre-push: delete push is skipped" {
    mk_repo synforger
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${ZERO_SHA} refs/heads/feature/x ${head}"
    [ "$status" -eq 0 ]
}

@test "pre-push: flagged branch name is blocked" {
    mk_repo synforger
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/${SENTINEL} ${head} refs/heads/feature/${SENTINEL} ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"ref name"* ]]
}

@test "pre-push: unexpected author in outgoing range is blocked" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt
    git -c core.hooksPath=/dev/null -c user.email=intruder@example.com commit -q -m "feat: wrong identity"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"unexpected author"* ]]
}

@test "pre-push: a colleague's commit another remote already holds passes on to a new remote" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "theirs" > theirs.txt && git add theirs.txt
    git -c core.hooksPath=/dev/null -c user.email=12345+colleague@users.noreply.github.com commit -q -m "feat: a colleague's work"
    # fetched from the org: a tracking ref of another remote holds it
    git update-ref refs/remotes/upstream/develop HEAD
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/develop ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
    # a commit made here on top of it is still checked
    echo "mine" > mine.txt && git add mine.txt
    git -c core.hooksPath=/dev/null -c user.email=intruder@example.com commit -q -m "feat: wrong identity"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/develop ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
    [[ "$output" != *"colleague"* ]]
}

@test "pre-push: GitHub's own workflow bot, with no id in front, is a bot account" {
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "1.2.3" > VERSION && git add VERSION
    git -c core.hooksPath=/dev/null -c user.name='github-actions[bot]' \
        -c user.email='github-actions[bot]@users.noreply.github.com' commit -q -m "chore: bump the version"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
}

@test "pre-push: a history rewritten to take a word out keeps the authors its destination already holds" {
    mk_repo synforger
    dest="${BATS_TEST_TMPDIR}/dest.git"
    git init -q --bare "${dest}"
    echo "theirs" > theirs.txt && git add theirs.txt
    git -c core.hooksPath=/dev/null -c user.email=12345+colleague@users.noreply.github.com commit -q -m "feat: a colleague's work"
    git -c core.hooksPath=/dev/null push -q "${dest}" HEAD:refs/heads/develop
    old="$(git rev-parse HEAD)"
    # the rewrite: same author and tree, a new message, so a new hash; no remote holds it
    new="$(git -c user.email=12345+colleague@users.noreply.github.com commit-tree "HEAD^{tree}" -p HEAD~1 -m "feat: the colleague's work, reworded")"
    git update-ref refs/heads/develop "${new}"
    run bash -c "printf '%s\n' 'refs/heads/develop ${new} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -eq 0 ]
    # someone the destination has never carried is still stopped
    other="$(git -c user.email=intruder@example.com -c user.name=x commit-tree "HEAD^{tree}" -p "${new}" -m "feat: wrong identity")"
    run bash -c "printf '%s\n' 'refs/heads/develop ${other} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
    [[ "$output" != *"colleague"* ]]
    # the fetched refs are not left behind
    [ -z "$(git for-each-ref refs/guard-dest)" ]
}

# kin_commit <tree> <parent> <message> [author date] [committer date] — a commit by a colleague (an
# address the allow-list does not hold), made the way `git filter-repo` writes one: the identities, the
# dates and the text are given, so the same arguments with another tree are the same commit under a new hash
# (KIN_COMMITTER names another committer, KIN_EMAIL another address).
kin_commit() {
    GIT_AUTHOR_NAME=Colleague GIT_AUTHOR_EMAIL="${KIN_EMAIL:-colleague@example.com}" GIT_AUTHOR_DATE="${4:-1700000000 +0900}" \
        GIT_COMMITTER_NAME="${KIN_COMMITTER:-Colleague}" GIT_COMMITTER_EMAIL="${KIN_EMAIL:-colleague@example.com}" \
        GIT_COMMITTER_DATE="${5:-1700000100 +0900}" git commit-tree "$1" -p "$2" -m "$3"
}

# stand_in_ssh <file> <repository> — an ssh that answers a question for an address of `someone-else`
# with the bare repository at <repository> (the way a host would), and refuses any other address, so a
# fetch of the destination finds nothing.
stand_in_ssh() {
    printf '#!/bin/sh\ncase "$*" in *someone-else*) exec "%s/git-upload-pack" "%s" ;; *) exit 1 ;; esac\n' \
        "$(git --exec-path)" "$2" > "$1"
    chmod +x "$1"
}

# kin_fixture <line> — the colleague's commit held by the remote `upstream`, a GitHub address declared by
# `<line>`; the destination (origin) is declared in the company. The remote is a bare repository (`${up}`)
# that an `ssh` first in PATH serves, and the repository fetched from it. Sets seed, held (what upstream
# holds, fetched), tree (a tree that is not held's) and up.
kin_fixture() {
    mk_repo synforger
    seed_visibility synforger/fixture-repo private
    seed="$(git rev-parse HEAD)"
    up="${BATS_TEST_TMPDIR}/upstream-${RANDOM}.git"
    git init -q --bare "${up}"
    mkdir -p "${BATS_TEST_TMPDIR}/bin"
    stand_in_ssh "${BATS_TEST_TMPDIR}/bin/ssh" "${up}"
    export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}" GIT_ALLOW_PROTOCOL=file:ssh:fixture
    echo "theirs" > theirs.txt && git add theirs.txt
    held="$(kin_commit "$(git write-tree)" "${seed}" "feat: a colleague's work")"
    git -c core.hooksPath=/dev/null push -q "${up}" "${held}:refs/heads/develop"
    git remote add upstream "git@github.com:someone-else/fixture-repo.git"
    git fetch -q upstream
    [ "$(git rev-parse refs/remotes/upstream/develop)" = "${held}" ]
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'repo:synforger/fixture-repo company\n%s\n' "$1" > "${GUARD_CONFIG_DIR}/destinations.txt"
    echo "filtered" > theirs.txt && git add theirs.txt
    tree="$(git write-tree)"
}

# forged_upstream — a repository of no remote's that holds an intruder's commit with the same identities,
# dates and text a colleague's would have (`${forged_tip}`), `new`, that commit under another hash, and
# `${forged_ssh}`, an ssh that answers for the remote with that repository.
forged_upstream() {
    fake="${BATS_TEST_TMPDIR}/fake-${RANDOM}.git"
    git init -q --bare "${fake}"
    forged_ssh="${BATS_TEST_TMPDIR}/forged-ssh"
    stand_in_ssh "${forged_ssh}" "${fake}"
    forged_tip="$(KIN_EMAIL=intruder@example.com kin_commit "${seed}^{tree}" "${seed}" "feat: forged")"
    git -c core.hooksPath=/dev/null push -q "${fake}" "${forged_tip}:refs/heads/develop"
    new="$(KIN_EMAIL=intruder@example.com kin_commit "${tree}" "${seed}" "feat: forged")"
}

@test "pre-push: a commit a remote of the same boundary holds, under a new hash, keeps its authors" {
    kin_fixture 'repo:someone-else/* company'
    new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work")"
    [ "${new}" != "${held}" ]
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 0 ]
    # a tag over the same commit goes too, and a commit made here on top of it is still checked
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}" "refs/tags/v1 ${new} refs/tags/v1 ${ZERO_SHA}"
    [ "$status" -eq 0 ]
    mine="$(GIT_AUTHOR_EMAIL=intruder@example.com GIT_COMMITTER_EMAIL=intruder@example.com git commit-tree "${tree}" -p "${new}" -m "feat: wrong identity")"
    run_pre_push "refs/heads/develop ${mine} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
    [[ "$output" != *"colleague@example.com"* ]]
}

@test "pre-push: a ref written by hand under a remote's name does not make a commit that remote's" {
    kin_fixture 'repo:someone-else/* company'
    # the same four things as an intruder's commit, written as a tracking ref of upstream by hand
    forged="$(KIN_EMAIL=intruder@example.com kin_commit "${seed}^{tree}" "${seed}" "feat: forged")"
    git update-ref refs/remotes/upstream/forged "${forged}"
    new="$(KIN_EMAIL=intruder@example.com kin_commit "${tree}" "${seed}" "feat: forged")"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
    # a tracking ref moved onto the forged commit does not hide what the remote reports either
    git update-ref refs/remotes/upstream/develop "${forged}"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    # the real commit, fetched, still passes under a new hash
    new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work")"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 0 ]
}

@test "pre-push: a remote's fetch address that is not the declared one does not stand for the declared remote" {
    kin_fixture 'repo:someone-else/* company'
    forged_upstream
    # (a) the push address is the declared GitHub repository, the fetch address (`git ls-remote upstream`
    # asks it) a repository made here
    git config remote.upstream.pushurl "git@github.com:someone-else/fixture-repo.git"
    git config remote.upstream.url "file://${fake}"
    git fetch -q upstream
    [ "$(git rev-parse refs/remotes/upstream/develop)" = "${forged_tip}" ]
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
}

@test "pre-push: an address rewritten once for the boundary and again for the question does not stand for the declared remote" {
    kin_fixture 'repo:someone-else/* company'
    forged_upstream
    # (b) pushurl `alias:one` becomes the declared address by one `insteadOf` (what `get-url --push` gives);
    # that address becomes the forged repository by a second one, which the fetch address already takes
    git config remote.upstream.pushurl "alias:one"
    git config "url.git@github.com:someone-else/fixture-repo.git.insteadOf" "alias:one"
    git config "url.file://${fake}.insteadOf" "git@github.com:someone-else/fixture-repo.git"
    [ "$(git remote get-url --push upstream)" = "git@github.com:someone-else/fixture-repo.git" ]
    [ "$(git ls-remote upstream | cut -f1)" = "${forged_tip}" ]
    git update-ref refs/remotes/upstream/develop "${forged_tip}"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
}

# A push line can carry a variable, and it passes from git to the hook to the question put to the remote.
# One that moves the program asking (ssh, a transport helper, a proxy, the home git reads its settings from)
# makes the question reach a remote that is not the one the push goes to, while the push itself goes the
# real way. Each test below sets one on the push line, with the intruder's commit held by that other remote:
# the answer must come from the remote the address names.

# helper_remote <dir> <repository> — in <dir>, a transport helper `git-remote-fixture` that serves the
# bare repository (the way git-remote-https serves a host), for an address of the scheme `fixture://`.
helper_remote() {
    mkdir -p "$1"
    printf '#!/bin/sh\nwhile read -r cmd rest; do case "$cmd" in\n  capabilities) printf "connect\\n\\n" ;;\n  connect) printf "\\n"; exec "%s/git-upload-pack" "%s" ;;\n  "") exit 0 ;;\nesac; done\n' \
        "$(git --exec-path)" "$2" > "$1/git-remote-fixture"
    chmod +x "$1/git-remote-fixture"
}

@test "pre-push: GIT_SSH_COMMAND or GIT_SSH on the push line does not make a remote answer with another's commit" {
    kin_fixture 'repo:someone-else/* company'
    forged_upstream
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    local name
    for name in GIT_SSH_COMMAND GIT_SSH; do
        export "${name}=${forged_ssh}"
        run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
        unset "${name}"
        [ "$status" -eq 1 ] || { echo "passed: ${name}"; return 1; }
        [[ "$output" == *"intruder@example.com"* ]]
    done
}

@test "pre-push: GIT_EXEC_PATH on the push line does not make a transport helper answer with another's commit" {
    kin_fixture 'repo:someone-else/* company'
    forged_upstream
    helper_remote "${BATS_TEST_TMPDIR}/bin" "${up}"
    git remote add helper "fixture://github.com/someone-else/fixture-repo.git"
    [ "$(git ls-remote helper refs/heads/develop | cut -f1)" = "${held}" ]
    local forged_helpers="${BATS_TEST_TMPDIR}/forged-exec"
    mkdir -p "${forged_helpers}"
    ln -s "$(git --exec-path)"/* "${forged_helpers}/"
    rm -f "${forged_helpers}/git-remote-fixture"
    helper_remote "${forged_helpers}" "${fake}"
    # what the helper of the real remote holds passes under another hash; the same push line with a
    # GIT_EXEC_PATH that holds a forging helper does not change that for the intruder's commit
    git remote remove upstream
    export GIT_EXEC_PATH="${forged_helpers}"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    unset GIT_EXEC_PATH
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
}

@test "pre-push: a HOME moved on the push line does not make a remote answer with another's commit" {
    kin_fixture 'repo:someone-else/* company'
    forged_upstream
    mkdir -p "${BATS_TEST_TMPDIR}/home"
    git config --file "${BATS_TEST_TMPDIR}/home/.gitconfig" core.sshCommand "${forged_ssh}"
    HOME="${BATS_TEST_TMPDIR}/home" run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"intruder@example.com"* ]]
}

@test "dest-known: the question to a remote keeps what is listed and the operator's own home, whatever the push line sets" {
    home="$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)')"
    run env -i PATH="${PATH}" LANG=C LC_ALL=C SSH_AUTH_SOCK=/sock GH_TOKEN=t HOME="${BATS_TEST_TMPDIR}/elsewhere" \
        GIT_SSH_COMMAND=x GIT_SSH=x GIT_EXEC_PATH=x GIT_PROXY_COMMAND=x GIT_SSL_NO_VERIFY=1 GIT_SSL_CAINFO=x \
        GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=url.x.insteadOf GIT_CONFIG_VALUE_0=y GIT_DIR=x GIT_CONFIG_GLOBAL=x \
        HTTPS_PROXY=x https_proxy=x HTTP_PROXY=x http_proxy=x ALL_PROXY=x all_proxy=x NO_PROXY=x SSL_CERT_FILE=x \
        XDG_CONFIG_HOME=x SSH_ASKPASS=x \
        python3 -I -c "
import importlib.util, json
spec = importlib.util.spec_from_file_location('dest_known', '${GUARD_ROOT}/scanners/destinations/dest-known.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(json.dumps(module.question_environment(), sort_keys=True))"
    [ "$status" -eq 0 ]
    [ "$(jq -c 'keys' <<< "${output}")" = '["GH_TOKEN","GIT_TERMINAL_PROMPT","HOME","LANG","LC_ALL","PATH","SSH_AUTH_SOCK"]' ]
    [ "$(jq -r '.HOME' <<< "${output}")" = "${home}" ]
    [ "$(jq -r '.GIT_TERMINAL_PROMPT' <<< "${output}")" = 0 ]
}

@test "pre-push: a remote that does not answer holds nothing to compare with" {
    kin_fixture 'repo:someone-else/* company'
    rm -rf "${up}"
    new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work")"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"colleague@example.com"* ]]
}

@test "pre-push: a commit whose author, committer, dates or text differs from the held one in anything is checked" {
    kin_fixture 'repo:someone-else/* company'
    local name
    for name in author-date committer-date text; do
        case "${name}" in
            author-date)    new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work" "1700000001 +0900")" ;;
            committer-date) new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work" "" "1700000101 +0900")" ;;
            text)           new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work, reworded")" ;;
        esac
        run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
        [ "$status" -eq 1 ] || { echo "passed: ${name}"; return 1; }
        [[ "$output" == *"colleague@example.com"* ]]
    done
    # the committer alone another: the author's identity is held, the committer's is not the held one
    new="$(KIN_COMMITTER=Other kin_commit "${tree}" "${seed}" "feat: a colleague's work")"
    run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
    [ "$status" -eq 1 ]
}

@test "pre-push: a remote declared outside, in another boundary, or not at all is not compared" {
    local line
    for line in 'repo:someone-else/* outside' 'repo:someone-else/* client' '# upstream is declared nowhere'; do
        kin_fixture "${line}"
        new="$(kin_commit "${tree}" "${seed}" "feat: a colleague's work")"
        run_pre_push "refs/heads/develop ${new} refs/heads/develop ${ZERO_SHA}"
        [ "$status" -eq 1 ] || { echo "passed: ${line}"; return 1; }
        [[ "$output" == *"colleague@example.com"* ]]
    done
}

@test "pre-push: what a push sends is decided in dest-known.py alone, and every check is handed it" {
    hook="${GUARD_ROOT}/git-hooks/pre-push"
    # no check reads the history on its own (= the range, the rewrite and the authors come from it)
    run grep -nE '\bgit +(log|rev-list|merge-base|rev-parse|diff|show|cat-file)\b' "${hook}"
    [ "$status" -eq 1 ]
    # every check of the outgoing range is handed what the destination holds; a check added
    # without it makes the two counts differ (the repair that rewrites the range is no check)
    checks="$(grep -F -- '--range "${revspec}"' "${hook}" | grep -vc 'fixer')"
    handed="$(grep -F -- '--range "${revspec}"' "${hook}" | grep -v 'fixer' | grep -cF 'GUARD_DEST_KNOWN="${dest_env}"')"
    [ "${checks}" -ge 2 ]
    [ "${handed}" -eq "${checks}" ]
    # and the checks read a push range only through it, however the git call is spelled (the deep
    # scan counts the range's commits with rev-list, which judges nothing)
    run grep -nE 'git +(log|show|diff|diff-tree|cat-file|format-patch)\b.*RANGE' \
        "${GUARD_ROOT}/scanners/words/anon-audit-deep.sh"
    [ "$status" -eq 1 ]
    run grep -nE '(git\(|"git",).*"(log|rev-list|diff|diff-tree|format-patch|cat-file)"' \
        "${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
    [ "$status" -eq 1 ]
}

@test "pre-push: the remotes of the boundary are asked once per ref of a rewrite, and by no push that is none" {
    hook="${GUARD_ROOT}/git-hooks/pre-push"
    # `kin` (the question) is put in two places, the at-once pass and the ref-by-ref pass, each only inside the
    # branch that starts with the rewrite test
    [ "$(grep -cF 'load_kin "${revspec}"' "${hook}")" -eq 2 ]
    [ "$(grep -B4 -F 'load_kin "${revspec}"' "${hook}" | grep -cF '"${change}" = rewritten')" -eq 2 ]
    run grep -nF 'dest_tool}" kin ' "${hook}"
    [ "$status" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | wc -l)" -eq 1 ]
    # every check of a range is handed the answer, beside what the destination holds
    [ "$(grep -F -- '--range "${revspec}"' "${hook}" | grep -v 'fixer' | grep -cF 'GUARD_DEST_KIN="${kin_env}"')" -ge 2 ]
    # and the identity check reads it, so it asks no more
    run grep -F 'GUARD_DEST_KIN="${kin_env}" python3 "${dest_tool}" addresses' "${hook}"
    [ "$status" -eq 0 ]
}

# rewrite_under_colleague — a colleague's commit that carries a word of the list in a file, in its
# text and in its author's name, already on the destination; then the history under it rewritten
# (the seed reworded), so the colleague's commit comes back with a new hash and nothing else new.
# Sets dest, old (the destination's tip) and new (the rewritten tip).
rewrite_under_colleague() {
    mk_repo synforger
    dest="${BATS_TEST_TMPDIR}/dest.git"
    git init -q --bare "${dest}"
    export GIT_AUTHOR_NAME="colleague ${SENTINEL}" GIT_AUTHOR_EMAIL=12345+colleague@users.noreply.github.com
    export GIT_COMMITTER_NAME="${GIT_AUTHOR_NAME}" GIT_COMMITTER_EMAIL="${GIT_AUTHOR_EMAIL}"
    echo "the colleague wrote ${SENTINEL}" > theirs.txt && git add theirs.txt
    commit_bypassing_hooks "feat: ${SENTINEL} support"
    git -c core.hooksPath=/dev/null push -q "${dest}" HEAD:refs/heads/develop
    old="$(git rev-parse HEAD)"
    local seed
    seed="$(GIT_AUTHOR_NAME=Fixture GIT_AUTHOR_EMAIL="${ALLOWED_EMAIL}" GIT_COMMITTER_NAME=Fixture \
        GIT_COMMITTER_EMAIL="${ALLOWED_EMAIL}" git commit-tree "HEAD~1^{tree}" -m "seed, reworded")"
    new="$(git commit-tree "HEAD^{tree}" -p "${seed}" -m "feat: ${SENTINEL} support")"
    unset GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
}

@test "pre-push: a rewritten history is not word-scanned again for what its destination already holds" {
    rewrite_under_colleague
    run bash -c "printf '%s\n' 'refs/heads/develop ${new} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -eq 0 ]
    [[ "$output" != *"hit(s)"* ]]
    [ -z "$(git for-each-ref refs/guard-dest)" ]
}

@test "pre-push: what a rewrite made new is word-scanned (a file, a commit text, an author's name)" {
    rewrite_under_colleague
    echo "fresh ${SENTINEL}" > fresh.txt && git add fresh.txt
    blob="$(git commit-tree "$(git write-tree)" -p "${new}" -m "feat: a fresh file")"
    text="$(git commit-tree "${new}^{tree}" -p "${new}" -m "fix: ${SENTINEL} again")"
    name="$(GIT_AUTHOR_NAME="someone ${SENTINEL}" git commit-tree "${new}^{tree}" -p "${new}" -m "fix: renamed")"
    for tip in "${blob}:git history blob" "${text}:commit messages" "${name}:author/committer"; do
        run bash -c "printf '%s\n' 'refs/heads/develop ${tip%%:*} refs/heads/develop ${old}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
        [ "$status" -eq 1 ]
        [[ "$output" == *"${tip#*:}: 1 hit(s)"* ]]
        [ "$(printf '%s\n' "$output" | grep -c 'hit(s)')" -eq 1 ]
    done
}

# own_identity_commit — a commit under a made-up account's handle and noreply address, the handle
# being a word of the list. Sets base, tip and the URL of that account's repository.
own_identity_commit() {
    mk_repo other
    base="$(git rev-parse HEAD)"
    echo "clean" > clean.txt && git add clean.txt
    local address="12345+${SENTINEL}@users.noreply.github.com"
    GIT_AUTHOR_NAME="${SENTINEL}" GIT_COMMITTER_NAME="${SENTINEL}" GIT_AUTHOR_EMAIL="${address}" \
        GIT_COMMITTER_EMAIL="${address}" commit_bypassing_hooks "feat: clean"
    tip="$(git rev-parse HEAD)"
    own_url="git@github.com:${SENTINEL}/notes.git"
    seed_visibility "$(printf '%s' "${SENTINEL}/notes" | tr '[:upper:]' '[:lower:]')" private
}

# push_to <url> <branch>... — pre-push for the tip of own_identity_commit under each branch name.
push_to() {
    local url="$1" branch lines=""
    shift
    for branch in "$@"; do
        lines+="refs/heads/${branch} ${tip} refs/heads/${branch} ${base}"$'\n'
    done
    run bash -c "printf '%s' '${lines}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${url}'"
}

@test "pre-push: an account's own handle and noreply address pass to its own repository" {
    own_identity_commit
    push_to "${own_url}" topic
    [ "$status" -eq 0 ]
    [[ "$output" == *"author/committer: clean"* ]]
}

@test "pre-push: the same identity is blocked on the way to another account's repository" {
    own_identity_commit
    push_to "${OTHER_URL}" topic
    [ "$status" -eq 1 ]
    [[ "$output" == *"author/committer: 1 hit(s)"* ]]
}

@test "pre-push: a push of several refs hands the destination to the one check over all of them" {
    own_identity_commit
    push_to "${own_url}" topic other-topic
    [ "$status" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | grep -c 'anon-audit-deep --range')" -eq 1 ]
    [[ "$output" == *"2 refs at once"* ]]
}

@test "pre-push: empty stdin passes" {
    mk_repo synforger
    run_pre_push ""
    [ "$status" -eq 0 ]
}

@test "pre-push: rewritten-history force push falls back to full scan" {
    mk_repo synforger
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    unknown_sha="1111111111111111111111111111111111111111"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${unknown_sha}"
    [ "$status" -eq 0 ]
}

@test "pre-push: new branch scans only commits missing from the remote" {
    mk_repo synforger
    # A flagged commit that is already published (reachable from a
    # remote-tracking ref) must not block a new branch whose actual
    # outgoing delta is clean.
    echo "${SENTINEL}" > old-leak.txt && git add old-leak.txt && commit_bypassing_hooks "feat: published leak"
    git update-ref refs/remotes/origin/develop HEAD
    echo "clean" > clean.txt && git add clean.txt && commit_bypassing_hooks "feat: clean on top"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${ZERO_SHA}"
    [ "$status" -eq 0 ]
}

@test "pre-push: new branch with an already-public tip is skipped" {
    mk_repo synforger
    echo "${SENTINEL}" > old-leak.txt && git add old-leak.txt && commit_bypassing_hooks "feat: published leak"
    git update-ref refs/remotes/origin/develop HEAD
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${ZERO_SHA}"
    [ "$status" -eq 0 ]
}

@test "pre-push: new branch with fresh history is scanned in full" {
    mk_repo synforger
    # No remote-tracking refs exist, so nothing is provably public —
    # the whole new history is scanned and the leak is caught.
    echo "${SENTINEL}" > leak.txt && git add leak.txt && commit_bypassing_hooks "feat: sneaky"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${ZERO_SHA}"
    [ "$status" -eq 1 ]
}

@test "pre-push: tags on a history already scanned in the same push are not scanned again" {
    mk_repo synforger
    echo "a" > a.txt && git add a.txt && commit_bypassing_hooks "feat: a"
    git tag v1
    echo "b" > b.txt && git add b.txt && commit_bypassing_hooks "feat: b"
    git tag v2
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/main ${head} refs/heads/main ${ZERO_SHA}" \
                 "refs/tags/v1 $(git rev-parse v1) refs/tags/v1 ${ZERO_SHA}" \
                 "refs/tags/v2 $(git rev-parse v2) refs/tags/v2 ${ZERO_SHA}"
    [ "$status" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | grep -c 'anon-audit-deep --range')" -eq 1 ]
}

@test "pre-push: a ref beyond what the push already scanned is scanned for its own commits" {
    mk_repo synforger
    main="$(git rev-parse HEAD)"
    git switch -q -c side
    echo "${SENTINEL}" > leak.txt && git add leak.txt && commit_bypassing_hooks "feat: sneaky"
    side="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/main ${main} refs/heads/main ${ZERO_SHA}" \
                 "refs/heads/side ${side} refs/heads/side ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "${output}" == *"anon-audit-deep --range ${main}..${side}"* ]]
}

# mk_joined <last-commit-command...> — lines a and b off the seed, a merge of
# them, and one more commit made by the given command. Sets a, b, joined.
mk_joined() {
    local seed
    seed="$(git rev-parse HEAD)"
    echo "a" > a.txt && git add a.txt && commit_bypassing_hooks "feat: a"
    a="$(git rev-parse HEAD)"
    git switch -q -c side "${seed}"
    echo "b" > b.txt && git add b.txt && commit_bypassing_hooks "feat: b"
    b="$(git rev-parse HEAD)"
    git switch -q -c joined "${a}"
    git merge -q --no-edit side
    "$@"
    joined="$(git rev-parse HEAD)"
}

push_joined() {
    run_pre_push "refs/heads/main ${a} refs/heads/main ${ZERO_SHA}" \
                 "refs/heads/side ${b} refs/heads/side ${ZERO_SHA}" \
                 "refs/heads/joined ${joined} refs/heads/joined ${ZERO_SHA}"
}

leak_commit() { echo "${SENTINEL}" > leak.txt && git add leak.txt && commit_bypassing_hooks "feat: sneaky"; }
stranger_commit() {
    echo "c" > c.txt && git add c.txt
    GIT_AUTHOR_EMAIL=stranger@example.com commit_bypassing_hooks "feat: c"
}

@test "pre-push: a ref joining several scanned lines is scanned for exactly its own commits" {
    mk_repo synforger
    mk_joined leak_commit
    push_joined
    [ "$status" -eq 1 ]
    [[ "${output}" == *"push range mode (${joined} ^"*", 2 commits)"* ]]
}

@test "pre-push: a push from a bare repository is scanned, not refused by a crash" {
    mk_repo synforger
    echo "clean" > clean.txt && git add clean.txt && commit_bypassing_hooks "feat: clean"
    git clone -q --bare . "${BATS_TEST_TMPDIR}/clean.git"
    cd "${BATS_TEST_TMPDIR}/clean.git"
    run_pre_push "refs/heads/main $(git rev-parse HEAD) refs/heads/main ${ZERO_SHA}"
    [ "$status" -eq 0 ]
    [[ "${output}" != *"Traceback"* ]]
}

@test "pre-push: a leak pushed from a bare repository is still caught" {
    mk_repo synforger
    echo "${SENTINEL}" > leak.txt && git add leak.txt && commit_bypassing_hooks "feat: sneaky"
    git clone -q --bare . "${BATS_TEST_TMPDIR}/leak.git"
    cd "${BATS_TEST_TMPDIR}/leak.git"
    run_pre_push "refs/heads/main $(git rev-parse HEAD) refs/heads/main ${ZERO_SHA}"
    [ "$status" -eq 1 ]
    [[ "${output}" != *"Traceback"* ]]
    [[ "${output}" != *"not inside a git repository"* ]]
    [[ "${output}" == *"${SENTINEL}"* ]]
}

@test "deep audit: a bare repository refuses the full audit instead of calling it clean" {
    mk_repo synforger
    git clone -q --bare . "${BATS_TEST_TMPDIR}/full.git"
    cd "${BATS_TEST_TMPDIR}/full.git"
    run bash "${GUARD_ROOT}/scanners/words/anon-audit-deep.sh"
    [ "$status" -eq 2 ]
    [[ "${output}" == *"use --range"* ]]
}

@test "pre-push: an unexpected author is caught in a range with several bases" {
    mk_repo synforger
    mk_joined stranger_commit
    push_joined
    [ "$status" -eq 1 ]
    [[ "${output}" == *"stranger@example.com"* ]]
}

# mk_lines <leaking line> — five lines off the seed, one commit each, the given one carrying a word
# of the list. Sets seed and refs (the pre-push lines of a push that creates them all).
mk_lines() {
    local i
    seed="$(git rev-parse HEAD)"
    refs=()
    for i in 1 2 3 4 5; do
        git switch -q -c "b${i}" "${seed}"
        if [ "${i}" = "$1" ]; then echo "${SENTINEL}" > "b${i}.txt"; else echo "b${i}" > "b${i}.txt"; fi
        git add "b${i}.txt" && commit_bypassing_hooks "feat: b${i}"
        refs+=("refs/heads/b${i} $(git rev-parse HEAD) refs/heads/b${i} ${ZERO_SHA}")
    done
}

@test "pre-push: a push of several clean refs is checked once over all they send" {
    mk_repo synforger
    mk_lines none
    run_pre_push "${refs[@]}"
    [ "$status" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | grep -c 'anon-audit-deep --range')" -eq 1 ]
    [[ "${output}" == *"(5 refs at once)"* ]]
}

@test "pre-push: a red in a push of several refs is named ref by ref" {
    mk_repo synforger
    mk_lines 3
    run_pre_push "${refs[@]}"
    [ "$status" -eq 1 ]
    [[ "${output}" == *"(ref refs/heads/b3)"* ]]
    [[ "${output}" != *"refs at once"* ]]
}

@test "pre-push: a direct push to develop among several refs is still refused" {
    mk_repo synforger
    mk_lines none
    run_pre_push "${refs[@]}" "refs/heads/develop $(git rev-parse b1) refs/heads/develop ${seed}"
    [ "$status" -eq 1 ]
    [[ "${output}" == *"direct push to refs/heads/develop refused"* ]]
}

@test "pre-push: a rewritten history sent as several refs leaves out what its destination holds, all at once" {
    rewrite_under_colleague
    run bash -c "printf '%s\n' 'refs/heads/develop ${new} refs/heads/develop ${old}' 'refs/tags/v1 ${new} refs/tags/v1 ${ZERO_SHA}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"(2 refs at once)"* ]]
    [[ "$output" != *"hit(s)"* ]]
    # what the rewrite made new on one of the refs is still caught, and named by its ref
    echo "fresh ${SENTINEL}" > fresh.txt && git add fresh.txt
    fresh="$(git commit-tree "$(git write-tree)" -p "${new}" -m "feat: a fresh file")"
    run bash -c "printf '%s\n' 'refs/heads/develop ${new} refs/heads/develop ${old}' 'refs/heads/side ${fresh} refs/heads/side ${ZERO_SHA}' | bash '${GUARD_ROOT}/git-hooks/pre-push' origin '${dest}'"
    [ "$status" -eq 1 ]
    [[ "$output" == *"git history blob: 1 hit(s)"* ]]
    [[ "$output" == *"(ref refs/heads/side)"* ]]
    [ -z "$(git for-each-ref refs/guard-dest)" ]
}

# --- pre-push: a push that rewrites history, from the agent's shell, to a repository held to `order` ---

# held_repo — the fixture remote's `repo:` line ends with `order`.
held_repo() {
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'repo:synforger/fixture-repo company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
}

# rewrite — in the fixture repository, a commit that does not descend from the seed: the seed is
# `${old}` and the commit that replaces it `${new}`.
rewrite() {
    old="$(git rev-parse HEAD)"
    echo "again" > again.txt && git add again.txt
    new="$(git commit-tree "$(git write-tree)" -m "feat: another root")"
}

@test "force-push hook: a rewrite is held whoever pushes, with or without the agent's shell variable" {
    local value
    held_repo
    mk_repo synforger
    rewrite
    for value in "" 0 1; do
        CLAUDECODE="${value}" run_pre_push "refs/heads/main ${new} refs/heads/main ${old}"
        [ "$status" -eq 1 ] || { echo "passed with CLAUDECODE='${value}'"; return 1; }
        [[ "$output" == *"--no-verify"* ]]
    done
}

@test "force-push hook: a repository without order is not held" {
    mk_repo synforger
    rewrite
    run_pre_push "refs/heads/feature/x ${new} refs/heads/feature/x ${old}"
    [ "$status" -eq 0 ]
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'repo:synforger/fixture-repo company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    run_pre_push "refs/heads/feature/x ${new} refs/heads/feature/x ${old}"
    [ "$status" -eq 0 ]
}

@test "force-push hook: a fast-forward, a new branch and a deletion pass" {
    held_repo
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    head="$(git rev-parse HEAD)"
    run_pre_push "refs/heads/feature/x ${head} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
    run_pre_push "refs/heads/feature/y ${head} refs/heads/feature/y ${ZERO_SHA}"
    [ "$status" -eq 0 ]
    run_pre_push "(delete) ${ZERO_SHA} refs/heads/feature/x ${base}"
    [ "$status" -eq 0 ]
}

@test "force-push hook: a rewrite of a default branch stops, names the ref and the destination, and says whose hand makes it" {
    held_repo
    mk_repo synforger
    rewrite
    run_pre_push "refs/heads/main ${new} refs/heads/main ${old}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"rewrites refs/heads/main on ${SYNFORGER_URL}"* ]]
    [[ "$output" == *"--no-verify"* ]]
    [[ "$output" != *'```guard'* ]]
}

@test "force-push hook: a remote commit this repository does not hold counts as a rewrite" {
    held_repo
    mk_repo synforger
    echo "more" > more.txt && git add more.txt && commit_bypassing_hooks "feat: clean"
    run_pre_push "refs/heads/develop $(git rev-parse HEAD) refs/heads/develop 1111111111111111111111111111111111111111"
    [ "$status" -eq 1 ]
}

@test "force-push hook: a rewrite of any other branch passes, and of every default branch stops" {
    held_repo
    mk_repo synforger
    rewrite
    run_pre_push "refs/heads/feature/x ${new} refs/heads/feature/x ${old}" "refs/tags/v1 ${new} refs/tags/v1 ${old}"
    [ "$status" -eq 0 ]
    for branch in main master develop; do
        run_pre_push "refs/heads/feature/x ${new} refs/heads/feature/x ${old}" "refs/heads/${branch} ${new} refs/heads/${branch} ${old}"
        [ "$status" -eq 1 ] || { echo "passed: ${branch}"; return 1; }
    done
}

@test "force-push hook: a deletion of a default branch stops, names the ref and the destination, and says whose hand makes it" {
    held_repo
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    for branch in main master develop; do
        run_pre_push "(delete) ${ZERO_SHA} refs/heads/${branch} ${base}"
        [ "$status" -eq 1 ] || { echo "passed: ${branch}"; return 1; }
        [[ "$output" == *"deletes refs/heads/${branch} on ${SYNFORGER_URL}"* ]]
        [[ "$output" == *"--no-verify"* ]]
        [[ "$output" != *'```guard'* ]]
    done
}

@test "force-push hook: a deletion of the branch the remote's HEAD names stops, and of any other branch or a tag passes" {
    held_repo
    mk_repo synforger
    base="$(git rev-parse HEAD)"
    run_pre_push "(delete) ${ZERO_SHA} refs/heads/trunk ${base}" "(delete) ${ZERO_SHA} refs/tags/main ${base}"
    [ "$status" -eq 0 ]
    git update-ref refs/remotes/origin/trunk "${base}"
    git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
    run_pre_push "(delete) ${ZERO_SHA} refs/heads/trunk ${base}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"deletes refs/heads/trunk"* ]]
}

@test "force-push hook: a push that rewrites one default branch and deletes another names both" {
    held_repo
    mk_repo synforger
    rewrite
    run_pre_push "refs/heads/main ${new} refs/heads/main ${old}" "(delete) ${ZERO_SHA} refs/heads/develop ${old}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"rewrites refs/heads/main"* ]]
    [[ "$output" == *"deletes refs/heads/develop"* ]]
}

@test "force-push hook: a deletion of a default branch passes in a repository without order" {
    mk_repo synforger
    run_pre_push "(delete) ${ZERO_SHA} refs/heads/main $(git rev-parse HEAD)"
    [ "$status" -eq 0 ]
}

@test "force-push hook: the branch the remote's HEAD names is a default branch too" {
    held_repo
    mk_repo synforger
    rewrite
    run_pre_push "refs/heads/trunk ${new} refs/heads/trunk ${old}"
    [ "$status" -eq 0 ]
    git update-ref refs/remotes/origin/trunk "${old}"
    git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/trunk
    run_pre_push "refs/heads/trunk ${new} refs/heads/trunk ${old}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"rewrites refs/heads/trunk"* ]]
}
