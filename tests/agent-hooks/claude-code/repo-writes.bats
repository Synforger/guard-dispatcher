#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a command that writes a word into an area's repository without a `>` (a git
# commit message, a note, a config value, a tag message; an extended attribute; an archive's entry name) holds that
# word to the area's word list as written text is. A hard link and a copy hold the file and no path, so they pass.
# The fixtures are in _internal/area-guard.bash and _internal/agent-words.bash.

load ../../_internal/helpers
load _internal/area-guard
load _internal/agent-words

@test "repository writes: a git command that writes a word of an agent's folder into an area's repository is not run" {
    agent_words
    every denied "git -C ${C} commit --allow-empty -m ${AGENT}/_scratch/x" \
        "git -C ${C} notes add -m ${AGENT}/_scratch/x" \
        "git -C ${C} config x.y ${AGENT}/_scratch/x" \
        "git -C ${C} tag -a v1 -m ${AGENT}/_scratch/x" \
        "cd ${C} && git commit --allow-empty -m ${AGENT}/_scratch/x" \
        "cd ${C} && git notes add -m ${AGENT}/_scratch/x" \
        "cd ${C} && git config x.y ${AGENT}/_scratch/x" \
        "cd ${C} && git tag -a v1 -m ${AGENT}/_scratch/x" \
        "git -C ${C} stash push -m ${AGENT}/_scratch/x" "git -C ${C} stash save ${AGENT}/_scratch/x" \
        "git -C ${C} tag ${AGENT}/_scratch/x" "git -C ${C} notes --ref x append -m ${AGENT}/_scratch/x"
}

@test "repository writes: an extended attribute or an archive entry written into an area holds the word it is given" {
    agent_words
    every denied "xattr -w k ${AGENT}/_scratch/x ${C}/notes.md" "xattr -rw k ${AGENT}/_scratch/x ${C}/notes.md" \
        "cd ${C} && xattr -w k ${AGENT}/_scratch/x notes.md" "pax -w -f ${C}/a.pax ${AGENT}/_scratch/in.txt" \
        "pax -wf ${C}/a.pax ${AGENT}/_scratch/in.txt" "cd ${C} && pax -w -f a.pax ${AGENT}/_scratch/in.txt"
}

@test "repository writes: what holds no word of the area's list, or only the file a link or a copy carries, passes" {
    agent_words
    every passed "git -C ${C} commit --allow-empty -m 'plain sentence'" \
        "git -C ${C} notes add -m 'plain sentence'" "git -C ${C} config x.y plain" \
        "git -C ${C} tag -a v1 -m 'plain sentence'" "cd ${C} && git commit --allow-empty -m 'plain sentence'" \
        "git -C ${C} stash push -m 'plain sentence'" "xattr -w k plain ${C}/notes.md" "pax -w -f ${C}/a.pax ${C}/notes.md" \
        "ln ${AGENT}/_scratch/in.txt ${C}/doc.txt" "link ${AGENT}/_scratch/in.txt ${C}/doc.txt" \
        "cp ${AGENT}/_scratch/in.txt ${C}/doc.txt" "cp -l ${AGENT}/_scratch/in.txt ${C}/doc.txt"
}

@test "repository writes: a call that only reads or lists an area's repository writes none of the words it is handed" {
    agent_words
    every passed "git -C ${C} notes list ${AGENT}/_scratch/x" "git -C ${C} notes show ${AGENT}/_scratch/x" \
        "git -C ${C} tag -l ${AGENT}/_scratch/x" "git -C ${C} tag --list ${AGENT}/_scratch/x" "git -C ${C} tag" \
        "git -C ${C} config --get ${AGENT}/_scratch/x" "git -C ${C} stash list" \
        "xattr -p k ${C}/notes.md" "xattr -l ${C}/notes.md" "pax -r -f ${AGENT}/_scratch/in.pax"
}
