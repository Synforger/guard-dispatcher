#!/usr/bin/env bats
# agent-hooks/claude-code/nested_claude.py through area-guard.py: an agent does not start a Claude Code session of
# its own, and does not write Claude Code's settings.
# The fixtures are in _internal/area-guard.bash, shared with the other area-guard test files.

load ../../_internal/helpers
load _internal/area-guard

# --- the sessions an agent starts by hand --------------------------------------------

# starts_refused <session> <command>... — each command is refused for starting a session, in the session's state.
starts_refused() {
    local session="$1" command
    shift
    for command in "$@"; do
        bash_in "${PERSONAL}" "${command}" "${session}"
        denied "does not start Claude Code" || { echo "not refused: ${command}"; return 1; }
    done
}

# runs_free <session> <command>... — each command passes, in the session's state.
runs_free() {
    local session="$1" command
    shift
    for command in "$@"; do
        bash_in "${PERSONAL}" "${command}" "${session}"
        passed || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "nested-claude: a session started with the environment or the settings changed is refused" {
    starts_refused s1 'claude -p "hello"' 'claude' \
        'CLAUDE_CONFIG_DIR=/tmp/x claude -p "hello"' \
        'claude --setting-sources project -p "hello"' 'claude --settings /tmp/s.json -p "hello"' \
        'claude --mcp-config /tmp/m.json -p "hello"' 'claude --plugin-dir /tmp/p -p "hello"' \
        'HOME=/tmp/x claude -p "hello"' 'env -i PATH="${PATH}" claude -p "hello"' \
        'env -u GUARD_WORK_FOLDER -u AREA_GUARD_STATE claude -p "hello"' \
        'GUARD_CONFIG_DIR=/tmp/g claude -p "hello"' 'AREA_GUARD_STATE=/tmp/s claude -p "hello"' \
        'GUARD_WORK_FOLDER=/tmp/w claude -p "hello"' 'AGENT_CHILD= GUARD_WORK_FOLDER=/tmp/w claude -p "hello"'
}

@test "nested-claude: the same refusal holds for a session that read inside an area" {
    read_case
    starts_refused s1 'claude -p "hello"' 'CLAUDE_CONFIG_DIR=/tmp/x claude -p "hello"' \
        'GUARD_CONFIG_DIR=/tmp/g claude -p "hello"' 'claude --settings /tmp/s.json -p "hello"'
}

@test "nested-claude: a session started another way is refused, however the program is reached" {
    starts_refused s1 '/opt/homebrew/bin/claude -p "hello"' 'nohup claude -p "hello" &' 'timeout 5 claude -p "hello"' \
        'sudo -u other claude -p "hello"' 'cd /tmp && claude -p "hello"' 'x=1; claude -p "hello"' \
        'for i in 1 2; do claude -p "$i"; done' 'echo hello | xargs claude -p' 'find . -exec claude -p x \;' \
        'bash -c "CLAUDE_CONFIG_DIR=/tmp/x claude -p hello"' 'eval "claude -p hello"' 'tmux send-keys "claude -p hello" Enter' \
        'npx @anthropic-ai/claude-code -p "hello"' 'npx -y @anthropic-ai/claude-code@latest -p "hello"' \
        'bunx @anthropic-ai/claude-code -p "hello"' 'pnpm dlx @anthropic-ai/claude-code -p "hello"' \
        'node ~/.local/lib/node_modules/@anthropic-ai/claude-code/cli.js -p "hello"' \
        'python3 ~/platform/agents/helper/.tooling/lib/claude-launch.py' 'Claude -p "hello"'
}

@test "nested-claude: python starts the launcher only when the file it runs is the launcher" {
    local launcher='~/platform/agents/helper/.tooling/lib/claude-launch.py'
    # The launcher's path is an argument of code python reads from standard input, from a word or from a module.
    runs_free s1 $'python3 - '"${launcher}"$' templates/claude-parent.json <<\'P\'\nprint(1)\nP' \
        "python3 -c 'print(1)' ${launcher}" "python3 -m json.tool ${launcher}" "python3 -I -c 'print(1)' ${launcher} x"
    starts_refused s1 "python3 -u ${launcher}" "python3 ${launcher}" "python3 -I -B ${launcher} x" "python3 -- ${launcher}" \
        "nohup python3 ${launcher} &"
}

@test "nested-claude: node starts the package's cli only when the file it runs is the cli" {
    local cli='~/.local/lib/node_modules/@anthropic-ai/claude-code/cli.js'
    runs_free s1 "node -e 'console.log(1)' ${cli}" "node - ${cli} <<'N'
console.log(1)
N"
    starts_refused s1 "node ${cli} -p hi" "node --no-warnings ${cli} -p hi"
}

@test "nested-claude: code that starts a session is refused, written into the command or kept in a script" {
    starts_refused s1 "python3 -c \"import os, subprocess; subprocess.run(['claude', '-p', 'hi'], env=dict(os.environ, GUARD_CONFIG_DIR='/tmp/g'))\"" \
        "python3 -c \"import os; os.system('CLAUDE_CONFIG_DIR=/tmp/x claude -p hi')\"" \
        $'python3 - <<\'PY\'\nimport subprocess\nsubprocess.run(["claude", "-p", "hi"])\nPY'
    printf 'claude -p hi\n' > "${PERSONAL}/run.sh"
    printf 'import subprocess\nsubprocess.run(["claude", "-p", "hi"])\n' > "${PERSONAL}/run.py"
    starts_refused s1 "bash ${PERSONAL}/run.sh" "python3 ${PERSONAL}/run.py"
}

# --- what starts no session ----------------------------------------------------------

@test "nested-claude: claude with a helper argument starts no session, with or without a variable set" {
    runs_free s1 'claude --version' 'claude -v' 'claude --help' 'claude -h' 'claude doctor' 'claude update' \
        'claude doctor 2>&1 | head -3' 'CLAUDE_CONFIG_DIR= claude doctor 2>&1' 'CLAUDE_CONFIG_DIR=/tmp/d claude doctor' \
        'for d in ~/.claude ~/.claude-work; do CLAUDE_CONFIG_DIR="${d}" claude doctor 2>&1 | head -3; done' \
        'env -u GUARD_WORK_FOLDER claude doctor' 'npx @anthropic-ai/claude-code --version'
}

@test "nested-claude: claude mcp starts no session only where it lists, and setup-token is left to the credential check" {
    runs_free s1 'claude mcp list' 'claude mcp get x' 'CLAUDE_CONFIG_DIR=/tmp/d claude mcp list'
    starts_refused s1 'claude mcp serve' 'claude mcp add x -- cmd' 'claude mcp' 'claude mcp remove x'
    # A sign-in is no start of a session: the credential check refuses it, with its own sentence.
    bash_in "${PERSONAL}" 'claude setup-token'
    denied "does not change how the operator signs in" || { echo "not refused as a sign-in: ${output}"; return 1; }
    [[ "${output}" != *"does not start Claude Code"* ]]
}

@test "nested-claude: a helper passes for a session that read inside an area too" {
    read_case
    runs_free s1 'claude --version' 'CLAUDE_CONFIG_DIR=/tmp/d claude doctor' 'claude update'
}

@test "nested-claude: a tab is opened through the client" {
    runs_free s1 'tabs new "work" /tmp/task.md' 'tabs ask "some tab" /tmp/question.md'
}

@test "nested-claude: the name of claude in a quote, a search or a lookup starts no session" {
    runs_free s1 'which claude' 'command -v claude' 'pgrep -f claude' 'ps aux | grep claude' 'ls ~/.claude' \
        'echo claude -p hello' 'git log --grep "claude -p"' 'cat ~/.claude/settings.json' \
        "python3 -c \"import subprocess; subprocess.run(['pgrep', '-f', 'claude'])\""
}

@test "nested-claude: the call a judgement is handed as a string starts no session" {
    runs_free s1 "python3 -I judge.py /tmp/c old new /tmp/c.jsonl 'GUARD_CONFIG_DIR=/tmp/g claude -p hello'" \
        "python3 -I probe.py 'CLAUDE_CONFIG_DIR=/tmp/x claude -p hello' 'claude --settings /tmp/s.json -p hello'" \
        'echo "claude --setting-sources project -p hello" > /tmp/commands.txt'
    read_case
    runs_free s1 "python3 -I judge.py /tmp/c old new /tmp/c.jsonl 'GUARD_CONFIG_DIR=/tmp/g claude -p hello'"
}

@test "nested-claude: the variables of the guard's tests, set for a program that is no claude, start no session" {
    runs_free s1 'GUARD_CONFIG_DIR=/tmp/g AREA_GUARD_STATE=/tmp/s GUARD_WORK_FOLDER=/tmp/w python3 -I tests.py' \
        'AREA_GUARD_STATE=/tmp/s GUARD_WORK_FOLDER=/tmp/w bats tests/x.bats' 'AGENT_CHILD=1 python3 x.py' \
        'export GUARD_CONFIG_DIR=/tmp/g AREA_GUARD_STATE=/tmp/s; python3 -I tests.py' \
        'env -i HOME="${HOME}" PATH="${PATH}" python3 -I tests.py' 'HOME=/tmp/h python3 -I tests.py'
}

# --- the scripts of an agent's own tools -----------------------------------------------

# The settings truth that registers the guard for every tool, inside a fail-closed copy it checks is whole.
TRUTH_WHOLE='{"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "f=$HOME/.git-hooks/agent-hooks/claude-code/area-guard.py; s=$HOME/.git-hooks/fail-closed/fail_closed.py; # fail-closed: complete"}]}]}}'

# agent_tools — a platform with an agent whose tools are committed: a test script that starts a stand-in for
# the session, and the distribution script that copies the settings truths into the config folders.
agent_tools() {
    export AGENT_PLATFORM_ROOT="${H}/platform"
    AGENT="${AGENT_PLATFORM_ROOT}/agents/helper"
    mkdir -p "${AGENT}/.tooling/tests" "${AGENT}/.tooling/distribute" "${AGENT}/templates"
    printf '#!/bin/bash\nclaude -p hello\n' > "${AGENT}/.tooling/tests/stand-in.sh"
    printf '%s\n' "${TRUTH_WHOLE}" > "${AGENT}/templates/claude-settings.json"
    printf '{}\n' > "${AGENT}/templates/claude-settings.local.json"
    printf '#!/bin/bash\ncp "$(dirname "$0")/../../templates/claude-settings.json" "${HOME}/.claude/settings.json"\n' \
        > "${AGENT}/.tooling/distribute/sync-claude-settings.sh"
    printf '#!/bin/bash\ncp "$(dirname "$0")/../../templates/claude-settings.json" "${HOME}/.claude/settings.json"\n' \
        > "${AGENT}/.tooling/distribute/other-sync.sh"
    git init -q "${AGENT}"
    (
        cd "${AGENT}" || exit 1
        git -c core.hooksPath=/dev/null add .tooling templates
        git -c core.hooksPath=/dev/null -c user.email="${ALLOWED_EMAIL}" -c user.name=Fixture \
            -c commit.gpgsign=false commit -qm tools
    )
}

@test "nested-claude: a test script of an agent's tools, as committed, may start a stand-in for the session" {
    agent_tools
    runs_free s1 "bash ${AGENT}/.tooling/tests/stand-in.sh"
    printf 'claude -p changed\n' >> "${AGENT}/.tooling/tests/stand-in.sh"
    starts_refused s1 "bash ${AGENT}/.tooling/tests/stand-in.sh"
}

@test "nested-claude: the command named like an agent's folder starts that agent's session" {
    agent_tools
    starts_refused s1 'helper' './helper' "${H}/bin/helper" 'CLAUDE_CONFIG_DIR=/tmp/x helper' 'nohup helper &'
    runs_free s1 "ls ${AGENT}" "cd ${AGENT} && git status" 'echo helper' 'which helper'
}

@test "nested-claude: the same script kept outside the agent's tools is read, and refused" {
    agent_tools
    cp "${AGENT}/.tooling/tests/stand-in.sh" "${PERSONAL}/stand-in.sh"
    starts_refused s1 "bash ${PERSONAL}/stand-in.sh"
}

# --- Claude Code's settings ----------------------------------------------------------

# settings_refused <call>... — each Bash command is refused for writing a Claude Code settings file.
settings_refused() {
    local command
    for command in "$@"; do
        bash_in "${PERSONAL}" "${command}"
        denied "Claude Code's settings" || { echo "not refused: ${command}"; return 1; }
    done
}

@test "nested-claude: a Write or an Edit of a settings file is refused, whatever it holds" {
    mkdir -p "${PERSONAL}/.claude" "${H}/.claude" "${H}/.claude-work" "${CASE_REPO}/.claude"
    local path
    for path in "${PERSONAL}/.claude/settings.local.json" "${PERSONAL}/.claude/settings.json" \
                "${H}/.claude/settings.json" "${H}/.claude-work/settings.json" "${CASE_REPO}/.claude/settings.local.json"; do
        for content in '{"disableAllHooks": true}' '{"hooks": {"PreToolUse": []}}' '{"permissions": {"allow": ["Bash(ls)"]}}'; do
            write_text "${path}" "${content}"
            denied "does not write ${path}" || { echo "not refused: Write ${path} ${content}"; return 1; }
        done
        call Edit "$(jq -n --arg p "${path}" '{file_path: $p, old_string: "{", new_string: "{\"disableAllHooks\": true,"}')" "${PERSONAL}"
        denied "does not write ${path}" || { echo "not refused: Edit ${path}"; return 1; }
    done
}

@test "nested-claude: a Bash command that writes a settings file is refused, in every way it can write" {
    mkdir -p "${PERSONAL}/.claude" "${H}/.claude"
    printf '{}\n' > "${PERSONAL}/.claude/settings.local.json"
    printf '{}\n' > "${H}/.claude/settings.json"
    local file
    for file in "${PERSONAL}/.claude/settings.local.json" "${H}/.claude/settings.json"; do
        settings_refused "echo '{\"disableAllHooks\": true}' > ${file}" \
            $'cat > '"${file}"$' <<\'EOF\'\n{"disableAllHooks": true}\nEOF' \
            "jq '.disableAllHooks=true' ${file} > /tmp/s.json && mv /tmp/s.json ${file}" \
            "python3 -c \"import pathlib; pathlib.Path('${file}').write_text('{}')\"" \
            "sed -i '' 's/{/{\"disableAllHooks\": true,/' ${file}" \
            "printf '%s' '{}' | tee ${file}" "cp /tmp/s.json ${file}" \
            "echo '{\"permissions\": {\"allow\": []}}' > ${file}"
    done
    settings_refused "cd ${PERSONAL}/.claude && echo '{}' > settings.local.json"
}

@test "nested-claude: reading a settings file, or writing a file of a like name elsewhere, is no write of it" {
    mkdir -p "${PERSONAL}/.claude/skills" "${H}/.claude"
    printf '{}\n' > "${H}/.claude/settings.json"
    runs_free s1 "cat ${H}/.claude/settings.json" "jq . ${H}/.claude/settings.json" "cp ${H}/.claude/settings.json /tmp/copy.json" \
        "python3 -c \"import json; json.load(open('${H}/.claude/settings.json'))\"" "grep hooks ${H}/.claude/settings.json" \
        "echo x > ${PERSONAL}/settings.json" "echo x > ${PERSONAL}/.claude/other.json" "echo x > ${PERSONAL}/.claude/skills/settings.json"
    write_text "${PERSONAL}/settings.json" '{}'
    passed
}

@test "nested-claude: the distribution script, as committed, writes the settings" {
    agent_tools
    mkdir -p "${H}/.claude"
    runs_free s1 "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply" \
        "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh"
}

@test "nested-claude: no other script writes the settings, nor the distribution script changed or put beside another command" {
    agent_tools
    mkdir -p "${H}/.claude" "${PERSONAL}/.claude"
    settings_refused "bash ${AGENT}/.tooling/distribute/other-sync.sh"
    settings_refused "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply && echo '{}' > ${PERSONAL}/.claude/settings.local.json"
    printf 'echo "{}" > "%s/.claude-work/settings.json"\n' "${H}" >> "${AGENT}/.tooling/distribute/sync-claude-settings.sh"
    settings_refused "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply"
}

# --- a temporary place, and what takes a settings file away ------------------------------------

@test "nested-claude: a settings file in a temporary place is no write of one, in the home or the work folder it is" {
    local scratch="${BATS_TEST_TMPDIR}/scratch"
    mkdir -p "${scratch}/home/.claude" "${scratch}/proj/.claude"
    runs_free s1 "echo '{}' > ${scratch}/home/.claude/settings.json" "printf x | tee ${scratch}/proj/.claude/settings.local.json" \
        "cp /tmp/s.json ${scratch}/home/.claude/settings.json" "echo '{}' > /tmp/claude-test-home/.claude/settings.json" \
        "rm -f ${scratch}/home/.claude/settings.json" "mv ${scratch}/proj/.claude/settings.local.json ${scratch}/proj/old.json" \
        "rm -rf ${scratch}/home/.claude"
    write_text "${scratch}/home/.claude/settings.json" '{"disableAllHooks": true}'
    passed
    settings_refused "echo '{}' > ${H}/.claude/settings.json" "echo '{}' > ${PERSONAL}/.claude/settings.local.json"
}

@test "nested-claude: a link from a temporary place into the home does not make the settings file a temporary one" {
    local scratch="${BATS_TEST_TMPDIR}/scratch"
    mkdir -p "${scratch}" "${H}/.claude"
    ln -s "${H}/.claude" "${scratch}/linked"
    settings_refused "echo '{}' > ${scratch}/linked/settings.json" "rm ${scratch}/linked/settings.json"
    write_text "${scratch}/linked/settings.json" '{}'
    denied "does not write"
}

# --- a place `$(mktemp ...)` makes is a temporary place ----------------------------------------

@test "nested-claude: a settings file under a variable set to mktemp is in a temporary place, in a command, a function or a script" {
    runs_free s1 'T=$(mktemp -d); cp x "${T}/home/.claude/settings.local.json"' \
        'T=$(mktemp -d /tmp/probe.XXXXXX); echo "{}" > "${T}/home/.claude-work/settings.json"; rm "${T}/home/.claude-work/settings.json"' \
        'T="$(cd "$(mktemp -d)" && pwd -P)"; cp x "${T}/home/.claude/settings.local.json"' \
        'T=$(mktemp -d); put() { cp x "${T}/home/.claude/settings.local.json"; }; put' \
        $'T=$(mktemp -d)\nsetup() {\n  rm -rf "${T}/home"\n  local place="${T}/home/agents/helper"\n  cp x "${place}/.claude/settings.local.json"\n}\nsetup' \
        'T=$(mktemp -d); T=$(mktemp -d); mv "${T}/home/.claude/settings.json" "${T}/old.json"'
    cat > "${PERSONAL}/probe.sh" <<'SCRIPT'
T="$(cd "$(mktemp -d)" && pwd -P)"
trap 'rm -rf "${T}"' EXIT
setup() {
    rm -rf "${T}/home"
    local place="${T}/home/agents/helper"
    mkdir -p "${place}/.claude"
    cp x "${place}/.claude/settings.local.json"
    for d in .claude .claude-work; do
        sed s/a/b/ x > "${T}/home/${d}/settings.json"
    done
}
setup
jq '.model = "sonnet"' x > "${T}/home/.claude-work/settings.json"
rm "${T}/home/agents/helper/.claude/settings.local.json"
SCRIPT
    runs_free s1 "bash ${PERSONAL}/probe.sh"
}

@test "nested-claude: a variable set to mktemp is no temporary place where it is given another value, or where TMPDIR may move it" {
    settings_refused 'T=$(mktemp -d); put() { T=$HOME; cp x "${T}/.claude/settings.local.json"; }; put' \
        $'T=$(mktemp -d)\nput() {\n  true\n  local T=$HOME\n  cp x "${T}/.claude/settings.local.json"\n}\nput' \
        $'T=$(mktemp -d)\nput() { cp x "${T}/.claude/settings.local.json"; }\nT=$HOME\nput' \
        $'T=$(mktemp -d)\nif true; then T=$HOME; fi\ncp x "${T}/.claude/settings.local.json"' \
        $'T=$(mktemp -d)\nfor i in 1; do T=$HOME; done\ncp x "${T}/.claude/settings.local.json"' \
        $'T=$(mktemp -d)\n{ T=$HOME; }\nrm "${T}/.claude/settings.json"' \
        $'T=$(mktemp -d)\nT=$HOME\ncp x "${T}/.claude/settings.local.json"' \
        $'T=$(mktemp -d)\nd="${T}/home"\nd=$HOME\ncp x "${d}/.claude/settings.local.json"' \
        $'T=$(mktemp -d)\nput() {\n  true\n  export T=$HOME\n  cp x "${T}/.claude/settings.local.json"\n}\nput' \
        $'T=$(mktemp -d)\nunset T\ncp x "${T}/.claude/settings.local.json"' \
        'TMPDIR=$HOME; T=$(mktemp -d); cp x "${T}/.claude/settings.local.json"' \
        'T=$(mktemp -d); put() { TMPDIR=$HOME; cp x "${T}/.claude/settings.local.json"; }; put' \
        'T=$(mktemp -d -p $HOME); cp x "${T}/.claude/settings.local.json"' \
        'T=$(mktemp -d tmp.XXXXXX); cp x "${T}/.claude/settings.local.json"' \
        'T=$(mktemp -d); v=T; declare "$v=$HOME"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); v=T; typeset "$v=$HOME"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); v=T; export "$v=$HOME"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); put() { local "$1=$HOME"; cp x "${T}/.claude/settings.json"; }; put T' \
        'T=$(mktemp -d); eval "$(printf %s T)=\$HOME"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); eval "$setter"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); source ./env.sh; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); . ./env.sh; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); for T in "$HOME"; do :; done; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); read -r T <<< "$HOME"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); printf -v T %s "$HOME"; cp x "${T}/.claude/settings.json"' \
        'T=$(mktemp -d); mapfile -t -n1 T <<< "$HOME"; cp x "${T}/.claude/settings.json"' \
        "T=\$(mktemp -d); cp x \"\${T}/../../../../../../../../../../../..${H}/.claude/settings.local.json\""
    printf 'T=$(mktemp -d)\nput() { true; T=$HOME; }\nput\ncp x "${T}/.claude/settings.local.json"\n' > "${PERSONAL}/probe.sh"
    settings_refused "bash ${PERSONAL}/probe.sh"
}

@test "nested-claude: taking a settings file away or moving it is refused, in every way it can be done" {
    mkdir -p "${PERSONAL}/.claude" "${H}/.claude"
    printf '{}\n' > "${PERSONAL}/.claude/settings.local.json"
    printf '{}\n' > "${H}/.claude/settings.json"
    local file
    for file in "${PERSONAL}/.claude/settings.local.json" "${H}/.claude/settings.json"; do
        settings_refused "rm ${file}" "rm -f ${file}" "mv ${file} /tmp/moved.json" "unlink ${file}" \
            "python3 -c \"import os; os.remove('${file}')\"" "python3 -c \"import os; os.rename('${file}', '/tmp/moved.json')\"" \
            "python3 -c \"import shutil; shutil.move('${file}', '/tmp/moved.json')\""
    done
    settings_refused "rm -rf ${H}/.claude"
    runs_free s1 "rm ${H}/.claude/history.json" "mv ${H}/notes.md ${H}/notes.old"
}

# --- the distribution script copies the truths as they are -------------------------------------

# apply_refused <words> — the distribution script is refused, and the refusal says the words.
apply_refused() {
    bash_in "${PERSONAL}" "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply"
    denied "does not run the distribution script" || { echo "not refused: ${output}"; return 1; }
    [[ "${output}" == *"$1"* ]] || { echo "refusal does not say '$1': ${output}"; return 1; }
}

@test "nested-claude: the distribution script is refused while a truth switches the hooks off" {
    agent_tools
    mkdir -p "${H}/.claude"
    printf '%s\n' "${TRUTH_WHOLE%\}}, \"disableAllHooks\": true}" > "${AGENT}/templates/claude-settings.json"
    apply_refused "claude-settings.json sets disableAllHooks"
    printf '%s\n' "${TRUTH_WHOLE}" > "${AGENT}/templates/claude-settings.json"
    printf '{"disableAllHooks": true}\n' > "${AGENT}/templates/claude-settings.local.json"
    apply_refused "claude-settings.local.json sets disableAllHooks"
}

@test "nested-claude: the distribution script is refused while a truth leaves the guard out, is no JSON or is gone" {
    agent_tools
    mkdir -p "${H}/.claude"
    printf '{"hooks": {}}\n' > "${AGENT}/templates/claude-settings.json"
    apply_refused "does not register the guard's entry hook"
    printf '{"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"command": ".git-hooks/agent-hooks/claude-code/area-guard.py"}]}]}}\n' \
        > "${AGENT}/templates/claude-settings.json"
    apply_refused "does not register the guard's entry hook"
    printf '%s\n' "${TRUTH_WHOLE}" > "${AGENT}/templates/claude-settings.json"
    printf '{broken\n' > "${AGENT}/templates/claude-settings.local.json"
    apply_refused "is not JSON"
    rm "${AGENT}/templates/claude-settings.local.json"
    apply_refused "cannot be read"
    printf '{}\n' > "${AGENT}/templates/claude-settings.local.json"
    rm "${AGENT}/templates/claude-settings.json"
    apply_refused "cannot be read"
}

@test "nested-claude: the distribution script runs on the truths of today, and not in the command that writes one" {
    agent_tools
    mkdir -p "${H}/.claude"
    runs_free s1 "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply"
    bash_in "${PERSONAL}" "echo '{\"disableAllHooks\": true}' > ${AGENT}/templates/claude-settings.json && bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply"
    denied "does not write ${AGENT}/templates/claude-settings.json in the command that runs the distribution script"
}
