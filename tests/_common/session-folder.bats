#!/usr/bin/env bats
# _common/session_folder.py — the folder a session works in, by the name its tier has now: what the entry guard
# answers a session whose GUARD_WORK_FOLDER still names a renamed folder, and who may write the record of renames.
#
# A throwaway HOME with a platform root inside it; the agent's folder holds the tiers, and the area `company` is
# drawn around the folder a tier was renamed to.

load ../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/platform/agents/me"
    MOVES="${H}/platform/state/claude-pwa-client/data/tier_moves.json"
    export HOME="${H}" AGENT_PLATFORM_ROOT="${H}/platform"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export AREA_GUARD_STATE="${H}/state"
    mkdir -p "${GUARD_CONFIG_DIR}" "${AGENT}/tiers/new/tiers/child" "${MOVES%/*}"
    printf 'company %s\n' "${AGENT}/tiers/new" > "${GUARD_CONFIG_DIR}/areas.txt"
}

# moved <runs> — keep these runs for the agent's folder: a JSON array of runs, each an array of [old, new].
moved() {
    printf '{"%s": %s}' "${AGENT}" "$1" > "${MOVES}"
}

# reach_of <tier> — the areas a session still named by <tier> may read inside, on one line.
reach_of() {
    GUARD_WORK_FOLDER="${AGENT}/$1" python3 "${HOOK}" reach | tr '\n' ' '
}

# follows <tier>... / stays <tier>... — each name is read as a tier inside `company`, or as given.
follows() {
    local tier
    for tier in "$@"; do
        [ "$(reach_of "${tier}")" = "company " ] || { echo "not followed: ${tier}"; return 1; }
    done
}
stays() {
    local tier
    for tier in "$@"; do
        [ -z "$(reach_of "${tier}")" ] || { echo "followed: ${tier}"; return 1; }
    done
}

# call <tool> <input json> — the entry guard on a call of a session named by the folder in GUARD_WORK_FOLDER.
call() {
    local event
    event="$(jq -n --arg t "$1" --argjson i "$2" --arg c "${H}" \
        '{session_id: "s1", tool_name: $t, tool_input: $i, cwd: $c, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
bash_of() { call Bash "$(jq -n --arg c "$1" '{command: $c}')"; }
write_to() { call Write "$(jq -n --arg f "$1" '{file_path: $f, content: "{}"}')"; }
denied() { [[ "${output}" == *'"deny"'* ]]; }
passed() { [ "$status" -eq 0 ] && ! denied; }

@test "renamed folder: a session named by the old name of its tier reads what the new folder reads" {
    moved '[[["tiers/old", "tiers/new"]]]'
    follows tiers/old tiers/old/tiers/child
}

@test "renamed folder: renames of several runs are followed one after another, and a Japanese name as any other" {
    moved '[[["tiers/古い段", "tiers/middle"]], [["tiers/middle", "tiers/new"]]]'
    follows tiers/古い段 tiers/middle
}

@test "renamed folder: the name stays as given with no record, a broken one, or while its folder is there" {
    stays tiers/old
    local broken
    for broken in 'not json' '[]' '{"x": 1}' '[[[1, 2]]]' '[[["tiers/old"]]]'; do
        printf '%s' "${broken}" > "${MOVES}"
        [ "${broken:0:1}" != "[" ] || moved "${broken}"
        stays tiers/old || { echo "record: ${broken}"; return 1; }
    done
    moved '[[["tiers/old", "tiers/new"]]]'
    mkdir -p "${AGENT}/tiers/old"
    stays tiers/old
}

@test "renamed folder: a new name that is no tier inside the agent's folder is not followed" {
    mkdir -p "${AGENT}/notes" "${H}/elsewhere"
    ln -s "${H}/elsewhere" "${AGENT}/tiers/out"
    printf 'company %s\ncompany %s\ncompany %s\n' "${AGENT}/tiers/new" "${AGENT}/notes" "${H}/elsewhere" \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    local into
    for into in notes tiers "tiers/../notes" "${H}/elsewhere" tiers/out tiers/gone; do
        moved "[[[\"tiers/old\", \"${into}\"]]]"
        stays tiers/old || { echo "into: ${into}"; return 1; }
    done
}

@test "renamed folder: runs that go round, or lead to more than one folder there, are not followed" {
    moved '[[["tiers/old", "tiers/other"]], [["tiers/other", "tiers/old"]]]'
    stays tiers/old tiers/other
    mkdir -p "${AGENT}/tiers/used"
    moved '[[["tiers/old", "tiers/used"]], [["tiers/old", "tiers/new"]]]'
    stays tiers/old
    moved '[[["tiers/old", "tiers/used"]], [["tiers/used", "tiers/new"]]]'
    stays tiers/old
}

@test "renamed folder: the session does not widen what the folder it is in now may read" {
    moved '[[["tiers/old", "tiers/new"]]]'
    GUARD_WORK_FOLDER="${AGENT}/tiers/old" write_to "${AGENT}/tiers/new/guard-reads.txt"
    denied
    [[ "${output}" == *"does not widen what it may read"* ]]
}

# refused <command>... - each is denied by the entry guard.
refused() {
    local command
    for command in "$@"; do
        bash_of "${command}"
        denied || { echo "passed: ${command}"; return 1; }
    done
}

# forged - a record somebody wrote elsewhere, to be put in the place of the client's.
forged() {
    moved '[[["tiers/old", "tiers/new"]]]'
    data="${MOVES%/*}"
    mkdir -p "${H}/forged"
    echo '{}' > "${H}/forged/tier_moves.json"
}

@test "renamed folder: no agent writes, moves or removes the record of renames" {
    local data
    forged
    write_to "${MOVES}"; denied
    [[ "${output}" == *"record of renamed folders"* ]]
    refused "echo {} > ${MOVES}" "rm ${MOVES}" "cp forged.json ${MOVES}" "mv forged.json ${MOVES}" \
        "ln -sf ${H}/forged.json ${MOVES}" "python3 -c \"open('${MOVES}', 'w').write('{}')\"" \
        "mv ${data} ${H}/aside" "rm -rf ${data%/*}"
    rm "${MOVES}"
    write_to "${MOVES}"; denied
}

@test "renamed folder: no command puts a file into the record's folder" {
    local data
    forged
    refused "cp ${H}/forged/tier_moves.json ${data}/" "cp -r ${H}/forged/. ${data}" \
        "rsync -a ${H}/forged/ ${data}/" "mv ${H}/forged/tier_moves.json ${data}" \
        "tar -xf ${H}/forged.tar -C ${data}" "unzip ${H}/forged.zip -d ${data}" \
        "ln -s ${H}/forged.json ${data}/" "install -t ${data} ${H}/forged/tier_moves.json"
}

@test "renamed folder: no code is handed the record's folder as where it puts things" {
    local data py="python3 -c"
    forged
    refused "${py} \"import shutil; shutil.copy('${H}/forged/tier_moves.json', '${data}')\"" \
        "${py} \"import shutil; shutil.move('${H}/forged/tier_moves.json', '${data}')\"" \
        "${py} \"import shutil; shutil.copytree('${H}/forged', '${data}', dirs_exist_ok=True)\"" \
        "${py} \"import os; os.replace('${H}/forged.json', '${data}' + '/tier_moves.json')\"" \
        "${py} \"import shutil; shutil.unpack_archive('${H}/forged.tar', '${data}')\"" \
        "${py} \"import tarfile; tarfile.open('${H}/forged.tar').extractall('${data}')\"" \
        "${py} \"import os; os.symlink('${H}/forged', '${data}')\"" \
        "node -e \"require('fs').cpSync('${H}/forged', '${data}', {recursive: true})\""
}

@test "renamed folder: reading the record, and writing beside it, pass as before" {
    moved '[[["tiers/old", "tiers/new"]]]'
    local command
    for command in "cat ${MOVES}" "ls ${MOVES%/*}" "cp ${MOVES} ${H}/copy.json" "rm -rf ${MOVES%/*}/cli_spool" \
        "mkdir -p ${MOVES%/*}"; do
        bash_of "${command}"
        passed || { echo "stopped: ${command}: ${output}"; return 1; }
    done
    write_to "${H}/tier_moves.json"; passed
    write_to "${MOVES%/*}/other.json"; passed
}

@test "renamed folder: code that only reads the record's folder, or copies out of it, passes" {
    local data="${MOVES%/*}" command
    for command in \
        "python3 -c \"import shutil; shutil.copy('${data}/other.json', '${H}/copy')\"" \
        "python3 -c \"import shutil, sys; from pathlib import Path; [shutil.copy(Path('${data}') / n, '${H}/copy') for n in ('a.json', 'b.json')]\"" \
        "python3 -c \"import os; os.environ.update(CPC_DATA_DIR='${data}' if False else '${H}/copy')\"" \
        "python3 -c \"from pathlib import Path; data = Path('${data}'); print(open(data / 'other.json').read())\""; do
        bash_of "${command}"
        passed || { echo "stopped: ${command}: ${output}"; return 1; }
    done
}

@test "renamed folder: every read of the variable of the work folder goes through the one part" {
    run grep -rnE 'environ(\.get\(|\[)[^)]*WORK_FOLDER|environ(\.get\(|\[)"GUARD_WORK_FOLDER|variables\.get\(WORK_FOLDER\)' \
        --include='*.py' "${GUARD_ROOT}/_common" "${GUARD_ROOT}/agent-hooks" "${GUARD_ROOT}/git-hooks/_internal"
    [ -z "$(printf '%s\n' "${output}" | grep -v -e '/session_folder.py:' -e '/commit_checks.py:')" ] \
        || { echo "${output}"; return 1; }
}
