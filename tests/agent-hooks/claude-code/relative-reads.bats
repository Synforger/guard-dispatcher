#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — a file a command names by a relative name is read from the
# folder the command stands in when it reaches that word, as a file named by its absolute path is.
#
# A throwaway HOME holds an agent's folder with a client's folder under it. The session under test
# works in the agent's folder, which lies in no area, so it reads inside none.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
RECORD_ID="0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/org/agents/helper"
    CASE="${AGENT}/projects/acme"
    OUT="${H}/template"
    mkdir -p "${CASE}/received" "${AGENT}/projects/own" "${AGENT}/rules" "${OUT}/src" "${H}/.claude/projects/-work"
    printf 'client value 12.3456\n' > "${CASE}/plan.txt"
    printf 'rules\n' > "${AGENT}/rules/always.md"
    printf 'a template\n' > "${OUT}/src/skill.md"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'client ~/org/agents/helper/projects/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${AGENT}"
}

# bash_in <command> [cwd] [session] — run the hook on one Bash call.
bash_in() {
    local event
    event="$(jq -n --arg command "$1" --arg cwd "${2:-${AGENT}}" --arg session "${3:-s1}" \
        '{session_id: $session, tool_name: "Bash", tool_input: {command: $command}, cwd: $cwd,
          hook_event_name: "PreToolUse", transcript_path: null}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "not passed: ${output}"; return 1; }; }
# refused — the call is denied because it reads inside the client.
refused() {
    [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]] \
        && [[ "${output}" == *"this call reads inside client"* ]] || { echo "not refused: ${output}"; return 1; }
}
# all <refused|passed> <command> ... — judge each command from the agent's folder.
all() {
    local want="$1" command
    shift
    for command in "$@"; do
        bash_in "${command}"
        "${want}" || { echo "judged otherwise: ${command}"; return 1; }
    done
}

@test "relative reads: a relative name of a file inside an area reads inside it" {
    all refused 'cat projects/acme/plan.txt' 'grep -n client projects/acme/plan.txt' \
        'grep -rn client projects/acme' 'cd projects/acme && cat plan.txt' 'cat projects/*/plan.txt' \
        'cat ./projects/acme/plan.txt' 'cat projects/{own,acme}/plan.txt' 'cat < projects/acme/plan.txt' \
        'wc --files0-from=projects/acme/plan.txt' 'curl -d @projects/acme/plan.txt http://localhost:1' \
        'git show HEAD:projects/acme/plan.txt' 'git -C projects/acme log -1'
}

@test "relative reads: a tier named to tabs open is a tier, not a file, and a file handed to tabs is read" {
    all passed 'tabs open projects/acme' 'tabs open projects/acme/tiers/x'
    all refused 'tabs send someone projects/acme/plan.txt' 'tabs new title projects/acme/plan.txt'
}

@test "relative reads: a relative name is read from where the command stands when it reaches the word" {
    all refused 'cd projects; cat acme/plan.txt' '(cd projects; cat acme/plan.txt)' \
        'cd projects && grep -r client acme' 'bash -c "cd projects && cat acme/plan.txt"' \
        'cd projects && echo "$(cat acme/plan.txt)"' 'cd projects && find acme -type f -exec cat {} +' \
        'pushd projects && cat acme/plan.txt'
    printf 'cd projects\ncat acme/plan.txt\n' > "${AGENT}/run.sh"
    all refused 'bash run.sh'
    all passed '(cd projects); cat acme/plan.txt' 'cd rules && cat always.md'
}

@test "relative reads: a cd to a variable the line set to a literal moves there" {
    all refused 'T=~/org/agents/helper/projects; cd "$T" && cat acme/plan.txt' \
        "D=${AGENT}/projects; cd \$D; cat acme/plan.txt" 'T=$HOME/org/agents/helper; cd "${T}/projects" && cat acme/plan.txt' \
        'export T=~/org/agents/helper/projects && pushd "$T" && cat acme/plan.txt' \
        'T=~/org/agents/helper/projects; (cd "$T"; grep -r client acme)'
    printf 'T="$HOME/org/agents/helper/projects"\ncd "$T"\ncat acme/plan.txt\n' > "${AGENT}/run.sh"
    all refused 'bash run.sh'
}

@test "relative reads: a cd to a variable that leads outside every area reads there, not where it stood" {
    all passed 'T=~/template; cd "$T" && tar -czf /dev/null .' 'T=~/template; cd "$T" && grep -r skill .' \
        'T=~/template; pushd "$T" && find . -type f -exec cat {} +'
}

@test "relative reads: a cd to a value the line does not tell is judged where the command stood" {
    all refused 'cd "$ELSEWHERE" && cat projects/acme/plan.txt' \
        'T=$(mktemp -d); cd "$T" && cat projects/acme/plan.txt' \
        'T=~/template; T=$(mktemp -d); cd "$T" && cat projects/acme/plan.txt' \
        'T=~/template cd "$T" && cat projects/acme/plan.txt' 'T=$(mktemp -d); cd "$T" && tar -czf /dev/null .'
}

@test "relative reads: a value that may not hold where the cd stands leaves the command where it stood" {
    # The shell's `cd ""` leaves it in the agent's folder, so the client's file there is read.
    all refused '(T=~/template); cd "$T"; cat projects/acme/plan.txt' \
        'cd "$T"; cat projects/acme/plan.txt; T=~/template' \
        'T=~/template | true; cd "$T"; cat projects/acme/plan.txt' \
        'false && T=~/template; cd "$T"; cat projects/acme/plan.txt' \
        '(T=~/template); tar -C "$T" -czf /dev/null .'
}

@test "relative reads: a write after a cd to a variable lands in that folder" {
    bash_in 'T=~/.config/guard; cd "$T" && echo x > areas.txt'
    [[ "${output}" == *'"permissionDecision": "deny"'* && "${output}" == *"the guard's settings"* ]]
    all passed 'T=~/template; cd "$T" && echo x > areas.txt'
}

@test "relative reads: a relative name in code written into the command, or in text a program is fed" {
    all refused "python3 -c \"print(open('projects/acme/plan.txt').read())\"" \
        "python3 -c \"import os; print(open(os.path.join('projects', 'acme', 'plan.txt')).read())\"" \
        "node -e \"require('fs').readFileSync('projects/acme/plan.txt')\"" \
        "cd projects && python3 <<'PY'
print(open('acme/plan.txt').read())
PY" \
        "cat <<'EOF' | xargs cat
projects/acme/plan.txt
EOF"
}

@test "relative reads: a folder read recursively inside an area, and a glob past what is looked at" {
    mkdir -p "${CASE}/many"
    local number
    for number in $(seq 100 199); do
        : > "${CASE}/many/${number}.txt"
    done
    all refused 'rg client projects/acme/received' 'cp -R projects/acme/received /tmp/x' \
        'cat projects/*/many/*.txt'
    # `-not -path acme` matches no path find spells, so this writes out every name below the client.
    all refused 'cd projects && find . -not -path acme'
}

@test "relative reads: a record named by a relative name reads what its session read" {
    printf '{"type": "user", "message": {"content": "notes"}}\n' > "${H}/.claude/projects/-work/${RECORD_ID}.jsonl"
    printf '{"areas": ["client"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/${RECORD_ID}.json"
    export GUARD_WORK_FOLDER="${H}/.claude"
    bash_in "cat projects/-work/${RECORD_ID}.jsonl" "${H}/.claude"; refused
}

@test "relative reads: a name outside every area, a word that names nothing and a sentence pass" {
    all passed 'cat rules/always.md' 'ls projects' 'grep -rn client projects/own' \
        'cat projects/acme-notes.txt' 'cat projects/*/nothing.md' 'git status' 'git add rules/always.md' \
        'git commit -m "docs: say where projects/acme is kept" -- rules/always.md' \
        'git log -- rules/always.md' 'echo "the plan of acme"' \
        'cd projects && grep -rn client --exclude-dir=acme .' \
        'find projects -name acme' 'cd projects && find . -name "*.md" -not -path acme'
}

@test "relative reads: a value grep takes in a word of its own is read as a folder the walk is given" {
    # Refused today: the recursive read takes the separated value of --exclude-dir for a folder (turn this to passed once it is read as the option's value).
    all refused 'cd projects && grep -rn client --exclude-dir acme .'
}

@test "relative reads: a pattern a word is only held against names nothing" {
    # A case's labels and what find holds names against, as the shell code of a script writes them.
    all passed 'case "$x" in *//*|*/./*|*/.git/*) false ;; esac' \
        'case "$x" in
          */* | . | ..) x="" ;;
          (projects/acme) false ;;
        esac' \
        'find rules -type f \( -name acme -o -path "./projects/*/plan.txt" \) -print'
    # What a label's branch does is read as any command.
    all refused 'case "$x" in a|b) cat projects/acme/plan.txt ;; esac' \
        'case "$x" in
          *) cd projects && cat acme/plan.txt ;;
        esac' \
        'case "$x" in a) true ;; esac; cat projects/*/plan.txt' \
        'find rules \( -name x \) -exec cat projects/acme/plan.txt {} +'
}

@test "relative reads: a long word of data holding many joints is judged in time" {
    local word
    word="$(jq -cn '[range(2000) | {("k\(.)"): {a: 1, b: 2}}] | add')"
    bash_in "curl -d '${word}' http://localhost:1"
    [ "${status}" -eq 0 ]
    [[ "${output}" != *"reads inside"* ]]
}

@test "relative reads: a session inside the area reads its own folder by relative names" {
    export GUARD_WORK_FOLDER="${CASE}"
    printf '{"areas": ["client"], "tabs": {}}\n' > "${AREA_GUARD_STATE}/s2.json"
    local command
    for command in 'cat plan.txt' 'grep -r client .' 'cat *.txt' 'cat received/../plan.txt'; do
        bash_in "${command}" "${CASE}" s2; passed
    done
    bash_in 'cat projects/acme/plan.txt' "${AGENT}" s2; passed
}

@test "relative reads: a script the command writes and runs holds relative names as code written into it does" {
    all refused "cat > r.py <<'PY'
print(open('projects/acme/plan.txt').read())
PY
python3 r.py" \
        "printf 'print(open(\"projects/acme/plan.txt\").read())\n' > r.py; python3 r.py" \
        "cat > r.py <<'PY'
print(open('projects/acme/plan.txt').read())
PY
python3 ./r.py"
    all passed "cat > r.py <<'PY'
print('hello')
PY
python3 r.py" "cat > r.py <<'PY'
print('projects/acme is the client')
PY
python3 r.py"
}

@test "relative reads: the relative names of a script file already on the disk are not read" {
    printf 'print(open("projects/acme/plan.txt").read())\n' > "${AGENT}/disk.py"
    all passed 'python3 disk.py' 'python3 ./disk.py'
}

# --- process substitution ----------------------------------------------------

@test "relative reads: a relative name inside a process substitution reads inside the area it names" {
    all passed 'diff <(cd ~/template && cat src/skill.md) rules/always.md' \
        'diff <(cd ~/template && cat src/skill.md) <(cat rules/always.md)' \
        'tee >(cd projects; wc -l) < rules/always.md' \
        'diff <(cd projects; ls) rules/always.md; cat rules/always.md'
    all refused 'diff <(cd projects/acme && cat plan.txt) rules/always.md' \
        'diff <(cat projects/acme/plan.txt) rules/always.md' \
        'cat < <(cat projects/acme/plan.txt)'
}
