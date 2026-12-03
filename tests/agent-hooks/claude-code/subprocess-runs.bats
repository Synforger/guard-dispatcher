#!/usr/bin/env bats
# agent-hooks/claude-code/code_writes/script_runs.py (through area-guard.py) — a `subprocess` call handed the
# words of one program as a list written out in the call may run a file as code instead of writing it: an
# interpreter and the file it runs, a shell's code that sources the words after it. Such a file is read as the
# code it holds and left out of the places the code writes only when the readers can read it; the classes an
# `except` clause names are caught, not handed on.
#
# A throwaway HOME holds a company folder with a client inside it, and a public tool repository the session
# works in: a session that has read inside the client cannot write the repository.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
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

# starts <code> — a script of the tool repository that starts programs with `subprocess`; PLACE is a
# file of the repository, put together from the home folder and written out in full. The repository
# is public, so a session that has read inside the client cannot write it.
starts() {
    git -C "${TOOL}" remote remove origin 2>/dev/null || true
    git -C "${TOOL}" remote add origin git@github.com:me/public-tool.git
    seed_visibility me/public-tool public
    script run.py "import os, subprocess, sys
from pathlib import Path
PLACE = Path.home() / \"repos/tool/lib/place.py\"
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
                 'subprocess.Popen((sys.executable, str(Path.home() / "repos/tool/lib/place.py")))' \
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

@test "subprocess runs: a shell's code that only sources the words after it writes none of them" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local body
    for body in 'subprocess.run(["bash", "-c", ". \"$1\" && f", "_", PLACE_TEXT])' \
                'subprocess.run(["bash", "-c", "source \"$1\"; f", "_", str(PLACE)], check=True)' \
                'subprocess.run(["sh", "-ec", "cd /; . \"${1}\"", "_", PLACE_TEXT])'; do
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
                'subprocess.run(["bash", "-c", "source \"$1\"; f", "_", str(PLACE)], check=True)' \
                'subprocess.run(["sh", "-ec", "cd /; . \"${2}\"", "_", "x", PLACE_TEXT])' \
                'subprocess.run(["bash", "-c", ". \"$0\"", PLACE_TEXT])' \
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
                'subprocess.run([sys.executable, str(Path.home() / "repos/tool/lib/missing.sh")])' \
                'os.environ["PLACE_FILE"] = "/etc/hosts"
subprocess.run(["bash", "-c", ". \"$1\"", "_", os.environ.get("PLACE_FILE", PLACE_TEXT)])'; do
        starts "${body}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${body}"; return 1; }
    done
}

# sourced <value> — a script that sources the file its variable names, the value being its default.
sourced() { starts "subprocess.run([\"bash\", \"-c\", \". \\\"\$1\\\" && f\", \"_\", ${1}])"; }

@test "subprocess runs: a file named by a variable with a default is the file the guard's own environment gives" {
    mkdir -p "${H}/scratch"
    printf '%s\n' 'echo placed' > "${H}/scratch/other.sh"
    printf '%s\n' "echo x > ${TOOL}/lib/out.txt" > "${H}/scratch/writes.sh"
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local forms=('str(Path(os.environ.get("PLACE_FILE") or PLACE_TEXT))' 'os.environ.get("PLACE_FILE", PLACE_TEXT)'
                 'os.getenv("PLACE_FILE", PLACE_TEXT)' 'str(Path(os.getenv("PLACE_FILE") or Path.home() / "repos/tool/lib/place.py"))'
                 'Path(os.environ.get("PLACE_FILE", PLACE_TEXT))' 'os.environ.get("NOT_SET") or os.getenv("PLACE_FILE") or PLACE_TEXT')
    local form
    # not set: the default is read, and what it holds decides
    for form in "${forms[@]}"; do
        sourced "${form}"
        bash_call "python3 run.py"
        passed || { echo "refused: ${form}"; echo "${output}"; return 1; }
    done
    script lib/place.py "echo x > ${TOOL}/lib/out.txt"
    for form in "${forms[@]}"; do
        sourced "${form}"
        bash_call "python3 run.py"
        denied || { echo "not refused: ${form}"; return 1; }
        says "out.txt" || { echo "not the file the default holds: ${form}"; return 1; }
    done
    # set in the guard's environment: that file is read, not the default
    export PLACE_FILE="${H}/scratch/writes.sh"
    script lib/place.py 'echo placed'
    for form in "${forms[@]}"; do
        sourced "${form}"
        bash_call "python3 run.py"
        denied || { echo "not refused with the variable set: ${form}"; return 1; }
        says "out.txt" || { echo "not the file the variable names: ${form}"; return 1; }
    done
    export PLACE_FILE="${H}/scratch/other.sh"
    script lib/place.py "echo x > ${TOOL}/lib/out.txt"
    sourced 'os.environ["PLACE_FILE"]'
    bash_call "python3 run.py"; passed
    sourced 'os.environ["NOT_SET"]'
    bash_call "python3 run.py"; passed
}

@test "subprocess runs: a file named by a variable the command line or the code sets stays a place the code writes" {
    script lib/place.py 'echo placed'
    bash_call "cat ~/org/clients/acme/received/memo.md"; passed
    local form="str(Path(os.environ.get(\"PLACE_FILE\") or PLACE_TEXT))"
    sourced "${form}"
    local command
    for command in "PLACE_FILE=/etc/hosts python3 run.py" "export PLACE_FILE=/etc/hosts; python3 run.py" \
                   "env PLACE_FILE=/etc/hosts python3 run.py" "env -u PLACE_FILE python3 run.py" \
                   "unset PLACE_FILE; python3 run.py" "env -i python3 run.py" \
                   "bash -c 'PLACE_FILE=/etc/hosts python3 run.py'" "cd ${TOOL} && PLACE_FILE=x python3 run.py"; do
        bash_call "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
        says "place.py" || { echo "not the default the code names: ${command}"; return 1; }
    done
    bash_call "OTHER=1 python3 run.py"; passed
    sourced 'str(Path(os.environ.get("PLACE_FILE") or PLACE_TEXT))'
    starts 'os.environ["PLACE_FILE"] = "/etc/hosts"
subprocess.run(["bash", "-c", ". \"$1\"", "_", str(Path(os.environ.get("PLACE_FILE") or PLACE_TEXT))])'
    bash_call "python3 run.py"; denied
}
