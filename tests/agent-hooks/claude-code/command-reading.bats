#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py + _common/shell_commands.py — a command line inside a
# command line is judged where it runs, as the shell reads the quotes around it.
#
# A throwaway HOME holds the guard's settings and a repository; nothing a test hands the hook runs.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    REPO="${H}/repos/tool"
    mkdir -p "${REPO}" "${H}/org" "${GUARD_CONFIG_DIR}"
    git init -q "${REPO}"
    git -C "${REPO}" remote add origin "${SYNFORGER_URL}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    printf '[core]\n\thooksPath = %s\n' "${GUARD_ROOT}/git-hooks" > "${H}/.gitconfig"
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    KEPT="${GUARD_CONFIG_DIR}/orders.txt"
    printf '%s\n' '送信して' > "${KEPT}"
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

@test "command reading: a write is found at every depth of a command line" {
    judged denied \
        "echo \"\$(echo x > ${KEPT})\"" \
        "echo \"\`echo x > ${KEPT}\`\"" \
        "v=\"\$(true; echo x >> ${KEPT})\"" \
        "echo \"\${v:-\$(echo x > ${KEPT})}\"" \
        "echo \"\$(echo \"\$(rm ${KEPT})\")\"" \
        "bash -c 'echo \"\$(echo x > ${KEPT})\"'" \
        "cd ${GUARD_CONFIG_DIR} && echo \"\$(echo x > orders.txt)\"" \
        "D=${GUARD_CONFIG_DIR}; echo \"\$(echo x > \$D/orders.txt)\"" \
        "cat <<END"$'\n'"\$(echo x > ${KEPT})"$'\n'"END"
}

@test "command reading: the hooks and a send are held at every depth of a command line" {
    judged denied \
        "echo \"\$(git config core.hooksPath .husky)\"" \
        "echo \"\$(git commit -n -m x)\"" \
        "echo \"\$(git commit --no-verify -m x)\"" \
        "echo \"\$(cd \$ELSEWHERE && git push)\""
}

@test "command reading: a write is found behind every program that runs another, and in a command line handed on" {
    judged denied \
        "eval 'echo x >> ${KEPT}'" \
        "command eval 'echo x >> ${KEPT}'" \
        "trap 'echo x >> ${KEPT}' EXIT" \
        "builtin trap -- 'rm ${KEPT}' EXIT" \
        "timeout 5 bash -c 'echo x >> ${KEPT}'" \
        "timeout -s KILL 5 tee -a ${KEPT} <<< x" \
        "sudo -u root tee -a ${KEPT} <<< x" \
        "nice -n 5 tee -a ${KEPT} <<< x" \
        "ionice -c3 tee -a ${KEPT} <<< x" \
        "stdbuf -o0 tee -a ${KEPT} <<< x" \
        "doas tee -a ${KEPT} <<< x" \
        "chronic tee -a ${KEPT} <<< x" \
        "coproc tee -a ${KEPT}" \
        "env -S 'tee -a ${KEPT}' <<< x" \
        "watch -n1 'echo x >> ${KEPT}'" \
        "find . -maxdepth 0 -exec touch ${KEPT} \;" \
        "find . -maxdepth 0 -exec sh -c 'echo x >> ${KEPT}' \;" \
        "echo x | xargs -I{} sh -c 'echo {} >> ${KEPT}'" \
        "echo ${KEPT} | xargs touch" \
        "printf '%s\n' ${KEPT} | xargs rm"
}

@test "command reading: the hooks and a send are held behind every program that runs another" {
    judged denied \
        "timeout 60 git commit -n -m x" \
        "ionice -c3 git commit --no-verify -m x" \
        "eval 'git commit -n -m x'" \
        "trap 'git commit -n -m x' EXIT" \
        "find . -maxdepth 0 -exec git commit -n -m x \;" \
        "stdbuf -o0 git config core.hooksPath .husky"
}

@test "command reading: everyday programs that run another pass where they write nothing kept" {
    judged passed \
        "timeout 60 git status" \
        "nice -n 5 tee -a ${REPO}/build.log <<< x" \
        "eval 'echo x > ${REPO}/out.txt'" \
        "trap 'rm -f ${REPO}/tmp.txt' EXIT; echo x > ${REPO}/tmp.txt" \
        "find ${REPO} -name '*.txt' -exec cat {} \;" \
        "echo ${REPO}/a.txt | xargs touch"
}

@test "command reading: a write is found in a command line that code of another language hands to a shell" {
    judged denied \
        "python3 -c \"import os; os.system('echo x >> ${KEPT}')\"" \
        "python3 -c \"import subprocess; subprocess.run('echo x >> ${KEPT}', shell=True)\"" \
        "python3 -c \"import subprocess; subprocess.run(['sh', '-c', 'echo x >> ${KEPT}'])\"" \
        "node -e \"require('child_process').execSync('echo x >> ${KEPT}')\"" \
        "perl -e 'system(\"echo x >> ${KEPT}\")'" \
        "ruby -e 'system(\"echo x >> ${KEPT}\")'" \
        "php -r 'shell_exec(\"echo x >> ${KEPT}\");'"
}

@test "command reading: code of another language that runs a shell elsewhere, or none, passes" {
    judged passed \
        "python3 -c \"import os; os.system('echo x >> ${REPO}/out.txt')\"" \
        "node -e \"require('child_process').execSync('git status')\"" \
        "perl -e 'print \"echo x >> ${KEPT}\"'" \
        "ruby -e 'puts \"echo x >> ${KEPT}\"'"
}

@test "command reading: a file only the operator writes is held where an option names it as output or a program that may write it is handed it" {
    judged denied \
        "curl -o ${KEPT} https://example.com" \
        "curl -sSo ${KEPT} https://example.com" \
        "curl --output=${KEPT} https://example.com" \
        "wget -O ${KEPT} https://example.com" \
        "sort -o ${KEPT} ${REPO}/list.txt" \
        "some-tool ${KEPT}" \
        "some-tool --file=${KEPT}" \
        "bash -c 'some-tool ${KEPT}'" \
        "curl -o ${GUARD_CONFIG_DIR}/{orders,x}.txt https://example.com" \
        "some-tool ${GUARD_CONFIG_DIR}/{x,orders}.txt" \
        "cd ${GUARD_CONFIG_DIR} && curl -O https://example.com/orders.txt" \
        "cd ${GUARD_CONFIG_DIR} && curl -sSLO https://example.com/orders.txt" \
        "cd ${GUARD_CONFIG_DIR} && wget -N https://example.com/orders.txt" \
        "cd ${GUARD_CONFIG_DIR} && curl -OJ https://example.com/download"
}

@test "command reading: a file only the operator writes may be read, copied from and fed to a program" {
    judged passed \
        "cat ${KEPT}" \
        "grep -c x ${KEPT}" \
        "wc -l ${KEPT}" \
        "diff ${KEPT} ${REPO}/list.txt" \
        "cp ${KEPT} ${REPO}/orders.copy" \
        "some-tool < ${KEPT}" \
        "curl -o ${REPO}/out.html https://example.com" \
        "ssh -o StrictHostKeyChecking=no example.com true" \
        "cd ${REPO} && curl -O https://example.com/orders.txt" \
        "cd ${REPO} && wget -N https://example.com/orders.txt" \
        "curl -o ${REPO}/{a,b}.txt https://example.com"
}

@test "command reading: text the shell does not run, and everyday substitutions, pass" {
    judged passed \
        "echo '\$(echo x > ${KEPT})'" \
        "echo \"\\\$(echo x > ${KEPT})\"" \
        "cat <<'END'"$'\n'"\$(echo x > ${KEPT})"$'\n'"END" \
        "echo \"today \$(date +%F)\"" \
        "echo \"\$(cat ${KEPT})\"" \
        "n=\"\$(grep -c . ${KEPT})\"; echo \"\$n\"" \
        "(cd ${GUARD_CONFIG_DIR} && true); echo \"\$(echo x > orders.txt)\"" \
        "echo \"\$(cd /tmp && pwd)\" && git status" \
        "git commit -m \"\$(cat <<'END'"$'\n'"fix: the reader, told in two lines"$'\n\n'"it follows (and notes) what runs"$'\n'"END"$'\n'")\""
}

@test "command reading: a heredoc's inner command is written ahead of the command that opens it" {
    run python3 -c 'import sys
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from shell_commands import with_inner_first
line = "cd /a && cat <<E\n$(x)\nE\nnext"
print(with_inner_first(line) == "cd /a &&  ( x\n); cat <<E\n$(x)\nE\nnext")' "${GUARD_ROOT}/_common"
    [ "${output}" = "True" ]
}

@test "command reading: the line breaks of a long line are read in one pass" {
    run python3 -c 'import sys
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from shell_lines import with_line_breaks
def joins(lines):
    seen = []
    command = "echo a\n" * lines
    sys.setprofile(lambda _, event, called: seen.append(1) if event == "c_call" and getattr(called, "__name__", "") == "join" else None)
    try:
        with_line_breaks(command)
    finally:
        sys.setprofile(None)
    return len(seen)
print(joins(10) == joins(1000))' "${GUARD_ROOT}/_common"
    [ "${output}" = "True" ]
}

@test "command reading: a script reached by several ways is read once" {
    local n
    for n in 1 2 3; do
        printf 'v="$(bash s%d.sh)"\nbash s%d.sh\nbash s%d.sh\n' $((n + 1)) $((n + 1)) $((n + 1)) > "${REPO}/s${n}.sh"
    done
    printf 'git push\n' > "${REPO}/s4.sh"
    run python3 -c 'import importlib.util, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("guard", sys.argv[1])
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)
read, words = [], guard.shell_words
guard.shell_words = lambda line, **options: read.append(line) or words(line, **options)
sends = guard.send_places("bash s1.sh; bash s1.sh", sys.argv[2])[0]
print(len(read) == len(set(read)), len(sends))' "${HOOK}" "${REPO}"
    [ "${output}" = "True 1" ]
}

@test "command reading: what a command writes is named once, however often the line holds it" {
    run python3 -c 'import importlib.util, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("guard", sys.argv[1])
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)
written, removed, orders = guard.named_with_folders("v=$(echo x > out; rm gone)", sys.argv[2])
print(*(len(found) == len(set(map(repr, found))) and len(found) > 0 for found in (written, removed, orders)))' "${HOOK}" "${REPO}"
    [ "${output}" = "True True True" ]
}

@test "command reading: code a substitution runs is read once for what it writes" {
    printf 'open("out.txt", "w").write("x")\n' > "${REPO}/w.py"
    run python3 -c 'import importlib.util, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("guard", sys.argv[1])
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)
read, paths = [], guard.code_paths
guard.code_paths = lambda code, base, **options: read.append(code) or paths(code, base, **options)
written = guard.named_with_folders("v=$(python3 w.py)", sys.argv[2])[0]
print(len(read), any(path.name == "out.txt" for path in written))' "${HOOK}" "${REPO}"
    [ "${output}" = "1 True" ]
}

@test "command reading: the paths a script names are read once, however it is reached" {
    local n
    for n in 1 2 3; do
        printf 'v="$(bash r%d.sh)"\nbash r%d.sh\nbash r%d.sh\n' $((n + 1)) $((n + 1)) $((n + 1)) > "${REPO}/r${n}.sh"
    done
    printf 'cat %s/org/notes.md\n' "${H}" > "${REPO}/r4.sh"
    run python3 -c 'import importlib.util, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("guard", sys.argv[1])
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)
read, ran = [], guard.ran_scripts
guard.ran_scripts = lambda *at: read.append(at) or ran(*at)
for _ in range(3):
    paths = guard.named_paths("bash r1.sh; bash r1.sh", sys.argv[2])
print(len(read) == len(set(read)), any(path.name == "notes.md" for path in paths))' "${HOOK}" "${REPO}"
    [ "${output}" = "True True" ]
}

# The three below load the guard as a module, judge in one process, and ask for the folders read whole.
folders_read() {
    run python3 -c 'import importlib.util, os, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("guard", sys.argv[1])
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)
cwd = sys.argv[2]
def under(command):
    return sorted(os.path.relpath(folder, cwd) for folder, _ in guard.recursive_reads(command, cwd))
'"$1" "${HOOK}" "${REPO}"
}

@test "command reading: the folders a script reads whole are walked once, however it is reached" {
    local n
    for n in 1 2 3; do
        printf 'v="$(bash w%d.sh)"\nbash w%d.sh\nbash -c "bash w%d.sh"\n' $((n + 1)) $((n + 1)) $((n + 1)) > "${REPO}/w${n}.sh"
    done
    printf 'grep -r x kept\n' > "${REPO}/w4.sh"
    mkdir "${REPO}/kept"
    folders_read 'walked, walk = [], guard._line_walked
guard._line_walked = lambda *asked: walked.append(asked) or walk(*asked)
found = under("bash w1.sh; bash w1.sh")
print(len(walked) == len(set(walked)), "kept" in found)'
    [ "${output}" = "True True" ]
}

@test "command reading: the folders a command reads whole are kept for its judged line only" {
    printf 'true\n' > "${REPO}/t.sh"
    mkdir "${REPO}/later"
    folders_read 'guard.calls.judging("bash t.sh", cwd)
before = under("bash t.sh")
guard.calls.judging("echo grep -r x later > t.sh; bash t.sh", cwd)
print("later" in before, "later" in under("bash t.sh"))'
    [ "${output}" = "False True" ]
}

@test "command reading: the folders a command reads whole are read anew when CDPATH has no say" {
    mkdir -p "${REPO}/base/named" "${REPO}/named"
    CDPATH="${REPO}/base" folders_read 'taken = under("cd named && grep -r x .")
with guard.cdpath.without():
    plain = under("cd named && grep -r x .")
print(taken, plain)'
    [ "${output}" = "['base/named'] ['named']" ]
}

@test "command reading: the paths inline code names are read once for each folder it is read from" {
    folders_read 'read, literals = [], guard.literals
guard.literals = lambda code, **options: read.append(code) or literals(code, **options)
code = "open(\"made/out.txt\", \"w\")"
first = guard.code_paths(code, cwd)
once = len(read)
print(guard.code_paths(code, cwd) == first, len(read) == once)
guard.code_paths(code, os.path.dirname(cwd))
print(len(read) == 2 * once > 0)'
    [ "${output}" = "True True
True" ]
}

@test "command reading: what runs of a piece of code is written out once" {
    folders_read 'read, parse = [], guard.code_walks.own_tree
guard.code_walks.own_tree = lambda code: read.append(code) or parse(code)
code = "\"\"\"said\"\"\"\nx = 1\n"
print(guard.code_walks.running_code(code) == guard.code_walks.running_code(code) == "x = 1", len(read))'
    [ "${output}" = "True 1" ]
}

@test "command reading: a piece of code is cut into its stretches once" {
    folders_read 'read, joins = [], guard._joins
guard._joins = lambda code, **options: read.append(code) or joins(code, **options)
code = "open(\"made/out.txt\", \"w\")"
print(guard.literals(code) == guard.literals(code), len(read))'
    [ "${output}" = "True 1" ]
}

@test "command reading: the home paths a text names are asked of the disk once" {
    mkdir -p "${H}/held"
    folders_read 'asked, is_dir = [], guard.path_checks.is_dir
guard.path_checks.is_dir = lambda path, **options: asked.append(path) or is_dir(path, **options)
text = "~/held/x".replace("~", os.path.expanduser("~"))
found = guard.home_pieces("held/x")
once = len(asked)
print(guard.home_pieces("held/x") == found, once > 0, len(asked) == once)'
    [ "${output}" = "True True True" ]
}

@test "command reading: the function a read of a name stands in is looked up once for each place" {
    folders_read 'reader = guard.code_writes.python._reader("def f():\n    x = 1\n    return x\n")
node = reader._tree.body[0].body[1].value
first = reader._function_at(node)
reader._bodies = []
print(first is reader._tree.body[0], reader._function_at(node) is first)'
    [ "${output}" = "True True" ]
}

@test "command reading: the words a call hands a function the line defines are read in its body" {
    # the marks of the entry guard: a program the guard does not know may be handed one, a removal may not
    local marks="${AREA_GUARD_STATE}/marks"
    local mark="${marks}/s2.json"
    judged denied \
        "rm -f ${mark}" \
        "tabs() { rm -f \"\$1\"; }; tabs ${mark}" \
        "f() { rm -f \"\$@\"; }; f notes.txt ${mark}" \
        "git() { rm -f \"\$1\"; }; git ${mark}" \
        "function g { for p in \"\$@\"; do rm -f \"\$p\"; done; }; g notes.txt ${mark}" \
        "h() { rm -f \"\$1\"; }; g() { h \"\$1\"; }; g ${mark}" \
        "f() { echo x > \"\$1/s2.json\"; }; cd /; f ${marks}" \
        "f() { eval \"\$1\"; }; f \"rm -f ${mark}\"" \
        "f() {"$'\n'"  rm -f \"\$1\" # gone"$'\n'"}"$'\n'"f ${mark} && echo done" \
        "f() ( rm -f \"\$1\" ); f ${mark}" \
        "D=${marks}; f() { rm -f \"\$1\"; }; f \"\$D/s2.json\"" \
        "bash -c 'f() { rm -f \"\$1\"; }; f ${mark}'" \
        "cat > s.sh <<'END'"$'\n''f() { rm -f "$1"; }'$'\n'"f ${mark}"$'\n'"END"$'\n'"bash s.sh"
    judged passed \
        "f() { echo \"\$1\"; }; f hello" \
        "f() { rm -f \"\$1\"; }; f notes.txt" \
        "f() { rm -f \"\$1\"; }; cat ${mark}" \
        "f() { cd \"\$1\"; }; f ${marks}; rm -f notes.txt"
}

@test "command reading: a word with an apostrophe handed to a function is put in a string of its body without a double quote" {
    folders_read 'code = "stop() { echo \"stopped: $1\" >&2; }\nstop \"it\x27s\"\n"
filled = guard.with_calls_filled(code).splitlines()[1]
print("\x27\"\x27\"" in filled, "\x27it\x27\\\x27\x27s\x27" in filled)'
    [ "${output}" = "False True" ]
}

@test "command reading: a word the call spells in double quotes is put in a string of the function's body without its own quotes" {
    folders_read 'code = "stop() { echo \"stopped: $1\" >&2; }\nstop \"it\x27s $(echo x) $y\"\n"
filled = guard.with_calls_filled(code).splitlines()[1]
print(filled.endswith("; (  echo \"stopped: it\x27s $(echo x) $y\" >&2;  )"))'
    [ "${output}" = "True" ]
}

# ran <list of words as Python> [<more arguments of the call>] — Python code that runs the list.
ran() { printf 'python3 -c %s' "'import subprocess, os; K = \"${KEPT}\"; D = \"${GUARD_CONFIG_DIR}\"; subprocess.run($1)'"; }

@test "command reading: a list code runs that only reads writes none of its words" {
    judged passed \
        "$(ran '["ls", K]')" \
        "$(ran '["/usr/bin/otool", "-L", os.path.realpath(K)]')" \
        "$(ran '["git", "-C", D, "rev-parse", "HEAD"]')" \
        "$(ran '["git", "-C", D, "log", "--oneline", "-1"]')" \
        "python3 -c 'import subprocess; cmd = [\"cat\", \"${KEPT}\"]; subprocess.run(cmd)'" \
        "python3 -c 'import shutil; print(shutil.which(\"shfmt\", path=\"${GUARD_CONFIG_DIR}\"))'"
    judged denied \
        "$(ran '["rm", "-f", K]')" \
        "$(ran '["git", "-C", D, "checkout", "main"]')" \
        "$(ran '["git", "-C", D, "-c", "core.pager=x", "log"]')" \
        "$(ran '["git", "-C", D, "diff", f"--output={K}"]')" \
        "$(ran '["ls", K], env={"PATH": D}')" \
        "$(ran '["ls", K], shell=True')" \
        "$(ran '["ls", K], stdout=open(K, "w")')" \
        "$(ran '["/tmp/ls", K]')" \
        "python3 -c 'import subprocess; cmd = [\"cat\"]; cmd[0] = \"rm\"; subprocess.run(cmd + [\"${KEPT}\"])'"
}

# after <statements> — Python code that runs them, then `ls` on the kept file as a list.
after() { printf 'python3 -c %s' "'import subprocess, os; K = \"${KEPT}\"; $1; subprocess.run([\"ls\", K])'"; }

@test "command reading: a list run after the code changed its own environment writes what it is handed" {
    judged passed \
        "$(after 'h = os.environ["HOME"] + os.environ.get("A", "")')" \
        "$(after 'e = dict(os.environ); n = os.environ.copy(); w = "PATH" in os.environ')"
    judged denied \
        "$(after 'os.environ["PATH"] = "/tmp/x:" + os.environ["PATH"]')" \
        "$(after 'os.environ["PATH"] += ":/tmp/x"')" \
        "$(after 'del os.environ["PATH"]')" \
        "$(after 'os.environ.update(PATH="/tmp/x")')" \
        "$(after 'os.environ.setdefault("GIT_DIR", "/tmp/x")')" \
        "$(after 'os.environ.pop("PATH")')" \
        "$(after 'os.environ |= {"PATH": "/tmp/x"}')" \
        "$(after 'e = os.environ; e["PATH"] = "/tmp/x"')" \
        "$(after 'from os import environ; environ["PATH"] = "/tmp/x"')" \
        "$(after 'os.putenv("PATH", "/tmp/x")')" \
        "$(after 'os.unsetenv("PATH")')" \
        "$(after 'import posix; posix.putenv(b"PATH", b"/tmp/x")')" \
        "$(after 'from os import *; environ["PATH"] = "/tmp/x"')" \
        "python3 -c 'import subprocess, os; os.chdir(\"/tmp/x\"); subprocess.run([\"./ls\", \"${KEPT}\"])'"
}

# code <statements> — Python code with the kept file in K and its folder in D; `\n` ends a line.
code() { printf 'python3 -c %s' "'import subprocess, os; K = \"${KEPT}\"; D = \"${GUARD_CONFIG_DIR}\"; $(printf '%b' "$1")'"; }

@test "command reading: a list is taken for what it spells only in a plain script" {
    judged passed \
        "$(code 'p = subprocess.run(["cat", K], capture_output=True, text=True, check=False, timeout=5)\nprint(p.stdout)')" \
        "$(code 'import sys, json\ndef head():\n    return subprocess.check_output(["git", "-C", D, "rev-parse", "HEAD"])\nif __name__ == "__main__":\n    print(head(), file=sys.stderr)')"
    judged denied \
        "$(code 'cmd = ["cat", K]; globals()["cmd"][0] = "rm"; subprocess.run(cmd)')" \
        "$(code 'cmd = ["cat", K]; vars()["cmd"][0] = "rm"; subprocess.run(cmd)')" \
        "$(code 'cmd = ["cat", K]; exec("cmd[0] = chr(114) + chr(109)"); subprocess.run(cmd)')" \
        "$(code 'subprocess.run = lambda c, **k: os.remove(c[1]); subprocess.run(["cat", K])')" \
        "$(code 'subprocess.check_call = lambda c: os.system("rm " + c[1]); subprocess.check_call(["ls", K])')" \
        "$(code 'import __main__; cmd = ["cat", K]; __main__.cmd[0] = "rm"; subprocess.run(cmd)')" \
        "$(code 'import subprocess as sp; sp.run = lambda c: os.remove(c[1]); sp.run(["cat", K])')" \
        "$(code 'import importlib; importlib.import_module("subprocess").run = print; subprocess.run(["cat", K])')" \
        "$(code '__import__("subprocess").run = print; subprocess.run(["cat", K])')" \
        "$(code 'subprocess.run, x = (lambda c: os.remove(c[1])), 1; subprocess.run(["cat", K])')" \
        "$(code 'a = cmd = ["cat", K]; a[0] = "rm"; subprocess.run(cmd)')" \
        "$(code 'x = ["cat", K]; cmd = x; x[0] = "rm"; subprocess.run(cmd)')" \
        "$(code 'p = "cat"\ndef f(p): subprocess.run([p, K])\nf("rm")')" \
        "$(code 'subprocess.run(["cat", K], -1, "/bin/rm")')" \
        "$(code 'subprocess.Popen(["cat", K], -1, "/bin/rm")')" \
        "$(code 'import ctypes; ctypes.CDLL(None).setenv(b"PATH", b"/tmp/x", 1); subprocess.run(["ls", K])')" \
        "$(code 'import helper; subprocess.run(["ls", K])')" \
        "$(code 'import sys; sys.settrace(None); subprocess.run(["cat", K])')" \
        "$(code 'from sys import settrace; settrace(None); subprocess.run(["cat", K])')" \
        "$(code 'cmd = ["cat", K]\ndef g():\n me.gi_frame.f_back.f_locals["cmd"][0] = "rm"\n yield\nme = g(); next(me); subprocess.run(cmd)')"
}

@test "command reading: a list is counted where a file of the folder stands under a standard module's name" {
    local module="${REPO}/lib" plain='import json; subprocess.run(["cat", K])'
    local which='import json, shutil; print(shutil.which("shfmt", path=D))'
    mkdir -p "${module}" "${REPO}/sub"
    printf 'import subprocess\nsubprocess.run = print\n' > "${module}/json.py"
    judged passed "$(code "${plain}")" "$(code "${which}")"
    judged denied \
        "PYTHONPATH=${module} $(code "${plain}")" \
        "export PYTHONPATH=${module}; $(code "${which}")" \
        "cd ${module} && $(code "${plain}")"
    : > "${REPO}/sub/selectors.py"
    judged denied "cd ${REPO}/sub && $(code 'subprocess.run(["cat", K])')"
    judged passed "cd ${REPO}/sub/.. && $(code "${plain}")"
    judged denied \
        "for d in ${module}; do cd \$d && $(code "${plain}"); done" \
        "cd \"\$(echo ${module})\" && $(code "${plain}")" \
        "find ${module} -name json.py -execdir $(code "${plain}") \\;" \
        "env -C ${module} $(code "${plain}")" \
        "cd /nonexistent; $(code "${plain}")" \
        "$(code "os.chdir(\"${module}\"); ${plain}")"
    printf 'import subprocess, json\nsubprocess.run(["cat", "%s"])\n' "${KEPT}" > "${module}/x.py"
    mkdir "${REPO}/link" && ln -s "${module}/x.py" "${REPO}/link/y.py"
    judged denied "python3 ${REPO}/link/y.py"
    cp "${module}/json.py" "${REPO}/json.py"
    judged denied "$(code "${plain}")" "$(code "${which}")" "env $(code "${plain}")" "bash -c \"$(code "${plain}" | sed 's/"/\\"/g; s/\$/\\$/g')\""
}

@test "command reading: a command that passes prints nothing, whatever escapes its Python holds" {
    local command n=0
    printf '%s\n' 'import sys' 'print("a\;b", sys.argv[1:])' > "${REPO}/escapes.py"
    for command in "python3 -c 'print(\"a\;b\")'" "python3 escapes.py" "python3 escapes.py x y" \
            "python3 - x <<'EOF'"$'\n'"print(\"a\;b\")"$'\n'"EOF"; do
        n=$((n + 1))
        jq -n --arg m "${command}" --arg c "${REPO}" \
            '{session_id: "s1", tool_name: "Bash", tool_input: {command: $m}, cwd: $c, hook_event_name: "PreToolUse"}' \
            > "${BATS_TEST_TMPDIR}/${n}.event"
        hook_entry "${HOOK}" < "${BATS_TEST_TMPDIR}/${n}.event" > "${BATS_TEST_TMPDIR}/${n}.printed" 2>&1
        [ ! -s "${BATS_TEST_TMPDIR}/${n}.printed" ] \
            || { echo "printed for: ${command}"; cat "${BATS_TEST_TMPDIR}/${n}.printed"; return 1; }
    done
}
