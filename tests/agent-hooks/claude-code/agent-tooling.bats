#!/usr/bin/env bats
# agent-hooks/claude-code/agent_tooling.py — the walk a script makes of the folder it is run in
# (`os.walk(".")`) reads every file under that folder, but for a script of an agent's own tools
# (`<agents>/<agent>/.tooling/`) as the agent's git committed it.
#
# A throwaway platform holds an agent's folder, a git repository, with a client's folder under it.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
WALK='import os
for top, _, names in os.walk("."):
    print([open(os.path.join(top, name)).read() for name in names])'

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    PLATFORM="${H}/platform"
    AGENT="${PLATFORM}/agents/helper"
    CASE="${AGENT}/projects/acme"
    mkdir -p "${CASE}" "${AGENT}/.tooling" "${AGENT}/_scratch"
    printf 'client value 12.3456\n' > "${CASE}/plan.txt"
    printf '%s\n' "${WALK}" > "${AGENT}/.tooling/x.py"
    printf 'python3 .tooling/x.py\n' > "${AGENT}/.tooling/run.sh"

    export HOME="${H}"
    export AGENT_PLATFORM_ROOT="${PLATFORM}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'client ~/platform/agents/helper/projects/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${AGENT}"

    git init -q "${AGENT}"
    commit_tools "${AGENT}"
}

# commit_tools <folder> — commit the tools of the repository in the folder.
commit_tools() {
    (
        cd "$1" || exit 1
        git -c core.hooksPath=/dev/null add .tooling
        git -c core.hooksPath=/dev/null -c user.email="${ALLOWED_EMAIL}" -c user.name=Fixture \
            -c commit.gpgsign=false commit -qm tools
    )
}

# bash_in <command> [cwd] — run the hook on one Bash call.
bash_in() {
    local event
    event="$(jq -n --arg command "$1" --arg cwd "${2:-${AGENT}}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
# refused — the call is denied because it reads inside the client.
refused() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] \
        && [[ "${output}" == *"this call reads inside client"* ]] || { echo "not refused: ${output}"; return 1; }
}

@test "agent tooling: a committed script of an agent's tools walks the folder it is run in" {
    local command
    for command in 'python3 .tooling/x.py' "python3 ${AGENT}/.tooling/x.py" 'bash .tooling/run.sh' \
                   'python3 - < .tooling/x.py' 'cat .tooling/x.py | python3 -' 'uv run .tooling/x.py'; do
        bash_in "${command}"; passed || { echo "counted: ${command}"; return 1; }
    done
}

@test "agent tooling: a script of the tools changed since the commit is counted" {
    printf 'print("more")\n' >> "${AGENT}/.tooling/x.py"
    bash_in 'python3 .tooling/x.py'; refused
    bash_in 'bash .tooling/run.sh'; refused
    # staged, and still not what HEAD holds
    (cd "${AGENT}" && git -c core.hooksPath=/dev/null add .tooling/x.py)
    bash_in 'python3 .tooling/x.py'; refused
}

@test "agent tooling: code written into the command, a scratch script and a script git does not hold are counted" {
    bash_in "python3 -c '${WALK}'"; refused
    bash_in "python3 <<'PY'
${WALK}
PY"; refused
    cp "${AGENT}/.tooling/x.py" "${AGENT}/_scratch/y.py"
    bash_in 'python3 _scratch/y.py'; refused
    cp "${AGENT}/.tooling/x.py" "${AGENT}/.tooling/new.py"
    bash_in 'python3 .tooling/new.py'; refused
    printf "python3 -c '%s'\n" "${WALK}" > "${AGENT}/_scratch/run.sh"
    bash_in 'bash _scratch/run.sh'; refused
}

@test "agent tooling: a command that writes to a committed script before running it is counted" {
    bash_in "cat >> .tooling/x.py <<'EOF'
print(1)
EOF
python3 .tooling/x.py"; refused
}

@test "agent tooling: committed tools of a folder that is no agent's are counted" {
    local other="${H}/other"
    mkdir -p "${other}/.tooling"
    printf '%s\n' "${WALK}" > "${other}/.tooling/x.py"
    git init -q "${other}"
    commit_tools "${other}"
    bash_in "python3 ${other}/.tooling/x.py"; refused
    # an agent's folder with no git of its own
    mkdir -p "${PLATFORM}/agents/bare/.tooling"
    printf '%s\n' "${WALK}" > "${PLATFORM}/agents/bare/.tooling/x.py"
    bash_in "python3 ${PLATFORM}/agents/bare/.tooling/x.py"; refused
}

@test "agent tooling: a committed script is held to a folder it is handed" {
    printf 'import os, sys\nlist(os.walk(sys.argv[1]))\n' > "${AGENT}/.tooling/z.py"
    commit_tools "${AGENT}"
    bash_in 'python3 .tooling/z.py .'; refused
    bash_in 'python3 .tooling/z.py projects'; refused
    bash_in 'python3 .tooling/z.py rules'; passed
}
