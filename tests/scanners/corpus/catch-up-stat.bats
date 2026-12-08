#!/usr/bin/env bats
# Behavioural tests for the stat fallback of corpus-scan.py's catch-up (stat_changes and folder_changes):
# when Spotlight cannot answer, a document added, removed or rewritten since the last look, and a
# folder moved whole, are found by stat'ing what the index and the folder list know -- each of them
# once, in the order they are kept.
#
# Every test builds its own area under $BATS_TEST_TMPDIR, so no operator document is ever read.

load ../../_internal/helpers

SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"

setup() {
    setup_words
    AREA="${BATS_TEST_TMPDIR}/notes"
    mkdir -p "${AREA}/a" "${AREA}/b/sub" "${AREA}/c" "${GUARD_CONFIG_DIR}"
    printf 'notes %s\n' "${AREA}" > "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'the first page of the ledger reads plainly\n' > "${AREA}/a/one.md"
    printf 'the second page of the ledger reads plainly\n' > "${AREA}/a/two.md"
    printf 'the third page of the ledger reads plainly\n' > "${AREA}/b/three.md"
    printf 'the fourth page of the ledger reads plainly\n' > "${AREA}/b/sub/four.md"
    printf 'the fifth page of the ledger reads plainly\n' > "${AREA}/c/five.md"
}

# changes — what the fallback finds now against the tables built before, as the catch-up asks it
# (the folders first, then the stat of every known document): one JSON object of paths under AREA.
changes() {
    python3 - "${SCAN}" "${AREA}" <<'PY'
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
area = sys.argv[2]
index = json.loads(scan.INDEX.read_text())
created = scan.folder_changes(index)
changed, removed = scan.stat_changes(index)
# The index holds the area as the walk spelled it (/private/var for /var): named from the area's own folder.
inside = lambda paths: sorted(str(p).split("/notes/", 1)[1] for p in paths)
print(json.dumps({"created": inside(created), "changed": inside(changed), "removed": inside(removed)}))
PY
}

@test "catch-up stat: a document added, removed or rewritten, and a folder moved whole, are found by the stat fallback" {
    run python3 "${SCAN}" --refresh
    [ "$status" -eq 0 ]
    run changes
    [ "$status" -eq 0 ]
    [ "$output" = '{"created": [], "changed": [], "removed": []}' ]

    printf 'a new page of the ledger reads plainly\n' > "${AREA}/a/new.md"
    rm "${AREA}/c/five.md"
    printf 'and one more line on the first page\n' >> "${AREA}/a/one.md"
    mv "${AREA}/b/sub" "${AREA}/b/moved"
    run changes
    [ "$status" -eq 0 ]
    [ "$output" = '{"created": ["a/new.md", "b/moved/four.md"], "changed": ["a/one.md"], "removed": ["b/sub/four.md", "c/five.md"]}' ]
}

@test "catch-up stat: every known folder and then every known document is stat'ed once, in the order they are kept" {
    run python3 "${SCAN}" --refresh
    [ "$status" -eq 0 ]
    run python3 - "${SCAN}" <<'PY'
import importlib.util, json, os, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
index = json.loads(scan.INDEX.read_text())
folders = list(json.loads(scan.FOLDERS.read_text()))
asked = []
real_stat = os.stat
def stat(path, *args, **kwargs):
    asked.append(os.fspath(path))
    return real_stat(path, *args, **kwargs)
os.stat = stat
scan.folder_changes(index)
folder_asks, asked[:] = list(asked), []
scan.stat_changes(index)
# The folder list itself is looked for first (folder_changes() without one asks for a walk).
print(folder_asks == [str(scan.FOLDERS), *folders] and len(folders) == 5, asked == list(index) and len(index) == 5)
PY
    [ "$status" -eq 0 ]
    [ "$output" = "True True" ]
}

@test "catch-up stat: a database's write-ahead log counts with it (changed or not) whatever case its suffix is in, a name only ending like one (..db, .db) does not, and an unreadable stamp counts as changed" {
    printf 'rows\n' > "${AREA}/a/chat.db"
    printf 'rows\n' > "${AREA}/a/kept.db"
    printf 'log\n' > "${AREA}/a/kept.db-wal"
    printf 'log\n' > "${AREA}/a/chat.db-wal"
    printf 'rows\n' > "${AREA}/a/NOTES.SQLITE"
    printf 'log\n' > "${AREA}/a/NOTES.SQLITE-wal"
    printf 'rows\n' > "${AREA}/a/..db"
    printf 'log\n' > "${AREA}/a/..db-wal"
    printf 'rows\n' > "${AREA}/a/.db"
    printf 'log\n' > "${AREA}/a/.db-wal"
    run python3 - "${SCAN}" "${AREA}" <<'PY'
import importlib.util, json, os, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
area = sys.argv[2]
names = ["a/chat.db", "a/kept.db", "a/NOTES.SQLITE", "a/..db", "a/.db", "a/one.md", "b/three.md"]
def stamp(name: str) -> str:
    path = Path(area, name)
    mtime_ns, size = scan.content_stat(path, path.stat())
    return f"{scan.PRINT_KEY}:text:{mtime_ns}:{size}"
index = {str(Path(area, name)): [stamp(name), "fid", "notes"] for name in names}
index[str(Path(area, "b/three.md"))][0] = "0-0:text:0:0"
for name in ["a/chat.db", "a/NOTES.SQLITE", "a/..db", "a/.db"]:
    with open(Path(area, name + "-wal"), "a") as log:
        log.write("one more row in the log\n")
changed, removed = scan.stat_changes(index)
print(json.dumps([sorted(str(p).split("/notes/", 1)[1] for p in changed), removed]))
PY
    [ "$status" -eq 0 ]
    [ "$output" = '[["a/NOTES.SQLITE", "a/chat.db", "b/three.md"], []]' ]
}
