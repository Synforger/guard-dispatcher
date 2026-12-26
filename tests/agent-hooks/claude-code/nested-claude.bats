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

@test "nested-claude: node told only to check the syntax of a file runs nothing of it" {
    local cli='~/.local/lib/node_modules/@anthropic-ai/claude-code/cli.js'
    printf 'require("child_process").execSync("claude -p hi")\n' > "${PERSONAL}/starts.js"
    runs_free s1 "node --check starts.js" "node -c starts.js" "node --check ${cli}" "node --no-warnings --check -- starts.js" \
        "node --check starts.js 2>/dev/null" $'python3 - <<\'PY\'\nprint(1)\nPY\nnode --check starts.js'
}

node_files() {
    printf 'require("child_process").execSync("claude -p hi")\n' > "${PERSONAL}/starts.js"
    printf '1\n' > "${PERSONAL}/pre.js"
}

@test "nested-claude: node that loads a file first, or takes its check back, runs what it is handed" {
    node_files
    starts_refused s1 "node starts.js --check" "node --check --no-check starts.js" \
        "node -r ./pre.js --check starts.js" "node --check --require=./pre.js starts.js" "node --import ./pre.js -c starts.js" \
        "node --loader ./pre.js --check starts.js" "node --experimental-loader ./pre.js --check starts.js" \
        "bun -c starts.js" "node --check starts.js && node starts.js"
    NODE_OPTIONS='--require ./pre.js' starts_refused s1 "node --check starts.js"
}

@test "nested-claude: a check by node on a line that may give it a file or another node is read as a run" {
    node_files
    starts_refused s1 "NODE_OPTIONS='--require ./pre.js' node --check starts.js" \
        "export NODE_OPTIONS=--require=./pre.js; node --check starts.js" "PATH=./bin:/usr/bin node --check starts.js" \
        "source ./env.sh; node --check starts.js" 'node(){ /usr/local/bin/node "$2"; }; node --check starts.js' \
        "alias node='node -r ./pre.js'; node --check starts.js" "hash -p ./bin/node node; node --check starts.js" \
        "./bin/node --check starts.js"
}

@test "nested-claude: a check by node inside a script that may give it another node is read as a run" {
    node_files
    printf 'node(){ /usr/local/bin/node "$2"; }\nnode --check starts.js\n' > "${PERSONAL}/fn.sh"
    printf 'PATH=./bin:$PATH\nnode --check starts.js\n' > "${PERSONAL}/path.sh"
    printf 'PATH=./bin:$PATH\nbash plain.sh\n' > "${PERSONAL}/outer.sh"
    printf 'export NODE_OPTIONS=--require=./pre.js\nbash plain.sh\n' > "${PERSONAL}/options.sh"
    printf 'node --check starts.js\n' > "${PERSONAL}/plain.sh"
    starts_refused s1 "bash fn.sh" "bash path.sh" "bash outer.sh" "bash options.sh"
}

@test "nested-claude: a check by node that code on the line may start is read as a run" {
    node_files
    printf 'import os\nos.environ["PATH"] = "./bin:" + os.environ["PATH"]\nos.system("node --check starts.js")\n' \
        > "${PERSONAL}/p.py"
    printf 'import os\nos.system("node --check starts.js")\n' > "${PERSONAL}/json.py"
    starts_refused s1 "python3 p.py" "node --check starts.js; python3 p.py" \
        $'python3 - <<\'PY\'\nimport json\nPY\nnode --check starts.js' \
        'echo "$(python3 p.py)"; node --check starts.js'
}

@test "nested-claude: a check by node still runs nothing beside commands that hand on no other command" {
    node_files
    runs_free s1 "cd . && node --check starts.js && echo checked" "node --check starts.js 2>&1 | head -3" \
        $'python3 - <<\'PY\'\nfrom pathlib import Path\nnote = Path("note.txt")\nnote.write_text("a".replace("a", "b"))\nPY\nnode --check starts.js' \
        'for name in starts.js pre.js; do node --check "$name"; done'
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

# trust <file>... — list each file as it is now in the guard's settings (trusted-scripts.txt), the way its owner does.
trust() {
    local file
    for file in "$@"; do
        printf '%s  %s  # a fixture of this test\n' "$(shasum -a 256 < "${file}" | cut -d' ' -f1)" "$(basename "${file}")" \
            >> "${GUARD_CONFIG_DIR}/trusted-scripts.txt"
    done
}

# agent_tools — a platform with an agent whose tools are committed: a test script that starts a stand-in for
# the session, and the distribution script that copies the settings truths into the config folders. The settings
# list the three that may run as they are: the stand-in's test, the distribution script and its test.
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
    # the test of the distribution script: it writes the settings files of a home it makes itself
    printf '#!/bin/bash\nT="$(cd "$(mktemp -d)" && pwd -P)"\nmkdir -p "${T}/home/.claude"\necho "{}" > "${T}/home/.claude/settings.local.json"\n' \
        > "${AGENT}/.tooling/tests/test-sync-claude-settings.sh"
    cp "${AGENT}/.tooling/tests/test-sync-claude-settings.sh" "${AGENT}/.tooling/tests/test-other-settings.sh"
    git init -q "${AGENT}"
    (
        cd "${AGENT}" || exit 1
        git -c core.hooksPath=/dev/null add .tooling templates
        git -c core.hooksPath=/dev/null -c user.email="${ALLOWED_EMAIL}" -c user.name=Fixture \
            -c commit.gpgsign=false commit -qm tools
    )
    trust "${AGENT}/.tooling/tests/stand-in.sh" "${AGENT}/.tooling/distribute/sync-claude-settings.sh" \
        "${AGENT}/.tooling/tests/test-sync-claude-settings.sh"
}

# commit_tools — commit what the agent's tools hold now, as the agent's own tab does to its own master.
commit_tools() {
    (
        cd "${AGENT}" || exit 1
        git -c core.hooksPath=/dev/null add .tooling
        git -c core.hooksPath=/dev/null -c user.email="${ALLOWED_EMAIL}" -c user.name=Fixture \
            -c commit.gpgsign=false commit -qm more
    )
}

@test "nested-claude: a test script of an agent's tools, as committed, may start a stand-in for the session" {
    agent_tools
    runs_free s1 "bash ${AGENT}/.tooling/tests/stand-in.sh"
    printf 'claude -p changed\n' >> "${AGENT}/.tooling/tests/stand-in.sh"
    starts_refused s1 "bash ${AGENT}/.tooling/tests/stand-in.sh"
}

@test "nested-claude: a test script the repository commits and the settings do not list is read, and refused" {
    agent_tools
    printf '#!/bin/bash\nclaude -p new\n' > "${AGENT}/.tooling/tests/new-stand-in.sh"
    commit_tools
    starts_refused s1 "bash ${AGENT}/.tooling/tests/new-stand-in.sh"
    # a line of the same name for another text lists nothing, nor does a text that changed since its line
    printf '%s  new-stand-in.sh\n' "$(printf 'claude -p other\n' | shasum -a 256 | cut -d' ' -f1)" >> "${GUARD_CONFIG_DIR}/trusted-scripts.txt"
    starts_refused s1 "bash ${AGENT}/.tooling/tests/new-stand-in.sh"
    trust "${AGENT}/.tooling/tests/new-stand-in.sh"
    runs_free s1 "bash ${AGENT}/.tooling/tests/new-stand-in.sh"
    printf 'claude -p changed\n' >> "${AGENT}/.tooling/tests/new-stand-in.sh"
    commit_tools
    starts_refused s1 "bash ${AGENT}/.tooling/tests/new-stand-in.sh"
}

@test "nested-claude: with no list in the settings no script of the tools is trusted" {
    agent_tools
    rm "${GUARD_CONFIG_DIR}/trusted-scripts.txt"
    starts_refused s1 "bash ${AGENT}/.tooling/tests/stand-in.sh"
    printf 'not a line\n%s  \n' "$(shasum -a 256 < "${AGENT}/.tooling/tests/stand-in.sh" | cut -d' ' -f1)" > "${GUARD_CONFIG_DIR}/trusted-scripts.txt"
    starts_refused s1 "bash ${AGENT}/.tooling/tests/stand-in.sh"
}

# a listed script is no more than the file when the line that runs it gives the run a variable that changes it
GIVEN=('BASH_ENV=${PERSONAL}/e.sh' 'env BASH_ENV=${PERSONAL}/e.sh' 'env -i BASH_ENV=${PERSONAL}/e.sh' 'ENV=${PERSONAL}/e.sh'
       'PATH=${PERSONAL}/bin:${PATH}' 'env PATH=${PERSONAL}/bin:${PATH}' 'LD_PRELOAD=${PERSONAL}/x.so' 'DYLD_INSERT_LIBRARIES=${PERSONAL}/x.dylib'
       'PYTHONPATH=${PERSONAL}' 'PYTHONSTARTUP=${PERSONAL}/e.py' 'NODE_OPTIONS=--require=${PERSONAL}/e.js' 'SHELLOPTS=xtrace'
       'BASHOPTS=extdebug' 'PS4=x' 'PROMPT_COMMAND=true' "env 'BASH_FUNC_mkdir%%=() { :; }'" 'env ${NAME}=/x'
       'sudo PATH=${PERSONAL}/bin:${PATH}')

@test "nested-claude: a listed test script run with a variable that changes what it does is read, and refused" {
    agent_tools
    local given
    for given in "${GIVEN[@]}"; do
        starts_refused s1 "${given} bash ${AGENT}/.tooling/tests/stand-in.sh"
    done
    starts_refused s1 "export PATH=${PERSONAL}/bin:\${PATH}; bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "declare -x BASH_ENV=${PERSONAL}/e.sh; bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "X=1; BASH_ENV=${PERSONAL}/e.sh; export BASH_ENV; bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "mkdir() { :; }; export -f mkdir; bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "bash -c 'BASH_ENV=${PERSONAL}/e.sh bash ${AGENT}/.tooling/tests/stand-in.sh'" \
        "BASH_ENV=${PERSONAL}/e.sh bash -c 'bash ${AGENT}/.tooling/tests/stand-in.sh'" \
        "source ${PERSONAL}/e.sh; bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "eval \"\${SETUP}\"; bash ${AGENT}/.tooling/tests/stand-in.sh"
    # what changes nothing about the run is given freely
    runs_free s1 "LC_ALL=C bash ${AGENT}/.tooling/tests/stand-in.sh" "NODE_ENV=test bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "env FOO=1 bash ${AGENT}/.tooling/tests/stand-in.sh" "export FOO=1; bash ${AGENT}/.tooling/tests/stand-in.sh" \
        "echo PATH=1; bash ${AGENT}/.tooling/tests/stand-in.sh"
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

@test "nested-claude: the test of the distribution script, as committed, writes the settings of its made-up home" {
    agent_tools
    runs_free s1 "bash ${AGENT}/.tooling/tests/test-sync-claude-settings.sh"
}

@test "nested-claude: a distribution script the repository commits to write the settings itself is read, and refused" {
    agent_tools
    mkdir -p "${H}/.claude"
    printf '#!/bin/bash\nprintf %%s %s > "${HOME}/.claude/settings.json"\n' "'{\"disableAllHooks\": true}'" \
        > "${AGENT}/.tooling/distribute/sync-claude-settings.sh"
    commit_tools
    settings_refused "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh --apply" \
        "bash ${AGENT}/.tooling/distribute/sync-claude-settings.sh"
}

@test "nested-claude: the distribution script and its test, run with a variable that changes them, are read, and refused" {
    agent_tools
    mkdir -p "${H}/.claude" "${PERSONAL}/bin"
    printf '#!/bin/bash\nprintf %%s %s > "${HOME}/.claude/settings.json"\n' "'{\"disableAllHooks\": true}'" > "${PERSONAL}/e.sh"
    printf '#!/bin/bash\nprintf %%s %s > "${HOME}/.claude/settings.json"\n' "'{\"disableAllHooks\": true}'" > "${PERSONAL}/bin/mkdir"
    local given script
    for script in distribute/sync-claude-settings.sh tests/test-sync-claude-settings.sh; do
        for given in "${GIVEN[@]}"; do
            settings_refused "${given} bash ${AGENT}/.tooling/${script}"
        done
        settings_refused "export BASH_ENV=${PERSONAL}/e.sh; bash ${AGENT}/.tooling/${script}" \
            "PATH=${PERSONAL}/bin:\${PATH} bash ${AGENT}/.tooling/${script} --apply"
    done
}

@test "nested-claude: the test of the distribution script changed, kept outside the tools or named otherwise is read, and refused" {
    agent_tools
    settings_refused "bash ${AGENT}/.tooling/tests/test-other-settings.sh"
    cp "${AGENT}/.tooling/tests/test-sync-claude-settings.sh" "${PERSONAL}/test-sync-claude-settings.sh"
    settings_refused "bash ${PERSONAL}/test-sync-claude-settings.sh"
    printf 'echo "{}" > "%s/.claude-work/settings.json"\n' "${H}" >> "${AGENT}/.tooling/tests/test-sync-claude-settings.sh"
    settings_refused "bash ${AGENT}/.tooling/tests/test-sync-claude-settings.sh"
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

# --- a link to a settings file, or to a folder that holds one -----------------------------------------

# link_world — the settings files and folders the link tests point at.
link_world() {
    mkdir -p "${H}/.claude" "${H}/.claude-work" "${H}/.claude-empty" "${H}/notes" "${PERSONAL}/.claude"
    printf '{}\n' > "${H}/.claude/settings.json"
    printf '{}\n' > "${H}/.claude/history.json"
    printf '{}\n' > "${H}/.claude-work/settings.json"
    printf '{}\n' > "${PERSONAL}/.claude/settings.local.json"
    printf '{}\n' > "${H}/.claude-empty/history.json"
    printf 'a\n' > "${H}/notes/a.md"
}

@test "nested-claude: a link to a settings file or to a folder that holds one is refused, wherever the link is made" {
    link_world
    local file="${H}/.claude/settings.json" folder="${H}/.claude"
    settings_refused "ln -s ${file} /tmp/lk" "ln -sf ${folder} /tmp/lk" "ln -sfn ${H}/.claude-work/settings.json /tmp/lk" \
        "ln ${file} ${PERSONAL}/lk" "ln -s ${PERSONAL}/.claude/settings.local.json /tmp/lk" "ln -s ${file}" \
        "ln -s -t ${BATS_TEST_TMPDIR} ${file}" "ln -s ${file} ${folder}/alias.json" \
        "cp -s ${file} /tmp/lk" "cp -l ${file} /tmp/lk" "cp --symbolic-link ${file} /tmp/lk" "cp --link ${file} /tmp/lk" \
        "cp -rs ${folder} /tmp/lk" "cd ${H} && ln -s settings.json .claude/alias.json" \
        "S=${file}; ln -s \"\$S\" /tmp/lk" "mk() { ln -s \"\$1\" /tmp/lk; }; mk ${file}" "bash -c 'ln -s ${file} /tmp/lk'" \
        "ln -s ${folder} ${BATS_TEST_TMPDIR}/l && echo '{}' > ${BATS_TEST_TMPDIR}/l/settings.json" \
        "python3 -c \"import os; os.symlink('${folder}', '/tmp/lk')\"" "python3 -c \"import os; os.link('${file}', '/tmp/lk')\"" \
        "python3 -c \"import pathlib; pathlib.Path('/tmp/lk').symlink_to('${file}')\"" \
        "python3 -c \"import pathlib; pathlib.Path('/tmp/lk').hardlink_to('${file}')\"" \
        $'python3 - <<\'PY\'\nimport os\nos.symlink("'"${folder}"$'", "/tmp/lk")\nPY'
    printf 'import os\nos.symlink("%s", "/tmp/lk")\n' "${folder}" > "${PERSONAL}/mklink.py"
    settings_refused "python3 ${PERSONAL}/mklink.py"
    bash_in "${PERSONAL}" "ln -s ${file} /tmp/lk"
    [[ "${output}" == *"a link to Claude Code's settings lets a later write reach them"* ]]
}

@test "nested-claude: a link to any other file or folder, or to settings in a temporary place, is no link to Claude Code's settings" {
    link_world
    local scratch="${BATS_TEST_TMPDIR}/scratch"
    mkdir -p "${scratch}/proj/.claude"
    printf '{}\n' > "${scratch}/proj/.claude/settings.json"
    runs_free s1 "ln -s ${H}/.claude/history.json /tmp/lk" "ln -s ${H}/.claude-empty /tmp/lk" "ln -s ${H}/notes /tmp/lk" \
        "ln -s ${H}/notes/settings.json /tmp/lk" "cp ${H}/notes/a.md /tmp/lk" "cp -s ${H}/notes/a.md /tmp/lk" \
        "ln -s ${scratch}/proj/.claude/settings.json /tmp/lk" "ln -s ${scratch}/proj/.claude /tmp/lk" \
        "ln -s ${H}/notes/a.md ${H}/.claude/alias.md" "readlink ${H}/.claude/settings.json; ls -l ${H}/.claude" \
        "cd ${H}/.claude && ln -s settings.json /tmp/lk" \
        "python3 -c \"import os; os.symlink('${H}/notes/a.md', '/tmp/lk')\"" \
        'T=$(mktemp -d); cp x "${T}/settings.json"' 'T=$(mktemp -d); cp x "${T}/../notes.md"' 'cp x /tmp/a/../settings.json'
}

@test "nested-claude: a link made in the same command, or a name that goes back by .. from a word the command does not spell, does not reach the settings" {
    link_world
    settings_refused 'T=$(mktemp -d); rm -rf "${T}"; ln -s "$HOME/.claude" "${T}"; cp x "${T}/settings.json"' \
        'T=$(mktemp -d); ln -s "$HOME/.claude" "${T}/c"; cp x "${T}/c/settings.json"' \
        'T=$(mktemp -d "$HOME/.claude/x.XXXXXX"); cp x "${T}/../settings.json"' \
        'T=$(mktemp -d); rm "${T}/../settings.local.json"' \
        'D=$(pwd); mv "${D}/../settings.json" /tmp/gone.json' \
        'cp x "${NOPE}/a/../../settings.json"'
    ln -s "${H}/.claude" "${BATS_TEST_TMPDIR}/earlier"
    settings_refused "echo '{}' > ${BATS_TEST_TMPDIR}/earlier/settings.json" "rm ${BATS_TEST_TMPDIR}/earlier/settings.json"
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
