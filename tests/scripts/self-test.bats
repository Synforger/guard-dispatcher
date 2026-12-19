#!/usr/bin/env bats
# scripts/self-test.sh on copies of this checkout, as it is and broken on purpose.
#
# A throwaway HOME holds the settings of one area, so the sample calls go through the guard's
# judgements and not past them as on a machine with no areas.

# A run judges some forty calls, one process each: more than the suite's time for one test.
BATS_TEST_TIMEOUT=120

load ../_internal/helpers

setup() {
    T="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    H="${T}/home"
    COPY="${T}/checkout"
    mkdir -p "${H}/.config/guard" "${H}/org/acme" "${T}/tmp" "${COPY}"
    export HOME="${H}" TMPDIR="${T}/tmp" GIT_CEILING_DIRECTORIES="${T}"
    unset GIT_CONFIG_GLOBAL CLAUDE_CONFIG_DIR GUARD_CONFIG_DIR ANON_TRUTH_PATH AREA_GUARD_STATE GUARD_CORPUS_CACHE
    printf 'client ~/org/acme\n' > "${H}/.config/guard/areas.txt"
    # the files of this checkout as they are on disk, staged ones included
    ( cd "${GUARD_ROOT}" && git ls-files -z | tar --null -T - -cf - ) | tar -xf - -C "${COPY}"
    git -C "${COPY}" init -q
    git -C "${COPY}" add -A
}

# add_after <file of the copy> <a whole line of it> <lines to add under it>
add_after() {
    [ "$(grep -cxF -- "$2" "${COPY}/$1")" -eq 1 ]
    WHERE="$2" ADDED="$3" awk '{print} $0 == ENVIRON["WHERE"] {print ENVIRON["ADDED"]}' "${COPY}/$1" > "${T}/changed"
    cat "${T}/changed" > "${COPY}/$1"
}

HOOK="agent-hooks/claude-code/area-guard.py"

@test "self-test: openings the guard does not read fail, without their words" {
    printf '%s\n' '送って' > "${H}/.config/guard/orders.txt"
    printf '%s\n' '>> h' '>Tab opened by the client for its tier' > "${H}/.config/guard/openings.txt"
    GUARD_CONFIG_DIR="${H}/.config/guard" run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"self-test: the openings of relayed messages: 1 line(s) of the openings are not read (order.py --openings names them)"* ]]
    [[ "${output}" != *">> h"* ]]
}

@test "self-test: the guard as it is passes, and nothing is left behind" {
    export PWA_SID="ses_selftestfixture"
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 0 ]
    [ "${#lines[@]}" -eq 1 ]
    [[ "${output}" =~ ^"self-test: "([0-9]+)" call forms and the settings entry judged, none failed (" ]]
    [ "${BASH_REMATCH[1]}" -ge 30 ]
    # no marks, no register of the tab, no grant, no temporary folder
    [ ! -e "${H}/.cache/area-guard" ]
    [ ! -e "${H}/.cache/forced-push-grants" ]
    [ -z "$(find "${T}/tmp" -mindepth 1 -maxdepth 1 -name 'guard-self-test.*')" ]
}

@test "self-test: a guard that raises fails on every form, a call that only reads included" {
    add_after "${HOOK}" 'def main() -> int:' '    raise RuntimeError("broken on purpose")'
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"self-test: read a file: exit 1, RuntimeError at ${HOOK}:"* ]]
    [[ "${output}" == *"self-test: git push: exit 1, RuntimeError at ${HOOK}:"* ]]
    # the words of the error stay in: on a machine's own settings they may name an area
    [[ "${output}" != *"broken on purpose"* ]]
    # every form, and not the settings entry, whose wrapper answers for a guard that raised
    [[ "${lines[-1]}" =~ ^"self-test: "([0-9]+)" of "([0-9]+)" failed (" ]]
    [ "${BASH_REMATCH[1]}" -ge 30 ]
    [ "${BASH_REMATCH[1]}" -eq $((BASH_REMATCH[2] - 1)) ]
    [ "$(grep -c '^self-test: .*: exit 1, RuntimeError at ' <<< "${output}")" -eq "${BASH_REMATCH[1]}" ]
}

# faults_only_slow <output> <seconds>: every line of the output but the last says a form did not finish in
# that many seconds. The other forms of a loaded machine may run past a limit that short; nothing else may fail.
faults_only_slow() {
    local others
    others="$(sed '$d' <<< "$1" | grep -v -e "^self-test: .*: did not finish within ${2} s\$" || true)"
    [ -z "${others}" ]
}

# a_hang_is_named <seconds>: the guard hangs on one form, and the limit of a form is shortened to <seconds>
a_hang_is_named() {
    add_after "${HOOK}" '    event = json.load(sys.stdin)' \
        '    if event.get("tool_name") == "WebSearch": __import__("time").sleep(600)'
    export SELF_TEST_TIMEOUT_S="$1"
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    # the hung form is named once; forms a loaded machine slowed past the short limit may be named beside it
    [ "$(grep -cxF "self-test: search the web: did not finish within $1 s" <<< "${output}")" -eq 1 ]
    faults_only_slow "${output}" "$1"
    [[ "${lines[-1]}" =~ ^"self-test: "([0-9]+)" of "([0-9]+)" failed (" ]]
    [ "${BASH_REMATCH[1]}" -ge 1 ]
}

@test "self-test: a form the guard does not answer in time fails by its name" {
    a_hang_is_named 10
}

@test "self-test: a hung form is still named when other forms run past the shortened limit too" {
    # 1 s is under what most forms take, so they fail beside the hung one; the load given is what
    # lengthens the limit of a form without the variable, which the variable still shortens
    export SELF_TEST_LOAD=32 SELF_TEST_CORE_COUNT=8
    a_hang_is_named 1
}

@test "self-test: an answer that is not JSON fails" {
    add_after "${HOOK}" '    event = json.load(sys.stdin)' \
        '    if event.get("tool_name") == "Glob": print("looking")'
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [ "${lines[0]}" = "self-test: list files by a pattern: printed something that is not a JSON object (7 characters)" ]
    [ "${#lines[@]}" -eq 2 ]
}

@test "self-test: a send check that raises fails, though the guard answers with a refusal" {
    add_after agent-hooks/claude-code/outgoing.py '    typed = args if shown is None else shown' \
        '    if tool == "WebFetch": raise RuntimeError("broken on purpose")'
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [ "${lines[0]}" = "self-test: fetch a page: the guard's send check raised" ]
    [ "${#lines[@]}" -eq 2 ]
}

@test "self-test: a guard that cannot be loaded fails" {
    printf 'def (:\n' >> "${COPY}/${HOOK}"
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"self-test: read a file: exit 1, SyntaxError at ${HOOK}:"* ]]
}

# limit_at <load> <cores>: the seconds one form is given on a machine with that one-minute load
limit_at() {
    SELF_TEST_LOAD="$1" SELF_TEST_CORE_COUNT="$2" bash "${COPY}/scripts/self-test.sh" --limit
}

@test "self-test: a form is given longer as the load per core rises, up to a ceiling" {
    base="$(limit_at 0 8)"
    # a machine that is not loaded, or loaded below one per core, gives the base
    [ "$(limit_at 8 8)" = "${base}" ]
    # 4 per core gives 4 times the base
    [ "$(limit_at 32 8)" = "$(awk -v base="${base}" 'BEGIN { print 4 * base }')" ]
    # a load far above every ceiling stops at one value, longer than 4 times the base
    ceiling="$(limit_at 1000000 8)"
    [ "$(limit_at 100000000 8)" = "${ceiling}" ]
    awk -v base="${base}" -v ceiling="${ceiling}" 'BEGIN { exit !(ceiling > 4 * base) }'
    # the same load takes the same limit from fewer cores, which gives more of it per core
    [ "$(limit_at 32 4)" = "$(awk -v base="${base}" 'BEGIN { print 8 * base }')" ]
}

@test "self-test: the variable of the tests shortens the limit of a form and never lengthens it" {
    base="$(limit_at 0 8)"
    [ "$(SELF_TEST_TIMEOUT_S=3 limit_at 0 8)" = "3" ]
    [ "$(SELF_TEST_TIMEOUT_S=100000 limit_at 0 8)" = "${base}" ]
}

@test "self-test: the last line says the seconds, the load, the cores and the limit of a form" {
    export SELF_TEST_LOAD=32 SELF_TEST_CORE_COUNT=8
    limit="$(bash "${COPY}/scripts/self-test.sh" --limit)"
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 0 ]
    [[ "${lines[-1]}" =~ \(([0-9.]+)" s; load 32.0 on 8 cores; up to "${limit}" s a form)"$ ]]
}

@test "self-test: forms the whole run had no time left for are told apart from a form that failed" {
    # every form but the hung one raises, so a failure is on the table however few forms the deadline lets run
    add_after "${HOOK}" '    event = json.load(sys.stdin)' \
        '    if event.get("tool_name") == "WebSearch": __import__("time").sleep(600)
    if event.get("tool_name") != "WebSearch": raise RuntimeError("broken on purpose")'
    export SELF_TEST_DEADLINE_S=12
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [ "$(grep -c '^self-test: .*: exit 1, RuntimeError at ' <<< "${output}")" -ge 1 ]
    [ "$(grep -cxF 'self-test: search the web: not judged, the 12 s of the run ran out under load' <<< "${output}")" -eq 1 ]
    # a form that ran out of time is not a failure, and a failure is not one that ran out of time
    [ "$(grep -c '^self-test: search the web: exit\|^self-test: search the web: did not' <<< "${output}")" -eq 0 ]
    [ -z "$(sed -n 's/^self-test: \(.*\): not judged, .*/\1/p' <<< "${output}" | while read -r label; do grep -F "self-test: ${label}: exit " <<< "${output}"; done)" ]
    [[ "${lines[-1]}" =~ ^"self-test: "([0-9]+)" of "([0-9]+)" failed, "([0-9]+)" not judged under load (" ]]
    [ "${BASH_REMATCH[1]}" -ge 1 ]
    [ "${BASH_REMATCH[3]}" -ge 1 ]
}

@test "self-test: when only forms were left unjudged under load it exits 3, not 1" {
    add_after "${HOOK}" '    event = json.load(sys.stdin)' \
        '    if event.get("tool_name") == "WebSearch": __import__("time").sleep(600)'
    export SELF_TEST_DEADLINE_S=12
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 3 ]
    [[ "${output}" == *"self-test: search the web: not judged, the 12 s of the run ran out under load"* ]]
    [ "$(grep -c ': exit [0-9]\|: did not finish\|: printed something' <<< "${output}")" -eq 0 ]
    [[ "${lines[-1]}" =~ ^"self-test: "([0-9]+)" of "([0-9]+)" not judged under load (" ]]
}
