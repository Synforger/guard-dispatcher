#!/usr/bin/env bats
# agent-hooks/claude-code/hit_places: a refusal ends with the line of code, or the word of the command line, that met
# it. What is refused is area-guard.py's and is tested with it; here only what the refusal says.

load ../../_internal/helpers
load _internal/area-guard

# hook_entry <area-guard.py> — the entry guard with the search given all the time it needs: what it finds is tested
# here, and how loaded the machine is must not decide that. The limit has a test of its own.
hook_entry() {
    python3 -c "import runpy, sys
sys.path[:0] = ['${1%/*}', '${GUARD_ROOT}/_common', '${GUARD_ROOT}/git-hooks/_internal']
import hit_places
hit_places.SECONDS = 60
sys.argv = ['$1']
runpy.run_path('$1', run_name='__main__')"
}

# reason — what the last refusal said.
reason() { jq -r '.hookSpecificOutput.permissionDecisionReason' <<< "${output}"; }

# says <text> / lacks <text> — whether the last answer is a refusal that holds, or does not hold, the text.
says() { denied && [[ "$(reason)" == *"$1"* ]] || { reason; return 1; }; }
lacks() { denied && [[ "$(reason)" != *"$1"* ]] || { reason; return 1; }; }

# file <path under the home> — write the standard input there.
file() {
    mkdir -p "$(dirname "${H}/$1")"
    cat > "${H}/$1"
}

@test "hit-places: a write refusal names the line of the script that writes" {
    file tools/swap.py <<PY
import os
target = "repos/public-tool/out.txt"
print("start")
os.replace("draft.txt", target)
print("end")
PY
    read_case
    bash_in "${H}" "python3 tools/swap.py"
    says '(from ~/tools/swap.py:4: os.replace("draft.txt", target))'
}

@test "hit-places: a write refusal names the line of a file the script imports" {
    file tools/main.py <<'PY'
import helper
helper.save()
PY
    file tools/helper.py <<PY
def save():
    note = "kept"
    with open("repos/public-tool/h.txt", "w") as out:
        out.write(note)
PY
    read_case
    bash_in "${H}" "python3 tools/main.py"
    says '(from ~/tools/helper.py:3: with open("repos/public-tool/h.txt", "w") as out:)'
}

@test "hit-places: a write refusal names the line of a shell script, and of a script it runs" {
    file tools/run.sh <<SH
#!/bin/bash
echo start
echo done > repos/public-tool/s.txt
SH
    file tools/outer.sh <<'SH'
echo start
python3 tools/inner.py
SH
    file tools/inner.py <<PY
import shutil
shutil.copy("a.txt", "repos/public-tool/i.txt")
PY
    read_case
    bash_in "${H}" "bash tools/run.sh"
    says '(from ~/tools/run.sh:3: echo done > repos/public-tool/s.txt)'
    bash_in "${H}" "bash tools/outer.sh"
    says "~/tools/inner.py:2: shutil.copy("
}

@test "hit-places: a removal refusal names the line of a heredoc" {
    read_case
    bash_in "${H}" "python3 - <<'EOF'
import shutil
count = 1
shutil.rmtree('repos/public-tool/build')
EOF"
    says "(from heredoc:3: shutil.rmtree('repos/public-tool/build'))"
}

@test "hit-places: a write refusal names the word of the command line" {
    read_case
    bash_in "${H}" "echo start && echo done > repos/public-tool/z.txt"
    says "(from the command line: repos/public-tool/z.txt)"
}

@test "hit-places: a write refusal names the line of code a command line hands a program" {
    read_case
    bash_in "${H}" "python3 -c \"
count = 1
open('repos/public-tool/c.txt', 'w')
\""
    says "(from -c:3: open('repos/public-tool/c.txt', 'w'))"
}

@test "hit-places: a refusal names the first three lines and counts the rest" {
    file tools/many.py <<PY
target = "${PERSONAL}/many.txt"
open(target, "w")
open(target, "a")
open(target, "w")
open(target, "a")
open(target, "w")
PY
    read_case
    bash_in "${H}" "python3 tools/many.py"
    says 'many.py:2: open(target, "w"); ~/tools/many.py:3: open(target, "a"); ~/tools/many.py:4: open(target, "w"); and 2 more)'
}

@test "hit-places: a setting and a transcript refusal name the line that writes them" {
    file tools/setting.py <<PY
x = 1
open("${GUARD_CONFIG_DIR}/areas.txt", "w")
PY
    file tools/record.py <<PY
x = 1
open("${H}/.claude/projects/-work/s9.jsonl", "a")
PY
    bash_in "${H}" "python3 tools/setting.py"
    says "(from ~/tools/setting.py:2: open("
    bash_in "${H}" "python3 tools/record.py"
    says "(from ~/tools/record.py:2: open("
}

@test "hit-places: a Claude Code start refusal names the line that starts it" {
    file tools/start.py <<'PY'
import subprocess
print("starting")
subprocess.run(["claude", "-p", "hello"])
PY
    bash_in "${H}" "python3 tools/start.py"
    says '(from ~/tools/start.py:3: subprocess.run(["claude", "-p", "hello"]))'
}

@test "hit-places: a closed file refusal gives the file and line of the code, and quotes nothing" {
    file vault/key.pem <<< "made up"
    file tools/pack.py <<PY
import shutil
x = 1
shutil.copytree("${H}/vault", "${H}/tools/copy")
PY
    printf '%s\n' "${H}/vault/key.pem" > "${GUARD_CONFIG_DIR}/closed.txt"
    bash_in "${H}" "python3 tools/pack.py"
    says "(from ~/tools/pack.py:3)"
    lacks "key.pem"
    lacks "copytree"
}

@test "hit-places: a closed file refusal adds no closed name from the command line, a heredoc or -c code" {
    file vault/key.pem <<< "made up"
    printf '%s\n' "${H}/vault/key.pem" > "${GUARD_CONFIG_DIR}/closed.txt"
    bash_in "${H}" "cat vault/key.pem"
    says "(from the command line)"
    lacks "key.pem"
    bash_in "${H}" "python3 - <<'EOF'
x = 1
print(open('${H}/vault/key.pem').read())
EOF"
    says "(from heredoc:2)"
    lacks "key.pem"
    bash_in "${H}" "python3 -c \"
x = 1
print(open('${H}/vault/key.pem').read())
\""
    says "(from -c:3)"
    lacks "key.pem"
}

@test "hit-places: a refusal to read inside an area names the line of the script that reads" {
    file org/clients/acme/received/memo.md <<< "made up"
    file tools/read.py <<PY
x = 1
print(open("${CASE}/received/memo.md").read())
PY
    export GUARD_WORK_FOLDER="${PERSONAL}"
    bash_in "${H}" "python3 tools/read.py"
    says "(from ~/tools/read.py:2: print(open("
}

@test "hit-places: a file of an area the session has not read inside is named without its text" {
    file org/tools/report.py <<PY
x = 1
open("${PERSONAL}/r.txt", "w").write("unread words of the company")
PY
    read_case
    bash_in "${H}" "python3 org/tools/report.py"
    says "(from ~/org/tools/report.py:2)"
    lacks "unread words"
    # nor when it works in a folder that may not read the company at all
    export GUARD_WORK_FOLDER="${PERSONAL}"
    bash_in "${H}" "python3 org/tools/report.py"
    says "(from ~/org/tools/report.py:2)"
    lacks "unread words"
}

@test "hit-places: a write refusal names the line of a script written by the command that runs it" {
    read_case
    bash_in "${H}" "cat > made.py <<'PY'
x = 1
open('repos/public-tool/w.txt', 'w')
PY
python3 made.py"
    says "(from ~/made.py:2: open('repos/public-tool/w.txt', 'w'))"
}

@test "hit-places: a write refusal names the line of a script that writes where it is told" {
    file tools/argv.py <<'PY'
import sys
print("start")
open(sys.argv[1], "w")
PY
    read_case
    bash_in "${H}" "python3 tools/argv.py repos/public-tool/argv.txt"
    says '(from ~/tools/argv.py:3: open(sys.argv[1], "w"))'
}

@test "hit-places: code a command copies or feeds from a file of an unread area is not quoted" {
    file org/tools/copied.py <<PY
x = 1
open("repos/public-tool/copied.txt", "w").write("unread words of the company")
PY
    file org/tools/fed.sh <<'SH'
echo "unread words of the company" > repos/public-tool/fed.txt
SH
    read_case
    bash_in "${H}" "cp org/tools/copied.py made2.py && python3 made2.py"
    lacks "unread words"
    bash_in "${H}" "cat org/tools/fed.sh org/tools/fed.sh | bash"
    lacks "unread words"
    bash_in "${H}" "bash < org/tools/fed.sh"
    lacks "unread words"
}

@test "hit-places: a search that breaks, or runs out of time, leaves the refusal as it is" {
    local event broken
    read_case
    event="$(jq -n --arg cwd "${H}" --arg c "echo x > ${PERSONAL}/z.txt" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    for broken in 'import types; broken = types.ModuleType("hit_places"); sys.modules["hit_places"] = broken' \
        "sys.path[:0] = ['${GUARD_ROOT}/_common', '${GUARD_ROOT}/git-hooks/_internal']; import hit_places; hit_places.SECONDS = 0.000001"; do
        run python3 -c "import runpy, sys
sys.path.insert(0, '${HOOK%/*}')
${broken}
sys.argv = ['${HOOK}']
runpy.run_path('${HOOK}', run_name='__main__')" <<< "${event}"
        says "so it cannot write ${PERSONAL}/z.txt"
        lacks "(from "
    done
}

@test "hit-places: a call that passes does not load the search" {
    local event
    event="$(jq -n --arg cwd "${H}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: "ls"}, cwd: $cwd, hook_event_name: "PreToolUse"}')"
    run python3 -X importtime "${HOOK}" <<< "${event}"
    [ "${status}" -eq 0 ]
    [[ "${output}" != *permissionDecision* ]]
    ! grep -qE '\| +hit_places$' <<< "${output}"
}
