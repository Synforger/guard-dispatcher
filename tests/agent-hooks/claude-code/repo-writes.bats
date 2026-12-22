#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard: a command that writes a word into an area's repository without a `>` (an extended
# attribute, an archive's entry name) holds that word to the area's word list as written text is. A git message, note, tag
# or config value passes: the words of a commit leave the machine only by a push, which the git hooks judge by the
# destination's words. A hard link and a copy hold the file and no path, so they pass.
# The fixtures are in _internal/area-guard.bash and _internal/agent-words.bash.

load ../../_internal/helpers
load _internal/area-guard
load _internal/agent-words

@test "repository writes: an extended attribute or an archive entry written into an area holds the word it is given" {
    agent_words
    every denied "xattr -w k ${AGENT}/_scratch/x ${C}/notes.md" "xattr -rw k ${AGENT}/_scratch/x ${C}/notes.md" \
        "cd ${C} && xattr -w k ${AGENT}/_scratch/x notes.md" "pax -w -f ${C}/a.pax ${AGENT}/_scratch/in.txt" \
        "pax -wf ${C}/a.pax ${AGENT}/_scratch/in.txt" "cd ${C} && pax -w -f a.pax ${AGENT}/_scratch/in.txt"
}

@test "repository writes: a git message, note, tag, stash or config value passes, as the push that sends it is judged by the git hooks" {
    agent_words
    every passed "git -C ${C} commit --allow-empty -m ${AGENT}/_scratch/x" "git -C ${C} notes add -m ${AGENT}/_scratch/x" \
        "git -C ${C} config x.y ${AGENT}/_scratch/x" "git -C ${C} tag -a v1 -m ${AGENT}/_scratch/x" \
        "git -C ${C} stash push -m ${AGENT}/_scratch/x" "cd ${C} && git commit --allow-empty -m ${AGENT}/_scratch/x" \
        "git -C ${C} commit --allow-empty -m 'plain sentence'"
}

@test "repository writes: what holds no word of the area's list, or only the file a link or a copy carries, passes" {
    agent_words
    every passed "xattr -w k plain ${C}/notes.md" "pax -w -f ${C}/a.pax ${C}/notes.md" \
        "ln ${AGENT}/_scratch/in.txt ${C}/doc.txt" "link ${AGENT}/_scratch/in.txt ${C}/doc.txt" \
        "cp ${AGENT}/_scratch/in.txt ${C}/doc.txt" "cp -l ${AGENT}/_scratch/in.txt ${C}/doc.txt"
}

@test "repository writes: a call that only reads an attribute or an archive writes none of the words it is handed" {
    agent_words
    every passed "xattr -p k ${C}/notes.md" "xattr -l ${C}/notes.md" "pax -r -f ${AGENT}/_scratch/in.pax"
}
