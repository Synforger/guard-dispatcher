#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py reach and may-read — the areas a session of a work folder
# may read inside, for a caller that matches what it shows against them (the startup check of an
# agent), and whether it may read the paths a tool is about to walk.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/org/clients/acme/work" "${H}/org/hub" "${H}/agent"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export AREA_GUARD_STATE="${H}/state"
    unset GUARD_WORK_FOLDER
    mkdir -p "${GUARD_CONFIG_DIR}"
    printf 'company ~/org\nclient ~/org/clients/acme\nhub ~/org/hub\n' > "${GUARD_CONFIG_DIR}/areas.txt"
}

@test "reach: a work folder inside an area reads it and the areas around it, one per line in name order" {
    GUARD_WORK_FOLDER="${H}/org/clients/acme/work" run python3 "${HOOK}" reach
    [ "$status" -eq 0 ]
    [ "$output" = "$(printf 'client\ncompany')" ]
}

@test "reach: guard-reads.txt adds the areas it names" {
    printf 'hub   # the company folder of its own\n' > "${H}/org/clients/acme/work/guard-reads.txt"
    GUARD_WORK_FOLDER="${H}/org/clients/acme/work" run python3 "${HOOK}" reach
    [ "$output" = "$(printf 'client\ncompany\nhub')" ]
}

@test "reach: a work folder in no area reads none, and no work folder prints nothing" {
    GUARD_WORK_FOLDER="${H}/agent" run python3 "${HOOK}" reach
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    run python3 "${HOOK}" reach
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

# may_read <work folder> <path>... — what a session of that folder is answered.
may_read() {
    local work="$1"
    shift
    GUARD_WORK_FOLDER="${work}" run python3 "${HOOK}" may-read "$@"
}

passed() { [ "$status" -eq 0 ] && [ -z "$output" ]; }

@test "may-read: a path inside an area the work folder reaches passes, with nothing said" {
    may_read "${H}/org/clients/acme/work" "${H}/org/clients/acme/plan.md" "${H}/org/notes.md"
    passed
}

@test "may-read: each path in an area out of reach is told on stderr, as the caller wrote it" {
    cd "${H}/org"
    may_read "${H}/org/clients/acme/work" hub/plan.md notes.md "${H}/org/hub"
    [ "$status" -eq 1 ]
    [ "$output" = "$(printf 'hub/plan.md\n%s' "${H}/org/hub")" ]
    [ -z "$(GUARD_WORK_FOLDER="${H}/org/clients/acme/work" python3 "${HOOK}" may-read hub/plan.md 2>/dev/null)" ]
}

@test "may-read: a path in no area passes" {
    may_read "${H}/org/clients/acme/work" "${H}/agent/memo.md"
    passed
}

@test "may-read: a path under _exempt passes, inside an area out of reach too" {
    printf '_exempt ~/org/hub/shared\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    may_read "${H}/org/clients/acme/work" "${H}/org/hub/shared/memo.md"
    passed
}

@test "may-read: with no work folder named, every path passes" {
    run python3 "${HOOK}" may-read "${H}/org/hub/plan.md"
    passed
}

@test "may-read: a table of areas that cannot be read passes no path, and says why in one line" {
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir "${GUARD_CONFIG_DIR}/areas.txt"
    may_read "${H}/org/clients/acme/work" "${H}/agent/memo.md"
    [ "$status" -eq 1 ]
    [ "${#lines[@]}" -eq 1 ]
    [[ "$output" == *"cannot be read"* ]]
}

@test "may-read: a boundary a tier declares in its boundary.txt is out of reach from outside it" {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    local tier="${H}/platform/agents/helper/tiers/shop"
    mkdir -p "${tier}"
    printf 'shop\n' > "${tier}/boundary.txt"
    may_read "${H}/org/clients/acme/work" "${tier}/notes.md"
    [ "$status" -eq 1 ]
    [ "$output" = "${tier}/notes.md" ]
    may_read "${tier}" "${tier}/notes.md"
    passed
}
