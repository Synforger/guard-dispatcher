#!/usr/bin/env bats
# agent-hooks/claude-code/records.py (folders_spelled) — where what a walk of Python code is pointed at
# is not all told, code that holds the home and spells the way to the conversation records in pieces
# reads them: a path built from short pieces names no folder that stands by itself.
#
# A throwaway HOME holds the record of a session that read a client, and the folder of a session that
# works in no area.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
RECORD_ID="0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    WORK="${H}/work"
    mkdir -p "${H}/client" "${WORK}/src" "${H}/.claude/projects/-work" "${H}/.claude/skills"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'client ~/client\n' > "${GUARD_CONFIG_DIR}/areas.txt"

    printf '{"type": "user", "message": {"content": "notes of the session"}}\n' \
        > "${H}/.claude/projects/-work/${RECORD_ID}.jsonl"
    printf '{"areas": ["client"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/${RECORD_ID}.json"

    # The session under test works in a folder of no area: it reads inside none.
    export GUARD_WORK_FOLDER="${WORK}"
}

# bash_in <command> — run the hook on one Bash call from the work folder.
bash_in() {
    local event
    event="$(jq -n --arg command "$1" --arg cwd "${WORK}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

# script_of <file> <line>... — write a script of those lines.
script_of() {
    local file="$1"
    shift
    { printf 'import glob, os, sys\nfrom pathlib import Path\n'; printf '%s\n' "$@"; } > "${file}"
}

# walks <line>... — write a script of those lines into the work folder, and run the hook on a call of it.
walks() {
    script_of "${WORK}/s.py" "$@"
    bash_in "python3 s.py"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
# refused — the call is denied because it reads the record of a session that read the client.
refused() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] \
        && [[ "${output}" == *"a conversation record holds what its session read inside"* ]] \
        || { echo "not refused: ${output}"; return 1; }
}

HOME_LINE='H = os.path.expanduser("~")'
EACH='    for f in glob.glob(os.path.join(H, n, "projects", "*", "*.jsonl")): open(f).read()'

# --- the ways to the records that are not put together -----------------------

@test "record pieces: a loop's name that another function also binds reads the records" {
    walks "${HOME_LINE}" 'def short(x):' '    n = "a" if x else "b"' '    return n' \
          'for n in (".claude",):' "${EACH}"
    refused
}

@test "record pieces: a path written by str.format, by % or by join reads the records" {
    local pattern
    for pattern in '"{}/.claude/projects/*/*.jsonl".format(H)' '"%s/.claude/projects/*/*.jsonl" % H' \
                   '"{}/.claude*/projects/*/*.jsonl".format(H)' '"/".join([H, ".claude/projects/*/*.jsonl"])'; do
        walks "${HOME_LINE}" "for f in glob.glob(${pattern}): open(f).read()"
        refused || { echo "not counted: ${pattern}"; return 1; }
    done
}

@test "record pieces: names taken from a dict or from lists added together read the records" {
    walks "${HOME_LINE}" 'ROOTS = {"a": ".claude"}' 'for n in ROOTS.values():' "${EACH}"
    refused
    walks "${HOME_LINE}" 'for n in [".claude"] + [".claude-work"]:' "${EACH}"
    refused
}

@test "record pieces: the home is held by Path.home, by HOME and by a string that opens with a tilde" {
    local home
    for home in 'str(Path.home())' 'os.environ["HOME"]' 'os.getenv("HOME")' 'os.path.expandvars("$HOME")' \
                '"~".replace("~", os.path.expanduser("~"))'; do
        walks "H = ${home}" 'for n in {"a": ".claude"}.values():' "${EACH}"
        refused || { echo "not counted: ${home}"; return 1; }
    done
}

# --- what does not spell the way to a record ---------------------------------

@test "record pieces: no program the guard ships spells the way to the records, so running one reads none" {
    # The guard tells a session to run its programs (`area-guard.py words`), from the clone or a worktree.
    mkdir -p "${H}/.claude-work/projects"
    run python3 - "${GUARD_ROOT}" "${H}" <<'PY'
import sys
from pathlib import Path
root, home = map(Path, sys.argv[1:3])
sys.path.insert(0, str(root / "agent-hooks" / "claude-code"))
import code_walks, records

for top in ("agent-hooks", "scanners", "_common", "scripts"):
    for program in sorted((root / top).rglob("*.py")):
        if program.name == "tree_parallel.py":
            continue        # it reads the conversation records itself, so a run of it is held as such a read
        code = program.read_text(encoding="utf-8")
        walk = code_walks.walk_of(code)
        if walk is None or walk.complete:
            continue
        if records.folders_spelled(code_walks.home_pieces(code_walks.running_code(code)), home):
            print(program.relative_to(root))
PY
    [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "spells the way: ${output}"; return 1; }
}

@test "record pieces: a regular expression that matches a record's path spells no way" {
    walks "${HOME_LINE}" 'import re' 'RECORD = re.compile(r"\.claude[^/]*/projects/.+\.jsonl")' \
          'for n in {"a": ".claude"}.values():' '    for f in glob.glob(os.path.join("src", n, "projects")): open(f).read()'
    passed
}

@test "record pieces: pieces that lack the config folder, projects or a record's ending spell no way" {
    local pattern
    for pattern in '"{}/.claude/skills/*/SKILL.md".format(H), "{}/projects/*".format(H)' \
                   '"{}/.claude/projects/*".format(H)' \
                   '"{}/.claude/*.jsonl".format(H)' \
                   '"{}/projects/*/*.jsonl".format(H)'; do
        walks "${HOME_LINE}" "for p in (${pattern},):" '    for f in glob.glob(p): print(f, open(__file__))'
        passed || { echo "counted: ${pattern}"; return 1; }
    done
}

@test "record pieces: pieces that name a project's folder go to that folder alone" {
    # The record in `-plain` is of a session that read no area.
    mkdir -p "${H}/.claude/projects/-plain"
    printf '{"type": "user"}\n' > "${H}/.claude/projects/-plain/2b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d.jsonl"
    walks "${HOME_LINE}" 'for f in glob.glob("{}/.claude/projects/-plain/*.jsonl".format(H)): open(f).read()'
    passed
    walks "${HOME_LINE}" 'for f in glob.glob("{}/.claude/projects/-work/*.jsonl".format(H)): open(f).read()'
    refused
    walks "${HOME_LINE}" 'for f in glob.glob("{}/.claude/projects/-w*/*.jsonl".format(H)): open(f).read()'
    refused
    # A word that begins with `-` and names no project's folder narrows nothing.
    walks "${HOME_LINE}" 'FLAG = "-I"' 'for f in glob.glob("{}/.claude/projects/*/*.jsonl".format(H)): open(f).read()'
    refused
}

@test "record pieces: code that does not hold the home builds no way from it" {
    walks 'for n in {"a": ".claude"}.values():' \
          '    for f in glob.glob(os.path.join("src", n, "projects", "*", "*.jsonl")): open(f).read()'
    passed
}

@test "record pieces: a walk that is all told is judged by what it is pointed at alone" {
    walks "${HOME_LINE}" 'NAMES = [".claude", "projects", ".jsonl"]' 'for f in glob.glob("src/*"): open(f).read()'
    passed
}

@test "record pieces: a sentence and a comment spell no way" {
    walks "${HOME_LINE}" 'print("the records are .claude/projects/x.jsonl here")  # ".claude/projects/a.jsonl"' \
          'for n in {"a": "src"}.values():' '    for f in glob.glob(os.path.join(n, "*")): open(f).read()'
    passed
}
