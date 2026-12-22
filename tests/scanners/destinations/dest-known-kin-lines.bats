#!/usr/bin/env bats
# scanners/destinations/dest-known.py (`kin`) through corpus-scan.py --range and anon-audit-deep.sh --range: of a commit
# a remote of the destination's boundary holds under another hash (a history cut out of it) a line it adds that the
# original adds too is not compared with the areas' documents, nor word-scanned; its text and its author and committer
# are not word-scanned either. A line the cut made new, and a commit no declared remote holds, still are.
# The remote is a bare repository of the test folder that an `ssh` first in PATH serves; the areas are the fixtures
# shared with the corpus-scan test files. What pre-push does is `kin` once and GUARD_DEST_KIN handed to the checks.

load ../../_internal/helpers
load ../corpus/_internal/corpus-scan

SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
NEW_COMPANY_TEXT="the cutting rig is serviced before the weekly planning round"

# cut_commit <tree> <parent> — the commit a colleague's history cut out of `lib` carries: who, when and what are
# fixed, so the same arguments with another tree are the same commit under a new hash.
# CUT_NAME names the author and committer, CUT_MESSAGE the text.
cut_commit() {
    GIT_AUTHOR_NAME="${CUT_NAME:-Colleague}" GIT_AUTHOR_EMAIL=colleague@example.com GIT_AUTHOR_DATE="1700000000 +0900" \
        GIT_COMMITTER_NAME="${CUT_NAME:-Colleague}" GIT_COMMITTER_EMAIL=colleague@example.com GIT_COMMITTER_DATE="1700000100 +0900" \
        git commit-tree "$1" -p "$2" -m "${CUT_MESSAGE:-feat: shared notes}"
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
# the colleague's commit `${held}` (it adds the company's sentence, or ${HELD_TEXT}) in a bare repository an `ssh` serves. Sets seed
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
    held="$(cut_commit "$(tree_of shared.txt "${HELD_TEXT:-${COMPANY_TEXT}}")" "${seed}")"
    git -c core.hooksPath=/dev/null push -q "${bare}" "${held}:refs/heads/develop"
    git remote add lib "git@github.com:$1.git"
}

# ask_kin <rev> — what pre-push does for a rewrite: `kin` once over what <rev> sends, and the file's path
# handed to the checks as GUARD_DEST_KIN.
ask_kin() {
    GUARD_DEST_KIN="$(python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" kin git@github.com:acme/app.git "${seed}..$1")"
    export GUARD_DEST_KIN
}

# scan_sent <rev> — the scan of what a push of <rev> to the destination sends.
scan_sent() {
    ask_kin "$1"
    run python3 "${SCAN}" --range "${seed}..$1" --dest git@github.com:acme/app.git
}

# audit_sent <rev> — the deep audit of what a push of <rev> to the destination sends.
audit_sent() {
    ask_kin "$1"
    run bash "${GUARD_ROOT}/scanners/words/anon-audit-deep.sh" --range "${seed}..$1" --dest git@github.com:acme/app.git
}

# word_cut <tree-lines...> — the cut of the held commit that carries the word in its line, its text and its author
# (set before kin_remote through HELD_TEXT, CUT_NAME and CUT_MESSAGE), with <tree-lines> as the file's lines.
word_cut() {
    cut_commit "$(tree_of notes/shared.txt "$@")" "${seed}"
}

# word_original — what a remote of the boundary holds that the deep audit would count three times (a line, a text,
# an author), as the word of the list.
word_original() {
    HELD_TEXT="shared ${SENTINEL} notes"
    CUT_NAME="Colleague ${SENTINEL}"
    CUT_MESSAGE="feat: ${SENTINEL} notes"
    export CUT_NAME CUT_MESSAGE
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

@test "dest-known: a remote of the boundary that does not answer is named, and one that answers is not" {
    kin_remote acme/lib $'repo:acme/* client'
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    run python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" kin git@github.com:acme/app.git "${seed}..${cut}"
    [ "$status" -eq 0 ]
    [[ "$output" != *"acme/lib.git, a remote of the destination's boundary, did not answer"* ]]
    printf '#!/bin/sh\necho "ERROR: Repository not found." >&2\necho "and the rest of the message" >&2\nexit 1\n' \
        > "${BATS_TEST_TMPDIR}/bin/ssh"
    run python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" kin git@github.com:acme/app.git "${seed}..${cut}"
    [ "$status" -eq 0 ]
    [[ "$output" == *"git@github.com:acme/lib.git, a remote of the destination's boundary, did not answer git ls-remote"* ]]
    [[ "$output" == *"ERROR: Repository not found."* ]]
    [[ "$output" == *"every line, text and author is judged"* ]]
}

@test "dest-known: the deep audit counts no word of a commit a remote of the boundary holds, in its lines, text or author" {
    word_original
    kin_remote acme/lib $'repo:acme/* client'
    cut="$(word_cut "${HELD_TEXT}")"
    audit_sent "${cut}"
    [ "$status" -eq 0 ]
    [[ "$output" != *"hit(s)"* ]]
}

@test "dest-known: the deep audit counts a word the cut added, though the commit's text and author are the original's" {
    word_original
    kin_remote acme/lib $'repo:acme/* client'
    cut="$(word_cut "${HELD_TEXT}" "new ${SENTINEL} line")"
    audit_sent "${cut}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"git history blob: 1 hit(s)"* ]]
    [[ "$output" != *"commit messages: 1 hit(s)"* ]]
    [[ "$output" != *"author/committer: 1 hit(s)"* ]]
}

@test "dest-known: the deep audit counts every word of a commit only a remote declared outside or nowhere holds" {
    word_original
    for declared in $'repo:acme/app client\nrepo:acme/lib outside' $'repo:acme/app client'; do
        # each pass builds the destination's clone and the remote anew
        cd "${BATS_TEST_TMPDIR}" && rm -rf "${BATS_TEST_TMPDIR}/outside" "${BATS_TEST_TMPDIR}/lib.git"
        kin_remote acme/lib "${declared}"
        cut="$(word_cut "${HELD_TEXT}")"
        audit_sent "${cut}"
        [ "$status" -eq 1 ]
        [[ "$output" == *"git history blob: 1 hit(s)"* ]]
        [[ "$output" == *"commit messages: 1 hit(s)"* ]]
        [[ "$output" == *"author/committer: 1 hit(s)"* ]]
    done
}

@test "dest-known: a file GUARD_DEST_KIN names that cannot be read leaves out nothing, and says so" {
    word_original
    kin_remote acme/lib $'repo:acme/* client'
    cut="$(word_cut "${HELD_TEXT}")"
    ask_kin "${cut}"
    printf 'not json' > "${GUARD_DEST_KIN}"
    run bash "${GUARD_ROOT}/scanners/words/anon-audit-deep.sh" --range "${seed}..${cut}" --dest git@github.com:acme/app.git
    [ "$status" -eq 1 ]
    [[ "$output" == *"cannot be read: nothing is left out"* ]]
    [[ "$output" == *"git history blob: 1 hit(s)"* ]]
}

@test "dest-known: a rewrite asks the remotes once for every check, and the identity check asks for itself only without the file" {
    kin_remote acme/lib $'repo:acme/* client'
    log="${BATS_TEST_TMPDIR}/asked"
    # only the question to acme/lib is answered and counted: the destination itself is asked too, and has nothing
    printf '#!/bin/sh\ncase "$*" in *acme/lib*) echo asked >> "%s"; exec "%s/git-upload-pack" "%s" ;; *) exit 1 ;; esac\n' \
        "${log}" "$(git --exec-path)" "${bare}" > "${BATS_TEST_TMPDIR}/bin/ssh"
    cut="$(cut_commit "$(tree_of notes/shared.txt "${COMPANY_TEXT}")" "${seed}")"
    # a rewrite: one question, and the identity check reads the answer's file and asks no more
    ask_kin "${cut}"
    [ "$(wc -l < "${log}")" -eq 1 ]
    run python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" addresses "" git@github.com:acme/app.git "${seed}..${cut}"
    [ "$status" -eq 0 ]
    [ "$(wc -l < "${log}")" -eq 1 ]
    # without the file the identity check asks for itself, as it did before
    unset GUARD_DEST_KIN
    run python3 "${GUARD_ROOT}/scanners/destinations/dest-known.py" addresses "" git@github.com:acme/app.git "${seed}..${cut}"
    [ "$(wc -l < "${log}")" -eq 2 ]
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
