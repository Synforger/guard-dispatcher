#!/usr/bin/env bats
# Behavioural tests for how corpus-scan.py reads a path in a sent line: a path the destination
# repository itself tracks, written as a path, is not compared with the other areas' documents, and
# nothing near it is let through by that.
#
# The names come from the commit the destination's remote answers now, not from the sender's index
# or its remote-tracking refs, which a sending agent can add to: a sentence of the client's document
# added there as a name must still be compared as text.
#
# Every test builds its own areas under $BATS_TEST_TMPDIR -- a company, a client nested inside it,
# a repository of the company that tracks some files (the destination) with a bare repository as its
# remote, and a repository outside every area that sends to it -- so no operator document is ever read.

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
# A sentence of the client's document that no file of the destination is called: a name made of it
# is what a sending agent adds to its own index.
HIDDEN="the supplier schedule for the northern depot was moved to thursday afternoon after the audit"

setup() {
    setup_words
    export GUARD_CORPUS_MAX_AGE=0          # always rebuild: documents change inside a test
    WORK="${BATS_TEST_TMPDIR}/work"
    SENDER="${BATS_TEST_TMPDIR}/sender"
    CLIENT="${WORK}/clients/acme"
    mkdir -p "${CLIENT}/received" "${GUARD_CONFIG_DIR}"
    # The client's own notes name both files, and say a sentence of their own.
    printf 'open `%s` first, then %s, and note that\n%s\nread `%s` %s\n%s\n' "${SPACED}" "${PLAIN}" "${CLIENT_TEXT}" \
        "${SHORT}" "${ROUND}" "${HIDDEN}" > "${CLIENT}/received/notes.md"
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
    # The GitHub address is served from a bare repository: ssh is a script that runs the remote command
    # in a folder of bare repositories, so a clone's address stays the GitHub one it is found by.
    GITHUB="${BATS_TEST_TMPDIR}/github"
    REMOTE="${GITHUB}/someone-else/fixture-repo.git"
    mkdir -p "${GITHUB}/someone-else"
    git init -q --bare -b main "${REMOTE}"
    printf '#!/bin/sh\nfor last; do :; done\ncd "%s" && exec sh -c "$last"\n' "${GITHUB}" > "${BATS_TEST_TMPDIR}/ssh"
    chmod +x "${BATS_TEST_TMPDIR}/ssh"
    export GIT_SSH_COMMAND="${BATS_TEST_TMPDIR}/ssh"
    export GIT_ALLOW_PROTOCOL=file:ssh
    git remote add origin "${OTHER_URL}"
    mkdir -p "docs/guide/Manual (JA)"
    echo "a manual" > "${SPACED}"
    echo "a table of contents" > "${PLAIN}"
    echo "a short manual" > "${SHORT}"
    echo "a root file" > "the calibration table reads seventeen at dawn"
    git add docs "the calibration table reads seventeen at dawn"
    commit_bypassing_hooks "track the guide"
    git push -q origin HEAD:refs/heads/main
}

# publish <message> -- commit what is staged and push it, as the destination's own change.
publish() {
    commit_bypassing_hooks "$1"
    git push -q origin HEAD:refs/heads/main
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
    publish "stop tracking the short manual"
    scan_body "read \`${SHORT}\` ${ROUND}"                  # a name the repository does not track
    [ "$status" -eq 1 ]
}

@test "repo paths: the same holds for a message the destination sends to itself, and for a commit to it" {
    printf '%s\n' "fixed a typo in \`${SPACED}\`" > "${BATS_TEST_TMPDIR}/body.txt"
    run python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/body.txt" --repo . --dest "${OTHER_URL}"
    [ "$status" -eq 0 ]
    printf 'fixed a typo in `%s`\n' "${SPACED}" >> docs/guide/changes.md
    git add docs/guide/changes.md
    commit_bypassing_hooks "note the typo"
    run python3 "${SCAN}" --range HEAD~1..HEAD --dest "${OTHER_URL}"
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
    publish "stop tracking the table of contents"
    scan_body "fixed a typo in ${PLAIN}."
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
    scan_body "fixed a typo in \`docs/guide/Manual (EN)/operator-handbook-for-fitting-room.md\`"
    [ "$status" -eq 1 ]
}

# refused_as_text <line>... -- each line, sent in place of a name, is compared as the client's text.
refused_as_text() {
    local line
    for line in "$@"; do
        scan_body "fixed a typo in ${line}"
        [ "$status" -eq 1 ] || { echo "not stopped: ${line}"; return 1; }
    done
}

@test "repo paths: a path that is cut or folded is compared as text" {
    refused_as_text \
        "\`docs/${CLIENT_TEXT}/../guide/operator-handbook-for-fitting-room-table-of-contents.md\`" \
        "docs/${CLIENT_TEXT}/../guide/operator-handbook-for-fitting-room-table-of-contents.md" \
        "docs/${CLIENT_TEXT}/%2e%2e/guide/operator-handbook-for-fitting-room-table-of-contents.md" \
        "\`docs/guide/../guide/Manual (JA)/operator-handbook-for-fitting-room.md\`" \
        "./${PLAIN}" \
        "../tools/${PLAIN}"
}

@test "repo paths: a path that is followed by more text is compared as text" {
    refused_as_text \
        "old/${PLAIN}" \
        "${PLAIN}#${CLIENT_TEXT}" \
        "${PLAIN}?${CLIENT_TEXT}" \
        "\`${SPACED}" \
        "\`${SPACED} and ${CLIENT_TEXT}\`" \
        "docs/guide/Manual (JA)/operator-handbook-for-fitting-room.md"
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

# A name only the sending agent holds: its own index, a commit it has not pushed, a remote-tracking
# ref it moved by hand. The client's sentence written as such a name is still the client's text.

# hold_name_here -- the sentence HIDDEN as a file in a commit of the destination's clone that is not pushed.
hold_name_here() {
    echo x > "${HIDDEN}"
    git add -- "${HIDDEN}"
    commit_bypassing_hooks "a name the remote does not hold"
}

@test "repo paths: a name added to the index of the destination's clone is compared as text" {
    echo x > "${HIDDEN}"
    git add -- "${HIDDEN}"
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
    rm "${HIDDEN}"
    git rm -q --cached -- "${HIDDEN}"
    local empty
    empty="$(git hash-object -w --stdin < /dev/null)"
    git update-index --add --cacheinfo "100644,${empty},${HIDDEN}"
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
}

@test "repo paths: a name added to the index of the sending repository is compared as text" {
    cd "${SENDER}" || return 1
    echo x > "${HIDDEN}"
    git add -- "${HIDDEN}"
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
}

@test "repo paths: a name in a commit that is not pushed is compared as text, however a ref is moved" {
    hold_name_here
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
    git update-ref refs/remotes/origin/main HEAD
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
    git branch -q side
    git fetch -q . side:refs/remotes/origin/other
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
    git push -q origin HEAD:refs/heads/main                # held by the remote now: it is the repository's own name
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 0 ]
}

@test "repo paths: a commit the remote answers that is not here, or no answer in time, takes no name out" {
    local elsewhere="${BATS_TEST_TMPDIR}/other-clone"
    git clone -q "${REMOTE}" "${elsewhere}"
    git -C "${elsewhere}" config user.email "${ALLOWED_EMAIL}"
    git -C "${elsewhere}" config user.name "Fixture"
    git -C "${elsewhere}" config commit.gpgsign false
    (cd "${elsewhere}" && echo x > "${HIDDEN}" && git add -- "${HIDDEN}" \
        && commit_bypassing_hooks "a name pushed from elsewhere" && git push -q origin HEAD:refs/heads/main)
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]                                   # the remote's commit is not in this clone
    git fetch -q origin
    git merge -q --ff-only FETCH_HEAD
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 0 ]
    git config remote.origin.uploadpack "sleep 6; git-upload-pack"
    local started=$SECONDS
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]                                   # no answer in two seconds: the names are not asked for
    [ $((SECONDS - started)) -lt 6 ]
}

@test "repo paths: the remote is asked only when a line can hold a path, and only a remote that is the destination" {
    git config remote.origin.uploadpack "touch ${BATS_TEST_TMPDIR}/asked; git-upload-pack"
    scan_body "fixed a typo, nothing else"
    [ ! -e "${BATS_TEST_TMPDIR}/asked" ]
    scan_body "fixed a typo in \`${PLAIN}\`"
    [ -e "${BATS_TEST_TMPDIR}/asked" ]
    rm "${BATS_TEST_TMPDIR}/asked"
    git config remote.origin.url "file://${REMOTE}"       # an address that is no GitHub repository of the destination
    scan_body "fixed a typo in \`${PLAIN}\`"
    [ ! -e "${BATS_TEST_TMPDIR}/asked" ]
    git config remote.origin.url "${OTHER_URL}"
    git config "url.file://${REMOTE}.insteadOf" "${OTHER_URL}"   # the address written is the GitHub one, git goes elsewhere
    scan_body "fixed a typo in \`${PLAIN}\`"
    [ ! -e "${BATS_TEST_TMPDIR}/asked" ]
}

@test "repo paths: a remote added by hand to somewhere else is not asked" {
    local fake="${BATS_TEST_TMPDIR}/fake.git"
    git init -q --bare -b main "${fake}"
    hold_name_here
    git push -q "${fake}" HEAD:refs/heads/main
    git remote add mine "file://${fake}"
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]
}

@test "repo paths: a destination that is not known to be a clone takes no name out of the sender's repository" {
    cd "${SENDER}" || return 1
    echo x > "${HIDDEN}"
    git add -- "${HIDDEN}"
    printf '%s\n' "see \`${HIDDEN}\`" > "${BATS_TEST_TMPDIR}/body.txt"
    git remote add origin "${OTHER_URL}"
    run python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/body.txt" --repo "${SENDER}"
    [ "$status" -eq 1 ]                                   # no destination told
    local url
    for url in "git@selfhost.example:team/r.git" "https://gitlab.com/x/y.git" "ssh://git@selfhost.example/team/r.git" "${REMOTE}"; do
        run python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/body.txt" --repo "${SENDER}" --dest "${url}"
        [ "$status" -eq 1 ] || { echo "not stopped: ${url}"; return 1; }
    done
}

@test "repo paths: the sender's own clone of the destination names only what the remote holds" {
    cd "${SENDER}" || return 1
    git remote add origin "${OTHER_URL}"
    git fetch -q origin                                   # a clone holds the commit the remote answers
    echo x > "${HIDDEN}"
    git add -- "${HIDDEN}"
    scan_body "see \`${HIDDEN}\`"
    [ "$status" -eq 1 ]                                   # a name of the sender's index only
    scan_body "see \`${PLAIN}\`"
    [ "$status" -eq 0 ]                                   # a name the remote holds, from the sender's own clone
}
