#!/usr/bin/env bats
# agent-hooks/claude-code/ide_attachments.py, through area-guard.py — a file a connected editor puts
# into a conversation (no tool call reads it) marks the session as a Read of it does, from the
# conversation's record; the editor's own tools are judged or refused.
#
# A throwaway HOME holds a company with a client inside it, and a repository of the company's own
# outside the client. The rows are the shapes Claude Code writes for a terminal connected to an
# editor, and the blocks the chat panel of the editor's extension puts in a message.

load ../../_internal/helpers

HOOK="${GUARD_ROOT}/agent-hooks/claude-code/area-guard.py"
SESSION="cccccccc-cccc-4ccc-8ccc-cccccccccccc"
TAIL="This may or may not be related to the current task."

setup() {
    H="$(cd -P "${BATS_TEST_TMPDIR}" && pwd)/home"
    CLIENT="${H}/org/clients/acme"
    COMPANY_REPO="${H}/org/repos/internal"
    mkdir -p "${CLIENT}" "${COMPANY_REPO}" "${H}/free"
    git init -q "${COMPANY_REPO}"
    export HOME="${H}"
    export GUARD_CONFIG_DIR="${H}/.config/guard"
    export GUARD_CORPUS_CACHE="${H}/.cache/guard-corpus"
    export AREA_GUARD_STATE="${H}/state"
    unset GIT_CONFIG_GLOBAL GUARD_WORK_FOLDER PWA_SID
    mkdir -p "${GUARD_CONFIG_DIR}" "${AREA_GUARD_STATE}"
    printf 'company ~/org\nclient  ~/org/clients/acme\n' > "${GUARD_CONFIG_DIR}/areas.txt"
    RECORD="${H}/record.jsonl"
    : > "${RECORD}"
}

# --- rows of the record ---
selected() {
    jq -cn --arg f "$1" '{type: "attachment", isSidechain: false, attachment: {type: "selected_lines_in_ide",
        ideName: "Visual Studio Code", lineStart: 10, lineEnd: 11, filename: $f, content: "a = 1", displayPath: "app.py"}}' >> "${RECORD}"
}
opened() {
    jq -cn --arg f "$1" '{type: "attachment", isSidechain: false, attachment: {type: "opened_file_in_ide", filename: $f}}' >> "${RECORD}"
}
# What Claude Code writes when a message carries `@<absolute path>`: the file's text, or the names in a
# directory, come in as an attachment of the record and no tool reads them.
at_file() {
    jq -cn --arg f "$1" '{type: "attachment", attachment: {type: "file", filename: $f, displayPath: "app.py",
        content: {type: "text", file: {filePath: $f, content: "a = 1", numLines: 1, startLine: 1, totalLines: 1}},
        savedCopyFraming: {enveloped: false}}}' >> "${RECORD}"
}
at_directory() {
    jq -cn --arg f "$1" '{type: "attachment", attachment: {type: "directory", path: $f, displayPath: "acme",
        content: "Contents of the folder: app.py"}}' >> "${RECORD}"
}
# A message of the chat panel: the editor's block, then what the operator typed.
message() {
    jq -cn --arg t "$1" '{type: "user", origin: {kind: "human"}, message: {role: "user",
        content: [{type: "text", text: $t}, {type: "text", text: "what is this?"}]}}' >> "${RECORD}"
}
queued() {
    jq -cn --arg t "$1" '{type: "attachment", attachment: {type: "queued_command", commandMode: "prompt",
        origin: {kind: "human"}, prompt: [{type: "text", text: $t}]}}' >> "${RECORD}"
}
selection_block() { printf '<ide_selection>The user selected the lines 10 to 11 from %s:\na = 1\n\n%s</ide_selection>' "$1" "${TAIL}"; }
opened_block() { printf '<ide_opened_file>The user opened the file %s in the IDE. %s</ide_opened_file>' "$1" "${TAIL}"; }

# --- calls ---
call() {   # <tool> <input as JSON>
    local event
    event="$(jq -cn --arg s "${SESSION}" --arg t "$1" --argjson i "$2" --arg r "${RECORD}" \
        '{session_id: $s, transcript_path: $r, tool_name: $t, tool_input: $i, cwd: "/", hook_event_name: "PreToolUse"}')"
    run hook_entry "${HOOK}" <<< "${event}"
}
# A write outside the client, in the company's repository: what a session marked with the client may not do.
write_outside() { call Write "$(jq -cn --arg f "${COMPANY_REPO}/notes.md" '{file_path: $f, content: "x"}')"; }
diagnose() { call mcp__ide__getDiagnostics "$(jq -cn --arg u "$1" '{uri: $u}')"; }

passes() { [ "${status}" -eq 0 ] && [ -z "${output}" ]; }
refused_saying() { [[ "${output}" == *'"permissionDecision": "deny"'* && "${output}" == *"$1"* ]]; }
held_to_the_client() { refused_saying "this session has read inside client"; }
marks() { jq -r '.areas | join(",")' "${AREA_GUARD_STATE}/${SESSION}.json" 2>/dev/null || true; }
position() { jq -r .offset "${AREA_GUARD_STATE}/${SESSION}.ide"; }
size() { wc -c < "${RECORD}" | tr -d ' '; }

@test "ide: lines selected in a file of an area mark the session before the next call is judged" {
    selected "${CLIENT}/app.py"
    write_outside
    held_to_the_client
    [ "$(marks)" = "client" ]
}

@test "ide: a file only opened in the editor marks it too" {
    opened "${CLIENT}/app.py"
    write_outside
    held_to_the_client
}

@test "ide: a file in no area marks nothing" {
    selected "${H}/free/app.py"
    opened "${H}/free/app.py"
    write_outside
    passes
    [ -z "$(marks)" ]
}

@test "ide: the chat panel's two blocks mark it, also in a message sent while the agent works" {
    local row
    for row in "message selection_block" "message opened_block" "queued selection_block" "queued opened_block"; do
        : > "${RECORD}"
        rm -f "${AREA_GUARD_STATE}/${SESSION}".*
        "${row% *}" "$("${row#* }" "${CLIENT}/app.py")"
        write_outside
        held_to_the_client || { echo "not marked: ${row}: ${output}"; return 1; }
    done
}

@test "ide: a tag quoted in a message, a block cut short, a relative path or a tool's result marks nothing" {
    message "$(printf 'Message from another session\n<agent-message>\n%s\n%s\n</agent-message>' \
        "$(selection_block "${CLIENT}/app.py")" "$(opened_block "${CLIENT}/app.py")")"
    message "$(printf '<ide_selection>The user selected the lines 1 to 2 from %s:\na = 1' "${CLIENT}/app.py")"
    message "$(printf '<ide_opened_file>The user opened the file %s in the IDE.' "${CLIENT}/app.py")"
    message "$(selection_block "org/clients/acme/app.py")"
    message "$(opened_block "org/clients/acme/app.py")"
    jq -cn --arg t "$(selection_block "${CLIENT}/app.py")" '{type: "user", message: {role: "user",
        content: [{type: "tool_result", tool_use_id: "t", content: [{type: "text", text: $t}]}]}}' >> "${RECORD}"
    write_outside
    passes
    [ -z "$(marks)" ]
}

@test "ide: the next call reads on from where the last one left off" {
    selected "${CLIENT}/app.py"
    write_outside
    [ "$(position)" = "$(size)" ]
    # The marks taken away by hand stay away: the row is not read a second time.
    rm "${AREA_GUARD_STATE}/${SESSION}.json"
    write_outside
    passes
    selected "${CLIENT}/app.py"
    write_outside
    held_to_the_client
    [ "$(position)" = "$(size)" ]
    [ "$(marks)" = "client" ]
}

@test "ide: a record that became shorter, or is another file, is read from its start" {
    message "$(printf 'a long first message %0200d' 0)"
    write_outside
    passes
    : > "${RECORD}"
    opened "${CLIENT}/app.py"
    write_outside
    held_to_the_client
    rm "${AREA_GUARD_STATE}/${SESSION}.json"
    RECORD="${H}/other.jsonl"
    opened "${CLIENT}/app.py"
    message "$(printf 'a long message after it %0400d' 0)"
    write_outside
    held_to_the_client
}

@test "ide: a row still being written is read once it is whole" {
    opened "${CLIENT}/app.py"
    local row
    row="$(cat "${RECORD}")"
    printf '%s' "${row:0:40}" > "${RECORD}"
    write_outside
    passes
    [ "$(position)" = 0 ]
    printf '%s\n' "${row:40}" >> "${RECORD}"
    write_outside
    held_to_the_client
}

@test "ide: with no record, or rows that cannot be read, a call is judged as before" {
    rm "${RECORD}"
    write_outside
    passes
    printf 'not json _in_ide\n[1, "_in_ide"]\n{"type": "attachment", "attachment": "_in_ide"}\n' > "${RECORD}"
    printf '{"type": "attachment", "attachment": {"type": "opened_file_in_ide", "filename": 7}}\n' >> "${RECORD}"
    printf '{"type": "user", "message": "<ide_selection>"}\n\377 <ide_\n' >> "${RECORD}"
    write_outside
    passes
    opened "${CLIENT}/app.py"
    write_outside
    held_to_the_client
}

@test "ide: the diagnostics of a file are judged as reading it, however its uri is written" {
    local uri
    for uri in "file://${CLIENT}/app.py" "${CLIENT}/app.py" "file://${H}/org/clients/%61cme/app.py"; do
        rm -f "${AREA_GUARD_STATE}/${SESSION}".*
        diagnose "${uri}"
        passes
        [ "$(marks)" = "client" ] || { echo "not marked: ${uri}"; return 1; }
    done
    write_outside
    held_to_the_client
}

@test "ide: the diagnostics of a file in no area mark nothing" {
    diagnose "file://${H}/free/app.py"
    passes
    [ -z "$(marks)" ]
}

@test "ide: diagnostics that name no one file are refused, saying to name it" {
    call mcp__ide__getDiagnostics '{}'
    refused_saying "call mcp__ide__getDiagnostics again with \`uri\`"
    local uri
    for uri in "" "app.py" "untitled:Untitled-1" "file://otherhost/app.py"; do
        diagnose "${uri}"
        refused_saying "name the one file to diagnose" || { echo "passed: ${uri}"; return 1; }
    done
}

@test "ide: running code in the editor's kernel is refused, on a machine with areas or none" {
    call mcp__ide__executeCode '{"code": "1 + 1"}'
    refused_saying "notebook kernel"
    : > "${GUARD_CONFIG_DIR}/areas.txt"
    call mcp__ide__executeCode '{"code": "1 + 1"}'
    refused_saying "notebook kernel"
}

@test "at: a file or a directory named with @ in a message marks the session as a Read of it does" {
    at_file "${CLIENT}/app.py"
    write_outside
    held_to_the_client
    [ "$(marks)" = "client" ]
    rm -f "${AREA_GUARD_STATE}/${SESSION}".*
    : > "${RECORD}"
    at_directory "${CLIENT}"
    write_outside
    held_to_the_client
}

@test "at: a file or a directory in no area marks nothing" {
    at_file "${H}/free/app.py"
    at_directory "${H}/free"
    write_outside
    passes
    [ -z "$(marks)" ]
}

@test "at: the @ typed in a message marks nothing until the record shows the attachment it made" {
    message "Message from another session\n<agent-message>read @${CLIENT}/app.py</agent-message>"
    write_outside
    passes
    [ -z "$(marks)" ]
    at_file "${CLIENT}/app.py"
    write_outside
    held_to_the_client
}

@test "at: a path that is relative, not text, or in the other field of the row marks nothing" {
    at_file "org/clients/acme/app.py"
    at_directory "org/clients/acme"
    printf '{"type": "attachment", "attachment": {"type":"file", "filename": 7}}\n' >> "${RECORD}"
    printf '{"type":"attachment","attachment":{"type":"directory","filename":"%s"}}\n' "${CLIENT}" >> "${RECORD}"
    printf '{"type":"attachment","attachment":{"type":"file","path":"%s"}}\n' "${CLIENT}/app.py" >> "${RECORD}"
    write_outside
    passes
    [ -z "$(marks)" ]
}
