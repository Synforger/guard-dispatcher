#!/usr/bin/env bats
# scripts/hook-verdicts.sh: the verdict of a tree of the guard on a list of commands, printed with the
# kind of the reason and never the reason itself.
#
# A throwaway HOME holds two areas apart from each other and a folder to work in.

load ../_internal/helpers

setup() {
    setup_words
    T="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    H="${T}/home"
    mkdir -p "${H}/org/clients/acme" "${H}/org2" "${H}/repos/tool/sub" "${H}/.claude/projects/p" "${GUARD_CONFIG_DIR}"
    printf 'plain\n' > "${H}/org2/x.md"
    printf 'echo hi\n' > "${H}/repos/tool/run.sh"; cp "${H}/repos/tool/run.sh" "${H}/repos/tool/sub/run.sh"
    printf 'org ~/org\nother ~/org2\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '* outside\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    export HOME="${H}" AREA_GUARD_STATE="${H}/state" GUARD_CORPUS_MAX_AGE=0 GIT_CEILING_DIRECTORIES="${T}"
    unset GUARD_WORK_FOLDER
    VERDICTS="${GUARD_ROOT}/scripts/hook-verdicts.sh"
    LISTING="${T}/commands.txt"
}

# verdicts <cwd> — the verdicts of the commands in ${LISTING}, with the guard of this checkout.
verdicts() { run bash "${VERDICTS}" "${GUARD_ROOT}" "$1" "${LISTING}"; }

@test "hook-verdicts: a verdict and its time are printed for each command, and a blank line and a # line are left out" {
    printf '# a comment\n\ncd "$X" && ls\ncd sub && ./run.sh\ncd "$X" && ./absent.sh\n' > "${LISTING}"
    verdicts "${H}/repos/tool"
    [ "${status}" -eq 0 ]
    [ "$(printf '%s\n' "${output}" | wc -l)" -eq 3 ]
    [[ "${output}" =~ pass\ +[0-9.]+s\ +cd\ \"\$X\"\ \&\&\ ls ]]
    [[ "${output}" =~ pass\ +[0-9.]+s\ +cd\ sub\ \&\&\ \./run\.sh ]]
    [[ "${output}" =~ deny\ +[0-9.]+s\ +cd\ \"\$X\"\ \&\&\ \./absent\.sh ]]
}

@test "hook-verdicts: a refusal for an area, for a record and for the settings is told by its kind, without its words" {
    export GUARD_WORK_FOLDER="${H}/org/clients/acme"
    printf 'cat %s/org2/x.md\necho x > %s/.claude/projects/p/s.jsonl\necho x > %s/areas.txt\n' "${H}" "${H}" "${GUARD_CONFIG_DIR}" > "${LISTING}"
    verdicts "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    [[ "$(printf '%s\n' "${output}" | sed -n 1p)" =~ ^deny\ +[0-9.]+s\ area\ +cat ]]
    [[ "$(printf '%s\n' "${output}" | sed -n 2p)" =~ ^deny\ +[0-9.]+s\ records\ +echo ]]
    [[ "$(printf '%s\n' "${output}" | sed -n 3p)" =~ ^deny\ +[0-9.]+s\ settings\ +echo ]]
    [[ "${output}" != *"area-guard:"* ]]
}

@test "hook-verdicts: the trial runs under its own session id, whatever the caller's tab is" {
    export GUARD_WORK_FOLDER="${H}/org/clients/acme"
    printf 'cat %s/org/x.md\n' "${H}" > "${LISTING}"
    mkdir -p "${H}/org"; printf 'plain\n' > "${H}/org/x.md"
    PWA_SID=caller-tab verdicts "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    # one mark file, of a trial id of this run (never the caller's tab)
    [ "$(ls "${H}/state" | grep -cE '^hook-verdicts-[0-9]+\.json$')" -eq 1 ]
    [ -z "$(ls "${H}/state" | grep -vE '^hook-verdicts-[0-9]+\.json$' || true)" ]
}

@test "hook-verdicts: a tree whose guard no longer holds the sentences that tell the kinds stops the run" {
    local tree="${T}/tree/agent-hooks/claude-code"
    mkdir -p "${tree}"
    printf 'TRANSCRIPT_WHY = "x"\nSETTINGS_WHY = "y"\n' > "${tree}/area-guard.py"
    printf 'cd "$X" && ls\n' > "${LISTING}"
    run bash "${VERDICTS}" "${T}/tree" "${H}" "${LISTING}"
    [ "${status}" -ne 0 ]
    [[ "${output}" == *"no string with"* ]]
    printf 'SETTINGS_WHY = "y"\n' > "${tree}/area-guard.py"
    run bash "${VERDICTS}" "${T}/tree" "${H}" "${LISTING}"
    [ "${status}" -ne 0 ]
    [[ "${output}" == *"no constant TRANSCRIPT_WHY"* ]]
}
