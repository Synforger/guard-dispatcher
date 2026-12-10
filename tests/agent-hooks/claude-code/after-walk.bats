#!/usr/bin/env bats
# agent-hooks/claude-code/call_changes.py (the walk after a call) and what area_after.py asks of it:
# which files a walk of the places finds, which folders it never enters, and that the places of each
# mark of a call have a walk time of their own.
#
# A throwaway tree holds every kind of entry the walk meets: files at several depths, hidden ones, a
# repository's store, a folder to skip, and links to a file, to a folder and to nothing.

load ../../_internal/helpers

HOOKS="${GUARD_ROOT}/agent-hooks/claude-code"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TREE="${H}/tree"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GIT_CEILING_DIRECTORIES="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    mkdir -p "${TREE}/a/b/c" "${TREE}/node_modules/dep" "${TREE}/.hidden" "${TREE}/.git" \
             "${TREE}/a/.git" "${TREE}/skipped/under" "${TREE}/empty" "${H}/elsewhere"
    local file
    for file in top.txt a/one.txt a/b/two.txt a/b/c/three.txt node_modules/dep/index.js .dotfile \
                .hidden/inside.txt .git/stored a/.git/stored skipped/no.txt skipped/under/no.txt; do
        printf 'x\n' > "${TREE}/${file}"
    done
    printf 'x\n' > "${H}/elsewhere/far.txt"
    ln -s "${H}/elsewhere/far.txt" "${TREE}/a/link-to-file"
    ln -s "${H}/elsewhere" "${TREE}/a/link-to-folder"
    ln -s "${H}/nowhere" "${TREE}/a/link-to-nothing"
}

# found_one_by_one <deep: True|False> <hidden: True|False> — rewrite each file of the tree in turn (every
# other one old), and print `<the file rewritten>: <what the walk found>` for each.
found_one_by_one() {
    python3 - "${HOOKS}" "${TREE}" "${H}/elsewhere/far.txt" "$1" "$2" <<'PY'
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import call_changes

tree, far = Path(sys.argv[2]), Path(sys.argv[3])
deep, hidden = sys.argv[4] == "True", sys.argv[5] == "True"
files = sorted(Path(here) / name for here, _, names in os.walk(tree) for name in names
               if not (Path(here) / name).is_symlink())
files.append(far)
old, new = 1_000_000_000, 2_000_000_000
for path in files:
    os.utime(path, (old, old))
for path in files:
    os.utime(path, (new, new))
    found, walked = call_changes.changed_files_within(
        [(tree, deep)], new - 1, hidden=hidden, deadline=None, skipping=(tree / "skipped",))
    assert walked
    name = os.path.relpath(path, tree)
    print(f"{name}: {' '.join(sorted(os.path.relpath(p, tree) for p, _ in found))}".rstrip())
    os.utime(path, (old, old))
PY
}

@test "after-walk: each changed file is found, but for a repository's store, a folder to skip and what lies behind a link to a folder" {
    run found_one_by_one True True
    [ "${status}" -eq 0 ]
    diff <(printf '%s\n' "${output}" | LC_ALL=C sort) <(LC_ALL=C sort <<'EOF'
.dotfile: .dotfile
.git/stored:
.hidden/inside.txt: .hidden/inside.txt
a/.git/stored:
a/b/c/three.txt: a/b/c/three.txt
a/b/two.txt: a/b/two.txt
a/one.txt: a/one.txt
node_modules/dep/index.js: node_modules/dep/index.js
skipped/no.txt:
skipped/under/no.txt:
top.txt: top.txt
../elsewhere/far.txt: a/link-to-file
EOF
)
}

@test "after-walk: without hidden ones, a hidden file and what is in a hidden folder are passed over" {
    run found_one_by_one True False
    [ "${status}" -eq 0 ]
    [[ "${output}" == *$'a/b/c/three.txt: a/b/c/three.txt'* ]]
    [[ "${output}" != *".dotfile: .dotfile"* ]]
    [[ "${output}" != *"inside.txt: .hidden"* ]]
}

@test "after-walk: a place looked at for the files in it holds nothing from the folders under it" {
    run found_one_by_one False True
    [ "${status}" -eq 0 ]
    [[ "${output}" == *$'top.txt: top.txt'* ]]
    [[ "${output}" == *$'.dotfile: .dotfile'* ]]
    [[ "${output}" != *"one.txt: a/one.txt"* ]]
    [[ "${output}" != *"inside.txt: .hidden"* ]]
}

# looked <python that wraps the walk> — the check after a call that left marks on two areas, each with one
# new file holding a word of its list, and a third such file in an agent's own folder inside the first.
# The wrapper is given the real walk as `walk` and defines `wrapped`.
looked() {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local area
    for area in platform other; do
        mkdir -p "${H}/${area}/notes"
        printf '%s\n' "${SENTINEL}" > "${H}/${area}.txt"
        printf 'x %s\n' "${SENTINEL}" > "${H}/${area}/notes/found-${area}.txt"
    done
    mkdir -p "${H}/platform/agents/one"
    printf 'x %s\n' "${SENTINEL}" > "${H}/platform/agents/one/note.txt"
    python3 - "${HOOKS}" "${H}" "$1" <<'PY'
import sys
import time
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import area_after
import area_marks
import call_changes

home = Path(sys.argv[2])
marks = [area_marks.AreaMark(area, str(home / area), str(home / f"{area}.txt"), [(home / area, True)], ())
         for area in ("platform", "other")]
area_marks.leave("s1", "toolu_1", marks)
scope = {"walk": call_changes.changed_files_within, "area_after": area_after, "time": time}
exec(sys.argv[3], scope)
call_changes.changed_files_within = scope["wrapped"]
since = time.time() - 60
print("\n".join(area_after.reasons({"tool_use_id": "toolu_1"}, "s1", lambda: since)))
PY
}

@test "after-walk: the places of a call's second mark are walked though the first mark's walk used all its time" {
    export GUARD_AREA_WALK_LIMIT_S=1 GUARD_AREA_CHECK_LIMIT_S=30
    run looked '
walked = []
def wrapped(*args, **kwargs):
    found = walk(*args, **kwargs)
    if not walked:
        time.sleep(area_after.WALK_LIMIT_S + 0.5)
    walked.append(1)
    return found
'
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"found-platform.txt"* ]]
    [[ "${output}" == *"found-other.txt"* ]]
    [[ "${output}" != *"cut off"* ]]
}

@test "after-walk: the walk does not enter the agents' own folders" {
    run looked '
def wrapped(*args, **kwargs):
    found, full = walk(*args, **kwargs)
    for path, _ in found:
        print("walked:", path)
    return found, full
'
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"walked: "*"found-platform.txt"* ]]
    [[ "${output}" != *"note.txt"* ]]
}
