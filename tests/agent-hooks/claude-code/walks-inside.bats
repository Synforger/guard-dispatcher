#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: the walks a command line does inside a word or a `<( ... )`, after a
# `cd` that may not have run, and into a folder the line itself makes.
# The fixtures are in _internal/area-guard.bash, shared with area-guard.bats and its sibling files.

load ../../_internal/helpers
load _internal/area-guard

# `~/data` holds an area; the command stands in `~/out`, in none.
beside_an_area() {
    mkdir -p "${H}/data/held" "${H}/data/plain/base" "${H}/out"
    printf 'x\n' > "${H}/data/held/memo.md"
    printf 'held ~/data/held\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    export GUARD_WORK_FOLDER="${PERSONAL}"
}

# from <folder> <denied|passed> <command>... — each command, run from the folder, is judged so.
from() {
    local folder="$1" want="$2" command wrong=0
    shift 2
    for command in "$@"; do
        bash_in "${folder}" "${command}"
        "${want}" || { echo "not ${want}: ${command}: ${output}"; wrong=1; }
    done
    [ "${wrong}" -eq 0 ]
}

@test "walks inside: what runs inside a <( ) or a quoted substitution is read as a walk" {
    beside_an_area
    local data="${H}/data"
    from "${H}/out" denied "cat <(grep -r x ${data})" "cat <(cd ${data} && find .)" "cat <(cd ${data} && find . -type f)" \
        "cat <(cd ${data} && find . -type f -exec cat {} +)" "grep x <(find ${data} -type f | xargs cat)" \
        "echo \"\$(grep -r x ${data})\"" "x=\"\$(cd ${data} && find . -type f)\"" "echo \"\`grep -r x ${data}\`\"" \
        "echo \`grep -r x ${data}\`"
    from "${H}/out" passed "echo 'cat <(grep -r x ${data})'" "echo '\$(grep -r x ${data})'" "cat <(grep -r x ${H}/out)" \
        "diff <(cd ${data}/plain/base && find . -type f) /dev/null" "echo \"\$(date)\""
}

@test "walks inside: after a cd that may not have run, the folder before it is read too" {
    beside_an_area
    from "${H}/data" denied "false && cd ${H}/out; find . -type f -exec cat {} +" "false && cd ${H}/out && true; grep -r x ." \
        "true && cd ${H}/data/plain; grep -r x ." "xargs -a <(cd ${H}/out && find .) cat" \
        "xargs -a <(cd ${H}/out && find .) cat; grep -r x ."
    from "${H}/data" passed "cd ${H}/data/plain; grep -r x ." "true && cd ${H}/data/plain && grep -r x ." \
        "cd ${H}/data/plain || exit 1; grep -r x ."
}

@test "walks inside: a folder the line links is read as the one it is linked to" {
    beside_an_area
    from "${H}/out" denied "ln -s ${H}/data later; cd later && grep -r x ." \
        "ln -s ${H}/data later && cd later && find . -type f -exec cat {} +" "ln -s ${H}/data later; grep -r x later/held" \
        "ln -sfn ${H}/data later; (cd later; grep -r x .)"
    from "${H}/out" passed "ln -s ${H}/data/plain later; cd later && grep -r x ." "mkdir -p later && cd later && grep -r x ." \
        "( cd later; grep -r x . )"
}
