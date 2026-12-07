#!/usr/bin/env bats
# git-hooks/_internal/staged_places.py through the pre-commit dispatcher: a commit an agent's
# session makes takes no path another tab left in its own work folder.
#
# A fixture repository stands for an agent's checkout: `projects/<p>` and
# `projects/<p>/subprojects/<s>` are the tabs' work folders, the rest is shared.

load ../../_internal/helpers

setup() {
    setup_words
    mk_repo other
    REPO="$(pwd -P)"
    mkdir -p projects/alpha/subprojects/one projects/alpha/subprojects/two projects/beta rules "${GUARD_CONFIG_DIR}"
    printf '%s\n' "# the tabs' work folders" "${REPO}/projects/*" "${REPO}/projects/*/**/subprojects/*" \
        > "${GUARD_CONFIG_DIR}/work-folders.txt"
    export GUARD_WORK_FOLDER="${REPO}/projects/alpha/subprojects/one"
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
    stage projects/alpha/subprojects/one/journal.md projects/beta/picture.md projects/alpha/subprojects/two/memo.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"projects/beta/picture.md lies in another tab's work folder ${REPO}/projects/beta"* ]]
    [[ "$output" == *"projects/alpha/subprojects/two/memo.md lies in another tab's work folder"* ]]
    [[ "$output" != *"subprojects/one/journal.md lies"* ]]
}

@test "staged places: the session's own folder and shared files pass" {
    stage projects/alpha/subprojects/one/journal.md rules/always.md
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "staged places: a file of the tier above or below passes when the commit names it" {
    mkdir -p projects/alpha/subprojects/one/subprojects/deeper
    stage projects/alpha/subprojects/one/journal.md projects/alpha/vision.md \
        projects/alpha/subprojects/one/subprojects/deeper/notes.md
    commit -- projects/alpha/subprojects/one/journal.md projects/alpha/vision.md \
        projects/alpha/subprojects/one/subprojects/deeper/notes.md
    [ "$status" -eq 0 ]
    [ -z "$(git status --porcelain -- projects)" ]
}

@test "staged places: the names are read from where git stands, -C included" {
    stage projects/alpha/vision.md
    (cd projects/alpha/subprojects && commit_here -- ../vision.md)
    echo "more" > projects/alpha/vision.md
    git add projects/alpha/vision.md
    commit_here -C projects -- alpha/vision.md
    [ -z "$(git status --porcelain -- projects)" ]
}

@test "staged places: a named file with a space in its name passes" {
    stage "projects/alpha/the notes.md"
    commit -- "projects/alpha/the notes.md"
    [ "$status" -eq 0 ]
}

@test "staged places: a change another tab staged in the tier above or below stops a commit that does not name it" {
    stage projects/alpha/vision.md
    echo "mine" > projects/alpha/subprojects/one/journal.md
    git add projects/alpha/subprojects/one/journal.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"projects/alpha/vision.md lies in the work folder ${REPO}/projects/alpha, a tier above or below"* ]]
    [[ "$output" != *"journal.md lies"* ]]
}

@test "staged places: a removal another tab staged in the tier above stops a commit that does not name it" {
    stage projects/alpha/old.md
    commit_unguarded
    git rm -q projects/alpha/old.md
    echo "mine" > projects/alpha/subprojects/one/journal.md
    git add projects/alpha/subprojects/one/journal.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"projects/alpha/old.md lies in the work folder"* ]]
}

@test "staged places: a folder or -a does not name the files of another tier inside it" {
    mkdir -p projects/alpha/subprojects/one/subprojects/deeper
    stage projects/alpha/subprojects/one/subprojects/deeper/notes.md
    commit -- projects/alpha/subprojects/one
    [ "$status" -ne 0 ]
    [[ "$output" == *"deeper/notes.md lies in the work folder"* ]]
    commit -a
    [ "$status" -ne 0 ]
}

@test "staged places: a file of a tier beside stops the commit even when named" {
    stage projects/beta/picture.md
    commit -- projects/beta/picture.md
    [ "$status" -ne 0 ]
    [[ "$output" == *"projects/beta/picture.md lies in another tab's work folder"* ]]
}

@test "staged places: in a tree of orgs, each tier's tab commits its own folder, and another tier's or a tab beside stops it" {
    # The agent's tree with orgs: an org, its projects and their subprojects, beside the root projects/ another agent keeps.
    mkdir -p orgs/acme/projects/dev/subprojects/one orgs/acme/projects/dev/subprojects/two \
        orgs/home/projects/tools projects/other
    printf '%s\n' "${REPO}/projects/*" "${REPO}/projects/*/**/subprojects/*" "${REPO}/orgs/*" \
        "${REPO}/orgs/*/projects/*" "${REPO}/orgs/*/projects/*/**/subprojects/*" > "${GUARD_CONFIG_DIR}/work-folders.txt"
    local folder
    for folder in orgs/acme orgs/acme/projects/dev orgs/acme/projects/dev/subprojects/one orgs/home/projects/tools \
                  projects/other; do
        export GUARD_WORK_FOLDER="${REPO}/${folder}"
        stage "${folder}/notes.md"
        commit
        [ "$status" -eq 0 ] || { echo "refused in ${folder}: ${output}"; return 1; }
    done
    export GUARD_WORK_FOLDER="${REPO}/orgs/acme/projects/dev/subprojects/one"
    stage orgs/acme/projects/dev/subprojects/two/memo.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"memo.md lies in another tab's work folder ${REPO}/orgs/acme/projects/dev/subprojects/two"* ]]
    git reset -q
    stage orgs/acme/vision.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"orgs/acme/vision.md lies in the work folder ${REPO}/orgs/acme, a tier above or below"* ]]
}

@test "staged places: in another worktree of the repository, the session's folder is the same place there" {
    local base
    base="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/agent"
    mkdir -p "${base}/projects/alpha/subprojects/one" "${base}/projects/alpha/subprojects/two"
    printf '%s\n' "${base}/projects/*" "${base}/projects/*/**/subprojects/*" > "${GUARD_CONFIG_DIR}/work-folders.txt"
    export GUARD_WORK_FOLDER="${base}/projects/alpha/subprojects/one"
    cd "${base}/projects/alpha"
    git init -q
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    echo "seed" > subprojects/one/seed.md
    git add subprojects/one/seed.md
    commit_unguarded
    git worktree add -q ../alpha-wt-x -b child/x
    cd ../alpha-wt-x
    stage subprojects/one/notes.md
    commit -- subprojects/one/notes.md
    [ "$status" -eq 0 ]
    mkdir -p subprojects/two
    stage subprojects/two/memo.md
    commit -- subprojects/two/memo.md
    [ "$status" -ne 0 ]
    [[ "$output" == *"subprojects/two/memo.md lies in another tab's work folder ${base}/projects/alpha/subprojects/two"* ]]
}

# cut_tier_worktree: a child's worktree of the agent's repository, cut inside the tier's folder at
# projects/alpha/_wt/fix (the tree inside it repeats the agent's, below the tier's folder), with the
# session working in projects/alpha; cd into it.
cut_tier_worktree() {
    export GUARD_WORK_FOLDER="${REPO}/projects/alpha"
    stage projects/alpha/vision.md projects/beta/picture.md rules/always.md
    commit_unguarded
    git worktree add -q projects/alpha/_wt/fix -b child/fix
    cd projects/alpha/_wt/fix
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
    change projects/alpha/vision.md rules/always.md
    commit
    [ "$status" -eq 0 ] || { echo "refused: ${output}"; return 1; }
    mkdir -p projects/alpha/subprojects/one
    stage projects/alpha/subprojects/one/notes.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"subprojects/one/notes.md lies in the work folder ${REPO}/projects/alpha/subprojects/one, a tier above or below"* ]]
    commit -- projects/alpha/subprojects/one/notes.md
    [ "$status" -eq 0 ]
}

@test "staged places: in a worktree cut inside the tier's own folder, a file of a tier beside stops even when named" {
    cut_tier_worktree
    change projects/beta/picture.md
    commit -- projects/beta/picture.md
    [ "$status" -ne 0 ]
    [[ "$output" == *"projects/beta/picture.md lies in another tab's work folder ${REPO}/projects/beta"* ]]
}

@test "staged places: an exempt repository is judged too" {
    set_scope exempt
    stage projects/beta/picture.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"projects/beta/picture.md lies in another tab's work folder"* ]]
}

@test "staged places: a removed file of another tab stops the commit too" {
    stage projects/beta/picture.md
    git -c core.hooksPath=/dev/null commit -q -m "beta's picture"
    git rm -q projects/beta/picture.md
    run_pre_commit
    [ "$status" -eq 1 ]
    [[ "$output" == *"projects/beta/picture.md lies in another tab's work folder"* ]]
}

@test "staged places: a commit with no work folder named, or no work-folders.txt, is not judged" {
    stage projects/beta/picture.md
    GUARD_WORK_FOLDER="" run_pre_commit
    [ "$status" -eq 0 ]
    rm "${GUARD_CONFIG_DIR}/work-folders.txt"
    run_pre_commit
    [ "$status" -eq 0 ]
}

@test "staged places: the normal tier, working at the checkout's top, takes every path it names" {
    export GUARD_WORK_FOLDER="${REPO}"
    stage projects/beta/picture.md projects/alpha/subprojects/two/memo.md
    commit -- projects/beta/picture.md projects/alpha/subprojects/two/memo.md
    [ "$status" -eq 0 ]
    stage projects/beta/more.md
    commit
    [ "$status" -ne 0 ]
    [[ "$output" == *"projects/beta/more.md lies in the work folder"* ]]
}
