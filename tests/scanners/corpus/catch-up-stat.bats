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
    python3 - "${SCAN}" <<'PY'
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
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

# --- roots Spotlight answers for, and roots it does not ----------------------------------------

# fake_spotlight — mdutil and mdfind first on PATH. mdutil says every volume is indexed. mdfind
# answers for a folder outside the roots named in FAKE_SPOTLIGHT_BLIND (colon-joined): it finds
# the probed document, and names a/two.md as the one document changed under the root. Under a
# blind root it finds nothing, as Spotlight does for a folder it does not index. Under a root named
# in FAKE_SPOTLIGHT_SLOW it answers only after five seconds, as a stuck indexer does.
fake_spotlight() {
    mkdir -p "${BATS_TEST_TMPDIR}/bin"
    printf '#!/usr/bin/env python3\nimport sys\nprint(f"{sys.argv[-1]}:\\n\\tIndexing enabled.")\n' \
        > "${BATS_TEST_TMPDIR}/bin/mdutil"
    cat > "${BATS_TEST_TMPDIR}/bin/mdfind" <<'PY'
#!/usr/bin/env python3
import os, sys
import time
folder = os.path.realpath(sys.argv[sys.argv.index("-onlyin") + 1])
slow = [os.path.realpath(b) for b in os.environ.get("FAKE_SPOTLIGHT_SLOW", "").split(":") if b]
if any(folder == b or folder.startswith(b + os.sep) for b in slow):
    time.sleep(5)
blind = [os.path.realpath(b) for b in os.environ.get("FAKE_SPOTLIGHT_BLIND", "").split(":") if b]
if any(folder == b or folder.startswith(b + os.sep) for b in blind):
    sys.exit(0)
if "-name" in sys.argv:
    print(os.path.join(sys.argv[sys.argv.index("-onlyin") + 1], sys.argv[sys.argv.index("-name") + 1]))
else:
    print(os.path.join(sys.argv[sys.argv.index("-onlyin") + 1], "a", "two.md"))
PY
    chmod +x "${BATS_TEST_TMPDIR}/bin/mdutil" "${BATS_TEST_TMPDIR}/bin/mdfind"
    export PATH="${BATS_TEST_TMPDIR}/bin:${PATH}"
}

# four_roots — four areas of one root each (r0 to r3), their tables built, then in every root a
# document added (a/new.md), one rewritten (a/one.md) and one removed (b/three.md). The cache as it
# was before any look is kept in cache.kept, for each case to start from.
four_roots() {
    : > "${GUARD_CONFIG_DIR}/areas.txt"
    for n in 0 1 2 3; do
        mkdir -p "${BATS_TEST_TMPDIR}/roots/r${n}/a" "${BATS_TEST_TMPDIR}/roots/r${n}/b"
        printf 'root %s keeps the first page of its ledger\n' "${n}" > "${BATS_TEST_TMPDIR}/roots/r${n}/a/one.md"
        printf 'root %s keeps the second page of its ledger\n' "${n}" > "${BATS_TEST_TMPDIR}/roots/r${n}/a/two.md"
        printf 'root %s keeps the third page of its ledger\n' "${n}" > "${BATS_TEST_TMPDIR}/roots/r${n}/b/three.md"
        printf 'area%s %s\n' "${n}" "${BATS_TEST_TMPDIR}/roots/r${n}" >> "${GUARD_CONFIG_DIR}/areas.txt"
    done
    python3 "${SCAN}" --refresh >/dev/null 2>&1
    cp -R "${GUARD_CORPUS_CACHE}" "${BATS_TEST_TMPDIR}/cache.kept"
    for n in 0 1 2 3; do
        printf 'root %s adds a new page to its ledger\n' "${n}" > "${BATS_TEST_TMPDIR}/roots/r${n}/a/new.md"
        printf 'and one more line on the first page\n' >> "${BATS_TEST_TMPDIR}/roots/r${n}/a/one.md"
        rm "${BATS_TEST_TMPDIR}/roots/r${n}/b/three.md"
    done
}

# per_root <blind roots…> — found_changes() from the kept cache with Spotlight blind to the named
# roots (r0…r3): per root, `spotlight` when what it found is what Spotlight said (a/two.md), `stat`
# when it is what the stat fallback finds (a/new.md and a/one.md changed, b/three.md removed);
# `walk` alone when it asks for a full walk first (None).
per_root() {
    rm -rf "${GUARD_CORPUS_CACHE}"
    cp -R "${BATS_TEST_TMPDIR}/cache.kept" "${GUARD_CORPUS_CACHE}"
    local blind=() name
    for name in "$@"; do
        blind+=("${BATS_TEST_TMPDIR}/roots/${name}")
    done
    FAKE_SPOTLIGHT_BLIND="$(IFS=:; printf '%s' "${blind[*]}")" python3 - "${SCAN}" <<'PY'
import importlib.util, json, time, sys
spec = importlib.util.spec_from_file_location("corpus_scan", sys.argv[1])
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
areas = scan.load_areas()
roots = [r for n, rs in areas.items() if n not in scan.UNSCANNED for r in rs]
index = json.loads(scan.INDEX.read_text())
found = scan.found_changes(roots, time.time() - 3600, index)
if found is None:
    print("walk")
    sys.exit(0)
changed, removed = found
said = {"changed": ["a/two.md"], "removed": []}
fallback = {"changed": ["a/new.md", "a/one.md"], "removed": ["b/three.md"]}
words = []
for root in sorted(roots):
    inside = lambda paths: sorted({str(p)[len(str(root)) + 1:] for p in paths if str(p).startswith(f"{root}/")})
    mine = {"changed": inside(changed), "removed": inside(removed)}
    words.append(f"{root.name}:" + ("spotlight" if mine == said else "stat" if mine == fallback else json.dumps(mine)))
print(" ".join(words))
PY
}

@test "catch-up stat: Spotlight's answer is used for each root it answers for, and the stat fallback runs for each one it does not" {
    fake_spotlight
    four_roots
    run per_root
    [ "$status" -eq 0 ]
    [ "$output" = "r0:spotlight r1:spotlight r2:spotlight r3:spotlight" ]
    run per_root r2
    [ "$status" -eq 0 ]
    [ "$output" = "r0:spotlight r1:spotlight r2:stat r3:spotlight" ]
    run per_root r1 r3
    [ "$status" -eq 0 ]
    [ "$output" = "r0:spotlight r1:stat r2:spotlight r3:stat" ]
    run per_root r0 r1 r2 r3
    [ "$status" -eq 0 ]
    [ "$output" = "r0:stat r1:stat r2:stat r3:stat" ]
}

@test "catch-up stat: with no folder list a full walk is asked for only when a root is not answered for" {
    fake_spotlight
    four_roots
    find "${BATS_TEST_TMPDIR}/cache.kept" -name folders.json -delete
    run per_root
    [ "$status" -eq 0 ]
    [ "$output" = "r0:spotlight r1:spotlight r2:spotlight r3:spotlight" ]
    run per_root r2
    [ "$status" -eq 0 ]
    [ "$output" = "walk" ]
}

@test "catch-up stat: a stuck Spotlight holds the catch-up for the one wait however many roots it is stuck on, and each such root is stat'ed" {
    fake_spotlight
    four_roots
    local roots=()
    for n in 0 1 2 3; do roots+=("${BATS_TEST_TMPDIR}/roots/r${n}"); done
    export FAKE_SPOTLIGHT_SLOW="$(IFS=:; printf '%s' "${roots[*]}")"
    export GUARD_SPOTLIGHT_WAIT=1
    local began=${SECONDS}
    run per_root
    [ "$status" -eq 0 ]
    [ "$output" = "r0:stat r1:stat r2:stat r3:stat" ]
    # Eight questions five seconds each: asked at once and waited for one second together.
    [ $((SECONDS - began)) -lt 4 ]
}
