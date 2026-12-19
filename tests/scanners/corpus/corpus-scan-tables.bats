#!/usr/bin/env bats
# scanners/corpus/corpus-scan: the tables of the scan: walk, build, public text and locks.
# The fixtures are in _internal/corpus-scan.bash, shared with corpus-scan.bats, corpus-scan-content.bats.

load ../../_internal/helpers
load _internal/corpus-scan

# --- a full walk that is due does not hold up the scan -----------------------------------
#
# A full walk runs as a process of its own; a scan that finds one due does not wait for it
# (GUARD_CORPUS_DUE_WALK_WAIT, 0 unless a test sets it): it goes on with the tables on disk, which
# catch_up() has just brought up to date. A send is judged within its own time limit however long
# the walk takes.

# built_at — when the tables on disk were last built (summary.json), as a number.
built_at() {
    python3 -c "import json; print(json.load(open('$(prints_dir)/summary.json'))['built'])"
}

# wait_for_walk <built before> — the walk started apart finishes within ten seconds.
wait_for_walk() {
    local k
    for k in $(seq 100); do
        if [ -f "$(prints_dir)/summary.json" ] && \
            python3 -c "import json,sys; sys.exit(0 if json.load(open('$(prints_dir)/summary.json'))['built'] > float(sys.argv[1]) else 1)" "$1"; then
            return 0
        fi
        sleep 0.1
    done
    return 1
}

@test "corpus: a walk past its age goes on apart when it takes longer than the scan waits, and what changed is still caught" {
    export GUARD_CORPUS_MAX_AGE=0
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last               # first look: nothing built yet, waited for
    [ "$status" -eq 0 ]
    [[ "$output" == *"walking the private documents"* ]]
    export GUARD_CORPUS_WALK_WAIT=0
    local before
    before="$(built_at)"
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"goes on apart from this scan"* ]]
    wait_for_walk "${before}"
}

# slow_walk <seconds> — a walk (a run of corpus-scan.py with --walk) writes ${BATS_TEST_TMPDIR}/walk-started, then waits
# for ${BATS_TEST_TMPDIR}/walk-release for at most <seconds>, then writes walk-ended and walks. The scan itself is no walk.
slow_walk() {
    mkdir -p "${BATS_TEST_TMPDIR}/slow-walk"
    cat > "${BATS_TEST_TMPDIR}/slow-walk/sitecustomize.py" <<PYTHON
import os, sys, time
if "--walk" in sys.argv:
    open("${BATS_TEST_TMPDIR}/walk-started", "w").close()
    end = time.time() + $1
    while time.time() < end and not os.path.exists("${BATS_TEST_TMPDIR}/walk-release"):
        time.sleep(0.05)
    open("${BATS_TEST_TMPDIR}/walk-ended", "w").close()
PYTHON
    export PYTHONPATH="${BATS_TEST_TMPDIR}/slow-walk"
}

@test "corpus: a walk that is due while tables fit the areas is not waited for, and what changed is still caught" {
    unset GUARD_CORPUS_DUE_WALK_WAIT
    export GUARD_CORPUS_MAX_AGE=0
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last               # first look: nothing built yet, waited for
    [ "$status" -eq 0 ]
    local before
    before="$(built_at)"
    slow_walk 10
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"a full walk is due: its walk goes on apart from this scan"* ]]
    [ ! -e "${BATS_TEST_TMPDIR}/walk-ended" ]       # the scan answered while the walk was still at it
    touch "${BATS_TEST_TMPDIR}/walk-release"
    wait_for_walk "${before}"
}

@test "corpus: a walk the scan is set to wait for is used as if walked here, and one that outlasts the wait goes on apart" {
    export GUARD_CORPUS_MAX_AGE=0 GUARD_CORPUS_DUE_WALK_WAIT=60
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    local before
    before="$(built_at)"
    slow_walk 2
    commit_line "expected: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [ -e "${BATS_TEST_TMPDIR}/walk-ended" ]         # the scan returned after the walk
    [[ "$output" != *"goes on apart"* ]]
    python3 -c "import json,sys; sys.exit(0 if json.load(open('$(prints_dir)/summary.json'))['built'] > float(sys.argv[1]) else 1)" "${before}"
    rm -f "${BATS_TEST_TMPDIR}/walk-ended" "${BATS_TEST_TMPDIR}/walk-started"
    slow_walk 10
    export GUARD_CORPUS_DUE_WALK_WAIT=1
    commit_line "expected again: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"takes longer than 1s"* ]]
    [ ! -e "${BATS_TEST_TMPDIR}/walk-ended" ]
    touch "${BATS_TEST_TMPDIR}/walk-release"
    wait_for_walk "${before}"
}

@test "corpus: a walk the scan waits for is used as if walked here" {
    export GUARD_CORPUS_MAX_AGE=0
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    local before
    before="$(built_at)"
    commit_line "expected: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"walking the private documents"* ]]
    [[ "$output" != *"goes on apart"* ]]
    python3 -c "import json,sys; sys.exit(0 if json.load(open('$(prints_dir)/summary.json'))['built'] > float(sys.argv[1]) else 1)" "${before}"
}

@test "corpus: more changed documents than the delta holds are still caught, and the walk goes on apart" {
    export GUARD_CORPUS_MAX_AGE=3600 GUARD_CORPUS_MAX_DELTA=1
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last               # first look: nothing built yet, waited for
    [ "$status" -eq 0 ]
    export GUARD_CORPUS_WALK_WAIT=0
    local before
    before="$(built_at)"
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    printf 'the loom in bay four is retuned every second tuesday\n' > "${CLIENT}/received/later.md"
    commit_line "the loom in bay four is retuned every second tuesday"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"goes on apart from this scan"* ]]
    # the read before the scan answers names its size, its time and what took it (no document named)
    [[ "$output" == *"reading 2 documents changed since the last look"* ]]
    [[ "$output" == *"read 2 changed documents in "*"s; most of it on .md "* ]]
    [[ "$output" =~ "; outside the reads: getting ready "[0-9]+"s, resolving the names "[0-9]+"s, placing each in its area "[0-9]+"s, keeping the read rates "[0-9]+s ]]
    [[ "$output" != *"late.md"* ]]
    wait_for_walk "${before}"
    # the walk folded both into the area's table: still caught, nothing left due
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" != *"walking the private documents"* ]]
}

@test "corpus: a scan given a time waits for a walk only in what is left of it, and what changed is still caught" {
    export GUARD_CORPUS_MAX_AGE=0
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last               # first look: nothing built yet, waited for
    [ "$status" -eq 0 ]
    local before
    before="$(built_at)"
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${BATS_TEST_TMPDIR}/payload.txt"
    # the whole time given is kept for judging the text: none is left to wait for the walk
    GUARD_CORPUS_LOOKUP_ROOM=120 PATH="${STUB}:${PATH}" run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" \
        --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE --budget 120
    [ "$status" -eq 1 ]
    [[ "$output" == *"this scan has no time left to wait for a walk: its walk goes on apart from this scan"* ]]
    [[ "$output" != *"longer than 0s"* ]]
    wait_for_walk "${before}"
    # time left: the walk is waited for as without a time
    before="$(built_at)"
    PATH="${STUB}:${PATH}" run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" \
        --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE --budget 120
    [ "$status" -eq 1 ]
    [[ "$output" == *"walking the private documents"* ]]
    [[ "$output" != *"goes on apart"* ]]
    python3 -c "import json,sys; sys.exit(0 if json.load(open('$(prints_dir)/summary.json'))['built'] > float(sys.argv[1]) else 1)" "${before}"
}

@test "corpus: a read the reads so far say will be long is announced with its time, and its time is kept" {
    export GUARD_CORPUS_MAX_AGE=3600
    spotlight_stub ""
    printf '#!/bin/sh\necho "\tIndexing disabled."\n' > "${STUB}/mdutil"
    mk_repo other
    commit_line "nothing private"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 0 ]
    # the reads so far: a document of this kind took 40 seconds
    printf '{".md": [40.0, 1]}' > "${GUARD_CORPUS_CACHE}/read-rates.json"
    printf 'the dye lot for the spring run arrives on the ninth\n' > "${CLIENT}/received/late.md"
    commit_line "the dye lot for the spring run arrives on the ninth"
    PATH="${STUB}:${PATH}" scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"reading 1 documents changed since the last look before this scan, about 40s by the reads so far"* ]]
    # what this read took is added to the kind's rate
    [ "$(jq -r '.[".md"][1]' "${GUARD_CORPUS_CACHE}/read-rates.json")" -eq 2 ]
    # a short read the rates expect stays quiet
    printf '{".md": [0.01, 1]}' > "${GUARD_CORPUS_CACHE}/read-rates.json"
    printf 'the loom in bay four is retuned every second tuesday\n' > "${CLIENT}/received/later.md"
    PATH="${STUB}:${PATH}" scan_last
    [[ "$output" != *"reading 1 documents"* ]]
}

# --- no tables that fit are built apart from the scan ------------------------------------
#
# A fresh cache, or areas.txt naming other areas: the build runs as a process of its own, which a
# scan given up on by its caller does not stop half way. The scan waits for it up to
# GUARD_CORPUS_WALK_WAIT, and refuses to judge when it is not done by then.

@test "corpus: with no tables yet, a scan that cannot wait refuses, and the build it started finishes apart" {
    export GUARD_CORPUS_WALK_WAIT=0
    mk_repo other
    commit_line "expected: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 2 ]
    [[ "$output" == *"NOT JUDGED"* ]]
    [[ "$output" == *"being built apart from this scan"* ]]
    wait_for_walk 0
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: tables built for other areas are not judged with, so a new area's text is not passed unchecked" {
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    mkdir -p "${BATS_TEST_TMPDIR}/lab"
    printf 'the lab keeps its spare centrifuge behind the second door\n' > "${BATS_TEST_TMPDIR}/lab/notes.md"
    printf 'lab %s\n' "${BATS_TEST_TMPDIR}/lab" >> "${GUARD_CONFIG_DIR}/areas.txt"
    hold_lock "$(prints_dir)" 4          # whoever builds the tables for the new area is at it
    export GUARD_CORPUS_WALK_WAIT=1
    commit_line "the lab keeps its spare centrifuge behind the second door"
    scan_last
    kill "${LOCK_PID}" 2>/dev/null || true
    [ "$status" -eq 2 ]
    [[ "$output" == *"NOT JUDGED"* ]]
}

# --- the table of public text ---------------------------------------------------------
#
# Most of these tests watch the table through a row of a license: whether a whole row is public
# is decided when a line is judged, from the table as it is then. A line of code is taken out of
# an area's own table when that table is merged: the last two tests watch that merge happen
# when what is public changes.

LICENSE_ROW="Permission is hereby granted, free of charge, to any person obtaining a copy"

# public_row — a client's file holds a row of a license, a folder of public text does not hold
# the license yet, and the row is committed in a repository outside every area.
public_row() {
    printf '%s\n' "${LICENSE_ROW}" > "${CLIENT}/received/terms.txt"
    mkdir -p "${BATS_TEST_TMPDIR}/public/lib"
    printf 'print("nothing shared yet")\n' > "${BATS_TEST_TMPDIR}/public/lib/other.py"
    printf '%s\n' "${BATS_TEST_TMPDIR}/public" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "${LICENSE_ROW}"
}

# publish_license <folder> — the license becomes public text there (wrapped as its own copy wraps it).
publish_license() {
    mkdir -p "$1"
    printf 'Permission is hereby granted, free of charge, to any\nperson obtaining a copy of this software\n' > "$1/LICENSE"
}

# age_public <days> — make the table of public text look built that many days ago, and
# background.txt older still: the table is then old, not overtaken by an edit.
age_public() {
    python3 -c '
import glob, os, sys, time
then = time.time() - float(sys.argv[3]) * 86400
for table in glob.glob(os.path.join(sys.argv[1], "background.bin")):
    os.utime(table, (then, then))
os.utime(sys.argv[2], (then - 60, then - 60))
# the files of areas were written before the table too: an edit of one would rebuild it at once
for areas in [os.path.join(os.path.dirname(sys.argv[2]), "areas.txt"),
              *glob.glob(os.path.join(os.path.dirname(sys.argv[2]), "areas", "*", "areas.txt"))]:
    if os.path.isfile(areas):
        os.utime(areas, (then - 60, then - 60))
' "$(prints_dir)" "${GUARD_CONFIG_DIR}/background.txt" "$1"
}

# public_age_days — how old the table of public text is, in whole days.
public_age_days() {
    python3 -c '
import glob, os, sys, time
tables = glob.glob(os.path.join(sys.argv[1], "background.bin"))
print(int((time.time() - max(os.path.getmtime(p) for p in tables)) // 86400))
' "$(prints_dir)"
}

# wait_public_rebuilt — until the table of public text has been written again (10 s at most).
wait_public_rebuilt() {
    for _ in $(seq 1 100); do
        [ "$(public_age_days)" -eq 0 ] && return 0
        sleep 0.1
    done
    return 1
}

@test "corpus: a table of public text past its week answers as it is and is rebuilt apart from the scan" {
    public_row
    scan_last
    [ "$status" -eq 1 ]                 # the table is built, and the license is not public
    publish_license "${BATS_TEST_TMPDIR}/public/lib"                            # now it is
    age_public 8
    scan_last
    [ "$status" -eq 1 ]                 # the old table answered: the scan did not stop to rebuild it
    [[ "$output" == *"8 days old"* ]]
    wait_public_rebuilt
    scan_last
    [ "$status" -eq 0 ]
    [[ "$output" != *"days old"* ]]
}

@test "corpus: while one process rebuilds the table of public text, a scan neither waits nor starts another" {
    public_row
    scan_last
    [ "$status" -eq 1 ]
    publish_license "${BATS_TEST_TMPDIR}/public/lib"
    age_public 8
    # The lock is held far longer than a scan takes on a loaded machine: a scan that waited for it
    # would come back only once it is let go.
    hold_lock "$(prints_dir)" 30 background.lock
    started="$(date +%s)"
    scan_last
    elapsed=$(( $(date +%s) - started ))
    [ "$status" -eq 1 ]
    [ "${elapsed}" -lt 20 ]
    # Asked to rebuild while another holds the lock, the process leaves without building.
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [ "$(public_age_days)" -eq 8 ]
    kill "${LOCK_PID}" 2>/dev/null || true
}

@test "corpus: a background.txt edited since the table was built is read again within the scan" {
    public_row
    scan_last
    [ "$status" -eq 1 ]
    age_public 1
    publish_license "${BATS_TEST_TMPDIR}/more"
    printf '%s\n%s\n' "${BATS_TEST_TMPDIR}/public" "${BATS_TEST_TMPDIR}/more" > "${GUARD_CONFIG_DIR}/background.txt"
    scan_last
    [ "$status" -eq 0 ]                 # the operator changed what is public: the next scan knows
    [[ "$output" != *"days old"* ]]
}

@test "corpus: a rebuild of the table of public text reads only the files that changed" {
    public_row
    publish_license "${BATS_TEST_TMPDIR}/public/lib"
    scan_last
    [ "$status" -eq 0 ]
    # Other text under the same size and time: a rebuild that read the file again would lose the license.
    python3 -c '
import os, sys
status = os.stat(sys.argv[1])
with open(sys.argv[1], "w") as fh:
    fh.write("#" * (status.st_size - 1) + "\n")
os.utime(sys.argv[1], ns=(status.st_atime_ns, status.st_mtime_ns))
' "${BATS_TEST_TMPDIR}/public/lib/LICENSE"
    age_public 8
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [ "$(public_age_days)" -eq 0 ]
    scan_last
    [ "$status" -eq 0 ]
    # A file that did change is read again: what it used to hold is public no longer.
    printf 'This copy now holds other words altogether, and is of another length.\n' > "${BATS_TEST_TMPDIR}/public/lib/LICENSE"
    age_public 8
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    scan_last
    [ "$status" -eq 1 ]
}

@test "corpus: the table a rebuild puts together from kept prints is the one a build from nothing gives" {
    public_row
    publish_license "${BATS_TEST_TMPDIR}/public/lib"
    for n in 1 2 3 4; do
        printf 'def step_%s(frames):\n    return normalise_every_frame_of_the_batch(frames, pass_number=%s)\n' "${n}" "${n}" \
            > "${BATS_TEST_TMPDIR}/public/lib/step${n}.py"
    done
    printf 'A page of public prose, long enough to leave more than one run of forty characters.\n' \
        > "${BATS_TEST_TMPDIR}/public/README.md"
    scan_last
    [ "$status" -eq 0 ]
    printf 'def step_2(frames):\n    return a_different_body_for_the_second_step_entirely(frames)\n' \
        > "${BATS_TEST_TMPDIR}/public/lib/step2.py"
    rm "${BATS_TEST_TMPDIR}/public/lib/step3.py"
    printf 'def added(frames):\n    return a_file_that_was_not_there_the_first_time(frames, kept=True)\n' \
        > "${BATS_TEST_TMPDIR}/public/lib/added.py"
    age_public 8
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    cp "$(prints_dir)/background.bin" "${BATS_TEST_TMPDIR}/kept.bin"
    [ "$(wc -c < "${BATS_TEST_TMPDIR}/kept.bin")" -gt 0 ]
    rm -rf "$(prints_dir)/public" "$(prints_dir)/background.bin"
    scan_last
    [ "$status" -eq 0 ]
    cmp "$(prints_dir)/background.bin" "${BATS_TEST_TMPDIR}/kept.bin"
}

@test "corpus: a published repository clears what its remote carries, under a name that is not ASCII too" {
    export GUARD_CORPUS_CODE_LINES=1
    client_code "${CODE_LINE}"
    git init -q --bare "${BATS_TEST_TMPDIR}/remote.git"
    mkdir -p "${BATS_TEST_TMPDIR}/mine"
    git clone -q "${BATS_TEST_TMPDIR}/remote.git" "${BATS_TEST_TMPDIR}/mine/kit" 2>/dev/null
    cd "${BATS_TEST_TMPDIR}/mine/kit"
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    printf '%s\n' "${CODE_LINE}" > "手引き.py"
    git add . && commit_bypassing_hooks "a kit"
    git -c core.hooksPath=/dev/null push -q origin HEAD
    git remote set-head origin -a >/dev/null
    printf 'published %s\n' "${BATS_TEST_TMPDIR}/mine" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "${CODE_LINE}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: a line a published file holds as it is passes, though an area's prose holds a run of it" {
    PUBLISHED_LINE="raise RangeError(f\"{what}: ${CLIENT_TEXT} -- more room\")"
    git init -q --bare "${BATS_TEST_TMPDIR}/remote.git"
    mkdir -p "${BATS_TEST_TMPDIR}/mine"
    git clone -q "${BATS_TEST_TMPDIR}/remote.git" "${BATS_TEST_TMPDIR}/mine/kit" 2>/dev/null
    cd "${BATS_TEST_TMPDIR}/mine/kit"
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    printf 'def check(what):\n    %s\n' "${PUBLISHED_LINE}" > chart.py
    git add . && commit_bypassing_hooks "a kit"
    git -c core.hooksPath=/dev/null push -q origin HEAD
    git remote set-head origin -a >/dev/null
    printf 'published %s\n' "${BATS_TEST_TMPDIR}/mine" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "        ${PUBLISHED_LINE}"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "raise RangeError(\"${CLIENT_TEXT}\")"
    scan_last
    [ "$status" -ne 0 ]
    [[ "$output" == *"client text"* ]]
}

# published_notes — an agent's own notes, pushed to a remote of its own, with a tier folder for the
# client that quotes a line of the client's document; NOTES is the notes repository.
published_notes() {
    export GUARD_CORPUS_CODE_LINES=1
    QUOTED="the second fixture loses grip when the arm turns past forty degrees"
    OWN_WORDS="every session reads the rules first and writes a journal at the end"
    printf '%s\n' "${QUOTED}" > "${CLIENT}/received/fixture.md"
    printf '%s\n' "${OWN_WORDS}" > "${CLIENT}/received/same-rules.md"
    git init -q --bare "${BATS_TEST_TMPDIR}/remote.git"
    mkdir -p "${BATS_TEST_TMPDIR}/mine"
    NOTES="${BATS_TEST_TMPDIR}/mine/notes"
    git clone -q "${BATS_TEST_TMPDIR}/remote.git" "${NOTES}" 2>/dev/null
    cd "${NOTES}"
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    mkdir -p tiers/acme
    printf 'From the client: %s\n' "${QUOTED}" > tiers/acme/journal.md
    printf '%s\n' "${OWN_WORDS}" > rules.md
    git add . && commit_bypassing_hooks "notes"
    git -c core.hooksPath=/dev/null push -q origin HEAD
    git remote set-head origin -a >/dev/null
    printf 'published %s\n' "${BATS_TEST_TMPDIR}/mine" > "${GUARD_CONFIG_DIR}/background.txt"
}

@test "corpus: a published repository's folder inside an area does not make the area's words public" {
    published_notes
    sed -i.bak "s|^client  ${CLIENT}\$|client  ${CLIENT}  ${NOTES}/tiers/acme|" "${GUARD_CONFIG_DIR}/areas.txt"
    grep -q "tiers/acme" "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo other
    commit_line "${QUOTED}"
    scan_last
    [ "$status" -eq 1 ]                 # the client's line stays the client's, quoted in the notes or not
    [[ "$output" == *"client text"* ]]
    commit_line "${OWN_WORDS}"
    scan_last
    [ "$status" -eq 0 ]                 # the notes' own words outside the tier folder are public
}

@test "corpus: an edit of areas.txt rebuilds the table of public text within the scan" {
    published_notes
    mk_repo other
    commit_line "${QUOTED}"
    scan_last
    [ "$status" -eq 0 ]                 # no area names the tier folder yet: the quote is public
    sed -i.bak "s|^client  ${CLIENT}\$|client  ${CLIENT}  ${NOTES}/tiers/acme|" "${GUARD_CONFIG_DIR}/areas.txt"
    scan_last
    [ "$status" -eq 1 ]                 # the line is in effect at the next scan, not a week later
}

@test "corpus: repositories are read as themselves when the scan runs in another repository's hook" {
    # A hook runs with GIT_DIR naming its own repository, and it wins over `git -C <folder>`.
    export GUARD_CORPUS_CODE_LINES=1
    client_code "${CODE_LINE}"
    git init -q "${BATS_TEST_TMPDIR}/hooked"
    printf '%s\n' "${CODE_LINE}" > "${BATS_TEST_TMPDIR}/payload.txt"
    hooked() {
        (cd "${BATS_TEST_TMPDIR}/hooked" && GIT_DIR="${BATS_TEST_TMPDIR}/hooked/.git" \
            python3 "${SCAN}" --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE)
    }
    run hooked
    [ "$status" -eq 1 ]                 # the client's repository is read for what it tracks
    git init -q --bare "${BATS_TEST_TMPDIR}/remote.git"
    mkdir -p "${BATS_TEST_TMPDIR}/mine"
    git clone -q "${BATS_TEST_TMPDIR}/remote.git" "${BATS_TEST_TMPDIR}/mine/kit" 2>/dev/null
    cd "${BATS_TEST_TMPDIR}/mine/kit"
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    printf '%s\n' "${CODE_LINE}" > kit.py
    git add . && commit_bypassing_hooks "a kit"
    git -c core.hooksPath=/dev/null push -q origin HEAD
    git remote set-head origin -a >/dev/null
    printf 'published %s\n' "${BATS_TEST_TMPDIR}/mine" > "${GUARD_CONFIG_DIR}/background.txt"
    run hooked
    [ "$status" -eq 0 ]                 # and the published kit for what its remote carries
}

@test "corpus: a table of public text behind a published repository is rebuilt apart, before its week is out" {
    export GUARD_CORPUS_CODE_LINES=1
    client_code "${CODE_LINE}"
    git init -q --bare "${BATS_TEST_TMPDIR}/remote.git"
    mkdir -p "${BATS_TEST_TMPDIR}/mine"
    git clone -q "${BATS_TEST_TMPDIR}/remote.git" "${BATS_TEST_TMPDIR}/mine/kit" 2>/dev/null
    cd "${BATS_TEST_TMPDIR}/mine/kit"
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    printf 'print("nothing shared yet")\n' > first.py
    git add . && commit_bypassing_hooks "a kit"
    git -c core.hooksPath=/dev/null push -q origin HEAD
    git remote set-head origin -a >/dev/null
    printf 'published %s\n' "${BATS_TEST_TMPDIR}/mine" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    sender="${PWD}"
    commit_line "${CODE_LINE}"
    scan_last
    [ "$status" -eq 1 ]                 # the table is built, and the line is not public yet
    scan_last
    [[ "$output" != *"behind a published repository"* ]]    # nothing moved: the table is current
    # The kit publishes the line the same day: its remote moves, and the table is a minute old
    cd "${BATS_TEST_TMPDIR}/mine/kit"
    printf '%s\n' "${CODE_LINE}" > second.py
    git add . && commit_bypassing_hooks "the line"
    git -c core.hooksPath=/dev/null push -q origin HEAD
    git fetch -q origin
    cd "${sender}"
    scan_last
    # The table on disk answers and is rebuilt apart (= in a fixture this small, the rebuild may
    # already have cleared the line by the time the scan reads the areas' tables)
    [[ "$output" == *"behind a published repository"* ]]
    for _ in $(seq 1 100); do
        python3 "${SCAN}" --summary >/dev/null 2>&1
        scan_last
        [ "$status" -eq 0 ] && break
        sleep 0.1
    done
    [ "$status" -eq 0 ]
    [[ "$output" != *"behind a published repository"* ]]
}

# public_code — a client's line of code, a folder of public code that does not hold it yet, and a
# commit of that line in a repository outside every area.
public_code() {
    export GUARD_CORPUS_CODE_LINES=1
    client_code "${CODE_LINE}"
    mkdir -p "${BATS_TEST_TMPDIR}/public/lib"
    printf 'print("nothing shared yet")\n' > "${BATS_TEST_TMPDIR}/public/lib/other.py"
    printf '%s\n' "${BATS_TEST_TMPDIR}/public" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    commit_line "${CODE_LINE}"
}

# wait_public_merged — until the areas' tables have been merged against the table of public text
# now on disk (10 s at most).
wait_public_merged() {
    for _ in $(seq 1 100); do
        python3 -c '
import glob, json, os, sys
names = glob.glob(os.path.join(sys.argv[1], "background.id"))
want = open(names[0]).read().strip() if names else ""
have = json.load(open(os.path.join(sys.argv[1], "summary.json"))).get("public", "")
sys.exit(0 if want and want == have else 1)
' "$(prints_dir)" 2>/dev/null && return 0
        sleep 0.1
    done
    return 1
}

@test "corpus: an edit of background.txt reaches a line of code an area's table already holds, within the scan" {
    public_code
    scan_last
    [ "$status" -eq 1 ]                 # the client's table holds the line
    age_public 1
    mkdir -p "${BATS_TEST_TMPDIR}/more"
    printf '%s\n' "${CODE_LINE}" > "${BATS_TEST_TMPDIR}/more/same.py"
    printf '%s\n%s\n' "${BATS_TEST_TMPDIR}/public" "${BATS_TEST_TMPDIR}/more" > "${GUARD_CONFIG_DIR}/background.txt"
    scan_last
    [ "$status" -eq 0 ]                 # the tables were merged anew against what is public now
    # ... and once more, with nothing changed: the merge is not done over and over.
    before="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["public"])' "$(prints_dir)/summary.json")"
    scan_last
    [ "$status" -eq 0 ]
    [ -n "${before}" ]
    [ "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["public"])' "$(prints_dir)/summary.json")" = "${before}" ]
}

@test "corpus: the process that rebuilds the table of public text merges the areas' tables against it" {
    # The areas' own walk is not due here: a walk the scan started and waited for would run beside
    # the rebuild of public text, and which of the two wrote the tables last would decide the scan.
    export GUARD_CORPUS_MAX_AGE=3600
    public_code
    scan_last
    [ "$status" -eq 1 ]
    printf '%s\n' "${CODE_LINE}" > "${BATS_TEST_TMPDIR}/public/lib/same.py"     # the line becomes public
    age_public 8
    scan_last
    [ "$status" -eq 1 ]                 # the old tables answered: this scan merged nothing anew
    [[ "$output" == *"8 days old"* ]]
    wait_public_rebuilt
    wait_public_merged
    scan_last
    [ "$status" -eq 0 ]
}

@test "corpus: the path of a folder that holds several areas is no area's text, and what follows it still is" {
    # A folder whose path holds a whole run of its own, written as the areas are read (links resolved).
    local place
    place="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/the-folder-every-area-of-the-company-lives-in"
    mkdir -p "${place}/org/clients/acme"
    printf '%s\nthe archive moved to %s/shared/drive last spring\n' "${CLIENT_TEXT}" "${place}" \
        > "${place}/org/clients/acme/notes.md"
    printf 'company %s/org\nclient  %s/org/clients/acme\n' "${place}" "${place}" > "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo other
    commit_line "the new notes live under ${place}/other/place now"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "see ${place}/org/clients/acme/notes.md: ${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"client text"* ]]
}

@test "corpus: a path to a place inside the destination's own area is no other area's text" {
    local deck="the-fitting-room-schedule-for-the-winter-collection.txt"
    local gone="the-sewing-room-schedule-for-the-summer-collection.txt"
    local bench="the-bench-schedule-for-every-quarter-of-the-year.md"
    mkdir -p "${CLIENT}/slides"
    echo "a deck" > "${CLIENT}/slides/${deck}"
    echo "a plan" > "${WORK}/meetings/${bench}"
    printf 'the decks are clients/acme/slides/%s and clients/acme/slides/%s, the plan meetings/%s\n' \
        "${deck}" "${gone}" "${bench}" >> "${WORK}/meetings/plan.md"
    mk_repo_at "${CLIENT}/records"
    mkdir -p pages
    printf '<a href="../../slides/%s">deck</a>\n' "${deck}" > pages/index.html
    git add pages/index.html
    commit_bypassing_hooks "link the deck"
    scan_last
    [ "$status" -eq 0 ]                                   # the client's own file, linked from the client
    printf '<a href="../../slides/%s">deck</a>\n' "${gone}" >> pages/index.html
    git add pages/index.html
    commit_bypassing_hooks "link a deck that is not there"
    scan_last
    [ "$status" -eq 1 ]                                   # no such place: compared as text
    [[ "$output" == *"company text"* ]]
    git reset -q --hard HEAD~1
    commit_line "the plan: ${WORK}/meetings/${bench}"
    scan_last
    [ "$status" -eq 1 ]                                   # a place of the company, outside the client
    [[ "$output" == *"company text"* ]]
    mk_repo other
    printf '<a href="../../slides/%s">deck</a>\n' "${deck}" > index.html
    git add index.html
    commit_bypassing_hooks "link the deck from outside"
    scan_last
    [ "$status" -eq 1 ]                                   # outside every area, the path is text
}

@test "corpus: a path to the destination's own place, written from a folder above the file, is no other area's text" {
    local deck="the-fitting-room-schedule-for-the-winter-collection.txt"
    local gone="the-sewing-room-schedule-for-the-summer-collection.txt"
    mkdir -p "${CLIENT}/slides"
    echo "a deck" > "${CLIENT}/slides/${deck}"
    printf 'the decks are clients/acme/slides/%s and clients/acme/slides/%s\n' "${deck}" "${gone}" \
        >> "${WORK}/meetings/plan.md"
    mk_repo_at "${CLIENT}/records"
    mkdir -p journal/day
    printf '{"text": "looks good", "artifacts": ["clients/acme/slides/%s"]}\n' "${deck}" > journal/day/words.jsonl
    git add journal
    commit_bypassing_hooks "the operator's words"
    scan_last
    [ "$status" -eq 0 ]                                   # named from the company's folder, two levels up
    printf '{"text": "looks good", "artifacts": ["clients/acme/slides/%s"]}\n' "${gone}" >> journal/day/words.jsonl
    git add journal
    commit_bypassing_hooks "a deck that is not there"
    scan_last
    [ "$status" -eq 1 ]                                   # no such place: compared as text
    [[ "$output" == *"company text"* ]]
}

# _exempt_fixture — the folders of the two tests below, with the areas written as they are read (links
# resolved): the company, a client in it, an _exempt folder holding a file named by a long folder, and a
# tier of the company inside the _exempt folder. $TMP is the resolved temporary folder.
_exempt_fixture() {
    TMP="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    RULES="the-code-writing-rules-every-tab-reads-before-it-starts"
    TIER_FILE="the-quarterly-bench-plan-of-the-company-tier-folder"
    mkdir -p "${TMP}/private/skills/${RULES}" "${TMP}/private/tiers/bench/plans"
    echo "the rules" > "${TMP}/private/skills/${RULES}/SKILL.md"
    echo "a plan" > "${TMP}/private/tiers/bench/plans/${TIER_FILE}.md"
    printf 'company %s/work %s/private/tiers/bench\nclient  %s/work/clients/acme\n_exempt %s/private\n' \
        "${TMP}" "${TMP}" "${TMP}" "${TMP}" > "${GUARD_CONFIG_DIR}/areas.txt"
    # The company's notes hold copies of a text that named both places.
    printf 'the body said: the rules are in `%s/private/skills/%s/SKILL.md` of version three\n' \
        "${TMP}" "${RULES}" >> "${WORK}/meetings/plan.md"
    printf 'the body said: the plan is in `%s/private/tiers/bench/plans/%s.md` of version three\n' \
        "${TMP}" "${TIER_FILE}" >> "${WORK}/meetings/plan.md"
}

@test "corpus: a path to a file of an _exempt folder, written absolute or from home, is no area's text" {
    _exempt_fixture
    mk_repo other
    commit_line "the body said: the rules are in \`${TMP}/private/skills/${RULES}/SKILL.md\` of version three"
    scan_last
    [ "$status" -eq 0 ]                                   # the company's notes hold the same path: the file is not theirs
    commit_line "the body said: the rules are in \`~/private/skills/${RULES}/SKILL.md\` of version three"
    run env HOME="${TMP}" python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --range HEAD~1..HEAD
    [ "$status" -eq 0 ]                                   # written from home
    commit_line "the body said: the rules are in \`${TMP}/private/skills/${RULES}/SKILL.md\` ${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]                                   # what follows the path is still compared
    [[ "$output" == *"company text"* ]]
    git reset -q --hard HEAD~1
    commit_line "the body said: the rules are in \`${TMP}/private/skills/${RULES}-gone/SKILL.md\` of version three"
    scan_last
    [ "$status" -eq 1 ]                                   # no such file: the path is compared as text
    [[ "$output" == *"company text"* ]]
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text <(printf 'the body said: the rules are in `%s/private/skills/%s/SKILL.md` of version three\n' "${TMP}" "${RULES}") --dest-area OUTSIDE
    [ "$status" -eq 0 ]                                   # a service outside every area
}

@test "corpus: a path to a place of an area inside an _exempt folder is still compared" {
    _exempt_fixture
    mk_repo other
    commit_line "the body said: the plan is in \`${TMP}/private/tiers/bench/plans/${TIER_FILE}.md\` of version three"
    scan_last
    [ "$status" -eq 1 ]                                   # the tier is the company's, inside the _exempt folder
    [[ "$output" == *"company text"* ]]
}

@test "corpus: an identifier shape inside a path of an _exempt folder is still the area's" {
    _exempt_fixture
    mkdir -p "${GUARD_CONFIG_DIR}/patterns" "${TMP}/private/research/AC4711-review"
    printf 'AC\\d{4}\n' > "${GUARD_CONFIG_DIR}/patterns/client.txt"
    echo "notes" > "${TMP}/private/research/AC4711-review/notes.md"
    run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" --text <(printf 'see `%s/private/research/AC4711-review/notes.md`\n' "${TMP}") --dest-area OUTSIDE
    [ "$status" -eq 1 ]                                   # the path is taken out of the text compared, not of the shapes
    [[ "$output" == *"client shape"* ]]
}

# _public_clone_fixture — a public clone (a repository pushed to a remote, listed as `published` in
# background.txt) holding a file named by a long folder and a folder `internal` that a tier of the company
# holds, and a plain folder of public text beside it; the company's notes hold copies of a text that
# named each of them from the clone's root and the plain folder's file by its absolute path. $TMP is the
# resolved temporary folder, KIT the clone.
_public_clone_fixture() {
    TMP="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    RULES="the-code-writing-rules-every-tab-reads-before-it-starts"
    TIER_FILE="the-quarterly-bench-plan-of-the-company-tier-folder"
    GUIDE="the-guide-folder-a-plain-folder-of-public-text-keeps"
    KIT="${TMP}/clones/kit"
    git init -q --bare "${TMP}/remote.git"
    mkdir -p "${TMP}/clones"
    git clone -q "${TMP}/remote.git" "${KIT}" 2>/dev/null
    (
        cd "${KIT}" || exit 1
        git config user.email "${ALLOWED_EMAIL}"
        git config user.name "Fixture"
        git config commit.gpgsign false
        mkdir -p "src/.claude/skills/${RULES}" internal/plans
        echo "the rules" > "src/.claude/skills/${RULES}/SKILL.md"
        echo "a plan" > "internal/plans/${TIER_FILE}.md"
        git add . && commit_bypassing_hooks "a kit"
        git -c core.hooksPath=/dev/null push -q origin HEAD
        git remote set-head origin -a >/dev/null
    )
    mkdir -p "${TMP}/plain/${GUIDE}"
    echo "a guide" > "${TMP}/plain/${GUIDE}/README.md"
    printf 'published %s\n%s\n' "${TMP}/clones" "${TMP}/plain" > "${GUARD_CONFIG_DIR}/background.txt"
    printf 'company %s/work %s/internal\nclient  %s/work/clients/acme\n' "${TMP}" "${KIT}" "${TMP}" \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'the body said: the rules are in `src/.claude/skills/%s/SKILL.md` of version three\n' "${RULES}" \
        >> "${WORK}/meetings/plan.md"
    printf 'the body said: the rules are in `%s/src/.claude/skills/%s/SKILL.md` of version three\n' "${KIT}" "${RULES}" \
        >> "${WORK}/meetings/plan.md"
    printf 'the body said: the guide is in `%s/plain/%s/README.md` of version three\n' "${TMP}" "${GUIDE}" \
        >> "${WORK}/meetings/plan.md"
    printf 'the body said: the plan is in `internal/plans/%s.md` of version three\n' "${TIER_FILE}" \
        >> "${WORK}/meetings/plan.md"
}

@test "corpus: a path to a file of a public clone, written from the clone's root, is no area's text" {
    _public_clone_fixture
    mk_repo other
    commit_line "the body said: the rules are in \`src/.claude/skills/${RULES}/SKILL.md\` of version three"
    scan_last
    [ "$status" -eq 0 ]                                   # the company's notes hold the same path: the file is public
    commit_line "the body said: the rules are in \`src/.claude/skills/${RULES}/SKILL.md\` ${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]                                   # what follows the path is still compared
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a path to a file of a public clone, written absolute, is no area's text" {
    _public_clone_fixture
    mk_repo other
    commit_line "the body said: the rules are in \`${KIT}/src/.claude/skills/${RULES}/SKILL.md\` of version three"
    scan_last
    [ "$status" -eq 0 ]
    commit_line "the body said: the guide is in \`${TMP}/plain/${GUIDE}/README.md\` of version three"
    scan_last
    [ "$status" -eq 0 ]                                   # a plain folder of public text is read the same way
}

@test "corpus: a path that is no file of a public clone is still compared" {
    _public_clone_fixture
    mk_repo other
    commit_line "the body said: the rules are in \`src/.claude/skills/${RULES}-gone/SKILL.md\` of version three"
    scan_last
    [ "$status" -eq 1 ]                                   # no such file: compared as text
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a path to a place of an area inside a public clone is still compared" {
    _public_clone_fixture
    mk_repo other
    commit_line "the body said: the plan is in \`internal/plans/${TIER_FILE}.md\` of version three"
    scan_last
    [ "$status" -eq 1 ]                                   # the folder is the company's, inside the clone
    [[ "$output" == *"company text"* ]]
}

@test "corpus: a scan says how long it took, clean or not" {
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    [[ "$output" =~ clean\ \([0-9]+\ lines\ against\ 2\ areas\)\ in\ [0-9]+\.[0-9]s ]]
    commit_line "${COMPANY_TEXT}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" =~ scanned\ in\ [0-9]+\.[0-9]s ]]
}

# --- only one process at a time builds or writes the fingerprints -------------------

# hold_lock <cache-dir> <seconds> [lock] — take the build lock (or the one named) in a background
# process and wait until it is really held, so the test that follows races a lock it is sure to lose.
hold_lock() {
    rm -f "$1/lock-held"
    python3 -c "
import fcntl, os, sys, time
cache = sys.argv[1]
os.makedirs(cache, exist_ok=True)
fh = open(os.path.join(cache, sys.argv[3]), 'a+')
fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
open(os.path.join(cache, 'lock-held'), 'w').close()
time.sleep(float(sys.argv[2]))
" "$1" "$2" "${3:-build.lock}" &
    LOCK_PID=$!
    for _ in $(seq 1 50); do
        [ -f "$1/lock-held" ] && return 0
        sleep 0.1
    done
    return 1
}

@test "corpus: a process that cannot take the build lock uses the summary already on disk instead of waiting" {
    export GUARD_CORPUS_MAX_AGE=0      # would rebuild on every look, if it got the chance
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    before="$(cat "$(prints_dir)/summary.json")"
    hold_lock "$(prints_dir)" 6
    started="$(date +%s)"
    scan_last
    elapsed=$(( $(date +%s) - started ))
    [ "$status" -eq 0 ]
    [ "${elapsed}" -lt 3 ]
    [ "$(cat "$(prints_dir)/summary.json")" = "${before}" ]
}

@test "corpus: with nothing built yet, a second process waits for the one holding the lock" {
    rm -rf "${GUARD_CORPUS_CACHE}"
    # The git setup happens before the lock is taken, so a loaded machine being slow at that does
    # not eat into the window the test measures.
    mk_repo other
    commit_line "nothing private"
    hold_lock "$(prints_dir)" 3
    started="$(date +%s)"
    scan_last
    elapsed=$(( $(date +%s) - started ))
    [ "$status" -eq 0 ]
    [ "${elapsed}" -ge 2 ]
    [ -f "$(prints_dir)/summary.json" ]
}

@test "corpus: a summary.json read back is never a half-written file" {
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 0 ]
    python3 -c "import json; json.load(open('$(prints_dir)/summary.json'))"
    [ -z "$(find "$(prints_dir)" -maxdepth 1 -name '.summary.json.*')" ]
    [ -z "$(find "$(prints_dir)/docs" -maxdepth 1 -name '.index.json.*')" ]
}

@test "corpus: a broken areas.txt line refuses instead of guessing" {
    printf '_exempt = the text of a comment that lost its hash\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo other
    commit_line "nothing private"
    scan_last
    [ "$status" -eq 2 ]
    [[ "$output" == *"REFUSED"* ]]
}

@test "corpus: no areas on this machine says NOT CHECKED and passes" {
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    mk_repo other
    commit_line "${CLIENT_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
    [[ "$output" == *"NOT CHECKED"* ]]
}
