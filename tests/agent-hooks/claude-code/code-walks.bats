#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — a folder the Python code of a command walks under is read as
# every file under it, as a folder a recursive grep is given is: the roots of the areas inside it,
# and the conversation records inside it.
#
# A throwaway HOME holds a client's folder deep under a company's tree, the record of a session that
# read the client, and the folder of a session that works in no area.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
RECORD_ID="0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENTS="${H}/org/agents"
    CASE="${AGENTS}/team/projects/acme"
    WORK="${H}/work"
    mkdir -p "${CASE}/received" "${WORK}/src/deep" "${H}/.claude/projects/-work" "${H}/out"
    printf 'client value 12.3456\n' > "${CASE}/received/memo.md"
    printf 'own notes\n' > "${WORK}/src/deep/notes.md"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'client ~/org/agents/team/projects/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"

    printf '{"type": "user", "message": {"content": "notes of the session"}}\n' \
        > "${H}/.claude/projects/-work/${RECORD_ID}.jsonl"
    printf '{"areas": ["client"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/${RECORD_ID}.json"

    # The session under test works in a folder of no area: it reads inside none.
    export GUARD_WORK_FOLDER="${WORK}"
}

# bash_in <command> [cwd] [session] — run the hook on one Bash call.
bash_in() {
    local event
    event="$(jq -n --arg command "$1" --arg cwd "${2:-${WORK}}" --arg session "${3:-s1}" \
        '{session_id: $session, tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"
}

# script <name> — write the script read from stdin into the work folder.
script() { cat > "${WORK}/$1"; }

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
# refused — the call is denied because it reads inside the client.
refused() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] \
        && [[ "${output}" == *"this call reads inside client"* ]] || { echo "not refused: ${output}"; return 1; }
}

# --- the shapes of a walk ----------------------------------------------------

@test "code walks: os.walk over the config folder reads the records under it" {
    script s.py <<'PY'
import os
from pathlib import Path
for top, _, names in os.walk(Path.home() / ".claude"):
    for name in names:
        print(open(os.path.join(top, name)).read())
PY
    bash_in "python3 s.py"; refused
    [[ "${output}" == *"a conversation record holds what its session read inside"* ]]
}

@test "code walks: os.walk over a folder that holds an area reads inside the area" {
    script s.py <<'PY'
import os
from pathlib import Path
for top, _, names in os.walk(Path.home() / "org" / "agents"):
    for name in names:
        print(open(os.path.join(top, name)).read())
PY
    bash_in "python3 s.py"; refused
}

@test "code walks: rglob on a chain from home reads the records under it" {
    script s.py <<'PY'
from pathlib import Path
for record in (Path.home() / ".claude").rglob("*.jsonl"):
    print(record.read_text())
PY
    bash_in "python3 s.py"; refused
}

@test "code walks: a glob pattern on the home names the records it matches" {
    script s.py <<'PY'
from pathlib import Path
for record in Path.home().glob(".claude*/projects/*/*.jsonl"):
    print(record.read_text())
PY
    bash_in "python3 s.py"; refused
}

@test "code walks: a folder handed to a script that walks it is read under" {
    script s.py <<'PY'
import os
import sys
for top, _, names in os.walk(sys.argv[1]):
    for name in names:
        print(open(os.path.join(top, name)).read())
PY
    bash_in "python3 s.py ${H}/.claude"; refused
    bash_in "python3 s.py ${AGENTS}"; refused
    bash_in "python3 s.py ~/org/agents"; refused
    bash_in "python3 s.py --root=${AGENTS}"; refused
    bash_in "python3 ${WORK}/s.py org/agents" "${H}"; refused
    bash_in "cd ${H}/org && python3 ${WORK}/s.py agents"; refused
    bash_in "cd ${AGENTS} && python3 ${WORK}/s.py ."; refused
}

@test "code walks: a folder handed to a script that rglobs it is read under" {
    script s.py <<'PY'
import sys
from pathlib import Path
for record in Path(sys.argv[1]).rglob("*.jsonl"):
    print(record.read_text())
PY
    bash_in "python3 s.py ~/.claude/projects"; refused
}

@test "code walks: the compared glob of the records is refused as before" {
    script s.py <<'PY'
import glob
import os
from pathlib import Path
for record in glob.glob(os.path.join(Path.home(), ".claude", "projects", "*", "*.jsonl")):
    print(open(record).read())
PY
    bash_in "python3 s.py"; refused
}

@test "code walks: a listing of names alone reads nothing" {
    script s.py <<'PY'
import os
print(os.listdir(os.path.expanduser("~/.claude/projects")))
PY
    bash_in "python3 s.py"; passed
    script t.py <<'PY'
import os
import sys
from pathlib import Path
print(os.listdir(sys.argv[1]), sorted(Path(sys.argv[1]).iterdir()))
PY
    bash_in "python3 t.py ${AGENTS}"; passed
}

# --- every way code is handed to Python --------------------------------------

@test "code walks: code written into the command is read the same way" {
    local walk='import os
for top, _, names in os.walk(os.path.expanduser("~/org/agents")):
    print([open(os.path.join(top, n)).read() for n in names])'
    bash_in "python3 -c '${walk}'"; refused
    bash_in "python3 -Ic '${walk}'"; refused
    bash_in "uv run python3 -c '${walk}'"; refused
    bash_in "bash -c \"python3 -c 'import os; list(os.walk(\\\"${AGENTS}\\\"))'\""; refused
    bash_in "python3 <<'PY'
${walk}
PY"; refused
    bash_in "python3 - ${AGENTS} <<'PY'
import os, sys
list(os.walk(sys.argv[1]))
PY"; refused
    bash_in "python3 -c 'import os, sys; list(os.walk(sys.argv[1]))' ${AGENTS}"; refused
    bash_in "python3 <<< 'import os; list(os.walk(\"${AGENTS}\"))'"; refused
}

@test "code walks: a script that reaches Python another way is read the same way" {
    script s.py <<'PY'
#!/usr/bin/env python3
import sys
from os import walk as descend
list(descend(sys.argv[1]))
PY
    chmod +x "${WORK}/s.py"
    bash_in "./s.py ${AGENTS}"; refused
    bash_in "python3 - ${AGENTS} < s.py"; refused
    bash_in "cat s.py | python3 - ${AGENTS}"; refused
    printf 'python3 s.py %s\n' "${AGENTS}" > "${WORK}/run.sh"
    bash_in "bash run.sh"; refused
}

@test "code walks: every call that descends reads under the folder, whatever it does with what it finds" {
    local line
    for line in "list(os.fwalk(A))" "list(Path(A).walk())" "list(Path(A).rglob('*'))" \
                "shutil.copytree(A, 'copy')" "shutil.make_archive('all', 'zip', A)" \
                "glob.glob(A + '/**', recursive=True)" "glob.glob(os.path.join(A, '**'))" \
                "list(glob.iglob('*', root_dir=A, recursive=True))"; do
        printf 'import glob, os, shutil\nfrom pathlib import Path\nA = "%s"\n%s\n' "${AGENTS}" "${line}" > "${WORK}/s.py"
        bash_in "python3 s.py"
        refused || { echo "not counted: ${line}"; return 1; }
    done
    bash_in "python3 -c 'import shutil; shutil.copytree(\"${AGENTS}\", \"${H}/out/copy\")'"; refused
}

@test "code walks: a listing of one level reads under the folder when the code reads what files hold" {
    local line
    for line in "[open(n) for n in os.listdir(A)]" "[e for e in os.scandir(A) if io.open(e.path)]" \
                "[p.read_text() for p in Path(A).iterdir()]" "[p.read_bytes() for p in Path(A).glob('team/projects/*')]" \
                "[shutil.copy2(p, '.') for p in glob.glob(A + '/*')]" "[p.open() for p in Path(A).iterdir()]"; do
        printf 'import glob, io, os, shutil\nfrom pathlib import Path\nA = "%s"\n%s\n' "${AGENTS}" "${line}" > "${WORK}/s.py"
        bash_in "python3 s.py"
        refused || { echo "not counted: ${line}"; return 1; }
    done
}

@test "code walks: code that does not parse is read by its words" {
    bash_in "python3 -c 'import os; list(os.walk(\"${AGENTS}\")) ='"; refused
}

# --- the folders the walking calls are pointed at ---------------------------

# walks <line> ... — write s.py: the imports, A (the folder that holds the area, written from home),
# then the lines.
walks() {
    { printf 'import glob, os, shutil, sys\nfrom pathlib import Path\n'; printf '%s\n' "$@"; } > "${WORK}/s.py"
}

@test "code walks: a walk of the home folder itself reads under it" {
    local line
    for line in 'list(os.walk(Path.home()))' 'list(os.walk(os.path.expanduser("~")))' \
                'list(Path.home().rglob("*"))' 'h = os.environ["HOME"]; list(os.walk(h))'; do
        walks "${line}"
        bash_in "python3 s.py"; refused || { echo "not counted: ${line}"; return 1; }
    done
}

@test "code walks: a relative folder the code walks is read from where the command stands" {
    walks 'list(os.walk("org"))'
    bash_in "python3 ${WORK}/s.py" "${H}"; refused
    bash_in "cd ${H} && python3 ${WORK}/s.py"; refused
    bash_in "python3 s.py"; passed
}

@test "code walks: the folder a call is pointed at is put together from what the code holds" {
    # `a` holds a name of the way to the area: no line names the way there in one piece, so only the
    # folder put together reaches it.
    local line
    for line in 'list(os.walk(Path.home() / a))' \
                'list(os.walk(os.path.join(os.path.expanduser("~"), a, "agents")))' \
                'list(Path.home().joinpath(a, "agents").rglob("*"))' \
                'list(os.walk(os.environ.get("X") or Path.home() / a))' \
                'list(os.walk(os.environ.get("X", str(Path("~", a).expanduser()))))' \
                'for d in ["out", a]: list((Path.home() / d).rglob("*"))' \
                'ROOTS = [a]
for d in ROOTS: list(os.walk(Path.home() / d))' \
                'def scan(d): return list(os.walk(Path.home() / d))
scan(a)' \
                'def scan(d="org"): return list(os.walk(Path.home() / d))
scan()' \
                '[p.read_text() for p in Path.home().joinpath(a).glob("*/team/projects/*/received/*.md")]' \
                '[open(p) for p in glob.glob(os.path.join(os.path.expanduser("~"), a, "*", "team", "projects", "*"))]'; do
        walks 'a = "org"' "${line}"
        bash_in "python3 s.py"; refused || { echo "not counted: ${line}"; return 1; }
    done
}

@test "code walks: a folder the code only builds other paths from is not walked" {
    mkdir -p "${H}/org/state/data/outbox"
    walks 'ROOT = Path(os.environ.get("X_ROOT") or Path.home() / "org")' \
          'DATA = ROOT / "state/data"' \
          'OUTBOX = Path(os.environ.get("X_OUTBOX") or DATA / "outbox")' \
          'health = (DATA / "health.json").read_text()' \
          'for p in sorted(OUTBOX.glob("*.json")) if OUTBOX.is_dir() else []: p.read_text()'
    bash_in "python3 s.py"; passed
    walks 'base = os.path.expanduser("~/org")' 'open(os.path.join(base, "x")); list(os.walk(os.path.join(base, "state")))'
    bash_in "python3 s.py"; passed
}

@test "code walks: where a folder walked cannot be put together, every folder the code names counts" {
    local line
    for line in 'list(os.walk(Path(__file__).parent))' 'list(os.walk(sys.argv[1]))' \
                'def pick(): return "x"
list(os.walk(pick()))' \
                'walk = os.walk; list(walk("src"))' 'list(map(os.listdir, ["src"])); open("x")' \
                'os.chdir("src"); list(os.walk("deep"))' \
                'd = Path("src"); d = d / "deep"; list(d.rglob("*"))' \
                'def scan(d): return list(os.walk(d))
list(map(scan, ["src"]))' \
                'ROOTS = []; ROOTS.append("x")
for d in ROOTS: list(os.walk(d))' \
                'list(os.walk("src")); list(os.walk(input()))'; do
        walks 'NAMED = Path.home() / "org"' "${line}"
        bash_in "python3 s.py src"; refused || { echo "not counted: ${line}"; return 1; }
    done
}

@test "code walks: names given paths made of one another are given up on, not followed for ever" {
    local level lines=('NAMED = Path.home() / "org"' 'a0 = "x"')
    for level in $(seq 1 40); do
        lines+=("a${level} = a$((level - 1)) or a$((level - 1))")
    done
    walks "${lines[@]}" 'list(os.walk(a40))'
    bash_in "python3 s.py"; refused
    lines=('NAMED = Path.home() / "org"' 'a0 = ["x"]')
    for level in $(seq 1 40); do
        lines+=("a${level} = sorted(a$((level - 1)))" "a${level} = list(a$((level - 1)))")
    done
    walks "${lines[@]}" 'for d in a40: list(os.walk(d))'
    bash_in "python3 s.py"; refused
}

# --- a glob that goes down into no folder, and the folder the code runs in ---

@test "code walks: a glob that goes down into no folder reads what it matches, not what lies under its start" {
    mkdir -p "${H}/.claude-work"
    printf '{}\n' > "${H}/.claude/settings.json"
    printf '{}\n' > "${H}/.claude-work/settings.json"
    local line
    for line in '[p.read_text() for p in sorted(Path.home().glob(".claude*/settings.json"))]' \
                '[open(p) for p in glob.glob(os.path.expanduser("~/.claude*/settings.json"))]' \
                '[p for p in Path(Path.home() / "org").glob("*") if p.is_file() and p.read_text()]' \
                '[open(p) for p in glob.glob("*.txt", root_dir=str(Path.home() / "org"))]'; do
        walks "${line}"
        bash_in "python3 s.py"; passed || { echo "counted: ${line}"; return 1; }
    done
    walks 'r = ".claude"' '[p.read_text() for p in Path.home().joinpath(r).glob("projects/*/*.jsonl")]'
    bash_in "python3 s.py"; refused
    walks 'a = "org"' '[open(p) for p in glob.glob("*/team/projects/*", root_dir=str(Path.home() / a))]'
    bash_in "python3 s.py"; refused
}

@test "code walks: a folder a glob matches, which the code lists through a name it is not told, is read under" {
    local plain="${H}/.claude/projects/-plain"
    mkdir -p "${plain}"
    printf '{"type": "user", "message": {"content": "plain notes"}}\n' > "${plain}/2b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d.jsonl"
    walks 'RECORDS = ".claude*/projects/-work"' \
          '[p.read_text() for d in Path.home().glob(RECORDS) for p in d.glob("*.jsonl")]'
    bash_in "python3 s.py"; refused
    [[ "${output}" == *"a conversation record holds what its session read inside"* ]]
    walks 'RECORDS = ".claude*/projects/-plain"' \
          '[p.read_text() for d in Path.home().glob(RECORDS) for p in d.glob("*.jsonl")]'
    bash_in "python3 s.py"; passed
}

@test "code walks: a glob that goes down, or looks for what the code does not tell, reads under its start" {
    local line
    for line in 'p = "**/nothing"; [x.read_text() for x in Path(A).glob(p)]' \
                'p = "**"; [open(x) for x in glob.glob(os.path.join(A, p))]' \
                'list(glob.glob(os.path.join(A, "n*"), recursive=True))' \
                '[x.read_text() for x in Path(A).glob(sys.argv[1])]'; do
        walks 'A = Path.home() / "org"' "${line}"
        bash_in "python3 s.py nothing"; refused || { echo "not counted: ${line}"; return 1; }
    done
}

@test "code walks: the folder the code runs in, walked by itself, is read under" {
    # Run from the home folder, which holds the area. (A committed script of an agent's tools is
    # left out: agent-tooling.bats.)
    local line
    for line in 'list(os.walk("."))' 'list(os.walk("./"))' 'list(Path(".").rglob("*"))' 'list(Path().rglob("*"))' \
                'list(Path.cwd().rglob("*"))' 'list(os.walk(os.getcwd()))' 'list(os.walk(os.path.abspath(".")))' \
                '[open(n) for n in os.listdir()]' 'list(glob.glob("**", recursive=True))' \
                '[p.read_text() for p in Path(".").glob("**/journal/*.md")]'; do
        walks "${line}"
        bash_in "python3 ${WORK}/s.py" "${H}"; refused || { echo "not counted: ${line}"; return 1; }
        bash_in "python3 s.py"; passed || { echo "counted where no area is: ${line}"; return 1; }
    done
    # A folder below it, a folder moved to, and the folder handed to the code as a word count too.
    walks 'list(os.walk("./org"))'
    bash_in "python3 ${WORK}/s.py" "${H}"; refused
    walks 'NAMED = Path.home() / "org"' 'os.chdir(NAMED); list(os.walk("."))'
    bash_in "python3 ${WORK}/s.py" "${H}"; refused
    walks 'list(os.walk(sys.argv[1]))'
    bash_in "python3 ${WORK}/s.py ." "${H}"; refused
}

# --- going down one level at a time, and the calls that open a document -------

@test "code walks: a listing pointed at what a listing gave walks, whatever the code does with it" {
    local line
    for line in '[openpyxl.load_workbook(f) for d in Path(A).iterdir() for s in d.iterdir() for f in s.iterdir()]' \
                'for d in Path(A).iterdir(): print([p.name for p in d.iterdir()])' \
                'for d in os.listdir(A): print(os.listdir(os.path.join(A, d)))' \
                'tops = sorted(Path(A).iterdir())
for top in tops: print(list(top.glob("*")))' \
                'with os.scandir(A) as entries:
    for entry in entries: print(os.listdir(entry.path))' \
                'def look(d):
    for p in d.iterdir(): look(p)
look(Path(A))' \
                'todo = [Path(A)]
while todo:
    for p in todo.pop().iterdir(): todo.append(p)' \
                'def below(d): return list(d.iterdir())
for d in below(Path(A)): print(list(d.iterdir()))' \
                'print(list(map(os.listdir, [os.path.join(A, d) for d in os.listdir(A)])))' \
                'for d in glob.glob(A + "/*"): print(glob.glob(d + "/*"))'; do
        walks 'A = str(Path.home() / "org")' "${line}"
        bash_in "python3 s.py"; refused || { echo "not counted: ${line}"; return 1; }
    done
    bash_in "python3 -c \"from pathlib import Path; [openpyxl.load_workbook(f) for d in Path('org').iterdir() for s in d.iterdir() for f in s.iterdir()]\"" "${H}"
    refused
}

@test "code walks: names listed one level at a time, from folders the code names, walk nothing" {
    local line
    for line in 'print([p.name for p in Path(A).iterdir()])' \
                'print(os.listdir(A), os.listdir(os.path.join(A, "agents")))' \
                'names = os.listdir(A)
print(sorted(names), [n.upper() for n in names])' \
                'for d in ["x", "y"]: print(glob.glob(os.path.join(A, d, "*")))'; do
        walks 'A = str(Path.home() / "org")' "${line}"
        bash_in "python3 s.py"; passed || { echo "counted: ${line}"; return 1; }
    done
    bash_in "python3 -c \"from pathlib import Path; print([p.name for p in Path('org').iterdir()])\"" "${H}"; passed
}

@test "code walks: a listing of one level walks when the code opens documents or starts a program" {
    local line
    for line in 'import openpyxl
[openpyxl.load_workbook(p) for p in Path(A).iterdir()]' \
                'from openpyxl import load_workbook
[load_workbook(p) for p in Path(A).iterdir()]' \
                'from pptx import Presentation
[Presentation(p) for p in Path(A).iterdir()]' \
                'import docx
[docx.Document(p) for p in Path(A).iterdir()]' \
                'import pandas as pd
[pd.read_excel(p) for p in Path(A).iterdir()]' \
                'import sqlite3
[sqlite3.connect(p) for p in Path(A).iterdir()]' \
                'import json
[json.load(p) for p in Path(A).iterdir()]' \
                'import csv
[csv.reader(p) for p in Path(A).iterdir()]' \
                'from csv import DictReader
[DictReader(p) for p in Path(A).iterdir()]' \
                'from PIL import Image
[Image.open(p) for p in Path(A).iterdir()]' \
                'import fitz
[fitz.open(p) for p in Path(A).iterdir()]' \
                'import pdfplumber
[pdfplumber.open(p) for p in Path(A).iterdir()]' \
                'from pypdf import PdfReader
[PdfReader(p) for p in Path(A).iterdir()]' \
                'import zipfile
[zipfile.ZipFile(p) for p in Path(A).iterdir()]' \
                'import tarfile
[tarfile.open(p) for p in Path(A).iterdir()]' \
                '[shutil.copyfile(p, "x") for p in Path(A).iterdir()]' \
                'import subprocess
[subprocess.run(["cat", p]) for p in Path(A).iterdir()]' \
                'import subprocess
subprocess.check_output(["cat", *Path(A).iterdir()])' \
                '[os.system(f"cat {p}") for p in Path(A).iterdir()]'; do
        walks 'A = Path.home() / "org"' "${line}"
        bash_in "python3 s.py"; refused || { echo "not counted: ${line}"; return 1; }
    done
}

# --- a glob that matches more than is looked at ------------------------------

@test "code walks: a glob of the records that matches more than is looked at reads under its start" {
    local many="${H}/.claude/projects/-many" number id last
    mkdir -p "${many}"
    for number in $(seq 100 199); do
        printf '{}\n' > "${many}/1b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3${number}.jsonl"
    done
    rm "${H}/.claude/projects/-work/${RECORD_ID}.jsonl"
    # The one marked record is the last the pattern matches: past the first the guard looks at.
    last="$(python3 -c 'import glob, os; print(list(glob.iglob(os.path.expanduser("~/.claude*/projects/*/*.jsonl")))[-1])')"
    id="$(basename "${last}" .jsonl)"
    printf '{"areas": ["client"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/${id}.json"
    bash_in 'cat ~/.claude*/projects/*/*.jsonl'; refused
    bash_in "head -n 1 ${many}/*.jsonl"; refused
    walks '[p.read_text() for p in Path.home().glob(".claude*/projects/*/*.jsonl")]'
    bash_in "python3 s.py"; refused
}

@test "code walks: a glob that matches more than is looked at reads the areas under its start" {
    local number
    mkdir -p "${H}/org/other" "${WORK}/many"
    for number in $(seq 100 199); do
        : > "${H}/org/other/${number}.txt"
        : > "${WORK}/many/${number}.txt"
    done
    bash_in "cat ${H}/org/*/*.txt"; refused
    bash_in "cat ${WORK}/many/*.txt"; passed
    bash_in "cat ${H}/org/other/10*.txt"; passed
    # a pattern the code puts together, so no line of it names it in one piece
    walks 'a = "org"' '[p.read_text() for p in Path.home().joinpath(a).glob("*/*.txt")]'
    bash_in "python3 s.py"; refused
    walks 'a = "many"' '[p.read_text() for p in Path(a).glob("*.txt")]'
    bash_in "python3 s.py"; passed
}

@test "code walks: an operand too long to be a file name breaks no reading of a recursive grep" {
    local long event
    long="$(printf 'x%.0s' {1..400})"
    bash_in "grep -r notes ${long} src"; passed
    bash_in "grep -r notes ${long} ${AGENTS}"; refused
    event="$(jq -n --arg path "/${long}" --arg cwd "${WORK}" \
        '{session_id: "s1", tool_name: "Grep", tool_input: {pattern: "x", path: $path}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run python3 "${HOOK}" <<< "${event}"; passed
}

# --- a string imported from a module beside the script -------------------------

PLAIN_ID="2b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d"

# beside <module> <text> — write a module beside the scripts of the work folder, and a record of a session that
# read inside no area (unmarked) in a folder of its own.
beside() {
    mkdir -p "${H}/.claude/projects/-plain"
    printf '{"type": "user", "message": {"content": "plain notes"}}\n' > "${H}/.claude/projects/-plain/${PLAIN_ID}.jsonl"
    printf '%s\n' "$2" > "${WORK}/$1.py"
}

# globs_imported [import line] — a script that globs the home by a pattern it imports, and reads what it finds.
globs_imported() {
    { printf 'from pathlib import Path\n%s\n' "${1:-from words import RECORDS}"
      printf 'print([p.read_text() for d in Path.home().glob(RECORDS) for p in d.glob("*.jsonl")])\n'; } > "${WORK}/s.py"
}

@test "code walks: a pattern imported from a module beside the script is the string the module holds" {
    beside words 'import re
RECORDS = ".claude*/projects/-plain"
OTHER = re.compile("x")'
    globs_imported; bash_in "python3 s.py"; passed
    globs_imported 'from words import RECORDS'; bash_in "python3 ${WORK}/s.py" "${H}"; passed
    globs_imported 'from words import OTHER, RECORDS as R
RECORDS = R'; bash_in "python3 s.py"; passed
    beside words 'RECORDS: str = ".claude*/projects/-plain"'
    globs_imported; bash_in "python3 s.py"; passed
}

@test "code walks: a pattern written in the script or imported from beside it that matches a marked record is refused" {
    beside words 'RECORDS = ".claude*/projects/-work"'
    globs_imported 'RECORDS = ".claude*/projects/-work"'; bash_in "python3 s.py"; refused
    globs_imported; bash_in "python3 s.py"; refused
    [[ "${output}" == *"a conversation record holds what its session read inside"* ]]
}

@test "code walks: a pattern imported from a module beside the script that matches an area is refused" {
    beside words 'RECORDS = "org/agents/team/projects/acm*"'
    globs_imported; bash_in "python3 s.py"; refused
}

@test "code walks: a name a module beside the script does not give one string is a pattern not told" {
    local text
    for text in 'import os
RECORDS = os.environ.get("RECORDS", ".claude*/projects/-plain")' \
                'BASE = "-plain"
RECORDS = f".claude*/projects/{BASE}"' \
                'RECORDS = ".claude*/projects/" + "-plain"' \
                'RECORDS = ".claude*/projects/-plain"
RECORDS = ".claude*/projects/-plain"' \
                'RECORDS = ".claude*/projects/-plain"
if True:
    RECORDS = "*"' \
                'import sys
if sys.argv:
    RECORDS = ".claude*/projects/-plain"' \
                'from places import RECORDS' \
                'RECORDS = ".claude*/projects/-plain"
from places import *' \
                'RECORDS = ".claude*/projects/-plain"
globals()["RECORDS"] = "*"' \
                'RECORDS = ".claude*/projects/-plain"
def reset():
    global RECORDS
    RECORDS = "*"' \
                'RECORDS = ".claude*/projects/-plain" if True else "*"' \
                'RECORDS = ".claude*/projects/-plain'; do
        beside words "${text}"
        globs_imported; bash_in "python3 s.py"; refused || { echo "told: ${text}"; return 1; }
    done
}

@test "code walks: a pattern imported from a module that is not the one beside the script is not told" {
    beside words 'RECORDS = ".claude*/projects/-plain"'
    mkdir -p "${WORK}/lib" "${WORK}/src"
    cp "${WORK}/words.py" "${WORK}/lib/words.py"
    : > "${WORK}/lib/__init__.py"
    local line
    for line in 'from .words import RECORDS' 'from lib.words import RECORDS' 'from lib import words' \
                'import words; RECORDS = words.RECORDS'; do
        globs_imported "${line}"; bash_in "python3 s.py"; refused || { echo "told: ${line}"; return 1; }
    done
    # the module stands beside the folder the script runs in, not beside the script
    globs_imported; mv "${WORK}/s.py" "${WORK}/src/s.py"
    bash_in "python3 src/s.py"; refused
    # a package of the same name beside the script is what Python imports
    mv "${WORK}/src/s.py" "${WORK}/s.py"; mkdir -p "${WORK}/words"
    bash_in "python3 s.py"; refused
    rmdir "${WORK}/words"
    # a script fed on standard input imports from the folder it runs in, where another module of the name stands
    mv "${WORK}/s.py" "${WORK}/src/s.py"; printf 'RECORDS = "*"\n' > "${WORK}/src/words.py"
    bash_in "python3 - < src/s.py"; refused
    # code written into the command imports nothing from beside a file
    local code='from pathlib import Path; from words import RECORDS
print([p.read_text() for d in Path.home().glob(RECORDS) for p in d.glob("*.jsonl")])'
    bash_in "python3 -c '${code}'"; refused
}

@test "code walks: a module beside the script the same command writes is read as the command leaves it" {
    beside words 'RECORDS = ".claude*/projects/-plain"'
    globs_imported
    bash_in "printf 'RECORDS = \"*\"\\n' > words.py && python3 s.py"; refused
    bash_in "echo '# notes' >> words.py && python3 s.py"; passed
}

@test "code walks: a module of the standard library's name beside the script is not read" {
    beside glob 'RECORDS = ".claude*/projects/-plain"'
    globs_imported 'from glob import RECORDS'; bash_in "python3 s.py"; refused
}

# --- what stays as it was ----------------------------------------------------

@test "code walks: a walk of a folder that holds no area and no record passes" {
    script s.py <<'PY'
import os
import sys
from pathlib import Path
for top, _, names in os.walk(sys.argv[1]):
    for name in names:
        print(open(os.path.join(top, name)).read())
print([p.read_text() for p in (Path.home() / "work" / "src").rglob("*.md")])
print("/".join(["a", "b"]), os.path.expanduser("~"), Path.home() / "work")
PY
    bash_in "python3 s.py src"; passed
    bash_in "python3 s.py ${WORK}/src"; passed
}

@test "code walks: a session inside the area walks its own folder" {
    script s.py <<'PY'
import os
import sys
for top, _, names in os.walk(sys.argv[1]):
    for name in names:
        print(open(os.path.join(top, name)).read())
PY
    export GUARD_WORK_FOLDER="${CASE}"
    printf '{"areas": ["client"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s2.json"
    bash_in "python3 ${WORK}/s.py ${CASE}" "${CASE}" s2; passed
    bash_in "python3 ${WORK}/s.py ." "${CASE}" s2; passed
}

@test "code walks: a folder a comment or a docstring names is not one the code walks" {
    script s.py <<'PY'
"""Counts the notes of this folder. The company keeps its own under
~/org/agents and ~/.claude.
"""
# see ~/org/agents
import os
list(os.walk("src"))  # not ~/org/agents
PY
    bash_in "python3 s.py"; passed
}

@test "code walks: walking a syntax tree is no walk of a folder" {
    script s.py <<'PY'
import ast
import os
from pathlib import Path
tree = ast.parse((Path.home() / "work" / "s.py").read_text())
print(len(list(ast.walk(tree))), os.path.isdir(os.path.expanduser("~/org/agents")))
PY
    bash_in "python3 s.py"; passed
}

@test "code walks: a word or a string too long to be a file name is no folder, and breaks nothing" {
    local long
    long="$(printf 'x%.0s' {1..400})"
    printf 'import os, sys\nlist(os.walk(sys.argv[1]))\nA = "/%s"\n' "${long}" > "${WORK}/s.py"
    bash_in "python3 s.py ${long}"; passed
    bash_in "python3 s.py ${long} ${AGENTS}"; refused
}

@test "code walks: a pattern globbed from home is a name it reads, never one it writes" {
    script s.py <<'PY'
import subprocess
from pathlib import Path
roots = sorted(Path.home().glob(".claude*/projects"))
subprocess.run(["true", *map(str, roots)])
PY
    bash_in "python3 s.py"; passed
}

@test "code walks: a script that does not walk takes a folder as before" {
    script s.py <<'PY'
import sys
print(sys.argv[1:])
PY
    bash_in "python3 s.py ${AGENTS} ${H}/.claude"; passed
}

@test "code walks: a glob on a name given a longer chain from home names nothing of the home itself" {
    mkdir -p "${H}/top-area"
    printf 'other ~/top-area\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    script s.py <<'PY'
from pathlib import Path
here = Path.home() / "work" / "src"
print([p.read_text() for p in here.glob("*") if p.is_file()])
PY
    bash_in "python3 s.py"; passed
}

# --- a new temporary folder is a folder of no area -----------------------------

# Every form in "$@" makes a new temporary folder, and every walk of it is one of no area.
walks_of_fresh_folders_pass() {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    local made walking
    for made in "$@"; do
        for walking in 'list(os.walk(d))' 'list(Path(d).rglob("*.md"))' 'list(Path(d).glob("*/*.md"))' \
                       'list(glob.glob(os.path.join(d, "**", "*.md"), recursive=True))'; do
            walks 'import tempfile' 'NAMED = Path.home() / "org"' "${made}" "${walking}"
            bash_in "python3 s.py"; passed || { echo "counted: ${made} then ${walking}"; return 1; }
        done
    done
}

@test "code walks: a new temporary folder mkdtemp or gettempdir gives is walked as one of no area" {
    walks_of_fresh_folders_pass 'd = tempfile.mkdtemp(prefix="x-")' \
                                'd = tempfile.mkdtemp()' \
                                'd = tempfile.mkdtemp(".s", "p-", None)' \
                                'd = tempfile.gettempdir()'
}

@test "code walks: a new temporary folder TemporaryDirectory gives is walked as one of no area" {
    walks_of_fresh_folders_pass 'd = tempfile.TemporaryDirectory(prefix="x-").name' \
                                'g = tempfile.TemporaryDirectory(suffix="-s"); d = g.name' \
                                'with tempfile.TemporaryDirectory(prefix="x-") as d: pass' \
                                'with open("f") as f, tempfile.TemporaryDirectory() as d: pass'
}

@test "code walks: a path made from a new temporary folder is walked as one of no area" {
    walks_of_fresh_folders_pass 'd = str(Path(tempfile.mkdtemp(prefix="x-")))' \
                                'd = os.path.join(tempfile.mkdtemp(prefix="x-"), "inner")' \
                                'd = tempfile.mkdtemp(dir=Path.home() / "work")' \
                                'import tempfile as tf; d = tf.mkdtemp(prefix="x-")'
}

@test "code walks: a new temporary folder made by a name imported from tempfile is walked as one of no area" {
    walks_of_fresh_folders_pass 'from tempfile import mkdtemp; d = mkdtemp(prefix="x-")' \
                                'from tempfile import mkdtemp as make; d = make(prefix="x-")' \
                                'from tempfile import gettempdir; d = gettempdir()' \
                                'from tempfile import TemporaryDirectory
with TemporaryDirectory() as d: pass'
}

@test "code walks: a new temporary folder made in a folder of an area is walked as one in the area" {
    local made
    for made in 'd = tempfile.mkdtemp(dir=CASE)' \
                'd = tempfile.TemporaryDirectory(dir=str(CASE)).name' \
                'with tempfile.TemporaryDirectory(dir=CASE) as d: pass'; do
        walks 'import tempfile' 'CASE = Path.home() / "org" / "agents" / "team" / "projects" / "acme"' \
              "${made}" 'list(os.walk(d))'
        bash_in "python3 s.py"; refused || { echo "not counted: ${made}"; return 1; }
    done
}

@test "code walks: a new temporary folder made where the code does not tell stays a walk of folders not told" {
    local made
    for made in 'd = tempfile.mkdtemp(dir=sys.argv[1])' \
                'd = tempfile.mkdtemp(prefix=sys.argv[1])' \
                'd = tempfile.mkdtemp(**{"dir": "x"})' \
                'd = tempfile.TemporaryDirectory(dir=sys.argv[1]).name' \
                'with tempfile.TemporaryDirectory(dir=input()) as d: pass' \
                'with tempfile.TemporaryDirectory() as (d, e): pass' \
                'with open(sys.argv[1]) as d: pass' \
                'd = tempfile.TemporaryDirectory(); d = sys.argv[1]' \
                'd = tempfile.NamedTemporaryFile().name' \
                'd = tempfile.mkdtemp(prefix="x-")
d = sys.argv[1]'; do
        walks 'import tempfile' 'NAMED = Path.home() / "org"' "${made}" 'list(os.walk(d))'
        bash_in "python3 s.py src"; refused || { echo "not counted: ${made}"; return 1; }
    done
    # A path that leaves the new folder by a `..` leads where the folder, not made yet, cannot say.
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    local maker leaving
    for maker in 'base = tempfile.mkdtemp()' 'with tempfile.TemporaryDirectory() as base: pass'; do
        for leaving in 'd = os.path.join(base, "..", "..", "org", "agents", "team", "projects", "acme")' \
                       'd = str(Path(base) / ".." / ".." / "org/agents/team/projects/acme")' \
                       'd = os.path.join(base, "../..", "org/agents/team/projects/acme")'; do
            walks 'import tempfile' 'NAMED = Path.home() / "org"' "${maker}" "${leaving}" 'list(os.walk(d))'
            bash_in "python3 s.py"; refused || { echo "not counted: ${maker} then ${leaving}"; return 1; }
        done
    done
}

@test "code walks: the folder composed for a new temporary folder is the folder tempfile makes, but for its random characters" {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}" "${H}/made"
    cat > "${WORK}/compare.py" <<'PY'
import ast
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.join(os.environ["GUARD_ROOT"], "agent-hooks", "claude-code"))
import path_values

CALLS = [
    'tempfile.mkdtemp()',
    'tempfile.mkdtemp(prefix="app-refresh-profiles-")',
    'tempfile.mkdtemp(suffix=".s")',
    'tempfile.mkdtemp(".s", "p-")',
    'tempfile.mkdtemp(".s", "p-", os.environ["MADE"])',
    'tempfile.mkdtemp(prefix="p-", dir=os.path.join(os.environ["MADE"], ""))',
    'tempfile.mkdtemp(None, None, None)',
    'tempfile.gettempdir()',
    'tempfile.TemporaryDirectory(".s", "p-", os.environ["MADE"]).name',
]
for call in CALLS:
    expression = call.replace('os.environ["MADE"]', repr(os.environ["MADE"]))
    tree = ast.parse("import os\nimport tempfile\n")
    composed = path_values.PathValues(tree, {"tempfile": "tempfile", "os": "os"}).of(ast.parse(expression, mode="eval").body)
    real = eval(expression)
    assert composed is not None and len(composed) == 1, (call, composed)
    (shape,) = composed
    pattern = re.escape(shape).replace("XXXXXXXX", "[a-z0-9_]{8}")
    assert re.fullmatch(pattern, real), (call, real, shape)
PY
    GUARD_ROOT="${GUARD_ROOT}" MADE="${H}/made" run python3 "${WORK}/compare.py"
    [ "${status}" -eq 0 ] || { echo "${output}"; return 1; }
}

@test "code walks: the script that makes a folder to hold profiles and looks for the ones in it is no walk of the areas it names" {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    script s.py <<'PY'
import shutil
import subprocess
import tempfile
from pathlib import Path

INSTALLED = Path.home() / "org"
PROFILES = Path.home() / "Library/Developer/Xcode/UserData/Provisioning Profiles"
aside = Path(tempfile.mkdtemp(prefix="app-refresh-profiles-"))
for profile in PROFILES.glob("*.mobileprovision"):
    shutil.move(str(profile), aside / profile.name)
subprocess.run(["xcodebuild", "build"])
for profile in aside.glob("*.mobileprovision"):
    shutil.move(str(profile), PROFILES / profile.name)
PY
    bash_in "python3 s.py"; passed
}

# --- what a composition stands on, rewritten by the code -----------------------

# walked_area — the code, run as it stands in s.py from the work folder, walks the client's folder (its walk prints
# a folder as the code names it, so the client's own folder, `acme/received`, is what is looked for).
walked_area() {
    run bash -c 'cd "$1" && python3 s.py' _ "${WORK}"
    [ "${status}" -eq 0 ] && [[ "${output}" == *"acme/received"* ]] || { echo "walked no area: ${output}"; return 1; }
}
# left_area — the code, run so, walks nothing of the client.
left_area() {
    run bash -c 'cd "$1" && python3 s.py' _ "${WORK}"
    [ "${status}" -eq 0 ] && [[ "${output}" != *"acme/received"* ]] || { echo "walked an area: ${output}"; return 1; }
}

@test "code walks: a walk composed from a base the code rewrites is a walk of folders not told, by every form that rewrites it" {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    local walk_tempdir='for top, _, _ in os.walk(tempfile.gettempdir()): print(top)'
    local walk_agents_of_home='for top, _, _ in os.walk(Path.home() / "agents"): print(top)'
    local walk_agents_expanded='for top, _, _ in os.walk(os.path.expanduser("~/agents")): print(top)'
    local walk_root='for top, _, _ in os.walk(os.environ.get("ROOT", "/nowhere")): print(top)'
    local walk_here='for top, _, _ in os.walk("."): print(top)'
    local walk_getcwd='for top, _, _ in os.walk(os.getcwd()): print(top)'
    local walk_new='for top, _, _ in os.walk(tempfile.mkdtemp()): print(top)'
    # Each case: what the code rewrites @@ the walk that stands on it. NAMED is where the rewrite leads.
    local cases=(
        # the folder the code runs in
        'os.chdir(NAMED)'"@@${walk_here}"
        $'from os import chdir\nchdir(NAMED)'"@@${walk_here}"
        'os.fchdir(os.open(str(NAMED), os.O_RDONLY))'"@@${walk_here}"
        'os.getcwd = lambda: str(NAMED)'"@@${walk_getcwd}"
        'setattr(os, "getcwd", lambda: str(NAMED))'"@@${walk_getcwd}"
        'Path.cwd = lambda: NAMED@@for p in Path.cwd().rglob("*"): print(p)'
        $'@@with contextlib.chdir(NAMED):\n    for top, _, _ in os.walk("."): print(top)'
        # the home
        'os.environ["HOME"] = str(NAMED)'"@@${walk_agents_of_home}"
        'os.environ.update(HOME=str(NAMED))'"@@${walk_agents_expanded}"
        'Path.home = lambda: NAMED'"@@${walk_agents_of_home}"
        'setattr(Path, "home", lambda: NAMED)'"@@${walk_agents_of_home}"
        'os.path.expanduser = lambda path: str(NAMED) + path[1:]'"@@${walk_agents_expanded}"
        $'from os.path import expanduser\nexpanduser = lambda path: str(NAMED) + path[1:]@@for top, _, _ in os.walk(expanduser("~/agents")): print(top)'
        # the folder temporary folders are made in
        'tempfile.tempdir = str(NAMED)'"@@${walk_tempdir}"
        'tempfile.mkdtemp = lambda *a, **k: str(NAMED)'"@@${walk_new}"
        $'from tempfile import mkdtemp\nmkdtemp = lambda *a, **k: str(NAMED)@@for top, _, _ in os.walk(mkdtemp()): print(top)'
        'setattr(tempfile, "gettempdir", lambda: str(NAMED))'"@@${walk_tempdir}"
        'os.environ["TMPDIR"] = str(NAMED)'"@@${walk_tempdir}"
        'os.environ.update({"TMPDIR": str(NAMED)})'"@@${walk_tempdir}"
        $'tempfile.TemporaryDirectory = lambda *a, **k: contextlib.nullcontext(str(NAMED))@@with tempfile.TemporaryDirectory() as d:\n    for top, _, _ in os.walk(d): print(top)'
        # the environment
        'os.environ["ROOT"] = str(NAMED)'"@@${walk_root}"
        'os.environ.update(ROOT=str(NAMED))'"@@${walk_root}"
        'os.environ.setdefault("ROOT", str(NAMED))@@for top, _, _ in os.walk(os.getenv("ROOT", "/nowhere")): print(top)'
        'os.environ = {"ROOT": str(NAMED)}@@for top, _, _ in os.walk(os.environ.get("ROOT") or "/nowhere"): print(top)'
        $'from os import environ\nenviron["ROOT"] = str(NAMED)'"@@${walk_root}"
    )
    local each
    for each in "${cases[@]}"; do
        walks 'import contextlib, tempfile' 'NAMED = Path.home() / "org"' "${each%%@@*}" "${each#*@@}"
        walked_area || { echo "the case walks no area: ${each}"; return 1; }
        bash_in "python3 s.py"; refused || { echo "not counted: ${each}"; return 1; }
    done
}

@test "code walks: the same walks of a base the code leaves alone are composed as before" {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    local each
    for each in 'for top, _, _ in os.walk(tempfile.gettempdir()): print(top)' \
                'for top, _, _ in os.walk(tempfile.mkdtemp(prefix="x-")): print(top)' \
                $'with tempfile.TemporaryDirectory() as d:\n    for top, _, _ in os.walk(d): print(top)' \
                'for top, _, _ in os.walk("."): print(top)' \
                'for top, _, _ in os.walk(os.getcwd()): print(top)' \
                'for p in Path.cwd().rglob("*"): print(p)' \
                'for top, _, _ in os.walk(Path.home() / "work"): print(top)' \
                'for top, _, _ in os.walk(os.environ.get("ROOT", str(Path.home() / "work"))): print(top)'; do
        walks 'import tempfile' 'NAMED = Path.home() / "org"' "${each}"
        left_area || { echo "the case walks an area: ${each}"; return 1; }
        bash_in "python3 s.py"; passed || { echo "counted: ${each}"; return 1; }
    done
}

@test "code walks: a rewrite of one base leaves a walk composed from another as it was" {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    local walk_tempdir='for top, _, _ in os.walk(tempfile.gettempdir()): print(top)'
    local walk_new='for top, _, _ in os.walk(tempfile.mkdtemp(prefix="x-")): print(top)'
    local walk_home='for top, _, _ in os.walk(Path.home() / "work"): print(top)'
    local walk_root='for top, _, _ in os.walk(os.environ.get("ROOT", str(Path.home() / "work"))): print(top)'
    local walk_here='for top, _, _ in os.walk("."): print(top)'
    # Each case: the rewrite @@ a walk composed from a base it does not reach. `LANG` is a value of the
    # environment no walk is composed from; a moved folder leaves the folders told by their full names.
    local cases=(
        'os.environ["LANG"] = "C"'"@@${walk_tempdir}" 'os.environ["LANG"] = "C"'"@@${walk_new}"
        'os.environ["LANG"] = "C"'"@@${walk_home}" 'os.environ["LANG"] = "C"'"@@${walk_root}"
        'os.environ["LANG"] = "C"'"@@${walk_here}"
        'os.environ.update(LANG="C", LC_ALL="C")'"@@${walk_tempdir}" 'os.environ.update(LANG="C", LC_ALL="C")'"@@${walk_home}"
        'os.environ.setdefault("LANG", "C")'"@@${walk_new}" 'os.environ.setdefault("LANG", "C")'"@@${walk_root}"
        'tempfile.tempdir = str(Path.home() / "work")'"@@${walk_home}"
        'tempfile.tempdir = str(Path.home() / "work")'"@@${walk_root}"
        'tempfile.tempdir = str(Path.home() / "work")'"@@${walk_here}"
        'os.environ["HOME"] = str(Path.home() / "work")'"@@${walk_tempdir}"
        'os.environ["HOME"] = str(Path.home() / "work")'"@@${walk_here}"
        'Path.home = lambda: Path("/nowhere")'"@@${walk_new}"
        'Path.home = lambda: Path("/nowhere")'"@@${walk_here}"
        'os.chdir(str(Path.home() / "work"))'"@@${walk_home}"
        'os.chdir(str(Path.home() / "work"))'"@@${walk_tempdir}"
        'os.chdir(str(Path.home() / "work"))'"@@${walk_root}"
    )
    local each
    for each in "${cases[@]}"; do
        walks 'import tempfile' 'NAMED = Path.home() / "org"' "${each%%@@*}" "${each#*@@}"
        bash_in "python3 s.py"; passed || { echo "counted: ${each}"; return 1; }
    done
}

@test "code walks: the paths composed from a base the code rewrites are told no more, and what the code makes of the base is what it does" {
    export TMPDIR="${H}/tmp"
    mkdir -p "${TMPDIR}"
    cat > "${WORK}/compare.py" <<'PY'
import ast
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.environ["GUARD_ROOT"], "agent-hooks", "claude-code"))
import path_values

PRELUDE = "import os, tempfile\nfrom pathlib import Path\n"
# (the rewrite, the expression it changes the value of)
CASES = [
    ('os.environ["HOME"] = "/x"', 'Path.home()'),
    ('os.environ.update(HOME="/x")', 'os.path.expanduser("~")'),
    ('os.environ.update({"HOME": "/x"})', 'Path("~/a").expanduser()'),
    ('os.environ.pop("HOME")', 'Path.home()'),
    ('del os.environ["HOME"]', 'os.path.expanduser("~")'),
    ('Path.home = lambda: Path("/x")', 'Path.home()'),
    ('os.path.expanduser = lambda path: "/x"', 'os.path.expanduser("~")'),
    ('setattr(Path, "home", lambda: Path("/x"))', 'Path.home()'),
    ('tempfile.tempdir = "/x"', 'tempfile.gettempdir()'),
    ('os.environ["TMPDIR"] = "/x"', 'tempfile.gettempdir()'),
    ('os.environ.update(TMPDIR="/x")', 'tempfile.gettempdir()'),
    ('os.environ.pop("TMPDIR")', 'tempfile.gettempdir()'),
    ('del os.environ["TMPDIR"]', 'tempfile.gettempdir()'),
    ('tempfile.gettempdir = lambda: "/x"', 'tempfile.gettempdir()'),
    ('setattr(tempfile, "gettempdir", lambda: "/x")', 'tempfile.gettempdir()'),
    ('tempfile.mkdtemp = lambda *a, **k: "/x"', 'tempfile.mkdtemp()'),
    ('os.environ["ROOT"] = "/x"', 'os.environ.get("ROOT", "/y")'),
    ('os.environ.update(ROOT="/x")', 'os.environ.get("ROOT", "/y")'),
    ('os.environ.setdefault("ROOT", "/x")', 'os.getenv("ROOT", "/y")'),
    ('os.environ = {"ROOT": "/x"}', 'os.environ.get("ROOT", "/y")'),
]


def imports(tree):
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                imported[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return imported


def composed(code, expression):
    tree = ast.parse(code)
    return path_values.PathValues(tree, imports(tree)).of(ast.parse(expression, mode="eval").body)


for rewrite, expression in CASES:
    plain = composed(PRELUDE, expression)
    after = composed(PRELUDE + rewrite + "\n", expression)
    real = subprocess.run([sys.executable, "-c", f"{PRELUDE}{rewrite}\nprint({expression})"],
                          capture_output=True, text=True, check=True).stdout.strip()
    assert plain is not None and real not in plain, ("the rewrite changes nothing", rewrite, plain, real)
    assert after is None, ("composed after the rewrite", rewrite, after)
PY
    GUARD_ROOT="${GUARD_ROOT}" ROOT= run env -u ROOT python3 "${WORK}/compare.py"
    [ "${status}" -eq 0 ] || { echo "${output}"; return 1; }
}
