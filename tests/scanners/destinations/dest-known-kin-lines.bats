#!/usr/bin/env bats
# scanners/destinations/dest-known.py (kin_lines) through corpus-scan.py --range --dest: a line a commit adds that the
# commit a remote of the destination's boundary holds under another hash (a history cut out of it) adds too is not
# compared with the areas' documents again; a line the cut made new, and a commit no declared remote holds, still are.
# The remote is a bare repository of the test folder that an `ssh` first in PATH serves; the areas are the fixtures
# shared with the corpus-scan test files.

load ../../_internal/helpers
load ../corpus/_internal/corpus-scan

SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
NEW_COMPANY_TEXT="the cutting rig is serviced before the weekly planning round"

# cut_commit <tree> <parent> — the commit a colleague's history cut out of `lib` carries: who, when and what are
# fixed, so the same arguments with another tree are the same commit under a new hash.
cut_commit() {
    GIT_AUTHOR_NAME=Colleague GIT_AUTHOR_EMAIL=colleague@example.com GIT_AUTHOR_DATE="1700000000 +0900" \
        GIT_COMMITTER_NAME=Colleague GIT_COMMITTER_EMAIL=colleague@example.com GIT_COMMITTER_DATE="1700000100 +0900" \
        git commit-tree "$1" -p "$2" -m "feat: shared notes"
}

# tree_of <path> <text>... — the tree of the seed plus a file <path> of the given lines.
tree_of() {
    local path="$1"
    shift
    mkdir -p "$(dirname "${path}")"
    printf '%s\n' "$@" > "${path}"
    git add "${path}"
    git write-tree
    git rm -q --cached "${path}"
    rm -f "${path}"
}

# kin_remote <slug> <destinations> — the destination is acme/app, cloned nowhere; a remote `lib` of <slug> holds
# the colleague's commit `${held}` (it adds the company's sentence) in a bare repository an `ssh` serves. Sets seed
# and held. <destinations> is the content of destinations.txt.
kin_remote() {
    printf '%s\n' "$2" > "${GUARD_CONFIG_DIR}/destinations.txt"
    seed_visibility acme/app private
    seed_visibility "$1" private
    mk_clone_at "${BATS_TEST_TMPDIR}/outside/app" acme/app
    seed="$(git rev-parse HEAD)"
    bare="${BATS_TEST_TMPDIR}/lib.git"
    git init -q --bare "${bare}"
    mkdir -p "${BATS_TEST_TMPDIR}/bin"
    printf '#!/bin/sh\ncase "$*" in *%s*) exec "%s/git-upload-pack" "%s" ;; *) exit 1 ;; esac\n' \
        "$1" "$(git --exec-path)" "${bare}" > "${BATS_TEST_TMPDIR}/bin/ssh"
    chmod +x "${BATS_TEST_TMPDIR}/bin/ssh"
    export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}"
    held="$(cut_commit "$(tree_of shared.txt "${COMPANY_TEXT}")" "${seed}")"
    git -c core.hooksPath=/dev/null push -q "${bare}" "${held}:refs/heads/develop"
    git remote add lib "git@github.com:$1.git"
}

# scan_sent <rev> — the scan of what a push of <rev> to the destination sends.
scan_sent() {
    run python3 "${SCAN}" --range "${seed}..$1" --dest git@github.com:acme/app.git
}

@test "dest-known: a commit cut out of one a remote of the boundary holds adds no line the boundary's own document holds" {
    kin_remote acme/lib $'repo:acme/* client'
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    [ "${cut}" != "${held}" ]
    scan_sent "${cut}"
    [ "$status" -eq 0 ]
    [[ "$output" == *"1 lines a remote of the destination's boundary already holds"* ]]
}

@test "dest-known: a line the cut made new is compared, though the commit holds the others" {
    kin_remote acme/lib $'repo:acme/* client'
    printf '%s\n' "${NEW_COMPANY_TEXT}" >> "${WORK}/meetings/plan.md"
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}" "${NEW_COMPANY_TEXT}")" "${seed}")"
    scan_sent "${cut}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
    [[ "$output" == *"${NEW_COMPANY_TEXT:0:30}"* ]]
    [[ "$output" != *"${COMPANY_TEXT:0:30}"* ]]
}

@test "dest-known: a commit only a remote declared outside holds is compared" {
    kin_remote acme/lib $'repo:acme/app client\nrepo:acme/lib outside'
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    scan_sent "${cut}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "dest-known: a commit only a remote declared nowhere holds is compared" {
    kin_remote other/lib $'repo:acme/* client'
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    scan_sent "${cut}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "dest-known: a remote of the boundary that does not answer leaves every line compared" {
    kin_remote acme/lib $'repo:acme/* client'
    printf '#!/bin/sh\nexit 1\n' > "${BATS_TEST_TMPDIR}/bin/ssh"
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    scan_sent "${cut}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "dest-known: a public destination compares every line, whatever repo: line puts it in the boundary" {
    kin_remote acme/lib $'repo:acme/* client'
    seed_visibility acme/app public
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    scan_sent "${cut}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "dest-known: the identity check takes no author of a remote of the boundary for a public destination" {
    kin_remote acme/lib $'repo:acme/* client'
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    run python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" addresses "" git@github.com:acme/app.git "${seed}..${cut}"
    [ "$status" -eq 0 ]
    [[ "$output" != *"colleague@example.com"* ]]
    seed_visibility acme/app public
    run python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" addresses "" git@github.com:acme/app.git "${seed}..${cut}"
    [ "$status" -eq 0 ]
    [[ "$output" == *"colleague@example.com"* ]]
}
