#!/usr/bin/env bats
# scripts/weekly-audit.sh --recheck: the repositories the last weekly run reported are audited again with
# today's guard into a log of their own, and nothing the weekly run keeps is touched.
#
# A throwaway HOME holds the audit's settings and logs; the repositories are fixtures whose history carries
# the sentinel of the fixture word list, and a gh stub answers every GitHub call. "The guard fixed since"
# is a word list that no longer names the sentinel.

load ../_internal/helpers

setup() {
    setup_words
    export STUB_SENTINEL=""
    setup_gh_stub
    export HOME="${BATS_TEST_TMPDIR}/home"
    CONF="${HOME}/.config/guard-dispatcher/weekly-audit.conf"
    KNOWN_DIR="${HOME}/.config/guard-dispatcher/known"
    LOGS="${HOME}/.local/state/guard-dispatcher"
    AUDIT="${GUARD_ROOT}/scripts/weekly-audit.sh"
    mkdir -p "$(dirname "${CONF}")"
    mk_repo synforger
    LEAKY="$(pwd)"
    leak_in_history old
    mk_repo synforger
    TIDY="$(pwd)"
    printf 'REPOS_GLOB="%s %s"\n' "${LEAKY}" "${TIDY}" > "${CONF}"
}

# fix_word_list — the guard no longer names what the history carries.
fix_word_list() {
    printf 'XOtherWordX7q3z\n' > "${ANON_WORDS_FILE}"
}

# recheck_log — the one recheck log there is.
recheck_log() {
    local logs=("${LOGS}"/recheck-*.log)
    [ "${#logs[@]}" -eq 1 ] && [ -f "${logs[0]}" ] || return 1
    printf '%s' "${logs[0]}"
}

@test "recheck: a repository the weekly run reported and the guard no longer reports is written clean, and exits 0" {
    run bash "${AUDIT}"
    [ "$status" -eq 1 ]
    fix_word_list
    before="$(cksum "${LOGS}"/weekly-audit-*.log)"
    run bash "${AUDIT}" --recheck
    [ "$status" -eq 0 ]
    log="$(recheck_log)"
    [[ "$(basename "${log}")" != weekly-audit-* ]]                    # the weekly runs' glob does not take it
    grep -qE '^recheck of weekly-audit-[0-9-]+\.log at [0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z$' <(head -1 "${log}")
    grep -qE -- "^--- ${LEAKY} \(full, area -\) ---$" "${log}"
    grep -qxF -- "--- ${LEAKY}: clean ---" "${log}"
    ! grep -qF -- "${TIDY}" "${log}"                                  # the clean one was not reported, so not looked at again
    [ "$(tail -1 "${log}")" = "=== done: 0 repo(s) with findings ===" ]
    [ "$(cksum "${LOGS}"/weekly-audit-*.log)" = "${before}" ]         # the weekly log is the record of its run
    [ ! -e "${KNOWN_DIR}" ]
    [ ! -e "${LOGS}/audit-state/$(basename "${LEAKY}").last" ]        # a clean recheck does not move the incremental line
}

@test "recheck: a finding that is still there is written as FINDINGS and exits 1, and no report or record is made" {
    mkdir -p "${BATS_TEST_TMPDIR}/messages"
    printf 'MESSAGE_DIR="%s"\n' "${BATS_TEST_TMPDIR}/messages" >> "${CONF}"
    run bash "${AUDIT}"
    [ "$status" -eq 1 ]
    [ "$(ls "${BATS_TEST_TMPDIR}/messages" | wc -l)" -eq 1 ]
    run bash "${AUDIT}" --recheck
    [ "$status" -eq 1 ]
    log="$(recheck_log)"
    grep -qxF -- "--- ${LEAKY}: FINDINGS ---" "${log}"
    [ "$(tail -1 "${log}")" = "=== done: 1 repo(s) with findings ===" ]
    [ "$(ls "${BATS_TEST_TMPDIR}/messages" | wc -l)" -eq 1 ]
    [ ! -e "${KNOWN_DIR}" ]
}

@test "recheck: the known record is honoured as the weekly run does, and one the settings would make is made in a scratch folder" {
    run bash "${AUDIT}" --accept "${LEAKY}"
    [ "$status" -eq 0 ]
    printf 'ACCEPT_BEFORE="2020-01-01T00:00:00Z"\n' >> "${CONF}"
    run bash "${AUDIT}"                                               # the record is newer than ACCEPT_BEFORE: used as it stands
    [ "$status" -eq 0 ]
    # a finding the record does not hold: the repository reports it again
    (cd "${LEAKY}" && leak_in_history later)
    run bash "${AUDIT}"
    [ "$status" -eq 1 ]
    known_sum="$(cksum "${KNOWN_DIR}/$(basename "${LEAKY}").known")"
    run bash "${AUDIT}" --recheck "${LEAKY}"
    [ "$status" -eq 1 ]
    log="$(recheck_log)"
    grep -qE -- "^--- ${LEAKY} \([^,]+, known findings accepted, area -\) ---$" "${log}"
    [ "$(cksum "${KNOWN_DIR}/$(basename "${LEAKY}").known")" = "${known_sum}" ]
    # no record at all, and the settings ask for one as of ACCEPT_BEFORE: it is made, but only for this look
    rm "${KNOWN_DIR}/$(basename "${LEAKY}").known"
    rm "${log}"
    run bash "${AUDIT}" --recheck "${LEAKY}"
    log="$(recheck_log)"
    grep -qE -- "^--- ${LEAKY} \([^,]+, known findings accepted before 2020-01-01T00:00:00Z, area -\) ---$" "${log}"
    [ ! -e "${KNOWN_DIR}/$(basename "${LEAKY}").known" ]
}

@test "recheck: a named repository is audited whether the weekly run reported it or not; one the audit does not cover is refused" {
    run bash "${AUDIT}"
    [ "$status" -eq 1 ]
    run bash "${AUDIT}" --recheck "${TIDY}"
    [ "$status" -eq 0 ]
    log="$(recheck_log)"
    grep -qxF -- "--- ${TIDY}: clean ---" "${log}"
    ! grep -qF -- "${LEAKY}" "${log}"
    mk_repo synforger
    run bash "${AUDIT}" --recheck "$(pwd)"
    [ "$status" -eq 2 ]
    [[ "$output" == *"is not a repository of the weekly audit"* ]]
}

@test "recheck: with no weekly run that reached its last line there is nothing to look at again, and it exits 2" {
    run bash "${AUDIT}" --recheck
    [ "$status" -eq 2 ]
    [ ! -e "${LOGS}"/recheck-*.log ]
    mkdir -p "${LOGS}"
    printf '=== weekly anon audit: 2026-11-15 (00:00:05) ===\n--- %s: FINDINGS ---\n' "${LEAKY}" > "${LOGS}/weekly-audit-2026-11-15.log"
    run bash "${AUDIT}" --recheck
    [ "$status" -eq 2 ]
    [[ "$output" == *"no weekly run has finished"* ]]
}

@test "recheck: the newest run that finished is the one looked at again, and a recheck log is never taken for a run" {
    mkdir -p "${LOGS}"
    printf '=== weekly anon audit: 2026-11-08 (00:00:05) ===\n--- %s: FINDINGS ---\n=== done: 1 repo(s) with findings ===\n' "${TIDY}" > "${LOGS}/weekly-audit-2026-11-08.log"
    printf '=== weekly anon audit: 2026-11-15 (00:00:05) ===\n--- %s: FINDINGS ---\n=== done: 1 repo(s) with findings ===\n=== weekly anon audit: 2026-11-15 (09:00:00) ===\n--- %s: FINDINGS ---\n' "${LEAKY}" "${TIDY}" > "${LOGS}/weekly-audit-2026-11-15.log"
    printf 'recheck of weekly-audit-2026-11-15.log at 2026-11-16T00:00:00Z\n=== done: 0 repo(s) with findings ===\n' > "${LOGS}/recheck-2026-11-16T00-00-00Z.log"
    run python3 "${GUARD_ROOT}/scripts/_internal/audit_recheck.py" "${LOGS}"
    [ "$status" -eq 0 ]
    [ "${lines[0]}" = "weekly-audit-2026-11-15.log" ]
    [ "${lines[1]}" = "${LEAKY}" ]
    [ "${#lines[@]}" -eq 2 ]
}

@test "recheck: a repository of that run the audit no longer covers is named as left out, and the others are still looked at" {
    printf 'REPOS_GLOB="%s"\n' "${TIDY}" > "${CONF}"
    mkdir -p "${LOGS}"
    printf '=== weekly anon audit: 2099-01-01 (00:00:05) ===\n--- %s: FINDINGS ---\n--- %s: FINDINGS ---\n=== done: 2 repo(s) with findings ===\n' "${LEAKY}" "${TIDY}" > "${LOGS}/weekly-audit-2099-01-01.log"
    run bash "${AUDIT}" --recheck
    [ "$status" -eq 0 ]
    log="$(recheck_log)"
    grep -qxF -- "left out: ${LEAKY} (not audited now)" "${log}"
    grep -qxF -- "--- ${TIDY}: clean ---" "${log}"
}
