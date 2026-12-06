#!/usr/bin/env bats
# Behavioural tests for how corpus-scan.py reads a path in a sent line: a path the destination
# repository itself tracks, written as a path, is not compared with the other areas' documents, and
# nothing near it is let through by that.
#
# Every test builds its own areas under $BATS_TEST_TMPDIR -- a company, a client nested inside it,
# a repository of the company that tracks some files (the destination) and a repository outside
# every area that sends to it -- so no operator document is ever read.

load ../../../_internal/helpers

SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
# Two names the repository tracks: one with spaces and brackets (only a backtick span holds it), one
# without. Both are longer than the 40 characters a run of English has to be to count as copied.
SPACED="docs/guide/Manual (JA)/operator-handbook-for-fitting-room.md"
PLAIN="docs/guide/operator-handbook-for-fitting-room-table-of-contents.md"
# A short name, shorter than a run of English: it counts only with the words the client writes round it.
SHORT="docs/Manual (JA).md"
ROUND="before fitting, then check the list"
CLIENT_TEXT="the calibration table reads seventeen at dawn"

setup() {
    setup_words
    export GUARD_CORPUS_MAX_AGE=0          # always rebuild: documents change inside a test
    WORK="${BATS_TEST_TMPDIR}/work"
    SENDER="${BATS_TEST_TMPDIR}/sender"
    CLIENT="${WORK}/clients/acme"
    mkdir -p "${CLIENT}/received" "${GUARD_CONFIG_DIR}"
    # The client's own notes name both files, and say a sentence of their own.
    printf 'open `%s` first, then %s, and note that\n%s\nread `%s` %s\n' "${SPACED}" "${PLAIN}" "${CLIENT_TEXT}" \
        "${SHORT}" "${ROUND}" > "${CLIENT}/received/notes.md"
    printf 'company %s\nclient  %s\n' "${WORK}" "${CLIENT}" > "${GUARD_CONFIG_DIR}/areas.txt"
    # The destination lies in the company, outside the client: the client's text is checked.
    mkdir -p "${WORK}/tools" "${SENDER}"
    git init -q "${SENDER}"
    git -C "${SENDER}" config user.email "${ALLOWED_EMAIL}"
    git -C "${SENDER}" config user.name "Fixture"
    git -C "${SENDER}" config commit.gpgsign false
    cd "${WORK}/tools" || return 1
    git init -q .
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    git remote add origin "${OTHER_URL}"
    mkdir -p "docs/guide/Manual (JA)"
    echo "a manual" > "${SPACED}"
    echo "a table of contents" > "${PLAIN}"
    echo "a short manual" > "${SHORT}"
    echo "a root file" > "the calibration table reads seventeen at dawn"
    git add docs "the calibration table reads seventeen at dawn"
    commit_bypassing_hooks "track the guide"
}

# scan_body <line> -- send one line as the body of a message from the sending repository to the
# destination repository (found by its GitHub address, as a pull request names it).
scan_body() {
    printf '%s\n' "$1" > "${BATS_TEST_TMPDIR}/body.txt"
    run python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/body.txt" --repo "${SENDER}" --dest "${OTHER_URL}"
}

@test "repo paths: a path the destination tracks, written in backticks, is not the client's text" {
    scan_body "fixed a typo in \`${SPACED}\` and in \`${PLAIN}\`"
    [ "$status" -eq 0 ]                                   # a name with spaces and brackets holds as one
}

@test "repo paths: a path the destination tracks, written as one word, is not the client's text" {
    scan_body "fixed a typo in ${PLAIN}."
    [ "$status" -eq 0 ]
    scan_body "(see ${PLAIN}, line 3)"
    [ "$status" -eq 0 ]
}

@test "repo paths: a short tracked name does not join the words round it into a copy" {
    scan_body "read \`${SHORT}\` ${ROUND}"
    [ "$status" -eq 0 ]
    git rm -q --cached "${SHORT}"
    commit_bypassing_hooks "stop tracking the short manual"
    scan_body "read \`${SHORT}\` ${ROUND}"                  # a name the repository does not track
    [ "$status" -eq 1 ]
}

@test "repo paths: the same holds for a message the destination sends to itself, and for a commit to it" {
    printf '%s\n' "fixed a typo in \`${SPACED}\`" > "${BATS_TEST_TMPDIR}/body.txt"
    run python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/body.txt" --repo .
    [ "$status" -eq 0 ]
    printf 'fixed a typo in `%s`\n' "${SPACED}" >> docs/guide/changes.md
    git add docs/guide/changes.md
    commit_bypassing_hooks "note the typo"
    run python3 "${SCAN}" --range HEAD~1..HEAD
    [ "$status" -eq 0 ]
    cd "${SENDER}" || return 1
    echo seed > seed.txt
    git add seed.txt
    commit_bypassing_hooks "seed"
    printf 'fixed a typo in `%s`\n' "${SPACED}" > notes.md
    git add notes.md
    commit_bypassing_hooks "note the typo from outside"
    run python3 "${SCAN}" --range HEAD~1..HEAD --dest "${OTHER_URL}"
    [ "$status" -eq 0 ]
}

@test "repo paths: a name the repository does not track is compared as text" {
    git rm -q --cached "${PLAIN}"
    commit_bypassing_hooks "stop tracking the table of contents"
    scan_body "fixed a typo in ${PLAIN}."
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
    scan_body "fixed a typo in \`docs/guide/Manual (EN)/operator-handbook-for-fitting-room.md\`"
    [ "$status" -eq 1 ]
}

@test "repo paths: a path that is cut, folded or followed by more text is compared as text" {
    local line
    for line in \
        "\`docs/${CLIENT_TEXT}/../guide/operator-handbook-for-fitting-room-table-of-contents.md\`" \
        "docs/${CLIENT_TEXT}/../guide/operator-handbook-for-fitting-room-table-of-contents.md" \
        "docs/${CLIENT_TEXT}/%2e%2e/guide/operator-handbook-for-fitting-room-table-of-contents.md" \
        "\`docs/guide/../guide/Manual (JA)/operator-handbook-for-fitting-room.md\`" \
        "./${PLAIN}" \
        "../tools/${PLAIN}" \
        "old/${PLAIN}" \
        "${PLAIN}#${CLIENT_TEXT}" \
        "${PLAIN}?${CLIENT_TEXT}" \
        "\`${SPACED}" \
        "\`${SPACED} and ${CLIENT_TEXT}\`" \
        "docs/guide/Manual (JA)/operator-handbook-for-fitting-room.md" ; do
        scan_body "fixed a typo in ${line}"
        [ "$status" -eq 1 ] || { echo "not stopped: ${line}"; return 1; }
    done
}

@test "repo paths: the same characters in a sentence, not as a path, are compared as text" {
    scan_body "he said the calibration table reads seventeen at dawn again"
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
    scan_body "the notes say ${CLIENT_TEXT} in \`${PLAIN}\`"
    [ "$status" -eq 1 ]                                   # the path goes, the sentence beside it stays
}

@test "repo paths: a destination with no clone here has no tree to drop a name by" {
    seed_visibility someone/elsewhere private
    printf '%s\n' "fixed a typo in ${PLAIN}." > "${BATS_TEST_TMPDIR}/body.txt"
    run python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/body.txt" --repo "${SENDER}" --dest "git@github.com:someone/elsewhere.git"
    [ "$status" -eq 1 ]                                   # checked against every area, the name is text
    [[ "$output" == *"client text"* ]]
}
