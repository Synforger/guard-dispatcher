#!/usr/bin/env bats
# The settings an area keeps for itself (`$GUARD_CONFIG_DIR/areas/<area>/`): each line works inside
# the area only, a line that would reach outside it is not read and is named by `--settings`, and
# the machine's own files come first.

load ../../_internal/helpers

CLIENT_TEXT="the calibration table reads seventeen at dawn"
COMPANY_TEXT="quarterly planning keeps the bench schedule"

setup() {
    setup_words
    export GUARD_CORPUS_MAX_AGE=0
    WORK="${BATS_TEST_TMPDIR}/work"
    CLIENT="${WORK}/clients/acme"
    OWN="${GUARD_CONFIG_DIR}/areas/company"
    mkdir -p "${CLIENT}/received" "${WORK}/meetings" "${WORK}/lab" "${OWN}/patterns" \
        "${BATS_TEST_TMPDIR}/elsewhere"
    printf '# notes\n%s\n' "${CLIENT_TEXT}" > "${CLIENT}/received/notes.md"
    printf '%s\n' "${COMPANY_TEXT}" > "${WORK}/meetings/plan.md"
    cat > "${GUARD_CONFIG_DIR}/areas.txt" <<EOF
company ${WORK}
client  ${CLIENT}
EOF
}

corpus() { run python3 "${GUARD_ROOT}/scanners/corpus/corpus-scan.py" "$@"; }
send() { run python3 "${GUARD_ROOT}/scanners/destinations/send-scan.py" "$@"; }

@test "area settings: a sub-area inside the area joins the areas; a line reaching outside is not read" {
    cat > "${OWN}/areas.txt" <<EOF
lab        ${WORK}/lab
stray      ${BATS_TEST_TMPDIR}/elsewhere
_exempt    ${WORK}/meetings
EOF
    run python3 -c "
import importlib.util, sys
s = importlib.util.spec_from_file_location('c', '${GUARD_ROOT}/scanners/corpus/corpus-scan.py')
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(' '.join(sorted(m.load_areas())))"
    [[ "$output" == *"lab"* ]]
    [[ "$output" != *"stray"* ]]
    [[ "$output" != *"_exempt"* ]]
    corpus --settings
    [ "$status" -eq 0 ]
    [[ "$output" == *"stray"*"is not a folder inside company"* ]]
    [[ "$output" == *"_exempt"*"sets a folder apart from every area"* ]]
}

@test "area settings: a destination the area places inside itself is read; outside and catch-alls are not" {
    cat > "${OWN}/destinations.txt" <<EOF
*svc_calendar*    company    order
*svc_mail*        outside
*                 client
*svc_drive*       nowhere
EOF
    send --where mcp__x__svc_calendar__create_event
    [ "$output" = "company order" ]
    send --where mcp__x__svc_mail__send
    [ "$output" = "undeclared" ]
    send --where some_other_tool
    [ "$output" = "undeclared" ]
    corpus --settings
    [[ "$output" == *"only the machine's own destinations.txt puts a destination outside every area"* ]]
    [[ "$output" == *"catches every destination"* ]]
    [[ "$output" == *"nowhere is no area within company"* ]]
    # the machine's own line comes first and wins
    printf '*svc_calendar*    block\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    send --where mcp__x__svc_calendar__create_event
    [ "$output" = "block" ]
}

@test "area settings: a phrase the area keeps is fine to send of the areas within it only" {
    printf '%s\n' "${CLIENT_TEXT}" > "${BATS_TEST_TMPDIR}/payload.txt"
    corpus --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE
    [ "$status" -eq 1 ]
    printf '%s\n' "${CLIENT_TEXT}" > "${OWN}/allow.txt"
    corpus --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE
    [ "$status" -eq 0 ]
    # a phrase the client keeps does not reach the company around it
    mkdir -p "${GUARD_CONFIG_DIR}/areas/client"
    printf '%s\n' "${COMPANY_TEXT}" > "${GUARD_CONFIG_DIR}/areas/client/allow.txt"
    printf '%s\n' "${COMPANY_TEXT}" > "${BATS_TEST_TMPDIR}/payload.txt"
    corpus --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE
    [ "$status" -eq 1 ]
}

@test "area settings: a shape the area keeps is an identifier of the areas within it" {
    printf 'part ZQ4711 ships\n' > "${BATS_TEST_TMPDIR}/payload.txt"
    corpus --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE
    [ "$status" -eq 0 ]
    printf 'ZQ\\d{4}\n(unclosed\n' > "${OWN}/patterns/client.txt"
    corpus --text "${BATS_TEST_TMPDIR}/payload.txt" --dest-area OUTSIDE
    [ "$status" -eq 1 ]
    [[ "$output" == *"client shape"* ]]
    # a shape that does not compile is not read, and stops nothing else
    corpus --settings
    [[ "$output" == *"(unclosed"*"does not compile"* ]]
}

@test "area settings: a folder kept out of the walk is read only inside the area" {
    printf '%s\n%s\n' "${WORK}/lab" "${BATS_TEST_TMPDIR}/elsewhere" > "${OWN}/ignore.txt"
    corpus --settings
    [[ "$output" == *"elsewhere"*"is not a folder inside company"* ]]
    [[ "$output" != *"/lab'"* ]]
}

@test "area settings: a folder with a wildcard is read when the names before it lie in the area" {
    printf '%s\n%s\n%s\n' "${WORK}/*/pages/_common" "${WORK}/lab/*/cache" "${BATS_TEST_TMPDIR}/*/pages" > "${OWN}/ignore.txt"
    corpus --settings
    [[ "$output" == *"/*/pages'"*"is not a folder inside company"* ]]
    [[ "$output" != *"pages/_common'"* ]]
    [[ "$output" != *"/cache'"* ]]
}

@test "area settings: a folder for no area is not read at all" {
    mkdir -p "${GUARD_CONFIG_DIR}/areas/ghost"
    printf '*svc_ghost*    company\n' > "${GUARD_CONFIG_DIR}/areas/ghost/destinations.txt"
    send --where mcp__x__svc_ghost__send
    [ "$output" = "undeclared" ]
    corpus --settings
    [[ "$output" == *"ghost is no area"* ]]
}

@test "area settings: a repository the area declares its own sits in the area for a push" {
    seed_visibility acme/tool private
    corpus --where --dest git@github.com:acme/tool.git
    [ "${lines[-1]}" = "OUTSIDE" ]
    printf 'repo:acme/*    company\n' > "${OWN}/destinations.txt"
    corpus --where --dest git@github.com:acme/tool.git
    [ "${lines[-1]}" = "$(cd -P "${WORK}" && pwd)" ]
    # an area cannot declare a repository outside every area: the line is not read
    printf 'repo:acme/*    outside\n' > "${OWN}/destinations.txt"
    corpus --settings
    [[ "$output" == *"repo:acme/*"*"outside every area"* ]]
}

@test "area settings: the machine's areas.txt named through a symlink still takes the areas' own lines" {
    printf 'lab    %s\n' "${WORK}/lab" > "${OWN}/areas.txt"
    ln -s "${GUARD_CONFIG_DIR}" "${BATS_TEST_TMPDIR}/config-link"
    run python3 -c "
import importlib.util
from pathlib import Path
s = importlib.util.spec_from_file_location('c', '${GUARD_ROOT}/scanners/corpus/corpus-scan.py')
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(' '.join(sorted(m.load_areas(Path('${BATS_TEST_TMPDIR}/config-link/areas.txt')))))"
    [[ "$output" == *"lab"* ]]
}

@test "area settings: --force-order names a repository whose first fitting line ends with order" {
    corpus --force-order --dest git@github.com:acme/tool.git
    [ "$status" -eq 0 ] && [ -z "$output" ]
    printf 'repo:acme/tool company order\nrepo:acme/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    corpus --force-order --dest git@github.com:acme/tool.git
    [ "$status" -eq 0 ] && [ "$output" = "order" ]
    corpus --force-order --dest https://github.com/Acme/Tool
    [ "$output" = "order" ]
    # the first line that fits decides: another repository of the account, or one declared another way
    corpus --force-order --dest git@github.com:acme/other.git
    [ "$status" -eq 0 ] && [ -z "$output" ]
    printf 'repo:acme/* company\nrepo:acme/tool company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    corpus --force-order --dest git@github.com:acme/tool.git
    [ "$status" -eq 0 ] && [ -z "$output" ]
    # not a GitHub address: no `repo:` line fits it
    corpus --force-order --dest /srv/git/tool.git
    [ "$status" -eq 0 ] && [ -z "$output" ]
}

@test "area settings: a repo: line an area keeps may end with order, and send-scan reads one of the machine's" {
    printf 'repo:acme/tool    company order\n' > "${OWN}/destinations.txt"
    corpus --force-order --dest git@github.com:acme/tool.git
    [ "$output" = "order" ]
    corpus --settings
    [[ "$output" != *"repo:acme/tool"* ]]
    printf 'repo:acme/tool    company order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    send --where mcp__x__tool
    [ "$output" = "undeclared" ]
    # `order` stays out of a line that cannot be ordered, and any other third word is still refused
    printf 'repo:acme/tool    block order\n' > "${OWN}/destinations.txt"
    corpus --settings
    [[ "$output" == *"repo:acme/tool"*"only for a send that can be ordered"* ]]
}

# A company holding two areas of its own, `hub` and the client, and one area outside it.
HUB_TEXT="the harbour roster lists nine lanterns tonight"

setup_inner_areas() {
    mkdir -p "${WORK}/hub" "${GUARD_CONFIG_DIR}/patterns"
    printf '%s\n' "${HUB_TEXT}" > "${WORK}/hub/roster.md"
    printf 'hub      %s\noutsider %s\n' "${WORK}/hub" "${BATS_TEST_TMPDIR}/elsewhere" >> "${GUARD_CONFIG_DIR}/areas.txt"
    printf 'HB\\d{4}\n' > "${GUARD_CONFIG_DIR}/patterns/hub.txt"
}

# sends <status> <text> — a send of the text to an endpoint of this machine ends with that status.
sends() {
    printf '%s\n' "$2" > "${BATS_TEST_TMPDIR}/payload.txt"
    send --dest local:9999/tasks --text "${BATS_TEST_TMPDIR}/payload.txt"
    [ "$status" -eq "$1" ] || { echo "status ${status}, wanted $1: $2"; echo "$output"; return 1; }
}

@test "area settings: a +<area> word lets a destination take that inner area's text and shapes, and no other's" {
    setup_inner_areas
    printf 'local:9999/* company\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    sends 1 "${HUB_TEXT}"
    sends 1 "ticket HB4711 is due"
    printf 'local:9999/* company +hub\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    sends 0 "${HUB_TEXT}"
    sends 0 "ticket HB4711 is due"
    sends 0 "${COMPANY_TEXT}"
    sends 1 "${CLIENT_TEXT}"
    # who reads inside by reaching it is still the line's area
    send --where local:9999/tasks
    [ "$output" = "company" ]
    # the same line kept by the company, and with `order` after it
    rm "${GUARD_CONFIG_DIR}/destinations.txt"
    printf 'local:9999/* company +hub order\n' > "${OWN}/destinations.txt"
    send --where local:9999/tasks
    [ "$output" = "company order" ]
    printf 'local:9999/* company +hub\n' > "${OWN}/destinations.txt"
    sends 0 "${HUB_TEXT}"
    sends 1 "${CLIENT_TEXT}"
}

@test "area settings: a + word naming no inner area stops every send from the machine's file" {
    setup_inner_areas
    local line
    for line in 'company +nobody' 'company +outsider' 'company +' 'hub +company' 'block +hub' \
        'outside +hub' 'unmarked +hub' 'company order +hub'; do
        printf 'local:9999/* %s\n' "${line}" > "${GUARD_CONFIG_DIR}/destinations.txt"
        send --where local:9999/tasks
        [ "$status" -eq 2 ] || { echo "read: ${line}: ${output}"; return 1; }
    done
    sends 2 "${COMPANY_TEXT}"
    # a push is not judged by a + word, so a repo: line takes none; its order still holds a forced push
    printf 'repo:acme/tool company +hub order\n' > "${GUARD_CONFIG_DIR}/destinations.txt"
    send --where local:9999/tasks
    [ "$status" -eq 2 ]
    [[ "$output" == *"a \`repo:\` line takes no"* ]]
    corpus --force-order --dest git@github.com:acme/tool.git
    [ "$output" = "order" ]
}

@test "area settings: a + word an area's line cannot take is left out and named, and the line still holds" {
    setup_inner_areas
    printf 'local:9999/* company +outsider +hub\n' > "${OWN}/destinations.txt"
    sends 0 "${HUB_TEXT}"
    corpus --settings
    [[ "$output" == *"+outsider"*"is no area within company"* ]]
    printf 'local:9999/* company +nobody\n' > "${OWN}/destinations.txt"
    send --where local:9999/tasks
    [ "$output" = "company" ]
    sends 1 "${HUB_TEXT}"
    printf 'repo:acme/tool company +hub order\n' > "${OWN}/destinations.txt"
    corpus --force-order --dest git@github.com:acme/tool.git
    [ "$output" = "order" ]
    corpus --settings
    [[ "$output" == *"repo:acme/tool"*"line takes no"* ]]
}
