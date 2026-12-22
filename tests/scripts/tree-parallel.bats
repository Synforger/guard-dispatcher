#!/usr/bin/env bats
# scripts/tree-parallel.sh: the guard's reader and the tree reader run side by side over the Bash calls of
# the conversation records, and what differs is kept without the commands' text.
#
# A throwaway HOME holds the records of two accounts, and a throwaway platform root the guard's state.

load ../_internal/helpers

setup() {
    command -v shfmt >/dev/null || { echo "shfmt is not installed: brew install shfmt (or the release binary)" >&2; return 1; }
    T="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    export HOME="${T}/home" AGENT_PLATFORM_ROOT="${T}/root"
    unset CLAUDE_CONFIG_DIR
    mkdir -p "${HOME}/.claude/projects/p" "${HOME}/.claude-work/projects/q"
    PARALLEL="${GUARD_ROOT}/scripts/tree-parallel.sh"
    STATE="${AGENT_PLATFORM_ROOT}/state/guard/tree-parallel"
    OUT="${STATE}/differences.jsonl"
}

# record <file> <time> <command> — append one Bash call to a conversation record.
record() {
    jq -nc --arg at "$2" --arg command "$3" \
        '{timestamp: $at, cwd: "/w", message: {content: [{type: "tool_use", name: "Bash", input: {command: $command}}]}}' >> "$1"
}
# rows <row kind> — the output's lines of one kind.
rows() { jq -c "select(.row == \"$1\")" "${OUT}"; }

HEREDOC=$'cat <<\'EOF\'\nbody-of-the-heredoc-zq81\nEOF'
SPLIT='args first-word-kv20 $(echo inner-word-mm47) last-word-pp93'

@test "tree-parallel: each differing command is kept as an HMAC, its length and its kinds; no text of a command is written" {
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-01T00:00:00.000Z "${HEREDOC}"
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-01T00:00:01.000Z "ls -la"
    record "${HOME}/.claude-work/projects/q/t.jsonl" 2026-01-01T00:00:02.000Z "${SPLIT}"
    run bash "${PARALLEL}" --since 2000-01-01T00:00:00Z
    [ "${status}" -eq 0 ]
    [ "$(rows difference | wc -l | tr -d ' ')" -eq 2 ]
    [ "$(rows difference | jq -c '.kinds' | sort | tr '\n' ' ')" = '["heredoc_end_word"] ["substitution_read_twice","substitution_text","substitution_splits_holder"] ' ]
    [ "$(rows difference | jq -r '.bytes' | sort -n | tr '\n' ' ')" = "$(printf '%s' "${HEREDOC}" | wc -c | tr -d ' ') $(printf '%s' "${SPLIT}" | wc -c | tr -d ' ') " ]
    [ "$(rows run | jq -c '[.commands, .differing]')" = "[3,2]" ]
    [ "$(rows run | jq -r '.until')" = "2026-01-01T00:00:02+00:00" ]
    local word
    for word in body-of-the-heredoc-zq81 first-word-kv20 inner-word-mm47 last-word-pp93 args EOF "ls -la"; do
        ! grep -qF -- "${word}" "${OUT}"
        ! grep -qF -- "${word}" <<< "${output}"
    done
    [ "$(stat -c %a "${STATE}/key" 2>/dev/null || stat -f %Lp "${STATE}/key")" = "600" ]
    [ "$(stat -c %a "${OUT}" 2>/dev/null || stat -f %Lp "${OUT}")" = "600" ]
}

@test "tree-parallel: the same command gives the same HMAC, in two records and in two runs, under this machine's key" {
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-01T00:00:00.000Z "${SPLIT}"
    record "${HOME}/.claude-work/projects/q/t.jsonl" 2026-01-01T00:00:01.000Z "${SPLIT}"
    run bash "${PARALLEL}" --since 2000-01-01T00:00:00Z
    [ "${status}" -eq 0 ]
    run bash "${PARALLEL}" --since 2000-01-01T00:00:00Z
    [ "${status}" -eq 0 ]
    [ "$(rows difference | wc -l | tr -d ' ')" -eq 2 ]
    [ "$(rows difference | jq -r '.hmac' | sort -u | wc -l | tr -d ' ')" -eq 1 ]
    # It is an HMAC under the key, not a bare hash of the command: a bare hash of a short command is found again by trying.
    local key expected
    key="$(od -An -tx1 "${STATE}/key" | tr -d ' \n')"
    expected="$(printf '%s' "${SPLIT}" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:${key}" | awk '{print $NF}')"
    [ "$(rows difference | jq -r '.hmac' | sort -u)" = "${expected}" ]
    [ "${expected}" != "$(printf '%s' "${SPLIT}" | openssl dgst -sha256 | awk '{print $NF}')" ]
}

@test "tree-parallel: a run reads only the calls after the last run's, and with --if-due runs once a day" {
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-01T00:00:00.000Z "${SPLIT}"
    run bash "${PARALLEL}" --since 2000-01-01T00:00:00Z
    [ "${status}" -eq 0 ]
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-02T00:00:00.000Z "${HEREDOC}"
    run bash "${PARALLEL}"
    [ "${status}" -eq 0 ]
    [ "$(rows run | jq -c '[.commands, .differing]' | tr '\n' ' ')" = "[1,1] [1,1] " ]
    [ "$(rows difference | jq -c '.kinds' | tr '\n' ' ')" = '["substitution_read_twice","substitution_text","substitution_splits_holder"] ["heredoc_end_word"] ' ]
    run bash "${PARALLEL}" --if-due
    [ "${status}" -eq 0 ]
    [ "$(rows run | wc -l | tr -d ' ')" -eq 2 ]
}

@test "tree-parallel: a machine without shfmt records that it skipped, and reads no record" {
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-01T00:00:00.000Z "${SPLIT}"
    local bare="${T}/bare" tool
    mkdir -p "${bare}"
    for tool in python3 dirname; do ln -s "$(command -v "${tool}")" "${bare}/${tool}"; done
    run env PATH="${bare}" "$(command -v bash)" "${PARALLEL}" --if-due
    [ "${status}" -eq 0 ]
    [ "$(rows run | jq -r '.skipped')" = "shfmt is not installed" ]
    [ -z "$(rows difference)" ]
    [ ! -e "${STATE}/key" ]
    run env PATH="${bare}" "$(command -v bash)" "${PARALLEL}" --if-due
    [ "$(rows run | wc -l | tr -d ' ')" -eq 1 ]
}

@test "tree-parallel: after a skipped run, the next run goes on from the last run that read" {
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-01T00:00:00.000Z "${SPLIT}"
    run bash "${PARALLEL}" --since 2000-01-01T00:00:00Z
    [ "${status}" -eq 0 ]
    local bare="${T}/bare" tool
    mkdir -p "${bare}"
    for tool in python3 dirname; do ln -s "$(command -v "${tool}")" "${bare}/${tool}"; done
    run env PATH="${bare}" "$(command -v bash)" "${PARALLEL}"
    [ "$(rows run | jq -r '.skipped' | tail -1)" = "shfmt is not installed" ]
    record "${HOME}/.claude/projects/p/s.jsonl" 2026-01-02T00:00:00.000Z "${HEREDOC}"
    run bash "${PARALLEL}"
    [ "${status}" -eq 0 ]
    [ "$(rows run | tail -1 | jq -c '[.since, .commands, .differing]')" = '["2026-01-01T00:00:00+00:00",1,1]' ]
    [ "$(rows difference | jq -c '.kinds' | tail -1)" = '["heredoc_end_word"]' ]
}
