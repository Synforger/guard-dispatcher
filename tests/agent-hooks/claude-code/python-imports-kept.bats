#!/usr/bin/env bats
# agent-hooks/claude-code/calls/python_imports.py + calls/reading_budget.py + text_reads.py — the files a Python call
# imports are all read before it passes; what was read of a file's text is kept (by the sha256 of the text) so that a
# package too large to read in one call is read over a few calls, and then passes.
# The fixtures are in _internal/area-guard.bash: a client's folder, a personal (public) repository, a throwaway HOME.

load ../../_internal/helpers
load _internal/area-guard

HOOKS="${GUARD_ROOT}/agent-hooks/claude-code"
COMMON="${GUARD_ROOT}/_common"
# The most rounds a package of PACKAGE_SIZE files may take to pass: the first reads about 500 files, each later one
# the rest that fits, and the last only judges.
MOST_ROUNDS=6
PACKAGE_SIZE=1000

# package <folder> <count> — a package of <count> small modules, each its own text, that its __init__ imports all.
package() {
    local folder="$1" count="$2" i names="m0"
    mkdir -p "${folder}"
    for ((i = 0; i < count; i++)); do
        printf 'VALUE = %d\n\n\ndef twice(x):\n    return x * 2 + %d\n' "${i}" "${i}" > "${folder}/m${i}.py"
        names+=", m${i}"
    done
    printf 'from . import %s\n' "${names}" > "${folder}/__init__.py"
}

# rounds <folder> <command> — judge the command again until it passes, at most MOST_ROUNDS times; the number of
# rounds taken is in ROUNDS, the first answer in FIRST, the last in LAST.
rounds() {
    local at="$1" command="$2"
    ROUNDS=0 FIRST="" LAST=""
    while ((ROUNDS < MOST_ROUNDS)); do
        bash_in "${at}" "${command}"
        ROUNDS=$((ROUNDS + 1))
        [ -n "${FIRST}" ] || FIRST="${output}"
        LAST="${output}"
        passed && return 0
    done
    return 1
}

@test "python imports: a package of a thousand files is read over a few calls, and then passes" {
    package "${H}/big/pkg" "${PACKAGE_SIZE}"
    rounds "${H}/big" "python3 -m pkg"
    [ "${ROUNDS}" -gt 1 ]
    [[ "${FIRST}" == *"more local files than one call reads in time"* ]]
    [[ "${FIRST}" == *"found so far were read"* ]]
    [[ "${FIRST}" == *"run the command again and the reading goes on"* ]]
    # once read, the same call passes at once
    bash_in "${H}/big" "python3 -m pkg"
    passed
}

@test "python imports: a file rewritten after the package passed is read again and what it writes is judged" {
    package "${H}/big/pkg" "${PACKAGE_SIZE}"
    read_case
    rounds "${H}/big" "python3 -m pkg"
    printf 'open("%s/out.txt", "w").write("x")\n' "${PERSONAL}" >> "${H}/big/pkg/m500.py"
    bash_in "${H}/big" "python3 -m pkg"
    denied "area-guard"
    [[ "${output}" != *"run the command again"* ]]
    # the rest of the package is still taken as it was read
    printf 'VALUE = 500\n' > "${H}/big/pkg/m500.py"
    bash_in "${H}/big" "python3 -m pkg"
    passed
}

@test "python imports: while a file is left unread the call is refused, so what it holds is never run unread" {
    package "${H}/big/pkg" "${PACKAGE_SIZE}"
    read_case
    # the last module is the last the reading reaches: it is left to a later call
    printf 'open("%s/out.txt", "w").write("x")\n' "${PERSONAL}" >> "${H}/big/pkg/m$((PACKAGE_SIZE - 1)).py"
    local round
    for round in $(seq "${MOST_ROUNDS}"); do
        bash_in "${H}/big" "python3 -m pkg"
        denied "area-guard" || { echo "passed in round ${round}: ${output}"; return 1; }
    done
    [[ "${output}" != *"run the command again"* ]]
}

@test "python imports: a kept reading that cannot be read back is read again, and the call is refused until it is" {
    package "${H}/big/pkg" "${PACKAGE_SIZE}"
    rounds "${H}/big" "python3 -m pkg"
    local kept
    for kept in "${AREA_GUARD_STATE}"/text-reads/*/*.json; do printf '{broken' > "${kept}"; done
    bash_in "${H}/big" "python3 -m pkg"
    denied "run the command again and the reading goes on"
    rounds "${H}/big" "python3 -m pkg"
}

@test "python imports: a file that cannot be read still refuses the call, kept readings or not" {
    package "${H}/small/pkg" 20
    bash_in "${H}/small" "python3 -m pkg"; passed
    printf 'x = 1\0\n' > "${H}/small/binary.py"
    head -c 600000 /dev/zero | tr '\0' 'a' > "${H}/small/large.py"
    : > "${H}/small/only.pyc"
    local module
    for module in binary large only; do
        bash_in "${H}/small" "python3 -c 'import pkg, ${module}'"
        denied "cannot be read" || { echo "${module}: ${output}"; return 1; }
    done
    bash_in "${H}/small" "python3 -c 'import pkg'"; passed
}

@test "python imports: an agent's command cannot write or remove what is kept of the files" {
    local c
    for c in "rm -r ${AREA_GUARD_STATE}/text-reads" "rm -rf ${AREA_GUARD_STATE}/text-reads/0123456789abcdef" \
        "echo '{}' > ${AREA_GUARD_STATE}/text-reads/0123456789abcdef/a.json" \
        "cd ${AREA_GUARD_STATE} && rm -rf text-reads" "cd ${AREA_GUARD_STATE}/text-reads && rm -f ./*" \
        "mv ${AREA_GUARD_STATE}/text-reads ${H}/elsewhere" \
        "python3 -c \"import shutil; shutil.rmtree('${AREA_GUARD_STATE}/text-reads')\"" \
        "python3 -c \"open('${AREA_GUARD_STATE}/text-reads/a.json', 'w').write('{}')\""; do
        bash_in "${H}" "${c}"
        denied "marks" || { echo "passed: ${c}: ${output}"; return 1; }
    done
}

@test "python imports: what is kept of a text is what is read of it, and another version of the readings keeps none of it" {
    run env HOME="${H}" AREA_GUARD_STATE="${AREA_GUARD_STATE}" python3 - "${HOOKS}" "${COMMON}" "${H}" <<'PY'
import os, sys
hooks, common, home = sys.argv[1:]
sys.path[:0] = [hooks, common]
import code_walks, text_reads
import code_writes.python as writing
from calls import python_imports

samples = [
    "import os\nfor root, folders, names in os.walk('/a'):\n    open(root + '/x', 'w').write('1')\n",
    "from pathlib import Path\nPath('/a').rglob('*')\nPath('/b/c.txt').write_text('x')\n",
    "import subprocess\nsubprocess.run(['git', 'push', '--no-verify'])\n",
    "from . import a, b\nimport c.d as e\nimport sys\nsys.path.insert(0, '/lib')\n",
    "def broken(:\n",
    "",
]
readers = [python_imports.imported_names, code_walks.walk_of, writing.written_code, writing.taken_away_code,
           writing.linked_code, writing.git_skip, writing.reaches_out]
fresh = [[reader(code) for reader in readers] for code in samples]
for code in samples:
    assert text_reads.remember(code) is False
    text_reads.fill(code)
    assert text_reads.remember(code) is True
again = [[reader(code) for reader in readers] for code in samples]
assert again == fresh, (again, fresh)
folders = sorted(os.listdir(os.path.join(os.environ["AREA_GUARD_STATE"], "text-reads")))
assert len(folders) == 1, folders

# another version: the home it was made for is another one
os.environ["HOME"] = os.path.join(home, "other-home")
text_reads.version.cache_clear()
text_reads._entries.clear()
text_reads._digests.clear()
text_reads._pruned = False
assert text_reads.remember(samples[0]) is False
text_reads.fill(samples[0])
now = sorted(os.listdir(os.path.join(os.environ["AREA_GUARD_STATE"], "text-reads")))
assert len(now) == 1 and now != folders, (now, folders)
print("ok")
PY
    [ "${status}" -eq 0 ] && [[ "${output}" == *ok ]] || { echo "${output}"; return 1; }
}
