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

@test "walks inside: a folder linked by gln, or by ln with its long option shortened, is read as the one it is linked to" {
    beside_an_area
    from "${H}/out" denied "gln -s ${H}/data; cd data && grep -r x ." "gln -sfn ${H}/data; grep -r x data/held" \
        "ln --sy ${H}/data; cd data && grep -r x ." "ln --symb ${H}/data; grep -r x data/held" \
        "ln --sy --target=. ${H}/data; cd data && grep -r x ." "gln --sy -t . ${H}/data; (cd data; grep -r x .)" \
        "gln --sym ${H}/data later; cd later && grep -r x ."
    from "${H}/out" passed "gln -s ${H}/data/plain; cd plain && grep -r x ." "ln --sy ${H}/data/plain; cd plain && grep -r x ." \
        "ln --sy --target=. ${H}/data/plain; cd plain && grep -r x ." "gln -s ${H}/data/plain later; cd later && grep -r x ."
}

@test "walks inside: a link is one wherever its ln stands, and with its name left out" {
    beside_an_area
    from "${H}/out" denied "ln -s ${H}/data; cd data && grep -r x ." "ln -s ${H}/data; grep -r x data/held" \
        "cd /tmp; cd ${H}/out && ln -s ${H}/data; cd data && grep -r x ." \
        "if true; then ln -s ${H}/data later; fi; cd later && grep -r x ." \
        "for i in 1; do ln -s ${H}/data later; done; grep -r x later/held" \
        "true && { ln -s ${H}/data later; }; cd later && grep -r x ."
    from "${H}/out" passed "ln -s ${H}/data/plain; cd plain && grep -r x ." "if true; then ln -s ${H}/out later; fi; grep -r x later"
}

@test "walks inside: names a find picks are read where a later command takes them to open" {
    beside_an_area
    local pick="find ${H}/data -type f -name '*.md'"
    from "${H}/out" denied "${pick} | while read f; do cat \"\$f\"; done" "while read f; do cat \"\$f\"; done < <(${pick})" \
        "while read -r f; do head \"\$f\"; done < <(${pick})" "xargs cat < <(${pick})" "for f in \$(${pick}); do cat \"\$f\"; done" \
        "mapfile -t files < <(${pick}); cat \"\${files[@]}\""
    from "${H}/out" passed "${pick}" "${pick} | wc -l" "cat <(${pick})" "read answer; ${pick}" \
        "while read f; do cat \"\$f\"; done < <(find ${H}/out -name x)" \
        "printf 'a\\n' | while read c; do echo \"\$c\"; done; ${pick} | head -3" \
        "d=\$(dirname \"\$(${pick} | head -1)\"); echo 'cache read'"
}

# The session has read inside the client and stands in the public repository: a `cd` inside a `<( ... )` that
# `xargs` takes its arguments from moves nothing of the line.
@test "walks inside: a cd in the substitution xargs takes its arguments from leaves the line where it stood" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    local listed="xargs -a <(cd ${CASE_REPO} && ls)"
    from "${PERSONAL}" denied "${listed} git push origin" "${listed} true; git push" "${listed} true && git push" \
        "${listed} true; git commit -m x" "${listed} true; echo y > leak.txt" \
        "${listed} true; cp ${CASE}/received/memo.md leak.md"
}

# The session has read inside the client and stands in its repository: macOS's /bin/bash takes a `<( ... )`
# after the folder for a spare word of `cd` and moves, to the public repository, and pushes from there. A later
# bash refuses the `cd`; the guard reads it as made under either.
@test "walks inside: a <( ) after the folder of a cd does not keep the line from moving" {
    read_case
    origin "${CASE_REPO}" acme/pipeline
    seed_visibility acme/pipeline private
    if /bin/bash -c '[ "${BASH_VERSINFO[0]}" -lt 4 ]'; then
        [ "$(/bin/bash -c "cd '${PERSONAL}' <(true); pwd -P")" = "$(cd "${PERSONAL}" && pwd -P)" ]
    fi
    from "${CASE_REPO}" denied "/bin/bash -c \"cd ${PERSONAL} <(true); git push\"" \
        "/bin/bash -c \"cd ${PERSONAL} >(cat); git push\"" "/bin/bash -c \"pushd ${PERSONAL} <(true); git push\"" \
        "cd ${PERSONAL} <(true) && git push" "cd ${PERSONAL} <(true); git push"
}

@test "walks inside: a folder a find walks is read when a substitution hands its names to a program that opens them" {
    beside_an_area
    local data="${H}/data" plain="${H}/data/plain"
    from "${H}/out" denied "grep -l y \$(find ${data} -name x)" "grep -l y \`find ${data} -name x\`" \
        "cat \$(find ${data} -name x)" "cat \"\$(find ${data} -name x)\"" "wc -l \$(find ${data} -name x)" \
        "head -n 1 \$(find ${data} -name x)" "sort \$(find ${data} -name x)" "python3 run.py \$(find ${data} -name x)" \
        "diff \$(find ${data} -name x) /dev/null" "jq . \$(find ${data} -path '*/held/*' -name '*.json')" \
        "grep -l y --include-from=\$(find ${data} -name x) ${H}/out" "ls -R \$(find ${data} -name x)" \
        "cat \$(ls ${data}/*)" "find ${data} -name x | xargs grep y" "find ${data} | xargs grep y"
    from "${H}/out" passed "grep -l y \$(find ${plain} -name x)" "cat \`find ${plain} -name x\`" \
        "wc -l \$(find ${plain} -name x)" "ls \$(find ${data} -name x)" "echo \$(find ${data} -name x)" \
        "printf '%s\\n' \$(find ${data} -name x)" "files=\$(find ${data} -name x)" "export files=\$(find ${data} -name x)" \
        "basename \$(find ${data} -name x)" "grep -l y <(find ${data} -name x)" "grep -l y ${plain}/base" \
        "find ${data} -name x"
}

@test "walks inside: the names a find by a name puts in a variable are read where a later program opens them" {
    beside_an_area
    local data="${H}/data" plain="${H}/data/plain" pick="\$(find ${H}/data -name a)"
    from "${H}/out" denied "x=${pick}; grep y \$x" "x=${pick}; cat \"\$x\"" "x=\"${pick}\"; cat \${x}" \
        "files=( ${pick} ); grep y \"\${files[@]}\"" "export x=${pick}; bash -c 'cat \$x'" \
        "x=\`find ${data} -name a\`; head -n 1 \$x" "x=${pick}; y=\"\$x\"; cat \$y" "x=${pick}; for f in \$x; do cat \"\$f\"; done" \
        "x=${pick}
cat \$x" "local x=${pick}; python3 run.py \$x" "x=${pick}; ./echo \$x" "x=${pick}; /bin/echo \$x" "x=${pick}; /bin/ls \$x" "x=${pick}; true && cat \$x" "declare -a x=( ${pick} ); cat \"\${x[@]}\""
    from "${H}/out" passed "x=${pick}" "x=${pick}; echo \$x" "x=${pick}; echo \"\$x\" | wc -w" "x=${pick}; ls \$x" \
        "x=${pick}; printf '%s\\n' \$x" "x=${pick}; [ -n \"\$x\" ] && echo here" "x=${pick}; cat other.md" \
        "x=\$(find ${plain} -name a); cat \$x" "x=\$(date); cat \$x" "files=( ${pick} ); echo \"\${files[@]}\"" \
        "x=${pick}; x=other; echo \$x" "x=1; cat \$x"
}

@test "walks inside: the refusal of a find by a name carried to a program says how to write it so it passes" {
    beside_an_area
    bash_in "${H}/out" "x=\$(find ${H}/data -name a); grep y \$x"
    denied
    [[ "${output}" == *"walk the folder of your own area"* ]]
    bash_in "${H}/out" "find ${H}/data -name a | xargs grep y"
    [[ "${output}" == *"walk the folder of your own area"* ]]
    bash_in "${H}/out" "grep -r y ${H}/data"
    denied
    [[ "${output}" != *"walk the folder of your own area"* ]]
}
