#!/usr/bin/env bats
# agent-hooks/claude-code/peers: messages to another session.
# The fixtures are in _internal/peers.bash, shared with peers-local.bats.

load ../../_internal/helpers
load _internal/peers

tell() { call SendMessage "$(jq -n --arg to "$1" --arg m "$2" '{to: $to, message: $m}')"; }

# --- a message to another session ---------------------------------------------------------

@test "peers: a session that has read nothing takes no area's text, and takes words of the sender's own" {
    tell plain "seen here: ${CLIENT_TEXT}"
    denied
    [[ "${output}" == *"session:plain (a session that has read inside no area)"* ]]
    tell plain "seen here: ${COMPANY_TEXT}"
    denied
    tell plain "${OWN_TEXT}"
    passed
}

@test "peers: a session that has read inside the company takes the company's text, not the client's" {
    tell company "${COMPANY_TEXT}"
    passed
    tell company "${CLIENT_TEXT}"
    denied
    [[ "${output}" == *"a session that has read inside company"* ]]
}

@test "peers: a session that has read inside the client takes the client's text, not the company's around it" {
    tell client "${CLIENT_TEXT}"
    passed
    tell client "${COMPANY_TEXT}"
    denied
    tell both "${CLIENT_TEXT}"
    passed
    tell both "${COMPANY_TEXT}"
    denied
}

@test "peers: a session that has read inside the company and two of its clients takes the text of each" {
    printf '%s\n' 'beta ~/org/clients/beta' 'other ~/other' >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${H}/org/clients/beta" "${H}/other"
    printf '%s\n' "the beta rig idles at forty volts" > "${H}/org/clients/beta/brief.md"
    printf '%s\n' "the other client ships a pale blue enclosure next month" > "${H}/other/spec.md"
    session .claude-work many "55555555-5555-4555-8555-555555555555" company client beta
    for text in "${COMPANY_TEXT}" "${CLIENT_TEXT}" "the beta rig idles at forty volts"; do
        tell many "${text}"
        passed
    done
    # an area it has not read stays out, and a session that read one client still sits inside it
    tell many "the other client ships a pale blue enclosure next month"
    denied
    tell both "${COMPANY_TEXT}"
    denied
}

@test "peers: every direction passes in words of the sender's own, whatever the sender has read" {
    jq -n '{areas: ["client", "company"], tabs: {}}' > "${AREA_GUARD_STATE}/s1.json"
    for to in plain company client both; do
        tell "${to}" "${OWN_TEXT}"
        passed
    done
}

@test "peers: a refused name is shown where its writer wrote it, and the area it names is not" {
    tell plain $'first line\nthe ACME tab and acme-tools\nnothing here\nacme again'
    denied
    [[ "${output}" == *"(line 2 'ACME', line 2 'acme', line 4 'acme')"* ]]
    [[ "${output}" != *"client"* ]]
    tell plain $'acme\nacme\nacme\nacme\nacme\nacme\nacme'
    denied
    [[ "${output}" == *"line 5 'acme' and 2 more)"* ]]
}

@test "peers: a name of an area the receiver has not read inside is refused, in every direction" {
    tell plain "the acme tab asks for a fix"
    denied
    [[ "${output}" == *"names 1 area that session has not read inside (line 1 'acme')"* ]]
    tell company "the acme tab asks for a fix"
    denied
    tell client "the acme tab asks for a fix"
    passed
    # the company around the client is where a client session works: its name tells it nothing new
    tell client "the org planning tab"
    passed
    tell plain "the org planning tab"
    denied
    # a Latin name is a whole word: a longer word holding it is not the name
    tell plain "the acmes of the season"
    passed
}

@test "peers: a name a _shows line of the machine's areas.txt gives is said to every session, and that name alone" {
    printf '%s\n' '_shows client ACME' >> "${GUARD_CONFIG_DIR}/areas.txt"
    tell plain "the acme-template repository asks for a fix"
    passed
    tell plain "acme"
    passed
    # another name, and the text of the area whose name is shown, are refused as before
    tell plain "the org planning tab"
    denied
    tell plain "seen here: ${CLIENT_TEXT}"
    denied
}

@test "peers: a _shows line shows the name of the area it gives, not the same name of another area" {
    mkdir -p "${H}/elsewhere/acme"
    printf '%s\n' 'other ~/elsewhere/acme' '_shows client acme' >> "${GUARD_CONFIG_DIR}/areas.txt"
    tell plain "the acme tab asks for a fix"
    denied
}

@test "peers: a _shows line in an area's own settings is not read" {
    mkdir -p "${GUARD_CONFIG_DIR}/areas/client"
    printf '%s\n' '_shows client acme' > "${GUARD_CONFIG_DIR}/areas/client/areas.txt"
    tell plain "the acme tab asks for a fix"
    denied
}

@test "peers: a _shows line that gives no name, no area, or no name of that area refuses instead of guessing" {
    cp "${GUARD_CONFIG_DIR}/areas.txt" "${H}/areas.base"
    for line in '_shows' '_shows client' '_shows nosuch acme' '_shows client nosuch' '_shows _exempt acme'; do
        { cat "${H}/areas.base"; printf '%s\n' "${line}"; } > "${GUARD_CONFIG_DIR}/areas.txt"
        tell plain "${OWN_TEXT}"
        denied || return 1
        [[ "${output}" == *"_shows"* ]] || return 1
    done
}

@test "peers: --covers says whether the receiver knows every area the sender has read inside" {
    run python3 "${PEERS}" --to plain --covers "${ID_CLIENT}"; [ "${status}" -eq 1 ]
    run python3 "${PEERS}" --to company --covers "${ID_CLIENT}"; [ "${status}" -eq 1 ]
    run python3 "${PEERS}" --to client --covers "${ID_CLIENT}"; [ "${status}" -eq 0 ]
    run python3 "${PEERS}" --to client --covers "${ID_COMPANY}"; [ "${status}" -eq 0 ]
    run python3 "${PEERS}" --to both --covers "${ID_CLIENT}"; [ "${status}" -eq 0 ]
    run python3 "${PEERS}" --to plain --covers "${ID_PLAIN}"; [ "${status}" -eq 0 ]
}

@test "peers: --folder counts the areas holding the receiver's working folder as read, and no others" {
    # a tier of the platform: `tiers/company/tiers/client-x` is the folder of the boundary `client-x`
    mkdir -p "${H}/org/tiers/company/tiers/client-x" "${H}/org/tiers/company/tiers/other"
    printf '%s\n' 'company ~/org' 'client-x ~/org/tiers/company/tiers/client-x' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'tier=tiers/company/tiers/client-x' > "${H}/message.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt"; [ "${status}" -eq 1 ]
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${H}/org/tiers/company/tiers/client-x"
    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
    # the company around the client does not reach the client
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${H}/org"; [ "${status}" -eq 1 ]
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${H}/org/tiers/company/tiers/other"
    [ "${status}" -eq 1 ]
    # a folder outside every boundary reaches none
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${H}/repos/tool"; [ "${status}" -eq 1 ]
    # the names a reads file gives do not count
    printf '%s\n' 'client-x' > "${H}/repos/tool/guard-reads.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${H}/repos/tool"; [ "${status}" -eq 1 ]
    # --covers takes the folder the same way
    run python3 "${PEERS}" --to "${ID_PLAIN}" --covers "${ID_BOTH}"; [ "${status}" -eq 1 ]
    run python3 "${PEERS}" --to "${ID_PLAIN}" --covers "${ID_BOTH}" --folder "${H}/org/tiers/company/tiers/client-x"
    [ "${status}" -eq 0 ]
}

@test "peers: --folder inside an _outside folder of an area reaches none of the areas around it" {
    local tier="${H}/org/tiers/company/tiers"
    mkdir -p "${tier}/client-x/pub" "${tier}/client-y"
    printf '%s\n' 'company ~/org' 'client-x ~/org/tiers/company/tiers/client-x' \
        'client-y ~/org/tiers/company/tiers/client-y' '_outside ~/org/tiers/company/tiers/client-x/pub' \
        > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'tier=tiers/company/tiers/client-x' > "${H}/message.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${tier}/client-x"; [ "${status}" -eq 0 ]
    # the folder the platform cuts out of the client is outside it: the client's name is not read there
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${tier}/client-x/pub"; [ "${status}" -eq 1 ]
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${tier}/client-y"; [ "${status}" -eq 1 ]
    # a link to the client's folder is the client's folder
    ln -s "${tier}/client-x" "${H}/link-x"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${H}/link-x"; [ "${status}" -eq 0 ]
    # the company's own name is read at the client, and not in the cut folder either
    printf '%s\n' 'the org planning tab' > "${H}/message.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${tier}/client-x"; [ "${status}" -eq 0 ]
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt" --folder "${tier}/client-x/pub"; [ "${status}" -eq 1 ]
}

@test "peers: --folder in a client the platform cut out of the company reaches the client, not the company around it" {
    local z_text="the harbour crane logs forty at noon"
    mkdir -p "${H}/org/pub/z/w"
    printf '%s\n' "${z_text}" > "${H}/org/pub/z/notes.md"
    printf '%s\n' 'company ~/org' '_outside ~/org/pub' 'client-z ~/org/pub/z' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' "${z_text}" > "${H}/z.txt"
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/company.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/z.txt" --folder "${H}/org/pub/z/w"; [ "${status}" -eq 0 ]
    # the company is no area around a folder it has cut out of itself: its text is not read there
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/company.txt" --folder "${H}/org/pub/z/w"; [ "${status}" -eq 1 ]
    # a folder of the company itself reads the company
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/company.txt" --folder "${H}/org"; [ "${status}" -eq 0 ]
}

# a tier `hub` inside the company, and a company document that writes the tier paths down as a restart
# envelope carries them; HUB_ID has read inside the company and the hub, and works in ${HUB}
HUB_ID="66666666-6666-4666-8666-666666666666"
hub_fixture() {
    HUB="${H}/org/tiers/company/tiers/harbour/tiers/crane-hub"
    mkdir -p "${HUB}" "${H}/org/tiers/company/tiers/harbour/tiers/crane-dock"
    printf '%s\n' 'company ~/org' 'hub ~/org/tiers/company/tiers/harbour/tiers/crane-hub' > "${GUARD_CONFIG_DIR}/areas.txt"
    printf '%s\n' 'the restart envelope of the hub tab starts with tier=tiers/company/tiers/harbour/tiers/crane-hub and nothing else' \
        'the neighbour tab is restarted with tier=tiers/company/tiers/harbour/tiers/crane-dock each morning' \
        'the notes tab keeps tiers/company/tiers/harbour/tiers/crane-hub-notes and tiers/company/tiers/harbour/tiers/crane-hub/pages in its list' \
        > "${H}/org/meetings/tiers.md"
    session .claude-work hubtab "${HUB_ID}" company hub
}

@test "peers: --folder takes the receiver's own folder path out of the text before it is scanned" {
    hub_fixture
    # the receiver's own path, in each form a text carries it, is no copy of the company's document
    for own in "tier=tiers/company/tiers/harbour/tiers/crane-hub" "tier=company/tiers/harbour/tiers/crane-hub" "tier=${HUB}" \
               "tier=~/org/tiers/company/tiers/harbour/tiers/crane-hub" "(tier=tiers/company/tiers/harbour/tiers/crane-hub)." \
               "tier=tiers/company/tiers/harbour/tiers/crane-hub/"; do
        printf '%s\n' "${own}" > "${H}/message.txt"
        run python3 "${PEERS}" --to "${HUB_ID}" --text "${H}/message.txt" --folder "${HUB}"; [ "${status}" -eq 0 ]
        [ -z "${output}" ]
    done
    # the text on file is the sender's: it is read, not rewritten
    [ "$(cat "${H}/message.txt")" = "tier=tiers/company/tiers/harbour/tiers/crane-hub/" ]
}

@test "peers: --folder still refuses what is not the receiver's own path" {
    hub_fixture
    # another sentence of the same document is a copy, with or without the path in it
    printf '%s\n' "tier=tiers/company/tiers/harbour/tiers/crane-hub the restart envelope of the hub tab starts with" > "${H}/message.txt"
    run python3 "${PEERS}" --to "${HUB_ID}" --text "${H}/message.txt" --folder "${HUB}"; [ "${status}" -eq 1 ]
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/message.txt"
    run python3 "${PEERS}" --to "${HUB_ID}" --text "${H}/message.txt" --folder "${HUB}"; [ "${status}" -eq 1 ]
    # the path of a neighbouring tier, a name that goes on, and a folder below are other paths
    for other in "tier=tiers/company/tiers/harbour/tiers/crane-dock" "tier=tiers/company/tiers/harbour/tiers/crane-hub-notes" \
                 "tiers/company/tiers/harbour/tiers/crane-hub/pages"; do
        printf '%s\n' "${other}" > "${H}/message.txt"
        run python3 "${PEERS}" --to "${HUB_ID}" --text "${H}/message.txt" --folder "${HUB}"; [ "${status}" -eq 1 ]
    done
    # without --folder the receiver's path is read like any text
    printf '%s\n' "tier=tiers/company/tiers/harbour/tiers/crane-hub" > "${H}/message.txt"
    run python3 "${PEERS}" --to "${HUB_ID}" --text "${H}/message.txt"; [ "${status}" -eq 1 ]
}

@test "peers: no word list applies to a session: only the operator's agents read the message" {
    tell plain "ask ${SENTINEL} about the build"
    passed
    call mcp__acme__drive_upload_file "$(jq -n --arg t "ask ${SENTINEL} about the build" '{text: $t}')"
    denied
}

@test "peers: a name with its ref names the same session" {
    tell "plain [3fa9c1]" "${CLIENT_TEXT}"
    denied
    tell "company [7c41e2]" "${COMPANY_TEXT}"
    passed
}

@test "peers: two sessions of one name must each take the message" {
    session .claude company "55555555-5555-4555-8555-555555555555"
    tell company "${COMPANY_TEXT}"
    denied
    tell company "${OWN_TEXT}"
    passed
}

@test "peers: a name no running session carries is a session elsewhere: it has read nothing" {
    tell elsewhere "${COMPANY_TEXT}"
    denied
    [[ "${output}" == *"No session running on this machine has that name"* ]]
    tell elsewhere "${OWN_TEXT}"
    passed
    # a session that has ended no longer carries its name
    ( : ) &
    local gone=$!
    wait "${gone}"
    PID="${gone}" session .claude-work ended "66666666-6666-4666-8666-666666666666" company
    tell ended "${COMPANY_TEXT}"
    denied
}

@test "peers: main and the session's own subagent are inside the session" {
    tell main "${CLIENT_TEXT}"
    passed
    mkdir -p "${H}/.claude/projects/tool/s1/subagents"
    : > "${H}/.claude/projects/tool/s1/subagents/agent-a1b2c3d4e5f600718.jsonl"
    tell a1b2c3d4e5f600718 "${CLIENT_TEXT}"
    passed
    tell a0000000000000000 "${CLIENT_TEXT}"
    denied
}

@test "peers: a message with no text sends nothing" {
    call SendMessage "$(jq -n '{to: "plain", notify_when_idle: true}')"
    passed
    call SendMessage "$(jq -n '{to: "plain", message: "  "}')"
    passed
}

@test "peers: marks kept in the older form are read, and a mark areas.txt no longer names cannot be judged" {
    printf '["company"]' > "${AREA_GUARD_STATE}/${ID_PLAIN}.json"
    tell plain "${COMPANY_TEXT}"
    passed
    jq -n '{areas: ["retired"], tabs: {}}' > "${AREA_GUARD_STATE}/${ID_PLAIN}.json"
    tell plain "${OWN_TEXT}"
    denied
    [[ "${output}" == *"no longer names"* ]]
}

@test "peers: a mark of an area's former name is read as its name now, by a _formerly line of the machine or of the area around it" {
    jq -n '{areas: ["retired"], tabs: {}}' > "${AREA_GUARD_STATE}/${ID_PLAIN}.json"
    printf '%s\n' '_formerly client retired' >> "${GUARD_CONFIG_DIR}/areas.txt"
    tell plain "${CLIENT_TEXT}"
    passed
    tell plain "${COMPANY_TEXT}"
    denied
    [[ "${output}" == *"a session that has read inside client"* ]]
    run python3 "${PEERS}" --place-for "${ID_PLAIN}"
    [ "${status}" -eq 0 ]
    # the company's own file renames an area inside it as well
    sed -i.bak '/^_formerly/d' "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${GUARD_CONFIG_DIR}/areas/company"
    printf '%s\n' '_formerly client retired' > "${GUARD_CONFIG_DIR}/areas/company/areas.txt"
    tell plain "${CLIENT_TEXT}"
    passed
}

@test "peers: a _formerly line that renames no area inside its file, or gives a name that is an area now, renames nothing" {
    jq -n '{areas: ["retired"], tabs: {}}' > "${AREA_GUARD_STATE}/${ID_PLAIN}.json"
    printf '%s\n' 'other ~/other' >> "${GUARD_CONFIG_DIR}/areas.txt"
    mkdir -p "${H}/other" "${GUARD_CONFIG_DIR}/areas/company"
    # the company's file does not rename an area outside it
    printf '%s\n' '_formerly other retired' > "${GUARD_CONFIG_DIR}/areas/company/areas.txt"
    tell plain "${OWN_TEXT}"
    denied
    [[ "${output}" == *"no longer names"* ]]
    # a name that is an area now is no former name: no line is read until it is fixed, and the old mark
    # still cannot be judged
    rm "${GUARD_CONFIG_DIR}/areas/company/areas.txt"
    printf '%s\n' '_formerly client company retired' >> "${GUARD_CONFIG_DIR}/areas.txt"
    tell plain "${OWN_TEXT}"
    denied
    [[ "${output}" == *"no longer names"* ]]
}

@test "peers: on a machine with no areas a message passes" {
    rm "${GUARD_CONFIG_DIR}/areas.txt"
    tell plain "${CLIENT_TEXT}"
    passed
}

# --- the entry point a relaying client calls ----------------------------------------------

@test "peers.py: judges a message to a session named by its id, running or not" {
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/message.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"peers: not sent to session:${ID_PLAIN}"* ]]
    [[ "${output}" == *": client text '"* ]]
    [[ "${lines[${#lines[@]}-1]}" == "peers: not sent to session:${ID_PLAIN}"* ]]
    run python3 "${PEERS}" --to "${ID_CLIENT}" --text "${H}/message.txt"
    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
    rm "${H}"/.claude-work/sessions/client-*.json
    run python3 "${PEERS}" --to "${ID_CLIENT}" --text "${H}/message.txt"
    [ "${status}" -eq 0 ]
    printf '%s\n' "${OWN_TEXT}" > "${H}/message.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${H}/message.txt"
    [ "${status}" -eq 0 ]
    run python3 "${PEERS}" --to plain --text "${H}/message.txt"
    [ "${status}" -eq 0 ]
}

@test "peers.py: what the operator typed is judged by what it says, not by what the session it was typed in has read" {
    printf '%s\n' "fix the wrapped title, the client is waiting" > "${H}/said.txt"
    said() { run python3 "${PEERS}" --to "$2" --text "${H}/said.txt" --typed-in "$1"; }
    for from in "${ID_PLAIN}" "${ID_CLIENT}" "${ID_BOTH}"; do
        for to in "${ID_PLAIN}" "${ID_COMPANY}" "${ID_CLIENT}" "${ID_BOTH}"; do
            said "${from}" "${to}"
            [ "${status}" -eq 0 ]
        done
    done
    # sessions may be named, and the words are still scanned like any message
    said both plain
    [ "${status}" -eq 0 ]
    printf '%s\n' "${CLIENT_TEXT}" > "${H}/said.txt"
    said "${ID_PLAIN}" "${ID_COMPANY}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"it carries text from a private area"* ]]
}

# bare <text> <from> <to> — what the operator typed (a file of just <text>) in session <from>, for <to>.
bare() {
    printf '%s\n' "$1" > "${H}/said.txt"
    run python3 "${PEERS}" --to "$3" --text "${H}/said.txt" --typed-in "$2"
}

@test "peers.py: a bare yes typed in a session that has read two boundaries goes to one that has read one" {
    printf '%s\n' 'はい' '+お願い' '送信して' > "${GUARD_CONFIG_DIR}/orders.txt"
    # the same words with something after them name no boundary either, so they go too
    bare "はい、ついでに直して" "${ID_BOTH}" "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
    for word in "はい" "お願い" "送信して" "  はい  " "はい。" "はい、" "はい!" "はい！" "はい。。"; do
        bare "${word}" "${ID_BOTH}" "${ID_CLIENT}"
        [ "${status}" -eq 0 ]
        [ -z "${output}" ]
    done
    bare "はい" "${ID_BOTH}" "${ID_PLAIN}"
    [ "${status}" -eq 0 ]
}

@test "peers.py: a yes that asks, goes on, or is not in orders.txt goes too: it says nothing of a boundary" {
    printf '%s\n' 'はい' > "${GUARD_CONFIG_DIR}/orders.txt"
    for word in "はい?" "はい？" "はい、X も" "いいえ" "ええ" "はい はい" ""; do
        bare "${word}" "${ID_BOTH}" "${ID_CLIENT}"
        [ "${status}" -eq 0 ]
    done
    # with no orders.txt the words are judged the same way
    rm "${GUARD_CONFIG_DIR}/orders.txt"
    bare "はい" "${ID_BOTH}" "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
}

@test "peers.py: a bare yes passes whatever orders.txt holds: it says nothing of a boundary" {
    # an empty file, or one of order phrases only, judges the words the same way
    : > "${GUARD_CONFIG_DIR}/orders.txt"
    bare "どうぞ" "${ID_BOTH}" "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
    printf '%s\n' '送信して' > "${GUARD_CONFIG_DIR}/orders.txt"
    bare "どうぞ。" "${ID_BOTH}" "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
    bare "どうぞ、X も" "${ID_BOTH}" "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
}

@test "peers.py: a bare yes is still scanned like any message" {
    # a phrase of orders.txt that is a line of a private document is the document's text, not a yes
    printf '%s\n' "${CLIENT_TEXT}" > "${GUARD_CONFIG_DIR}/orders.txt"
    bare "${CLIENT_TEXT}" "${ID_CLIENT}" "${ID_PLAIN}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"it carries text from a private area"* ]]
    bare "${CLIENT_TEXT}" "${ID_CLIENT}" "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
}

@test "peers.py: the operator's words with no name or copy of a boundary go from a session that has read two to one that has read one" {
    printf '%s\n' "${OWN_TEXT}" > "${H}/said.txt"
    for to in "${ID_CLIENT}" "${ID_COMPANY}" "${ID_PLAIN}"; do
        run python3 "${PEERS}" --to "${to}" --text "${H}/said.txt" --typed-in "${ID_BOTH}"
        [ "${status}" -eq 0 ]
        [ -z "${output}" ]
    done
}

@test "peers.py: the operator's words that name a boundary the receiver has not read are refused" {
    printf '%s\n' "ask the acme tab to fix the wrapped title" > "${H}/said.txt"
    run python3 "${PEERS}" --to "${ID_COMPANY}" --text "${H}/said.txt" --typed-in "${ID_BOTH}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"names 1 area that session has not read inside"* ]]
    run python3 "${PEERS}" --to "${ID_CLIENT}" --text "${H}/said.txt" --typed-in "${ID_BOTH}"
    [ "${status}" -eq 0 ]
}

@test "peers.py: the operator's words that copy a document of a boundary the receiver has not read are refused" {
    printf '%s\n' "${COMPANY_TEXT}" > "${H}/said.txt"
    run python3 "${PEERS}" --to "${ID_CLIENT}" --text "${H}/said.txt" --typed-in "${ID_BOTH}"
    [ "${status}" -eq 1 ]
    [[ "${output}" == *"it carries text from a private area"* ]]
    run python3 "${PEERS}" --to "${ID_COMPANY}" --text "${H}/said.txt" --typed-in "${ID_BOTH}"
    [ "${status}" -eq 0 ]
}

@test "send-scan: --session-areas judges a payload for a session, and several areas are a place inside each" {
    cat >> "${GUARD_CONFIG_DIR}/areas.txt" <<'AREAS'
other ~/other
AREAS
    mkdir -p "${H}/other"
    printf '%s\n' "the other client ships a pale blue enclosure next month" > "${H}/other/spec.md"
    printf '%s\n%s\n' "${CLIENT_TEXT}" "the other client ships a pale blue enclosure next month" > "${H}/message.txt"
    scan() { run python3 "${GUARD_ROOT}/scanners/destinations/send-scan.py" --dest session:x --text "${H}/message.txt" --session-areas "$1"; }
    scan "client,other"
    [ "${status}" -eq 0 ]
    scan "client"
    [ "${status}" -eq 1 ]
    # it says which run was hit, and the one line why stays the last line
    [[ "${output}" == *": other text '"*"pale blue enclosure"* ]]
    [[ "${lines[${#lines[@]}-1]}" == "send-scan: not sent to session:x"* ]]
    scan "other"
    [ "${status}" -eq 1 ]
    scan ""
    [ "${status}" -eq 1 ]
    scan "client,nowhere"
    [ "${status}" -eq 2 ]
}

# --- a message that passes is kept as words of its sender's area ---------------------------

CORPUS_SCAN="${GUARD_ROOT}/scanners/corpus/corpus-scan.py"

# relay <to> <args> ... — peers.py judges the words of OWN_TEXT sent to session <to>, with the sender named by <args>.
# The tables are walked first and stand fresh (the fixtures rebuild them at every scan), as on a machine whose last
# walk is not a day old.
relay() {
    printf '%s\n' "${OWN_TEXT}" > "${BATS_TEST_TMPDIR}/message.txt"
    local to="$1"
    shift
    python3 "${CORPUS_SCAN}" --walk >/dev/null 2>&1
    GUARD_CORPUS_MAX_AGE=3600 run python3 "${PEERS}" --to "${to}" --text "${BATS_TEST_TMPDIR}/message.txt" "$@"
}

@test "peers: a message that passes is kept as words of the area its sender works for, as prints and not as words" {
    relay "${ID_COMPANY}" --from "${ID_CLIENT}" --from-folder "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    [ "$(ls "${AREA_GUARD_STATE}/relayed")" = "client" ]
    [ "$(wc -c < "${AREA_GUARD_STATE}"/relayed/client/*.q)" -gt 0 ]
    ! grep -q "page builder" "${AREA_GUARD_STATE}"/relayed/client/*.q
}

@test "peers: the session the operator typed in is the sender when no sender is named" {
    relay "${ID_COMPANY}" --typed-in "${ID_CLIENT}" --from-folder "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    [ -s "$(ls "${AREA_GUARD_STATE}"/relayed/client/*.q)" ]
}

@test "peers: a message that is refused is kept nowhere" {
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/message.txt"
    run python3 "${PEERS}" --to "${ID_PLAIN}" --text "${BATS_TEST_TMPDIR}/message.txt" --from "${ID_COMPANY}" --from-folder "${H}/org"
    [ "${status}" -eq 1 ]
    [ ! -e "${AREA_GUARD_STATE}/relayed" ]
}

@test "peers: a sender that has read inside another area is not kept, and the message passes as before" {
    relay "${ID_COMPANY}" --from "${ID_BOTH}" --from-folder "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"not kept as words of the sender's area: the sender has read inside company"* ]]
    [ ! -e "${AREA_GUARD_STATE}/relayed" ]
}

@test "peers: a sender whose folder lies in no area is not kept" {
    relay "${ID_COMPANY}" --from "${ID_CLIENT}" --from-folder "${H}/repos/tool"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"its folder lies in no one area"* ]]
    [ ! -e "${AREA_GUARD_STATE}/relayed" ]
}

@test "peers: prints that cannot be kept never change the judgement of the message" {
    printf 'not a folder\n' > "${AREA_GUARD_STATE}/relayed"
    relay "${ID_COMPANY}" --from "${ID_CLIENT}" --from-folder "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"the prints could not be kept"* ]]
}

@test "peers: a sentence another area's documents already hold is not kept as the sender's own words" {
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/message.txt"
    python3 "${CORPUS_SCAN}" --walk >/dev/null 2>&1
    GUARD_CORPUS_MAX_AGE=3600 run python3 "${PEERS}" --to "${ID_COMPANY}" --text "${BATS_TEST_TMPDIR}/message.txt" \
        --from "${ID_CLIENT}" --from-folder "${H}/org/clients/acme"
    [ "${status}" -eq 0 ]
    # nothing of the run prints is kept: only the two prints of the whole line, which no table of a document holds
    [ "$(wc -c < "${AREA_GUARD_STATE}"/relayed/client/*.q)" -le 16 ]
}

@test "peers: a message is not kept while a walk of the tables runs, and passes as before" {
    python3 "${CORPUS_SCAN}" --walk >/dev/null 2>&1
    local lock holder tries=0
    lock="$(ls "${GUARD_CORPUS_CACHE}"/prints-*/build.lock)"
    python3 -c 'import fcntl, sys, time
handle = open(sys.argv[1], "a+")
fcntl.flock(handle, fcntl.LOCK_EX)
print("held", flush=True)
time.sleep(30)' "${lock}" > "${BATS_TEST_TMPDIR}/held" &
    holder=$!
    until grep -q held "${BATS_TEST_TMPDIR}/held" || [ "${tries}" -ge 100 ]; do
        tries=$((tries + 1))
        python3 -c 'import time; time.sleep(0.1)'
    done
    printf '%s\n' "${OWN_TEXT}" > "${BATS_TEST_TMPDIR}/message.txt"
    GUARD_CORPUS_MAX_AGE=3600 run python3 "${PEERS}" --to "${ID_COMPANY}" --text "${BATS_TEST_TMPDIR}/message.txt" \
        --from "${ID_CLIENT}" --from-folder "${H}/org/clients/acme"
    kill "${holder}"
    [ "${status}" -eq 0 ]
    [[ "${output}" == *"a walk of the tables is running"* ]]
    [ ! -e "${AREA_GUARD_STATE}/relayed" ]
}

@test "peers: a call that names no sender folder keeps nothing, as before" {
    relay "${ID_COMPANY}" --from "${ID_CLIENT}"
    [ "${status}" -eq 0 ]
    relay "${ID_COMPANY}"
    [ "${status}" -eq 0 ]
    [ ! -e "${AREA_GUARD_STATE}/relayed" ]
}
