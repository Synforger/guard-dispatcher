#!/usr/bin/env bats
# agent-hooks/claude-code/code_writes/python.py (read through area-guard.py) — what the guard takes a
# file of Python to write: a name followed to the values it was given however long the chain runs,
# the words the command hands the file read as the code takes them, and the ordinary shapes of code
# (a dataclass, a function handed on, a date's `replace`) that write nothing.
#
# A throwaway HOME holds a company folder, the tickets folder outside every area, a transcript the
# guard keeps, and the tool repository the session works in.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
TRANSCRIPT_REASON="an order for a send is judged from it"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    PLACE="${H}/platform/state/claude-pwa-client/tickets"
    TRANSCRIPT="${H}/.claude/projects/-w/abc.jsonl"
    mkdir -p "${H}/org/clients/acme/received" "${TOOL}/scripts" "${PLACE}" "${GUARD_CONFIG_DIR}" \
        "$(dirname "${TRANSCRIPT}")"
    : > "${TRANSCRIPT}"
    git init -q "${TOOL}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    export AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CORPUS_MAX_AGE=0
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    printf '%s\n' 'company ~/org' 'client  ~/org/clients/acme' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
}

bash_call() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${TOOL}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
says() { [[ "${output}" == *"$1"* ]] || { echo "${output}"; return 1; }; }

# script <path> <text> — write a file of code (the path relative to the tool repository).
script() { mkdir -p "$(dirname "${TOOL}/$1")"; printf '%s\n' "$2" > "${TOOL}/$1"; }

# --- a name given a value many times -----------------------------------------------------------------

# many_values <a value for the 500th> — a file of code that gives one name 1000 values, each of them
# the name itself with a piece put on (`path = path + "a"`), and writes through the name. Each value
# names the name, so the values were read one inside the other, as deep as the file is long.
many_values() {
    local value i
    {
        printf 'path = "out"\n'
        for i in $(seq 1 1000); do
            value='path + "a"'
            [ "${i}" -eq 500 ] && [ -n "${1:-}" ] && value="\"$1\""
            printf 'path = %s\n' "${value}"
        done
        printf 'open(path, "w").write("x")\n'
    } > "${TOOL}/many.py"
}

@test "python reader: a file that gives one name 1000 values is read whole" {
    many_values "${TRANSCRIPT}"
    bash_call "python3 many.py"; denied
}

# --- a long chain of names, and a long sum -------------------------------------------------------------

# name_chain <what the first name is given> — a file of code that gives 1500 names one after the
# other (`a1 = a0`, `a2 = a1`, ...) and writes through the last. Each name stands for the one before,
# so the names were followed one inside the other, as deep as the chain is long.
name_chain() {
    local i
    {
        printf 'a0 = %s\n' "$1"
        for i in $(seq 1 1500); do
            printf 'a%d = a%d\n' "${i}" "$((i - 1))"
        done
        printf 'open(a1500, "w").write("x")\n'
    } > "${TOOL}/chain.py"
}

# long_sum <the last piece> — a file of code that puts 500 strings together with `+` and writes
# through the result. The sum nests to the left, one level per piece.
long_sum() {
    local i
    {
        printf 'path = "out"'
        for i in $(seq 1 500); do
            printf ' + "a"'
        done
        printf ' + %s\nopen(path, "w").write("x")\n' "$1"
    } > "${TOOL}/sum.py"
}

# long_path <the last piece> — a file of code that joins a path with 500 `/` and writes through it.
long_path() {
    local i
    {
        printf 'from pathlib import Path\npath = Path("out")'
        for i in $(seq 1 500); do
            printf ' / "a"'
        done
        printf ' / %s\nopen(path, "w").write("x")\n' "$1"
    } > "${TOOL}/path.py"
}

@test "python reader: a chain of 1500 names is followed to what the first is given" {
    name_chain "\"${TRANSCRIPT}\""
    bash_call "python3 chain.py"; denied
}

@test "python reader: a sum of 500 strings is read whole" {
    long_sum "\"${TRANSCRIPT}\""
    bash_call "python3 sum.py"; denied
}

@test "python reader: a path joined with 500 slashes is read whole" {
    long_path "\"${TRANSCRIPT}\""
    bash_call "python3 path.py"; denied
}

# --- the words a file is handed: what is written is the word the code writes through ---------------

# A script that reads the record of a conversation it is handed and writes another word it is handed:
# the record is read, so the folder the guard keeps it in is not written.
@test "python reader: a script that only reads the record it is handed and writes another word passes, however it takes the words" {
    script unpack.py 'import sys
from pathlib import Path
_, rec, mark, kind, head, out = sys.argv
Path(out).write_text(Path(head).read_text() + Path(rec).read_text())'
    script opened.py 'import sys
_, rec, mark, kind, head, out = sys.argv
with open(out, "w") as f:
    f.write(open(rec).read())'
    script imported.py 'from sys import argv
_, rec, mark, kind, head, out = argv
open(out, "w").write(open(rec).read())'
    script sliced.py 'import sys
rec, mark, kind, head, out = sys.argv[1:]
open(out, "w").write(open(rec).read())'
    script listed.py 'import sys
[_, rec, mark, kind, head, out] = sys.argv
open(out, "w").write(open(rec).read())'
    script last.py 'import sys
*_, out = sys.argv
open(out, "w").write(open(sys.argv[1]).read())'
    script parsed.py 'import argparse
from pathlib import Path
parser = argparse.ArgumentParser(description="copy a message")
parser.add_argument("rec")
parser.add_argument("mark")
parser.add_argument("kind", choices=["messages", "tools"])
parser.add_argument("head", type=Path)
parser.add_argument("out", type=Path)
args = parser.parse_args()
args.out.write_text(args.head.read_text() + open(args.rec).read())'
    script options.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("-o", "--out-file", default="fallback.txt")
parser.add_argument("--verbose", action="store_true")
args = parser.parse_args()
open(args.out_file, "w").write(open(args.rec).read())'
    script dict.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("--out")
args = parser.parse_args()
open(vars(args)["out"], "w").write(open(args.rec).read())'
    local command
    for command in "python3 unpack.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 opened.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 imported.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 sliced.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 listed.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 last.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 parsed.py ${TRANSCRIPT} mark messages head.md out.md" \
                   "python3 options.py ${TRANSCRIPT} --verbose -o out.md" \
                   "python3 options.py ${TRANSCRIPT} --out-file=out.md" \
                   "python3 options.py ${TRANSCRIPT}" \
                   "python3 dict.py ${TRANSCRIPT} --out out.md" \
                   "python3 dict.py --out out.md ${TRANSCRIPT}"; do
        bash_call "${command}"
        passed || { echo "refused: ${command}"; echo "${output}"; return 1; }
    done
}

@test "python reader: a script that writes the word that is the record is refused, however it takes the words" {
    script unpack.py 'import sys
from pathlib import Path
_, mark, kind, head, out = sys.argv
Path(out).write_text(Path(head).read_text())'
    script folder.py 'import sys
from pathlib import Path
_, rec, folder = sys.argv
(Path(folder) / "abc.jsonl").write_text("x")'
    script twice.py 'import sys
_, rec, out = sys.argv
_, rec, out = sys.argv[0], sys.argv[2], sys.argv[1]
open(out, "w").write("x")'
    script parsed.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("out")
args = parser.parse_args()
open(args.out, "w").write("x")'
    script options.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("--out")
args = parser.parse_args()
open(args.out, "w").write("x")'
    script dict.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--out")
args = parser.parse_args()
open(vars(args)["out"], "w").write("x")'
    script default.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--out", default="out.md")
args = parser.parse_args()
open(args.out, "w").write("x")'
    local command
    for command in "python3 unpack.py mark messages head.md ${TRANSCRIPT}" \
                   "python3 folder.py x $(dirname "${TRANSCRIPT}")" \
                   "python3 twice.py ${TRANSCRIPT} out.md" \
                   "python3 parsed.py x.md ${TRANSCRIPT}" \
                   "python3 options.py rec.jsonl --out ${TRANSCRIPT}" \
                   "python3 options.py rec.jsonl --out=${TRANSCRIPT}" \
                   "python3 dict.py --out ${TRANSCRIPT}" \
                   "python3 default.py --out ${TRANSCRIPT}"; do
        bash_call "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}

@test "python reader: a script that takes the words in a way the reading cannot follow writes every word" {
    script star.py 'import sys
_, *rest = sys.argv
open(rest[0], "w").write("x")'
    script known.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("out")
args, other = parser.parse_known_args()
open(args.out, "w").write("x")'
    script passed_on.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("out")
def write(ns):
    open(ns.out, "w").write("x")
write(parser.parse_args())'
    script named.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("out")
args = parser.parse_args()
open(getattr(args, "out"), "w").write("x")'
    script subs.py 'import argparse
parser = argparse.ArgumentParser()
sub = parser.add_subparsers()
sub.add_parser("run").add_argument("out")
args = parser.parse_args()
open(args.out, "w").write("x")'
    script moved.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
parser.add_argument("out")
args = parser.parse_args()
args.out = args.rec
open(args.out, "w").write("x")'
    script maybe.py 'import argparse
parser = argparse.ArgumentParser()
parser.add_argument("rec")
if len(__import__("sys").argv) > 5:
    parser.add_argument("out")
args = parser.parse_args()
open(args.rec, "w").write("x")'
    local command
    for command in "python3 star.py out.md ${TRANSCRIPT}" "python3 known.py out.md ${TRANSCRIPT}" \
                   "python3 passed_on.py ${TRANSCRIPT} out.md" "python3 named.py ${TRANSCRIPT} out.md" \
                   "python3 subs.py run out.md ${TRANSCRIPT}" "python3 moved.py ${TRANSCRIPT} out.md" \
                   "python3 maybe.py ${TRANSCRIPT}"; do
        bash_call "${command}"
        denied || { echo "not refused: ${command}"; return 1; }
    done
}
