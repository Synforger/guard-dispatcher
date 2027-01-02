#!/usr/bin/env bats
# git-hooks/_internal/staged_places.py through the pre-commit dispatcher: a commit an agent's
# session makes takes no path another tab left in its own work folder.
#
# A fixture repository stands for an agent's checkout: `tiers/<p>` and
# `tiers/<p>/tiers/<s>` are the tabs' work folders, the rest is shared.

load ../../_internal/helpers

setup() {
    setup_words
    mk_repo other
    REPO="$(pwd -P)"
    mkdir -p tiers/alpha/tiers/one tiers/alpha/tiers/two tiers/beta rules "${GUARD_CONFIG_DIR}"
    printf '%s\n' "# the tabs' work folders" "${REPO}/tiers/*" "${REPO}/tiers/*/**/tiers/*" \
        > "${GUARD_CONFIG_DIR}/work-folders.txt"
    export GUARD_WORK_FOLDER="${REPO}/tiers/alpha/tiers/one"
}

# commit <git commit words...>: a real commit through the guard's hooks, so the hook reads the
# command it runs under. commit_here runs one without `run`, commit_unguarded one with no hooks.
commit() {
    run git -c core.hooksPath="${GUARD_ROOT}/git-hooks" commit -q -m "notes" "$@"
}

commit_here() {
    local words=()
    if [ "${1:-}" = "-C" ]; then
        words=(-C "$2")
        shift 2
    fi
    git -c core.hooksPath="${GUARD_ROOT}/git-hooks" "${words[@]}" commit -q -m "notes" "$@"
}

commit_unguarded() {
    git -c core.hooksPath=/dev/null commit -q -m "seed"
}

set_scope() {
    git config guard.scope "$1"
}

stage() {
    local path
    for path in "$@"; do
        echo "notes" > "${path}"
        git add -- "${path}"
    done
}

@test "staged places: a path another tab left in its work folder stops the commit, and is named" {
    stage tiers/alpha/tiers/one/journal.md tiers/beta/picture.md tiers/alpha/tiers/two/memo.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"tiers/beta/picture.md lies in another tab's work folder ${REPO}/tiers/beta"* ]]
    [[ "$output" == *"tiers/alpha/tiers/two/memo.md lies in another tab's work folder"* ]]
    [[ "$output" != *"tiers/one/journal.md lies"* ]]
}

@test "staged places: a session whose tier was renamed commits under the new name, and no other tab's" {
    export AGENT_PLATFORM_ROOT="${BATS_TEST_TMPDIR}/platform"
    local data="${AGENT_PLATFORM_ROOT}/state/claude-pwa-client/data"
    mkdir -p "${data}"
    printf '{"%s": [[["tiers/alpha/tiers/one", "tiers/alpha/tiers/renamed"]]]}' "${REPO}" > "${data}/tier_moves.json"
    mv tiers/alpha/tiers/one tiers/alpha/tiers/renamed
    stage tiers/alpha/tiers/renamed/journal.md
    run_pre_commit
    [ "$status" -eq 0 ]
    stage tiers/beta/picture.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"tiers/beta/picture.md lies in another tab's work folder"* ]]
    [[ "$output" != *"tiers/renamed/journal.md lies"* ]]
}

@test "staged places: the session's own folder and shared files pass" {
    stage tiers/alpha/tiers/one/journal.md rules/always.md
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "staged places: a file of the tier above or below passes when the commit names it" {
    mkdir -p tiers/alpha/tiers/one/tiers/deeper
    stage tiers/alpha/tiers/one/journal.md tiers/alpha/vision.md \
        tiers/alpha/tiers/one/tiers/deeper/notes.md
    commit -- tiers/alpha/tiers/one/journal.md tiers/alpha/vision.md \
        tiers/alpha/tiers/one/tiers/deeper/notes.md
    [ "$status" -eq 0 ]
    [ -z "$(git status --porcelain -- tiers)" ]
}

@test "staged places: the names are read from where git stands, -C included" {
    stage tiers/alpha/vision.md
    (cd tiers/alpha/tiers && commit_here -- ../vision.md)
    echo "more" > tiers/alpha/vision.md
    git add tiers/alpha/vision.md
    commit_here -C tiers -- alpha/vision.md
    [ -z "$(git status --porcelain -- tiers)" ]
}

@test "staged places: a named file with a space in its name passes" {
    stage "tiers/alpha/the notes.md"
    commit -- "tiers/alpha/the notes.md"
    [ "$status" -eq 0 ]
}

@test "staged places: a change another tab staged in the tier above or below stops a commit that does not name it" {
    stage tiers/alpha/vision.md
    echo "mine" > tiers/alpha/tiers/one/journal.md
    git add tiers/alpha/tiers/one/journal.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/alpha/vision.md lies in the work folder ${REPO}/tiers/alpha, a tier above or below"* ]]
    [[ "$output" != *"journal.md lies"* ]]
}

@test "staged places: a removal another tab staged in the tier above stops a commit that does not name it" {
    stage tiers/alpha/old.md
    commit_unguarded
    git rm -q tiers/alpha/old.md
    echo "mine" > tiers/alpha/tiers/one/journal.md
    git add tiers/alpha/tiers/one/journal.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/alpha/old.md lies in the work folder"* ]]
}

@test "staged places: a folder or -a does not name the files of another tier inside it" {
    mkdir -p tiers/alpha/tiers/one/tiers/deeper
    stage tiers/alpha/tiers/one/tiers/deeper/notes.md
    commit -- tiers/alpha/tiers/one
    [ "$status" -ne 0 ]
    [[ "$output" == *"deeper/notes.md lies in the work folder"* ]]
    commit -a
    [ "$status" -ne 0 ]
}

@test "staged places: a file of a tier beside stops the commit even when named" {
    stage tiers/beta/picture.md
    commit -- tiers/beta/picture.md
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/beta/picture.md lies in another tab's work folder"* ]]
}

@test "staged places: in a tree of tiers three deep, each tier's tab commits its own folder, and another tier's or a tab beside stops it" {
    # A tier, the tiers in it and the tiers in those, beside a tier with one level and another with none below it.
    mkdir -p tiers/acme/tiers/dev/tiers/one tiers/acme/tiers/dev/tiers/two tiers/home/tiers/tools tiers/other
    local folder
    for folder in tiers/acme tiers/acme/tiers/dev tiers/acme/tiers/dev/tiers/one tiers/home/tiers/tools tiers/other; do
        export GUARD_WORK_FOLDER="${REPO}/${folder}"
        stage "${folder}/notes.md"
        commit
        [ "$status" -eq 0 ] || { echo "refused in ${folder}: ${output}"; return 1; }
    done
    export GUARD_WORK_FOLDER="${REPO}/tiers/acme/tiers/dev/tiers/one"
    stage tiers/acme/tiers/dev/tiers/two/memo.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"memo.md lies in another tab's work folder ${REPO}/tiers/acme/tiers/dev/tiers/two"* ]]
    git reset -q
    stage tiers/acme/vision.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/acme/vision.md lies in the work folder ${REPO}/tiers/acme, a tier above or below"* ]]
}

@test "staged places: in another worktree of the repository, the session's folder is the same place there" {
    local base
    base="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/agent"
    mkdir -p "${base}/tiers/alpha/tiers/one" "${base}/tiers/alpha/tiers/two"
    printf '%s\n' "${base}/tiers/*" "${base}/tiers/*/**/tiers/*" > "${GUARD_CONFIG_DIR}/work-folders.txt"
    export GUARD_WORK_FOLDER="${base}/tiers/alpha/tiers/one"
    cd "${base}/tiers/alpha"
    git init -q
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    echo "seed" > tiers/one/seed.md
    git add tiers/one/seed.md
    commit_unguarded
    git worktree add -q ../alpha-wt-x -b child/x
    cd ../alpha-wt-x
    stage tiers/one/notes.md
    commit -- tiers/one/notes.md
    [ "$status" -eq 0 ]
    mkdir -p tiers/two
    stage tiers/two/memo.md
    commit -- tiers/two/memo.md
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/two/memo.md lies in another tab's work folder ${base}/tiers/alpha/tiers/two"* ]]
}

# cut_tier_worktree: a child's worktree of the agent's repository, cut inside the tier's folder at
# tiers/alpha/_wt/fix (the tree inside it repeats the agent's, below the tier's folder), with the
# session working in tiers/alpha; cd into it.
cut_tier_worktree() {
    export GUARD_WORK_FOLDER="${REPO}/tiers/alpha"
    stage tiers/alpha/vision.md tiers/beta/picture.md rules/always.md
    commit_unguarded
    git worktree add -q tiers/alpha/_wt/fix -b child/fix
    cd tiers/alpha/_wt/fix
}

# change <path...>: append to files the fixture already holds, and stage them.
change() {
    local path
    for path in "$@"; do
        echo "more" >> "${path}"
        git add -- "${path}"
    done
}

@test "staged places: in a worktree cut inside the tier's own folder, the tier's and shared files pass unnamed" {
    cut_tier_worktree
    change tiers/alpha/vision.md rules/always.md
    commit
    [ "$status" -eq 0 ] || { echo "refused: ${output}"; return 1; }
    mkdir -p tiers/alpha/tiers/one
    stage tiers/alpha/tiers/one/notes.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/one/notes.md lies in the work folder ${REPO}/tiers/alpha/tiers/one, a tier above or below"* ]]
    commit -- tiers/alpha/tiers/one/notes.md
    [ "$status" -eq 0 ]
}

@test "staged places: in a worktree cut inside the tier's own folder, a file of a tier beside stops even when named" {
    cut_tier_worktree
    change tiers/beta/picture.md
    commit -- tiers/beta/picture.md
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/beta/picture.md lies in another tab's work folder ${REPO}/tiers/beta"* ]]
}

@test "staged places: an exempt repository is judged too" {
    set_scope exempt
    stage tiers/beta/picture.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"tiers/beta/picture.md lies in another tab's work folder"* ]]
}

@test "staged places: a removed file of another tab stops the commit too" {
    stage tiers/beta/picture.md
    git -c core.hooksPath=/dev/null commit -q -m "beta's picture"
    git rm -q tiers/beta/picture.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"tiers/beta/picture.md lies in another tab's work folder"* ]]
}

@test "staged places: a commit with no work folder named, or no work-folders.txt, is not judged" {
    stage tiers/beta/picture.md
    GUARD_WORK_FOLDER="" run_pre_commit
    [ "$status" -eq 0 ]
    rm "${GUARD_CONFIG_DIR}/work-folders.txt"
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "staged places: the normal tier, working at the checkout's top, takes every path it names" {
    export GUARD_WORK_FOLDER="${REPO}"
    stage tiers/beta/picture.md tiers/alpha/tiers/two/memo.md
    commit -- tiers/beta/picture.md tiers/alpha/tiers/two/memo.md
    [ "$status" -eq 0 ]
    stage tiers/beta/more.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"tiers/beta/more.md lies in the work folder"* ]]
}

@test "staged places: what reads the commit's command is loaded only where a staged path is looked up in it" {
    stage tiers/alpha/tiers/one/journal.md
    PYTHONPROFILEIMPORTTIME=1 run_pre_commit
    [ "$status" -eq 0 ]
    [[ "$output" == *"| staged_places"* ]]
    [[ "$output" != *"commit_command"* ]] || return 1
    stage tiers/alpha/vision.md
    PYTHONPROFILEIMPORTTIME=1 run_pre_commit
    [[ "$output" == *"commit_command"* ]]
}
