#!/usr/bin/env bats
# scripts/new-stops.sh: the commands whose verdict changes between two versions of the guard, counted over the Bash
# calls of conversation records, and printed without a command's words or a reason's.
#
# A throwaway repository holds two versions of a stand-in area-guard.py: the second refuses STOPME (for an area) and
# RECORDME (for a record), the first refuses RELEASE (for a record); both refuse ALWAYS.

bats_require_minimum_version 1.5.0
load ../_internal/helpers

setup() {
    T="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    H="${T}/home"; R="${T}/records"; G="${T}/guard"
    mkdir -p "${H}/.claude/projects/p" "${H}/state" "${R}" "${G}/agent-hooks/claude-code" "${T}/tmp"
    export HOME="${H}" AREA_GUARD_STATE="${H}/state" TMPDIR="${T}/tmp"
    unset CLAUDE_CONFIG_DIR
    NEW_STOPS="${GUARD_ROOT}/scripts/new-stops.sh"
    git -C "${G}" init -q
    git -C "${G}" config user.email fixture@example.com
    git -C "${G}" config user.name Fixture
    write_guard "ALWAYS RELEASE" "records"
    commit_guard first
    write_guard "ALWAYS STOPME RECORDME" "area"
    commit_guard second
}

# write_guard <words the stand-in refuses> <kind of the reason RELEASE and RECORDME get: records|area>
write_guard() {
    cat > "${G}/agent-hooks/claude-code/area-guard.py" <<PY
"""A stand-in for the entry guard: it refuses the commands that carry one of its words."""
import json, sys
TRANSCRIPT_WHY = "a conversation record holds more than it shows"
SETTINGS_WHY = "these are the guard's settings"
AREA_WHY = "this session reads only inside its area"
command = json.load(sys.stdin)["tool_input"]["command"]
for word in "$1".split():
    if word in command:
        why = TRANSCRIPT_WHY if word in ("RELEASE", "RECORDME") else AREA_WHY
        print(json.dumps({"hookSpecificOutput": {"permissionDecision": "deny", "permissionDecisionReason": why}}))
        break
PY
}

# commit_guard <version> — commit the stand-in as a version, named by a tag.
commit_guard() { git -C "${G}" add -A && git -C "${G}" -c core.hooksPath=/dev/null commit -q -m "$1" && git -C "${G}" tag "$1"; }

# stamp <days ago> — the time of a record line.
stamp() { python3 -c 'import datetime, sys; print((datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=float(sys.argv[1]))).strftime("%Y-%m-%dT%H:%M:%SZ"))' "$1"; }

# call <days ago> <command> — one record line: a Bash call made in ${H}.
call() { jq -nc --arg at "$(stamp "$1")" --arg command "$2" --arg cwd "${H}" \
    '{timestamp: $at, cwd: $cwd, message: {content: [{type: "tool_use", name: "Bash", input: {command: $command}}]}}'; }

new_stops() { run --separate-stderr bash "${NEW_STOPS}" first second --repo "${G}" "$@"; }

fill_records() {
    { call 1 "echo STOPME one"; call 2 "ls RELEASE"; call 3 "echo plain"; call 4 "echo ALWAYS x"; call 20 "echo STOPME old"; } > "${R}/a.jsonl"
    { call 5 "echo STOPME one"; echo 'not json'; printf '{"type":"user"}\n'; } > "${R}/b.jsonl"
}

@test "new-stops: the pairs of verdicts are counted, and each change is told by number, verdicts and kind of reason" {
    fill_records
    new_stops --match 'STOPME|RELEASE|ALWAYS' --records "${R}"
    [ "${status}" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | sed -n 1p)" = "records 2 / commands 4 / matched 3" ]
    [ "$(printf '%s\n' "${output}" | sed -n 2p)" = "pass->stop=1 stop->pass=1 stop->stop=1" ]
    [ "$(printf '%s\n' "${output}" | sed -n 3p)" = $'1\tpass\tstop\tarea' ]
    [ "$(printf '%s\n' "${output}" | sed -n 4p)" = $'2\tstop\tpass\trecords' ]
    [ "$(printf '%s\n' "${output}" | wc -l)" -eq 4 ]
}

@test "new-stops: neither a command nor a reason is printed, unless --show asks for the head of the command" {
    { call 1 "echo STOPME $(printf 'x%.0s' $(seq 100))"; } > "${R}/a.jsonl"
    new_stops --match STOPME --records "${R}"
    [ "${status}" -eq 0 ]
    [[ "${output}" != *STOPME* && "${output}" != *"reads only inside"* && "${output}" != *echo* ]]
    new_stops --match STOPME --records "${R}" --show
    [ "${status}" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | sed -n 3p)" = $'1\tpass\tstop\tarea\t'"echo STOPME $(printf 'x%.0s' $(seq 68))" ]
}

@test "new-stops: --with keeps only the commands that find it too, and --days only the calls of that many days" {
    fill_records
    new_stops --match 'STOPME|RELEASE|ALWAYS' --with RELEASE --records "${R}/a.jsonl"
    [ "$(printf '%s\n' "${output}" | sed -n 1p)" = "records 1 / commands 4 / matched 1" ]
    [ "$(printf '%s\n' "${output}" | sed -n 2p)" = "stop->pass=1" ]
    new_stops --match STOPME --records "${R}/a.jsonl" --days 30
    [ "$(printf '%s\n' "${output}" | sed -n 1p)" = "records 1 / commands 5 / matched 2" ]
    new_stops --match 'zzz' --records "${R}"
    [ "$(printf '%s\n' "${output}" | sed -n 2p)" = "no command matched" ]
}

@test "new-stops: the default records are those of every session whose marks name no area, a session with no mark file too" {
    local unmarked="aaaaaaaa-0000-0000-0000-000000000001" marked="aaaaaaaa-0000-0000-0000-000000000002"
    local unrecorded="aaaaaaaa-0000-0000-0000-000000000003" stale="aaaaaaaa-0000-0000-0000-000000000004"
    local nomark="aaaaaaaa-0000-0000-0000-000000000005"
    printf '{"areas": [], "tabs": {}}' > "${H}/state/${unmarked}.json"
    printf '{"areas": ["company"], "tabs": {}}' > "${H}/state/${marked}.json"
    printf '{"areas": []}' > "${H}/state/${unrecorded}.json"
    printf '{"areas": []}' > "${H}/state/${stale}.json"
    call 1 "echo STOPME unmarked" > "${H}/.claude/projects/p/${unmarked}.jsonl"
    call 1 "echo STOPME marked" > "${H}/.claude/projects/p/${marked}.jsonl"
    call 1 "echo STOPME stale" > "${H}/.claude/projects/p/${stale}.jsonl"
    call 1 "echo STOPME nomark" > "${H}/.claude/projects/p/${nomark}.jsonl"
    touch -t 202001010000 "${H}/.claude/projects/p/${stale}.jsonl"
    new_stops --match STOPME
    [ "${status}" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | sed -n 1p)" = "records 2 / commands 2 / matched 2" ]
    [ "$(printf '%s\n' "${output}" | sed -n 2p)" = "pass->stop=2" ]
}

@test "new-stops: a version that is no commit, or a records path that is nothing, stops the run with a word, and the exported trees are removed" {
    fill_records
    run bash "${NEW_STOPS}" first nowhere --repo "${G}" --match STOPME --records "${R}"
    [ "${status}" -eq 2 ]
    [[ "${output}" == *"nowhere is no commit"* ]]
    new_stops --match STOPME --records "${T}/absent"
    [ "${status}" -ne 0 ]
    [[ "${stderr}" == *"neither"* ]]
    new_stops --match STOPME --records "${R}"
    [ "${status}" -eq 0 ]
    [ -z "$(ls -A "${T}/tmp")" ]
}

@test "new-stops: before judging, one line on the standard error says how many commands matched and about how long judging takes, and the standard output keeps its two lines" {
    fill_records
    new_stops --match 'STOPME|RELEASE|ALWAYS' --records "${R}"
    [ "${status}" -eq 0 ]
    [ "${stderr}" = "matched 3 of 4 commands in 2 records; judging takes about 0.0 min" ]
    [ "$(printf '%s\n' "${output}" | sed -n 1p)" = "records 2 / commands 4 / matched 3" ]
}

@test "new-stops: --count-only prints that line and ends with 0 without exporting a version or judging a command" {
    fill_records
    run --separate-stderr bash "${NEW_STOPS}" first nowhere --repo "${G}" --match 'STOPME|RELEASE|ALWAYS' --records "${R}" --count-only
    [ "${status}" -eq 0 ]
    [ "${stderr}" = "matched 3 of 4 commands in 2 records; judging takes about 0.0 min" ]
    [ -z "${output}" ]
    [ -z "$(ls -A "${T}/tmp")" ]
}

@test "new-stops: the time of judging is reckoned from the number of matched commands" {
    local index
    for index in $(seq 1 240); do call 1 "echo STOPME ${index}"; done > "${R}/a.jsonl"
    new_stops --match STOPME --records "${R}" --count-only
    [ "${stderr}" = "matched 240 of 240 commands in 1 records; judging takes about 2.0 min" ]
}
