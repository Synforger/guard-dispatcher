#!/usr/bin/env bats
# agent-hooks/claude-code/fail_closed.py and read_only.py — what the entry guard does when it
# cannot judge a call.
#
# Each test installs a throwaway clone of this checkout into a throwaway HOME and runs the command
# the installer registered, as Claude Code does, with the call on stdin. A test breaks its own
# clone, never this checkout.

load ../../_internal/helpers

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CLONE="${H}/tool/guard"
    REPO="${H}/repos/work"
    mkdir -p "${H}/.config/guard" "${REPO}" "${CLONE}"
    export HOME="${H}"
    export GIT_CEILING_DIRECTORIES="${H%/*}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL CLAUDE_CONFIG_DIR
    mkdir -p "${H}/org"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    git init -q "${REPO}"
    ( cd "${GUARD_ROOT}" && git ls-files -z --cached --others --exclude-standard | tar --null -T - -cf - ) \
        | tar -xf - -C "${CLONE}"
    git -C "${CLONE}" init -q
    bash "${CLONE}/scripts/install.sh" --claude-settings "${H}/.claude/settings.json" >/dev/null
    COMMAND="$(jq -r '.hooks.PreToolUse[0].hooks[0].command' "${H}/.claude/settings.json")"
    HOOK="${CLONE}/agent-hooks/claude-code/area-guard.py"
    cd "${H}" || return 1
}

# event <tool> <key> <value as JSON> [session] — the JSON Claude Code sends before a tool runs.
event() {
    jq -cn --arg tool "$1" --arg key "$2" --argjson value "$3" --arg cwd "${REPO}" --arg session "${4:-s1}" \
        '{session_id: $session, tool_name: $tool, tool_input: {($key): $value}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}'
}

# call <tool> <key> <value> [session] — run the registered command on one call.
call() { run sh -c "${COMMAND}" <<< "$(event "$1" "$2" "$(jq -n --arg v "$3" '$v')" "${4:-s1}")"; }
# call_raw <tool> <key> <value as JSON> — the same, with a value only JSON can spell.
call_raw() { run sh -c "${COMMAND}" <<< "$(event "$1" "$2" "$3")"; }

writes_file() { call Write file_path "${REPO}/a.txt"; }
runs_touch() { call Bash command "touch ${REPO}/a.txt"; }
reads_file() { call Read file_path "${REPO}/a.txt"; }
runs_ls() { call Bash command "ls -la ${REPO} && git -C ${REPO} status"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
# refused_for <words> — denied, with these words in the reason.
refused_for() { denied && [[ "${output}" == *"$1"* ]]; }

# raising <file of the clone> — the module fails as it is loaded.
raising() { printf '\nraise RuntimeError("broken for the test")\n' >> "${CLONE}/$1"; }

# --- a guard that works judges as it did -------------------------------------

@test "fail-closed: a working guard passes and refuses as it did, run through the registered command" {
    writes_file; passed
    runs_touch; passed
    call Write file_path "${GUARD_CONFIG_DIR}/destinations.txt"
    refused_for "an agent does not write or remove the guard's settings"
}

# --- a failure inside the check -----------------------------------------------

@test "fail-closed: a call the guard raises on is refused when it changes something, and named by file and line" {
    call_raw Write file_path '"/tmp/a\u0000b"'
    refused_for "ValueError at _common/path_forms.py:"
    refused_for "calls that only read still pass"
    call_raw Bash command '"touch a\u0000b"'; denied
    call_raw Read file_path '"/tmp/a\u0000b"'; passed
    # run from inside the clone, a frame with no file ("<frozen ...>") is not one of the guard's
    cd "${CLONE}"
    call_raw Write file_path '"/tmp/a\u0000b"'; refused_for "ValueError at _common/path_forms.py:"
}

@test "fail-closed: a call of the wrong shape is refused" {
    call_raw Bash command '5'; refused_for "TypeError at agent-hooks/claude-code/"
    run sh -c "${COMMAND}" <<< 'not json'; denied
}

@test "fail-closed: a part the guard loads later that raises refuses what changes something" {
    raising agent-hooks/claude-code/order.py
    writes_file; refused_for "RuntimeError at agent-hooks/claude-code/order.py:"
    reads_file; passed
}

@test "fail-closed: a guard that does not finish in time refuses what changes something" {
    printf '\nimport time\ntime.sleep(8)\n' >> "${CLONE}/agent-hooks/claude-code/monitor_calls.py"
    export GUARD_HOOK_DEADLINE_S=1
    writes_file; refused_for "did not finish within 1 s at agent-hooks/claude-code/monitor_calls.py:"
    reads_file; passed
}

@test "fail-closed: the deadline stays under the time Claude Code gives a hook, and a variable only shortens it" {
    run python3 -B -c '
import os, sys
sys.path.insert(0, sys.argv[1])
import fail_closed
for asked in (None, "5", "100000", "-1", "x"):
    os.environ.pop(fail_closed.DEADLINE_VARIABLE, None)
    if asked is not None:
        os.environ[fail_closed.DEADLINE_VARIABLE] = asked
    print(fail_closed._seconds())
' "${CLONE}/agent-hooks/claude-code"
    [ "${status}" -eq 0 ]
    [ "${output}" = $'540.0\n5.0\n540.0\n540.0\n540.0' ]
}

# --- a hook that cannot be loaded ---------------------------------------------

@test "fail-closed: a hook half written refuses what changes something" {
    # cut between two functions, so the error is the half line's and not a block's left without a body
    sed -n '1,/^def bash_marks(/p' "${HOOK}" | sed '$d' > "${HOOK}.part"
    printf 'def half(\n' >> "${HOOK}.part"
    mv "${HOOK}.part" "${HOOK}"
    writes_file; refused_for "SyntaxError at agent-hooks/claude-code/area-guard.py:"
    runs_touch; denied
    reads_file; passed
    runs_ls; passed
}

@test "fail-closed: a hook cut off before its main, or empty, refuses what changes something" {
    sed -n '1,/^def real(/p' "${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py" | sed '$d' > "${HOOK}"
    writes_file; refused_for "AttributeError"
    : > "${HOOK}"
    writes_file; denied
    reads_file; passed
}

@test "fail-closed: a hook cut off inside its main refuses what changes something" {
    sed -n '1,/^    event = json.load(sys.stdin)/p' "${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py" > "${HOOK}"
    writes_file; refused_for "Unfinished"
}

@test "fail-closed: a part the hook imports that is half written refuses what changes something" {
    printf 'def half(\n' >> "${CLONE}/agent-hooks/claude-code/work_reads.py"
    writes_file; refused_for "SyntaxError at agent-hooks/claude-code/work_reads.py:"
    reads_file; passed
}

@test "fail-closed: a settings entry that names the hook itself refuses on a failure too" {
    raising agent-hooks/claude-code/order.py
    run python3 "${HOOK}" <<< "$(event Write file_path "\"${REPO}/a.txt\"")"
    refused_for "RuntimeError at agent-hooks/claude-code/order.py:"
    run python3 "${HOOK}" <<< "$(event Read file_path "\"${REPO}/a.txt\"")"
    passed
}

# --- a hook that is not there ---------------------------------------------------

@test "fail-closed: with the hook's file gone, the copy outside the clone refuses what changes something" {
    rm "${HOOK}"
    writes_file; refused_for "the guard's hook file is missing"
    reads_file; passed
}

@test "fail-closed: with the whole clone gone, the copy still judges" {
    [ ! -L "${H}/.git-hooks/fail-closed" ]
    [ ! -L "${H}/.git-hooks/fail-closed/fail_closed.py" ]
    [ ! -L "${H}/.git-hooks/fail-closed/read_only.py" ]
    rm -rf "${CLONE}"
    runs_touch; refused_for "the guard's hook file is missing"
    runs_ls; passed
}

@test "fail-closed: a hook that comes back within the wait judges the call" {
    mv "${HOOK}" "${HOOK}.away"
    ( sleep 0.5; mv "${HOOK}.away" "${HOOK}" ) 3>&- &
    local back=$!
    writes_file
    wait "${back}"
    passed
}

@test "fail-closed: a machine with no copy and no hook passes as before" {
    rm -rf "${H}/.git-hooks"
    writes_file; passed
}

# --- a copy that is broken ------------------------------------------------------

# a_refusal_of_the_guard — a call the working guard refuses: a write of one of its settings.
refused_by_the_guard() {
    call Write file_path "${GUARD_CONFIG_DIR}/destinations.txt"
    refused_for "an agent does not write or remove the guard's settings"
}

# cut <copy> <awk program> — keep the lines of a copy the program prints.
cut_copy() {
    local copy="${H}/.git-hooks/fail-closed/$1"
    awk "$2" "${copy}" > "${copy}.cut"
    mv "${copy}.cut" "${copy}"
}

@test "fail-closed: with the copy's read_only.py gone, half written or failing, the hook runs as it is" {
    local part="${H}/.git-hooks/fail-closed/read_only.py"
    rm "${part}"
    refused_by_the_guard
    writes_file; passed
    bash "${CLONE}/scripts/install.sh" >/dev/null
    cut_copy read_only.py 'NR <= 40'
    refused_by_the_guard
    printf 'def half(\n# fail-closed: complete\n' > "${part}"
    refused_by_the_guard
    printf 'raise RuntimeError("broken")\n# fail-closed: complete\n' > "${part}"
    refused_by_the_guard
    # the hook run as it is still refuses what changes anything when it cannot judge
    raising agent-hooks/claude-code/order.py
    writes_file; refused_for "RuntimeError at agent-hooks/claude-code/order.py:"
    reads_file; passed
}

@test "fail-closed: a copy of fail_closed.py cut where it still parses is passed over for the hook" {
    # cut before its last lines: python would run it and say nothing
    cut_copy fail_closed.py '/^if __name__ == "__main__":/ { exit } { print }'
    refused_by_the_guard
    writes_file; passed
    : > "${H}/.git-hooks/fail-closed/fail_closed.py"
    refused_by_the_guard
    bash "${CLONE}/scripts/install.sh" >/dev/null
    printf '%s' "$(cat "${H}/.git-hooks/fail-closed/fail_closed.py")" > "${H}/cut"
    head -c "$(($(wc -c < "${H}/cut") - 4))" "${H}/cut" > "${H}/.git-hooks/fail-closed/fail_closed.py"
    refused_by_the_guard
}

@test "fail-closed: with the clone's read_only.py broken too, a guard that cannot judge refuses every call" {
    cut_copy read_only.py 'NR <= 40'
    printf 'def half(\n' > "${CLONE}/agent-hooks/claude-code/read_only.py"
    refused_by_the_guard
    raising agent-hooks/claude-code/order.py
    writes_file; refused_for "RuntimeError at agent-hooks/claude-code/order.py:"
    call Bash command "ls"; denied
}

@test "fail-closed: the mark that ends a complete file is one and the same everywhere" {
    local mark part
    mark="$(python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import fail_closed; print(fail_closed.COMPLETE_MARK)' \
        "${CLONE}/agent-hooks/claude-code")"
    [ "$(sed -n "s/^FAIL_CLOSED_MARK='\(.*\)'$/\1/p" "${CLONE}/scripts/install.sh")" = "${mark}" ]
    [[ "${COMMAND}" == *"[ \"\$l\" = \"${mark}\" ]"* ]]
    grep -qF "\"${mark}\" in c" "${CLONE}/scripts/doctor.sh"
    for part in fail_closed.py read_only.py; do
        [ "$(tail -n 1 "${CLONE}/agent-hooks/claude-code/${part}")" = "${mark}" ]
        [ "$(tail -n 1 "${H}/.git-hooks/fail-closed/${part}")" = "${mark}" ]
    done
}

# --- the operator's switch ------------------------------------------------------

@test "fail-closed: the operator's switch passes every call, with the hook broken or gone" {
    touch "${GUARD_CONFIG_DIR}/agent-off"
    raising agent-hooks/claude-code/order.py
    writes_file; passed
    rm -rf "${CLONE}"
    writes_file; passed
}

@test "fail-closed: the copy looks for the switch where the guard keeps it" {
    run python3 -B -c '
import os, sys
sys.path.insert(0, sys.argv[1] + "/agent-hooks/claude-code")
sys.path.insert(0, sys.argv[1] + "/_common")
import fail_closed, guard_places
for flat, root in ((None, None), ("/f", None), (None, "/r"), ("/f", "/r"), (None, "~/r")):
    for name, value in (("GUARD_CONFIG_DIR", flat), ("AGENT_PLATFORM_ROOT", root)):
        os.environ.pop(name, None)
        if value:
            os.environ[name] = value
    assert fail_closed._switch() == guard_places.setting("agent-off"), (flat, root)
print("same")
' "${CLONE}"
    [ "${status}" -eq 0 ] && [ "${output}" = same ]
}

# --- an areas.txt that cannot be read --------------------------------------------

break_areas() { printf 'company relative/path\n' > "${GUARD_CONFIG_DIR}/areas.txt"; }

@test "fail-closed: a broken areas.txt refuses what changes something and passes what only reads" {
    break_areas
    writes_file; refused_for "AreasBroken at scanners/corpus/corpus-scan.py:"
    runs_touch; denied
    call mcp__mail__send_message body hello; denied
    reads_file; passed
    runs_ls; passed
    printf 'company "~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    writes_file; denied
}

@test "fail-closed: an areas.txt that is not a file is broken, and no areas.txt is no areas" {
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    writes_file; passed
    mkdir "${GUARD_CONFIG_DIR}/areas.txt"
    writes_file; denied
    rmdir "${GUARD_CONFIG_DIR}/areas.txt"
    ln -s "${H}/nowhere" "${GUARD_CONFIG_DIR}/areas.txt"
    writes_file; denied
}

@test "fail-closed: a broken areas.txt is mended by an Edit or a Write, judged as a change of the settings" {
    break_areas
    # no grant: the usual refusal of the settings, not the one of a broken guard
    call Write file_path "${GUARD_CONFIG_DIR}/areas.txt"
    refused_for "an agent does not write or remove the guard's settings"
    printf '*\n' > "${GUARD_CONFIG_DIR}/agent-writes.txt"
    call Write file_path "${GUARD_CONFIG_DIR}/areas.txt"; passed
    call Edit file_path "${GUARD_CONFIG_DIR}/areas.txt"; passed
    # a session that has read inside an area is not handed the settings, broken or not
    mkdir -p "${AREA_GUARD_STATE}"
    printf '{"areas": ["company"], "tabs": {}}' > "${AREA_GUARD_STATE}/s2.json"
    call Write file_path "${GUARD_CONFIG_DIR}/areas.txt" s2
    refused_for "this one has read inside company"
}

@test "fail-closed: while areas.txt is broken, no other way of changing it or another file passes" {
    break_areas
    printf '*\n' > "${GUARD_CONFIG_DIR}/agent-writes.txt"
    call Write file_path "${GUARD_CONFIG_DIR}/destinations.txt"; refused_for "AreasBroken"
    call Bash command "printf 'company ~/org' > ${GUARD_CONFIG_DIR}/areas.txt"; refused_for "AreasBroken"
    call MultiEdit file_path "${GUARD_CONFIG_DIR}/areas.txt"; refused_for "AreasBroken"
}

@test "fail-closed: an areas.txt an area keeps that cannot be read is mended the same way, in both layouts" {
    local settings kept
    for settings in "${GUARD_CONFIG_DIR}" "${H}/platform/config/guard/boundaries"; do
        if [ "${settings}" != "${GUARD_CONFIG_DIR}" ]; then
            unset GUARD_CONFIG_DIR
            export AGENT_PLATFORM_ROOT="${H}/platform"
            mkdir -p "${settings}" "${H}/platform/config/guard/entry"
            printf 'company ~/org\n' > "${settings}/areas.txt"
            grant="${H}/platform/config/guard/entry/agent-writes.txt"
        else
            grant="${settings}/agent-writes.txt"
        fi
        kept="${settings}/areas/company/areas.txt"
        mkdir -p "${kept%/*}"
        printf '\377\376\n' > "${kept}"
        writes_file; refused_for "AreasBroken"
        call Write file_path "${kept}"; refused_for "an agent does not write or remove the guard's settings"
        printf '*\n' > "${grant}"
        call Write file_path "${kept}"; passed
        call Edit file_path "${kept}"; passed
        call Write file_path "${kept%/*}/destinations.txt"; refused_for "AreasBroken"
        call Write file_path "${REPO}/areas/company/areas.txt"; refused_for "AreasBroken"
        rm "${grant}" "${kept}"
        writes_file; passed
    done
}

@test "fail-closed: the questions a script asks of the guard are refused while areas.txt is broken" {
    break_areas
    run python3 "${HOOK}" may-write s1 "${REPO}/a.txt"
    [ "${status}" -eq 1 ]
    [[ "${output}" == "area-guard: "*"areas.txt"*"cannot be read"* ]]
}

# --- what only reads ----------------------------------------------------------------

# judged <command>... — "pass" or "deny" for each, by the hook as a whole while it cannot judge
# (the clone gone).
judged() {
    local command
    rm -rf "${CLONE}"
    mkdir -p "${CLONE}/agent-hooks/claude-code"
    : > "${HOOK}"
    for command in "$@"; do
        call Bash command "${command}"
        if passed; then echo "pass ${command}"; elif denied; then echo "deny ${command}"; else echo "odd ${command}"; fi
    done
}

# changes_nothing <shell> <command> — whether the real shell, running it in a folder of its own,
# leaves that folder as it was.
changes_nothing() {
    local place="${BATS_TEST_TMPDIR}/shell"
    rm -rf "${place}"
    mkdir -p "${place}/sub"
    printf 'one\ntwo\n' > "${place}/f"
    git init -q "${place}/repo"
    git -C "${place}/repo" -c user.email=a@example.com -c user.name=a commit -q --allow-empty -m one
    ( cd "${place}" && "$1" -c "$2" >/dev/null 2>&1; wait ) || true
    [ -z "$(find "${place}" -name 'M*')" ]
}

@test "fail-closed: the reading commands pass, and the real shell changes nothing by them" {
    local forms=(
        'ls' 'ls -la sub 2>/dev/null' 'cat f | grep -n "o;n" | wc -l' 'head -n 1 f && tail -n 1 f || pwd'
        'cd sub; pwd' 'echo "a > M"' "echo '\$(touch M)'" 'echo \$(x) done >&2' 'echo \; touch M' 'echo a\>M'
        'grep -r "x" . >/dev/null 2>&1' 'ls &>/dev/null' 'date' 'date -u +%s' 'echo $HOME/x' 'ls *.py'
        $'# look\nls' $'ls \\\n -la' 'cd repo && git status' 'git -C repo log --oneline -3'
        'git -C repo --no-pager show --stat HEAD' 'git -C repo diff HEAD -- "*.py"' 'git -C repo rev-parse HEAD'
        'git -C repo branch --show-current' "git -C repo log --format='%h %s'" 'git -C repo diff -- *.py' 'rg -n one f')
    forms[7]='echo done >&2'
    run judged "${forms[@]}"
    [ "${status}" -eq 0 ]
    local want=""
    for form in "${forms[@]}"; do want+="pass ${form}"$'\n'; done
    diff <(printf '%s' "${want}") <(printf '%s\n' "${output}")
    for form in "${forms[@]}"; do changes_nothing bash "${form}"; done
}

# Each of these leaves a file named M... when bash runs it.
changing_forms() {
    forms=(
        'touch M' 'ls; touch M' 'ls && touch M' 'false || touch M' 'ls | tee M' 'ls & touch M' $'ls\ntouch M'
        'ls > M' 'ls >> M' 'ls >M' 'ls 2>M' 'ls &> M' 'ls >& M' 'ls >| M' 'ls > /dev/null > M' 'ls >/dev/null/../x; touch M'
        'echo $(touch M)' 'echo "$(touch M)"' 'echo `touch M`' 'echo "`touch M`"' 'cat <(touch M)' '(touch M)'
        '{ touch M; }' 'echo ${x:-$(touch M)}' 'echo $((1 + $(touch M; echo 1)))' $'cat <<E\n$(touch M)\nE'
        'X=1 touch M' 'if true; then touch M; fi' '! touch M' 'env touch M' $'# c\ntouch M' $'ls # c \\\ntouch M'
        $'echo a\\\n$(touch M)' "echo 'a' ; touch M" 'echo "a\"" ; touch M' "echo \$'a\\'' ; touch M #'"
        'git -C repo log --output=../M' 'git -C repo diff --output ../M HEAD' 'git -C repo show --output=../M'
        'git -C repo branch M' 'git -C repo tag M; touch M' 'git -c alias.log="!touch M" -C repo log; touch M'
        'o=--output=../M; git -C repo log $o' 'git -C repo log "$(printf -- --output=../M)"'
        'cd sub && touch ../M' '\touch M' '"touch" M' 't=touch; $t M' 'ls;touch M' 'ls>M' 'echo x|dd of=M')
}

@test "fail-closed: a command that changes something is refused, in the shapes the real shell runs one" {
    local forms
    changing_forms
    run judged "${forms[@]}"
    [ "${status}" -eq 0 ]
    local want=""
    for form in "${forms[@]}"; do want+="deny ${form}"$'\n'; done
    diff <(printf '%s' "${want}") <(printf '%s\n' "${output}")
}

@test "fail-closed: the real shell changes its folder by every shape refused as changing" {
    local forms
    # the throwaway home's global hooks come from the clone: gone, they judge none of the shell's commits
    rm -rf "${CLONE}"
    changing_forms
    for form in "${forms[@]}"; do
        if changes_nothing bash "${form}"; then echo "bash changes nothing by: ${form}"; return 1; fi
    done
}

@test "fail-closed: a redirect zsh reads as a file is refused" {
    # zsh appends to a file named 2 here, where bash gives a syntax error.
    local forms=('echo M >>&2' 'echo M &>&1' 'echo M >>& M' 'echo M >!M')
    run judged "${forms[@]}"
    [ "${status}" -eq 0 ]
    local want=""
    for form in "${forms[@]}"; do want+="deny ${form}"$'\n'; done
    diff <(printf '%s' "${want}") <(printf '%s\n' "${output}")
    command -v zsh >/dev/null || return 0
    local place="${BATS_TEST_TMPDIR}/zsh"
    mkdir -p "${place}"
    ( cd "${place}" && zsh -f -c 'echo one >>&2' )
    [ -f "${place}/2" ]
}

@test "fail-closed: what the guard does not know, or what runs a program of the caller's, is refused" {
    local forms=(
        'rm -rf x' 'python3 -c "print(1)"' 'sed -n 1p f' 'find . -delete' '/bin/ls' './ls' 'sort -o M f'
        'rg --pre ./run x f' 'rg --pre=./run x f' 'rg --hostname-bin ./run x' 'rg $OPTIONS x' 'date 010100002030'
        'date -s now' 'git push' 'git commit -m x' 'git branch -D x' 'git branch' 'git config a.b c'
        'git -c core.pager=x log' 'git --exec-path=. log' 'git diff --ext-diff' 'git log --outpu=x'
        'git log $X' 'git -C $X status' 'ls *(e:x:)' 'echo =(x)' 'ls < f' 'cat <<< x' 'echo {a,b}' 'echo "open'
        "echo 'open" 'ls $(' 'gh pr view 1' 'curl https://example.com' 'ls # a; touch M')
    run judged "${forms[@]}"
    [ "${status}" -eq 0 ]
    local want=""
    for form in "${forms[@]}"; do want+="deny ${form}"$'\n'; done
    diff <(printf '%s' "${want}") <(printf '%s\n' "${output}")
}

@test "fail-closed: only the reading tools pass among the tools" {
    : > "${HOOK}"
    for tool in Read Glob Grep LS NotebookRead; do call "${tool}" file_path x; passed; done
    for tool in Write Edit MultiEdit NotebookEdit Monitor WebFetch Artifact mcp__mail__search_messages; do
        call "${tool}" file_path x; denied
    done
}
