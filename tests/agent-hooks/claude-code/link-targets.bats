#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a symbolic link made inside an area holds the path it leads to, so
# that path is held to the area's word list as the text of a file written there is.
# The fixtures are in _internal/area-guard.bash and _internal/agent-words.bash.

load ../../_internal/helpers
load _internal/area-guard
load _internal/agent-words

@test "link targets: a symbolic link into an area that leads to an agent's folder is not made" {
    agent_words
    every denied "ln -s ${AGENT}/_scratch/in.txt ${C}/doc.txt" "ln -sf ${AGENT}/_scratch/in.txt ${C}/doc.txt" \
        "ln -fs ${AGENT}/_scratch/in.txt ${C}/doc.txt" "ln --symbolic ${AGENT}/_scratch/in.txt ${C}/doc.txt" \
        "ln --sym ${AGENT}/_scratch/in.txt ${C}/doc.txt" "ln -s ${AGENT}/_scratch ${C}/scratch" \
        "ln -s ${AGENT}/_scratch/in.txt ${C}/" "ln -s -t ${C} ${AGENT}/_scratch/in.txt" \
        "cp -s ${AGENT}/_scratch/in.txt ${C}/doc.txt" "cp -fs ${AGENT}/_scratch/in.txt ${C}/doc.txt" \
        "cp --symbolic-link ${AGENT}/_scratch/in.txt ${C}/doc.txt"
}

@test "link targets: every source of a symbolic link made in an area is held to its word list" {
    agent_words
    every denied "ln -s ${C}/notes.md ${AGENT}/_scratch/in.txt ${C}/" "cd ${C} && ln -s ${AGENT}/_scratch/in.txt doc.txt"
}

@test "link targets: what a link does not carry is written as before" {
    agent_words
    mkdir -p "${H}/outside"
    # a hard link and a copy hold the file, not a path; a link inside the area leads to a path inside it;
    # a link outside every area is written in no area; a path spelled through a link holds no listed word
    every passed "ln ${AGENT}/_scratch/in.txt ${C}/doc.txt" "cp ${AGENT}/_scratch/in.txt ${C}/doc.txt" \
        "cp -l ${AGENT}/_scratch/in.txt ${C}/doc.txt" "ln -s ${C}/notes.md ${C}/other.md" \
        "ln -s ${AGENT}/_scratch/in.txt ${H}/outside/doc.txt" "ln -s ${LINKED}/_scratch/in.txt ${C}/doc.txt"
}
