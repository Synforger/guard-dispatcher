#!/usr/bin/env bats
# Behavioural tests for how corpus-scan.py keeps the table of public text up to date when a
# published repository moves (extend_public, publish_extended, refresh_public): only the files
# that changed are read, the new prints are put into the table and taken out of the areas' tables,
# and nothing is walked or merged anew; a full build stays for the week, an edited setting, and a
# history that was rewritten.
#
# Every test builds its own client area and published repository under $BATS_TEST_TMPDIR, so no
# operator document is ever read.

load ../../_internal/helpers

SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"
INTERNAL="${GUARD_ROOT}/scanners/corpus/_internal"
CODE_LINE='    calibrated = apply_offset_table(raw_frames, acme_offsets, window=17)'
OTHER_LINE='    smoothed = blend_neighbouring_frames(raw_frames, radius=3, falloff=0.25)'

setup() {
    setup_words
    export GUARD_CORPUS_CODE_LINES=1
    WORK="${BATS_TEST_TMPDIR}/work"
    CLIENT="${WORK}/clients/acme"
    KIT="${BATS_TEST_TMPDIR}/mine/kit"
    mkdir -p "${CLIENT}" "${GUARD_CONFIG_DIR}/patterns"
    printf 'client %s\n' "${CLIENT}" > "${GUARD_CONFIG_DIR}/areas.txt"
}

# scan_last — run the scanner over the newest commit of the current repo.
scan_last() {
    run python3 "${SCAN}" --range HEAD~1..HEAD
}

# prints_dir — the folder the scanner keeps its tables in.
prints_dir() {
    python3 -c '
import importlib.util, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(module.PRINTS)
' "${SCAN}"
}

# summary_field <name> — one field of the summary of the areas' tables.
summary_field() {
    python3 -c 'import json, sys; print(json.load(open(sys.argv[1] + "/summary.json")).get(sys.argv[2], ""))' \
        "$(prints_dir)" "$1"
}

# public_name — the name of the table of public text on disk.
public_name() {
    cat "$(prints_dir)/background.id"
}

# age_public <days> — make the table of public text look built that many days ago, and the
# settings older still.
age_public() {
    python3 -c '
import os, sys, time
then = time.time() - float(sys.argv[3]) * 86400
os.utime(os.path.join(sys.argv[1], "background.bin"), (then, then))
for name in (sys.argv[2], os.path.join(os.path.dirname(sys.argv[2]), "areas.txt")):
    os.utime(name, (then - 60, then - 60))
' "$(prints_dir)" "${GUARD_CONFIG_DIR}/background.txt" "$1"
}

# public_age_days — how old the table of public text is, in whole days.
public_age_days() {
    python3 -c '
import os, sys, time
print(int((time.time() - os.path.getmtime(sys.argv[1] + "/background.bin")) // 86400))
' "$(prints_dir)"
}

# kit_commit <file> <text> — the published kit commits a file and pushes it.
kit_commit() {
    (cd "${KIT}" && printf '%s\n' "$2" > "$1" && git add . && commit_bypassing_hooks "add $1" \
        && git -c core.hooksPath=/dev/null push -q origin HEAD)
}

# published_kit — a client's line of code in a client repository, a published kit that does not
# hold it, and a commit of that line outside every area: the table of public text and the areas'
# tables are built by a scan that stops the line.
published_kit() {
    mk_repo_at_client
    git init -q --bare "${BATS_TEST_TMPDIR}/remote.git"
    git clone -q "${BATS_TEST_TMPDIR}/remote.git" "${KIT}" 2>/dev/null
    (cd "${KIT}" && git config user.email "${ALLOWED_EMAIL}" && git config user.name "Fixture" \
        && git config commit.gpgsign false)
    kit_commit first.py 'print("nothing shared yet")'
    kit_commit stays.py 'print("a file nothing touches afterwards")'
    (cd "${KIT}" && git remote set-head origin -a >/dev/null)
    printf 'published %s\n' "${BATS_TEST_TMPDIR}/mine" > "${GUARD_CONFIG_DIR}/background.txt"
    mk_repo other
    printf '%s\n' "${CODE_LINE}" >> sent.txt
    git add sent.txt
    commit_bypassing_hooks "add a line"
    scan_last
    [ "$status" -eq 1 ]
}

mk_repo_at_client() {
    mkdir -p "${CLIENT}/repos/pipeline"
    cd "${CLIENT}/repos/pipeline" || return 1
    git init -q .
    git config user.email "${ALLOWED_EMAIL}"
    git config user.name "Fixture"
    git config commit.gpgsign false
    printf 'def run():\n%s\n    return x\n' "${CODE_LINE}" > pipeline.py
    git add pipeline.py
    commit_bypassing_hooks "add pipeline"
}

@test "public delta: a merge into a published repository adds its prints to the table, without a walk or a merge of the areas" {
    published_kit
    name_before="$(public_name)"
    built_before="$(summary_field built)"
    kit_commit second.py "${CODE_LINE}"
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" == *"table of public text extended by"* ]]
    [[ "$output" != *"reading the public text"* ]]          # the table was not built from every file
    [ "$(public_name)" != "${name_before}" ]
    [ "$(summary_field public)" = "$(public_name)" ]         # the areas' tables follow the new table ...
    [ "$(summary_field built)" = "${built_before}" ]         # ... without having been walked
    scan_last
    [ "$status" -eq 0 ]                                      # what the kit published is no secret now
}

@test "public delta: text of the client that no published file holds is still stopped after a merge" {
    published_kit
    kit_commit second.py 'print("another file that says nothing of the client")'
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" == *"table of public text extended by"* ]]
    scan_last
    [ "$status" -eq 1 ]
}

@test "public delta: a line published once stays public when its file is removed, until the next full build" {
    published_kit
    kit_commit second.py "${CODE_LINE}"
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    (cd "${KIT}" && git rm -q second.py && commit_bypassing_hooks "remove second.py" \
        && git -c core.hooksPath=/dev/null push -q origin HEAD)
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" == *"table of public text extended by 0 prints"* ]]
    scan_last
    [ "$status" -eq 0 ]                                      # the history of the remote still holds it
    age_public 8
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" != *"extended by"* ]]
    scan_last
    [ "$status" -eq 1 ]                                      # the week's full build lets it go
}

@test "public delta: a history that was rewritten is built anew, and what it no longer holds is not public" {
    published_kit
    kit_commit second.py "${CODE_LINE}"
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    scan_last
    [ "$status" -eq 0 ]
    (cd "${KIT}" && git reset -q --hard HEAD~1 && git -c core.hooksPath=/dev/null push -q -f origin HEAD)
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" != *"extended by"* ]]
    scan_last
    [ "$status" -eq 1 ]
}

@test "public delta: a table that was extended is still counted from its last full build" {
    published_kit
    age_public 3
    kit_commit second.py "${OTHER_LINE}"
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" == *"table of public text extended by"* ]]
    [ "$(public_age_days)" -eq 3 ]
}

@test "public delta: a repository the table has not seen is read whole" {
    published_kit
    git init -q --bare "${BATS_TEST_TMPDIR}/remote2.git"
    git clone -q "${BATS_TEST_TMPDIR}/remote2.git" "${BATS_TEST_TMPDIR}/mine/second" 2>/dev/null
    (cd "${BATS_TEST_TMPDIR}/mine/second" && git config user.email "${ALLOWED_EMAIL}" && git config user.name "Fixture" \
        && git config commit.gpgsign false && printf '%s\n' "${OTHER_LINE}" > other.py \
        && git add . && commit_bypassing_hooks "a second kit" \
        && git -c core.hooksPath=/dev/null push -q origin HEAD && git remote set-head origin -a >/dev/null)
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" == *"table of public text extended by"* ]]
    run python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1] + "/background.heads"))))' "$(prints_dir)"
    [ "$output" -eq 2 ]
}

@test "public delta: refs kept in packed-refs are read as git reads them" {
    published_kit
    (cd "${KIT}" && git pack-refs --all)
    scan_last
    [[ "$output" != *"behind a published repository"* ]]     # nothing moved: the table is current
    kit_commit second.py "${CODE_LINE}"                       # a loose ref now wins over the packed one
    scan_last
    [[ "$output" == *"behind a published repository"* ]]
}

@test "public delta: the remote head of a linked worktree is read from the refs of the repository it was made from" {
    published_kit
    git -C "${KIT}" worktree add -q "${BATS_TEST_TMPDIR}/mine/tree" -b side
    run python3 - "${INTERNAL}" "${BATS_TEST_TMPDIR}/mine/tree" "${KIT}" <<'PY'
import subprocess
import sys
sys.path.insert(0, sys.argv[1])
from ref_files import remote_head

asked = subprocess.run(["git", "-C", sys.argv[2], "rev-parse", "origin/HEAD"], capture_output=True, text=True).stdout.strip()
assert remote_head(sys.argv[2]) is not None
assert remote_head(sys.argv[2]) == remote_head(sys.argv[3])
assert remote_head(sys.argv[2])[1] == asked
PY
    [ "$status" -eq 0 ]
    # a merge is read once, though the worktree carries the same files as the repository
    kit_commit second.py "${CODE_LINE}"
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [[ "$output" == *"table of public text extended by"* ]]
}

@test "public delta: a scan that finds the table behind starts one refresh, not one for every scan" {
    published_kit
    kit_commit second.py "${CODE_LINE}"
    python3 -c 'import sys; open(sys.argv[1] + "/background.started", "w").close()' "$(prints_dir)"
    scan_last
    [[ "$output" == *"behind a published repository"* ]]
    sleep 3
    run python3 -c '
import json, subprocess, sys
kept = json.load(open(sys.argv[1] + "/background.heads"))
now = subprocess.run(["git", "-C", sys.argv[2], "rev-parse", "origin/HEAD"], capture_output=True, text=True).stdout.strip()
sys.exit(0 if kept[sys.argv[2]] == now else 1)
' "$(prints_dir)" "${KIT}"
    [ "$status" -eq 1 ]                                       # the marker of a refresh just started held it back
    run python3 "${SCAN}" --refresh-public
    [ "$status" -eq 0 ]
    [ ! -e "$(prints_dir)/background.started" ]               # a refresh takes the marker away when it ends
}

@test "public delta: the sorted tables put prints in and take them out as the arithmetic says" {
    run python3 - "${INTERNAL}" <<'PY'
import random
import sys
from array import array
sys.path.insert(0, sys.argv[1])
from sorted_prints import inserted, new_to, without

table = array("Q", sorted(random.sample(range(10**6), 5000)))
wanted = set(random.sample(range(10**6), 300))
added = new_to(table, wanted)
assert set(added) == wanted - set(table)
grown = inserted(table, added)
assert list(grown) == sorted(set(table) | set(added))
assert list(without(grown, added)) == list(table)
assert without(table, array("Q", [10**7])) is table
assert list(inserted(array("Q"), added)) == list(added)
PY
    [ "$status" -eq 0 ]
}
