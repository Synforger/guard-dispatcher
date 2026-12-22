#!/usr/bin/env bats
# scanners/corpus/corpus-scan.py with _common/relayed_text.py: words an area's sessions relayed are that area's own, though a
# receiver in another area copied them into its documents afterwards; a sentence the other area's documents held before
# the message, and a sentence of the document itself, stay caught.
# The fixtures are in _internal/corpus-scan.bash, shared with the other corpus-scan test files.

load ../../_internal/helpers
load _internal/corpus-scan

PEERS="${GUARD_ROOT}/agent-hooks/claude-code/peers.py"
RELAYED_TEXT="the sender asked whether the rig should idle during the night shift"
ROW="2026-12-14,rig-7,idle,night-shift,seventeen millivolts at dawn"
SENDER_ID="33333333-3333-4333-8333-333333333333"
RECEIVER_ID="22222222-2222-4222-8222-222222222222"

# relay_from <folder> <text> — a session that has read nothing and works in <folder> sends <text> to a session that has
# read inside the company, and peers.py is run for it as the client runs it: with the sender and its folder named.
relay_from() {
    export AREA_GUARD_STATE="${BATS_TEST_TMPDIR}/marks"
    mkdir -p "${AREA_GUARD_STATE}"
    jq -n '{areas: ["company"], tabs: {}}' > "${AREA_GUARD_STATE}/${RECEIVER_ID}.json"
    printf '%s\n' "$2" > "${BATS_TEST_TMPDIR}/relayed.txt"
    # The tables stand built and fresh, as on a machine whose last walk is not a day old: the fixtures rebuild
    # them at every scan (GUARD_CORPUS_MAX_AGE=0), the message is judged by the ones just walked.
    python3 "${SCAN}" --walk >/dev/null 2>&1
    GUARD_CORPUS_MAX_AGE=3600 run python3 "${PEERS}" --to "${RECEIVER_ID}" --text "${BATS_TEST_TMPDIR}/relayed.txt" --from "${SENDER_ID}" --from-folder "$1"
    [ "$status" -eq 0 ]
}

# keep_relayed_days_ago <area> <text> <days> — record the prints of <text> as words <area> relayed that many days ago.
keep_relayed_days_ago() {
    export AREA_GUARD_STATE="${BATS_TEST_TMPDIR}/marks"
    python3 -I - "${GUARD_ROOT}" "$1" "$2" "$3" <<'PY'
import importlib.util, sys, time
root, area, text, days = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
sys.path.insert(0, root + "/_common")
import relayed_text
spec = importlib.util.spec_from_file_location("corpus_scan", root + "/scanners/corpus/corpus-scan.py")
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
relayed_text.record(area, scan.fingerprints(text), now=time.time() - days * 86400)
PY
}

# copied_by_company <text> — the company's tab copies <text> into its journal, as the receiver of a relayed message does.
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

@test "relayed corpus: words of the client that a company journal copied are company text when the client never relayed them" {
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: words of the client that a company journal copied after the client relayed them are no company text" {
    relay_from "${CLIENT}" "${RELAYED_TEXT}"
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 0 ]
}

@test "relayed corpus: a sentence the company's documents held before the message stays caught, though the client relayed it" {
    relay_from "${CLIENT}" "${COMPANY_TEXT}"
    commit_in_client "${COMPANY_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: a sentence of a company document is caught in a message that also holds the client's own words" {
    relay_from "${CLIENT}" "${RELAYED_TEXT}; ${COMPANY_TEXT}"
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${COMPANY_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
    # the client's own words of the same message pass
    commit_line "${RELAYED_TEXT}"
    scan_last
    [ "$status" -eq 0 ]
}

@test "relayed corpus: words the company relayed do not clear a commit in the client" {
    relay_from "${WORK}" "${RELAYED_TEXT}"
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: a sentence the company relayed before any table held it stays caught when the client quotes it back" {
    relay_from "${WORK}" "${RELAYED_TEXT}"
    relay_from "${CLIENT}" "${RELAYED_TEXT}"
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: a line that holds relayed words and a sentence of a company document is caught for the sentence" {
    relay_from "${CLIENT}" "${RELAYED_TEXT}"
    copied_by_company "${RELAYED_TEXT}"
    commit_in_client "${RELAYED_TEXT}; and also ${COMPANY_TEXT}"
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}

@test "relayed corpus: words relayed longer ago than the retention clear nothing" {
    copied_by_company "${RELAYED_TEXT}"
    keep_relayed_days_ago client "${RELAYED_TEXT}" 30
    commit_in_client "${RELAYED_TEXT}"
    [ "$status" -eq 1 ]
}

@test "relayed corpus: a row of data a company file gets after the client relayed it is no hit, and one it held before stays caught" {
    mkdir -p "${WORK}/tool"
    printf 'day,rig,state,shift,reading\n' > "${WORK}/tool/readings.csv"
    relay_from "${CLIENT}" "${ROW}"
    printf '%s\n' "${ROW}" >> "${WORK}/tool/readings.csv"
    commit_in_client "${ROW}"
    [ "$status" -eq 0 ]
    local held="2026-12-15,rig-9,idle,day-shift,nineteen millivolts at noon"
    printf '%s\n' "${held}" >> "${WORK}/tool/readings.csv"
    relay_from "${CLIENT}" "${held}"
    commit_line "${held}"
    scan_last
    [ "$status" -eq 1 ]
    [[ "$output" == *"company text"* ]]
}
