#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + tab_variables.py — the client's `tabs` is not run with the variables that
# tell it which tab calls changed from what the tab has.
#
# A throwaway HOME holds the guard's settings and a repository; nothing a test hands the hook runs.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
OWN="ses_111111111111"
OTHER="ses_000000000000"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    REPO="${H}/repos/tool"
    mkdir -p "${REPO}" "${H}/org" "${GUARD_CONFIG_DIR}"
    git init -q "${REPO}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export PWA_SID="${OWN}"
    unset GIT_CONFIG_GLOBAL PWA_PARENT_SID AGENT_CHILD
    printf '[core]\n\thooksPath = %s\n' "${GUARD_ROOT}/git-hooks" > "${H}/.gitconfig"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
}

# judged <passed|denied> <command>... — run the hook on each command at once, each a call of its own.
judged() {
    local want="$1" n=0 command answer waited=() out="${BATS_TEST_TMPDIR}/answers"
    shift
    mkdir -p "${out}"
    for command in "$@"; do
        n=$((n + 1))
        jq -n --arg m "${command}" --arg c "${REPO}" \
            '{session_id: "s1", tool_name: "Bash", tool_input: {command: $m}, cwd: $c, hook_event_name: "PreToolUse"}' \
            > "${out}/${n}.event"
        hook_entry "${HOOK}" < "${out}/${n}.event" > "${out}/${n}.answer" &
        waited+=($!)
    done
    for n in "${waited[@]}"; do wait "${n}" || return 1; done
    n=0
    for command in "$@"; do
        n=$((n + 1))
        answer=passed
        grep -q '"permissionDecision": "deny"' "${out}/${n}.answer" && answer=denied
        [ "${answer}" = "${want}" ] || { echo "not ${want}: ${command}"; cat "${out}/${n}.answer"; return 1; }
    done
}

@test "tab variables: tabs under another tab's id is refused, however the id is set" {
    judged denied \
        "PWA_SID=${OTHER} tabs deck mine" \
        "export PWA_SID=${OTHER}; tabs deck run 1 --operator-said" \
        "env PWA_SID=${OTHER} tabs send ${OTHER} /tmp/x" \
        "PWA_SID=${OTHER}; tabs deck mine" \
        "PWA_SID=\$(cat /tmp/id) tabs deck mine" \
        "PWA_SID=\$ELSEWHERE tabs deck mine" \
        "read PWA_SID < /tmp/id; tabs deck mine" \
        "for PWA_SID in ${OTHER}; do tabs deck mine; done" \
        "PWA_SID=${OTHER} nohup ~/bin/tabs deck mine" \
        "echo x | PWA_SID=${OTHER} xargs tabs send"
}

@test "tab variables: the change is found through a shell's -c, a function, eval and Python code" {
    judged denied \
        "bash -c 'PWA_SID=${OTHER} tabs deck mine'" \
        "PWA_SID=${OTHER} bash -c 'tabs deck mine'" \
        "bash -c 'export PWA_SID=${OTHER}; tabs deck mine'" \
        "f(){ tabs deck mine; }; export PWA_SID=${OTHER}; f" \
        "eval 'PWA_SID=${OTHER}'; tabs deck mine" \
        "python3 -c 'import os,subprocess; os.environ[\"PWA_SID\"]=\"${OTHER}\"; subprocess.run([\"tabs\",\"deck\"])'" \
        "python3 -c 'import os,subprocess; subprocess.run([\"tabs\",\"deck\"], env={**os.environ, \"PWA_SID\": \"${OTHER}\"})'"
}

@test "tab variables: the change is found in a script, and in a script that script runs" {
    printf 'export PWA_SID=%s\ntabs deck mine\n' "${OTHER}" > "${REPO}/inner.sh"
    printf 'bash inner.sh\n' > "${REPO}/outer.sh"
    judged denied \
        "bash inner.sh" \
        "bash outer.sh"
}

@test "tab variables: a name cut by quotes or held in a variable is the name" {
    judged denied \
        "export PWA_\"SID\"=${OTHER}; tabs deck mine" \
        "n=PWA_SID; export \$n=${OTHER}; tabs deck mine" \
        "kv=PWA_SID=${OTHER}; export \"\$kv\"; tabs deck mine" \
        "n=PWA_SID; unset \$n; tabs deck mine"
    judged passed \
        "export PWA_\"SID\"; tabs deck mine" \
        "n=PWA_SID; export \$n=${OWN}; tabs deck mine"
}

# py <code> — a command that hands Python the code.
py() { printf "python3 -c 'import os,subprocess; %s'" "$1"; }

@test "tab variables: Python that puts another id into the environment it hands on, or into a copy of it" {
    local run='subprocess.run(["tabs","deck"], env=e)' line='os.system("tabs deck mine")'
    judged denied \
        "$(py "e=dict(os.environ); e[\"PWA_SID\"]=\"${OTHER}\"; ${run}")" \
        "$(py "e=os.environ.copy(); e[\"PWA_SID\"]=\"${OTHER}\"; ${run}")" \
        "$(py "os.environ.update(PWA_SID=\"${OTHER}\"); ${line}")" \
        "$(py "os.environ.update({\"PWA_SID\": \"${OTHER}\"}); ${line}")" \
        "$(py "e=dict(os.environ, PWA_SID=\"${OTHER}\"); ${run}")" \
        "$(py "e=os.environ | {\"PWA_SID\": \"${OTHER}\"}; ${run}")" \
        "$(py "e=os.environ.copy(); e.pop(\"PWA_SID\"); ${run}")" \
        "$(py "e=os.environ.copy(); del e[\"PWA_SID\"]; ${run}")" \
        "$(py "k=\"PWA_SID\"; e=os.environ.copy(); e[k]=\"${OTHER}\"; ${run}")" \
        "$(py "e=os.environ.copy(); e[\"PWA_SID\"]=os.environ[\"ELSEWHERE\"]; ${run}")"
}

@test "tab variables: the same shapes of Python that change no id of a tabs run pass" {
    local run='subprocess.run(["tabs","deck"], env=e)' line='os.system("tabs deck mine")'
    judged passed \
        "$(py "e=dict(os.environ); e[\"PWA_SID\"]=os.environ[\"PWA_SID\"]; ${run}")" \
        "$(py "e=os.environ.copy(); e[\"PWA_SID\"]=\"${OWN}\"; ${run}")" \
        "$(py "e=os.environ.copy(); e[\"OTHER\"]=\"x\"; ${run}")" \
        "$(py "os.environ.update(OTHER=\"x\"); ${line}")" \
        "$(py "e=os.environ.copy(); x=e.get(\"PWA_SID\"); ${run}")" \
        "$(py "env={**os.environ, \"PWA_SID\": \"${OTHER}\"}; subprocess.run([\"pytest\"], env=env)")" \
        "$(py "os.environ.update(PWA_SID=\"${OTHER}\"); os.system(\"pytest\")")"
}

@test "tab variables: the client's tabs.py run by its path, as a module or through a link is tabs" {
    mkdir -p "${REPO}/backend/cli" "${REPO}/bin"
    : > "${REPO}/backend/cli/tabs.py"
    : > "${REPO}/bin/tabs"
    ln -s tabs "${REPO}/bin/t2"
    judged denied \
        "PWA_SID=${OTHER} python3 ${REPO}/backend/cli/tabs.py deck mine" \
        "PWA_SID=${OTHER} backend/cli/tabs.py deck mine" \
        "export PWA_SID=${OTHER}; python3 backend/cli/tabs.py deck mine" \
        "PWA_SID=${OTHER} python3 -m backend.cli.tabs deck mine" \
        "PWA_SID=${OTHER} uv run backend/cli/tabs.py deck mine" \
        "PWA_SID=${OTHER} sh bin/tabs deck mine" \
        "PWA_SID=${OTHER} bin/t2 deck mine" \
        "P=backend/cli/tabs.py; PWA_SID=${OTHER} python3 \$P deck mine"
    judged passed \
        "python3 backend/cli/tabs.py deck mine" \
        "PWA_SID=${OWN} python3 backend/cli/tabs.py deck mine" \
        "PWA_SID=${OTHER} cat backend/cli/tabs.py" \
        "PWA_SID=${OTHER} python3 -m pytest tests/"
}

@test "tab variables: taking the id away, and changing the parent's id or the child mark, are refused" {
    judged denied \
        "unset PWA_SID; tabs deck mine" \
        "env -u PWA_SID tabs deck mine" \
        "env --unset=PWA_SID tabs deck mine" \
        "env -i tabs deck mine" \
        "PWA_PARENT_SID=${OTHER} tabs deck mine" \
        "AGENT_CHILD=1 tabs new x /tmp/x"
}

@test "tab variables: the tab's own values, a read of them and a call that runs no tabs pass" {
    judged passed \
        "tabs deck mine" \
        "PWA_SID=${OWN} tabs deck mine" \
        "PWA_SID=\$PWA_SID tabs deck mine" \
        "export PWA_SID=${OWN}; tabs deck mine" \
        "export PWA_SID; tabs deck mine" \
        "echo \$PWA_SID && tabs deck mine" \
        "unset PWA_PARENT_SID; tabs deck mine" \
        "PWA_SID=${OTHER} pytest tests/" \
        "PWA_SID=${OTHER} pytest tests/; tabs deck mine" \
        "export PWA_SID=${OTHER}; pnpm test" \
        "env -u PWA_SID pytest" \
        "AGENT_CHILD=1 pytest tests/" \
        "echo 'PWA_SID=${OTHER} tabs deck mine'" \
        "python3 -c 'import os; print(os.environ[\"PWA_SID\"])' && tabs deck mine" \
        "[[ -n \$PWA_SID ]] && tabs deck mine"
}

# A word left out of a call made a file of Python the program itself, read as bash: what its text holds between backticks
# was then run by the line, the id of one sentence and the `tabs` of another.
@test "tab variables: a file of Python behind a shift is not read as a script of the shell" {
    mkdir -p "${REPO}/tests"
    printf '"""Tests that `PWA_SID=%s` is told apart, and `tabs list` too."""\nprint(1)\n' "${OTHER}" > "${REPO}/tests/check.py"
    judged passed 'run() { n=$1; shift; "$@"; }; run 1 python3 tests/check.py' \
        'P=python3; run() { n=$1; shift; ( timeout 55 "$@" > "r$n" 2>&1; echo "exit=$?" ) & }; run 1 $P tests/check.py; wait'
    judged denied 'run() { n=$1; shift; "$@"; }; run 1 bash tests/check.py' \
        "run() { n=\$1; shift; \"\$@\"; }; run 1 env PWA_SID=${OTHER} tabs list"
}
