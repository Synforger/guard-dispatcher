#!/usr/bin/env bats
# agent-hooks/claude-code/area-guard.py (an Edit's whole file held to the list before it is written) +
# area_edits.py + area_marks.py (what an Edit judged, kept) + area_after.py (the look after a call).
#
# A word a file already held is not told again by the next call that looks at the folder because an
# Edit changed the file: the Edit was judged as a whole file before it was written, and the file is as
# that judgement left it. A file that is not (another path, another file, other text) is told as before.
#
# A throwaway HOME holds a company area (`org/`, with its own word list) and a tool folder outside it
# with a script that writes a clean file into the area's folder, which makes a call look at the folder.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
AFTER="${GUARD_ROOT}/agent-hooks/claude-code/handed.py"
OTHER_WORD="YLEAKY9w2k"

setup() {
    setup_words
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    TOOL="${H}/repos/tool"
    TEAM="${H}/org/team"
    mkdir -p "${TEAM}" "${TOOL}" "${GUARD_CONFIG_DIR}" "${H}/.config/anon-words"
    export HOME="${H}"
    export GIT_CEILING_DIRECTORIES="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)"
    export AREA_GUARD_STATE="${H}/state"
    export GUARD_CORPUS_MAX_AGE=0
    printf 'company ~/org\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    export ANON_TRUTH_PATH="${H}/.config/anon-words/master.txt"
    cp "${ANON_WORDS_FILE}" "${ANON_TRUTH_PATH}"
    printf '%s\n%s\n' "${SENTINEL}" "${OTHER_WORD}" > "${H}/.config/anon-words/company.txt"
    printf '%s\n' '* outside' > "${GUARD_CONFIG_DIR}/destinations.txt"
    printf 'notes: nothing to hide\n' > "${TOOL}/notes-clean.txt"
    printf 'notes: %s\n' "${SENTINEL}" > "${TOOL}/notes-dirty.txt"
    cat > "${TOOL}/build.py" <<'PY'
import sys
from pathlib import Path

notes = Path(sys.argv[2]).read_text()
Path(sys.argv[1]).write_text("settings\n" + notes)
PY
    # a file that already holds a listed word, and a line to edit
    printf 'first %s line\nsecond line\n' "${SENTINEL}" > "${TEAM}/doc.txt"
}

# edit_call <tool> <input json> — the entry guard on a file tool's call, before it runs.
edit_call() {
    local event
    event="$(jq -n --arg tool "$1" --argjson input "$2" --arg cwd "${TOOL}" \
        '{session_id: "s1", tool_name: $tool, tool_input: $input, cwd: $cwd, tool_use_id: "toolu_e",
          hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
# edit <file> <old> <new> — an Edit of a file, before it runs.
edit() {
    edit_call Edit "$(jq -n --arg f "$1" --arg o "$2" --arg n "$3" '{file_path: $f, old_string: $o, new_string: $n}')"
}
# land <file> <old> <new> — what the tool does: the text with the replacement, put in a new file that takes the old one's place.
land() {
    python3 - "$1" "$2" "$3" <<'PY'
import os
import sys

path, old, new = sys.argv[1:]
text = open(path, encoding="utf-8").read().replace(old, new, 1)
with open(path + ".part", "w", encoding="utf-8") as part:
    part.write(text)
os.replace(path + ".part", path)
PY
}
# before <command> / ran <command> / after — the Bash call that looks at the folder, in its three steps.
before() {
    local event
    event="$(jq -n --arg c "$1" --arg d "${TOOL}" '{session_id: "s1", tool_name: "Bash", tool_input: {command: $c}, cwd: $d,
          tool_use_id: "toolu_1", hook_event_name: "PreToolUse"}')"
    run python3 "${HOOK}" <<< "${event}"
}
after() {
    local event
    event="$(jq -n '{session_id: "s1", tool_name: "Bash", tool_input: {command: "x"}, tool_response: {},
          tool_use_id: "toolu_1", cwd: "/", hook_event_name: "PostToolUse", duration_ms: 30000}')"
    run python3 "${AFTER}" <<< "${event}"
}
# the next call: one that only reads the file but writes a clean one into the folder, so that the folder is looked at
next_call() {
    before "python3 build.py ${TEAM}/out.txt notes-clean.txt"
    [ "${status}" -eq 0 ] && [ -z "${output}" ]
    (cd "${TOOL}" && python3 build.py "${TEAM}/out.txt" notes-clean.txt)
    after
}

passed() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
denied() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"permissionDecision": "deny"'* ]]; }
reported() { [ "${status}" -eq 0 ] && [[ "${output}" == *'"decision": "block"'* ]] && [[ "${output}" == *"$1"* ]]; }

@test "edit-old-words: a word the file held is not told by the call after an Edit that left it" {
    edit "${TEAM}/doc.txt" "second line" "third line"
    passed
    land "${TEAM}/doc.txt" "second line" "third line"
    next_call
    passed
}

@test "edit-old-words: a MultiEdit that leaves the word is not told either, and an Edit that takes it out has nothing to tell" {
    edit_call MultiEdit "$(jq -n --arg f "${TEAM}/doc.txt" '{file_path: $f, edits: [
        {old_string: "second line", new_string: "third line"}, {old_string: "third line", new_string: "third row"}]}')"
    passed
    land "${TEAM}/doc.txt" "second line" "third row"
    next_call
    passed
    edit "${TEAM}/doc.txt" "first ${SENTINEL} line" "first line"
    passed
    land "${TEAM}/doc.txt" "first ${SENTINEL} line" "first line"
    next_call
    passed
}

@test "edit-old-words: a notebook cell edited beside a word another cell held is not told" {
    rm "${TEAM}/doc.txt"
    python3 - "${TEAM}/n.ipynb" "${SENTINEL}" <<'PY'
import json
import sys

cells = [{"cell_type": "markdown", "id": "c1", "metadata": {}, "source": f"old {sys.argv[2]}"},
         {"cell_type": "code", "id": "c2", "metadata": {}, "execution_count": None, "outputs": [], "source": "print(1)"}]
notebook = {"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
open(sys.argv[1], "w").write(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n")
PY
    edit_call NotebookEdit "$(jq -n --arg f "${TEAM}/n.ipynb" '{notebook_path: $f, cell_id: "c2", new_source: "print(2)"}')"
    passed
    # what the tool writes: the same notebook with the cell's text, indented by one, the source as a string
    python3 - "${TEAM}/n.ipynb" <<'PY'
import json
import os
import sys

notebook = json.load(open(sys.argv[1]))
notebook["cells"][1]["source"] = "print(2)"
open(sys.argv[1] + ".part", "w").write(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n")
os.replace(sys.argv[1] + ".part", sys.argv[1])
PY
    next_call
    passed
}

@test "edit-old-words: an Edit whose new text holds no word but joins two pieces of the file into one is refused" {
    printf 'a %s_%s b\n' "XLEAK" "X7q3z" > "${TEAM}/join.txt"
    edit "${TEAM}/join.txt" "_" ""
    denied
    [[ "${output}" == *"company.txt"* ]]
    [[ "${output}" != *"${SENTINEL}"* || "${output}" == *"line 1"* ]]
    # the same through a MultiEdit, which holds the whole file after all its edits
    edit_call MultiEdit "$(jq -n --arg f "${TEAM}/join.txt" '{file_path: $f, edits: [
        {old_string: "a ", new_string: "b "}, {old_string: "_", new_string: ""}]}')"
    denied
}

@test "edit-old-words: an Edit that joins pieces into a word of the list is refused though the file held another already" {
    printf 'one %s\ntwo YLEAK_Y9w2k\n' "${SENTINEL}" > "${TEAM}/two.txt"
    edit "${TEAM}/two.txt" "_" ""
    denied
    # one word fewer and another more is not fewer
    edit_call MultiEdit "$(jq -n --arg f "${TEAM}/two.txt" --arg w "${SENTINEL}" '{file_path: $f, edits: [
        {old_string: $w, new_string: "gone"}, {old_string: "_", new_string: ""}]}')"
    denied
}

@test "edit-old-words: a file changed after the Edit is told" {
    edit "${TEAM}/doc.txt" "second line" "third line"
    passed
    land "${TEAM}/doc.txt" "second line" "third line"
    before "python3 build.py ${TEAM}/doc.txt notes-dirty.txt"
    passed
    (cd "${TOOL}" && python3 build.py "${TEAM}/doc.txt" notes-dirty.txt)
    after
    reported "${TEAM}/doc.txt"
}

@test "edit-old-words: a file that is not the one the Edit was judged for is told" {
    edit "${TEAM}/doc.txt" "second line" "third line"
    passed
    # the text that landed is another than the one judged, with the word still in it
    land "${TEAM}/doc.txt" "second line" "fourth line"
    next_call
    reported "${TEAM}/doc.txt"
}

@test "edit-old-words: a file that takes the place of the judged one, made before the judgement, is told" {
    python3 -c 'import os; os.stat_result.st_birthtime' 2>/dev/null || skip "this system keeps no creation time"
    printf 'first %s line\nthird line\n' "${SENTINEL}" > "${TEAM}/earlier.part"
    edit "${TEAM}/doc.txt" "second line" "third line"
    passed
    mv "${TEAM}/earlier.part" "${TEAM}/doc.txt"
    next_call
    reported "${TEAM}/doc.txt"
}

@test "edit-old-words: an Edit through a link is judged where the link goes, and the call after it tells nothing of the word" {
    mkdir -p "${TEAM}/real"
    mv "${TEAM}/doc.txt" "${TEAM}/real/doc.txt"
    ln -s real/doc.txt "${TEAM}/link.txt"
    edit "${TEAM}/link.txt" "second line" "third line"
    passed
    land "${TEAM}/real/doc.txt" "second line" "third line"
    next_call
    passed
}

@test "edit-old-words: a link that was taken out and put back as a file of its own is told" {
    mkdir -p "${TEAM}/real"
    mv "${TEAM}/doc.txt" "${TEAM}/real/doc.txt"
    ln -s real/doc.txt "${TEAM}/link.txt"
    edit "${TEAM}/link.txt" "second line" "third line"
    passed
    rm "${TEAM}/link.txt" "${TEAM}/real/doc.txt"
    printf 'first %s line\nthird line\n' "${SENTINEL}" > "${TEAM}/link.txt"
    next_call
    reported "${TEAM}/link.txt"
}

@test "edit-old-words: a file whose text before the Edit was not held to the list is told as before" {
    # not text: the file as it was cannot be read, so it is not known to hold only what it held before
    printf 'first %s \xff line\nsecond line\n' "${SENTINEL}" > "${TEAM}/odd.txt"
    edit "${TEAM}/odd.txt" "second line" "third line"
    passed
    python3 - "${TEAM}/odd.txt" <<'PY'
import os
import sys

path = sys.argv[1]
data = open(path, "rb").read().replace(b"second line", b"third line")
open(path + ".part", "wb").write(data)
os.replace(path + ".part", path)
PY
    next_call
    reported "${TEAM}/odd.txt"
}

@test "edit-old-words: a file larger than the whole look holds is not kept as judged" {
    export GUARD_EDIT_WHOLE_MAX_BYTES=64
    python3 -c 'print("first '"${SENTINEL}"' line"); print("x" * 200); print("second line")' > "${TEAM}/big.txt"
    edit "${TEAM}/big.txt" "second line" "third line"
    passed
    land "${TEAM}/big.txt" "second line" "third line"
    next_call
    reported "${TEAM}/big.txt"
}

@test "edit-old-words: an Edit of a file in no area, or in an area with no list of its own, is judged as before" {
    mkdir -p "${H}/out"
    printf 'first %s line\n' "${SENTINEL}" > "${H}/out/doc.txt"
    edit "${H}/out/doc.txt" "line" "row"
    passed
    rm "${H}/.config/anon-words/company.txt"
    edit "${TEAM}/doc.txt" "second line" "third line"
    passed
}

@test "edit-old-words: a word in the text an Edit writes is still refused, and so is a Write" {
    edit "${TEAM}/doc.txt" "second line" "second ${SENTINEL}"
    denied
    edit_call Write "$(jq -n --arg f "${TEAM}/w.txt" --arg c "x ${SENTINEL}" '{file_path: $f, content: $c}')"
    denied
}
