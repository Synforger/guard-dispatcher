#!/usr/bin/env bats
# scanners/corpus/corpus-scan.py with _common/relayed_text.py: words an area's sessions relayed are that area's own, though a
# receiver in another area copied them into its documents; a sentence of the document itself stays caught.
# The fixtures are in _internal/corpus-scan.bash, shared with the other corpus-scan test files.

load ../../_internal/helpers
load _internal/corpus-scan

RELAYED_TEXT="the sender asked whether the rig should idle during the night shift"

# keep_relayed <area> <text> [<days ago>] — record the prints of <text> as words the sessions of <area> relayed.
keep_relayed() {
    export AREA_GUARD_STATE="${BATS_TEST_TMPDIR}/marks"
    python3 -I - "${GUARD_ROOT}" "$1" "$2" "${3:-0}" <<'PY'
import importlib.util, sys, time
root, area, text, days = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
sys.path.insert(0, root + "/_common")
import relayed_text
spec = importlib.util.spec_from_file_location("corpus_scan", root + "/scanners/corpus/corpus-scan.py")
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
prints = set(scan.fingerprints(text))
prints.update(p for line in text.splitlines() for kind in ("row", "line") if (p := scan.line_print(line, kind)) is not None)
relayed_text.record(area, prints, now=time.time() - days * 86400)
PY
}

# copied_by_company <text> — the company's tab copied <text> into its journal, as the receiver of a relayed message does.
copied_by_company() {
    mkdir -p "${WORK}/journal"
    printf 'today: %s\n' "$1" >> "${WORK}/journal/today.md"
}

# commit_in_client <text> — commit one line of <text> in a repository inside the client, and scan it.
commit_in_client() {
    mk_repo_at "${CLIENT}/repos/notes"
    commit_line "$1"
    scan_last
}

@test "relayed corpus: a client's words that a company journal copied are no company text once the client relayed them" {
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
    keep_relayed client "${RELAYED_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "relayed corpus: words another area relayed do not clear a commit in the client" {
    copied_by_company "${RELAYED_TEXT}"
    keep_relayed company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: a sentence of the company's own documents stays caught, though other words were relayed" {
    copied_by_company "${RELAYED_TEXT}"
    keep_relayed client "${RELAYED_TEXT}"
    commit_in_client "${COMPANY_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: a line that holds relayed words and a sentence of a company document is caught for the sentence" {
    copied_by_company "${RELAYED_TEXT}"
    keep_relayed client "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}; and also ${COMPANY_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: words relayed longer ago than the retention clear nothing" {
    copied_by_company "${RELAYED_TEXT}"
    keep_relayed client "${RELAYED_TEXT}" 30
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
}

@test "relayed corpus: a row of data that a company file holds and the client relayed is no hit" {
    local row="2026-12-14,rig-7,idle,night-shift,seventeen millivolts at dawn"
    mkdir -p "${WORK}/tool"
    printf 'day,rig,state,shift,reading\n%s\n' "${row}" > "${WORK}/tool/readings.csv"
    commit_in_client "${row}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
    keep_relayed client "${row}"
    scan_last
    [ "$status" -eq 0 ]
}
