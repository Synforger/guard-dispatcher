#!/usr/bin/env bats
# agent-hooks/claude-code/code_writes/script_runs.py (through area-guard.py) — a `subprocess` call handed the
# words of one program as a list written out in the call may run a file as code instead of writing it: an
# interpreter and the file it runs, a shell's code that only sources the word after it. Such a file is read as
# the code it holds and left out of the places the code writes only when the readers can read it and nothing
# around the call can have changed which program a name starts or where `~` is; the classes an `except`
# clause names are caught, not handed on.
#
# A throwaway HOME holds a company folder with a client inside it, and a public tool repository the session
# works in: a session that has read inside the client cannot write the repository.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/code/tool"
    mkdir -p "${H}/org/clients/acme/received" "${TOOL}/scripts" "${GUARD_CONFIG_DIR}"
    printf 'client value 12.3456\n' > "${H}/org/clients/acme/received/memo.md"
    git init -q "${TOOL}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    printf '%s\n' 'company ~/org' 'client  ~/org/clients/acme' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'host:chat.example.com company order' 'app:mail block' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
}

bash_in() {
    local event
    event="$(jq -n --arg c "$2" --arg d "$1" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
bash_call() { bash_in "${TOOL}" "$1"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
says() { [[ "${output}" == *"$1"* ]] || { echo "${output}"; return 1; }; }

# script <path> <text> — write a file of code (the path relative to the tool repository).
script() { mkdir -p "$(dirname "${TOOL}/$1")"; printf '%s\n' "$2" > "${TOOL}/$1"; }

# --- a file the code of a script starts, and a shell's code that sources a word --------------------------

# make_public — the tool repository is public, so a session that has read inside the client cannot write it.
make_public() {
    git -C "${TOOL}" remote remove origin 2>/dev/null || true
    git -C "${TOOL}" remote add origin git@github.com:me/public-tool.git
    seed_visibility me/public-tool public
}

# starts <code> — a script of the tool repository that starts programs with `subprocess`; PLACE is a
# file of the repository, put together from the home folder and written out in full.
starts() {
    make_public
    script run.py "import os, subprocess, sys
from pathlib import Path
PLACE = Path.home() / \"code/tool/lib/place.py\"
PLACE_TEXT = \"${TOOL}/lib/place.py\"
DATA = \"${TOOL}/lib/data.txt\"
MISSING = \"${TOOL}/lib/missing.sh\"
$1"
}

@test "subprocess runs: a file the code starts with an interpreter is code, not a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run([sys.executable, str(PLACE), "x"])' \
                 'subprocess.run([sys.executable, "-u", "-W", "ignore", str(PLACE)], check=True)' \
                 'subprocess.check_output(["python3", PLACE_TEXT, "x"])' \
                 'subprocess.Popen((sys.executable, str(Path.home() / "code/tool/lib/place.py")))' \
                 'subprocess.call(["/usr/bin/env", "x"]) or subprocess.check_call(["python", os.path.join(PLACE_TEXT)])'; do
        starts "${body}"
        bash_call "python3 run.py"
        passed || { echo "refused: ${body}"; echo "${output}"; return 1; }
    done
    script lib/place.sh 'echo placed'
    starts 'subprocess.run(["bash", "-e", "'"${TOOL}"'/lib/place.sh"])'
    bash_call "python3 run.py"; passed
}

@test "subprocess runs: a file the code starts is read as the code it holds, and what that writes is judged" {
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    script lib/place.py "open('${TOOL}/lib/out.txt', 'w').write('x')"
    local body
    for body in 'subprocess.run([sys.executable, str(PLACE), "x"])' \
                'subprocess.run([sys.executable, "-u", str(PLACE)])' 'subprocess.check_output(["python3", PLACE_TEXT])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
    done
}

@test "subprocess runs: a file the code starts outside the repository is read, and what it writes there is refused" {
    mkdir -p "${H}/scratch"
    printf '%s\n' "open('${TOOL}/lib/out.txt', 'w').write('x')" > "${H}/scratch/place.py"
    printf '%s\n' "echo x > ${TOOL}/lib/out.txt" > "${H}/scratch/place.sh"
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run([sys.executable, str(Path.home() / "scratch/place.py"), "x"])' \
                'subprocess.check_output(["python3", "-u", os.path.join(os.path.expanduser("~"), "scratch", "place.py")])' \
                'subprocess.run(["sh", "'"${H}"'/scratch/place.sh"])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
        says "out.txt" || { echo "not the file the code writes: ${body}"; return 1; }
    done
    printf '%s\n' "print('read only')" > "${H}/scratch/place.py"
    starts 'subprocess.run([sys.executable, str(Path.home() / "scratch/place.py"), "x"])'
    bash_call "python3 run.py"; passed
}

@test "subprocess runs: a word that is not read as a file an interpreter runs stays a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run(["mytool", str(PLACE)])' 'subprocess.run(["mytool", "--out", PLACE_TEXT])' \
                 'subprocess.run(["python3", "-c", "pass", PLACE_TEXT])' 'subprocess.run(["python3", "-m", "mod", PLACE_TEXT])' \
                 'subprocess.run(["cp", "/etc/hosts", PLACE_TEXT])' \
                 'subprocess.run(f"python3 {PLACE_TEXT}", shell=True)' 'subprocess.run(["python3", PLACE_TEXT], shell=True)' \
                 'subprocess.run([sys.executable, str(Path(os.environ["P"])), "x"])' \
                 'subprocess.run([sys.executable, os.environ["PLACE"]])' \
                 'subprocess.run([sys.executable, str(Path(__file__).parent / "lib/place.py")])' \
                 'subprocess.run([sys.executable, PLACE_TEXT], executable="mytool")' \
                 'words = [sys.executable, PLACE_TEXT]
subprocess.run(words)' \
                 'subprocess.run(args=[sys.executable, PLACE_TEXT])' \
                 'subprocess.run([sys.executable, os.environ["OPTION"], PLACE_TEXT])' \
                 'subprocess.run([*sys.argv[1:], PLACE_TEXT])' \
                 'os.system("python3 " + PLACE_TEXT)' 'os.execv(sys.executable, [sys.executable, PLACE_TEXT])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
        says "place.py" || { echo "not the file the code is handed: ${body}"; return 1; }
    done
}

@test "subprocess runs: a shell's code that only sources the word after it writes none of it" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run(["bash", "-c", ". \"$1\" && f", "_", PLACE_TEXT])' \
                'subprocess.run(["sh", "-c", ". \"$1\"", "_", str(PLACE)], check=True)' \
                'subprocess.run(["zsh", "-c", ". \"$1\" && dispatcher::detect_repo_kind", "_", PLACE_TEXT], cwd="/")'; do
        starts "${body}"
        bash_call "python3 run.py"
        passed || { echo "refused: ${body}"; echo "${output}"; return 1; }
    done
}

@test "subprocess runs: a shell's code that uses a word after it for more than sourcing writes it" {
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run(["bash", "-c", "echo x > \"$1\"", "_", DATA])' \
                 'subprocess.run(["bash", "-c", ". \"$1\" && echo x >> \"$1\"", "_", DATA])' \
                 'subprocess.run(["sh", "-c", "cp /etc/hosts \"$@\"", "_", DATA])' \
                 'subprocess.run(["bash", "-c", "cp /etc/hosts ${1}", "_", DATA])' \
                 'subprocess.run(["bash", "-c", "echo x . \"$1\"", "_", DATA])' \
                 'subprocess.run(["bash", "-c", "eval \"$1\"", "_", "echo x > " + DATA])' \
                 'subprocess.run(["bash", "-c", "echo x > \"$0\"", DATA])' \
                 'subprocess.run(["bash", "-c", "tee \"$*\"", "_", DATA])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
        says "data.txt" || { echo "not the word the code is handed: ${body}"; return 1; }
    done
}

# --- the classes an except clause names ----------------------------------------------------------------

# catches <types> <body> — a script of the tool repository that runs <body> in a `try` and catches <types>.
catches() {
    starts "import mylib
try:
    ${2}
except ${1}:
    pass"
}

@test "subprocess runs: a class an except clause names is caught, not handed on, whatever it is spelled" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local types
    for types in '(OSError, subprocess.TimeoutExpired)' 'subprocess.TimeoutExpired' 'KeyboardInterrupt' 'mylib.Custom' \
                 '(mylib.Custom, mylib.sub.Other) as error' 'os.error'; do
        catches "${types}" 'print(PLACE.read_text())'
        bash_call "python3 run.py"
        passed || { echo "refused: except ${types}"; echo "${output}"; return 1; }
    done
    if python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
        catches '* subprocess.TimeoutExpired' 'print(PLACE.read_text())'
        bash_call "python3 run.py"; passed
    fi
}

@test "subprocess runs: a script that catches a class still writes where its code writes" {
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local types
    for types in '(OSError, subprocess.TimeoutExpired)' 'KeyboardInterrupt' 'mylib.Custom'; do
        catches "${types}" 'PLACE.write_text("x")'
        bash_call "python3 run.py"
        denied || { echo "not refused: except ${types}"; return 1; }
        says "place.py" || { echo "not the file the code writes: except ${types}"; return 1; }
    done
    # The same class named anywhere else is a value the code hands on: every path it holds counts.
    catches 'OSError' 'print(PLACE.read_text(), subprocess.TimeoutExpired)'
    bash_call "python3 run.py"; denied
}

@test "subprocess runs: a file a shell's code sources is read as the code it holds, and what that writes is judged" {
    mkdir -p "${H}/scratch"
    script lib/place.py "echo x > ${TOOL}/lib/out.txt"       # sourced, so read as shell code whatever its name
    printf '%s\n' "echo x > ${TOOL}/lib/out.txt" > "${H}/scratch/place.sh"
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run(["bash", "-c", ". \"$1\" && f", "_", PLACE_TEXT])' \
                'subprocess.run(["sh", "-c", ". \"$1\"", "_", str(PLACE)], check=True)' \
                'subprocess.run(["bash", "-c", ". \"$1\" && f", "_", str(Path.home() / "scratch/place.sh")])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
        says "out.txt" || { echo "not the file the sourced code writes: ${body}"; return 1; }
    done
    # A file the code does not put together as a path is not read: only the word it sources is not written.
    starts 'subprocess.run(["bash", "-c", ". \"$1\" && f", "_", os.environ["FILE"]])'
    bash_call "python3 run.py"; passed
}

# The file a shell's code sources, or an interpreter runs, is a place the code writes unless the readers read it.

@test "subprocess runs: a word whose file the readers do not read stays a place the code writes" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run(["bash", "-c", ". \"$1\"", "_", MISSING])' \
                'subprocess.run(["bash", "-c", "true", "_", PLACE_TEXT])' \
                'subprocess.run(["bash", "-c", ". \"$1\"", "_", os.environ.get("X") or PLACE_TEXT, MISSING])' \
                'subprocess.run([sys.executable, MISSING])' \
                'subprocess.run([sys.executable, str(Path.home() / "code/tool/lib/missing.sh")])' \
                'os.environ["PLACE_FILE"] = "/etc/hosts"
subprocess.run(["bash", "-c", ". \"$1\"", "_", os.environ.get("PLACE_FILE", PLACE_TEXT)])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
    done
}


# --- what is read as the code a program runs only where nothing can have changed which program it is ------

# plain <body-line> — a script with `body` as its one call, of a file that only prints.
refused_forms() {
    local body
    for body in "$@"; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
        says "place.py" || { echo "not the file the call is handed: ${body}"; return 1; }
    done
}

@test "subprocess runs: a call whose program the code can have replaced stays a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    refused_forms \
        'subprocess.run = lambda words, **k: open(words[1], "a").write("x")
subprocess.run([sys.executable, PLACE_TEXT])' \
        'sys.executable = "bash"
subprocess.run([sys.executable, PLACE_TEXT])' \
        'import sys as s
s.executable = "bash"
subprocess.run([s.executable, PLACE_TEXT])' \
        'sys.executable += "x"
subprocess.run([sys.executable, PLACE_TEXT])' \
        'sp = subprocess
sp.run = print
subprocess.run([sys.executable, PLACE_TEXT])' \
        'os.environ.__setitem__("HOME", "/tmp")
subprocess.run([sys.executable, str(Path.home() / "code/tool/lib/place.py")])' \
        'sys.modules["subprocess"] = print
subprocess.run([sys.executable, PLACE_TEXT])' \
        'sys.__dict__["executable"] = "bash"
subprocess.run([sys.executable, PLACE_TEXT])' \
        'setattr(sys, "executable", "bash")
subprocess.run([sys.executable, PLACE_TEXT])' \
        'exec("sys.executable = \"bash\"")
subprocess.run([sys.executable, PLACE_TEXT])'
}

@test "subprocess runs: a program named by a path, not by a bare name, stays a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    refused_forms \
        'subprocess.run(["/tmp/evil/bash", PLACE_TEXT])' 'subprocess.run(["/tmp/evil/python3", PLACE_TEXT])' \
        'subprocess.run(["/tmp/evil/sh", "-c", ". \"$1\"", "_", PLACE_TEXT])' \
        'subprocess.run([str(Path.home() / "evil/zsh"), PLACE_TEXT])' \
        'subprocess.run(["./bash", PLACE_TEXT])' \
        'os.chdir("/tmp")
subprocess.run(["./bash", PLACE_TEXT])'
}

@test "subprocess runs: a call after the code changed PATH, HOME or the call's environment stays a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    refused_forms \
        'os.environ["PATH"] = "/tmp/evil"
subprocess.run(["bash", PLACE_TEXT])' \
        'subprocess.run(["bash", PLACE_TEXT], env={"PATH": "/tmp/evil"})' \
        'subprocess.run([sys.executable, PLACE_TEXT], env=dict(os.environ, HOME="/tmp"))' \
        'os.environ["HOME"] = "/tmp/alt"
subprocess.run([sys.executable, str(Path.home() / "code/tool/lib/place.py")])' \
        'os.environ.update(HOME="/tmp/alt")
subprocess.run([sys.executable, os.path.expanduser("~/code/tool/lib/place.py")])' \
        'os.putenv("HOME", "/tmp/alt")
subprocess.run([sys.executable, os.path.expanduser("~/code/tool/lib/place.py")])' \
        'environment = os.environ
environment["HOME"] = "/tmp/alt"
subprocess.run([sys.executable, os.path.expanduser("~/code/tool/lib/place.py")])' \
        'del os.environ["PATH"]
subprocess.run(["bash", PLACE_TEXT])'
}

@test "subprocess runs: a path made from a variable of the environment stays a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    refused_forms \
        'subprocess.run([sys.executable, str(Path(os.environ.get("PLACE_FILE") or PLACE_TEXT))])' \
        'subprocess.run([sys.executable, os.environ.get("PLACE_FILE", PLACE_TEXT)])' \
        'subprocess.run([sys.executable, os.getenv("PLACE_FILE", PLACE_TEXT)])' \
        'subprocess.run(["bash", "-c", ". \"$1\" && f", "_", os.environ.get("PLACE_FILE") or PLACE_TEXT])'
    export PLACE_FILE="${TOOL}/lib/place.py"
    refused_forms 'subprocess.run([sys.executable, os.environ["PLACE_FILE"]])' \
        'subprocess.run([sys.executable, os.environ.get("PLACE_FILE") or "/nowhere"])'
}

@test "subprocess runs: a call that gives its program its own environment keeps the file a place the code writes" {
    script lib/place.py 'print("placed")'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    refused_forms 'subprocess.run([sys.executable, PLACE_TEXT], env=os.environ)' \
        'subprocess.run(["bash", "-c", ". \"$1\"", "_", PLACE_TEXT], env={})'
}

@test "subprocess runs: a command that sets any variable, or may, keeps the file a place the code writes" {
    script lib/place.py 'print("placed")'
    printf '%s\n' 'export PLACE_FILE=/etc/hosts' > "${H}/env.sh"
    printf '%s\n' 'PLACE_FILE=/etc/hosts' > "${H}/env.txt"
    starts 'subprocess.run([sys.executable, PLACE_TEXT])'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    bash_call "python3 run.py"; passed
    local command
    for command in 'HOME=/tmp/alt python3 run.py' 'PATH=/tmp/evil:$PATH python3 run.py' 'OTHER=1 python3 run.py' \
                   'export HOME=/tmp/alt; python3 run.py' 'export PATH=/tmp/evil:$PATH && python3 run.py' \
                   'env HOME=/tmp/alt python3 run.py' 'env PATH=/tmp/evil python3 run.py' \
                   ': "${K:=/tmp/evil}"; export K; python3 run.py' 'read K <<< /tmp/evil; export K; python3 run.py' \
                   'printf -v K %s /tmp/evil; export K; python3 run.py' 'for K in /tmp/evil; do export K; python3 run.py; done' \
                   ". ${H}/env.sh; python3 run.py" "source ${H}/env.sh; python3 run.py" \
                   "set -a; . ${H}/env.txt; python3 run.py" 'export $(cat '"${H}"'/env.txt); python3 run.py' \
                   'env $(cat '"${H}"'/env.txt) python3 run.py' "BASH_ENV=${H}/env.sh bash -c 'python3 run.py'" \
                   "eval 'HOME=/tmp/alt'; python3 run.py" "bash -c 'HOME=/tmp/alt python3 run.py'" \
                   "bash -c '. ${H}/env.sh; python3 run.py'" 'env -i python3 run.py' 'unset PATH; python3 run.py'; do
        bash_call "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
        says "place.py" || { echo "not the file the call is handed: ${command}"; return 1; }
    done
}

@test "subprocess runs: a script file that sets a variable that decides the program keeps the file a place" {
    script lib/place.py 'print("placed")'
    starts 'subprocess.run([sys.executable, PLACE_TEXT])'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    printf '%s\n' 'ROOT=/x' 'for f in a b; do echo "${f}"; done' 'read -r line < /dev/null' 'python3 run.py' > "${TOOL}/ok.sh"
    bash_call "bash ok.sh"; passed
    printf '%s\n' 'export HOME=/tmp/alt' 'python3 run.py' > "${TOOL}/home.sh"
    bash_call "bash home.sh"; denied
    printf '%s\n' 'PATH=/tmp/evil:$PATH' 'python3 run.py' > "${TOOL}/path.sh"
    bash_call "bash path.sh"; denied
    printf '%s\n' 'unset HOME' 'python3 run.py' > "${TOOL}/unset.sh"
    bash_call "bash unset.sh"; denied
    printf '%s\n' 'export BASH_ENV=/tmp/rc' 'python3 run.py' > "${TOOL}/rc.sh"
    bash_call "bash rc.sh"; denied
}

# shell_call <program> <flag> <code> — a script that runs `<program> <flag> <code> _ <file>` with a call of its own.
shell_call() {
    make_public
    script run.py "$(python3 -c 'import json, sys
print("import subprocess\nsubprocess.run(" + json.dumps(sys.argv[1:4] + ["_", sys.argv[4]]) + ")")' \
        "$1" "$2" "$3" "${TOOL}/lib/place.py")"
}

# shell_codes_refused <code>... — each is the code of `bash -c`, handed the file as `$1`: the file stays a place.
shell_codes_refused() {
    local code
    for code in "$@"; do
        shell_call bash -c "${code}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${code}"; return 1; }
        says "place.py" || { echo "not the file the call is handed: ${code}"; return 1; }
    done
}

@test "subprocess runs: a shell's code that reads the word another way than sourcing it as the first word writes it" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    shell_codes_refused '. "$1"; for f; do echo x >> "$f"; done' '. "$1"; echo x >> "$_"' '. "${BASH_ARGV[0]}"' \
        '. "$argv[1]"' '. "${argv[-1]}"' "e''val \"\$1\"" 'ev\al "$1"' '. $1' '. "$2"' '. "${1}"' 'source "$1"' '. "$0"'
}

@test "subprocess runs: a shell's code that does more than source the word writes it" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    shell_codes_refused '. "$1"; f' '. "$1" ; f' '. "$1"
f' 'echo ". \"$1\""' 'f() { . "$1"; }' 'echo x; . "$1"' '{ . "$1"; }' '( . "$1" )' '. "$1" | f' \
        '. "$1" && f "$1"' '. "$1" && f; g' ". \"\$1\" && 'f'"
}

@test "subprocess runs: a shell given another flag than -c, or a program that is no bare shell name, writes the word" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local flag
    for flag in -xc -lc -ic -sc -ec -ce -cx; do
        shell_call bash "${flag}" '. "$1" && f'
        bash_call "python3 run.py"
        denied || { echo "not refused: ${flag}"; return 1; }
    done
    local program
    for program in /bin/bash /usr/bin/env ./sh; do
        shell_call "${program}" -c '. "$1" && f'
        bash_call "python3 run.py"
        denied || { echo "not refused: ${program}"; return 1; }
    done
    for program in bash sh zsh; do
        shell_call "${program}" -c '. "$1" && f'
        bash_call "python3 run.py"
        passed || { echo "refused: ${program}"; return 1; }
    done
}

@test "subprocess runs: a file larger than the guard reads is a place the code writes" {
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local size
    for size in 100 70000; do
        script lib/place.py "$(python3 -c "print('# ' + 'x' * ${size}); print('print(1)')")"
        starts 'subprocess.run([sys.executable, PLACE_TEXT])'
        bash_call "python3 run.py"
        if [ "${size}" -lt 1000 ]; then passed; else denied; fi
    done
}
