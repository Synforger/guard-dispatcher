#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — command forms a review judged the guard's reading of a
# command with: heredocs, lines shlex cannot split, spellings of a sign-in change, and writes after
# HOME is changed. Each form keeps the verdict written beside it in gate-probes/<source>.txt, whole
# hook, one process per file (gate-probes/judge.py). A form the hook judges otherwise than it should
# keeps today's verdict, with the reason on the lines above it; a change of the hook that moves one
# changes that line too.
#
# A throwaway HOME with no areas and no files of its own; nothing in a form is run.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
PROBES="${GUARD_ROOT}/tests/agent-hooks/claude-code/gate-probes"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    mkdir -p "${H}/work"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER GUARD_TAB_BINDINGS PWA_SID
    mkdir -p "${GUARD_CONFIG_DIR}"
}

# judged <source> <forms> [--literal] — every form of gate-probes/<source>.txt keeps its verdict,
# and the file still holds that many forms, so none is dropped unseen.
judged() {
    run python3 "${PROBES}/judge.py" "${HOOK}" "${PROBES}/$1.txt" "${H}/work" "${@:3}"
    [ "${status}" -eq 0 ] && [ "${lines[${#lines[@]} - 1]}" = "$2 forms, 0 judged otherwise" ] \
        || { echo "${output}"; return 1; }
}

@test "gate probes: heredoc bodies that run as code are held, bodies written as data pass" {
    judged heredoc_probe 39
}

@test "gate probes: everyday commands pass beside other spellings of a sign-in change" {
    judged credential_probes 76
}

@test "gate probes: a sign-in change behind a program that runs it, and key files removed or moved" {
    judged credential_probes2 46
}

@test "gate probes: everyday commands around the credential lines, and the readings beside them" {
    judged credential_probes3 49
}

@test "gate probes: auth with options between it and its subcommand" {
    judged credential_probes4 11
}

@test "gate probes: auth as a name rather than a subcommand" {
    judged credential_probes5 8
}

@test "gate probes: a transcript written after HOME is changed and changed back" {
    judged home_probes 10 --literal
}

@test "gate probes: a transcript write handed to another shell" {
    judged home_probes2 8 --literal
}

@test "gate probes: lines shlex cannot split, as bash and zsh run them" {
    judged unsplit_probes 106
}

@test "gate probes: heredocs fed to su, setsid and ssh, in lines that split and lines that do not" {
    judged unsplit_accepted 16
}

@test "gate probes: the forms a change of the reading turns on" {
    judged unsplit_key 20
}

@test "gate probes: a << that opens no heredoc, with a command on a later line" {
    judged shift_probes 3
}

@test "gate probes: around arithmetic, and lines with a \$'…' string" {
    judged arith_probes 51
}

@test "gate probes: commands after a << in arithmetic, and after a (( that is a nested subshell" {
    judged scope_254 23
}

@test "gate probes: a \$(( that opens a subshell inside a substitution" {
    judged scope2_probes 4
}

@test "gate probes: a form judged otherwise than its line says, and a lost form, turn the test red" {
    printf '%s\n' '# a comment' 'hold echo nothing' 'pass gh auth login' > "${BATS_TEST_TMPDIR}/wrong.txt"
    run python3 "${PROBES}/judge.py" "${HOOK}" "${BATS_TEST_TMPDIR}/wrong.txt" "${H}/work"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"wrong.txt:2: pass, expected hold: 'echo nothing'"* ]]
    [[ "${output}" == *"wrong.txt:3: hold, expected pass: 'gh auth login'"* ]]
    [ "${lines[${#lines[@]} - 1]}" = "2 forms, 2 judged otherwise" ]
    printf '# no form\n' > "${BATS_TEST_TMPDIR}/empty.txt"
    run python3 "${PROBES}/judge.py" "${HOOK}" "${BATS_TEST_TMPDIR}/empty.txt" "${H}/work"
    [ "${status}" -eq 1 ]
    run judged shift_probes 4
    [ "${status}" -eq 1 ]
}
