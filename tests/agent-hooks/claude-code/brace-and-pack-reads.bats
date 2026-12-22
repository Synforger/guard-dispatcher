#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py — a file a command names with braces the shell expands, and
# what a program that packs or copies takes from the folder it was moved to, are read as files named
# by their full paths are.
#
# A throwaway HOME holds an agent's folder with two client folders under it, and a folder in no area
# beside it. `s1` works in the agent's folder, which lies in no area; `s2` works in a client folder.
# What a command writes goes to /dev/null or into that client folder, so both may write it.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    AGENT="${H}/org/agents/helper"
    P="${AGENT}/projects"
    CASE="${P}/acme"
    OUT="${H}/template"
    mkdir -p "${CASE}/received" "${P}/case2" "${P}/own" "${AGENT}/rules" "${OUT}/src" "${H}/work"
    printf 'client value 12.3456\n' > "${CASE}/plan.txt"
    printf 'client value 65.4321\n' > "${P}/case2/plan.txt"
    printf 'ours\n' > "${P}/own/plan.txt"
    printf 'rules\n' > "${AGENT}/rules/always.md"
    printf 'a template\n' > "${OUT}/src/skill.md"
    printf 'src\n' > "${OUT}/list.txt"

    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL PWA_SID
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'client ~/org/agents/helper/projects/acme\nclient ~/org/agents/helper/projects/case2\n' \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${AGENT}"
}

# bash_in <command> <session> — run the hook on one Bash call from the agent's folder.
bash_in() {
    local event
    event="$(jq -n --arg command "$1" --arg cwd "${AGENT}" --arg session "$2" \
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

# outsider_is_refused <command> ... — a session that may not read the area is refused each.
outsider_is_refused() {
    local command failed=0
    for command in "$@"; do
        bash_in "${command}" s1
        refused > /dev/null || { echo "passed the outsider: ${command}"; failed=1; }
    done
    return "${failed}"
}
# reader_passes <command> ... — a session that works in the area runs each.
reader_passes() {
    local command failed=0
    for command in "$@"; do
        GUARD_WORK_FOLDER="${CASE}" bash_in "${command}" s2
        passed > /dev/null || { echo "refused the reader: ${command}: ${output}"; failed=1; }
    done
    return "${failed}"
}
# outsider_passes <command> ... — the same shapes where they touch no area.
outsider_passes() {
    local command failed=0
    for command in "$@"; do
        bash_in "${command}" s1
        passed > /dev/null || { echo "refused the outsider: ${command}: ${output}"; failed=1; }
    done
    return "${failed}"
}

@test "brace reads: braces in an absolute path name what the shell makes of them" {
    local commands=(
        "cat ${P}/{own,acme}/plan.txt"
        "cat ${P}/{acme,own}/plan.txt"
        'cat ~/org/agents/helper/projects/{acme,own}/plan.txt'
        'cat ~/{org/agents/helper/projects/acme,template}/plan.txt'
        'cat $HOME/org/agents/helper/projects/{own,acme}/plan.txt'
        'cat ${HOME}/org/agents/helper/projects/{own,acme}/plan.txt'
        'cat "$HOME"/org/agents/helper/projects/{own,acme}/plan.txt'
        'cat "$HOME/org/agents/helper/projects/"{own,acme}/plan.txt'
        '{ cat ~/template/list.txt; cat {~/template,~/org/agents/helper/projects/acme}/plan.txt; }'
        "cat ${P}/{own,{x,acme}}/plan.txt"
        "cat ${P}/case{1..3}/plan.txt"
        "cat ${P}/acm{d..f}/plan.txt"
        "cat < ${P}/{own,acme}/plan.txt"
        "wc --files0-from=${P}/{own,acme}/plan.txt"
        "bash -c 'cat ${P}/{own,acme}/plan.txt'"
        "echo \"\$(cat ${P}/{own,acme}/plan.txt)\""
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "brace reads: braces in a relative path, from where the command stands" {
    local commands=(
        'cat projects/{own,acme}/plan.txt'
        'cd projects && cat {own,acme}/plan.txt'
        'cd projects && cat {own,{x,acme}}/plan.txt'
        'cd projects && cat case{1..3}/plan.txt'
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "brace reads: a folder above an area, spelled with braces, is walked as the folder is" {
    local commands=(
        'grep -r value ~/{org,template}'
        'tar -cf /dev/null ~/{template,org}'
        'cd ~ && tar -cf /dev/null {template,org}'
        'tar -C ~ -cf /dev/null {template,org}'
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "brace reads: braces that name nothing inside an area pass" {
    outsider_passes "cat ${P}/{own,other}/plan.txt" 'cat ~/{template,work}/src/skill.md' \
        'grep -r value ~/{template,work}' 'cd projects && cat {own,other}/plan.txt' \
        'echo {1..3} {a,b}' 'find rules -name "*.md" -exec cat {} +'
}

@test "pack reads: tar takes a name from the folder -C moves it to" {
    local commands=(
        "tar -C ${P} -czf /dev/null acme"
        'tar -C ~/org/agents/helper/projects -czf /dev/null acme'
        'tar -C ~ -czf /dev/null org'
        "cd rules && tar -C ../projects -czf /dev/null acme"
        'cd ~/template && tar -C .. -czf /dev/null org'
        "tar -czf /dev/null -C ${P} acme"
        "tar czfC /dev/null ${P} acme"
        "tar -C${P} -cf /dev/null acme"
        "tar --directory=${P} -cf /dev/null acme"
        "tar --directory ${P} -cf /dev/null acme"
        'tar --directory=~ -cf /dev/null org'
        "tar -C ${P} -cf /dev/null acme/plan.txt"
        "tar -C ${H}/org/agents -cf /dev/null helper/projects/acme/plan.txt"
        "tar -C ${P} -cf /dev/null {own,acme}"
        "tar -C ${P} -cf /dev/null -- acme"
        "bash -c 'tar -C ${P} -cf /dev/null acme'"
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "pack reads: each -C moves tar for the words after it, from where the one before left it" {
    local commands=(
        "tar -cf /dev/null -C ${OUT} src -C ${H} org"
        "tar -cf /dev/null -C ${H} org -C ${OUT} src"
        "tar -cf /dev/null -C ${H} template -C org agents"
        "tar -cf /dev/null -C ${H}/org -C agents/helper/projects acme/plan.txt"
        "tar -C ${OUT} -cf /dev/null src -C ${P} acme"
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "pack reads: -C to a variable the line set to a literal moves tar to that folder" {
    outsider_passes "T=${OUT}; tar -C \"\$T\" -czf /dev/null ." 'T=~/template; tar -C "${T}" -cf /dev/null .' \
        'T="$HOME/template"; tar -C $T -cf /dev/null .' 'export T=~/template && tar --directory="$T" -cf /dev/null .' \
        'T=~/template; tar --directory "$T/src" -cf /dev/null .'
}

@test "pack reads: -C to a variable that leads into an area reads there" {
    local commands=(
        'T=~/org/agents/helper/projects/acme; tar -C "$T" -czf /dev/null .'
        'T=~/org/agents/helper/projects; tar -C "$T" -czf /dev/null acme'
        'T=$HOME/org/agents/helper; tar -C "$T/projects" -cf /dev/null acme/plan.txt'
        'T=~/org; tar --directory="${T}/agents/helper/projects" -cf /dev/null acme'
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "pack reads: -C to a value the line does not tell leaves tar where it stood" {
    # The agent's folder, above the client: what tar may pack from there is read.
    outsider_is_refused 'T=$(mktemp -d); tar -C "$T" -czf /dev/null .' 'tar -C "$ELSEWHERE" -czf /dev/null .' \
        'T=~/template; T=$(mktemp -d); tar -C "$T" -czf /dev/null .' \
        'T=~/template; read -r T; tar -C "$T" -czf /dev/null .' 'T=~/template tar -C "$T" -czf /dev/null .'
}

@test "pack reads: -C takes a variable a script set on a line before" {
    printf 'T="$HOME/template"\ntar -C "$T" -czf /dev/null .\n' > "${H}/work/pack-outside.sh"
    printf 'T="$HOME/org/agents/helper/projects"\ntar -C "$T" -czf /dev/null acme\n' > "${H}/work/pack-inside.sh"
    outsider_passes "bash ${H}/work/pack-outside.sh"
    outsider_is_refused "bash ${H}/work/pack-inside.sh"
}

@test "pack reads: every way of asking tar to pack, under each of its names" {
    local commands=(
        'tar --create --file=/dev/null ~/org'
        'tar --create -f /dev/null ~/org'
        'tar -v --create -f /dev/null ~/org'
        'tar -f /dev/null -c ~/org'
        'tar --append -f /dev/null ~/org'
        'bsdtar -czf /dev/null ~/org'
        'gtar -czf /dev/null ~/org'
        'bsdtar -C ~ -czf /dev/null org'
        'gtar --directory=~ --create --file=/dev/null org'
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "pack reads: zip, ditto, rsync, cp, cpio and pax take what lies under a folder above an area" {
    local to="${CASE}/received/copy"
    local commands=(
        'zip -r /dev/null ~/org'
        'zip --recurse-paths /dev/null ~/org'
        'cd ~ && zip -qr /dev/null org'
        'zip -r -e /dev/null ~/org'
        "ditto ~/org ${to}"
        'ditto -c -k ~/org /dev/null'
        "rsync -r ~/org/ ${to}/"
        "rsync -a ~/org ${to}"
        "rsync -a -C ~/org ${to}"
        "rsync -a -x ~/org ${to}"
        "cp -R -f ~/org ${to}"
        'find ~/org -type f | cpio -o > /dev/null'
        'cd ~ && find org -print0 | /usr/bin/cpio -o0 > /dev/null'
        'find ~/org | bsdcpio -o > /dev/null'
        'pax -w -f /dev/null ~/org'
        'pax -wf /dev/null ~/org'
        'cd ~ && pax -w org > /dev/null'
        'find ~/org | pax -w -f /dev/null'
        'find ~/org | tar -cf /dev/null -T -'
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
}

@test "pack reads: the same shapes pass where they touch no area" {
    local to="${H}/work/copy"
    outsider_passes 'tar -C /tmp -czf /dev/null y' "tar -C ${OUT} -czf /dev/null src" \
        "tar --directory=${OUT} -cf /dev/null src" "tar -cf /dev/null -C ${OUT} src -C ${H}/work ." \
        'cd ~/template && tar -C .. -cf /dev/null template' "tar -C ${OUT} -cf /dev/null org" \
        'tar --create --file=/dev/null ~/template' 'bsdtar -czf /dev/null ~/template' 'gtar -czf /dev/null ~/template' \
        'tar -czf /dev/null -T ~/template/list.txt' 'tar -tzf ~/template/old.tgz' "tar -xzf ~/template/old.tgz -C ${OUT}" \
        'zip -r /dev/null ~/template' "ditto ~/template ${to}" "rsync -a -C ~/template/ ${to}/" \
        "cp -R -f ~/template ${to}" 'find ~/template -type f | cpio -o > /dev/null' 'cpio -i < /dev/null' \
        'pax -w -f /dev/null ~/template' 'pax -f ~/template/old.pax''find ~/template | pax -w -f /dev/null' \
        'find ~/org -name "*.txt" | wc -l'
}

@test "brace and pack reads: a brace range of a billion words is judged at once" {
    # brace_expanded alone, timed: the whole hook's time moves with the machine's load.
    run python3 - "${HOOK}" <<'PY'
import importlib.machinery, importlib.util, sys, time
loader = importlib.machinery.SourceFileLoader("area_guard", sys.argv[1])
spec = importlib.util.spec_from_loader("area_guard", loader)
guard = importlib.util.module_from_spec(spec)
loader.exec_module(guard)
began = time.monotonic()
words = guard.brace_expanded("plan{1..1000000000}.txt")
print(len(words), words[0], words[-1], f"{time.monotonic() - began:.3f}")
PY
    [ "${status}" -eq 0 ]
    read -r count first last took <<< "${output}"
    [ "${count}" -eq 257 ] && [ "${first}" = "plan1.txt" ] && [ "${last}" = "plan{1..1000000000}.txt" ]
    awk -v took="${took}" 'BEGIN { exit !(took < 1) }'
    outsider_is_refused 'cat ~/org/agents/helper/projects/acme/plan{1..1000000000}.txt'
}

@test "pack reads: a folder a glob names, handed to a program that takes it whole, is read with what lies inside" {
    local commands=(
        "grep -r value ${AGENT}/*"
        "cd ${AGENT} && grep -r value proj*"
        "rg value ${AGENT}/proj?cts"
        "cp -R ${AGENT}/proj* /dev/null"
        "tar -czf /dev/null ${AGENT}/proj*"
        "tar -C ${AGENT} -czf /dev/null proj*"
    )
    outsider_is_refused "${commands[@]}"
    reader_passes "${commands[@]}"
    outsider_passes "grep -r template ${OUT}/*" "cp -R ${OUT}/s* /dev/null"
}
