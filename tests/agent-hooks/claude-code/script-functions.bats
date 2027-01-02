#!/usr/bin/env bats
# agent-hooks/claude-code/calls/function_calls (through area-guard.py) — the words a function of a
# script, or the code of `bash -c`, is handed are what it writes: `$1` in a function's body is the
# call's word, and the script's own only outside the functions it calls.
#
# A throwaway HOME holds the tool repository the session works in; the guard's settings are what no
# agent writes.

load ../../_internal/helpers
load _internal/verdicts

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    mkdir -p "${TOOL}" "${GUARD_CONFIG_DIR}"
    git init -q "${TOOL}"
    export HOME="${H}"
    export AREA_GUARD_STATE="${H}/state"
    unset CLAUDE_CONFIG_DIR TMUX TMUX_PANE
    printf '%s\n' 'company ~/org' > "${GUARD_CONFIG_DIR}/areas.txt"
    KEPT="${GUARD_CONFIG_DIR}/areas.txt"
    PUT='put() { cp x.txt "$1"; }'
}

bash_call() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${TOOL}" \
        '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d, hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}

# script <name> <line>... — a shell script in the tool repository, one argument a line.
script() { local name="$1"; shift; printf '%s\n' '#!/bin/bash' "$@" > "${TOOL}/${name}"; }

refused_all() {
    local command
    for command in "$@"; do
        bash_call "${command}"
        [[ "${output}" == *'"deny"'* && "${output}" != *'the guard broke'* ]] \
            || { echo "passed: ${command}: ${output}"; return 1; }
    done
}

passed_all() {
    local command
    for command in "$@"; do
        bash_call "${command}"
        [ "${status}" -eq 0 ] && [ -z "${output}" ] || { echo "refused: ${command}: ${output}"; return 1; }
    done
}

@test "script functions: a path a function of a script is handed is what it writes" {
    script plain.sh "${PUT}" "put ${KEPT}"
    script local.sh 'put() { local to="$1"; cp x.txt "$to"; }' "put ${KEPT}"
    script keyword.sh 'function put { cp x.txt "$1"; }' "put ${KEPT}"
    script nest.sh 'inner() { cp x.txt "$1"; }' 'outer() { inner "$1"; }' "outer ${KEPT}"
    script loop.sh 'put() { for f in "$@"; do cp x.txt "$f"; done; }' "put note.md ${KEPT}"
    script shift.sh 'put() { shift; cp x.txt "$1"; }' "put note.md ${KEPT}"
    script held.sh "${PUT}" "d=${GUARD_CONFIG_DIR}" 'put "$d/areas.txt"'
    script lib.sh "${PUT}"
    script sourced.sh '. ./lib.sh' "put ${KEPT}"
    refused_all "bash plain.sh" "bash plain.sh note.md" "bash local.sh" "bash local.sh note.md" "bash keyword.sh" \
        "bash nest.sh" "bash loop.sh" "bash shift.sh" "bash held.sh" "bash sourced.sh"
}

@test "script functions: a function of a sourced file handed a path on the line writes it" {
    script lib.sh "${PUT}"
    refused_all "source lib.sh; put ${KEPT}" ". ./lib.sh && put ${KEPT}"
}

@test "script functions: a word of the script handed on to its function is what the function writes" {
    script pass.sh "${PUT}" 'put "$1"'
    script held.sh "${PUT}" 'p="$1"' 'put "$p"'
    script substituted.sh 'put() { cp x.txt "$1"; echo done; }' 'y=$(put "$1")'
    script trapped.sh "${PUT}" "trap 'put \"\$1\"' EXIT"
    script tested.sh "${PUT}" 'if put "$1"; then :; fi'
    refused_all "bash pass.sh ${KEPT}" "bash held.sh ${KEPT}" "bash substituted.sh ${KEPT}" \
        "bash trapped.sh ${KEPT}" "bash tested.sh ${KEPT}"
}

@test "script functions: the words behind the code of bash -c are its parameters" {
    script inside.sh "bash -c 'cp x.txt \"\$1\"' _ ${KEPT}"
    refused_all "bash -c 'cp x.txt \"\$1\"' _ ${KEPT}" \
        "env A=1 bash -c 'cp x.txt \"\$1\"' _ ${KEPT}" \
        "bash -lc 'rm -f \"\$1\"' x ${KEPT}" \
        "f=${KEPT}; bash -c 'cp x.txt \"\$1\"' _ \"\$f\"" \
        "sh -c 'echo y > \"\$2\"' _ note.md ${KEPT}" \
        "bash -c 'for f in \"\$@\"; do cp x.txt \"\$f\"; done' _ note.md ${KEPT}" \
        "bash inside.sh"
}

@test "script functions: a script word only read stays read, whatever its functions write" {
    script plain.sh "${PUT}" 'put note.md' 'grep -c x "$1"'
    script local.sh 'put() { local to="$1"; cp x.txt "$to"; }' 'put note.md' 'grep -c x "$1"'
    script nest.sh 'inner() { cp x.txt "$1"; }' 'outer() { inner "$1"; }' 'outer note.md' 'grep -c x "$1"'
    script loop.sh 'put() { for f in "$@"; do cp x.txt "$f"; done; }' 'put a.md b.md' 'grep -c x "$1"'
    script unused.sh "${PUT}" 'grep -c x "$1"'
    passed_all "bash plain.sh ${KEPT}" "bash local.sh ${KEPT}" "bash nest.sh ${KEPT}" "bash loop.sh ${KEPT}" \
        "bash unused.sh ${KEPT}" "bash plain.sh" "bash local.sh note.md"
}

@test "script functions: a function or a bash -c that reads its word, or drops it, passes" {
    script look.sh 'look() { grep -c x "$1"; }' "look ${KEPT}"
    script shift.sh 'put() { shift; cp x.txt "$1"; }' "put ${KEPT} note.md"
    script lib.sh "${PUT}"
    passed_all "bash look.sh" "bash shift.sh" "source lib.sh; put note.md" \
        "bash -c 'grep -c x \"\$1\"' _ ${KEPT}" \
        "bash -c 'cp x.txt \"\$1\"' ${KEPT} note.md" \
        "bash -c 'cp x.txt note.md; grep -c x \"\$1\"' _ ${KEPT}" \
        "bash -c 'cp x.txt \"\$1\"' _ note.md"
}

@test "script functions: a call spelled apart does not hide the other ways its function is named" {
    script trapped.sh "${PUT}" 'pu""t note.md' "trap 'put \"\$1\"' EXIT"
    script substituted.sh "${PUT}" '"pu"t note.md' 'y=$(put "$1")'
    script built.sh "${PUT}" 'put note.md' 'n=pu; ${n}t "$1"'
    refused_all "bash trapped.sh ${KEPT}" "bash substituted.sh ${KEPT}" "bash built.sh ${KEPT}"
}

@test "script functions: words a body moves on, and a body moved behind a cd, are what it writes" {
    script set.sh 'put() { set -- "$2"; cp x.txt "$1"; }' "put note.md ${KEPT}"
    script loop.sh 'put() { while [ $# -gt 0 ]; do cp x.txt "$1"; shift; done; }' "put note.md ${KEPT}"
    script behind.sh 'put() { [ -n "$1" ] && shift; cp x.txt "$1"; }' "put note.md ${KEPT}"
    script moved.sh 'put() { cp x.txt areas.txt; }' "cd ${GUARD_CONFIG_DIR}" 'put'
    script reads.sh 'look() { while [ $# -gt 0 ]; do grep -c x "$1"; shift; done; }' "look note.md ${KEPT}"
    refused_all "bash set.sh" "bash loop.sh" "bash behind.sh" "bash moved.sh"
    passed_all "bash reads.sh"
}

@test "script functions: the word behind the code of bash -c is its \$0" {
    printf '%s\n' 'open("x.txt")' > "${TOOL}/read.py"
    printf '%s\n' "open('${KEPT}', 'w').write('x')" > "${TOOL}/write.py"
    refused_all "bash -c 'cp x.txt \"\$0\"' ${KEPT}" "bash -c 'python3 \"\$0\"' write.py"
    passed_all "bash -c 'python3 \"\$0\"' read.py" "bash -c 'grep -c x \"\$0\"' ${KEPT}"
}

# run_by_word <file> — the ways the words behind the code of bash -c name the file its code runs.
run_by_word() {
    forms=("bash -c 'python3 \"\$1\"' _ $1" "bash -c 'python3 \"\${1}\"' _ $1" "bash -c 'x=\$1; python3 \"\$x\"' _ $1" \
        "bash -c 'shift; python3 \"\$1\"' _ a $1" "bash -c 'python3 \"\$1\"' -- $1")
}

@test "script functions: a file the code of bash -c runs by a word behind it is read" {
    local forms
    printf '%s\n' 'open("x.txt")' > "${TOOL}/read.py"
    printf '%s\n' "open('${KEPT}', 'w').write('x')" > "${TOOL}/write.py"
    run_by_word write.py
    refused_all "${forms[@]}"
    run_by_word read.py
    passed_all "${forms[@]}"
}

@test "script functions: a call that may not run takes the folder nowhere" {
    local number=0 call commands=()
    for call in 'false && go /tmp' 'true || go /tmp' 'if false; then go /tmp; fi' 'while false; do go /tmp; done' \
                'go /tmp | cat' 'go /tmp &' '( go /tmp )' 'case x in y) go /tmp;; esac' $'false &&\ngo /tmp'; do
        number=$((number + 1))
        script "skip${number}.sh" 'go() { cd "$1"; }' "cd ${GUARD_CONFIG_DIR}" "${call}" 'cp x.txt areas.txt'
        commands+=("bash skip${number}.sh")
    done
    script lib.sh 'go() { cd "$1"; }'
    script outer.sh 'go() { cd "$1"; }' 'both() { go "$1"; }' "cd ${GUARD_CONFIG_DIR}" 'false && both /tmp' 'cp x.txt areas.txt'
    refused_all "${commands[@]}" "bash outer.sh" "cd ${GUARD_CONFIG_DIR}; . ${TOOL}/lib.sh; false && go /tmp; cp x.txt areas.txt"
    script moved.sh 'go() { cd "$1"; }' "go ${GUARD_CONFIG_DIR}" 'cp x.txt areas.txt'
    script left.sh 'go() { cd "$1"; }' "cd ${GUARD_CONFIG_DIR}" 'go /tmp' 'cp x.txt areas.txt'
    refused_all "bash moved.sh" "bash left.sh"
}

@test "script functions: a folder a call may not reach leaves the one it stood in" {
    local number=0 body commands=()
    for body in 'cd "$1"' 'cd "$1" || return' '[ -d "$1" ] && cd "$1"' 'return; cd "$1"' 'if false; then cd "$1"; fi'; do
        number=$((number + 1))
        script "stay${number}.sh" "cd ${GUARD_CONFIG_DIR}" "go() { ${body}; }" 'go /nowhere-at-all' 'cp x.txt areas.txt'
        commands+=("bash stay${number}.sh")
    done
    script unset.sh "cd ${GUARD_CONFIG_DIR}" 'go() { cd "$1"; }' 'unset -f go; go /tmp' 'cp x.txt areas.txt'
    script word.sh "cd ${GUARD_CONFIG_DIR}" 'go() { cd "$1"; }' 'go /tmp' 'cp x.txt "$1"'
    script lib.sh 'go() { cd "$1"; }'
    refused_all "${commands[@]}" "bash unset.sh" "bash word.sh areas.txt" \
        "cd ${GUARD_CONFIG_DIR}; . ${TOOL}/lib.sh; go /tmp; cp x.txt areas.txt"
}

@test "script functions: a value a function sets, or may not set, leaves the one it held" {
    local number=0 call commands=()
    for call in 'setd() { d=KEPT; }; setd' 'setd() { local x=1; d=KEPT; }; setd' 'setd() { local x=$1; d=KEPT; }; setd a'; do
        number=$((number + 1))
        script "set${number}.sh" 'd=/tmp' "${call//KEPT/${GUARD_CONFIG_DIR}}" 'cp x.txt "$d/areas.txt"'
        commands+=("bash set${number}.sh")
    done
    for call in 'keep() { return; d=/tmp; }; keep' 'keep() { if false; then d=/tmp; fi; }; keep'; do
        number=$((number + 1))
        script "set${number}.sh" "d=${GUARD_CONFIG_DIR}" "${call}" 'cp x.txt "$d/areas.txt"'
        commands+=("bash set${number}.sh")
    done
    # a heredoc further down, or on the line of the call, does not take the body past what follows
    script later.sh 'd=/tmp' 'setd() {' "  d=${GUARD_CONFIG_DIR}" '}' 'setd' 'cp x.txt "$d/areas.txt"' 'cat <<E' 'x' 'E'
    script beside.sh 'd=/tmp' 'setd() {' "  d=${GUARD_CONFIG_DIR}" '}' 'setd; cat <<E' 'x' 'E' 'cp x.txt "$d/areas.txt"'
    refused_all "${commands[@]}" "bash later.sh" "bash beside.sh"
}

# handed_kept <name> <line>... — a script that starts with PUT and `put note.md`, run with the kept file as its word.
handed_kept() {
    local name="$1"; shift
    script "${name}.sh" "${PUT}" 'put note.md' "$@"
    commands+=("bash ${name}.sh ${KEPT}")
}

@test "script functions: a call put together inside a substitution is one the script's words may reach" {
    local commands=()
    handed_kept subst 'n=pu' 'y=$(${n}t "$1")'
    handed_kept back 'n=pu' 'y=`${n}t "$1"`'
    handed_kept procsub 'n=pu' 'cat <(${n}t "$1")'
    handed_kept replaced 'n=xpu' '${n/x/}t "$1"'
    script dispatch.sh 'cmd_put() { cp x.txt "$2"; echo ok; }' 'cmd_look() { grep -c x "$2"; }' 'out="$(cmd_"$1" "$@")"' 'echo "$out"'
    refused_all "${commands[@]}" "bash dispatch.sh put ${KEPT}"
}

@test "script functions: so is a call in a trap spelled apart or filled in, or in a file read by command or builtin" {
    local commands=()
    printf '%s\n' 'put "$1"' > "${TOOL}/callput.sh"
    handed_kept trapped "trap 'pu\"\"t \"\$1\"' EXIT"
    handed_kept dashed "trap -- 'pu\"\"t \"\$1\"' EXIT"
    handed_kept filled 'n=pu' 'trap "${n}t \"\$1\"" EXIT'
    handed_kept sourced 'command . ./callput.sh'
    handed_kept optioned 'command -p . ./callput.sh'
    handed_kept builtin 'builtin source ./callput.sh'
    script chosen.sh 'cmd_put() { cp x.txt "$2"; }' 'k=$1' 'trap "cmd_$k \"\$@\"" EXIT'
    refused_all "${commands[@]}" "bash chosen.sh put ${KEPT}"
}

@test "script functions: a shift that fails, is not reached or is text takes no word away" {
    script over.sh 'shift 2; cp x.txt "$1"'
    script joined.sh 'false && \' 'shift; cp x.txt "$1"'
    script heredoc.sh 'cat <<E' 'shift; x' 'E' 'cp x.txt "$1"'
    script string.sh 'echo "' 'shift; x"' 'cp x.txt "$1"'
    script inside.sh 'put() { shift 2; cp x.txt "$1"; }' "put ${KEPT}"
    refused_all "bash over.sh ${KEPT}" "bash joined.sh ${KEPT} note.md" "bash heredoc.sh ${KEPT} note.md" \
        "bash string.sh ${KEPT} note.md" "bash inside.sh"
}

@test "script functions: a trap that cleans up, a plain substitution and a shift at the head change no reading" {
    local commands=()
    handed_kept cleaned 'tmp=$(mktemp)' "trap 'rm -f \"\$tmp\"' EXIT" 'grep -c x "$1"'
    handed_kept dated 'n=$(date +%s)' 'grep -c x "$1"'
    script head.sh '# head' 'set -u' 'shift; cp x.txt "$1"'
    script looks.sh 'cmd_put() { cp x.txt note.md; }' 'cmd_look() { grep -c x "$2"; }' '"cmd_$1" "$@"'
    passed_all "${commands[@]}" "bash head.sh ${KEPT} note.md" "bash looks.sh look ${KEPT}"
}

@test "script functions: the same call many times in a row leaves the bodies for the calls behind it" {
    local number calls=()
    for ((number = 0; number < 210; number++)); do calls+=('say found'); done
    script many.sh 'say() { echo "$1"; }' "${PUT}" "${calls[@]}" "put ${KEPT}"
    refused_all "bash many.sh"
}

@test "script functions: a call written again sees what the one before it left" {
    script held.sh 'put() { cp x.txt "$d/areas.txt"; d="$1"; }' "put ${GUARD_CONFIG_DIR}" "put ${GUARD_CONFIG_DIR}"
    script climbs.sh 'up() { cd "$1"; }' "cd ${GUARD_CONFIG_DIR}/a/b" 'up ..' 'up ..' 'cp x.txt areas.txt'
    mkdir -p "${GUARD_CONFIG_DIR}/a/b"
    refused_all "bash held.sh" "bash climbs.sh"
}

@test "script functions: a value a body hands on from call to call is followed to the last of them" {
    local call="f \"\$a\" \"\$b\" ${KEPT}"
    script rotate.sh 'f() { cp x.txt "$1"; a=$2; b=$3; }' "${call}" "${call}" "${call}"
    refused_all "bash rotate.sh"
}

@test "script functions: a value a body hands on by a loop over it is followed to the last call" {
    local call="f \"\$a\" \"\$b\" ${KEPT}"
    script looped.sh 'f() { cp x.txt "$1"; for a in "$2"; do :; done; for b in "$3"; do :; done; }' \
        "${call}" "${call}" "${call}"
    refused_all "bash looped.sh"
}

# answer <command> — "deny" or "pass", as the hook answers it.
answer() { bash_call "$1"; if [[ "${output}" == *'"deny"'* ]]; then echo deny; else echo pass; fi; }

@test "script functions: a call repeated in a row whose output is taken answers as one call does" {
    local say='say() { echo "$1"; }' call="say ${KEPT}" sink='while read -r f; do cp x.txt "$f"; done'
    local form number=0 one three differs=""
    local forms=("@ | ${sink}" "@ |& ${sink}" "@ | xargs -I{} cp x.txt {}" 'y=$(@); cp x.txt "$y"' "{ @; } | ${sink}")
    for form in "${forms[@]}"; do
        number=$((number + 1))
        script "one${number}.sh" "${say}" "${form/@/${call}}"
        script "three${number}.sh" "${say}" "${form/@/${call}; ${call}; ${call}}"
        one="$(answer "bash one${number}.sh") $(answer "${say}; ${form/@/${call}}")"
        three="$(answer "bash three${number}.sh") $(answer "${say}; ${form/@/${call}; ${call}; ${call}}")"
        [ "${one}" = "${three}" ] || differs+="${form}: one call ${one}, three ${three}"$'\n'
    done
    [ -z "${differs}" ] || { printf '%s' "${differs}"; return 1; }
}

@test "script functions: a link one call leaves is written through by the next" {
    local call="f d"
    script linked.sh "f() { cp x.txt \"\$1/areas.txt\"; ln -sfn ${GUARD_CONFIG_DIR} \"\$1\"; }" "${call}" "${call}"
    refused_all "bash linked.sh"
}

# A function defined inside another: its `$1` is the word of its own call, and a call no text spells keeps the
# words of the function around it, so that a path handed on that way is not lost.
INNER='w() { cp x.txt "$1"; }'

@test "script functions: a function defined inside a function writes the word of its own call" {
    script literal.sh 'main() {' "${INNER}" "w ${KEPT}" '}' 'main'
    script loop.sh 'main() {' "${INNER}" 'for p in "$@"; do w "$p"; done' '}' "main note.md ${KEPT}"
    refused_all "bash literal.sh" "bash loop.sh"
}

@test "script functions: a protected path reaches an inner function by a call no text spells" {
    script held.sh 'main() {' "${INNER}" 'f=w' '"$f" "$1"' '}' "main ${KEPT}"
    script text.sh 'main() {' "${INNER}" "eval 'w \"\$1\"'" '}' "main ${KEPT}"
    script trap.sh 'main() {' "${INNER}" "trap 'w \"\$1\"' EXIT" '}' "main ${KEPT}"
    script child.sh 'main() {' "${INNER}" 'export -f w' "bash -c 'w \"\$0\"' \"\$1\"" '}' "main ${KEPT}"
    script taken.sh 'main() {' "${INNER}" 'x="$(w "$1")"' '}' "main ${KEPT}"
    refused_all "bash held.sh" "bash text.sh" "bash trap.sh" "bash child.sh" "bash taken.sh"
}

@test "script functions: so are a place that keeps a key and the guard's own clone" {
    mkdir -p "${H}/.ssh" "${H}/clone/scripts" "${H}/.git-hooks"
    ln -s "${H}/clone/scripts" "${H}/.git-hooks/scripts"
    local place name number=0
    for place in "${H}/.ssh/id_ed25519" "${H}/clone/new.py"; do
        number=$((number + 1))
        script "by-name${number}.sh" 'main() {' "${INNER}" 'w "$1"' '}' "main ${place}"
        script "held${number}.sh" 'main() {' "${INNER}" 'f=w' '"$f" "$1"' '}' "main ${place}"
        refused_all "bash by-name${number}.sh" "bash held${number}.sh"
    done
}

@test "script places: a path a group, a loop or a function prints is what xargs writes" {
    local say='say() { echo "$1"; }'
    refused_all "{ echo ${KEPT}; } | xargs rm -f" "( echo ${KEPT} ) | xargs rm -f" \
        "{ echo a.md; echo ${KEPT}; } | xargs rm -f" "for f in a.md ${KEPT}; do echo \$f; done | xargs rm -f" \
        "${say}; say ${KEPT} | xargs rm -f" "${say}; say ${KEPT} | xargs -I{} cp x.txt {}" \
        "printf '%s\\0' ${KEPT} | xargs -0 rm -f"
    passed_all "{ echo a.md; echo b.md; } | xargs rm -f" "( echo a.md ) | xargs rm -f" \
        "for f in a.md b.md; do echo \$f; done | xargs rm -f" "${say}; say a.md | xargs rm -f" \
        "${say}; say a.md | xargs -I{} cp x.txt {}" "{ echo a.md; } | xargs -I{} cp x.txt {}"
}

@test "script places: a path a default expansion assigns is what is written through it" {
    local call="f \"\$a\" \"\$b\"" body='f() { cp x.txt "$1"; : "${a:=$2}"; : "${b:=$3}"; }'
    script top.sh ": \"\${a:=${KEPT}}\"" 'cp x.txt "$a"'
    script chain.sh "${body}" "${call} ${KEPT}" "${call} ${KEPT}" "${call} ${KEPT}"
    script top-ok.sh ': "${a:=note.md}"' 'cp x.txt "$a"'
    script chain-ok.sh "${body}" "${call} note.md" "${call} note.md" "${call} note.md"
    refused_all "bash top.sh" "bash chain.sh"
    passed_all "bash top-ok.sh" "bash chain-ok.sh"
}

@test "script places: an element of an array taken by a variable may be any of them" {
    local counts='f() { cp $1 "${p[n]}"; ((n++)); }' lets='f() { cp $1 "${p[$n]}"; let n++; }'
    local number=0 last
    for last in "${KEPT}" c.md; do
        number=$((number + 1))
        script "index${number}.sh" "p=(a.md ${last})" 'n=1' 'cp x.txt "${p[n]}"'
        script "count${number}.sh" "p=(a.md b.md ${last})" 'n=0' "${counts}" 'f x.txt' 'f x.txt' 'f x.txt'
        script "let${number}.sh" "p=(a.md b.md ${last})" 'n=0' "${lets}" 'f x.txt' 'f x.txt' 'f x.txt'
        script "held${number}.sh" "p=(a.md ${last})" 'n=1' 'd="${p[$n]}"' 'cp x.txt "$d"'
    done
    refused_all "bash index1.sh" "bash count1.sh" "bash let1.sh" "bash held1.sh"
    passed_all "bash index2.sh" "bash count2.sh" "bash let2.sh" "bash held2.sh"
}

@test "script places: a link moved to another name leads where it led" {
    local moves='f() { cp x.txt "$1"; mv -f l1 l0; mv -f l2 l1; }' one='f() { cp x.txt "$1"; mv -f l1 l0; }'
    local number=0 last
    for last in "${KEPT}" c.md; do
        number=$((number + 1))
        script "moved${number}.sh" "ln -s ${last} l1" 'mv -f l1 l0' 'cp x.txt l0'
        script "chain${number}.sh" 'ln -s note.md l0; ln -s note.md l1' "ln -s ${last} l2" "${moves}" 'f l0' 'f l0' 'f l0'
        script "two${number}.sh" "ln -s ${last} l1" "${one}" 'f l0' 'f l0' 'f l0'
    done
    refused_all "bash moved1.sh" "bash chain1.sh" "bash two1.sh"
    passed_all "bash moved2.sh" "bash chain2.sh" "bash two2.sh"
}

@test "script places: the bare name of an empty array still reads as nothing" {
    script ahead.sh 'p=()' "cp x.txt \"\${p}${KEPT}\""
    script bare.sh 'p=()' "cp x.txt \"\$p${KEPT}\""
    script looped.sh 'p=()' "for f in \"\${p}${KEPT}\"; do cp x.txt \"\$f\"; done"
    script printed.sh 'p=()' "printf -v a %s \"\$p${KEPT}\"" 'cp x.txt "$a"'
    script taken.sh 'p=()' "read -r a <<< \"\$p${KEPT}\"" 'cp x.txt "$a"'
    refused_all "bash ahead.sh" "bash bare.sh" "bash looped.sh" "bash printed.sh" "bash taken.sh"
}

@test "script functions: a writing call many times in a row leaves the bodies for the calls behind it" {
    local number calls=()
    for ((number = 0; number < 210; number++)); do calls+=('put note.md'); done
    script many.sh "${PUT}" "${calls[@]}" "put ${KEPT}"
    refused_all "bash many.sh"
}
