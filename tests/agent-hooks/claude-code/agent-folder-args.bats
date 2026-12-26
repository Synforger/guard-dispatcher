#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a path into an agent's folder in a command that reaches no area (it writes none,
# is no part of a pipe, a group or a loop, and leaves nothing behind for the commands after it) is no word written into
# an area; the same path in a command that writes there, or in text, stays held.
# The fixtures are in _internal/area-guard.bash and _internal/agent-words.bash.

load ../../_internal/helpers
load _internal/area-guard
load _internal/agent-words

@test "agent folder arguments: a command that reaches no area does not write the path it is handed" {
    agent_words
    every passed "mkdir -p ${AGENT}/_scratch/x && echo hi > ${C}/t.txt" \
        "render --out ${AGENT}/_scratch/pic.png && echo hi > ${C}/a.txt" \
        "render --out=${AGENT}/_scratch/pic.png; echo hi > ${C}/a.txt" \
        "python3 ${AGENT}/_scratch/tool.py --out ${AGENT}/_scratch/x && echo hi > ${C}/t.txt" \
        "cd ${C} && sha256sum ${AGENT}/_scratch/in.txt; echo hi > t.txt"
}

@test "agent folder arguments: the path is no word written when the line then moves to a folder it does not tell" {
    agent_words
    local made="mkdir -p ${AGENT}/_scratch/x && cd \$_ && cat > read.py <<'EOF'"
    bash_in "${C}" "${made}
print('hi')
EOF
python3 -I read.py a b"
    passed || { echo "${output}"; return 1; }
    bash_in "${C}" "${made}
print('${AGENT}/x')
EOF
python3 -I read.py a b"
    denied
}

@test "agent folder arguments: a command that writes into an area keeps the path it is handed held" {
    agent_words
    every denied "sha256sum ${AGENT}/_scratch/in.txt > ${C}/sums.txt" "file ${AGENT}/_scratch/in.txt > ${C}/kinds.txt" \
        "python3 ${AGENT}/_scratch/tool.py --out ${AGENT}/_scratch/x > ${C}/t.txt" \
        "python3 ${AGENT}/_scratch/tool.py --out=${AGENT}/_scratch/x > ${C}/t.txt" \
        "render --out ${AGENT}/_scratch/pic.png ${AGENT}/_scratch/in.txt > ${C}/a.txt" \
        "mkdir -p ${AGENT}/_scratch/x 2> ${C}/err.txt" "mkdir -p ${AGENT}/_scratch/x >> ${C}/t.txt"
}

@test "agent folder arguments: a command in a pipe, a group, a loop or a function, or that sets state, keeps its path held" {
    agent_words
    every denied "mkdir -pv ${AGENT}/_scratch/x | tee ${C}/t.txt" \
        "{ mkdir -pv ${AGENT}/_scratch/x; echo hi; } > ${C}/t.txt" "(mkdir -pv ${AGENT}/_scratch/x) > ${C}/t.txt" \
        "for d in ${AGENT}/_scratch/x; do mkdir -pv \"\$d\"; done > ${C}/t.txt" \
        "export P=${AGENT}/_scratch/x && echo \"\$P\" > ${C}/t.txt" "P=${AGENT}/_scratch/x; echo \"\$P\" > ${C}/t.txt" \
        "f() { echo ${AGENT}/_scratch/x; }; f > ${C}/t.txt" "pushd ${AGENT}/_scratch && pwd > ${C}/t.txt" \
        "mkdir -pv ${AGENT}/_scratch/x & echo hi > ${C}/t.txt" \
        "P=${AGENT}/_scratch/x mkdir -p \"\$P\"; echo hi > ${C}/t.txt" \
        "echo ${AGENT}/_scratch/x > ${H}/outside-note; cat ${H}/outside-note > ${C}/t.txt" \
        "mkdir -p ${AGENT}/_scratch/x 2> ${H}/outside-err; cat ${H}/outside-err > ${C}/t.txt" \
        "ln -s ${AGENT}/_scratch/in.txt ${H}/outside-link; cp -P ${H}/outside-link ${C}/doc.txt" \
        "cp -s ${AGENT}/_scratch/in.txt ${H}/outside-link && cp -P ${H}/outside-link ${C}/doc.txt"
}

@test "agent folder arguments: a path in a word that holds more than a path, or that a program prints, stays held" {
    agent_words
    every denied "echo ${AGENT}/_scratch/x > ${C}/t.txt" "printf '%s' ${AGENT}/_scratch/x > ${C}/t.txt" \
        "render --out ${AGENT}/_scratch/x --title 'see ${AGENT}/_scratch/x' > ${C}/t.txt" \
        "python3 -c \"print('${AGENT}/x')\" > ${C}/t.txt" \
        "sed 's#a#${AGENT}/x#' ${C}/notes.md > ${C}/t.txt" "awk '{print \"${AGENT}/x\"}' ${C}/notes.md > ${C}/t.txt" \
        "python3 ${AGENT}/_scratch/tool.py ${AGENT}/_scratch/x \$(echo ${AGENT}/y) > ${C}/t.txt" \
        "wc -l ${AGENT}/_scratch/in.txt > ${C}/t.txt" "grep -H note ${AGENT}/_scratch/in.txt > ${C}/t.txt" \
        "ls ${AGENT}/_scratch/in.txt > ${C}/t.txt" "find ${AGENT}/_scratch -name '*.txt' > ${C}/t.txt" \
        "stat ${AGENT}/_scratch/in.txt > ${C}/t.txt" "xargs echo ${AGENT}/_scratch/x > ${C}/t.txt" \
        "X=${AGENT}/_scratch/x env > ${C}/t.txt" "tar -cf ${C}/a.tar ${AGENT}/_scratch/in.txt" \
        "zip ${C}/a.zip ${AGENT}/_scratch/in.txt" "cd ${AGENT}/_scratch && pwd > ${C}/t.txt" \
        "cp -r ${AGENT} ${C}/" "cp -r ${AGENT}/ ${C}/x"
}

@test "agent folder arguments: text beside a path is held as before" {
    agent_words
    every denied $'cat > '"${C}"$'/t.md <<\'EOF\'\nsee '"${AGENT}"$'/_scratch/x\nEOF' \
        "cat <<< ${AGENT}/_scratch/x > ${C}/t.md" \
        "python3 ${AGENT}/_scratch/tool.py > ${C}/t.txt; echo ${AGENT}/_scratch/x >> ${C}/t.txt"
}
