#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a path into an agent's folder that stands alone as an argument of a program
# is a place the program is handed, not a word written into an area; the same path in text stays held.
# The fixtures are in _internal/area-guard.bash and _internal/agent-words.bash.

load ../../_internal/helpers
load _internal/area-guard
load _internal/agent-words

@test "agent folder arguments: a path handed to a program as an argument or the value of an option is no word written" {
    agent_words
    every passed "mkdir -p ${AGENT}/_scratch/x && echo hi > ${C}/t.txt" \
        "python3 ${AGENT}/_scratch/tool.py --out ${AGENT}/_scratch/x > ${C}/t.txt" \
        "python3 ${AGENT}/_scratch/tool.py --out=${AGENT}/_scratch/x > ${C}/t.txt" \
        "render --out ${AGENT}/_scratch/pic.png && echo hi > ${C}/a.txt" \
        "render --out=${AGENT}/_scratch/pic.png ${AGENT}/_scratch/in.txt > ${C}/a.txt" \
        "cd ${C} && render ${AGENT}/_scratch/in.txt ${AGENT}/_scratch/out && echo hi > t.txt" \
        "touch ${AGENT}/_scratch/made; echo hi >> ${C}/t.txt"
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
        "stat ${AGENT}/_scratch/in.txt > ${C}/t.txt" \
        "xargs echo ${AGENT}/_scratch/x > ${C}/t.txt" "X=${AGENT}/_scratch/x env > ${C}/t.txt" \
        "tar -cf ${C}/a.tar ${AGENT}/_scratch/in.txt" "zip ${C}/a.zip ${AGENT}/_scratch/in.txt" \
        "cd ${AGENT}/_scratch && pwd > ${C}/t.txt" "cp -r ${AGENT} ${C}/" "cp -r ${AGENT}/ ${C}/x"
}

@test "agent folder arguments: text beside a path is held as before" {
    agent_words
    every denied $'cat > '"${C}"$'/t.md <<\'EOF\'\nsee '"${AGENT}"$'/_scratch/x\nEOF' \
        "cat <<< ${AGENT}/_scratch/x > ${C}/t.md" "python3 ${AGENT}/_scratch/tool.py > ${C}/t.txt; echo ${AGENT}/_scratch/x >> ${C}/t.txt"
}
