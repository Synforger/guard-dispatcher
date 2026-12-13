# shellcheck shell=bash
# What a test file asks of the hook's answer. Every file under tests/agent-hooks/claude-code takes it from
# here, by `load _internal/verdicts` or through a fixture file that loads it.

# Whether the hook refused the call. With a word, the refusal must say it too.
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* && "${output}" == *"${1:-}"* ]]; }
