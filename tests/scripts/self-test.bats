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

@test "self-test: a form the guard does not answer in time fails by its name" {
    add_after "${HOOK}" '    event = json.load(sys.stdin)' \
        '    if event.get("tool_name") == "WebSearch": __import__("time").sleep(600)'
    export SELF_TEST_TIMEOUT_S=10
    run bash "${COPY}/scripts/self-test.sh"
    [ "${status}" -eq 1 ]
    [ "${lines[0]}" = "self-test: search the web: did not finish within 10 s" ]
    [[ "${lines[1]}" == "self-test: 1 of "*" failed ("* ]]
    [ "${#lines[@]}" -eq 2 ]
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
